import { useEffect } from 'react';
import Header from './components/Header';
import Footer from './components/Footer';
import Inicio from './pages/Inicio';
import ComoAjudar from './pages/ComoAjudar';
import Contato from './pages/Contato';
import { ROUTES } from './config/siteConfig';
import { useHashRoute } from './hooks/useHashRoute';

const PAGES = {
  [ROUTES.inicio]: Inicio,
  [ROUTES.comoAjudar]: ComoAjudar,
  [ROUTES.contato]: Contato,
};

export default function App() {
  const route = useHashRoute();
  // Rotas desconhecidas caem na página "Início".
  const currentPath = PAGES[route] ? route : ROUTES.inicio;
  const Page = PAGES[currentPath];

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [currentPath]);

  return (
    <>
      <Header currentPath={currentPath} />
      <Page />
      <Footer />
    </>
  );
}
