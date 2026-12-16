// Responsabilidade da pasta: centraliza chamadas HTTP e integração com a API.
// Responsabilidade: centraliza HTTP, tratamento de erros e operações públicas/administrativas.

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

const CACHE_TTL_MS = {
  orgInfo: 5 * 60 * 1000,
  projects: 60 * 1000,
  publications: 60 * 1000,
  transparency: 30 * 1000,
};

const responseCache = new Map();
const inFlightRequests = new Map();

// clearApiCache: Remove entradas em memória do cache público (todas ou por prefixo de rota).
export function clearApiCache(pathPrefix = '') {
  if (!pathPrefix) {
    responseCache.clear();
    inFlightRequests.clear();
    return;
  }
  for (const key of responseCache.keys()) {
    if (key.startsWith(pathPrefix)) {
      responseCache.delete(key);
    }
  }
  for (const key of inFlightRequests.keys()) {
    if (key.startsWith(pathPrefix)) {
      inFlightRequests.delete(key);
    }
  }
}

export const DEFAULT_FEATURE_FLAGS = {
  'publications-page': true,
  'food-donation-email': true,
  'asaas-pix-enabled': true,
};

// generateIdempotencyKey: Gera uma chave única para impedir o processamento duplicado da doação.
function generateIdempotencyKey() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `pix-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export class ApiError extends Error {
  constructor(message, { code = '', status = 0 } = {}) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
  }
}

// classifyErrorCode: Classifica o status HTTP e a mensagem da API em um código de erro traduzível.
function classifyErrorCode(status, rawMessage = '', firstDetail = null) {
  const loc = Array.isArray(firstDetail?.loc) ? firstDetail.loc.map(String) : [];
  const type = String(firstDetail?.type || '');
  const msg = String(rawMessage || '');

  if (status === 429 || /muitas requisi/i.test(msg)) return 'RATE_LIMIT';
  if (status === 401 || /credencial administrativa|autentica/i.test(msg)) return 'UNAUTHORIZED';

  if (loc.includes('amount_cents')) {
    if (type === 'less_than_equal' || /less than or equal to 1000000|m[aá]ximo|10\.000/i.test(msg)) {
      return 'MAX_DONATION_AMOUNT';
    }
    return 'MIN_DONATION_AMOUNT';
  }
  if (/valor m[ií]nimo|greater than or equal to 500|limites permitidos/i.test(msg)) {
    return 'MIN_DONATION_AMOUNT';
  }
  if (/valor m[aá]ximo|less than or equal to 1000000/i.test(msg)) {
    return 'MAX_DONATION_AMOUNT';
  }

  if (loc.includes('donor_cpf') || /cpf/i.test(msg)) {
    return /obrigat[oó]rio/i.test(msg) ? 'CPF_REQUIRED' : 'INVALID_CPF';
  }
  if (loc.includes('lgpd_consent') || /consentimento|lgpd/i.test(msg)) {
    return 'LGPD_CONSENT_REQUIRED';
  }
  if (loc.some((part) => ['sender_name', 'sender_contact', 'message'].includes(part))) {
    return 'INVALID_CONTACT_FIELDS';
  }
  if (status === 502 || status === 503 || /indispon[ií]vel|n[aã]o foi poss[ií]vel gerar/i.test(msg)) {
    return 'SERVICE_UNAVAILABLE';
  }
  return '';
}

// getTranslatedApiError: Recebe um erro da API e as traduções atuais; retorna a mensagem correta ao usuário.
export function getTranslatedApiError(err, t, scope = 'pix') {
  const rawMessage = err instanceof Error ? err.message : '';
  const code = err?.code || classifyErrorCode(err?.status || 0, rawMessage);

  const byCode = {
    MIN_DONATION_AMOUNT: t?.pix?.errMinAmount,
    MAX_DONATION_AMOUNT: t?.pix?.errMaxAmount,
    CPF_REQUIRED: t?.pix?.errCpf,
    INVALID_CPF: t?.pix?.errInvalidCpf,
    LGPD_CONSENT_REQUIRED: t?.contato?.errConsent,
    INVALID_CONTACT_FIELDS: t?.contato?.errFields,
    RATE_LIMIT: t?.apiErrors?.rateLimit,
    SERVICE_UNAVAILABLE: t?.apiErrors?.unavailable,
    UNAUTHORIZED: t?.apiErrors?.unauthorized,
  };
  if (code && byCode[code]) {
    return byCode[code];
  }
  const isRawPydanticMsg = /^(Input should|String should|Value error)/i.test(rawMessage);
  if (rawMessage && !isRawPydanticMsg) {
    return rawMessage;
  }
  return t?.[scope]?.errGeneric || t?.apiErrors?.generic || 'Erro inesperado.';
}

// parseError: Lê o JSON ou texto de uma resposta HTTP com falha; retorna uma instância ApiError.
async function parseError(response, fallbackMessage) {
  try {
    const data = await response.json();
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      const msg = data.detail.trim();
      return new ApiError(msg, {
        code: classifyErrorCode(response.status, msg),
        status: response.status,
      });
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const first = data.detail[0];
      const firstMsg = first?.msg;
      if (typeof firstMsg === 'string' && firstMsg.trim()) {
        const cleaned = firstMsg.replace(/^Value error,\s*/i, '').trim();
        return new ApiError(cleaned, {
          code: classifyErrorCode(response.status, cleaned, first),
          status: response.status,
        });
      }
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return new ApiError(fallbackMessage, {
    code: classifyErrorCode(response.status, fallbackMessage),
    status: response.status,
  });
}

// requestJson: Executa uma requisição fetch e converte respostas válidas em JSON ou respostas inválidas em ApiError.
async function requestJson(path, options, fallbackMessage) {
  const response = await fetch(`${API_BASE}${path}`, options);
  if (!response.ok) {
    throw await parseError(response, fallbackMessage);
  }
  return response.json();
}

// cachedGet: Reaproveita respostas públicas bem-sucedidas dentro do TTL e deduplica chamadas simultâneas.
async function cachedGet(path, ttlMs, fallbackMessage) {
  const cached = responseCache.get(path);
  if (cached) {
    if (cached.expiresAt > Date.now()) {
      return cached.data;
    }
    responseCache.delete(path);
  }

  if (inFlightRequests.has(path)) {
    return inFlightRequests.get(path);
  }

  const requestPromise = requestJson(path, undefined, fallbackMessage)
    .then((data) => {
      responseCache.set(path, {
        data,
        expiresAt: Date.now() + ttlMs,
      });
      return data;
    })
    .finally(() => {
      inFlightRequests.delete(path);
    });

  inFlightRequests.set(path, requestPromise);
  return requestPromise;
}

// adminRequest: Monta uma requisição administrativa autenticada por X-Admin-Key e envia o payload opcional.
function adminRequest(path, adminKey, { method = 'GET', payload } = {}, fallbackMessage) {
  const headers = { 'X-Admin-Key': adminKey };
  const init = { method, headers };
  if (payload !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(payload);
  }
  return requestJson(path, init, fallbackMessage);
}

// fetchFeatureFlags: Consulta os feature flags; retorna os flags padrão mais os valores recebidos e a origem.
export async function fetchFeatureFlags() {
  try {
    const response = await fetch(`${API_BASE}/api/flags`);
    if (!response.ok) {
      return { flags: { ...DEFAULT_FEATURE_FLAGS }, source: 'fallback' };
    }
    const data = await response.json();
    const rawFlags = data?.flags && typeof data.flags === 'object' ? data.flags : data;
    return {
      flags: {
        ...DEFAULT_FEATURE_FLAGS,
        ...(rawFlags && typeof rawFlags === 'object' ? rawFlags : {}),
      },
      source: data?.source || 'vercel-flags',
    };
  } catch {
    return { flags: { ...DEFAULT_FEATURE_FLAGS }, source: 'fallback' };
  }
}

// createPixDonation: Recebe dados da doação; cria a cobrança Pix e retorna a resposta da API.
export function createPixDonation(payload) {
  return requestJson(
    '/api/v1/donations/pix',
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': generateIdempotencyKey(),
      },
      body: JSON.stringify(payload),
    },
    'Não foi possível gerar o Pix agora.'
  );
}

// fetchDonationStatus: Recebe o ID da doação; consulta e retorna seu status atual.
export function fetchDonationStatus(donationId) {
  return requestJson(
    `/api/v1/donations/${donationId}/status`,
    undefined,
    'Erro ao consultar status da doação.'
  );
}

// submitContactMessage: Recebe os dados validados do formulário; envia a mensagem e retorna a resposta.
export function submitContactMessage(payload) {
  return requestJson(
    '/api/v1/contact',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    'Não foi possível enviar sua mensagem.'
  );
}

// fetchOrgInfo: Busca as informações públicas da ONG usando cache em memória com TTL.
export function fetchOrgInfo() {
  return cachedGet(
    '/api/v1/org/info',
    CACHE_TTL_MS.orgInfo,
    'Erro ao carregar informações da ONG.'
  );
}

// fetchTransparencySummary: Busca o resumo público de transparência usando cache curto em memória.
export function fetchTransparencySummary() {
  return cachedGet(
    '/api/v1/transparency/summary',
    CACHE_TTL_MS.transparency,
    'Erro ao carregar resumo de transparência.'
  );
}

// fetchPublicProjects: Busca os projetos públicos usando cache em memória com invalidação administrativa.
export function fetchPublicProjects() {
  return cachedGet(
    '/api/v1/projects',
    CACHE_TTL_MS.projects,
    'Erro ao carregar projetos.'
  );
}

// fetchPublicPublications: Busca as publicações públicas usando cache em memória com invalidação administrativa.
export function fetchPublicPublications() {
  return cachedGet(
    '/api/v1/publications',
    CACHE_TTL_MS.publications,
    'Erro ao carregar publicações.'
  );
}

// Consulta o status operacional do sistema usando a chave administrativa.
export function fetchAdminSystemStatus(adminKey) {
  return adminRequest(
    '/api/v1/admin/system-status',
    adminKey,
    {},
    'Falha ao carregar status do sistema.'
  );
}

// Lista mensagens de contato disponíveis no painel administrativo.
export function fetchAdminMessages(adminKey) {
  return adminRequest('/api/v1/admin/messages', adminKey, {}, 'Falha ao carregar mensagens.');
}

// Lista doações para revisão e acompanhamento no painel administrativo.
export function fetchAdminDonations(adminKey) {
  return adminRequest('/api/v1/admin/donations', adminKey, {}, 'Falha ao carregar doações.');
}

// Confirma manualmente uma doação Pix estática e invalida o cache público de transparência.
export async function confirmStaticPixDonation(donationId, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/donations/${donationId}/confirm`,
    adminKey,
    { method: 'PATCH' },
    'Não foi possível confirmar a doação.'
  );
  clearApiCache('/api/v1/transparency/summary');
  return result;
}

// Rejeita manualmente uma doação Pix estática e invalida o cache público de transparência.
export async function rejectStaticPixDonation(donationId, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/donations/${donationId}/reject`,
    adminKey,
    { method: 'PATCH' },
    'Não foi possível rejeitar a doação.'
  );
  clearApiCache('/api/v1/transparency/summary');
  return result;
}

// Consulta/sincroniza no Asaas o estado da pagamento vinculado e invalida o cache público de transparência.
export async function syncAsaasDonation(donationId, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/donations/${donationId}/sync`,
    adminKey,
    { method: 'POST' },
    'Não foi possível sincronizar a doação no Asaas.'
  );
  clearApiCache('/api/v1/transparency/summary');
  return result;
}

// Lista todos os projetos disponíveis para gestão administrativa.
export function fetchAdminProjects(adminKey) {
  return adminRequest('/api/v1/admin/projects', adminKey, {}, 'Falha ao carregar projetos.');
}

// Envia os dados do novo projeto e invalida o cache público de projetos.
export async function createAdminProject(payload, adminKey) {
  const result = await adminRequest(
    '/api/v1/admin/projects',
    adminKey,
    { method: 'POST', payload },
    'Não foi possível criar o projeto.'
  );
  clearApiCache('/api/v1/projects');
  return result;
}

// Atualiza parcialmente o projeto identificado e invalida o cache público de projetos.
export async function updateAdminProject(id, payload, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/projects/${id}`,
    adminKey,
    { method: 'PATCH', payload },
    'Não foi possível atualizar o projeto.'
  );
  clearApiCache('/api/v1/projects');
  return result;
}

// Solicita a remoção do projeto identificado e invalida o cache público de projetos.
export async function deleteAdminProject(id, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/projects/${id}`,
    adminKey,
    { method: 'DELETE' },
    'Não foi possível remover o projeto.'
  );
  clearApiCache('/api/v1/projects');
  return result;
}

// Lista todas as publicações, inclusive as ainda não publicadas, para gestão administrativa.
export function fetchAdminPublications(adminKey) {
  return adminRequest(
    '/api/v1/admin/publications',
    adminKey,
    {},
    'Falha ao carregar publicações.'
  );
}

// Envia os dados de uma nova publicação e invalida o cache público de publicações.
export async function createAdminPublication(payload, adminKey) {
  const result = await adminRequest(
    '/api/v1/admin/publications',
    adminKey,
    { method: 'POST', payload },
    'Não foi possível criar a publicação.'
  );
  clearApiCache('/api/v1/publications');
  return result;
}

// Atualiza parcialmente a publicação identificada e invalida o cache público de publicações.
export async function updateAdminPublication(id, payload, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/publications/${id}`,
    adminKey,
    { method: 'PATCH', payload },
    'Não foi possível atualizar a publicação.'
  );
  clearApiCache('/api/v1/publications');
  return result;
}

// Solicita a remoção da publicação identificada e invalida o cache público de publicações.
export async function deleteAdminPublication(id, adminKey) {
  const result = await adminRequest(
    `/api/v1/admin/publications/${id}`,
    adminKey,
    { method: 'DELETE' },
    'Não foi possível remover a publicação.'
  );
  clearApiCache('/api/v1/publications');
  return result;
}
