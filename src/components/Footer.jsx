import { ORG } from '../config/siteConfig';
import '../styles/footer.css';

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container footer__inner">
        <div>
          <p className="footer__name">{ORG.tagline}</p>
          <p className="footer__slogan">{ORG.slogan}</p>
        </div>
        <p className="footer__location">{ORG.location}</p>
      </div>
    </footer>
  );
}
