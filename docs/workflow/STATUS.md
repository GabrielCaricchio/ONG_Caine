# Status do Workflow — ONG CAINE

- **Fase Atual:** Correção Stripe Pix (`allowed_payment_method_types` + `return_url` para API `2026-11-18.endive`) pronta localmente; aguardando re-autenticação no plugin Vercel para cadastrar `STRIPE_RETURN_URL` / `STRIPE_PIX_EXPIRES_SECONDS` e validar em produção
- **Branch Ativa:** `main`
- **Último Commit Base:** `96a9ec5`
- **Planos Concluídos:** `implementation_plan.md` (migração Cloud Firestore)

## Progresso das Fases
- [x] Fase 0–5: Governança/guardrails IA, Front React 19, Back Python 3.14/FastAPI, Pix Stripe + BR Code, Postman e CI/CD Vercel
- [x] Segurança, Features ONG, Responsividade e WCAG 2.1 AA
- [x] Docker Compose (`backend` + `frontend` Nginx) e `readme.md` atualizado
- [x] Tema Claro/Escuro, Idiomas (`pt-BR`, `en`, `es`), Escala de Fonte (`85%`–`130%`), Máscara CPF (`000.000.000-00`), botão `Doar` e correção de deploy Vercel na `main`
- [x] Correção de erro 500/422 na geração do QR Code Pix, fallback `PIX_KEY` e opção de copiar a chave Pix
- [x] Remoção do banco local (SQLite/PostgreSQL/SQLAlchemy), camada Cloud Firestore (`google-cloud-firestore`), `firebase.json`, `firestore.rules` e `firestore.indexes.json`
- [x] Provisionamento do banco Cloud Firestore `(default)` (`STANDARD`, `southamerica-east1`) e deploy de `firestore.rules` + `firestore.indexes.json` em `ongcaine-eac59`
- [x] Cadastro de `FIREBASE_PROJECT_ID`, `FIREBASE_DATABASE_ID` e `FIREBASE_SERVICE_ACCOUNT_JSON` na Vercel (`ongcaine`), redeploy (`dpl_7nbGh3rTKKSh4svb9yFTAfGgmzNs`) e validação live em produção (`200 OK`)
- [x] Inspeção Stripe (`acct_1Ub4zRFulujGLZ63`, sandbox: Pix ativo e webhook `we_1UhxRmFulujGLZ6318qg2ed9` apontando para `/api/v1/webhooks/stripe`) + correção TDD de `stripe_pix.py` (`allowed_payment_method_types` + `return_url`)
- [ ] Re-autenticar plugin Vercel, configurar `STRIPE_RETURN_URL` / `STRIPE_PIX_EXPIRES_SECONDS`, publicar correção na `main` e validar `POST /api/v1/donations/pix` via Stripe em produção

## Última Verificação Executada (Verde)
- Hooks: `8/8` (`unittest`)
- Vercel Flags (`api/`): `tsc --noEmit` + `3/3` (`node --test flags.test.mjs`)
- Back-end: `48/48` (`pytest`, `94.74%` cobertura), `ruff`, `mypy app ../api/index.py` (28 arquivos), `bandit`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
- Stripe Webhooks: suporte validado para eventos *snapshot* (`payment_intent.*`) e *thin notifications* (`v2.core.event` / `v1.payment_intent.*` via `parse_event_notification`)
- Front-end: `36/36` (`vitest` + `axe-core` em 9 arquivos), `eslint`, `vite build`
- Firebase (`ongcaine-eac59`): `firestore:databases:create (default)` (`southamerica-east1`, `STANDARD`) + `firebase deploy --only firestore` (`firestore.rules` e 4 índices compostos em `firestore.indexes.json`)
- Produção Vercel (`https://ongcaine.vercel.app`, `dpl_7nbGh3rTKKSh4svb9yFTAfGgmzNs`, região `gru1`): `/api/v1/health` (`200 OK`, `"database": "firestore"`), `/api/v1/projects` (`200 OK`, 3 projetos iniciais gravados no Firestore), `/api/v1/transparency/summary` (`200 OK`) e `/api/v1/publications` (`200 OK`)
- Docker Compose: `docker compose config -q` válido (sem serviço `db` local)

## Próximo Passo Exato
1. Re-autenticar o plugin Vercel, salvar `STRIPE_RETURN_URL=https://ongcaine.vercel.app/#ajudar` e `STRIPE_PIX_EXPIRES_SECONDS=3600` (e confirmar se permanece no Sandbox `acct_1Ub4zRFulujGLZ63` ou muda para Live `acct_1UcNruFvVqeG9hCv`).
2. Commitar, enviar para `origin/main` e validar `POST /api/v1/donations/pix` em produção retornando `"provider": "stripe"` sem fallback.
