// Responsabilidade da pasta: encapsula comportamentos reutilizáveis baseados em hooks React.
// Responsabilidade deste arquivo: implementa o comportamento relacionado a useHashRoute.

import { useSyncExternalStore } from 'react';

// subscribe: subscribe: realiza a responsabilidade específica definida por sua implementação.
function subscribe(callback) {
  window.addEventListener('hashchange', callback);
  return () => window.removeEventListener('hashchange', callback);
}

// getSnapshot: getSnapshot: realiza a responsabilidade específica definida por sua implementação.
function getSnapshot() {
  return window.location.hash.replace(/^#/, '') || '/';
}

// getServerSnapshot: getServerSnapshot: realiza a responsabilidade específica definida por sua implementação.
function getServerSnapshot() {
  return '/';
}

// Roteamento mínimo baseado em hash (#/contato), sem dependências extras.
// useHashRoute: Observa a rota no hash da URL e retorna a rota atual.
export function useHashRoute() {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
