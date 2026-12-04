# Status do Workflow — ONG CAINE

- **Fase Atual:** Migração para Firebase Cloud Firestore + Integração Vercel (Etapas 1–6 concluídas e verificadas; pendente autenticação/provisionamento Firebase e envs na Vercel)
- **Branch Ativa:** `main`
- **Último Commit Base:** `b2f4e7a`
- **Planos Concluídos:** `implementation_plan.md` (migração Cloud Firestore)

## Progresso das Fases
- [x] Fase 0–5: Governança/guardrails IA, Front React 19, Back Python 3.14/FastAPI, Pix Stripe + BR Code, Postman e CI/CD Vercel
- [x] Segurança, Features ONG, Responsividade e WCAG 2.1 AA
- [x] Docker Compose (`backend` + `frontend` Nginx) e `readme.md` atualizado
- [x] Tema Claro/Escuro, Idiomas (`pt-BR`, `en`, `es`), Escala de Fonte (`85%`–`130%`), Máscara CPF (`000.000.000-00`), botão `Doar` e correção de deploy Vercel na `main`
- [x] Correção de erro 500/422 na geração do QR Code Pix, fallback `PIX_KEY` e opção de copiar a chave Pix
- [x] Remoção do banco local (SQLite/PostgreSQL/SQLAlchemy), camada Cloud Firestore (`google-cloud-firestore`), `firebase.json`, `firestore.rules` e `firestore.indexes.json`
- [ ] Provisionamento do projeto Firebase (`firebase deploy --only firestore`) e configuração de `FIREBASE_PROJECT_ID` + `FIREBASE_SERVICE_ACCOUNT_JSON` na Vercel (`ongcaine`)

## Última Verificação Executada (Verde)
- Hooks: `8/8` (`unittest`)
- Vercel Flags (`api/`): `tsc --noEmit` + `3/3` (`node --test flags.test.mjs`)
- Back-end: `47/47` (`pytest`, `94.68%` cobertura), `ruff`, `mypy app ../api/index.py` (28 arquivos), `bandit`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
- Stripe Webhooks: suporte validado para eventos *snapshot* (`payment_intent.*`) e *thin notifications* (`v2.core.event` / `v1.payment_intent.*` via `parse_event_notification`)
- Front-end: `36/36` (`vitest` + `axe-core` em 9 arquivos), `eslint`, `vite build`
- Docker Compose: `docker compose config -q` válido (sem serviço `db` local)

## Próximo Passo Exato
1. Autenticar Firebase CLI (`FIREBASE_TOKEN` via `Settings > Environment` ou criar projeto no Console Firebase e gerar chave JSON da Service Account) e definir a região (`us-east1` ou `southamerica-east1`).
2. Provisionar o banco Cloud Firestore `(default)` (Standard Edition) e executar `npx -y firebase-tools@latest deploy --only firestore`.
3. Cadastrar `FIREBASE_PROJECT_ID`, `FIREBASE_DATABASE_ID=(default)` e `FIREBASE_SERVICE_ACCOUNT_JSON` (Secret) na Vercel (`ongcaine`) e validar `/api/v1/health` + persistência em produção.
