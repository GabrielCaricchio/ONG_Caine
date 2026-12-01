# Status do Workflow — ONG CAINE

- **Fase Atual:** Concluído — Tema Claro/Escuro, i18n (`pt-BR`/`en`/`es`), Escala de Fonte, Máscara CPF Pix e Deploy Vercel `main`
- **Branch Ativa:** `main`
- **Último Commit Base:** `bfd0028`
- **Planos Concluídos:** `implementation_plan.md`

## Progresso das Fases
- [x] Fase 0–5: Governança/guardrails IA, Front React 19, Back Python 3.14/FastAPI, Pix Stripe + BR Code, Postman e CI/CD Vercel
- [x] Segurança, Features ONG, Responsividade e WCAG 2.1 AA
- [x] Docker Compose (`db` Postgres 17 + `backend` + `frontend` Nginx) e `readme.md` completo
- [x] Tema Claro/Escuro, Idiomas (`pt-BR`, `en`, `es`), Escala de Fonte (`85%`–`130%`), Máscara CPF (`000.000.000-00`) e correção de deploy Vercel na `main`

## Última Verificação Executada (Verde)
- Hooks: `8/8` (`unittest`)
- Back-end: `25/25` (`pytest`), `ruff`, `mypy app` (23 arquivos), `bandit`, `validate_contract.py` (10 rotas OpenAPI / 8 requests Postman)
- Front-end: `19/19` (`vitest` + `axe-core` em 6 arquivos), `eslint`, `vite build`
- Navegador E2E: tema claro/escuro, troca `pt-BR`/`en`/`es`, escala `130%` em `1280x800` e `320x568` sem overflow horizontal (`maxRight: 305 <= 320`, `wheelShiftX: 0`), e máscara CPF `529.982.247-25` (`11/11`)
- Vercel (`ongcaine`): `framework: "vite"`, `nodeVersion: "24.x"`, headers de cache em `vercel.json` e `.github/workflows/deploy-vercel.yml` corrigido

## Próximo Passo Exato
Validar o deploy em produção (`https://ongcaine.vercel.app/`) após push para `main` e configurar variáveis de ambiente de pagamento (`STRIPE_SECRET_KEY` + `STRIPE_WEBHOOK_SECRET` ou `PAYMENT_PROVIDER=static_pix` + `PIX_KEY`) no painel da Vercel.
