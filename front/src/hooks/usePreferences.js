// Responsabilidade da pasta: encapsula comportamentos reutilizáveis baseados em hooks React.
// Responsabilidade deste arquivo: implementa o comportamento relacionado a usePreferences.

import { createContext, useContext } from 'react';
import { TRANSLATIONS } from '../i18n/translations';

export const FONT_SCALES = [85, 100, 115, 130];
export const DEFAULT_FONT_SCALE = 100;

export const PreferencesContext = createContext({
  theme: 'light',
  toggleTheme: () => {},
  language: 'pt-BR',
  setLanguage: () => {},
  fontScale: DEFAULT_FONT_SCALE,
  increaseFontScale: () => {},
  decreaseFontScale: () => {},
  resetFontScale: () => {},
  canIncreaseFont: true,
  canDecreaseFont: true,
  t: TRANSLATIONS['pt-BR'],
});

// usePreferences: recebe os dados/props indicados pela assinatura, executa sua responsabilidade e retorna o valor ou elemento React produzido.
export function usePreferences() {
  return useContext(PreferencesContext);
}
