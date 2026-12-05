// Responsabilidade da pasta: contém uma parte organizada do projeto e seus arquivos relacionados.
// Responsabilidade deste arquivo: implementa o comportamento relacionado a main.

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './styles/global.css';
import App from './App.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
