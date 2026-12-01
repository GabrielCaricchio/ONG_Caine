import { ROUTES } from '../config/siteConfig';
import { usePreferences } from '../hooks/usePreferences';
import '../styles/footer.css';

export default function Footer() {
  const { t } = usePreferences();

  return (
    <footer className="footer">
      <div className="container footer__inner">
        <div>
          <p className="footer__name">{t.footer.tagline}</p>
          <p className="footer__slogan">{t.footer.slogan}</p>
        </div>
        <div className="footer__meta">
          <nav className="footer__links" aria-label={t.footer.linksAria}>
            <a href={`#${ROUTES.transparencia}`}>{t.footer.transparency}</a>
            <a href={`#${ROUTES.equipe}`}>{t.footer.teamArea}</a>
          </nav>
          <p className="footer__location">{t.footer.location}</p>
        </div>
      </div>
    </footer>
  );
}
