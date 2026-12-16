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

afterEach(() => {
  vi.useRealTimers();
  clearApiCache();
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
    expect(screen.getByRole('heading', { level: 1, name: /Sobre a ONG CAINE/i })).toBeInTheDocument();

    window.location.hash = '#/projetos';
    rerender(<App />);
    expect(await screen.findByText('Projeto Cacheado')).toBeInTheDocument();

    const projectCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).includes('/api/v1/projects')
    );
    expect(projectCalls).toHaveLength(1);
  });
});
