// Responsabilidade da pasta: contém testes de componentes, acessibilidade e integração do front-end.
// Testa a composição global, a navegação e as rotas principais da aplicação.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { render, screen } from '@testing-library/react';
import axe from 'axe-core';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App, { lazyWithRetry } from '../App';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontRoot = path.resolve(__dirname, '../..');

afterEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe('Frontend Entry Point & Navigation', () => {
  it('mounts React root in front/index.html instead of static prototype', () => {
    const html = fs.readFileSync(path.join(frontRoot, 'index.html'), 'utf-8');
    expect(html).toContain('<div id="root"></div>');
    expect(html).toContain('src="/src/main.jsx"');
  });

  it('renders Inicio page by default with accessible landmarks', async () => {
    window.location.hash = '#/';
    const { container } = render(<App />);
    expect(
      screen.getByRole('heading', { level: 1, name: /toda pessoa merece espaço/i })
    ).toBeInTheDocument();

    const results = await axe.run(container, {
      rules: {
        'color-contrast': { enabled: false },
      },
    });
    expect(results.violations).toEqual([]);
  });

  it('navigates via hash route to Como ajudar and Contato', async () => {
    window.location.hash = '#/como-ajudar';
    const { rerender } = render(<App />);
    expect(
      await screen.findByRole('heading', { level: 1, name: /como ajudar/i })
    ).toBeInTheDocument();

    window.location.hash = '#/contato';
    rerender(<App />);
    expect(
      await screen.findByRole('heading', { level: 1, name: /vamos conversar\?/i })
    ).toBeInTheDocument();
  });

  it('reloads once on chunk load failure in lazyWithRetry and rethrows if already retried', async () => {
    const reloadFn = vi.fn();
    const failingLoader = vi.fn().mockRejectedValue(new Error('Failed to fetch dynamically imported module'));

    await expect(lazyWithRetry(failingLoader, { reload: reloadFn })).rejects.toThrow();
    expect(reloadFn).toHaveBeenCalledTimes(1);
    expect(sessionStorage.getItem('ong-caine-chunk-reloaded')).toBe('1');

    await expect(lazyWithRetry(failingLoader, { reload: reloadFn })).rejects.toThrow();
    expect(reloadFn).toHaveBeenCalledTimes(1);
  });
});
