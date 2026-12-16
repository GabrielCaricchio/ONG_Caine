# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade: coleta, agrega métricas, calcula percentis e mantém o glossário educativo.
from __future__ import annotations

import math
import sys
import threading
import time
from collections import Counter, defaultdict
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

try:
    from datetime import UTC, datetime
except ImportError:  # pragma: no cover - compatibilidade com Python < 3.11
    from datetime import datetime, timezone

    UTC = timezone.utc

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from load_tests.config import TestProfile, TestTypeName  # noqa: E402
except ModuleNotFoundError as exc:
    if __name__ == "__main__":
        print(
            f"[Erro de importação] Não foi possível localizar o pacote 'load_tests': {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc
    raise

# Glossário didático exibido na GUI Tkinter e nos relatórios HTML para explicar cada métrica.
METRIC_GLOSSARY: dict[str, dict[str, str]] = {
    "rps": {
        "title": "RPS (Requisições por Segundo)",
        "short": "Quantas requisições completas o sistema atendeu por segundo.",
        "what_is": (
            "Mede a vazão (throughput) da aplicação: total de chamadas HTTP finalizadas "
            "dividido pela duração do teste."
        ),
        "purpose": (
            "Mostra a capacidade real de atendimento simultâneo. No Load Test valida se o "
            "site suporta o tráfego diário; no Stress mostra onde o sistema para de escalar."
        ),
        "ong_caine_tip": (
            "Na ONG CAINE, cada rota pública tem limite de 60 req/min por IP; como o tráfego "
            "é distribuído entre várias rotas, o RPS sustentável fica em 4 a 7 req/s por IP."
        ),
    },
    "latency_p50": {
        "title": "Latência p50 (Mediana)",
        "short": "Tempo máximo que metade (50%) das requisições levou para responder.",
        "what_is": (
            "Ordena todas as respostas da mais rápida para a mais lenta e pega o valor exato "
            "do meio (50%). É mais fiel que a média porque não distorce com picos isolados."
        ),
        "purpose": (
            "Representa a experiência típica de um visitante abrindo o site da ONG, "
            "listando projetos ou consultando a transparência."
        ),
        "ong_caine_tip": (
            "Rotas sem banco (/health, /org/info) costumam responder muito mais rápido que "
            "rotas com leitura/escrita no Firebase Firestore (/projects, /donations/pix)."
        ),
    },
    "latency_p95": {
        "title": "Latência p95",
        "short": "95% das requisições responderam até este tempo (apenas 5% foram mais lentas).",
        "what_is": (
            "Percentil 95 de tempo de resposta em milissegundos (ms). Ignora os 5% extremos, "
            "mas captura lentidões reais sentidas por parte dos usuários."
        ),
        "purpose": (
            "É o principal indicador de SLA/qualidade em engenharia de performance: revela "
            "gargalos de banco de dados, cold starts ou fila antes que a média perceba."
        ),
        "ong_caine_tip": (
            "Idealmente < 500 ms localmente e < 1.200 ms na Vercel + Firestore. Se subir muito "
            "no Soak Test, indica degradação progressiva."
        ),
    },
    "latency_p99": {
        "title": "Latência p99",
        "short": "99% das requisições responderam até este tempo (pior 1% de cauda).",
        "what_is": (
            "Mede o comportamento no pior 1% dos casos (tail latency), capturando pausas de "
            "cold start serverless, reconexão gRPC ao Firestore ou chamadas externas."
        ),
        "purpose": (
            "Ajuda a evitar que 1 em cada 100 doadores enfrente travamento ou timeout na "
            "geração do QR Code Pix."
        ),
        "ong_caine_tip": (
            "Na Vercel, funções serverless têm timeout rígido (~10-15s). Um p99 próximo desse "
            "teto sinaliza risco de HTTP 504."
        ),
    },
    "success_rate": {
        "title": "Taxa de Sucesso (2xx)",
        "short": "Percentual de requisições respondidas com HTTP 200/201 esperado.",
        "what_is": (
            "Proporção de chamadas concluídas com sucesso funcional (2xx) sobre o total de "
            "requisições disparadas no teste."
        ),
        "purpose": (
            "Garante que o sistema não apenas responde rápido, mas entrega respostas válidas "
            "de negócio sem quebrar validações ou conexões."
        ),
        "ong_caine_tip": (
            "Em Smoke, Load e Soak esperamos ~100%. Em Stress e Spike, parte vira HTTP 429 "
            "propositalmente por causa da proteção de Rate Limit."
        ),
    },
    "rate_limit_429": {
        "title": "Rate Limit (HTTP 429)",
        "short": "Bloqueio protetor da API quando passa de 60 req/min na mesma rota.",
        "what_is": (
            "Quantidade de respostas HTTP 429 ('Muitas requisições') emitidas pelo "
            "RateLimitMiddleware da FastAPI (ou proteção de borda da Vercel)."
        ),
        "purpose": (
            "Separa proteção intencional contra abuso (429) de quebra real do servidor (5xx). "
            "Prova que o escudo anti-abuso do sistema está funcionando."
        ),
        "ong_caine_tip": (
            "Definido em 60/minute por IP + método + rota em back/app/core/security.py. "
            "Em Smoke/Load deve ser 0; em Stress/Spike confirma a atuação do limite."
        ),
    },
    "server_error_5xx": {
        "title": "Falhas Reais (5xx / Timeout)",
        "short": "Erros internos (500/502/503/504) ou falhas de conexão/timeout.",
        "what_is": (
            "Soma de respostas HTTP 5xx, erros de rede e timeouts. Diferente do 429, aqui "
            "houve falha real de processamento, gateway ou banco de dados."
        ),
        "purpose": (
            "Indica o limite real de quebra da aplicação (ex.: falha Asaas 502, boot "
            "degradado 503, timeout da Vercel 504 ou exceção no Firestore)."
        ),
        "ong_caine_tip": (
            "Qualquer ocorrência em Smoke ou Load exige investigação imediata nos logs da "
            "API FastAPI e no Firebase Console."
        ),
    },
    "cold_start_vs_warm": {
        "title": "Cold Start vs. Warm",
        "short": "Diferença de latência nos primeiros segundos versus servidor aquecido.",
        "what_is": (
            "Compara a latência média da janela inicial (primeiros 3s) com o restante da "
            "execução quando as instâncias e conexões já estão ativas."
        ),
        "purpose": (
            "Essencial em arquitetura serverless (Vercel): mostra o custo de inicializar "
            "o runtime Python/FastAPI e abrir o cliente gRPC do Cloud Firestore."
        ),
        "ong_caine_tip": (
            "É normal a primeira onda na Vercel ser 2x–5x mais lenta que o regime Warm, "
            "especialmente no Spike Test quando novas instâncias sobem juntas."
        ),
    },
    "throughput_kbps": {
        "title": "Vazão de Dados (KB/s)",
        "short": "Volume médio de dados transferidos por segundo nas respostas.",
        "what_is": (
            "Total de bytes recebidos da API/Front-end dividido pelo tempo total do teste."
        ),
        "purpose": (
            "Ajuda a dimensionar consumo de banda na Vercel e identificar payloads JSON ou "
            "páginas estáticas excessivamente pesadas."
        ),
        "ong_caine_tip": (
            "A rota GET / (SPA) costuma ter payload maior que os JSONs enxutos da API."
        ),
    },
}

# Explicações dos 5 tipos de teste para a interface educativa.
TEST_TYPE_GLOSSARY: dict[str, dict[str, str]] = {
    "smoke": {
        "title": "Smoke Test (Teste de Fumaça)",
        "what_is": "Carga mínima (2 usuários virtuais por ~10s) cobrindo todas as rotas.",
        "purpose": (
            "Verificar se o ambiente Local ou Vercel está no ar, se o Firestore responde e "
            "se os contratos GET/POST funcionam antes de rodar testes pesados."
        ),
    },
    "load": {
        "title": "Load Test (Carga Normal)",
        "what_is": "Simulação de tráfego esperado (~6 usuários simultâneos por ~25s).",
        "purpose": (
            "Medir tempos de resposta (p50/p95) e RPS em condições reais de uso diário, "
            "mantendo-se dentro do Rate Limit de 60 req/min por rota."
        ),
    },
    "stress": {
        "title": "Stress Test (Estresse)",
        "what_is": "Rampa crescente em degraus (4 → 10 → 20 → 32 VUs) até saturar.",
        "purpose": (
            "Descobrir o ponto de ruptura: quando o Rate Limit (429) começa a atuar, como "
            "o Firestore reage sob alta concorrência e se surgem erros 5xx."
        ),
    },
    "spike": {
        "title": "Spike Test (Pico Súbito)",
        "what_is": "Salto repentino de 2 para 28 usuários simultâneos e retorno a 2.",
        "purpose": (
            "Testar como a Vercel cria novas instâncias serverless (cold starts em massa) "
            "durante uma campanha/divulgação repentina e se o sistema recupera após o pico."
        ),
    },
    "soak": {
        "title": "Soak / Endurance Test (Estabilidade)",
        "what_is": "Carga moderada constante por tempo prolongado (60s padrão, ajustável).",
        "purpose": (
            "Detectar degradação gradual de latência, vazamento de sockets gRPC no Firestore "
            "ou falhas intermitentes que não aparecem em testes curtos."
        ),
    },
}


# Normaliza floats não-finitos ou negativos para 0.0 com segurança.
def _safe_nonneg_float(value: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(num) or num < 0.0:
        return 0.0
    return num


# Normaliza inteiros negativos ou inválidos para >= 0.
def _safe_nonneg_int(value: int) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


# Representa uma única medição HTTP executada por um usuário virtual.
@dataclass
class RequestSample:
    """Single HTTP measurement collected by a virtual user."""

    elapsed_s: float
    endpoint_key: str
    endpoint_label: str
    method: str
    layer: str
    status_code: int
    latency_ms: float
    response_bytes: int
    expected_statuses: tuple[int, ...] = (200,)
    error_detail: str = ""

    # Sanitiza campos numéricos para impedir NaN/Inf ou valores negativos nas agregações.
    def __post_init__(self) -> None:
        self.endpoint_key = str(self.endpoint_key or "")
        self.endpoint_label = str(self.endpoint_label or "")
        self.method = str(self.method or "GET")
        self.layer = str(self.layer or "")
        self.error_detail = str(self.error_detail or "")
        self.elapsed_s = _safe_nonneg_float(self.elapsed_s)
        self.latency_ms = _safe_nonneg_float(self.latency_ms)
        self.status_code = _safe_nonneg_int(self.status_code)
        self.response_bytes = _safe_nonneg_int(self.response_bytes)
        if not self.expected_statuses:
            self.expected_statuses = (200,)
        else:
            self.expected_statuses = tuple(
                _safe_nonneg_int(code) for code in self.expected_statuses
            )

    @property
    def is_success(self) -> bool:
        return self.status_code in self.expected_statuses

    @property
    def is_rate_limited(self) -> bool:
        return self.status_code == 429

    @property
    def is_client_error(self) -> bool:
        return 400 <= self.status_code < 500 and self.status_code != 429 and not self.is_success

    @property
    def is_server_or_network_error(self) -> bool:
        return self.status_code == 0 or self.status_code >= 500


# Agregado por segundo usado para plotar gráficos temporais em tempo real.
@dataclass
class TimeBucket:
    """Per-second aggregated statistics for live time-series charts."""

    second: int
    total: int
    rps: float
    ok_count: int
    rate_limit_count: int
    error_count: int
    p50_ms: float
    p95_ms: float
    avg_ms: float


# Estatísticas consolidadas por rota/endpoint.
@dataclass
class EndpointStats:
    """Aggregated metrics for one specific endpoint."""

    key: str
    label: str
    layer: str
    total: int
    ok_count: int
    rate_limit_count: int
    client_error_count: int
    server_error_count: int
    avg_ms: float
    p50_ms: float
    p95_ms: float
    max_ms: float


# Resultado final completo de uma execução de teste de carga.
@dataclass
class TestSummary:
    """Complete summary produced at the end of a load test run."""

    __test__ = False

    test_type: TestTypeName
    title: str
    target: str
    api_base_url: str
    front_base_url: str
    started_at_iso: str
    duration_s: float
    peak_concurrency: int
    total_requests: int
    ok_count: int
    rate_limit_count: int
    client_error_count: int
    server_error_count: int
    rps: float
    throughput_kbps: float
    min_ms: float
    avg_ms: float
    p50_ms: float
    p90_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    cold_start_avg_ms: float
    warm_avg_ms: float
    status_counts: dict[str, int]
    verdict: str
    diagnosis: list[str]
    p50_2xx_ms: float = 0.0
    p95_2xx_ms: float = 0.0
    preflight_warnings: list[str] = field(default_factory=list)
    error_samples: list[str] = field(default_factory=list)
    time_series: list[TimeBucket] = field(default_factory=list)
    endpoints: list[EndpointStats] = field(default_factory=list)
    cancelled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Calcula percentil com interpolação linear sobre lista previamente ordenada.
def percentile(sorted_values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile (0-100) from sorted float values."""
    clean = [v for v in sorted_values if math.isfinite(v)]
    if not clean:
        return 0.0
    if len(clean) == 1:
        return float(clean[0])
    clamped_pct = min(100.0, max(0.0, float(pct))) if math.isfinite(pct) else 0.0
    rank = (clamped_pct / 100.0) * (len(clean) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(clean[low])
    weight = rank - low
    return float(clean[low] * (1.0 - weight) + clean[high] * weight)


# Coleta amostras concorrentes e produz snapshots ao vivo e resumo final.
class MetricsAggregator:
    """Thread-safe collector and real-time aggregator for load test samples."""

    def __init__(
        self,
        profile: TestProfile,
        target: str,
        api_url: str,
        front_url: str,
        *,
        preflight_warnings: list[str] | None = None,
    ) -> None:
        self._profile = profile
        self._target = target
        self._api_url = api_url
        self._front_url = front_url
        self._preflight_warnings = list(preflight_warnings or [])
        self._lock = threading.Lock()
        self._samples: list[RequestSample] = []
        self._started_monotonic = time.perf_counter()
        self._started_iso = datetime.now(UTC).isoformat()
        self._current_stage = profile.stages[0].name if profile.stages else "Execução"
        self._current_concurrency = profile.stages[0].concurrency if profile.stages else 1

    # Atualiza o estágio atual exibido no feedback em tempo real.
    def set_stage(self, name: str, concurrency: int) -> None:
        with self._lock:
            self._current_stage = name
            self._current_concurrency = concurrency

    # Registra uma amostra concluída de requisição HTTP.
    def record(self, sample: RequestSample) -> None:
        with self._lock:
            self._samples.append(sample)

    # Adiciona aviso operacional ao diagnóstico final de forma thread-safe.
    def add_warning(self, message: str) -> None:
        with self._lock:
            self._preflight_warnings.append(message)

    # Retorna retrato leve e seguro para atualizar terminal e GUI a cada segundo.
    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            samples = list(self._samples)
            stage_name = self._current_stage
            concurrency = self._current_concurrency
        elapsed = max(0.001, time.perf_counter() - self._started_monotonic)
        total = len(samples)
        latencies = sorted(s.latency_ms for s in samples)
        ok_latencies = sorted(s.latency_ms for s in samples if s.is_success)
        ok_count = sum(1 for s in samples if s.is_success)
        rl_count = sum(1 for s in samples if s.is_rate_limited)
        client_err = sum(1 for s in samples if s.is_client_error)
        server_err = sum(1 for s in samples if s.is_server_or_network_error)
        buckets = self._build_time_buckets(samples)

        status_counts: dict[str, int] = defaultdict(int)
        for sample in samples:
            label = "rede" if sample.status_code == 0 else str(sample.status_code)
            status_counts[label] += 1

        return {
            "test_type": self._profile.test_type,
            "title": self._profile.title,
            "stage": stage_name,
            "concurrency": concurrency,
            "elapsed_s": round(_safe_nonneg_float(elapsed), 2),
            "planned_s": round(_safe_nonneg_float(self._profile.total_duration_s), 2),
            "total_requests": total,
            "ok_count": ok_count,
            "rate_limit_count": rl_count,
            "client_error_count": client_err,
            "server_error_count": server_err,
            "rps": round(_safe_nonneg_float(total / elapsed), 2),
            "p50_ms": round(percentile(latencies, 50), 1),
            "p95_ms": round(percentile(latencies, 95), 1),
            "p99_ms": round(percentile(latencies, 99), 1),
            "p50_2xx_ms": round(percentile(ok_latencies, 50), 1),
            "p95_2xx_ms": round(percentile(ok_latencies, 95), 1),
            "avg_ms": round(_safe_nonneg_float((sum(latencies) / total) if total else 0.0), 1),
            "status_counts": dict(sorted(status_counts.items())),
            "time_series": [asdict(b) for b in buckets],
            "endpoints": [asdict(e) for e in self._build_endpoint_stats(samples)],
        }

    # Consolida todas as amostras em um TestSummary completo com diagnóstico automático.
    def finalize(self, *, cancelled: bool = False) -> TestSummary:
        with self._lock:
            samples = list(self._samples)
            warnings = list(self._preflight_warnings)

        elapsed = max(0.001, time.perf_counter() - self._started_monotonic)
        total = len(samples)
        latencies = sorted(s.latency_ms for s in samples)
        ok_latencies = sorted(s.latency_ms for s in samples if s.is_success)
        ok_count = sum(1 for s in samples if s.is_success)
        rl_count = sum(1 for s in samples if s.is_rate_limited)
        client_err = sum(1 for s in samples if s.is_client_error)
        server_err = sum(1 for s in samples if s.is_server_or_network_error)
        total_bytes = sum(s.response_bytes for s in samples)

        status_counts: dict[str, int] = defaultdict(int)
        error_counter: Counter[str] = Counter()
        for sample in samples:
            label = "timeout/rede" if sample.status_code == 0 else str(sample.status_code)
            status_counts[label] += 1
            if sample.is_server_or_network_error or sample.is_client_error:
                reason = sample.error_detail or f"HTTP {sample.status_code}"
                error_counter[f"{sample.endpoint_label} → {reason}"] += 1

        error_samples = [f"{msg} ({cnt}x)" for msg, cnt in error_counter.most_common(5)]

        cold_window = _safe_nonneg_float(self._profile.cold_start_window_s)
        cold_samples = [s.latency_ms for s in samples if s.elapsed_s <= cold_window]
        warm_samples = [s.latency_ms for s in samples if s.elapsed_s > cold_window]
        cold_avg = (sum(cold_samples) / len(cold_samples)) if cold_samples else 0.0
        warm_avg = (sum(warm_samples) / len(warm_samples)) if warm_samples else cold_avg

        p50 = percentile(latencies, 50)
        p90 = percentile(latencies, 90)
        p95 = percentile(latencies, 95)
        p99 = percentile(latencies, 99)
        p50_2xx = percentile(ok_latencies, 50)
        p95_2xx = percentile(ok_latencies, 95)
        avg_ms = (sum(latencies) / total) if total else 0.0

        buckets = self._build_time_buckets(samples)
        endpoint_stats = self._build_endpoint_stats(samples)
        verdict, diagnosis = self._diagnose(
            total=total,
            ok_count=ok_count,
            rl_count=rl_count,
            client_err=client_err,
            server_err=server_err,
            p95=p95,
            p95_2xx=p95_2xx,
            cold_avg=cold_avg,
            warm_avg=warm_avg,
            buckets=buckets,
            error_samples=error_samples,
            warnings=warnings,
            cancelled=cancelled,
        )

        return TestSummary(
            test_type=self._profile.test_type,
            title=self._profile.title,
            target=self._target,
            api_base_url=self._api_url,
            front_base_url=self._front_url,
            started_at_iso=self._started_iso,
            duration_s=round(elapsed, 2),
            peak_concurrency=self._profile.peak_concurrency,
            total_requests=total,
            ok_count=ok_count,
            rate_limit_count=rl_count,
            client_error_count=client_err,
            server_error_count=server_err,
            rps=round(total / elapsed, 2),
            throughput_kbps=round((total_bytes / 1024.0) / elapsed, 2),
            min_ms=round(latencies[0], 1) if latencies else 0.0,
            avg_ms=round(avg_ms, 1),
            p50_ms=round(p50, 1),
            p90_ms=round(p90, 1),
            p95_ms=round(p95, 1),
            p99_ms=round(p99, 1),
            max_ms=round(latencies[-1], 1) if latencies else 0.0,
            cold_start_avg_ms=round(cold_avg, 1),
            warm_avg_ms=round(warm_avg, 1),
            status_counts=dict(sorted(status_counts.items())),
            verdict=verdict,
            diagnosis=diagnosis,
            p50_2xx_ms=round(p50_2xx, 1),
            p95_2xx_ms=round(p95_2xx, 1),
            preflight_warnings=warnings,
            error_samples=error_samples,
            time_series=buckets,
            endpoints=endpoint_stats,
            cancelled=cancelled,
        )

    # Agrupa amostras segundo a segundo para alimentar gráficos temporais.
    def _build_time_buckets(self, samples: list[RequestSample]) -> list[TimeBucket]:
        grouped: dict[int, list[RequestSample]] = defaultdict(list)
        for s in samples:
            sec = max(1, int(s.elapsed_s) + 1)
            grouped[sec].append(s)

        buckets: list[TimeBucket] = []
        for sec in sorted(grouped):
            rows = grouped[sec]
            lats = sorted(r.latency_ms for r in rows)
            n = len(rows)
            buckets.append(
                TimeBucket(
                    second=sec,
                    total=n,
                    rps=float(n),
                    ok_count=sum(1 for r in rows if r.is_success),
                    rate_limit_count=sum(1 for r in rows if r.is_rate_limited),
                    error_count=sum(
                        1 for r in rows if r.is_server_or_network_error or r.is_client_error
                    ),
                    p50_ms=round(percentile(lats, 50), 1),
                    p95_ms=round(percentile(lats, 95), 1),
                    avg_ms=round(sum(lats) / n, 1) if n else 0.0,
                )
            )
        return buckets

    # Agrupa estatísticas por rota para identificar gargalos entre camadas.
    def _build_endpoint_stats(self, samples: list[RequestSample]) -> list[EndpointStats]:
        grouped: dict[str, list[RequestSample]] = defaultdict(list)
        for s in samples:
            grouped[s.endpoint_key].append(s)

        rows: list[EndpointStats] = []
        for key, items in grouped.items():
            lats = sorted(i.latency_ms for i in items)
            n = len(items)
            rows.append(
                EndpointStats(
                    key=key,
                    label=items[0].endpoint_label,
                    layer=items[0].layer,
                    total=n,
                    ok_count=sum(1 for i in items if i.is_success),
                    rate_limit_count=sum(1 for i in items if i.is_rate_limited),
                    client_error_count=sum(1 for i in items if i.is_client_error),
                    server_error_count=sum(1 for i in items if i.is_server_or_network_error),
                    avg_ms=round(sum(lats) / n, 1) if n else 0.0,
                    p50_ms=round(percentile(lats, 50), 1),
                    p95_ms=round(percentile(lats, 95), 1),
                    max_ms=round(lats[-1], 1) if lats else 0.0,
                )
            )
        rows.sort(key=lambda item: item.p95_ms, reverse=True)
        return rows

    # Gera veredito e frases explicativas sobre comportamento do sistema durante o teste.
    def _diagnose(
        self,
        *,
        total: int,
        ok_count: int,
        rl_count: int,
        client_err: int,
        server_err: int,
        p95: float,
        p95_2xx: float,
        cold_avg: float,
        warm_avg: float,
        buckets: list[TimeBucket],
        error_samples: list[str],
        warnings: list[str],
        cancelled: bool,
    ) -> tuple[str, list[str]]:
        notes: list[str] = [f"Pré-checagem: {w}" for w in warnings]
        if cancelled:
            notes.append("Execução interrompida manualmente pelo usuário antes do fim previsto.")
        if total == 0:
            return "FALHA", notes + [
                "Nenhuma requisição foi concluída. Verifique a URL ou se o servidor está ativo."
            ]

        server_err_pct = (server_err / total) * 100.0
        rl_pct = (rl_count / total) * 100.0
        max_5xx_pct = _safe_nonneg_float(self._profile.max_expected_5xx_pct)

        verdict = "APROVADO"
        if server_err_pct > max_5xx_pct:
            verdict = "FALHA"
            notes.append(
                f"Erros reais (5xx/timeout): {server_err}/{total} ({server_err_pct:.1f}%), "
                f"acima do limite esperado ({max_5xx_pct:.1f}%)."
            )
        elif ok_count == 0:
            if self._profile.allow_rate_limit_429 and rl_count == total:
                verdict = "ATENCAO"
                notes.append(
                    "100% bloqueado por HTTP 429 (janela de 60s ainda saturada de teste "
                    "anterior; aguarde 60s para medir a transição 2xx → 429)."
                )
            else:
                verdict = "FALHA"
                notes.append(
                    "Nenhuma requisição retornou sucesso (2xx); verifique conectividade e rotas."
                )
        elif client_err > 0:
            verdict = "ATENCAO"
            notes.append(
                f"Foram registrados {client_err} erros 4xx (não-429); confira payloads/headers."
            )

        if error_samples:
            notes.append(f"Principais causas de erro: {' | '.join(error_samples[:3])}.")

        if rl_count > 0:
            if self._profile.allow_rate_limit_429:
                notes.append(
                    f"Rate Limit (HTTP 429) atuou em {rl_count} reqs ({rl_pct:.1f}%) — escudo "
                    f"ativo. Latência p95 das respostas 2xx reais: {p95_2xx:.0f} ms."
                )
            else:
                if verdict == "APROVADO":
                    verdict = "ATENCAO"
                notes.append(
                    f"Rate Limit (HTTP 429) atingido {rl_count}x mesmo com cadência controlada "
                    "(verifique janela anterior de 60s ou concorrência)."
                )
        elif self._profile.allow_rate_limit_429:
            notes.append(
                "Nenhum HTTP 429 ocorreu neste pico/estresse; o sistema absorveu a carga ou o "
                "tráfego foi distribuído abaixo de 60 req/min por rota."
            )

        if cold_avg > 0 and warm_avg > 0 and cold_avg > warm_avg * 1.6:
            ratio = cold_avg / warm_avg
            notes.append(
                f"Cold Start detectado nos primeiros segundos: média inicial {cold_avg:.0f} ms "
                f"({ratio:.1f}x maior que o regime aquecido de {warm_avg:.0f} ms)."
            )

        if self._profile.test_type == "soak" and len(buckets) >= 6:
            mid = len(buckets) // 2
            first_half = sum(b.p95_ms for b in buckets[:mid]) / mid
            second_half = sum(b.p95_ms for b in buckets[mid:]) / (len(buckets) - mid)
            if first_half > 0 and second_half > first_half * 1.35:
                if verdict == "APROVADO":
                    verdict = "ATENCAO"
                notes.append(
                    f"Tendência de alta na latência p95 durante o Soak "
                    f"({first_half:.0f} ms → {second_half:.0f} ms)."
                )
            else:
                notes.append(
                    f"Latência estável no Soak ({first_half:.0f} ms → {second_half:.0f} ms)."
                )

        effective_p95 = p95_2xx if ok_count > 0 else p95
        if effective_p95 > 2000 and verdict == "APROVADO":
            verdict = "ATENCAO"
            notes.append(
                f"Latência p95 das respostas 2xx elevada ({effective_p95:.0f} ms); "
                "investigue rotas mais lentas."
            )
        elif verdict == "APROVADO":
            if rl_count > 0:
                notes.append(
                    f"Sem falhas 5xx: {ok_count} sucessos 2xx (p95={p95_2xx:.0f} ms) e "
                    f"{rl_count} bloqueios esperados 429."
                )
            else:
                notes.append(
                    f"Desempenho saudável: p95 em {p95:.0f} ms com {ok_count}/{total} sucessos."
                )

        return verdict, notes


# Configura stdout/stderr para UTF-8 no Windows sem falhar em terminais redirecionados.
def _configure_console_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with suppress(AttributeError, OSError, ValueError):
                reconfigure(encoding="utf-8", errors="replace")


# Imprime mensagem protegendo contra UnicodeEncodeError e ausência de console.
def _safe_print(text: str, *, stderr: bool = False) -> None:
    stream = sys.stderr if stderr else sys.stdout
    if stream is None:
        return
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        safe = text.encode(enc, errors="replace").decode(enc, errors="replace")
        with suppress(OSError):
            print(safe, file=stream)
    except OSError:
        return


# Ponto de entrada seguro quando o módulo é executado diretamente pelo botão Play da IDE.
def main() -> int:
    """Run a safe in-memory self-check and display usage guidance when invoked directly."""
    _configure_console_streams()
    try:
        profile = TestProfile(test_type="smoke", title="Smoke Self-Check", subtitle="")
        aggregator = MetricsAggregator(
            profile=profile,
            target="local",
            api_url="http://127.0.0.1:8000",
            front_url="",
        )
        aggregator.record(
            RequestSample(
                elapsed_s=0.1,
                endpoint_key="api_health",
                endpoint_label="GET /api/v1/health",
                method="GET",
                layer="api",
                status_code=200,
                latency_ms=12.5,
                response_bytes=64,
            )
        )
        summary = aggregator.finalize()
        _safe_print("[load_tests/metrics.py] Módulo interno de coleta e cálculo de métricas.")
        _safe_print(
            f"  Verificação em memória OK: {summary.total_requests} amostra, "
            f"p50={summary.p50_ms:.1f}ms, glossário com {len(METRIC_GLOSSARY)} métricas e "
            f"{len(TEST_TYPE_GLOSSARY)} tipos de teste."
        )
        _safe_print("\nPara executar os testes de carga, utilize um dos pontos de entrada:")
        _safe_print("  - Interface gráfica: python load_tests/gui_app.py")
        _safe_print("  - Suíte completa:    python load_tests/run_all.py --target local")
        _safe_print("  - Smoke test:        python load_tests/smoke_test.py --target local")
        return 0
    except KeyboardInterrupt:
        _safe_print("\n[!] Execução interrompida pelo usuário.", stderr=True)
        return 130
    except Exception as exc:
        _safe_print(f"\n[Erro inesperado em metrics.py] {type(exc).__name__}: {exc}", stderr=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
