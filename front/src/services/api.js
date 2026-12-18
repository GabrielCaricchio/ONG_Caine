// Responsabilidade da pasta: centraliza chamadas HTTP e integração com a API.
// Responsabilidade: centraliza HTTP, tratamento de erros e operações públicas/administrativas.

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

const CACHE_CONFIG = {
  orgInfo: { freshMs: 30 * 1000, ttlMs: 60 * 1000 },
  projects: { freshMs: 30 * 1000, ttlMs: 60 * 1000 },
  publications: { freshMs: 30 * 1000, ttlMs: 60 * 1000 },
  transparency: { freshMs: 15 * 1000, ttlMs: 30 * 1000 },
  flags: { freshMs: 30 * 1000, ttlMs: 60 * 1000 },
};

const PUBLIC_CACHE_PATHS = [
  '/api/v1/org/info',
  '/api/v1/projects',
  '/api/v1/publications',
  '/api/v1/transparency/summary',
  '/api/flags',
];

const MAX_CACHE_ENTRIES = 100;
const CACHE_CHANNEL_NAME = 'ong-caine-api-cache';

const responseCache = new Map();
const inFlightRequests = new Map();
const cacheEpochs = new Map();
const revalidationPaths = new Set();
let globalCacheEpoch = 0;
let activeBroadcastCtor = null;
let broadcastChannel = null;

// ensureBroadcastChannel: Inicializa ou atualiza o canal BroadcastChannel para sincronizar invalidações entre abas.
function ensureBroadcastChannel() {
  const Ctor = typeof globalThis !== 'undefined' ? globalThis.BroadcastChannel : undefined;
  if (typeof Ctor !== 'function') {
    activeBroadcastCtor = null;
    broadcastChannel = null;
    return null;
  }
  if (broadcastChannel && activeBroadcastCtor === Ctor) {
    return broadcastChannel;
  }
  try {
    broadcastChannel?.close?.();
  } catch {
    // Ignore channel cleanup failures
  }
  try {
    const channel = new Ctor(CACHE_CHANNEL_NAME);
    channel.addEventListener?.('message', (event) => {
      if (event?.data?.type === 'invalidate') {
        const prefix = typeof event.data.pathPrefix === 'string' ? event.data.pathPrefix : '';
        clearApiCache(prefix, { broadcast: false });
      }
    });
    activeBroadcastCtor = Ctor;
    broadcastChannel = channel;
    return channel;
  } catch {
    activeBroadcastCtor = null;
    broadcastChannel = null;
    return null;
  }
}

// cloneCacheValue: Clona dados em cache para evitar que mutações locais corrompam entradas armazenadas.
function cloneCacheValue(value) {
  if (value === null || typeof value !== 'object') {
    return value;
  }
  if (typeof structuredClone === 'function') {
    try {
      return structuredClone(value);
    } catch {
      // Fallback to JSON deep copy below
    }
  }
  return JSON.parse(JSON.stringify(value));
}

// matchesCachePrefix: Verifica correspondência exata ou por fronteira de segmento/query.
function matchesCachePrefix(key, pathPrefix) {
  return (
    key === pathPrefix ||
    key.startsWith(`${pathPrefix}/`) ||
    key.startsWith(`${pathPrefix}?`)
  );
}

// needsHttpRevalidation: Indica se a rota precisa enviar cache: 'no-cache' ao navegador.
function needsHttpRevalidation(path) {
  for (const prefix of revalidationPaths) {
    if (matchesCachePrefix(path, prefix)) {
      return true;
    }
  }
  return false;
}

// markPathRevalidated: Remove a pendência de revalidação HTTP apenas após resposta bem-sucedida.
function markPathRevalidated(path) {
  revalidationPaths.delete(path);
}

// markRevalidationTargets: Registra rotas conhecidas e ativas afetadas para forçar revalidação HTTP após mutação.
function markRevalidationTargets(pathPrefix = '') {
  const candidates = new Set([
    ...PUBLIC_CACHE_PATHS,
    ...responseCache.keys(),
    ...inFlightRequests.keys(),
  ]);
  if (!pathPrefix) {
    for (const key of candidates) {
      revalidationPaths.add(key);
    }
    return;
  }
  let matchedKnown = false;
  for (const key of candidates) {
    if (matchesCachePrefix(key, pathPrefix)) {
      revalidationPaths.add(key);
      matchedKnown = true;
    }
  }
  if (!matchedKnown) {
    revalidationPaths.add(pathPrefix);
  }
}

// setCacheEntry: Grava entrada com janela fresh/TTL aplicando limite máximo LRU simples.
function setCacheEntry(path, data, freshMs, ttlMs) {
  if (responseCache.has(path)) {
    responseCache.delete(path);
  } else if (responseCache.size >= MAX_CACHE_ENTRIES) {
    const oldestKey = responseCache.keys().next().value;
    if (oldestKey !== undefined) {
      responseCache.delete(oldestKey);
    }
  }
  const now = Date.now();
  responseCache.set(path, {
    data: cloneCacheValue(data),
    staleAt: now + freshMs,
    expiresAt: now + ttlMs,
  });
}

// clearApiCache: Remove entradas em memória do cache público (todas ou por prefixo de rota)
// e invalida leituras em voo para impedir repovoamento com dados obsoletos.
export function clearApiCache(pathPrefix = '', { broadcast = true, reset = false } = {}) {
  const channel = ensureBroadcastChannel();
  if (reset) {
    revalidationPaths.clear();
  } else {
    markRevalidationTargets(pathPrefix);
  }

  if (!pathPrefix) {
    globalCacheEpoch += 1;
    responseCache.clear();
    inFlightRequests.clear();
    cacheEpochs.clear();
  } else {
    const trackedKeys = new Set([
      ...responseCache.keys(),
      ...inFlightRequests.keys(),
    ]);
    for (const key of trackedKeys) {
      if (matchesCachePrefix(key, pathPrefix)) {
        cacheEpochs.set(key, (cacheEpochs.get(key) || 0) + 1);
        responseCache.delete(key);
        inFlightRequests.delete(key);
      }
    }
  }

  if (broadcast && channel) {
    try {
      channel.postMessage({ type: 'invalidate', pathPrefix });
    } catch {
      // Ignore cross-tab broadcast errors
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

const ADMIN_VALIDATION_FIELDS = new Set([
  'title',
  'tag',
  'category',
  'summary',
  'description',
  'content',
  'cover_image_url',
  'display_order',
]);

// classifyErrorCode: Classifica o status HTTP e a mensagem da API em um código de erro traduzível.
function classifyErrorCode(status, rawMessage = '', firstDetail = null) {
  const loc = Array.isArray(firstDetail?.loc) ? firstDetail.loc.map(String) : [];
  const type = String(firstDetail?.type || '');
  const msg = String(rawMessage || '');

  if (status === 409 && /idempotency/i.test(msg)) return 'IDEMPOTENCY_CONFLICT';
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
  if (loc.includes('donor_name') || /nome do doador/i.test(msg)) {
    return 'DONOR_NAME_REQUIRED';
  }
  if (loc.includes('donor_email') || /e-mail valido/i.test(msg)) {
    return 'INVALID_EMAIL';
  }
  if (loc.includes('privacy_acknowledged') || /politica de privacidade/i.test(msg)) {
    return 'PRIVACY_NOTICE_REQUIRED';
  }
  if (loc.includes('lgpd_consent') || /consentimento|lgpd/i.test(msg)) {
    return 'LGPD_CONSENT_REQUIRED';
  }
  if (loc.some((part) => ['sender_name', 'sender_contact', 'message'].includes(part))) {
    return 'INVALID_CONTACT_FIELDS';
  }
  if (
    status === 422 &&
    (loc.some((part) => ADMIN_VALIDATION_FIELDS.has(part)) || /cover_image_url/i.test(msg))
  ) {
    return 'ADMIN_VALIDATION_ERROR';
  }
  if (status === 502 || status === 503 || /indispon[ií]vel|n[aã]o foi poss[ií]vel gerar/i.test(msg)) {
    return 'SERVICE_UNAVAILABLE';
  }
  return '';
}

// getTranslatedApiError: Recebe um erro da API e as traduções atuais; retorna a mensagem correta ao usuário.
export function getTranslatedApiError(err, t, scope = 'pix', fallbackMessage = '') {
  const rawMessage = err instanceof Error ? err.message : '';
  const code = err?.code || classifyErrorCode(err?.status || 0, rawMessage);

  const byCode = {
    MIN_DONATION_AMOUNT: t?.pix?.errMinAmount,
    MAX_DONATION_AMOUNT: t?.pix?.errMaxAmount,
    CPF_REQUIRED: t?.pix?.errCpf,
    INVALID_CPF: t?.pix?.errInvalidCpf,
    DONOR_NAME_REQUIRED: t?.pix?.errName,
    INVALID_EMAIL: t?.pix?.errEmail,
    IDEMPOTENCY_CONFLICT: t?.pix?.errIdempotencyConflict,
    PRIVACY_NOTICE_REQUIRED: t?.pix?.errPrivacyNotice,
    LGPD_CONSENT_REQUIRED: t?.contato?.errConsent,
    INVALID_CONTACT_FIELDS: t?.contato?.errFields,
    ADMIN_VALIDATION_ERROR: t?.[scope]?.errMinLengths || t?.apiErrors?.adminValidation,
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
  return fallbackMessage || t?.[scope]?.errAction || t?.[scope]?.errGeneric || t?.apiErrors?.generic || 'Erro inesperado.';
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

// startCachedFetch: Dispara requisição pública com deduplicação, proteção por época e gravação em cache.
function startCachedFetch(path, { freshMs, ttlMs }, fallbackMessage) {
  if (inFlightRequests.has(path)) {
    return inFlightRequests.get(path);
  }

  const startGlobalEpoch = globalCacheEpoch;
  const startKeyEpoch = cacheEpochs.get(path) || 0;
  const fetchOptions = needsHttpRevalidation(path) ? { cache: 'no-cache' } : undefined;

  const requestPromise = requestJson(path, fetchOptions, fallbackMessage)
    .then((data) => {
      markPathRevalidated(path);
      if (
        startGlobalEpoch === globalCacheEpoch &&
        startKeyEpoch === (cacheEpochs.get(path) || 0)
      ) {
        setCacheEntry(path, data, freshMs, ttlMs);
      }
      return data;
    })
    .finally(() => {
      if (inFlightRequests.get(path) === requestPromise) {
        inFlightRequests.delete(path);
      }
    });

  inFlightRequests.set(path, requestPromise);
  return requestPromise;
}

// cachedGet: Reaproveita respostas públicas com janela fresh, revalidação SWR em segundo plano e deduplicação.
async function cachedGet(path, cachePolicy, fallbackMessage) {
  ensureBroadcastChannel();
  const { freshMs, ttlMs } = cachePolicy;
  const cached = responseCache.get(path);
  const now = Date.now();

  if (cached) {
    if (cached.expiresAt > now) {
      responseCache.delete(path);
      responseCache.set(path, cached);
      if (now > cached.staleAt) {
        void startCachedFetch(path, { freshMs, ttlMs }, fallbackMessage).catch(() => {});
      }
      return cloneCacheValue(cached.data);
    }
    responseCache.delete(path);
  }

  const data = await startCachedFetch(path, { freshMs, ttlMs }, fallbackMessage);
  return cloneCacheValue(data);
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

// fetchFeatureFlags: Consulta os feature flags com deduplicação, cache apenas quando remoto e fallback seguro.
export async function fetchFeatureFlags() {
  ensureBroadcastChannel();
  const path = '/api/flags';
  const { freshMs, ttlMs } = CACHE_CONFIG.flags;
  const cached = responseCache.get(path);
  const now = Date.now();

  if (cached) {
    if (cached.expiresAt > now) {
      responseCache.delete(path);
      responseCache.set(path, cached);
      return cloneCacheValue(cached.data);
    }
    responseCache.delete(path);
  }

  if (inFlightRequests.has(path)) {
    return inFlightRequests.get(path).then(cloneCacheValue);
  }

  const startGlobalEpoch = globalCacheEpoch;
  const startKeyEpoch = cacheEpochs.get(path) || 0;
  const fetchOptions = needsHttpRevalidation(path) ? { cache: 'no-cache' } : undefined;

  const requestPromise = (async () => {
    try {
      const response = await fetch(`${API_BASE}${path}`, fetchOptions);
      if (!response.ok) {
        return { flags: { ...DEFAULT_FEATURE_FLAGS }, source: 'fallback' };
      }
      const data = await response.json();
      const rawFlags = data?.flags && typeof data.flags === 'object' ? data.flags : data;
      const result = {
        flags: {
          ...DEFAULT_FEATURE_FLAGS,
          ...(rawFlags && typeof rawFlags === 'object' ? rawFlags : {}),
        },
        source: data?.source || 'vercel-flags',
      };
      if (result.source === 'vercel-flags') {
        markPathRevalidated(path);
        if (
          startGlobalEpoch === globalCacheEpoch &&
          startKeyEpoch === (cacheEpochs.get(path) || 0)
        ) {
          setCacheEntry(path, result, freshMs, ttlMs);
        }
      }
      return result;
    } catch {
      return { flags: { ...DEFAULT_FEATURE_FLAGS }, source: 'fallback' };
    }
  })().finally(() => {
    if (inFlightRequests.get(path) === requestPromise) {
      inFlightRequests.delete(path);
    }
  });

  inFlightRequests.set(path, requestPromise);
  return requestPromise.then(cloneCacheValue);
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
    `/api/v1/donations/${encodeURIComponent(donationId)}/status`,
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
    CACHE_CONFIG.orgInfo,
    'Erro ao carregar informações da ONG.'
  );
}

// fetchTransparencySummary: Busca o resumo público de transparência usando cache curto em memória.
export function fetchTransparencySummary() {
  return cachedGet(
    '/api/v1/transparency/summary',
    CACHE_CONFIG.transparency,
    'Erro ao carregar resumo de transparência.'
  );
}

// fetchPublicProjects: Busca os projetos públicos usando cache em memória com invalidação administrativa.
export function fetchPublicProjects() {
  return cachedGet(
    '/api/v1/projects',
    CACHE_CONFIG.projects,
    'Erro ao carregar projetos.'
  );
}

// fetchPublicPublications: Busca as publicações públicas usando cache em memória com invalidação administrativa.
export function fetchPublicPublications() {
  return cachedGet(
    '/api/v1/publications',
    CACHE_CONFIG.publications,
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
    `/api/v1/admin/donations/${encodeURIComponent(donationId)}/confirm`,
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
    `/api/v1/admin/donations/${encodeURIComponent(donationId)}/reject`,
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
    `/api/v1/admin/donations/${encodeURIComponent(donationId)}/sync`,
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
    `/api/v1/admin/projects/${encodeURIComponent(id)}`,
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
    `/api/v1/admin/projects/${encodeURIComponent(id)}`,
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
    `/api/v1/admin/publications/${encodeURIComponent(id)}`,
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
    `/api/v1/admin/publications/${encodeURIComponent(id)}`,
    adminKey,
    { method: 'DELETE' },
    'Não foi possível remover a publicação.'
  );
  clearApiCache('/api/v1/publications');
  return result;
}

// Exclui uma mensagem de contato a pedido do titular para cumprimento do Art. 18 da LGPD.
export function deleteAdminMessage(messageId, adminKey) {
  return adminRequest(
    `/api/v1/admin/messages/${encodeURIComponent(messageId)}`,
    adminKey,
    { method: 'DELETE' },
    'Não foi possível remover a mensagem.'
  );
}

// Anonimiza dados pessoais de uma doação preservando valores financeiros agregados de transparência.
export function anonymizeAdminDonation(donationId, adminKey) {
  return adminRequest(
    `/api/v1/admin/donations/${encodeURIComponent(donationId)}/anonymize`,
    adminKey,
    { method: 'PATCH' },
    'Não foi possível anonimizar a doação.'
  );
}

// Executa o expurgo de mensagens expiradas e anonimização de PII de doações com retenção vencida.
export function purgeExpiredLgpdData(adminKey) {
  return adminRequest(
    '/api/v1/admin/lgpd/purge',
    adminKey,
    { method: 'POST' },
    'Não foi possível executar o expurgo LGPD.'
  );
}
