// Configuração central do site da ONG CAINE.
// Todos os links externos e dados de contato ficam aqui.
// TODO: preencher os valores vazios quando os dados oficiais forem fornecidos.

export const ORG = {
  name: 'ONG CAINE',
  tagline: 'ONG CAINE | PCD E TEA',
  slogan: 'Inclusão, acolhimento e oportunidades.',
  location: 'Jaboatão dos Guararapes – PE',
};

export const ROUTES = {
  inicio: '/',
  comoAjudar: '/como-ajudar',
  contato: '/contato',
};

// Itens sem `path` ainda não possuem página: aparecem no menu, mas ficam inativos.
export const NAV_ITEMS = [
  { label: 'Início', path: ROUTES.inicio },
  { label: 'Sobre nós', path: null },
  { label: 'Projetos', path: null },
  { label: 'Como ajudar', path: ROUTES.comoAjudar },
  { label: 'Contato', path: ROUTES.contato },
];

export const SOCIAL = {
  // Perfil informado no index.html enviado.
  instagram: 'https://www.instagram.com/ongcaine/',
  // TODO: número com DDI e DDD, somente dígitos. Ex.: '55819XXXXXXXX'
  whatsapp: '',
  // TODO: URL completa da página. Ex.: 'https://www.facebook.com/<pagina>'
  facebook: '',
};

export const CONTACT = {
  // TODO: informar quando os dados oficiais forem fornecidos.
  phone: '',
  email: '',
  pix: '',
};

export function getWhatsappUrl() {
  const digits = SOCIAL.whatsapp.replace(/\D/g, '');
  return digits ? `https://wa.me/${digits}` : '';
}
