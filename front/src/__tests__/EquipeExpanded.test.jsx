// Responsabilidade da pasta: contém testes de componentes, acessibilidade e integração do front-end.
// Testa o painel da equipe, ações administrativas e acessibilidade.

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

afterEach(() => {
  localStorage.clear();
  vi.unstubAllGlobals();
  window.location.hash = '#/';
});

// Simula endpoints administrativos e mantém listas em memória para testar mutações no painel.
function createAdminFetchMock(overrides = {}) {
  let projectsDb = overrides.projects || [
    {
      id: 'proj-1',
      title: 'Acolhimento CAINE',
      tag: 'Famílias',
      description: 'Escuta ativa e apoio.',
      status: 'active',
      display_order: 1,
    },
  ];
  let pubsDb = overrides.publications || [
    {
      id: 'pub-1',
      title: 'Campanha Inverno',
      category: 'Solidariedade',
      summary: 'Arrecadação de agasalhos.',
      content: 'Detalhes completos da campanha.',
      cover_image_url: '',
      is_published: false,
      published_at: null,
    },
  ];
  let donationsDb = overrides.donations || [
    {
      id: 'don-static',
      amount_cents: 5000,
      currency: 'brl',
      provider: 'static_pix',
      provider_label: 'Pix Direto — Chave da ONG',
      status: 'pending',
      donor_name: 'Carlos',
      donor_doc_masked: '***.***.***-25',
    },
    {
      id: 'don-asaas',
      amount_cents: 10000,
      currency: 'brl',
      provider: 'asaas',
      provider_label: 'Asaas Pix',
      status: 'pending',
      donor_name: 'Ana',
      donor_doc_masked: '***.***.***-11',
    },
  ];

  const systemStatus = overrides.systemStatus || {
    database_mode: 'ephemeral',
    payment_provider: 'asaas',
    asaas_configured: true,
    pix_key_configured: true,
    email_configured: true,
  };

  return vi.fn().mockImplementation(async (url, init) => {
    const target = String(url);
    const method = init?.method || 'GET';

    if (target.includes('/api/flags')) {
      return {
        ok: true,
        json: async () => ({
          flags: { 'publications-page': true, 'food-donation-email': true, 'asaas-pix-enabled': true },
          source: 'fallback',
        }),
      };
    }
    if (target.endsWith('/api/v1/admin/system-status')) {
      return { ok: true, json: async () => systemStatus };
    }
    if (target.endsWith('/api/v1/admin/messages')) {
      return {
        ok: true,
        json: async () => ({
          items: [
            {
              id: 'm1',
              category: 'alimentos',
              sender_name: 'Joana',
              sender_contact_masked: 'jo***@example.org',
              message: 'Doação de 2 cestas básicas',
              lgpd_consent_version: '2026-12',
              lgpd_consent_at: '2026-12-01T10:00:00Z',
              email_notified: true,
              created_at: '2026-12-01T10:00:00Z',
            },
          ],
        }),
      };
    }
    if (target.endsWith('/api/v1/admin/donations')) {
      return { ok: true, json: async () => ({ items: donationsDb }) };
    }
    if (target.endsWith('/api/v1/admin/donations/don-static/reject') && method === 'PATCH') {
      donationsDb = donationsDb.map((d) => (d.id === 'don-static' ? { ...d, status: 'expired' } : d));
      return { ok: true, json: async () => ({ donation_id: 'don-static', status: 'expired' }) };
    }
    if (target.endsWith('/api/v1/admin/donations/don-static/confirm') && method === 'PATCH') {
      donationsDb = donationsDb.map((d) => (d.id === 'don-static' ? { ...d, status: 'succeeded' } : d));
      return { ok: true, json: async () => ({ donation_id: 'don-static', status: 'succeeded' }) };
    }
    if (target.endsWith('/api/v1/admin/donations/don-asaas/sync') && method === 'POST') {
      donationsDb = donationsDb.map((d) => (d.id === 'don-asaas' ? { ...d, status: 'succeeded' } : d));
      return { ok: true, json: async () => ({ donation_id: 'don-asaas', status: 'succeeded' }) };
    }
    if (target.endsWith('/api/v1/admin/projects') && method === 'GET') {
      return { ok: true, json: async () => ({ items: projectsDb }) };
    }
    if (target.endsWith('/api/v1/admin/projects') && method === 'POST') {
      const body = JSON.parse(init.body);
      const created = { id: 'proj-2', ...body };
      projectsDb = [...projectsDb, created];
      return { ok: true, json: async () => created };
    }
    if (target.endsWith('/api/v1/admin/projects/proj-1') && method === 'PATCH') {
      const body = JSON.parse(init.body);
      projectsDb = projectsDb.map((p) => (p.id === 'proj-1' ? { ...p, ...body } : p));
      return { ok: true, json: async () => projectsDb[0] };
    }
    if (target.endsWith('/api/v1/admin/projects/proj-1') && method === 'DELETE') {
      projectsDb = projectsDb.filter((p) => p.id !== 'proj-1');
      return { ok: true, json: async () => ({ deleted: true, id: 'proj-1' }) };
    }
    if (target.endsWith('/api/v1/admin/publications') && method === 'GET') {
      return { ok: true, json: async () => ({ items: pubsDb }) };
    }
    if (target.endsWith('/api/v1/admin/publications') && method === 'POST') {
      const body = JSON.parse(init.body);
      const created = { id: 'pub-2', ...body, published_at: '2026-12-02T12:00:00Z' };
      pubsDb = [created, ...pubsDb];
      return { ok: true, json: async () => created };
    }
    if (target.endsWith('/api/v1/admin/publications/pub-1') && method === 'PATCH') {
      const body = JSON.parse(init.body);
      pubsDb = pubsDb.map((p) => (p.id === 'pub-1' ? { ...p, ...body } : p));
      return { ok: true, json: async () => pubsDb.find((p) => p.id === 'pub-1') };
    }
    if (target.endsWith('/api/v1/admin/publications/pub-1') && method === 'DELETE') {
      pubsDb = pubsDb.filter((p) => p.id !== 'pub-1');
      return { ok: true, json: async () => ({ deleted: true, id: 'pub-1' }) };
    }
    return { ok: false, json: async () => ({ detail: 'Not found' }) };
  });
}

describe('Expanded Equipe Dashboard & Session Persistence', () => {
  it('displays system status banner, accessible tabs, donation sync/reject, email_notified, and CRUD tabs', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', createAdminFetchMock());

    window.location.hash = '#/equipe';
    const { container } = render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));

    expect(await screen.findByText(/Banco efêmero/i)).toBeInTheDocument();
    expect(screen.getByRole('tablist', { name: /Seções do painel da equipe/i })).toBeInTheDocument();

    const tabDonations = screen.getByRole('tab', { name: /Doações Pix/i });
    const tabMessages = screen.getByRole('tab', { name: /Mensagens e Alimentos/i });
    const tabProjects = screen.getByRole('tab', { name: /Projetos/i });
    const tabPublications = screen.getByRole('tab', { name: /Publicações/i });

    expect(tabDonations).toHaveAttribute('aria-selected', 'true');

    await user.click(screen.getByRole('button', { name: /Rejeitar Pix/i }));
    expect(await screen.findByText('expired')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Sincronizar Asaas/i }));
    expect(await screen.findByText('succeeded')).toBeInTheDocument();

    tabDonations.focus();
    await user.keyboard('{ArrowRight}');
    expect(tabMessages).toHaveFocus();
    expect(tabMessages).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText(/E-mail enviado/i)).toBeInTheDocument();

    await user.click(tabProjects);
    expect(tabProjects).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Acolhimento CAINE')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^(Arquivar|Ativar)$/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Ativar$/i })).toBeInTheDocument();
    });

    await user.click(tabPublications);
    expect(tabPublications).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText('Campanha Inverno')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Publicar$/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Ocultar$/i })).toBeInTheDocument();
    });

    const results = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } });
    expect(results.violations).toEqual([]);
  });

  it('executes project and publication create, edit, delete, refresh, and keyboard paths', async () => {
    const user = userEvent.setup();
    const fetchMock = createAdminFetchMock();
    vi.stubGlobal('fetch', fetchMock);

    window.location.hash = '#/equipe';
    render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));
    expect(await screen.findByText(/Banco efêmero/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Confirmar Pix/i }));
    expect(await screen.findByText('succeeded')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Atualizar dados/i }));
    await waitFor(() => {
      expect(screen.getByText('Acolhimento CAINE')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('tab', { name: /Projetos/i }));
    await user.type(screen.getByLabelText(/Título do projeto/i), 'Projeto Cobertura');
    await user.type(screen.getByLabelText(/Categoria \/ Rótulo/i), 'Autonomia');
    await user.type(screen.getByLabelText(/^Descrição$/i), 'Projeto criado para cobrir fluxos.');
    await user.click(screen.getByRole('button', { name: /Adicionar projeto/i }));
    expect(await screen.findByText('Projeto Cobertura')).toBeInTheDocument();

    const editProjectButtons = screen.getAllByRole('button', { name: /^Editar$/i });
    await user.click(editProjectButtons[0]);
    const projectTitle = screen.getByLabelText(/Título do projeto/i);
    await user.clear(projectTitle);
    await user.type(projectTitle, 'Projeto Editado');
    await user.click(screen.getByRole('button', { name: /Salvar projeto/i }));
    expect(await screen.findByText('Projeto Editado')).toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: /^Arquivar$/i })[0]);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Ativar$/i })).toBeInTheDocument();
    });
    await user.click(screen.getAllByRole('button', { name: /^Remover$/i })[0]);
    await user.click(screen.getByRole('button', { name: /^Confirmar$/i }));
    await waitFor(() => {
      expect(screen.queryByText('Projeto Editado')).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole('tab', { name: /Publicações/i }));
    await user.type(screen.getByLabelText(/^Título$/i), 'Publicacao Cobertura');
    await user.type(screen.getByLabelText(/^Categoria$/i), 'Educacao');
    await user.type(screen.getByLabelText(/Resumo/i), 'Resumo da cobertura.');
    await user.type(screen.getByLabelText(/Conteúdo/i), 'Conteudo completo da cobertura.');
    await user.click(screen.getByRole('button', { name: /Nova publicação/i }));
    expect(await screen.findByText('Publicacao Cobertura')).toBeInTheDocument();

    const editPublicationButtons = screen.getAllByRole('button', { name: /^Editar$/i });
    await user.click(editPublicationButtons.at(-1));
    const publicationTitle = screen.getByLabelText(/^Título$/i);
    await user.clear(publicationTitle);
    await user.type(publicationTitle, 'Publicacao Editada');
    await user.click(screen.getByRole('button', { name: /Salvar publicação/i }));
    expect(await screen.findByText('Publicacao Editada')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Ocultar$/i }));
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Publicar$/i })).toBeInTheDocument();
    });
    await user.click(screen.getAllByRole('button', { name: /^Remover$/i }).at(-1));
    await user.click(screen.getByRole('button', { name: /^Confirmar$/i }));
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([url, init]) =>
          String(url).endsWith('/api/v1/admin/publications/pub-1') &&
          init?.method === 'DELETE'
        )
      ).toBe(true);
    });

    const donationsTab = screen.getByRole('tab', { name: /Doações Pix/i });
    donationsTab.focus();
    await user.keyboard('{Home}');
    expect(donationsTab).toHaveAttribute('aria-selected', 'true');
    await user.keyboard('{ArrowLeft}');
    await user.keyboard('{End}');
    expect(screen.getByRole('tab', { name: /Publicações/i })).toHaveAttribute('aria-selected', 'true');
  });

  it('persists admin session in memory across navigation to #/projetos and #/publicacoes and clears on logout', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      createAdminFetchMock({
        systemStatus: {
          database_mode: 'persistent',
          payment_provider: 'asaas',
          asaas_configured: true,
          pix_key_configured: false,
          email_configured: false,
        },
      })
    );

    window.location.hash = '#/equipe';
    const { rerender } = render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));
    expect(await screen.findByText(/Banco persistente ativo/i)).toBeInTheDocument();

    window.location.hash = '#/publicacoes';
    rerender(<App />);
    expect(await screen.findByText(/Gerenciar publicações/i)).toBeInTheDocument();

    window.location.hash = '#/projetos';
    rerender(<App />);
    expect(await screen.findByText(/Gestão rápida de projetos/i)).toBeInTheDocument();

    window.location.hash = '#/equipe';
    rerender(<App />);
    const logoutBtn = await screen.findByRole('button', { name: /Sair com segurança/i });
    await user.click(logoutBtn);

    expect(screen.getByLabelText(/Chave de acesso da equipe/i)).toBeInTheDocument();
    window.location.hash = '#/publicacoes';
    rerender(<App />);
    await waitFor(() => {
      expect(screen.queryByText(/Gerenciar publicações/i)).not.toBeInTheDocument();
    });
  });

  it('aborts admin login after a single 401 failure instead of firing parallel requests', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockImplementation(async (url) => {
      if (String(url).includes('/api/flags')) {
        return {
          ok: true,
          json: async () => ({ flags: { 'publications-page': true }, source: 'fallback' }),
        };
      }
      return {
        ok: false,
        status: 401,
        json: async () => ({ detail: 'Credencial administrativa invalida.' }),
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    window.location.hash = '#/equipe';
    render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'wrong-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/Chave de acesso da equipe inválida/i);
    const adminCalls = fetchMock.mock.calls.filter(([url]) =>
      String(url).includes('/api/v1/admin/')
    );
    expect(adminCalls).toHaveLength(1);
  });

  it('renders blurred placeholder with accessible anonymous badge when donation is_anonymous is true', async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      'fetch',
      createAdminFetchMock({
        donations: [
          {
            id: 'don-anon',
            amount_cents: 7500,
            currency: 'brl',
            provider: 'asaas',
            provider_label: 'Asaas Pix',
            status: 'succeeded',
            donor_name: null,
            is_anonymous: true,
            donor_doc_masked: null,
          },
          {
            id: 'don-named',
            amount_cents: 5000,
            currency: 'brl',
            provider: 'asaas',
            provider_label: 'Asaas Pix',
            status: 'pending',
            donor_name: 'Carlos',
            is_anonymous: false,
            donor_doc_masked: '***.333.444-**',
          },
        ],
      })
    );

    window.location.hash = '#/equipe';
    const { container } = render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));

    expect(await screen.findByText('Carlos')).toBeInTheDocument();
    expect(screen.getByText('***.333.444-**')).toBeInTheDocument();

    const blurredEl = container.querySelector('.pg-donor-blurred');
    expect(blurredEl).toBeInTheDocument();
    expect(blurredEl).toHaveAttribute('aria-hidden', 'true');
    expect(blurredEl).toHaveTextContent(/Nome oculto/i);

    const anonBadge = screen.getByLabelText(/Doador anônimo/i);
    expect(anonBadge).toHaveTextContent(/Anônimo/i);
    expect(blurredEl.closest('[title]')).toHaveAttribute(
      'title',
      expect.stringMatching(/anonimato/i)
    );

    const results = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } });
    expect(results.violations).toEqual([]);
  });

  it('supports LGPD message deletion, donation anonymization, and expired PII purge', async () => {
    const user = userEvent.setup();
    const baseMock = createAdminFetchMock();
    const fetchMock = vi.fn().mockImplementation(async (url, init) => {
      const target = String(url);
      const method = init?.method || 'GET';
      if (target.endsWith('/api/v1/admin/donations/don-static/anonymize') && method === 'PATCH') {
        return {
          ok: true,
          json: async () => ({
            donation_id: 'don-static',
            is_anonymous: true,
            anonymized_at: '2026-12-17T21:20:00Z',
          }),
        };
      }
      if (target.endsWith('/api/v1/admin/messages/m1') && method === 'DELETE') {
        return { ok: true, json: async () => ({ deleted: true, id: 'm1' }) };
      }
      if (target.endsWith('/api/v1/admin/lgpd/purge') && method === 'POST') {
        return {
          ok: true,
          json: async () => ({ messages_deleted: 2, donations_anonymized: 1 }),
        };
      }
      return baseMock(url, init);
    });
    vi.stubGlobal('fetch', fetchMock);

    window.location.hash = '#/equipe';
    const { container } = render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));

    expect(await screen.findByText('Carlos')).toBeInTheDocument();
    const anonButtons = screen.getAllByRole('button', { name: /Anonimizar \(LGPD\)/i });
    await user.click(anonButtons[0]);
    await user.click(screen.getByRole('button', { name: /^Cancelar$/i }));
    expect(screen.getByText('Carlos')).toBeInTheDocument();

    await user.click(screen.getAllByRole('button', { name: /Anonimizar \(LGPD\)/i })[0]);
    await user.click(screen.getByRole('button', { name: /^Confirmar$/i }));
    await waitFor(() => {
      expect(screen.queryByText('Carlos')).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Executar expurgo LGPD/i }));
    expect(await screen.findByText(/Expurgo LGPD concluído: 2/i)).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Mensagens e Alimentos/i }));
    expect(screen.getByText('Joana')).toBeInTheDocument();
    expect(screen.getByText(/v2026-12.*2026/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Excluir \(LGPD\)/i }));
    await user.click(screen.getByRole('button', { name: /^Confirmar$/i }));
    await waitFor(() => {
      expect(screen.queryByText('Joana')).not.toBeInTheDocument();
    });

    const results = await axe.run(container, { rules: { 'color-contrast': { enabled: false } } });
    expect(results.violations).toEqual([]);
  });

  it('does not refetch admin snapshot when switching language on #/equipe', async () => {
    const user = userEvent.setup();
    const fetchMock = createAdminFetchMock();
    vi.stubGlobal('fetch', fetchMock);

    window.location.hash = '#/equipe';
    render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));
    expect(await screen.findByText('Carlos')).toBeInTheDocument();

    const callsBeforeLangChange = fetchMock.mock.calls.filter(([u]) =>
      String(u).includes('/api/v1/admin/')
    ).length;

    await user.selectOptions(screen.getByLabelText(/Idioma/i), 'en');
    expect(await screen.findByRole('heading', { level: 1, name: /Team Dashboard/i })).toBeInTheDocument();

    const callsAfterLangChange = fetchMock.mock.calls.filter(([u]) =>
      String(u).includes('/api/v1/admin/')
    ).length;
    expect(callsAfterLangChange).toBe(callsBeforeLangChange);
  });

  it('displays translated error message when an admin action fails with 422 Pydantic detail', async () => {
    const user = userEvent.setup();
    const baseMock = createAdminFetchMock();
    const fetchMock = vi.fn().mockImplementation(async (url, init) => {
      if (String(url).endsWith('/api/v1/admin/projects') && init?.method === 'POST') {
        return {
          ok: false,
          status: 422,
          json: async () => ({
            detail: [
              {
                loc: ['body', 'title'],
                type: 'string_too_short',
                msg: 'String should have at least 2 characters',
              },
            ],
          }),
        };
      }
      return baseMock(url, init);
    });
    vi.stubGlobal('fetch', fetchMock);

    window.location.hash = '#/equipe';
    render(<App />);

    await user.type(await screen.findByLabelText(/Chave de acesso da equipe/i), 'secret-admin-key');
    await user.click(screen.getByRole('button', { name: /Entrar no painel/i }));
    await user.click(await screen.findByRole('tab', { name: /Projetos/i }));

    await user.type(screen.getByLabelText(/Título do projeto/i), 'AB');
    await user.type(screen.getByLabelText(/Categoria \/ Rótulo/i), 'CD');
    await user.type(screen.getByLabelText(/^Descrição$/i), 'Descricao valida');
    await user.click(screen.getByRole('button', { name: /Adicionar projeto/i }));

    const alert = await screen.findByRole('alert');
    expect(alert.textContent).not.toMatch(/String should have/i);
    expect(alert).toHaveTextContent(/caracteres|inválid/i);
  });
});
