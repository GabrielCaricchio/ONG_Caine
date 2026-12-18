// Responsabilidade da pasta: contém testes de componentes, acessibilidade e integração do front-end.
// Responsabilidade deste arquivo: valida cache em memória de leituras públicas, invalidação e exclusão de rotas sensíveis.

import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import {
  clearApiCache,
  confirmStaticPixDonation,
  createAdminProject,
  createAdminPublication,
  createPixDonation,
  deleteAdminProject,
  deleteAdminPublication,
  fetchAdminDonations,
  fetchAdminMessages,
  fetchAdminProjects,
  fetchAdminPublications,
  fetchAdminSystemStatus,
  fetchDonationStatus,
  fetchFeatureFlags,
  fetchOrgInfo,
  fetchPublicProjects,
  fetchPublicPublications,
  fetchTransparencySummary,
  rejectStaticPixDonation,
  submitContactMessage,
  syncAsaasDonation,
  updateAdminProject,
  updateAdminPublication,
} from '../services/api';
import PixDonationCard from '../components/PixDonationCard';
import { PreferencesProvider } from '../context/PreferencesContext';
import userEvent from '@testing-library/user-event';

afterEach(() => {
  vi.useRealTimers();
  clearApiCache('', { reset: true });
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.location.hash = '#/';
});

describe('Frontend in-memory API cache', () => {
  it('caches public GET responses within TTL and serves subsequent calls from memory', async () => {
    const fetchMock = vi.fn().mockImplementation(async (url) => ({
      ok: true,
      json: async () => ({ url: String(url), items: [] }),
    }));
    vi.stubGlobal('fetch', fetchMock);

    await fetchPublicProjects();
    await fetchPublicProjects();
    await fetchPublicPublications();
    await fetchPublicPublications();
    await fetchTransparencySummary();
    await fetchTransparencySummary();
    await fetchOrgInfo();
    await fetchOrgInfo();

    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it('deduplicates concurrent in-flight calls to the same public endpoint', async () => {
    let resolveJson;
    const fetchMock = vi.fn().mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveJson = resolve;
        })
    );
    vi.stubGlobal('fetch', fetchMock);

    const p1 = fetchPublicProjects();
    const p2 = fetchPublicProjects();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    resolveJson({
      ok: true,
      json: async () => ({ items: [{ id: '1', title: 'Oficina' }] }),
    });

    const [r1, r2] = await Promise.all([p1, p2]);
    expect(r1).toEqual(r2);
    expect(r1.items).toHaveLength(1);
  });

  it('expires cached public responses after TTL elapses', async () => {
    vi.useFakeTimers();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ total_confirmed_donations: 1, total_confirmed_cents: 1000 }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ total_confirmed_donations: 2, total_confirmed_cents: 3000 }),
      });
    vi.stubGlobal('fetch', fetchMock);

    const first = await fetchTransparencySummary();
    expect(first.total_confirmed_donations).toBe(1);

    vi.advanceTimersByTime(15_000);
    const cached = await fetchTransparencySummary();
    expect(cached.total_confirmed_donations).toBe(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    vi.advanceTimersByTime(20_000);
    const refreshed = await fetchTransparencySummary();
    expect(refreshed.total_confirmed_donations).toBe(2);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('does not cache failed responses so subsequent retries hit the API', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        json: async () => ({ detail: 'Indisponivel' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ items: [{ id: 'proj-ok', title: 'Recuperado' }] }),
      });
    vi.stubGlobal('fetch', fetchMock);

    await expect(fetchPublicProjects()).rejects.toThrow();
    const okData = await fetchPublicProjects();
    expect(okData.items[0].id).toBe('proj-ok');
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('invalidates related public caches after admin mutations', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [], status: 'succeeded' }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await fetchPublicProjects();
    await createAdminProject({ title: 'P' }, 'k1');
    await fetchPublicProjects();
    await updateAdminProject('p1', { title: 'P2' }, 'k1');
    await fetchPublicProjects();
    await deleteAdminProject('p1', 'k1');
    await fetchPublicProjects();

    await fetchPublicPublications();
    await createAdminPublication({ title: 'Pub' }, 'k1');
    await fetchPublicPublications();
    await updateAdminPublication('pub1', { is_published: true }, 'k1');
    await fetchPublicPublications();
    await deleteAdminPublication('pub1', 'k1');
    await fetchPublicPublications();

    await fetchTransparencySummary();
    await confirmStaticPixDonation('d1', 'k1');
    await fetchTransparencySummary();
    await rejectStaticPixDonation('d2', 'k1');
    await fetchTransparencySummary();
    await syncAsaasDonation('d3', 'k1');
    await fetchTransparencySummary();

    const getUrls = fetchMock.mock.calls
      .filter(([, init]) => !init?.method || init.method === 'GET')
      .map(([url]) => String(url));

    expect(getUrls.filter((u) => u === '/api/v1/projects')).toHaveLength(4);
    expect(getUrls.filter((u) => u === '/api/v1/publications')).toHaveLength(4);
    expect(getUrls.filter((u) => u === '/api/v1/transparency/summary')).toHaveLength(4);
  });

  it('never caches Pix polling, Pix creation, contact submission, or admin GET requests', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ ok: true, items: [], status: 'pending' }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await fetchDonationStatus('don-1');
    await fetchDonationStatus('don-1');
    await createPixDonation({ amount_cents: 5000, donor_cpf: '52998224725' });
    await createPixDonation({ amount_cents: 5000, donor_cpf: '52998224725' });
    await submitContactMessage({ category: 'duvidas', sender_name: 'Ana', sender_contact: 'a@b.c', message: 'Mensagem teste', lgpd_consent: true });
    await submitContactMessage({ category: 'duvidas', sender_name: 'Ana', sender_contact: 'a@b.c', message: 'Mensagem teste', lgpd_consent: true });
    await fetchAdminProjects('k1');
    await fetchAdminProjects('k1');
    await fetchAdminPublications('k1');
    await fetchAdminPublications('k1');
    await fetchAdminDonations('k1');
    await fetchAdminDonations('k1');
    await fetchAdminMessages('k1');
    await fetchAdminMessages('k1');
    await fetchAdminSystemStatus('k1');
    await fetchAdminSystemStatus('k1');

    expect(fetchMock).toHaveBeenCalledTimes(16);
  });

  it('avoids duplicate /api/v1/projects requests when navigating back and forth between routes', async () => {
    const fetchMock = vi.fn().mockImplementation(async (url) => {
      if (String(url).includes('/api/flags')) {
        return {
          ok: true,
          json: async () => ({ flags: { 'publications-page': true }, source: 'vercel-flags' }),
        };
      }
      if (String(url).includes('/api/v1/projects')) {
        return {
          ok: true,
          json: async () => ({
            items: [
              {
                id: 'p-cached',
                title: 'Projeto Cacheado',
                tag: 'Inclusão',
                description: 'Mantido em cache na navegação.',
                status: 'active',
                display_order: 1,
              },
            ],
          }),
        };
      }
      return { ok: false, json: async () => ({ detail: 'Not found' }) };
    });
    vi.stubGlobal('fetch', fetchMock);

    window.location.hash = '#/projetos';
    const { rerender } = render(<App />);
    expect(await screen.findByText('Projeto Cacheado')).toBeInTheDocument();

    window.location.hash = '#/sobre-nos';
    rerender(<App />);
    expect(
      await screen.findByRole('heading', { level: 1, name: /Sobre a ONG CAINE/i })
    ).toBeInTheDocument();

    window.location.hash = '#/projetos';
    rerender(<App />);
    expect(await screen.findByText('Projeto Cacheado')).toBeInTheDocument();

    const projectCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).includes('/api/v1/projects')
    );
    expect(projectCalls).toHaveLength(1);
  });

  it('prevents stale in-flight GET responses from repopulating cache after clearApiCache', async () => {
    let resolveFirstGet;
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveFirstGet = resolve;
          })
      )
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ items: [{ id: 'fresh', title: 'Atualizado' }] }),
      });
    vi.stubGlobal('fetch', fetchMock);

    const inflightPromise = fetchPublicProjects();
    clearApiCache('/api/v1/projects');

    resolveFirstGet({
      ok: true,
      json: async () => ({ items: [{ id: 'stale', title: 'Antigo' }] }),
    });
    const staleResult = await inflightPromise;
    expect(staleResult.items[0].id).toBe('stale');

    const freshResult = await fetchPublicProjects();
    expect(freshResult.items[0].id).toBe('fresh');
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('deduplicates concurrent fetchFeatureFlags calls and respects prefix boundaries', async () => {
    let resolveFlags;
    const fetchMock = vi.fn().mockImplementation(
      (url) => {
        if (String(url).includes('/api/flags')) {
          return new Promise((resolve) => {
            resolveFlags = resolve;
          });
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({ items: [] }),
        });
      }
    );
    vi.stubGlobal('fetch', fetchMock);

    const f1 = fetchFeatureFlags();
    const f2 = fetchFeatureFlags();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    resolveFlags({
      ok: true,
      json: async () => ({ flags: { 'publications-page': true }, source: 'vercel-flags' }),
    });
    const [r1, r2] = await Promise.all([f1, f2]);
    expect(r1).toEqual(r2);

    await fetchPublicProjects();
    await fetchPublicPublications();
    clearApiCache('/api/v1/project');
    await fetchPublicProjects();
    expect(
      fetchMock.mock.calls.filter(([url]) => String(url) === '/api/v1/projects')
    ).toHaveLength(1);
  });

  it('invalidates transparency summary cache when Pix polling detects succeeded status', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const fetchMock = vi.fn().mockImplementation(async (url, init) => {
      const target = String(url);
      if (target === '/api/v1/transparency/summary') {
        return {
          ok: true,
          json: async () => ({ total_confirmed_donations: 1, total_confirmed_cents: 5000 }),
        };
      }
      if (target === '/api/v1/donations/pix' && init?.method === 'POST') {
        return {
          ok: true,
          json: async () => ({
            donation_id: 'don-poll-1',
            status: 'pending',
            amount_cents: 5000,
            currency: 'brl',
            provider: 'asaas',
            provider_label: 'Asaas Pix',
            pix_copy_paste: '000201POLL',
            qr_image_url: null,
            expires_at: null,
          }),
        };
      }
      if (target === '/api/v1/donations/don-poll-1/status') {
        return { ok: true, json: async () => ({ status: 'succeeded' }) };
      }
      return { ok: false, json: async () => ({ detail: 'Not found' }) };
    });
    vi.stubGlobal('fetch', fetchMock);

    await fetchTransparencySummary();
    render(
      <PreferencesProvider>
        <PixDonationCard />
      </PreferencesProvider>
    );

    await user.type(screen.getByLabelText(/CPF do doador/i), '52998224725');
    await user.type(screen.getByLabelText(/^Nome completo/i), 'Maria Silva');
    await user.click(screen.getByRole('button', { name: /Gerar QR Code Pix/i }));
    expect(await screen.findByLabelText(/Código Pix Copia e Cola/i)).toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(5100);
    expect(await screen.findByText(/Doação confirmada/i)).toBeInTheDocument();

    await fetchTransparencySummary();
    const summaryCalls = fetchMock.mock.calls.filter(
      ([url]) => String(url) === '/api/v1/transparency/summary'
    );
    expect(summaryCalls).toHaveLength(2);
  });

  it('sends cache: no-cache on the next public fetch after clearApiCache invalidation', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [] }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await fetchPublicProjects();
    clearApiCache('/api/v1/projects');
    await fetchPublicProjects();
    await fetchPublicProjects();

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[0][1]).toBeUndefined();
    expect(fetchMock.mock.calls[1][1]).toEqual({ cache: 'no-cache' });
  });

  it('preserves cache: no-cache across global clearApiCache() and failed retries', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ items: [{ id: 'p1', title: 'Inicial' }] }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        json: async () => ({ detail: 'Indisponivel' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ items: [{ id: 'p2', title: 'Atualizado' }] }),
      });
    vi.stubGlobal('fetch', fetchMock);

    await fetchPublicProjects();
    clearApiCache();

    await expect(fetchPublicProjects()).rejects.toThrow();
    const recovered = await fetchPublicProjects();
    expect(recovered.items[0].id).toBe('p2');
    expect(fetchMock.mock.calls[1][1]).toEqual({ cache: 'no-cache' });
    expect(fetchMock.mock.calls[2][1]).toEqual({ cache: 'no-cache' });
  });

  it('keeps cache: no-cache for sibling routes when a parent prefix is invalidated', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [] }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await fetchPublicProjects();
    await fetchPublicPublications();
    clearApiCache('/api/v1');

    await fetchPublicProjects();
    await fetchPublicPublications();

    expect(fetchMock.mock.calls[2][1]).toEqual({ cache: 'no-cache' });
    expect(fetchMock.mock.calls[3][1]).toEqual({ cache: 'no-cache' });
  });

  it('returns cloned cached objects so consumer mutations do not poison memory cache', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ items: [{ id: 'p1', title: 'Original' }] }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const first = await fetchPublicProjects();
    first.items[0].title = 'Mutado localmente';

    const second = await fetchPublicProjects();
    expect(second.items[0].title).toBe('Original');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('caches remote vercel-flags within TTL, never caches fallback, and aligns orgInfo TTL to 60s', async () => {
    vi.useFakeTimers();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ flags: { 'publications-page': true }, source: 'fallback' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ flags: { 'publications-page': false }, source: 'vercel-flags' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ name: 'ONG CAINE' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ name: 'ONG CAINE Atualizada' }),
      });
    vi.stubGlobal('fetch', fetchMock);

    const fallbackFlags = await fetchFeatureFlags();
    expect(fallbackFlags.source).toBe('fallback');

    const remoteFlags1 = await fetchFeatureFlags();
    const remoteFlags2 = await fetchFeatureFlags();
    expect(remoteFlags1.source).toBe('vercel-flags');
    expect(remoteFlags2.flags['publications-page']).toBe(false);
    expect(
      fetchMock.mock.calls.filter(([url]) => String(url) === '/api/flags')
    ).toHaveLength(2);

    const org1 = await fetchOrgInfo();
    expect(org1.name).toBe('ONG CAINE');
    vi.advanceTimersByTime(61_000);
    const org2 = await fetchOrgInfo();
    expect(org2.name).toBe('ONG CAINE Atualizada');
  });

  it('supports background SWR revalidation and cross-tab BroadcastChannel invalidation', async () => {
    vi.useFakeTimers();
    const listeners = [];
    const posted = [];
    class FakeBroadcastChannel {
      constructor(name) {
        this.name = name;
      }
      addEventListener(type, fn) {
        if (type === 'message') listeners.push(fn);
      }
      removeEventListener(type, fn) {
        const idx = listeners.indexOf(fn);
        if (idx >= 0) listeners.splice(idx, 1);
      }
      postMessage(msg) {
        posted.push(msg);
      }
      close() {}
    }
    vi.stubGlobal('BroadcastChannel', FakeBroadcastChannel);

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ total_confirmed_donations: 1, total_confirmed_cents: 1000 }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ total_confirmed_donations: 2, total_confirmed_cents: 2500 }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ total_confirmed_donations: 3, total_confirmed_cents: 4000 }),
      });
    vi.stubGlobal('fetch', fetchMock);

    const first = await fetchTransparencySummary();
    expect(first.total_confirmed_donations).toBe(1);

    // Após janela fresh (15s), serve stale enquanto revalida em background.
    vi.advanceTimersByTime(16_000);
    const stale = await fetchTransparencySummary();
    expect(stale.total_confirmed_donations).toBe(1);
    await vi.advanceTimersByTimeAsync(0);

    const revalidated = await fetchTransparencySummary();
    expect(revalidated.total_confirmed_donations).toBe(2);

    clearApiCache('/api/v1/transparency/summary');
    expect(posted.some((m) => m?.pathPrefix === '/api/v1/transparency/summary')).toBe(true);

    // Simula mensagem de outra aba invalidando transparência
    for (const fn of listeners) {
      fn({ data: { type: 'invalidate', pathPrefix: '/api/v1/transparency/summary' } });
    }
    const afterBroadcast = await fetchTransparencySummary();
    expect(afterBroadcast.total_confirmed_donations).toBe(3);
  });
});
