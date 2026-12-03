# Status do Workflow — ONG CAINE

- **Fase Atual:** Concluído — Diagnóstico/correção Pix & persistência DB, CRUD admin de Projetos e página Publicações, e-mail em doação de alimentos e Vercel Flags (`@vercel/flags-core`)
- **Branch Ativa:** `main`
- **Último Commit Base:** `ce002ec`
- **Planos Concluídos:** `implementation_plan.md`

## Progresso das Fases
- [x] Fase 0–5: Governança/guardrails IA, Front React 19, Back Python 3.14/FastAPI, Pix Stripe + BR Code, Postman e CI/CD Vercel
- [x] Segurança, Features ONG, Responsividade e WCAG 2.1 AA
- [x] Docker Compose (`db` Postgres 17 + `backend` + `frontend` Nginx) e `readme.md` completo
- [x] Tema Claro/Escuro, Idiomas (`pt-BR`, `en`, `es`), Escala de Fonte (`85%`–`130%`), Máscara CPF (`000.000.000-00`), botão `Doar` e correção de deploy Vercel na `main`
- [x] Correção de erro 500/422 na geração do QR Code Pix, fallback `PIX_KEY` e opção de copiar a chave Pix
- [x] Correção Pix/Stripe + diagnóstico de persistência DB, CRUD admin Projetos e página Publicações, e-mail em doação de alimentos, Vercel Flags (`@vercel/flags-core`) via Swarm

## Última Verificação Executada (Verde)
- Hooks: `8/8` (`unittest`)
- Vercel Flags (`api/`): `tsc --noEmit` + `3/3` (`node --test flags.test.mjs`)
- Back-end: `42/42` (`pytest`, `93.56%` cobertura), `ruff`, `mypy app ../api/index.py` (27 arquivos), `bandit`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
- Front-end: `36/36` (`vitest` + `axe-core` em 9 arquivos), `eslint`, `vite build`

## Próximo Passo Exato
1. Configurar `DATABASE_URL` PostgreSQL (`postgresql+asyncpg://...`) e provedor de e-mail (`RESEND_API_KEY` ou `SMTP_*`) nas variáveis de ambiente de produção da Vercel (`ongcaine`).
2. Concluir os requisitos de KYC na conta Stripe Live (`acct_1UcNruFvVqeG9hCv`) para habilitar `pix_payments` e cadastrar o Webhook Live (`https://ongcaine.vercel.app/api/v1/webhooks/stripe`).
3. Executar `git push origin main` após commit final para publicar as atualizações na Vercel.
