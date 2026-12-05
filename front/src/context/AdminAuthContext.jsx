// Responsabilidade da pasta: gerencia estados compartilhados por meio de React Context.
// Responsabilidade deste arquivo: implementa o comportamento relacionado a AdminAuthContext.

import { createContext, useCallback, useContext, useMemo, useState } from 'react';

const AdminAuthContext = createContext({
  adminKey: '',
  isAdmin: false,
  setSessionAdminKey: () => {},
  clearAdminSession: () => {},
});

/**
 * In-memory administrative session provider (never persisted to Web Storage).
 */
// AdminAuthProvider: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
export function AdminAuthProvider({ children }) {
  const [adminKey, setAdminKey] = useState('');

  const setSessionAdminKey = useCallback((rawKey) => {
    const trimmed = typeof rawKey === 'string' ? rawKey.trim() : '';
    setAdminKey(trimmed);
  }, []);

  const clearAdminSession = useCallback(() => {
    setAdminKey('');
  }, []);

  const value = useMemo(
    () => ({
      adminKey,
      isAdmin: Boolean(adminKey),
      setSessionAdminKey,
      clearAdminSession,
    }),
    [adminKey, setSessionAdminKey, clearAdminSession]
  );

  return <AdminAuthContext.Provider value={value}>{children}</AdminAuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
// useAdminAuth: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
export function useAdminAuth() {
  return useContext(AdminAuthContext);
}
