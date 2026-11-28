export default function SocialCard({ icon, title, description, buttonLabel, variant, href }) {
  const hasLink = Boolean(href);

  return (
    <article className="social-card">
      <span className="social-card__icon">{icon}</span>
      <h3 className="social-card__title">{title}</h3>
      <p className="social-card__text">{description}</p>
      <a
        className={`btn btn--${variant} btn--block`}
        href={hasLink ? href : undefined}
        target={hasLink ? '_blank' : undefined}
        rel={hasLink ? 'noopener noreferrer' : undefined}
        aria-disabled={hasLink ? undefined : 'true'}
        title={hasLink ? undefined : 'Link ainda não configurado'}
      >
        {buttonLabel}
      </a>
    </article>
  );
}
