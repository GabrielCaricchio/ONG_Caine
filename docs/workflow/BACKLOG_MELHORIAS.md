# Backlog de Melhoria Contínua (Kaizen / QA-Sec Auditor)

Itens identificados automaticamente durante desenvolvimento, revisão e auditoria para execução contínua sem comprometer entregas em andamento:

| ID | Área | Melhoria Proposta | Prioridade | Status |
| :--- | :--- | :--- | :--- | :--- |
| IMP-001 | Front-end | Corrigir `front/index.html` que ainda aponta para o protótipo estático em vez de `/src/main.jsx` | Alta | Concluído (Fase 1) |
| IMP-002 | Front-end | Extrair CSS inline de `front/src/pages/Inicio.jsx` para `front/src/styles/inicio.css` | Média | Concluído (Fase 1) |
| IMP-003 | Front-end | Atualizar `document.title` dinamicamente por rota para leitores de tela | Média | Concluído (Fase 4) |
| IMP-004 | Segurança | Garantir CSP estrita para `js.stripe.com` em `vercel.json` e redação automática de CPF/e-mail nos logs do FastAPI | Alta | Concluído (Fases 2 e 5) |
| IMP-005 | Conteúdo | Popular `documentos/` com estatuto/requisitos reais da ONG CAINE assim que fornecidos e ajustar textos institucionais finais | Média | Aguardando usuário |
| IMP-006 | Back-end/DB | Definir política de versionamento de documentos, backups agendados e TTL no Cloud Firestore | Média | Pendente |
| IMP-007 | Front-end | Exibir resumo de transparência também em destaque na página `Como ajudar` | Baixa | Pendente |
| IMP-008 | DevOps/Vercel | Configurar `STRIPE_SECRET_KEY` + `STRIPE_WEBHOOK_SECRET` (ou `PAYMENT_PROVIDER=static_pix` + `PIX_KEY`), `FIREBASE_PROJECT_ID` + `FIREBASE_SERVICE_ACCOUNT_JSON` e `RESEND_API_KEY`/`SMTP_*` no projeto `ongcaine` da Vercel e avaliar remoção do projeto vazio `ong-caine` | Alta | Parcial (suporte implementado em código; aguarda env vars/credenciais em produção) |
| IMP-009 | Segurança/Vercel | Permitir imagens `https:` na CSP `img-src` de `vercel.json` para suportar `cover_image_url` (`https://`) em publicações sem bloqueio em produção | Média | Concluído |
| IMP-010 | Front-end/Testes | Eliminar warnings de `act(...)` em `App.test.jsx` e `OngPages.test.jsx` causados por `fetch` assíncrono inicial em `FeatureFlagsProvider` e `Projetos` | Baixa | Pendente |
