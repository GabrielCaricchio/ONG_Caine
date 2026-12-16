# Suíte de Testes de Carga — Plataforma ONG CAINE

Conjunto de testes de carga adaptado à arquitetura da **ONG CAINE**:

- **Front-end:** React 19 + Vite 8 (`http://localhost:5173` / Docker Nginx `http://127.0.0.1:8080`)
- **Node Serverless (Vercel):** `/api/flags` (`api/flags.ts`)
- **Back-end:** Python + FastAPI (`http://127.0.0.1:8000` local / `api/index.py` na Vercel)
- **Banco de Dados:** Firebase Cloud Firestore (`donations`, `contact_messages`, `projects`, `publications`)
- **Proteções mapeadas:** Rate Limit de **`60/minute` por IP + método + rota** (`HTTP 429`) e validação de CPF MOD-11 / consentimento LGPD.
- **Autodetecção Local & Pré-check:** No modo `local`, a suíte sonda automaticamente `127.0.0.1:8080` (Docker Nginx) e `localhost:5173` (Vite) junto com `127.0.0.1:8000`, e consulta `/api/v1/org/info` antes de iniciar para evitar falsos `503` se o ambiente local estiver sem `PIX_KEY`/`ASAAS_API_KEY`.

---

## Arquivos disponíveis

| Arquivo                       | Função                                                                                                                                                                      |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `load_tests/gui_app.py`     | **Aplicativo gráfico (Tkinter)** com clique único, seletor Local/Vercel, gráficos ao vivo e explicações das métricas                                              |
| `load_tests/run_all.py`     | **Executor principal** que roda os 5 testes em sequência (`Smoke → Load → Soak → Spike → Stress`, mantendo os testes de regime normal livres da saturação 429) |
| `load_tests/smoke_test.py`  | **Smoke Test** (2 VUs, 10s): verifica disponibilidade e respostas básicas GET/POST                                                                                     |
| `load_tests/load_test.py`   | **Load Test** (6 VUs, 25s): simula tráfego normal respeitando `<60 req/min/rota`                                                                                     |
| `load_tests/stress_test.py` | **Stress Test** (4→32 VUs, 30s): sobe carga em degraus para identificar saturação e disparo de `429` vs `5xx`                                                    |
| `load_tests/spike_test.py`  | **Spike Test** (2→28→2 VUs, 25s): avalia reação a *cold starts* simultâneos na Vercel e recuperação                                                            |
| `load_tests/soak_test.py`   | **Soak Test** (4 VUs, 60s): avalia estabilidade contínua da latência e conexões com Firestore                                                                        |

---

## Como executar pela Interface Gráfica (Tkinter)

Na raiz do repositório (`ONG_Caine/`):

```powershell
python load_tests/gui_app.py
```

*(Ou usando o ambiente do back-end: `back\.venv\Scripts\python.exe load_tests\gui_app.py`)*

Na interface você pode:

1. Ao abrir ou alternar para **Local**, a interface detecta automaticamente **Docker (`8080`)** ou **Vite (`5173`)** e possui botões rápidos **Detectar Local** e **Chave Local** (`change-me-local-admin-key`). Alternar para **Vercel** aponta para `https://ongcaine.vercel.app`.
2. Clicar em qualquer botão individual (**Smoke**, **Load**, **Stress**, **Spike**, **Soak**) ou em **Executar Todos (Suíte)**.
3. Passar o mouse ou clicar nos cartões de KPI (**RPS**, **p50**, **p95**, **p99**, **Sucesso 2xx**, **Rate Limit 429**, **Falhas 5xx**) para ler **o que é** e **para que serve** cada dado.
4. Visualizar gráficos em tempo real, desempenho por endpoint, histórico de execuções e exportar em **HTML** ou **CSV**.

---

## Como executar pelo Terminal

### 1. Teste individual

```powershell
# Ambiente Local (API em 127.0.0.1:8000 e Front em localhost:5173)
python load_tests/smoke_test.py --target local
python load_tests/load_test.py --target local --duration 30 --users 8

# Somente API local (sem precisar do front Vite/Nginx rodando)
python load_tests/smoke_test.py --target local --no-front

# Produção na Vercel (https://ongcaine.vercel.app)
python load_tests/smoke_test.py --target vercel
python load_tests/load_test.py --target vercel
```

### 2. Suíte completa (`run_all.py`)

```powershell
# Local
python load_tests/run_all.py --target local

# Vercel com exportação de relatório HTML
python load_tests/run_all.py --target vercel --export-html load_tests/reports/resumo_vercel.html
```

---

## Cuidados em Produção (`https://ongcaine.vercel.app/`)

- Os testes executam tanto `GET` quanto `POST` (`/api/v1/contact` com categoria `"duvidas"` para evitar e-mails de doação de alimentos, e `/api/v1/donations/pix` com valor mínimo R$ 5,00 e CPF sintético válido). Portanto, execuções contra a Vercel gravam registros reais de teste no Firestore.
- Os testes **Stress** e **Spike** ultrapassam intencionalmente `60 req/min` por rota para validar o `HTTP 429`. Evite dispará-los repetidamente em sequência contra a produção para não acionar bloqueio temporário de IP pela proteção DDoS da Vercel.
