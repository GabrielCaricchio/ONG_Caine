# Relatório de Auditoria de Implementação — Planos LGPD e Correção de Bugs/Segurança (ONG CAINE)

**Data da auditoria:** 2026-12-18  
**Repositório:** `ONG_Caine` (`back/`, `front/`, `api/`, `postman/`, `firestore.rules`, `vercel.json`)  
**Documentos auditados:**
1. **Documento 1 (`ajustes_de_lgpd.pdf` / `implementation_plan.md`)** — *Auditoria LGPD e Plano de Adequação — ONG CAINE* (lacunas `F-01` a `F-07`, *User Review Required*, *Open Questions* e Seções 1 a 5).
2. **Documento 2 (`bug_fix.pdf` / `audit_fixes_plan.md`)** — *Plano de Correção — Bugs, Segurança e Conformidade LGPD* (13 achados: `BUG-01` a `BUG-06`, `SEC-01` a `SEC-04`, `LGPD-01` a `LGPD-03`, *User Review Required*, *Open Questions* respondidas pelo usuário e Seções 1 a 4).

---

## 1. Resumo Executivo

A análise linha a linha entre os dois documentos de planejamento e o código atual do repositório mostra que a grande maioria das decisões de arquitetura, segurança e adequação à LGPD foi implementada corretamente, incluindo todas as três escolhas explícitas feitas nas *Open Questions* do plano de correções (bloquear startup com token Asaas fraco, criar rota protegida com cron diário na Vercel e exigir confirmação inline antes de ações destrutivas na área de Equipe).

Entretanto, a verificação direta do código identificou **1 item implementado incorretamente** (expressão regular de IPv6 em logs), **5 itens implementados parcialmente** (incluindo lacunas em validação/tradução de erros admin e confirmação em páginas admin fora de `#/equipe`) e **2 decisões específicas não implementadas** (`privacy_acknowledged` em `CreatePixDonationRequest` e o código `ADMIN_VALIDATION_ERROR` conectado às telas administrativas).

| Categoria de Classificação | Qtd. de Itens / Grupos | Observação Principal |
| :--- | :---: | :--- |
| **Implementadas** | **29** | Núcleo completo de privacidade (`#/privacidade`, ciclo de vida LGPD, anonimização, idempotência 409, webhook/downgrade guard, rate limit, CSP/HTTPS, cron e contratos). |
| **Implementadas parcialmente** | **5** | Falta `getTranslatedApiError` nos `catch` admin (`BUG-06`), confirmação 2 passos em `Projetos.jsx`/`Publicacoes.jsx` (`LGPD-02`), guarda de desmontagem no `setInterval` de `PixDonationCard.jsx` (`BUG-05`), escopo apenas `400` no `AsaasApiError` (`BUG-01`) e variáveis operacionais/verificação manual em produção. |
| **Implementadas incorretamente** | **1** | `_IPV6_RE` em `back/app/core/logging.py` não mascara endereços IPv6 comprimidos com `::` (ex.: `::1`, `fe80::1`, `2001:db8::1`), falhando justamente no caso de loopback/proxy citado em `SEC-04`. |
| **Não implementadas** | **2** | Campo `privacy_acknowledged` em `CreatePixDonationRequest` (`ajustes_de_lgpd.pdf`, Seção 3) e código `ADMIN_VALIDATION_ERROR` em `front/src/services/api.js` + consumo nas telas admin (`bug_fix.pdf`, Seção 4). |

---

## 2. Decisões Implementadas

### 2.1. Adequação LGPD (`ajustes_de_lgpd.pdf`)

| Decisão / Requisito | Origem | Evidência no Código | Status |
| :--- | :--- | :--- | :--- |
| **Remoção de e-mail pessoal hardcoded** (`food_donation_notify_email = ""`) | User Review #1 / Seção 1 | `back/app/core/config.py:105` define `food_donation_notify_email: str = ""` sem fallback pessoal no código-fonte. | **Implementada** |
| **Configurações LGPD tipadas e saneamento de aspas/espaços** (`org_cnpj`, `org_dpo_email`, `lgpd_policy_version`, prazos `180`/`1825`) | Open Question #1 / Seção 1 | `back/app/core/config.py:96-100, 147-152` com `Field(default=180, ge=30, le=3650)` e `Field(default=1825, ge=90, le=3650)`. | **Implementada** |
| **Redação de telefones BR e IPv4 em logs** (`redact_pii`) | F-07 / Seção 1 | `back/app/core/logging.py:11-16, 29-38` aplica `_PHONE_RE` (`[PHONE_REDACTED]`) e `_IPV4_RE` (`[IP_REDACTED]`). | **Implementada** |
| **Separação criptográfica de domínio em hashes PII** (`purpose`) | F-07 / Seção 1 | `back/app/core/security.py:152-155` (`hash_pii(value, *, salt, purpose="")`), usado com `"cpf"`, `"donation_email"` (`donations.py:291, 300`) e `"contact"` (`contact.py:113`). | **Implementada** |
| **Campos de ciclo de vida e prova de consentimento nos modelos** | F-03 / F-05 / Seção 2 | `back/app/db/models.py`: `DonationRecord` (`privacy_notice_version`, `retention_expires_at`, `anonymized_at`) e `ContactMessageRecord` (`lgpd_consent_at`, `lgpd_consent_version`, `retention_expires_at`) com `to_dict()` / `from_dict()` retrocompatíveis. | **Implementada** |
| **Operações de exclusão, anonimização preservando transparência e expurgo** | F-03 / Seção 2 | `back/app/db/repository.py:440-494` e `back/app/db/memory_repository.py:158-213` implementam `delete_contact_message`, `anonymize_donation` e `purge_expired_pii`. | **Implementada** |
| **Documentação do esquema em `firestore.rules` mantendo `default-deny`** | Seção 2 | `firestore.rules` documenta os novos campos nos comentários de esquema mantendo `allow read, write: if false;`. | **Implementada** |
| **Exposição de metadados institucionais LGPD em `/api/v1/org/info`** | F-01 / User Review #4 / Seção 3 | `back/app/api/v1/org.py:32-36, 62-66` expõe `cnpj`, `dpo_email` (fallback `org_public_email`), `privacy_policy_version`, `contact_retention_days` e `donation_pii_retention_days`. | **Implementada** |
| **Registro de consentimento e retenção em contato + aviso no e-mail interno** | F-05 / F-06 / Seção 3 | `back/app/api/v1/contact.py:103-121` grava `lgpd_consent=True`, `lgpd_consent_at`, `lgpd_consent_version` e `retention_expires_at`; `back/app/providers/email_notifier.py:44-53, 87-103` inclui rodapé LGPD e exige `food_donation_notify_email` configurado. | **Implementada** |
| **Privacy by Design no fluxo Pix anônimo (`donor_name=None` no banco)** | User Review #3 / Open Question #2 / Seção 3 | `back/app/api/v1/donations.py:212, 277-310` envia `donor_name` em memória ao `PixChargeRequest` e grava `persisted_name = None if payload.is_anonymous else ...`, `privacy_notice_version` e `retention_expires_at`. | **Implementada** |
| **Ocultação de `donor_name` e `donor_doc_masked` em `/admin/donations` + `lgpd_consent_*` em `/admin/messages`** | F-04 / User Review #2 / Seção 3 | `back/app/api/v1/admin.py:93-94, 268-269, 297-300` omite ambos os campos quando `is_anonymous=True` e expõe `anonymized_at`, `lgpd_consent_at` e `lgpd_consent_version`. | **Implementada** |
| **Novos endpoints admin LGPD** (`DELETE /messages/{id}`, `PATCH /donations/{id}/anonymize`, `POST /lgpd/purge`) | F-03 / Seção 3 | `back/app/api/v1/admin.py:309-355` implementados sob `require_admin_key`. | **Implementada** |
| **Página pública `#/privacidade`, link no rodapé e avisos em formulários** | F-01 / F-02 / F-06 / Seção 4 | `front/src/App.jsx:51, 62`, `front/src/pages/Privacidade.jsx:18-123`, `front/src/components/Footer.jsx:27`, `front/src/components/PixDonationCard.jsx:325-329` e `front/src/pages/Contato.jsx:214, 218`. | **Implementada** |
| **Controles LGPD no painel `Equipe.jsx`, `api.js` e traduções (`pt-BR`, `en`, `es`)** | Seção 4 | `front/src/services/api.js:669-696`, `front/src/pages/Equipe.jsx:170-230, 630-730` e `front/src/i18n/translations.js` contemplam botões, feedback e idiomas. | **Implementada** |
| **Atualização da coleção Postman e `validate_contract.py`** | Seção 5 | `back/scripts/validate_contract.py:34, 39-40` e `postman/ong-caine.collection.json:234-262`. | **Implementada** |

### 2.2. Correções de Bugs, Segurança e Conformidade (`bug_fix.pdf`)

| Decisão / Achado | Origem | Evidência no Código | Status |
| :--- | :--- | :--- | :--- |
| **Validação de formato de `donor_email` no front-end e no back-end** | `BUG-01` / Seção 3 e 4 | `back/app/api/v1/donations.py:31, 80-88` (`_EMAIL_FORMAT_RE` + `check_donor_email`) e `front/src/components/PixDonationCard.jsx:134-138` (`t.pix.errEmail`), mais `INVALID_EMAIL` em `front/src/services/api.js:239-240, 265`. | **Implementada** |
| **Normalização `strip_whitespace=True` antes de `min_length`/`max_length`** | `BUG-02` / Seção 3 | `back/app/api/v1/contact.py:46-54` (`CreateContactRequest`) e `back/app/api/v1/admin.py:165-178, 191-196, 211-222` (`AdminProject*` e `AdminPublication*`). | **Implementada** |
| **Bloqueio de downgrade `succeeded -> expired` e gravação pós-update de evento webhook** | `BUG-03` / Seção 3 | `back/app/api/v1/webhooks.py:57-74` checa `has_webhook_event`, impede `succeeded -> expired` (`L68`) e grava `record_webhook_event_if_new` após a atualização (`L72`); `back/app/api/v1/admin.py:458-459` aplica guarda igual em `sync_asaas_donation`. | **Implementada** |
| **Limpeza de `retention_expires_at = None` ao anonimizar doação** | `BUG-04` / Seção 2 | `back/app/db/repository.py:445, 488` e `back/app/db/memory_repository.py:173, 209` zeram `retention_expires_at` evitando re-leituras futuras. | **Implementada** |
| **Eliminação de refetch em `Equipe.jsx` ao trocar idioma** | `BUG-05` / Seção 4 | `front/src/pages/Equipe.jsx:82-86, 104-121` moveu `copy.errAuth` para `errAuthRef` removendo-o da lista de dependências do `useEffect`. | **Implementada** |
| **Reuso de `Idempotency-Key` com payload divergente retorna `409 Conflict`** | `SEC-01` / Seção 2, 3 e 4 | `back/app/api/v1/donations.py:170-194`, `idempotency_payload_hash` nos modelos/repositórios/`firestore.rules`, e `IDEMPOTENCY_CONFLICT` em `front/src/services/api.js:216, 266` + `translations.js` (`errIdempotencyConflict`). | **Implementada** |
| **Rate limit 401 em `/webhooks/` e `/internal/` + bloqueio de `ASAAS_WEBHOOK_TOKEN` fraco em produção + aviso `allowed_origins`** | `SEC-02` / Open Question #1 | `back/app/core/security.py:310-333` (`webhook-auth` e `internal-auth`); `back/app/core/config.py:261-262, 272-273` lança `RuntimeError` em produção se token Asaas for fraco (atendendo à resposta *1. bloquear startup*). | **Implementada** |
| **Validação estrita de URL HTTPS (`urlparse`), `encodeURIComponent` e validação em `BroadcastChannel`** | `SEC-03` / Seção 3 e 4 | `back/app/api/v1/admin.py:70-81` (`_validate_https_image_url`), `front/src/services/api.js:53` (`typeof event.data.pathPrefix === 'string'`) e `api.js:470, 548, 560, 572, 601, 613, 647, 659, 671, 681`. | **Implementada** |
| **Silenciamento de logs `INFO` em `httpx`/`httpcore`, formatador em `uvicorn*` e redação de `X-Admin-Key`/`access_token`** | `SEC-04` (parte) / Seção 1 | `back/app/core/logging.py:22, 60-65` silencia `httpx`/`httpcore` (`WARNING`), aplica `PiiRedactingFormatter` nos loggers `uvicorn*` e mascara `X-Admin-Key`, `asaas-access-token` e `access_token`. | **Implementada** |
| **Mascaramento reforçado para contatos curtos (`<= 6` e `7..8` chars)** | `LGPD-01` / Seção 3 | `back/app/api/v1/contact.py:34-38` (`_mask_contact`). | **Implementada** |
| **Exibição de `lgpd_consent_at` + logs de auditoria não-PII nas ações sensíveis/LGPD** | `LGPD-02` (parte) / Seção 3 e 4 | `front/src/pages/Equipe.jsx:691-698` exibe versão e data formatada; `back/app/api/v1/admin.py:259, 288, 317, 333, 347-351, 368-372` registra `logger.info("Admin/Scheduled audit action=...")`. | **Implementada** |
| **Rota agendada `/api/v1/internal/lgpd/purge`, `cron_secret`, cron em `vercel.json`, contrato Postman e lista de chaves `localStorage`/`sessionStorage`** | `LGPD-03` / Open Question #2 | `back/app/core/config.py:81`, `back/app/api/v1/admin.py:44-61, 359-376`, `vercel.json:18-23` (`0 3 * * *`), `validate_contract.py:41`, `postman/ong-caine.collection.json:264-272` e `translations.js:471` (atendendo à resposta *2. crie rota protegida*). | **Implementada** |

---

## 3. Decisões Implementadas Parcialmente

### 3.1. `BUG-06` e Seção 4 (`bug_fix.pdf`) — Validação e tradução de erros em formulários/telas administrativas
* **O que foi implementado:** Os formulários `front/src/components/ProjectForm.jsx:53-56` e `front/src/components/PublicationForm.jsx:57-60` passaram a validar comprimentos mínimos no client-side (`>= 2`, `>= 5`, `>= 10`), exibindo `copy.errMinLengths`, com traduções adicionadas em `front/src/i18n/translations.js` (`L187, 214, 666, 693, 1145, 1172`).
* **O que ficou pendente:** A tabela `BUG-06` (p. 2) e a Seção 4 (`api.js`, p. 7) especificavam adicionar `ADMIN_VALIDATION_ERROR` em `classifyErrorCode`/`getTranslatedApiError` para evitar que erros `422` crus do Pydantic em inglês chegassem às telas administrativas. Conforme verificado em `front/src/services/api.js:211-281`, esse código não existe e os blocos `catch` administrativos em `Equipe.jsx` (`L116, 133, 191, 207, 226, 244, 267, 283, 299, 322, 341`), `Projetos.jsx` (`L86, 104`) e `Publicacoes.jsx` (`L74, 95, 112`) continuam usando `err instanceof Error ? err.message : ...` sem passar por `getTranslatedApiError`.
* **Impacto:** Qualquer erro `422`/`429`/`401` retornado pela API nessas ações exibe a mensagem bruta em português sem acentos ou mensagens Pydantic em inglês (se a validação client-side for contornada ou falhar outro campo).

### 3.2. `LGPD-02` e Open Question #3 (`bug_fix.pdf`) — Confirmação em dois passos para exclusões administrativas
* **O que foi implementado:** `front/src/pages/Equipe.jsx:166-167, 634-642, 709-728, 816-846, 918-951` implementa confirmação inline acessível em dois passos (`Confirmar` / `Cancelar`) antes de excluir mensagem LGPD, anonimizar doação LGPD, excluir projeto e excluir publicação.
* **O que ficou pendente:** Embora a Seção 4 do plano na p. 7 tenha restringido a alteração ao arquivo `Equipe.jsx`, a tabela de descobertas (`LGPD-02`, p. 3) cita *"remoção de projetos/publicações sem confirmação"*. Nas páginas `front/src/pages/Projetos.jsx:155-163` e `front/src/pages/Publicacoes.jsx:200-206`, quando o administrador está logado, o botão de excluir ainda dispara `handleDeleteProject` e `handleDelete` em apenas **1 clique**, sem etapa de confirmação.
* **Impacto:** Risco residual de exclusão acidental de projetos ou publicações caso o administrador utilize os atalhos inline nessas duas páginas públicas.

### 3.3. `BUG-05` e Seção 4 (`PixDonationCard.jsx`, `bug_fix.pdf`) — Prevenção de `setCharge` após desmontagem
* **O que foi implementado:** `front/src/components/PixDonationCard.jsx:62-69, 158-169` adicionou `isMountedRef` para proteger `setCharge(result)`, `setError(...)` e `setLoading(false)` no fluxo assíncrono de `handleSubmit`.
* **O que ficou pendente:** No `useEffect` de polling (`PixDonationCard.jsx:71-89`), o cleanup executa `clearInterval(timer)`, mas a callback assíncrona dentro do `setInterval` (`L75-87`) **não verifica `isMountedRef.current`** (nem usa flag local de cancelamento) após `await fetchDonationStatus(charge.donation_id)` antes de invocar `setCharge` (`L82`).
* **Impacto:** Se o usuário navegar para outra página enquanto uma consulta periódica `/status` estiver em andamento, a resposta tardia ainda tentará atualizar estado de um componente desmontado.

### 3.4. `BUG-01` (`bug_fix.pdf`, Seção 3) — Tratamento de erros de validação retornados pelo Asaas
* **O que foi implementado:** `back/app/api/v1/donations.py:220-225` intercepta `AsaasApiError` com `exc.status_code == 400` e responde `422` sem acionar fallback para `static_pix` (seguindo literalmente *"erros HTTP 400 de entrada do Asaas"* descrito na p. 6).
* **Ressalva parcial:** Outros códigos `4xx` de requisição/recurso (por exemplo `422` ou `404` eventual da API Asaas) continuam caindo no tratamento genérico `except AsaasApiError` (`L226-245`), que aciona `static_pix` se `PIX_KEY` existir ou devolve `502`.

### 3.5. Itens dependentes de configuração de ambiente e verificação manual em produção
* **O que foi implementado no código:** Suporte completo para `ORG_CNPJ`, `ORG_DPO_EMAIL`, `FOOD_DONATION_NOTIFY_EMAIL`, `CRON_SECRET` e regras de validação de `ASAAS_WEBHOOK_TOKEN` (`back/app/core/config.py`, `org.py`, `Privacidade.jsx`, `vercel.json`).
* **O que permanece pendente operacionalmente:**
  * Nos defaults de código (`config.py:81, 96-97, 105`), `cron_secret`, `org_cnpj`, `org_dpo_email` e `food_donation_notify_email` estão vazios (`""`); portanto, sem o cadastro dessas variáveis na Vercel/`.env` de produção, `#/privacidade` exibe o texto de fallback (`copy.cnpjPending` e link para `#/contato`), o e-mail de doação de alimentos não é enviado e o cron da Vercel só autenticará se `CRON_SECRET` estiver configurado no projeto.
  * Os roteiros de **Verificação Manual** descritos no final de ambos os PDFs (inspeção visual em navegador real para contraste WCAG AA claro/escuro e conferência da aba Network/headers em runtime real) não foram executados em ambiente live neste ciclo, tendo sido cobertos apenas por testes automatizados (`pytest`, `vitest`, `axe-core`).

---

## 4. Decisões Implementadas Incorretamente

### 4.1. `SEC-04` (`bug_fix.pdf`, Seção 1) — Redação de endereços IPv6 simples/comprimidos em `redact_pii()`
* **Comportamento planejado (p. 4 de `bug_fix.pdf`):** *"Ampliar `redact_pii()` para mascarar: (...) Endereços IPv6 simples (ex.: loopback/rede em logs de proxy)."*
* **Implementação atual (`back/app/core/logging.py:17, 37`):**
  ```python
  _IPV6_RE = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{1,4}\b")
  ```
* **Por que está incorreta:**
  1. A expressão exige **2 a 7 blocos hexadecimais consecutivos separados por único `:`** seguidos de bloco final, **sem suportar a notação comprimida `::`** da RFC 5952.
  2. A âncora inicial `\b` falha quando o endereço começa com `:` (como `::1` ou `::ffff:127.0.0.1`), pois `:` não é caractere de palavra (`\w`).
  3. **Resultado prático:** Embora a regex mascare formatos totalmente expandidos sem `::` (ex.: `2001:0db8:85a3:0000:0000:8a2e:0370:7334`), ela **não mascara `::1` (loopback citado no plano), `fe80::1`, `2001:db8::1` nem `::ffff:192.0.2.1`**, falhando exatamente nos exemplos de IPv6 de loopback/proxy que motivaram a correção.

---

## 5. Decisões Não Implementadas

### 5.1. `privacy_acknowledged` em `CreatePixDonationRequest` (`ajustes_de_lgpd.pdf`, Seção 3, p. 7)
* **Decisão no plano:** *"Em `CreatePixDonationRequest`: Adicionar `privacy_acknowledged: bool = True` (ou validar campo explícito quando habilitado pelo front-end; manter default compatível ou exigir no formulário e na API...)"*.
* **Estado atual no código:**
  * `back/app/api/v1/donations.py:63-68` declara apenas `amount_cents`, `donor_name`, `donor_email`, `donor_cpf` e `is_anonymous` — **não existe** `privacy_acknowledged`.
  * `front/src/components/PixDonationCard.jsx:151-157` envia somente os 5 campos acima para `createPixDonation(...)`.
* **Impacto:** O aviso informacional de privacidade foi adicionado visualmente abaixo dos campos em `PixDonationCard.jsx:325-329`, mas não há registro booleano explícito enviado ou aceito no payload da API Pix conforme previsto na Seção 3 do plano LGPD.

### 5.2. Código `ADMIN_VALIDATION_ERROR` em `api.js` e conexão com `getTranslatedApiError` nas telas admin (`bug_fix.pdf`, Seção 4, p. 7)
* **Decisão no plano:** *"Em `classifyErrorCode` e `getTranslatedApiError`: adicionar códigos `INVALID_EMAIL`, `IDEMPOTENCY_CONFLICT` (409) e erros de validação de projetos/publicações (`ADMIN_VALIDATION_ERROR`)."* (complementando `BUG-06` na p. 2: *"telas admin exibem `err.message` sem passar por `getTranslatedApiError`"*).
* **Estado atual no código:**
  * `INVALID_EMAIL` e `IDEMPOTENCY_CONFLICT` foram implementados em `front/src/services/api.js:216, 239-240, 265-266`.
  * **`ADMIN_VALIDATION_ERROR` não foi adicionado** em `classifyErrorCode` nem no mapa `byCode` de `getTranslatedApiError` (`front/src/services/api.js:211-281`).
  * `Equipe.jsx`, `Projetos.jsx` e `Publicacoes.jsx` não importam nem chamam `getTranslatedApiError`.

---

## 6. Recomendações Prioritárias para Fechamento 100%

1. **Corrigir `_IPV6_RE` (`SEC-04`) em `back/app/core/logging.py`:** utilizar parser/regex compatível com compressão `::` e validação via `ipaddress.IPv6Address` em um callback de substituição (ex.: capturando candidatos com hexadecimais e `:` e validando com `ipaddress.ip_address`), adicionando testes unitários com `::1`, `fe80::1`, `2001:db8::1` e `2001:db8:85a3::8a2e:370:7334`.
2. **Concluir `BUG-06` no front-end:** incluir `ADMIN_VALIDATION_ERROR` em `front/src/services/api.js` (para campos `title`, `tag`, `category`, `summary`, `description`, `content`, `cover_image_url`, `display_order`) e substituir `err instanceof Error ? err.message : ...` por `getTranslatedApiError(err, t, ...)` nos blocos `catch` de `Equipe.jsx`, `Projetos.jsx` e `Publicacoes.jsx`.
3. **Estender confirmação em 2 passos para `Projetos.jsx` e `Publicacoes.jsx` (`LGPD-02`):** replicar o padrão `Confirmar` / `Cancelar` nos botões de exclusão exibidos ao administrador nessas duas páginas.
4. **Proteger o polling de `PixDonationCard.jsx` (`BUG-05`):** verificar `isMountedRef.current` dentro do `setInterval` após `await fetchDonationStatus(...)` antes de chamar `setCharge`.
5. **Decidir/fechar `privacy_acknowledged` (`ajustes_de_lgpd.pdf`):** adicionar `privacy_acknowledged: bool = True` em `CreatePixDonationRequest` (e enviar no `PixDonationCard.jsx`) ou formalizar sua remoção do escopo em razão de a doação Pix basear-se em execução de procedimento/obrigação legal (Art. 7º II/V), não consentimento.
6. **Checklist operacional em produção (Vercel):** cadastrar `ORG_CNPJ`, `ORG_DPO_EMAIL`, `FOOD_DONATION_NOTIFY_EMAIL`, `CRON_SECRET` e confirmar `len(ASAAS_WEBHOOK_TOKEN) >= 16` antes do próximo deploy.

---

## 7. Evidências de Verificação Automatizada

Execução realizada sobre o estado atual do código durante esta auditoria:

- **Back-end (`back/`):** `uv run pytest -q --tb=short` — **97 passed** (`100%`).
- **Contratos API / Postman (`back/scripts/validate_contract.py`):** **`Contract check passed: 23 OpenAPI routes and 25 Postman requests.`**
- **Front-end (`front/`):** `npx vitest run --reporter=dot` — **12 arquivos / 82 testes aprovados (`82 passed`)**.
- **Serverless Flags (`api/`):** `npm test` — **4/4 testes aprovados**.

> **Nota de auditoria sobre os testes:** A suíte atual não detectou a falha de IPv6 comprimido (`SEC-04`, ex.: `::1`) nem a ausência de `getTranslatedApiError` nos blocos `catch` das telas administrativas (`BUG-06`), pois os casos de teste existentes ainda não exercitam esses cenários específicos.
