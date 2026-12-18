// Responsabilidade da pasta: contém testes de componentes, acessibilidade e integração do front-end.
// Responsabilidade deste arquivo: cobre tradução de erros da API e variantes de respostas remotas.

import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  clearApiCache,
  createPixDonation,
  fetchFeatureFlags,
  fetchOrgInfo,
  getTranslatedApiError,
  submitContactMessage,
} from '../services/api';

afterEach(() => {
  clearApiCache('', { reset: true });
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const translations = {
  pix: {
    errMinAmount: 'Valor minimo',
    errMaxAmount: 'Valor maximo',
    errCpf: 'CPF obrigatorio',
    errInvalidCpf: 'CPF invalido',
  },
  contato: {
    errConsent: 'Consentimento',
    errFields: 'Campos invalidos',
  },
  apiErrors: {
    rateLimit: 'Muitas requisicoes',
    unauthorized: 'Nao autorizado',
    unavailable: 'Servico indisponivel',
    generic: 'Erro generico',
  },
};

// Reúne os testes que garantem mensagens amigáveis e respostas seguras em diferentes cenários da API.
describe('API error translation and fallback branches', () => {
  // Confere tradução direta e por inferência para os códigos de negócio conhecidos.
  it('maps explicit and inferred API error codes to translated messages', () => {
    expect(getTranslatedApiError({ code: 'MIN_DONATION_AMOUNT' }, translations)).toBe('Valor minimo');
    expect(getTranslatedApiError({ code: 'MAX_DONATION_AMOUNT' }, translations)).toBe('Valor maximo');
    expect(getTranslatedApiError({ code: 'CPF_REQUIRED' }, translations)).toBe('CPF obrigatorio');
    expect(getTranslatedApiError({ code: 'INVALID_CPF' }, translations)).toBe('CPF invalido');
    expect(getTranslatedApiError({ code: 'LGPD_CONSENT_REQUIRED' }, translations)).toBe('Consentimento');
    expect(getTranslatedApiError({ code: 'INVALID_CONTACT_FIELDS' }, translations)).toBe('Campos invalidos');
    expect(getTranslatedApiError({ code: 'RATE_LIMIT' }, translations)).toBe('Muitas requisicoes');
    expect(getTranslatedApiError({ code: 'UNAUTHORIZED' }, translations)).toBe('Nao autorizado');
    expect(getTranslatedApiError({ code: 'SERVICE_UNAVAILABLE' }, translations)).toBe('Servico indisponivel');

    expect(getTranslatedApiError(new Error('Detalhe amigavel'), translations)).toBe('Detalhe amigavel');
    expect(getTranslatedApiError(new Error('Input should be valid'), translations)).toBe('Erro generico');
  });

  it('infers amount, CPF, LGPD, contact, HTTP and unavailable errors', () => {
    expect(getTranslatedApiError(
      new Error('O valor minimo da doacao'),
      translations
    )).toBe('Valor minimo');
    expect(getTranslatedApiError(
      new Error('O valor maximo permitido'),
      translations
    )).toBe('Valor maximo');
    expect(getTranslatedApiError(
      new Error('CPF obrigatorio'),
      translations
    )).toBe('CPF obrigatorio');
    expect(getTranslatedApiError(
      new Error('Consentimento LGPD necessario'),
      translations
    )).toBe('Consentimento');
    expect(getTranslatedApiError(
      { status: 429, message: 'Muitas requisicoes' },
      translations
    )).toBe('Muitas requisicoes');
  });

  it('returns remote flags, defaults, and fallback flags for response variants', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          flags: { 'publications-page': false, 'asaas-pix-enabled': false },
          source: 'remote',
        }),
      }));
    await expect(fetchFeatureFlags()).resolves.toMatchObject({
      source: 'remote',
      flags: { 'publications-page': false, 'asaas-pix-enabled': false },
    });

    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      json: async () => ({}),
    }));
    await expect(fetchFeatureFlags()).resolves.toMatchObject({
      source: 'fallback',
      flags: { 'asaas-pix-enabled': true },
    });

    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
    await expect(fetchFeatureFlags()).resolves.toMatchObject({
      source: 'fallback',
      flags: { 'publications-page': true, 'food-donation-email': true },
    });
  });

  it('parses string, Pydantic-array, and non-JSON API errors', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 422,
        json: async () => ({ detail: 'CPF invalido' }),
      }));
    await expect(createPixDonation({ amount_cents: 5000 })).rejects.toMatchObject({
      status: 422,
      message: 'CPF invalido',
    });

    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 422,
        json: async () => ({
          detail: [{ loc: ['body', 'amount_cents'], type: 'less_than', msg: 'Value error, valor minimo' }],
        }),
      }));
    await expect(createPixDonation({ amount_cents: 100 })).rejects.toMatchObject({
      code: 'MIN_DONATION_AMOUNT',
      message: 'valor minimo',
    });

    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 503,
        json: async () => { throw new Error('invalid json'); },
      }));
    await expect(submitContactMessage({})).rejects.toMatchObject({
      status: 503,
      code: 'SERVICE_UNAVAILABLE',
    });
  });

  it('returns successful JSON and handles a fallback org response', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ name: 'ONG CAINE', public_email: 'contato@ong.org' }),
      }));
    await expect(fetchOrgInfo()).resolves.toMatchObject({ name: 'ONG CAINE' });

    clearApiCache();
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        json: async () => ({ detail: 'Erro ao carregar' }),
      }));
    await expect(fetchOrgInfo()).rejects.toBeInstanceOf(Error);
  });

  it('encodes path parameters and translates email and idempotency conflict errors', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal('fetch', fetchMock);

    const { fetchDonationStatus, deleteAdminMessage, anonymizeAdminDonation, getTranslatedApiError } =
      await import('../services/api');
    const { TRANSLATIONS } = await import('../i18n/translations');

    await fetchDonationStatus('don/1?x=2');
    await deleteAdminMessage('msg/1', 'k');
    await anonymizeAdminDonation('don/2', 'k');

    expect(fetchMock.mock.calls[0][0]).toContain('/api/v1/donations/don%2F1%3Fx%3D2/status');
    expect(fetchMock.mock.calls[1][0]).toContain('/api/v1/admin/messages/msg%2F1');
    expect(fetchMock.mock.calls[2][0]).toContain('/api/v1/admin/donations/don%2F2/anonymize');

    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce({
          ok: false,
          status: 422,
          json: async () => ({
            detail: [{ loc: ['body', 'donor_email'], type: 'value_error', msg: 'Value error, email invalido' }],
          }),
        })
        .mockResolvedValueOnce({
          ok: false,
          status: 409,
          json: async () => ({ detail: 'Idempotency-Key ja utilizada com parametros diferentes.' }),
        })
    );

    try {
      await createPixDonation({ amount_cents: 5000 });
    } catch (err) {
      expect(getTranslatedApiError(err, TRANSLATIONS['pt-BR'], 'pix')).toMatch(/e-mail válido/i);
    }

    try {
      await createPixDonation({ amount_cents: 5000 });
    } catch (err) {
      expect(getTranslatedApiError(err, TRANSLATIONS['pt-BR'], 'pix')).toMatch(/tentativa/i);
    }
  });

  it('classifies ADMIN_VALIDATION_ERROR and translates admin 422 Pydantic validation errors', async () => {
    const { updateAdminProject } = await import('../services/api');
    const { TRANSLATIONS } = await import('../i18n/translations');
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce({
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
      })
    );

    try {
      await updateAdminProject('p1', { title: 'A' }, 'secret');
      throw new Error('should have thrown');
    } catch (err) {
      expect(err.code).toBe('ADMIN_VALIDATION_ERROR');
      const translated = getTranslatedApiError(err, TRANSLATIONS['pt-BR'], 'projetos');
      expect(translated).not.toMatch(/String should have/i);
      expect(translated).toMatch(/caracteres|inválid/i);
    }
  });
});
