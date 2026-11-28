import { ROUTES, SOCIAL } from '../config/siteConfig';

/* Página "Início" em um único arquivo: marcação + estilos (escopo .in-*).
   As cores usam as variáveis de global.css, com valores de reserva. */

const css = `
.in-page { color: var(--text, #1c3358); }

.in-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 14px;
  min-height: 50px; padding: 0 30px; border: 0; border-radius: 999px;
  font-family: inherit; font-size: .95rem; font-weight: 700; line-height: 1; color: #fff; cursor: pointer;
  transition: filter .2s ease, transform .2s ease;
}
.in-btn:hover { filter: brightness(1.08); transform: translateY(-1px); }
.in-btn--navy { background: var(--navy, #0b2a5b); }
.in-btn--red { background: var(--red, #e8203a); }

.in-kicker {
  font-size: .75rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
  color: var(--blue, #1a4a94);
}
.in-page em { font-style: normal; color: var(--red, #e8203a); }
.in-link {
  display: inline-flex; align-items: center; gap: 10px; padding-bottom: 4px;
  font-size: .9rem; font-weight: 700; color: var(--navy, #0b2a5b);
  border: 0; border-bottom: 2px solid var(--red, #e8203a); background: none;
  font-family: inherit; cursor: pointer;
}
.in-link:hover { color: var(--red, #e8203a); }

/* ---------- Hero ---------- */
.in-hero {
  position: relative; overflow: hidden;
  background: linear-gradient(135deg, #f4f8ff 0%, #e6eefc 100%);
  padding: clamp(48px, 6vw, 80px) 0 120px;
}
.in-hero__grid {
  display: grid; grid-template-columns: 1.05fr .95fr; align-items: center;
  gap: clamp(24px, 4vw, 64px);
}
.in-hero__eyebrow { display: flex; align-items: center; gap: 20px; }
.in-hero__eyebrow::before {
  content: ''; width: 56px; height: 6px; border-radius: 6px; background: var(--red, #e8203a);
}
.in-hero__title {
  margin: 28px 0 22px; max-width: 620px;
  font-size: clamp(2.4rem, 4.6vw, 3.8rem); font-weight: 800; line-height: 1.1;
  letter-spacing: -.025em; color: var(--navy, #0b2a5b);
}
.in-hero__text { max-width: 480px; font-size: 1.05rem; line-height: 1.7; }
.in-hero__actions { display: flex; align-items: center; flex-wrap: wrap; gap: 22px 28px; margin-top: 36px; }
.in-hero__note { display: flex; align-items: center; gap: 12px; margin-top: 44px; font-size: .8rem; line-height: 1.5; color: var(--text-muted, #5a6b86); }
.in-hero__note strong { color: var(--navy, #0b2a5b); font-size: .85rem; }
.in-hero__pin {
  display: grid; place-items: center; width: 36px; height: 36px; border-radius: 50%;
  background: #fff; color: var(--red, #e8203a);
}
.in-hero__bottom {
  position: absolute; left: 0; right: 0; bottom: 24px;
}
.in-hero__bottom-inner {
  display: flex; justify-content: space-between; gap: 16px; padding-top: 16px;
  border-top: 1px solid rgba(26, 74, 148, .18);
  font-size: .75rem; color: var(--text-muted, #5a6b86);
}
.in-hero__cue { font-weight: 700; letter-spacing: .1em; color: var(--blue, #1a4a94); }

/* Ilustração */
.in-art { position: relative; max-width: 480px; width: 100%; margin-inline: auto; }
.in-art svg { width: 100%; height: auto; }
.in-art__label {
  position: absolute; display: flex; align-items: center; gap: 8px;
  padding: 10px 14px; border-radius: 999px; background: #fff;
  border: 1px solid var(--border, #e3e9f2);
  font-size: .72rem; font-weight: 700; color: var(--navy, #0b2a5b); white-space: nowrap;
}
.in-art__label i { width: 8px; height: 8px; border-radius: 50%; background: var(--red, #e8203a); }
.in-art__label--top { top: 14%; left: -4%; }
.in-art__label--bottom { bottom: 14%; right: -4%; }

/* ---------- Seções ---------- */
.in-section { padding: clamp(56px, 7vw, 104px) 0; scroll-margin-top: 88px; }
.in-title {
  font-size: clamp(1.9rem, 3.4vw, 2.8rem); font-weight: 800; line-height: 1.2;
  letter-spacing: -.02em; color: var(--navy, #0b2a5b);
}

.in-intro { background: #fff; }
.in-intro__grid { display: grid; grid-template-columns: 1fr 1fr; gap: clamp(32px, 6vw, 96px); align-items: center; margin-top: 28px; }
.in-intro__copy p, .in-values__head p, .in-join__copy > p {
  font-size: 1rem; line-height: 1.75; margin-bottom: 16px;
}
.in-intro__copy .in-link { margin-top: 10px; }

.in-values { background: var(--bg-soft, #f3f6fb); }
.in-values__head {
  display: grid; grid-template-columns: 1.1fr .9fr; gap: clamp(24px, 6vw, 96px);
  align-items: end; margin: 28px 0 48px;
}
.in-values__head p { max-width: 420px; margin: 0; }
.in-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: clamp(16px, 2vw, 28px); }
.in-card { position: relative; padding: 32px 30px 36px; border-radius: 28px; min-height: 270px; }
.in-card--pink { background: var(--pink-soft, #fce8ea); }
.in-card--blue { background: var(--blue-soft, #e8effa); }
.in-card--white { background: #fff; border: 1px solid var(--border, #e3e9f2); }
.in-card__num { position: absolute; top: 28px; right: 30px; font-size: .9rem; font-weight: 700; color: var(--text-muted, #5a6b86); }
.in-card__icon {
  display: grid; place-items: center; width: 52px; height: 52px; border-radius: 14px; background: #fff;
}
.in-card--white .in-card__icon { background: var(--blue-soft, #e8effa); }
.in-card h3 { margin: 36px 0 12px; font-size: 1.4rem; font-weight: 800; color: var(--navy, #0b2a5b); }
.in-card p { font-size: .95rem; line-height: 1.65; max-width: 300px; }

.in-quote {
  position: relative; overflow: hidden; text-align: center; color: #fff;
  background: linear-gradient(120deg, #0d3270 0%, #0b2a5b 55%, #071d44 100%);
  padding: clamp(56px, 7vw, 96px) 0;
}
.in-quote blockquote {
  margin: 0 auto; max-width: 780px; font-size: clamp(1.6rem, 3.4vw, 2.6rem);
  font-weight: 800; line-height: 1.3; letter-spacing: -.015em;
}
.in-quote__mark {
  display: block; margin-bottom: 8px; font-size: 5rem; line-height: .6; font-weight: 800; color: var(--red, #e8203a);
}

.in-join { background: #fff; }
.in-join__grid { display: grid; grid-template-columns: .9fr 1.1fr; gap: clamp(32px, 8vw, 128px); align-items: center; }
.in-join__circle {
  position: relative; display: grid; place-items: center; width: min(320px, 80vw); aspect-ratio: 1;
  margin-inline: auto; border-radius: 50%; background: var(--blue-soft, #e8effa);
}
.in-join__circle svg { width: 46%; height: auto; }
.in-join__caption {
  position: absolute; bottom: 14%; left: 0; right: 0; text-align: center;
  font-size: .68rem; font-weight: 800; letter-spacing: .16em; line-height: 1.6; color: var(--blue, #1a4a94);
}
.in-join__dot { position: absolute; border-radius: 50%; }
.in-join__copy .in-title { margin: 18px 0 20px; max-width: 480px; }
.in-join__copy > p { max-width: 460px; }
.in-join__copy .in-btn { margin-top: 14px; }

.in-insta { background: var(--bg-soft, #f3f6fb); padding: 28px 0; }
.in-insta__inner { display: flex; align-items: center; justify-content: space-between; gap: 20px; }
.in-insta__who { display: flex; align-items: center; gap: 16px; }
.in-insta__icon { display: grid; place-items: center; width: 48px; height: 48px; border-radius: 50%; background: #fff; }
.in-insta strong { display: block; color: var(--navy, #0b2a5b); font-size: 1rem; }
.in-insta small { display: block; margin-top: 2px; font-size: .85rem; color: var(--text-muted, #5a6b86); }
.in-insta__handle { font-weight: 700; color: var(--navy, #0b2a5b); white-space: nowrap; }
.in-insta__handle:hover { color: var(--red, #e8203a); }

/* ---------- Responsivo ---------- */
@media (max-width: 900px) {
  .in-hero { padding-bottom: 110px; }
  .in-hero__grid, .in-intro__grid, .in-values__head, .in-join__grid { grid-template-columns: 1fr; }
  .in-values__head { align-items: start; gap: 16px; }
  .in-cards { grid-template-columns: 1fr; }
  .in-card { min-height: 0; }
  .in-card p, .in-values__head p { max-width: none; }
  .in-art__label--top { left: 0; }
  .in-art__label--bottom { right: 0; }
  .in-join__art { order: 2; }
}
@media (max-width: 600px) {
  .in-hero__eyebrow { gap: 14px; }
  .in-hero__eyebrow::before { width: 40px; }
  .in-hero__actions { flex-direction: column; align-items: stretch; }
  .in-hero__actions .in-btn { width: 100%; }
  .in-hero__actions .in-link { align-self: flex-start; }
  .in-hero__bottom-inner { flex-direction: column; gap: 6px; }
  .in-join__copy .in-btn { width: 100%; }
  .in-insta__inner { flex-direction: column; align-items: flex-start; }
}
@media (prefers-reduced-motion: reduce) { .in-btn { transition: none; } }
`;

const ARROW_UP_RIGHT = 'M7 17 17 7M8 7h9v9';
const ARROW_DOWN = 'M12 5v14m0 0-6-6m6 6 6-6';

function Icon({ path, size = 18, stroke = 'currentColor' }) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke={stroke}
      strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}

const HEART = 'M12 20.5C6 16.5 3 13 3 9.2 3 6.6 5 4.8 7.3 4.8c1.7 0 3.4 1 4.7 3 1.3-2 3-3 4.7-3C19 4.8 21 6.6 21 9.2c0 3.8-3 7.3-9 11.3z';
const SPARKLE = 'M12 3v6m0 6v6M3 12h6m6 0h6M6 6l3 3m6 6 3 3m0-12-3 3m-6 6-3 3';

function HeroArt() {
  return (
    <div className="in-art">
      <svg viewBox="0 0 480 520" role="img"
        aria-label="Ilustração de um adulto e duas crianças em um jardim, lado a lado">
        <path d="M0 520V240C0 107 107 0 240 0s240 107 240 240v280z" fill="#dce8fb" />
        <circle cx="352" cy="118" r="42" fill="#e8203a" opacity=".92" />
        <g fill="#fff" opacity=".95">
          <ellipse cx="110" cy="130" rx="40" ry="12" />
          <ellipse cx="132" cy="120" rx="22" ry="14" />
          <ellipse cx="384" cy="210" rx="30" ry="9" />
        </g>
        <path d="M-20 420C80 360 200 370 300 410s150 20 200-10V520H-20z" fill="#b7cdf1" />
        {/* crianças e adulto */}
        <g>
          <circle cx="122" cy="330" r="25" fill="#1a4a94" />
          <rect x="92" y="358" width="60" height="110" rx="28" fill="#1a4a94" />
          <circle cx="358" cy="326" r="25" fill="#e8203a" />
          <rect x="328" y="354" width="60" height="114" rx="28" fill="#e8203a" />
          <path d="M205 334 152 378M275 334l55 40" stroke="#0b2a5b" strokeWidth="16" strokeLinecap="round" />
          <circle cx="240" cy="262" r="33" fill="#0b2a5b" />
          <rect x="196" y="302" width="88" height="170" rx="42" fill="#0b2a5b" />
        </g>
        <path d="M0 452C120 424 360 424 480 452V520H0z" fill="#1a4a94" />
        <g transform="translate(60 468)" fill="#fff" opacity=".9">
          <circle r="6" /><circle cx="12" cy="-6" r="6" /><circle cx="24" r="6" />
        </g>
        <g transform="translate(400 470)" fill="#fff" opacity=".9">
          <circle r="5" /><circle cx="10" cy="-5" r="5" /><circle cx="20" r="5" />
        </g>
      </svg>
      <span className="in-art__label in-art__label--top"><i />cada jeito de ser importa</span>
      <span className="in-art__label in-art__label--bottom"><i />juntos, vamos mais longe</span>
    </div>
  );
}

const VALUES = [
  {
    num: '01', tone: 'pink', icon: HEART, color: '#e8203a', title: 'Acolhimento',
    text: 'Escuta atenta e respeito à singularidade de cada criança e de quem caminha ao seu lado.',
  },
  {
    num: '02', tone: 'blue', icon: SPARKLE, color: '#1a4a94', title: 'Desenvolvimento',
    text: 'Incentivo às descobertas, à autonomia e às possibilidades que florescem no próprio tempo.',
  },
  {
    num: '03', tone: 'white', icon: ARROW_UP_RIGHT, color: '#0b2a5b', title: 'Inclusão',
    text: 'Mais participação e pertencimento nos espaços onde a vida acontece: juntos, sem deixar ninguém para trás.',
  },
];

function scrollToId(id) {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function ExternalLink({ href, className, children }) {
  const hasLink = Boolean(href);
  return (
    <a
      className={className}
      href={hasLink ? href : undefined}
      target={hasLink ? '_blank' : undefined}
      rel={hasLink ? 'noopener noreferrer' : undefined}
      aria-disabled={hasLink ? undefined : 'true'}
    >
      {children}
    </a>
  );
}

export default function Inicio() {
  return (
    <main className="in-page">
      <style>{css}</style>

      <section className="in-hero" id="inicio">
        <div className="container in-hero__grid">
          <div>
            <p className="in-hero__eyebrow">
              <span className="in-kicker">Cuidado, inclusão e possibilidades</span>
            </p>
            <h1 className="in-hero__title">
              Toda pessoa merece espaço para <em>florescer.</em>
            </h1>
            <p className="in-hero__text">
              Acreditamos em um mundo onde cada criança é acolhida por inteiro — com
              respeito às suas singularidades e apoio para descobrir tudo o que pode ser.
            </p>
            <div className="in-hero__actions">
              <button type="button" className="in-btn in-btn--navy" onClick={() => scrollToId('sobre')}>
                Conheça a CAINE <Icon path={ARROW_DOWN} />
              </button>
              <ExternalLink className="in-link" href={SOCIAL.instagram}>
                Acompanhe nosso trabalho <Icon path={ARROW_UP_RIGHT} size={16} />
              </ExternalLink>
            </div>
            <div className="in-hero__note">
              <span className="in-hero__pin">
                <Icon path="M12 21s7-6.1 7-11.5A7 7 0 0 0 5 9.5C5 14.9 12 21 12 21zM12 12a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z" size={18} />
              </span>
              <span>
                Jaboatão dos Guararapes
                <br />
                <strong>Pernambuco, Brasil</strong>
              </span>
            </div>
          </div>

          <HeroArt />
        </div>

        <div className="in-hero__bottom">
          <div className="container in-hero__bottom-inner">
            <span>Um lugar de encontro, apoio e pertencimento</span>
            <span className="in-hero__cue">DESÇA PARA CONHECER ↓</span>
          </div>
        </div>
      </section>

      <section className="in-section in-intro" id="sobre">
        <div className="container">
          <p className="in-kicker">01 / Quem somos</p>
          <div className="in-intro__grid">
            <h2 className="in-title">
              Inclusão começa quando <em>alguém acredita.</em>
            </h2>
            <div className="in-intro__copy">
              <p>
                A CAINE — Centro de Apoio e Integração — é uma organização dedicada a
                acolher crianças com deficiência e suas famílias. Nosso trabalho parte de
                uma ideia simples: cada pessoa tem seu próprio ritmo, sua própria voz e
                muito a oferecer.
              </p>
              <p>
                Com cuidado e presença, queremos ajudar a construir caminhos de
                participação, autonomia e convivência.
              </p>
              <ExternalLink className="in-link" href={SOCIAL.instagram}>
                Conheça mais sobre a CAINE <Icon path={ARROW_UP_RIGHT} size={16} />
              </ExternalLink>
            </div>
          </div>
        </div>
      </section>

      <section className="in-section in-values" id="atuacao">
        <div className="container">
          <p className="in-kicker">02 / O que nos move</p>
          <div className="in-values__head">
            <h2 className="in-title">
              Um cuidado que <em>vê a pessoa inteira.</em>
            </h2>
            <p>
              Mais do que olhar para diagnósticos, queremos reconhecer histórias,
              potências e o que cada criança precisa para participar do mundo.
            </p>
          </div>
          <div className="in-cards">
            {VALUES.map((item) => (
              <article key={item.title} className={`in-card in-card--${item.tone}`}>
                <span className="in-card__num">{item.num}</span>
                <span className="in-card__icon">
                  <Icon path={item.icon} size={24} stroke={item.color} />
                </span>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="in-quote">
        <div className="container">
          <span className="in-quote__mark" aria-hidden="true">“</span>
          <blockquote>
            Quando acolhemos as diferenças,
            <br />
            todo mundo cresce junto.
          </blockquote>
        </div>
      </section>

      <section className="in-section in-join" id="participar">
        <div className="container in-join__grid">
          <div className="in-join__art">
            <div className="in-join__circle" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="#e8203a">
                <path d={HEART} />
              </svg>
              <span className="in-join__caption">
                CUIDADO QUE
                <br />
                TRANSFORMA
              </span>
              <span className="in-join__dot" style={{ top: '12%', right: '16%', width: 18, height: 18, background: '#1a4a94' }} />
              <span className="in-join__dot" style={{ top: '30%', left: '9%', width: 12, height: 12, background: '#0b2a5b' }} />
              <span className="in-join__dot" style={{ bottom: '30%', right: '8%', width: 14, height: 14, background: '#e8203a' }} />
            </div>
          </div>
          <div className="in-join__copy">
            <p className="in-kicker">03 / Faça parte</p>
            <h2 className="in-title">
              Uma rede de cuidado se faz <em>junto.</em>
            </h2>
            <p>
              Quer conhecer melhor a CAINE, apoiar nosso trabalho ou conversar sobre uma
              parceria? Será um prazer ouvir você e encontrar um jeito de caminhar junto.
            </p>
            <a className="in-btn in-btn--red" href={`#${ROUTES.contato}`}>
              Entre em contato <Icon path={ARROW_UP_RIGHT} size={16} />
            </a>
          </div>
        </div>
      </section>

      <section className="in-insta">
        <div className="container in-insta__inner">
          <div className="in-insta__who">
            <span className="in-insta__icon">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" aria-hidden="true">
                <rect x="3" y="3" width="18" height="18" rx="5.5" stroke="#d61fe6" strokeWidth="2" />
                <circle cx="12" cy="12" r="4.2" stroke="#d61fe6" strokeWidth="2" />
                <circle cx="17.2" cy="6.8" r="1.2" fill="#d61fe6" />
              </svg>
            </span>
            <span>
              <strong>Tem mais CAINE no Instagram</strong>
              <small>Acompanhe as novidades e conheça nosso dia a dia.</small>
            </span>
          </div>
          <ExternalLink className="in-insta__handle" href={SOCIAL.instagram}>
            @ongcaine ↗
          </ExternalLink>
        </div>
      </section>
    </main>
  );
}
