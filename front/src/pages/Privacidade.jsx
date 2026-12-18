// Responsabilidade da pasta: define as telas acessadas pelas rotas da aplicação.
// Responsabilidade: apresenta o Aviso/Política de Privacidade e os direitos dos titulares (LGPD).

import { useEffect, useState } from 'react';
import { ROUTES } from '../config/siteConfig';
import { usePreferences } from '../hooks/usePreferences';
import { fetchOrgInfo } from '../services/api';
import '../styles/pages.css';

// Substitui placeholders configuráveis como prazos de retenção no texto localizado.
function formatRetentionText(template, contactDays, donationDays) {
  return String(template || '')
    .replace('{contactDays}', String(contactDays))
    .replace('{donationDays}', String(donationDays));
}

// Exibe informações de controlador, DPO, bases legais, operadores, prazos e direitos (Art. 18).
export default function Privacidade() {
  const { t } = usePreferences();
  const copy = t.privacidade;
  const [orgInfo, setOrgInfo] = useState(null);

  useEffect(() => {
    let active = true;
    fetchOrgInfo()
      .then((data) => {
        if (active && data) setOrgInfo(data);
      })
      .catch(() => {
        // Mantém valores padrão locais caso a API institucional não responda.
      });
    return () => {
      active = false;
    };
  }, []);

  const contactDays = orgInfo?.contact_retention_days ?? 180;
  const donationDays = orgInfo?.donation_pii_retention_days ?? 1825;
  const policyVersion = orgInfo?.privacy_policy_version || '2026-12';
  const dpoEmail = orgInfo?.dpo_email || orgInfo?.public_email || '';
  const cnpj = orgInfo?.cnpj || '';

  return (
    <>
      <section className="pg-hero">
        <div className="container">
          <p className="eyebrow">{copy.eyebrow}</p>
          <h1 className="pg-title">{copy.title}</h1>
          <p className="pg-lead">{copy.lead}</p>
          <p className="pg-meta-note">
            {copy.versionLabel}: <strong>{policyVersion}</strong>
          </p>
        </div>
      </section>

      <section className="pg-section">
        <div className="container">
          <div className="pg-grid">
            <article className="pg-card">
              <h2>{copy.controllerTitle}</h2>
              <p>{copy.controllerDesc}</p>
              <ul className="pg-list">
                <li>
                  <strong>{copy.cnpjLabel}:</strong> {cnpj || copy.cnpjPending}
                </li>
                <li>
                  <strong>{copy.dpoLabel}:</strong>{' '}
                  {dpoEmail ? (
                    <a href={`mailto:${dpoEmail}`}>{dpoEmail}</a>
                  ) : (
                    <a href={`#${ROUTES.contato}`}>{copy.dpoFallbackLink}</a>
                  )}
                </li>
              </ul>
            </article>

            <article className="pg-card">
              <h2>{copy.dataTitle}</h2>
              <ul className="pg-list">
                {copy.dataItems.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </article>

            <article className="pg-card">
              <h2>{copy.sharingTitle}</h2>
              <ul className="pg-list">
                {copy.sharingItems.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </article>

            <article className="pg-card">
              <h2>{copy.retentionTitle}</h2>
              <p>{formatRetentionText(copy.retentionDesc, contactDays, donationDays)}</p>
              <p>{copy.storageDesc}</p>
            </article>
          </div>

          <article className="pg-card pg-card--spaced">
            <h2>{copy.rightsTitle}</h2>
            <p>{copy.rightsLead}</p>
            <ul className="pg-list">
              {copy.rightsItems.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <div className="pg-actions">
              <a className="btn btn--navy" href={`#${ROUTES.contato}`}>
                {copy.contactBtn}
              </a>
              <a className="btn btn--blue" href={`#${ROUTES.comoAjudar}`}>
                {copy.donateBtn}
              </a>
            </div>
          </article>
        </div>
      </section>
    </>
  );
}
