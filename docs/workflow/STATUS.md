# Status do Workflow — ONG CAINE

- **Fase Atual:** Hardening de cache front-end/HTTP e segurança multi-hospedagem (Vercel, Hostinger, Azure)
- **Branch Ativa:** `gabrielcaricchio-protecao-forca-bruta-login`
- **Último Commit Base:** `3cfc9da`
- **Planos Concluídos:** `implementation_plan.md` (migração Cloud Firestore), `0001-asaas-pix-architecture.md`, auditoria e hardening de cache e segurança multi-hospedagem

## Progresso das Fases
- [x] README comparado com rotas, páginas, endpoints administrativos, testes, variáveis, Docker e scripts atuais
- [x] Rotas públicas de Publicações e APIs administrativas de projetos/publicações documentadas
- [x] Comentários de funções e módulos revisados para explicar finalidade, dados recebidos e resultados no front-end, back-end e API serverless; nenhuma linha executável foi alterada
- [x] Comentários genéricos e placeholders substituídos por explicações sobre responsabilidades, entradas, saídas e simulações dos testes
- [x] Cobertura documental dos testes concluída nos arquivos `ApiCoverage.test.jsx` e `FormsAndFormatters.test.jsx`, antes sem cabeçalho de responsabilidade
- [x] Fase 0–5: Governança/guardrails IA, Front React 19, Back Python 3.14/FastAPI, Pix + BR Code, Postman e CI/CD Vercel
- [x] Segurança, Features ONG, Responsividade e WCAG 2.1 AA
- [x] Docker Compose (`backend` + `frontend` Nginx) e `readme.md` atualizado
- [x] Tema Claro/Escuro, Idiomas (`pt-BR`, `en`, `es`), Escala de Fonte (`85%`–`130%`), Máscara CPF (`000.000.000-00`), botão `Doar` e correção de deploy Vercel na `main`
- [x] Correção de erro 500/422 na geração do QR Code Pix, fallback `PIX_KEY` e opção de copiar a chave Pix
- [x] Remoção do banco local (SQLite/PostgreSQL/SQLAlchemy), camada Cloud Firestore (`google-cloud-firestore`), `firebase.json`, `firestore.rules` e `firestore.indexes.json`
- [x] Provisionamento do banco Cloud Firestore `(default)` (`STANDARD`, `southamerica-east1`) e deploy de `firestore.rules` + `firestore.indexes.json` em `ongcaine-eac59`
- [x] Cadastro de `FIREBASE_PROJECT_ID`, `FIREBASE_DATABASE_ID` e `FIREBASE_SERVICE_ACCOUNT_JSON` na Vercel (`ongcaine`), redeploy e validação live em produção (`200 OK`)
- [x] Remoção integral da Stripe no código (`back/`, `front/`, `api/`, `vercel.json`, dependências) e na Vercel (`STRIPE_*` env vars e flag `stripe-pix-enabled`)
- [x] Implementação TDD do `AsaasPixProvider` (`POST /v3/payments` para `>= R$ 5,00` e `POST /v3/pix/qrCodes/static` para `R$ 1,00–R$ 4,99`), webhook `/api/v1/webhooks/asaas` (`asaas-access-token` com match por `payment.id` e `pixQrCodeId`), flag `asaas-pix-enabled`, cadastro de `ASAAS_API_KEY` + `ASAAS_WEBHOOK_TOKEN` na Vercel e validação live
- [x] Remoção da exibição e cópia da chave Pix direta na tela de doação; QR Code e código Pix Copia e Cola preservados
- [x] Docker Compose local multiplataforma: Firestore Emulator sem credenciais, portas de host configuráveis e CORS alinhado à porta do front-end
- [x] Limite de cinco falhas de autenticação administrativa por IP/minuto, compartilhado entre rotas, com resposta `429` e `Retry-After`
- [x] Cache em memória no front-end (`front/src/services/api.js`) com TTL, deduplicação de requisições concorrentes e invalidação automática após mutações administrativas para leituras públicas (`/org/info`, `/projects`, `/publications`, `/transparency/summary`), mantendo Pix, contato e `/admin/*` sem cache; cabeçalhos de cache de `/assets/` e `/index.html` e resolução dinâmica do upstream `backend` via DNS Docker (`127.0.0.11`) adicionados em `front/nginx.conf`
- [x] Correção de race condition no cache front-end (`cacheEpoch`, LRU de 100 entradas, dedup em `fetchFeatureFlags`, invalidação de transparência no polling Pix confirmado, fonte `Inter` empacotada via `@fontsource/inter`, login sequencial em `Equipe.jsx` evitando múltiplas falhas `401` simultâneas)
- [x] Hardening de segurança e cache multi-hospedagem no back-end e proxies: `resolve_client_ip` anti-spoofing, `RateLimitMiddleware` com suporte a `REDIS_URL`, `RequestSizeLimitMiddleware` streaming ASGI, redação de chaves Asaas/Bearer nos logs, `run_in_threadpool` para chamadas Asaas, `Cache-Control` + `ETag`/`304` nas 4 rotas públicas de leitura, fallback `GET /api/flags` no FastAPI, CSP/HSTS/Permissions-Policy alinhados em `vercel.json` e `front/nginx.conf`, e suporte a `TRUSTED_PROXY_IPS`/`FORWARDED_ALLOW_IPS` + profile `redis` no `docker-compose.yml`

- [x] Correção de cache HTTP/CDN + `vercel.json` + cold-start/manifestos Python: `Cache-Control: public, max-age=0, must-revalidate` + `ETag`/`304` em `/projects`, `/publications` e `/transparency/summary`, `{ cache: 'no-cache' }` na revalidação pós-mutação no front-end, `useRef` nos efeitos de `Projetos.jsx`/`Publicacoes.jsx` (sem refetch ao trocar idioma), subset `latin` em `@fontsource/inter` + vendor chunks no Vite (`react-vendor`, `qrcode-vendor`), `ensure_ready()` sob demanda (sem consulta Firestore no cold start de rotas não relacionadas), reuso de sessão `httpx.Client` no `AsaasPixProvider`, `ALLOWED_ORIGIN_REGEX` para previews Vercel, sincronização de `pyproject.toml`/`requirements.txt`/`uv.lock` (com `redis` e sem `slowapi`), cache `60s` em `/api/flags`, rewrites/CSP separados para `/api/docs` em `vercel.json` e exclusões de teste em `.vercelignore`
- [x] Endurecimento de cache front-end + Vercel Edge/CDN: `api.js` com SWR em segundo plano (`freshMs`/`ttlMs`), `orgInfo` alinhado em `60s`, preservação de `revalidationPaths` em `clearApiCache()` e em falhas de retry, clonagem defensiva de entradas cacheadas, cache apenas para flags remotas (`vercel-flags`), sincronização entre abas via `BroadcastChannel`, invalidação ao atualizar `Equipe.jsx`, `React.lazy` + `lazyWithRetry` nas rotas secundárias de `App.jsx`, correção de `manualChunks` (`react-vendor` sem vazamento de `react` para chunk de QR Code), `Cache-Control: no-store` para `source: "fallback"` em `/api/flags` (Vercel + FastAPI) e modo degradado `503`, `Vary: Origin` em `respond_with_public_cache` e exclusão de arquivos com extensão no rewrite SPA de `vercel.json`
- [x] Opção de doador anônimo via checkbox e nome obrigatório na doação Pix: validação obrigatória de `donor_name` no front-end e na API (`422`), envio e persistência de `is_anonymous` (`DonationRecord` / Firestore mantendo compatibilidade com registros antigos), omissão garantida de `donor_name` (`None`) em `GET /api/v1/admin/donations` quando `is_anonymous=True` (sem exposição no JSON/DevTools) e exibição borrada com rótulo acessível (`Anônimo` + tooltip) na área de Equipe (`pt-BR`, `en`, `es`)
- [x] Adequação completa à LGPD (Lei nº 13.709/2018): remoção de e-mail pessoal hardcoded de fallback em `config.py`, redação de telefones e IPs em `redact_pii()`, separação de domínio em `hash_pii(..., purpose=...)`, prova de consentimento (`lgpd_consent_at`/`lgpd_consent_version`) e `retention_expires_at` em contatos e doações, não persistência de `donor_name` e omissão de `donor_doc_masked` quando `is_anonymous=True`, endpoints administrativos `DELETE /api/v1/admin/messages/{id}`, `PATCH /api/v1/admin/donations/{id}/anonymize` (preservando transparência) e `POST /api/v1/admin/lgpd/purge`, página pública `#/privacidade` (`pt-BR`, `en`, `es`) com dados de controlador/DPO via `/api/v1/org/info`, avisos LGPD em `PixDonationCard`/`Contato` e controles LGPD na `Equipe.jsx`
- [x] Correção pós-auditoria (bugs, segurança e LGPD): validação de `donor_email` no Pix, `StringConstraints(strip_whitespace=True)` em contato/projetos/publicações, proteção contra downgrade `succeeded -> expired` em webhook/sync e gravação do marcador de idempotência após atualização, limpeza de `retention_expires_at` ao anonimizar, validação de `idempotency_payload_hash` (`409 Conflict` em colisão), bloqueio de `ASAAS_WEBHOOK_TOKEN` fraco em produção, rate limit de força bruta em webhooks/rotas internas, validação estrita de `cover_image_url` HTTPS, silenciamento de URLs `httpx`/`httpcore` e redação de IPv6/cabeçalhos sensíveis nos logs, mascaramento reforçado para contatos curtos, rota agendada `GET /api/v1/internal/lgpd/purge` (`CRON_SECRET` + cron diário em `vercel.json`), `encodeURIComponent` e validação em `api.js`, remoção de refetch ao trocar idioma em `Equipe.jsx`, exibição de `lgpd_consent_at`, confirmação em dois passos para ações destrutivas/LGPD e lista explícita de chaves funcionais em `Privacidade.jsx`
- [x] Fechamento dos apontamentos de auditoria (`RELATORIO_AUDITORIA_IMPLEMENTACAO.md`): correção de redação IPv6 comprimido (`::1`, `fe80::1`, `2001:db8::1`) via `ipaddress.IPv6Address` sem afetar timestamps em `logging.py`, adição de `privacy_acknowledged: bool = True` em `CreatePixDonationRequest` (rejeitando `false` com `422`) e envio pelo `PixDonationCard.jsx`, tratamento de Asaas `400`/`422` sem fallback `static_pix`, classificação `ADMIN_VALIDATION_ERROR` + `getTranslatedApiError` nos blocos `catch` de `Equipe.jsx`, `Projetos.jsx` e `Publicacoes.jsx`, confirmação inline em 2 passos para exclusões admin em `Projetos.jsx` e `Publicacoes.jsx`, proteção contra atualização pós-desmontagem no polling de `PixDonationCard.jsx` e remoção de e-mail pessoal remanescente de `back/.env.example`
- [x] Correção de falsos positivos do Gitleaks no CI (`security-and-guardrails`): registro dos 3 fingerprints de teste do commit `3a5afc7` em `.gitleaksignore` e substituição dos literais de placeholder em `test_config_and_entrypoint.py` e `test_security_and_logging.py` por montagem dinâmica

## Última Verificação Completa (Verde)
- Correção Gitleaks / CI (`security-and-guardrails` — execução atual):
  - Guardrails IA (`scripts/ai_hooks/test_hooks.py`): `8/8` (`unittest`)
  - Back-end (`back/`): `99/99` (`pytest`), `ruff check .`, `mypy app ../api/index.py` (28 arquivos), `bandit -r app -q`, `validate_contract.py` (23 rotas OpenAPI / 25 requests Postman)
- Fechamento pós-relatório de auditoria (`audit_remediation_plan.md` — execução anterior):
  - Back-end (`back/`): `99/99` (`pytest`), `ruff check .`, `mypy app ../api/index.py` (28 arquivos), `bandit -r app -q`, `validate_contract.py` (23 rotas OpenAPI / 25 requests Postman)
  - Front-end (`front/`): `85/85` (`vitest` em 12 arquivos + `axe-core`), `eslint .`, `vite build`
  - Vercel Flags (`api/`): `npm run typecheck` + `4/4` (`node --test flags.test.mjs`)
- Adequação LGPD (execução anterior):
  - Back-end (`back/`): `90/90` (`pytest`), `ruff check .`, `mypy app ../api/index.py` (28 arquivos), `bandit -r app -q`, `validate_contract.py` (22 rotas OpenAPI / 24 requests Postman)
  - Front-end (`front/`): `78/78` (`vitest` em 12 arquivos + `axe-core`), `eslint .`, `vite build`
- Opção de doador anônimo e nome obrigatório (execução anterior):
  - Back-end (`back/`): `84/84` (`pytest`), `ruff check .`, `mypy app ../api/index.py` (28 arquivos), `bandit -r app -q`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
  - Front-end (`front/`): `75/75` (`vitest` em 12 arquivos), `eslint .`, `vite build`
- Endurecimento de cache front-end e Vercel (execução anterior):
  - Back-end (`back/`): `67/67` (`pytest`), `ruff check .`, `mypy app ../api/index.py` (28 arquivos), `bandit -r app -q`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
  - Front-end (`front/`): `73/73` (`vitest` em 12 arquivos: `92.67%` stmts, `82.49%` branches, `90.73%` funcs, `93.5%` lines), `eslint .`, `vite build` (`dist/index.html` sem `modulepreload` de `qrcode`, chunks isolados por rota)
  - Vercel Flags (`api/`): `npm run typecheck` (`tsc --noEmit`) + `4/4` (`node --test flags.test.mjs`)
- Correções de cache front-end e configuração Vercel (execução anterior):
  - Hooks: `8/8` (`unittest`)
  - Back-end (`back/`): `66/66` (`pytest`, `92.55%` cobertura), `ruff check .`, `mypy app ../api/index.py` (28 arquivos), `bandit -r app -q`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
  - Front-end (`front/`): `67/67` (`vitest` em 12 arquivos: `92.76%` stmts, `82.19%` branches, `90.68%` funcs, `93.79%` lines), `eslint .`, `vite build` (`dist/assets/` com 14 fontes + `react-vendor` e `qrcode-vendor`)
  - Vercel Flags (`api/`): `tsc --noEmit` + `3/3` (`node --test flags.test.mjs`)
- Cache em memória no front-end: `61/61` Vitest em 12 arquivos (cobertura `91.69%` stmts, `81.3%` branches, `89.75%` funcs, `93.01%` lines), `eslint .` e `vite build` aprovados. Back-end (`uv`/`pytest`) não foi alterado nem executado nesta máquina por ausência de `uv`/`pytest` no ambiente local.
- Proteção contra força bruta: back-end `53/53` pytest, front-end `54/54` Vitest, Ruff e mypy aprovados; Bandit não executou porque o Controle de Aplicativos bloqueou o binário. `npm ci` reportou 2 vulnerabilidades nas dependências (1 baixa, 1 crítica).
- O rate limiter usa armazenamento em memória por processo; a adoção de armazenamento compartilhado está registrada no backlog.
- Verificação desta tarefa de comentários: back-end `52/52` pytest; front-end `54/54` Vitest; API flags `3/3` testes e typecheck; Ruff, ESLint e `git diff --check` aprovados. O diff contém somente comentários.
- Docker: schema e build aprovados; stack com Firestore Emulator iniciou saudável no host Windows usando portas alternativas, com website, API direta e API via proxy retornando `200`.
- Suítes completas após a correção: back-end `52/52` pytest e front-end `54/54` Vitest.
- A verificação abaixo registra o estado de cobertura e deploy da etapa anterior; não foi recalculada nesta tarefa de documentação.
- Hooks: `8/8` (`unittest`)
- Vercel Flags (`api/`): `tsc --noEmit` + `3/3` (`node --test flags.test.mjs`)
- Back-end: `50/50` (`pytest`, `93.95%` cobertura), `ruff`, `mypy app ../api/index.py` (28 arquivos), `bandit`, `validate_contract.py` (19 rotas OpenAPI / 21 requests Postman)
- Front-end: `36/36` (`vitest` + `axe-core` em 9 arquivos), `eslint`, `vite build`
- Docker Compose: `docker compose config -q` válido (sem serviço `db` local)
- Produção Vercel (`https://ongcaine.vercel.app`, `ongcaine-jw1h4t824-gabriel-team12.vercel.app`):
  - `GET /api/v1/health`: `200 OK` (`"database": "firestore"`, `"payment_provider": "asaas"`)
  - `GET /api/flags`: `200 OK` (`"asaas-pix-enabled": true`, `"source": "vercel-flags"`)
  - `POST /api/v1/webhooks/asaas` (sem token): `401`
  - `POST /api/v1/donations/pix`: `201 Created` (`"provider": "asaas"`, `"fallback_used": false`, QR Code Base64 + Copia e Cola gerados com sucesso)
  - Webhook Asaas registrado: `4e272b92-2384-4843-94c1-024581bcf6e7` (`ENABLED: True` → `https://ongcaine.vercel.app/api/v1/webhooks/asaas`)

## Próximo Passo Exato
1. Provisionar `REDIS_URL` (ex.: Upstash Redis na Vercel ou Redis gerenciado na Hostinger/Azure) e restringir `ALLOWED_HOSTS`/`TRUSTED_PROXY_IPS` nas variáveis de ambiente de produção quando desejado (`IMP-015`).
2. Seguir itens opcionais do backlog em `docs/workflow/BACKLOG_MELHORIAS.md` (`IMP-005`, `IMP-006`, `IMP-007`, `IMP-010`, `IMP-017`) conforme prioridade do projeto.
