# Status do Workflow — ONG CAINE

- **Fase Atual:** Migração para Firebase Cloud Firestore + Integração Vercel (Banco `(default)` em `southamerica-east1`, regras e índices implantados em `ongcaine-eac59`; pendente apenas chave Service Account em `back/.env` local e variáveis na Vercel `ongcaine`)
- **Branch Ativa:** `main`
- **Último Commit Base:** `fdf2c1e`
- **Planos Concluídos:** `implementation_plan.md` (migração Cloud Firestore)

## Progresso das Fases
- [x] Fase 0–5: Governança/guardrails IA, Front React 19, Back Python 3.14/FastAPI, Pix Stripe + BR Code, Postman e CI/CD Vercel
- [x] Segurança, Features ONG, Responsividade e WCAG 2.1 AA
- [x] Docker Compose (`backend` + `frontend` Nginx) e `readme.md` atualizado
- [x] Tema Claro/Escuro, Idiomas (`pt-BR`, `en`, `es`), Escala de Fonte (`85%`–`130%`), Máscara CPF (`000.000.000-00`), botão `Doar` e correção de deploy Vercel na `main`
- [x] Correção de erro 500/422 na geração do QR Code Pix, fallback `PIX_KEY` e opção de copiar a chave Pix
- [x] Remoção do banco local (SQLite/PostgreSQL/SQLAlchemy), camada Cloud Firestore (`google-cloud-firestore`), `firebase.json`, `firestore.rules` e `firestore.indexes.json`
- [x] Provisionamento do banco Cloud Firestore `(default)` (`STANDARD`, `southamerica-east1`) e deploy de `firestore.rules` + `firestore.indexes.json` em `ongcaine-eac59`
- [ ] Gerar chave JSON da Service Account, preencher `back/.env` (Modo B local) e cadastrar `FIREBASE_PROJECT_ID`, `FIREBASE_DATABASE_ID` e `FIREBASE_SERVICE_ACCOUNT_JSON` na Vercel (`ongcaine`)

## Última Verificação Executada (Verde)
- Hooks: `8/8` (`unittest`)
- Vercel Flags (`api/`): `tsc --noEmit` + `3/3` (`node --test flags.test.mjs`)
- Back-end: `47/47` (`pytest`, `94.68%` cobertura), `ruff`, `mypy app ../api/index.py` (28 arquivos), `bandit`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
- Stripe Webhooks: suporte validado para eventos *snapshot* (`payment_intent.*`) e *thin notifications* (`v2.core.event` / `v1.payment_intent.*` via `parse_event_notification`)
- Front-end: `36/36` (`vitest` + `axe-core` em 9 arquivos), `eslint`, `vite build`
- Firebase (`ongcaine-eac59`): `firestore:databases:create (default)` (`southamerica-east1`, `STANDARD`) + `firebase deploy --only firestore` (`firestore.rules` e 4 índices compostos em `firestore.indexes.json`)
- Docker Compose: `docker compose config -q` válido (sem serviço `db` local)

## Próximo Passo Exato
1. No Console Firebase (`ongcaine-eac59` → Configurações do projeto → Contas de serviço), gerar nova chave privada JSON da Service Account.
2. Configurar `back/.env` (Modo B local) com `FIREBASE_PROJECT_ID=ongcaine-eac59`, `FIREBASE_DATABASE_ID=(default)`, `FIREBASE_SERVICE_ACCOUNT_JSON` (ou `GOOGLE_APPLICATION_CREDENTIALS`) e chaves Stripe test (`STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET`).
3. Cadastrar `FIREBASE_PROJECT_ID=ongcaine-eac59`, `FIREBASE_DATABASE_ID=(default)` e `FIREBASE_SERVICE_ACCOUNT_JSON` (Secret) na Vercel (`ongcaine`), publicar e validar `/api/v1/health` + `/api/v1/projects`.
