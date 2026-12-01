import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { describe, expect, it, vi } from 'vitest';
import ComoAjudar from '../pages/ComoAjudar';

describe('Pix Donation Flow on ComoAjudar', () => {
  it('validates CPF and submits Pix donation to backend, rendering QR code and copy-paste', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        donation_id: 'don-123',
        status: 'pending',
        amount_cents: 5000,
        currency: 'brl',
        provider: 'stripe',
        pix_copy_paste: '000201PIXTESTCODE',
        qr_image_url: null,
        expires_at: '2030-01-01T00:00:00Z',
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = render(<ComoAjudar />);

    await user.click(screen.getByRole('button', { name: /R\$\s*50/i }));
    await user.type(screen.getByLabelText(/CPF do doador/i), '52998224725');
    await user.type(screen.getByLabelText(/Nome/i), 'Maria Silva');
    await user.type(screen.getByLabelText(/E-mail/i), 'maria@example.org');
    await user.click(screen.getByRole('button', { name: /Gerar QR Code Pix/i }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain('/api/v1/donations/pix');
    expect(init.method).toBe('POST');
    expect(init.headers['Idempotency-Key']).toBeTruthy();
    expect(JSON.parse(init.body)).toMatchObject({
      amount_cents: 5000,
      donor_cpf: '52998224725',
      donor_name: 'Maria Silva',
      donor_email: 'maria@example.org',
    });

    expect(await screen.findByLabelText(/Código Pix Copia e Cola/i)).toHaveValue(
      '000201PIXTESTCODE'
    );
    expect(screen.getByRole('button', { name: /Copiar código Pix/i })).toBeInTheDocument();

    const results = await axe.run(container, {
      rules: { 'color-contrast': { enabled: false } },
    });
    expect(results.violations).toEqual([]);
    vi.unstubAllGlobals();
  });

  it('shows accessible validation error when CPF has fewer than 11 digits', async () => {
    const user = userEvent.setup();
    render(<ComoAjudar />);

    await user.type(screen.getByLabelText(/CPF do doador/i), '123');
    await user.click(screen.getByRole('button', { name: /Gerar QR Code Pix/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/11 dígitos/i);
  });

  it('formats CPF visually with dots and dash, limits to 11 digits, and sends clean digits on submit', async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        donation_id: 'don-mask',
        status: 'pending',
        amount_cents: 5000,
        currency: 'brl',
        provider: 'stripe',
        pix_copy_paste: '000201PIXMASK',
        qr_image_url: null,
        expires_at: '2030-01-01T00:00:00Z',
      }),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<ComoAjudar />);
    const cpfInput = screen.getByLabelText(/CPF do doador/i);

    await user.type(cpfInput, '1234');
    expect(cpfInput).toHaveValue('123.4');

    await user.type(cpfInput, '567');
    expect(cpfInput).toHaveValue('123.456.7');

    await user.type(cpfInput, '8901999');
    expect(cpfInput).toHaveValue('123.456.789-01');
    expect(screen.getByText(/11\/11/)).toBeInTheDocument();

    await user.clear(cpfInput);
    await user.type(cpfInput, '52998224725');
    expect(cpfInput).toHaveValue('529.982.247-25');

    await user.click(screen.getByRole('button', { name: /Gerar QR Code Pix/i }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0];
    expect(JSON.parse(init.body).donor_cpf).toBe('52998224725');
    vi.unstubAllGlobals();
  });
});
