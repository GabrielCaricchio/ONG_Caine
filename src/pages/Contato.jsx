import SocialCard from '../components/SocialCard';
import {
  FacebookIcon,
  InstagramIcon,
  WhatsappIcon,
} from '../components/SocialIcons';
import { ORG, SOCIAL, getWhatsappUrl } from '../config/siteConfig';
import '../styles/contato.css';

const TOPICS = [
  {
    title: 'Dúvidas sobre a ONG',
    text: 'Saiba mais sobre nosso trabalho com PCD, pessoas com TEA e seus cuidadores.',
  },
  {
    title: 'Doações e apoio',
    text: 'Converse sobre doações de alimentos, contribuições em dinheiro e outras formas de colaborar.',
  },
  {
    title: 'Notícias e ações',
    text: 'Acompanhe as redes sociais e ajude a levar a mensagem de inclusão a mais pessoas.',
  },
];

export default function Contato() {
  return (
    <main>
      <section className="ct-hero">
        <div className="container">
          <span className="ct-hero__bar" aria-hidden="true" />
          <p className="ct-hero__eyebrow">Contato</p>
          <h1 className="ct-hero__title">Vamos conversar?</h1>
          <p className="ct-hero__text">
            Tire suas dúvidas, saiba como apoiar ou acompanhe de perto o trabalho da ONG
            CAINE. Escolha seu canal de contato.
          </p>
          <p className="ct-hero__note">Acolhimento começa com uma boa conversa.</p>
        </div>
      </section>

      <section className="ct-channels">
        <div className="container">
          <p className="eyebrow">Encontre a ONG CAINE</p>
          <h2 className="ct-channels__title">Estamos mais perto do que você imagina</h2>

          <div className="ct-cards">
            <SocialCard
              icon={<InstagramIcon />}
              title="Instagram"
              description="Acompanhe nossas ações, histórias e momentos de inclusão."
              buttonLabel="Acessar Instagram"
              variant="magenta"
              href={SOCIAL.instagram}
            />
            <SocialCard
              icon={<WhatsappIcon />}
              title="WhatsApp"
              description="Converse com a equipe sobre dúvidas e formas de ajudar."
              buttonLabel="Conversar no WhatsApp"
              variant="green"
              href={getWhatsappUrl()}
            />
            <SocialCard
              icon={<FacebookIcon />}
              title="Facebook"
              description="Fique por dentro das novidades e compartilhe nossa causa."
              buttonLabel="Acessar Facebook"
              variant="blue"
              href={SOCIAL.facebook}
            />
          </div>
        </div>
      </section>

      <section className="ct-help">
        <div className="container ct-help__inner">
          <div>
            <p className="eyebrow ct-help__eyebrow">Estamos aqui para ouvir</p>
            <h2 className="ct-help__title">Como podemos ajudar você?</h2>
            <p className="ct-help__text">
              Quer conhecer a ONG, contribuir ou tirar uma dúvida? Sua mensagem é
              bem-vinda. Fale conosco pelo WhatsApp!
            </p>
            <p className="ct-help__location">{ORG.location}</p>
          </div>

          <ul className="ct-topics">
            {TOPICS.map((topic) => (
              <li key={topic.title}>
                <h3 className="ct-topic__title">{topic.title}</h3>
                <p className="ct-topic__text">{topic.text}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </main>
  );
}
