# ONG CAINE — Plataforma Web, Doações via Pix e Gestão

Plataforma oficial da **ONG CAINE (Centro de Apoio e Integração)** — organização dedicada ao acolhimento, desenvolvimento e inclusão de **pessoas com deficiência (PCD), pessoas com Transtorno do Espectro Autista (TEA) e seus cuidadores**, localizada em **Jaboatão dos Guararapes – PE**.

<div align="center">
  <h1>Trabalho de Back-End</h1>
  <h4>Professor: Cloves Rocha</h4>

   <table>
    <tr>
      <td align="center">
        <a href="https://github.com/profclovesrocha">
          <img src="https://avatars.githubusercontent.com/u/263961227?v=4" width="100px;" alt="Cloves Rocha"/><br />
          <sub><b>Cloves Rocha</b></sub>
        </a>
      </td>
    </tr>
  </table>

<br><br>

<h4>Turma: SI 4°P manhã | Back-End Frameworks</h4>
<h4>Equipe:</h4>
<center>
  <table width="100%" align="center">
    <tr>
      <td align="center" valign="top" colspan="3" width="25%">
        <a href="https://github.com/rebecc11">
          <img src="https://avatars.githubusercontent.com/u/229762916?v=4" width="100px;" alt="Alexandre" style="border-radius: 10px;"/><br />
          <sub><b>Alexandre Costa<br>Mafra II</b></sub><br />
          <sub>Matrícula: 01784385</sub>
        </a>
        </td>
     <td align="center" valign="top" colspan="3" width="25%">
        <a href="https://github.com/moraesarthur933-dev">
          <img src="https://avatars.githubusercontent.com/u/242525379?v=4" width="100px;" alt="Arthur" style="border-radius: 10px;"/><br />
          <sub><b>Arthur Moraes<br>de Souza</b></sub><br />
          <sub>Matrícula:01866154</sub>
        </a>
      </td>
      <td align="center" valign="top" colspan="3" width="25%">
        <a href="https://github.com/GabrielCaricchio">
          <img src="https://avatars.githubusercontent.com/u/235008081?v=4" width="100px;" alt="Gabriel Arruda" style="border-radius: 10px;"/><br />
          <sub><b>Gabriel Arruda<br>Caricchio</b></sub><br />
          <sub>Matrícula: 01824947</sub>
        </a>
      </td>
      <td align="center" valign="top" colspan="3" width="25%">
        <a href="https://github.com/jonapro23">
          <img src="https://avatars.githubusercontent.com/u/212283394?v=4" width="100px;" alt="Jonathan" style="border-radius: 10px;"/><br />
          <sub><b>Jonathan Freitas<br>de Campos</b></sub><br />
          <sub>Matrícula: 018011266</sub>
        </a>
      </td>
    </tr>
    <tr>
<td align="center" valign="top" colspan="4" width="33.3%">
        <a href="https://github.com/kauavcorreia">
          <img src="https://avatars.githubusercontent.com/u/228385688?v=4" width="100px;" alt="Kauã" style="border-radius: 10px;"/><br />
          <sub><b>Kauã Vinicius<br>Correia</b></sub><br />
          <sub>Matrícula: 01814902</sub>
        </a>
      </td>
      <td align="center" valign="top" colspan="4" width="33.3%">
        <a href="https://github.com/marcosmatheus1828-dotcom">
          <img src="https://avatars.githubusercontent.com/u/228708069?v=4" width="100px;" alt="Marcos" style="border-radius: 10px;"/><br />
          <sub><b>Marcos Matheus<br>Gomes Nerys</b></sub><br />
          <sub>Matrícula: 01779978</sub>
        </a>
      </td>
      <td align="center" valign="top" colspan="4" width="33.3%">
        <a href="https://github.com/joaomarcosrodriguesdemelo38-coder">
          <img src="https://avatars.githubusercontent.com/u/237766111?v=4" width="100px;" alt="João" style="border-radius: 10px;"/><br />
          <sub><b>João Marcos<br>Rodrigues de Melo</b></sub><br />
          <sub>Matrícula: 01786534 </sub>
        </a>
      </td>
    </tr>
  </table>
</div>

<br>

---

## 1. Sobre o Projeto

O sistema conecta a comunidade e apoiadores à ONG CAINE, oferecendo informações institucionais acessíveis, recebimento de doações financeiras **exclusivamente via Pix**, canal seguro para doação de alimentos/voluntariado em conformidade com a **LGPD**, painel de transparência anônimo e área restrita para a equipe da ONG.

---

## 2. Funcionalidades

- **Portal Institucional Acessível**: páginas `Início`, `Sobre nós`, `Projetos`, `Transparência`, `Como ajudar` e `Contato`.
- **Doações Exclusivas via Pix**: geração de QR Code + código *Copia e Cola* com seleção de valores, validação de CPF, `Idempotency-Key`, acompanhamento automático de status (`pending` → `succeeded`) e suporte a webhook assinado da Stripe ou fallback EMV BR Code configurável por variável de ambiente.
- **Contato, Voluntariado e Doação de Alimentos**: formulário com seleção de categoria e consentimento explícito LGPD.
- **Transparência Pública**: exibição de total arrecadado confirmado e quantidade de doações sem expor dados pessoais de doadores.
- **Painel da Equipe (`#/equipe`)**: autenticação via `X-Admin-Key` em memória para visualização de mensagens/doações mascaradas e confirmação manual no modo `static_pix`.
- **Canais Dinâmicos**: carregamento de Instagram, WhatsApp, Facebook e contatos públicos via `/api/v1/org/info`.

---

## 3. Requisitos Funcionais (RF)

| ID | Requisito | Status |
| :--- | :--- | :--- |
| **RF-01** | Exibir páginas institucionais (`Início`, `Sobre nós`, `Projetos`, `Como ajudar`, `Contato`) | Implementado |
| **RF-02** | Gerar cobrança Pix em BRL (`POST /api/v1/donations/pix`) com QR Code e Copia e Cola | Implementado |
| **RF-03** | Consultar status de doação (`GET /api/v1/donations/{id}/status`) e processar webhook Stripe (`POST /api/v1/webhooks/stripe`) | Implementado |
| **RF-04** | Registrar contatos/agendamentos de alimentos (`POST /api/v1/contact`) com aceite LGPD obrigatório | Implementado |
| **RF-05** | Exibir resumo anônimo de transparência (`GET /api/v1/transparency/summary`) | Implementado |
| **RF-06** | Painel administrativo autenticado (`GET /api/v1/admin/messages`, `/donations`, `PATCH .../confirm`) | Implementado |
| **RF-07** | Fornecer canais dinâmicos da ONG via `/api/v1/org/info` | Implementado |
| **RF-08** | Gestão completa de beneficiários/prontuários e conteúdos baseados em `documentos/` | Não implementado |

---

## 4. Requisitos Não Funcionais (RNF)

- **RNF-01 (Segurança OWASP)**: headers de segurança (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `CSP`, `HSTS` em produção), CORS restrito, rate limiting por IP/rota (`429`), limite de payload (`413` > 64 KB), `TrustedHostMiddleware` e bloqueio de startup inseguro em produção.
- **RNF-02 (LGPD)**: minimização de dados, consentimento explícito obrigatório no contato, redação automática de CPF/e-mail/chaves nos logs, armazenamento com hash HMAC-SHA256 e mascaramento (`***.***.***-XX`).
- **RNF-03 (Acessibilidade WCAG 2.1 AA)**: contraste `>= 4.5:1` nos botões e links ativos, *Skip Link*, gerenciamento de foco entre rotas, região `aria-live`, tecla `Escape` no menu mobile, `aria-invalid`/`aria-describedby` em formulários e suporte a `prefers-reduced-motion`.
- **RNF-04 (Responsividade)**: layout fluido sem overflow horizontal de `320px` a `1440px+`, com alvos de toque `>= 44px`.
- **RNF-05 (Qualidade & TDD)**: cobertura mínima de `85%` no back-end (`pytest-cov`), tipagem estrita (`mypy --strict`), lint (`ruff`, `eslint`) e testes automatizados (`vitest`, `axe-core`, `bandit`).
- **RNF-06 (Portabilidade & Deploy)**: containerização completa via Docker Compose e pipeline CI/CD GitHub Actions → Vercel.

---

## 5. Stack Tecnológica

- **Back-end**: Python `3.14` (`uv`), FastAPI, Pydantic v2, SQLAlchemy async (`aiosqlite` / `asyncpg`), `stripe` SDK, `limits`, `pytest`, `ruff`, `mypy`, `bandit`.
- **Front-end**: React `19`, Vite `8`, Node `24`, `qrcode.react`, `@stripe/stripe-js`, `vitest`, `@testing-library/react`, `axe-core`, `eslint`.
- **Banco de Dados**: PostgreSQL `17` (Docker Compose / produção) e SQLite async (desenvolvimento/testes locais).
- **Infraestrutura & CI/CD**: Docker, Docker Compose, Nginx (`1.27-alpine`), GitHub Actions, Postman Collection, Vercel (`vercel.json`).

---

## 6. Arquitetura

### Front-end (`front/src/`)
```text
front/src/
├── App.jsx                   # Roteador hash + SkipLink + foco gerenciado + aria-live
├── config/siteConfig.js      # Metadados e rotas da ONG
├── services/api.js           # Cliente HTTP tipado com Idempotency-Key e X-Admin-Key
├── components/
│   ├── Header.jsx            # Navegação responsiva + Escape para menu mobile
│   ├── Footer.jsx            # Rodapé + links de Transparência e Área da equipe
│   ├── PixDonationCard.jsx   # Fluxo Pix com validação de CPF e allowlist de QR Code Stripe
│   └── SocialCard.jsx        # Cartões sociais acessíveis
├── pages/                    # Inicio, SobreNos, Projetos, Transparencia, ComoAjudar, Contato, Equipe
└── styles/                   # CSS modular com tokens WCAG 2.1 AA e media queries 320px+
```

### Back-end (`back/app/`)
```text
back/app/
├── main.py                   # Factory FastAPI + Middlewares (CORS, RateLimit, SizeLimit, Headers)
├── core/
│   ├── config.py             # Settings (Pydantic) + validate_production_safety()
│   ├── logging.py            # Formatter com redação automática de PII/segredos
│   └── security.py           # Validação de CPF, HMAC hash, middlewares e require_admin_key
├── providers/
│   ├── payment_port.py       # Interface PaymentGateway
│   ├── stripe_pix.py         # PaymentIntent restrito a Pix (BRL) + Webhook HMAC
│   └── static_pix_brcode.py  # Gerador EMVCo/CRC-16 usando PIX_KEY de ambiente
├── db/                       # Modelos Donation, WebhookEvent, ContactMessage + sessão async
└── api/v1/                   # health, donations, webhooks, contact, org, transparency, admin
```

---

## 7. Estado Atual da Implementação

### Implementado e Funcional
- Estrutura completa do back-end Python 3.14 + FastAPI com 10 rotas OpenAPI e suíte de 24 testes (`93.85%` de cobertura), `ruff`, `mypy --strict`, `bandit` e validador de contrato Postman.
- Front-end React 19 + Vite 8 corrigido (`front/index.html`), 7 rotas ativas, acessibilidade WCAG 2.1 AA, responsividade validada em navegador real de `320x568` a `1280x800` e 14 testes Vitest + `axe-core`.
- Guardrails de IA (`.geminiignore`, `GEMINI.md`, `.agents/hooks.json`, `scripts/ai_hooks/` com 8 testes, `STATUS.md` e skill `handoff-resume`).
- Docker Compose (`db` Postgres 17 + `backend` + `frontend` Nginx) e workflows GitHub Actions (`ci.yml` e `deploy-vercel.yml`).

### Parcialmente Implementado
- **Gateway Stripe Pix em Produção**: o adaptador `StripePixProvider` e a verificação HMAC de webhooks estão implementados e cobertos por testes com mocks/sandbox; o uso em produção depende da configuração das chaves `STRIPE_SECRET_KEY`/`STRIPE_WEBHOOK_SECRET` e validação de elegibilidade Pix para ONG no Stripe Dashboard (com fallback `static_pix` via `PIX_KEY` pronto).
- **Canais Oficiais da ONG**: o back-end suporta WhatsApp, Facebook, e-mail e telefone via variáveis de ambiente, mas os valores reais ainda não foram fornecidos.
- **Migrações de Banco**: o schema atual é criado automaticamente via `Base.metadata.create_all`; recomenda-se adicionar Alembic migrations formais para evolução de schema em PostgreSQL de produção.

### Não Implementado
- **Conteúdo derivado da pasta `documentos/`**: a pasta `documentos/` encontra-se vazia, portanto textos estatutários, CNPJ, relatórios financeiros detalhados e cadastro de projetos reais aguardam fornecimento.
- **Gestão de Beneficiários / Prontuários / E-mails Transacionais**: fora do escopo inicial; sem envio automático de recibo por SMTP/API.
- **Deploy Efetivo na Vercel**: depende de autenticação/link do projeto e secrets (`VERCEL_TOKEN`, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`) no GitHub/Vercel.

### Futuras Melhorias
Registradas continuamente em [docs/workflow/BACKLOG_MELHORIAS.md](docs/workflow/BACKLOG_MELHORIAS.md) (Alembic migrations, conteúdo oficial a partir de `documentos/`, destaque de transparência na página `Como ajudar`, notificações de contato para a equipe).

---

## 8. Segurança e Conformidade LGPD

- **Segurança de API**: Rate limit ativo (`RateLimitMiddleware` por IP/método/rota), limite de corpo de requisição (`413` > 64 KB), `TrustedHostMiddleware`, `CSP` estrita no `vercel.json`, `HSTS` em produção, handler `500` sem exposição de stack trace e bloqueio de inicialização em produção caso segredos estejam ausentes ou padrão.
- **Pagamentos**: apenas **Pix (`currency="brl"`)** com `Idempotency-Key`; webhooks Stripe exigem `Stripe-Signature` válida e deduplicação via tabela `webhook_events`; chave Pix de fallback lida exclusivamente de variável de ambiente (`PIX_KEY`), nunca hardcoded no Git.
- **LGPD**: coleta mínima, aceite explícito obrigatório em formulários, mascaramento (`***.***.***-XX`), indexação por HMAC-SHA256 com salt dedicado (`PII_HASH_SALT`), redação automática de PII em logs e autenticação em tempo constante (`hmac.compare_digest`) nas rotas `/api/v1/admin/*`.

---

## 9. Como Executar

### Com Docker Compose (Recomendado)
```bash
docker compose up --build
```
- Front-end (Nginx + proxy `/api`): `http://localhost:8080`
- Back-end (FastAPI): `http://localhost:8000/api/v1/health`

### Localmente (Desenvolvimento)
```bash
# Back-end (Python 3.14 + uv)
cd back && uv sync --locked && uv run uvicorn app.main:app --reload

# Front-end (Node 24)
cd front && npm ci && npm run dev
```

### Bateria de Testes e CI/CD
```bash
python3.14 -m unittest -v scripts/ai_hooks/test_hooks.py
cd back && uv run ruff check . && uv run mypy app && uv run bandit -r app -q && uv run pytest --cov=app --cov-fail-under=85 && uv run python scripts/validate_contract.py
cd front && npm run lint && npm test && npm run build
docker compose config -q
```
