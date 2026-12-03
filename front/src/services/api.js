const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export const DEFAULT_FEATURE_FLAGS = {
  'publications-page': true,
  'food-donation-email': true,
  'stripe-pix-enabled': true,
};

function generateIdempotencyKey() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `pix-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

async function parseError(response, fallbackMessage) {
  try {
    const data = await response.json();
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      return data.detail;
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const firstMsg = data.detail[0]?.msg;
      if (typeof firstMsg === 'string' && firstMsg.trim()) {
        return firstMsg.replace(/^Value error,\s*/i, '');
      }
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return fallbackMessage;
}

async function requestJson(path, options, fallbackMessage) {
  const response = await fetch(`${API_BASE}${path}`, options);
  if (!response.ok) {
    throw new Error(await parseError(response, fallbackMessage));
  }
  return response.json();
}

function adminRequest(path, adminKey, { method = 'GET', payload } = {}, fallbackMessage) {
  const headers = { 'X-Admin-Key': adminKey };
  const init = { method, headers };
  if (payload !== undefined) {
    headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(payload);
  }
  return requestJson(path, init, fallbackMessage);
}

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

export function fetchDonationStatus(donationId) {
  return requestJson(
    `/api/v1/donations/${donationId}/status`,
    undefined,
    'Erro ao consultar status da doação.'
  );
}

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

export function fetchOrgInfo() {
  return requestJson('/api/v1/org/info', undefined, 'Erro ao carregar informações da ONG.');
}

export function fetchTransparencySummary() {
  return requestJson(
    '/api/v1/transparency/summary',
    undefined,
    'Erro ao carregar resumo de transparência.'
  );
}

export function fetchPublicProjects() {
  return requestJson('/api/v1/projects', undefined, 'Erro ao carregar projetos.');
}

export function fetchPublicPublications() {
  return requestJson('/api/v1/publications', undefined, 'Erro ao carregar publicações.');
}

export function fetchAdminSystemStatus(adminKey) {
  return adminRequest(
    '/api/v1/admin/system-status',
    adminKey,
    {},
    'Falha ao carregar status do sistema.'
  );
}

export function fetchAdminMessages(adminKey) {
  return adminRequest('/api/v1/admin/messages', adminKey, {}, 'Falha ao carregar mensagens.');
}

export function fetchAdminDonations(adminKey) {
  return adminRequest('/api/v1/admin/donations', adminKey, {}, 'Falha ao carregar doações.');
}

export function confirmStaticPixDonation(donationId, adminKey) {
  return adminRequest(
    `/api/v1/admin/donations/${donationId}/confirm`,
    adminKey,
    { method: 'PATCH' },
    'Não foi possível confirmar a doação.'
  );
}

export function rejectStaticPixDonation(donationId, adminKey) {
  return adminRequest(
    `/api/v1/admin/donations/${donationId}/reject`,
    adminKey,
    { method: 'PATCH' },
    'Não foi possível rejeitar a doação.'
  );
}

export function syncStripeDonation(donationId, adminKey) {
  return adminRequest(
    `/api/v1/admin/donations/${donationId}/sync`,
    adminKey,
    { method: 'POST' },
    'Não foi possível sincronizar a doação na Stripe.'
  );
}

export function fetchAdminProjects(adminKey) {
  return adminRequest('/api/v1/admin/projects', adminKey, {}, 'Falha ao carregar projetos.');
}

export function createAdminProject(payload, adminKey) {
  return adminRequest(
    '/api/v1/admin/projects',
    adminKey,
    { method: 'POST', payload },
    'Não foi possível criar o projeto.'
  );
}

export function updateAdminProject(id, payload, adminKey) {
  return adminRequest(
    `/api/v1/admin/projects/${id}`,
    adminKey,
    { method: 'PATCH', payload },
    'Não foi possível atualizar o projeto.'
  );
}

export function deleteAdminProject(id, adminKey) {
  return adminRequest(
    `/api/v1/admin/projects/${id}`,
    adminKey,
    { method: 'DELETE' },
    'Não foi possível remover o projeto.'
  );
}

export function fetchAdminPublications(adminKey) {
  return adminRequest(
    '/api/v1/admin/publications',
    adminKey,
    {},
    'Falha ao carregar publicações.'
  );
}

export function createAdminPublication(payload, adminKey) {
  return adminRequest(
    '/api/v1/admin/publications',
    adminKey,
    { method: 'POST', payload },
    'Não foi possível criar a publicação.'
  );
}

export function updateAdminPublication(id, payload, adminKey) {
  return adminRequest(
    `/api/v1/admin/publications/${id}`,
    adminKey,
    { method: 'PATCH', payload },
    'Não foi possível atualizar a publicação.'
  );
}

export function deleteAdminPublication(id, adminKey) {
  return adminRequest(
    `/api/v1/admin/publications/${id}`,
    adminKey,
    { method: 'DELETE' },
    'Não foi possível remover a publicação.'
  );
}
