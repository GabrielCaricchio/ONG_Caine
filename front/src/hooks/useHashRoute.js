// Responsabilidade da pasta: encapsula comportamentos reutilizáveis baseados em hooks React.
// Responsabilidade deste arquivo: implementa o comportamento relacionado a useHashRoute.

import { useSyncExternalStore } from 'react';

// subscribe: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
function subscribe(callback) {
  window.addEventListener('hashchange', callback);
  return () => window.removeEventListener('hashchange', callback);
}

// getSnapshot: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
function getSnapshot() {
  return window.location.hash.replace(/^#/, '') || '/';
}

// getServerSnapshot: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
function getServerSnapshot() {
  return '/';
}

// Roteamento mínimo baseado em hash (#/contato), sem dependências extras.
// useHashRoute: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
export function useHashRoute() {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
