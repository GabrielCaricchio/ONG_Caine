// Responsabilidade da pasta: define componentes React reutilizáveis da interface.
// Responsabilidade: compõe a marca da ONG em formatos responsivos e acessíveis.
import { useId } from 'react';
import { usePreferences } from '../hooks/usePreferences';

// LogoMark: Renderiza apenas a marca gráfica oficial da ONG CAINE em SVG sem fundo branco.
export function LogoMark({ ariaLabel, className = 'logo__mark', decorative = false }) {
  const clipId = useId();

  return (
    <svg
      className={className}
      viewBox="4 14 214 214"
      fill="none"
      role={decorative ? undefined : 'img'}
      aria-label={decorative ? undefined : ariaLabel}
      aria-hidden={decorative ? 'true' : undefined}
    >
      <defs>
        <clipPath id={clipId}>
          <path d="M109 57C121.5 39.5 139.5 31 157.5 32C189.5 33.8 213 59 213 91.5C213 128.5 178.5 162.5 110 206C41.5 162.5 9 128.5 9 91.5C9 59.5 32 34 63.5 34C82.5 34 97.5 42.5 109 57Z" />
        </clipPath>
      </defs>
      <path
        d="M109 57C121.5 39.5 139.5 31 157.5 32C189.5 33.8 213 59 213 91.5C213 128.5 178.5 162.5 110 206C41.5 162.5 9 128.5 9 91.5C9 59.5 32 34 63.5 34C82.5 34 97.5 42.5 109 57Z"
        fill="#EB2D34"
      />
      <g clipPath={`url(#${clipId})`}>
        <circle cx="73" cy="68.5" r="17.5" fill="#FFFFFF" />
        <path
          d="M55 83.5C65.5 89 79 90.5 89.5 86.5C89.5 98 87.5 111 84.5 121.5C75.5 115.5 62.5 114.5 52 120.5V102.5C50 100.5 47 100.5 44.5 102.5C40.5 105.5 38 109.5 39 115C39.8 119.5 41 124 39.5 126.5C37.5 129.5 31.5 129 29 124.5C25.5 118 24.5 110 26.5 103.5C30 93.5 41.5 85.5 55 83.5Z"
          fill="#FFFFFF"
        />
        <path
          d="M36 144.5A37 37 0 0 1 65 130A37 37 0 0 1 93.5 190.5"
          stroke="#FFFFFF"
          strokeWidth="10"
          strokeLinecap="round"
          fill="none"
        />
        <path
          d="M101 137.5H126.5C131.5 137.5 134 140.5 133.5 145.5L128 182.5C131 183 135 184 137 185.5C139.5 187.5 138 190.8 134.5 191.2C128.5 192 121 191.5 117.5 190.2C115.5 189.5 115 187.5 115.5 184L118 158C115.5 153 111 149 105 145.5C103 144 101.5 141 101 137.5Z"
          fill="#FFFFFF"
        />
        <circle cx="120.5" cy="66.5" r="8.2" fill="#393D94" />
        <circle cx="151" cy="63.5" r="8.6" fill="#393D94" />
        <circle cx="180" cy="101" r="6.8" fill="#393D94" />
        <path
          d="M111 79C114.5 76.5 126.5 76.5 130 79.2C132.5 81.2 134 86.5 135.5 92.5C137 86 139.5 79.8 142.5 77.2C146 74.5 156.5 74.5 160 77.5C164.5 81.2 167.5 92 171 104.5C172 108 173.8 110 175.5 110.5C177.8 109.2 182.5 109.2 185 111C187.5 112.8 188.5 116.5 188.2 123C188 126.2 186 127.5 184.8 126.2V136.5C184.8 139.2 174.5 139.2 174.5 136.5V120C172 119.2 168 115.5 165 110C163 106.5 161.2 102.5 159.8 98.5V138C159.8 141.8 142.5 141.8 142.5 138V101C140.8 105.5 138.5 108.5 135.8 109C133 108.5 130.8 105 128.5 100V135.5C128.5 139 112.5 139 112.5 135.5V105C110 106.5 108 104.8 108 100.5C108 91 109 80.8 111 79Z"
          fill="#393D94"
        />
      </g>
    </svg>
  );
}

// Logo: Renderiza o logotipo da ONG em versão completa.
export default function Logo() {
  const { t } = usePreferences();

  return (
    <span className="logo">
      <LogoMark ariaLabel={t.logo.markAria} />
      <span className="logo__text">
        <span className="logo__wordmark">
          <span className="logo__ong">ong</span>
          <span className="logo__caine">caine</span>
        </span>
        <span className="logo__tagline">{t.logo.tagline}</span>
      </span>
    </span>
  );
}
