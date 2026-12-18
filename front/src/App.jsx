// Responsabilidade da pasta: integra páginas, provedores globais e componentes compartilhados da interface.
// Responsabilidade deste arquivo: implementa o componente raiz, resolve a rota atual e monta a estrutura da página.

import { Suspense, lazy, useEffect, useRef } from 'react';
import Footer from './components/Footer';
import Header from './components/Header';
import { ROUTES } from './config/siteConfig';
import { AdminAuthProvider } from './context/AdminAuthContext';
import { FeatureFlagsProvider } from './context/FeatureFlagsContext';
import { PreferencesProvider } from './context/PreferencesContext';
import { useHashRoute } from './hooks/useHashRoute';
import { usePreferences } from './hooks/usePreferences';
import Inicio from './pages/Inicio';

const CHUNK_RELOAD_STORAGE_KEY = 'ong-caine-chunk-reloaded';

// lazyWithRetry: Carrega módulo de rota sob demanda e recarrega a página uma única vez se o hash do chunk expirar após deploy.
// eslint-disable-next-line react-refresh/only-export-components
export async function lazyWithRetry(loader, { reload = () => window.location.reload() } = {}) {
  try {
    const mod = await loader();
    try {
      sessionStorage.removeItem(CHUNK_RELOAD_STORAGE_KEY);
    } catch {
      // Ignore Web Storage access errors
    }
    return mod;
  } catch (err) {
    let alreadyReloaded = false;
    try {
      alreadyReloaded = sessionStorage.getItem(CHUNK_RELOAD_STORAGE_KEY) === '1';
      if (!alreadyReloaded) {
        sessionStorage.setItem(CHUNK_RELOAD_STORAGE_KEY, '1');
      }
    } catch {
      // Ignore Web Storage access errors
    }
    if (!alreadyReloaded) {
      reload();
    }
    throw err;
  }
}

const SobreNos = lazy(() => lazyWithRetry(() => import('./pages/SobreNos')));
const Projetos = lazy(() => lazyWithRetry(() => import('./pages/Projetos')));
const Publicacoes = lazy(() => lazyWithRetry(() => import('./pages/Publicacoes')));
const Transparencia = lazy(() => lazyWithRetry(() => import('./pages/Transparencia')));
const ComoAjudar = lazy(() => lazyWithRetry(() => import('./pages/ComoAjudar')));
const Contato = lazy(() => lazyWithRetry(() => import('./pages/Contato')));
const Privacidade = lazy(() => lazyWithRetry(() => import('./pages/Privacidade')));
const Equipe = lazy(() => lazyWithRetry(() => import('./pages/Equipe')));

const PAGES = {
  [ROUTES.inicio]: { Component: Inicio, key: 'inicio' },
  [ROUTES.sobreNos]: { Component: SobreNos, key: 'sobreNos' },
  [ROUTES.projetos]: { Component: Projetos, key: 'projetos' },
  [ROUTES.publicacoes]: { Component: Publicacoes, key: 'publicacoes' },
  [ROUTES.transparencia]: { Component: Transparencia, key: 'transparencia' },
  [ROUTES.comoAjudar]: { Component: ComoAjudar, key: 'comoAjudar' },
  [ROUTES.contato]: { Component: Contato, key: 'contato' },
  [ROUTES.privacidade]: { Component: Privacidade, key: 'privacidade' },
  [ROUTES.equipe]: { Component: Equipe, key: 'equipe' },
};

// AppShell: Resolve a rota atual, atualiza o título/acessibilidade e renderiza cabeçalho, página e rodapé.
function AppShell() {
  const route = useHashRoute();
  const { t } = usePreferences();
  const currentPath = PAGES[route] ? route : ROUTES.inicio;
  const { Component: Page, key: routeKey } = PAGES[currentPath];
  const pageTitle = t.titles[routeKey] || t.titles.inicio;
  const mainRef = useRef(null);
  const initialRenderRef = useRef(true);

  useEffect(() => {
    document.title = pageTitle;
    window.scrollTo({ top: 0, behavior: 'auto' });
    if (initialRenderRef.current) {
      initialRenderRef.current = false;
      return;
    }
    mainRef.current?.focus();
  }, [currentPath, pageTitle]);

  return (
    <>
      <a className="skip-link" href="#conteudo-principal">
        {t.skipLink}
      </a>
      <div className="sr-only" aria-live="polite">
        {pageTitle}
      </div>
      <Header currentPath={currentPath} />
      <main id="conteudo-principal" tabIndex={-1} ref={mainRef}>
        <Suspense
          fallback={
            <section className="pg-section">
              <div className="container">
                <p className="pg-empty" role="status">
                  {t.transparencia.loading}
                </p>
              </div>
            </section>
          }
        >
          <Page />
        </Suspense>
      </main>
      <Footer />
    </>
  );
}

// App: Componente raiz que monta os provedores globais e a estrutura principal da página.
export default function App() {
  return (
    <PreferencesProvider>
      <FeatureFlagsProvider>
        <AdminAuthProvider>
          <AppShell />
        </AdminAuthProvider>
      </FeatureFlagsProvider>
    </PreferencesProvider>
  );
}
