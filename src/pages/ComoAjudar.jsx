import { ROUTES } from '../config/siteConfig';
import '../styles/como-ajudar.css';

const STEPS = [
  {
    title: 'Escolha como ajudar',
    text: 'Alimentos ou uma contribuição em dinheiro: cada gesto importa.',
  },
  {
    title: 'Converse com a equipe',
    text: 'Confirme as necessidades atuais e as orientações para doar.',
  },
  {
    title: 'Faça sua contribuição',
    text: 'Combine a entrega dos alimentos ou a forma de doação em dinheiro.',
  },
];

export default function ComoAjudar() {
  const scrollToWays = () => {
    document
      .getElementById('formas-de-contribuir')
      ?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <main>
      <section className="ca-hero">
        <div className="container">
          <p className="ca-hero__eyebrow">
            <span className="eyebrow">Solidariedade que acolhe</span>
          </p>
          <h1 className="ca-hero__title">Como ajudar</h1>
          <p className="ca-hero__subtitle">
            Sua doação se transforma em cuidado e inclusão.
          </p>
          <p className="ca-hero__text">
            A ONG CAINE aceita doações de alimentos e de dinheiro. Com o seu apoio,
            fortalecemos o acolhimento às pessoas com deficiência, pessoas com TEA e
            seus cuidadores.
          </p>
          <button type="button" className="btn btn--navy" onClick={scrollToWays}>
            Conheça as formas de doar
          </button>
        </div>
      </section>

      <section className="ca-ways" id="formas-de-contribuir">
        <div className="container">
          <p className="eyebrow">Formas de contribuir</p>
          <h2 className="ca-section-title">Duas formas de fazer a diferença</h2>
          <p className="ca-section-subtitle">
            Escolha como você pode apoiar a ONG CAINE.
          </p>

          <div className="ca-cards">
            <article className="ca-card ca-card--food">
              <span className="ca-card__number">01</span>
              <h3 className="ca-card__title">Doações de alimentos</h3>
              <p className="ca-card__text">
                Doe alimentos e ajude a fortalecer a rede de solidariedade e apoio às
                famílias.
              </p>
              <p className="ca-card__label">Antes de doar</p>
              <p className="ca-card__hint">
                Consulte a equipe sobre os itens necessários e combine como realizar a
                entrega.
              </p>
              <a className="btn btn--red" href={`#${ROUTES.contato}`}>
                Quero doar alimentos
              </a>
            </article>

            <article className="ca-card ca-card--money">
              <span className="ca-card__number">02</span>
              <h3 className="ca-card__title">Doações em dinheiro</h3>
              <p className="ca-card__text">
                Contribuições financeiras também são bem-vindas para apoiar a
                continuidade do nosso trabalho.
              </p>
              <p className="ca-card__label">Como contribuir</p>
              <p className="ca-card__hint">
                Fale com a ONG para receber as orientações e os dados oficiais para sua
                doação.
              </p>
              <a className="btn btn--blue" href={`#${ROUTES.contato}`}>
                Quero contribuir em dinheiro
              </a>
            </article>
          </div>
        </div>
      </section>

      <section className="ca-steps">
        <div className="container">
          <div className="ca-steps__head">
            <p className="eyebrow">Doe com carinho e segurança</p>
            <h2 className="ca-section-title">Como fazer sua doação</h2>
          </div>

          <ol className="ca-steps__list">
            {STEPS.map((step, index) => (
              <li key={step.title} className="ca-step">
                <span className="ca-step__number">{index + 1}</span>
                <h3 className="ca-step__title">{step.title}</h3>
                <p className="ca-step__text">{step.text}</p>
              </li>
            ))}
          </ol>

          <p className="ca-steps__note">
            Para sua segurança, confirme sempre os dados e as orientações diretamente
            com a ONG.
          </p>
        </div>
      </section>

      <section className="ca-cta">
        <div className="container ca-cta__inner">
          <div>
            <h2 className="ca-cta__title">Juntos, fazemos o cuidado continuar.</h2>
            <p className="ca-cta__text">
              Seu apoio fortalece a inclusão e o acolhimento de pessoas com deficiência,
              pessoas com TEA e seus cuidadores.
            </p>
          </div>
          <a className="btn btn--red" href={`#${ROUTES.contato}`}>
            Entre em contato
          </a>
        </div>
      </section>
    </main>
  );
}
