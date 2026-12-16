# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade: executa pré-checagem, estágios via httpx/urllib e polling Pix encadeado.
from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from load_tests.config import (  # noqa: E402
        EndpointSpec,
        LoadStage,
        TargetConfig,
        TestProfile,
        build_target_config,
        get_active_endpoints,
    )
    from load_tests.metrics import (  # noqa: E402
        MetricsAggregator,
        RequestSample,
        TestSummary,
    )
except ModuleNotFoundError as exc:
    if __name__ == "__main__":
        print(
            f"[Erro de importação] Não foi possível localizar o pacote 'load_tests': {exc}",
            file=sys.stderr,
        )
        raise SystemExit(1) from exc
    raise

_httpx: Any
try:
    import httpx as _httpx_mod

    _httpx = _httpx_mod
    HAS_HTTPX = True
except ImportError:  # pragma: no cover - fallback automático se rodar fora da venv
    _httpx = None
    HAS_HTTPX = False

_FIRST_NAMES = ("Maria", "João", "Ana", "Lucas", "Clara", "Pedro", "Julia", "Rafael")
_LAST_NAMES = ("Silva", "Santos", "Oliveira", "Souza", "Pereira", "Costa", "Lima", "Rocha")
logger = logging.getLogger(__name__)


# Resultado da pré-checagem de /api/v1/org/info antes de iniciar carga.
@dataclass
class PreflightResult:
    """Result of pre-run capability probe against /api/v1/org/info."""

    reachable: bool = True
    payment_provider: str = ""
    pix_key_configured: bool = True
    warnings: list[str] = field(default_factory=list)


# Valida e normaliza URLs HTTP/HTTPS, adicionando http:// quando o esquema foi omitido.
def normalize_http_url(raw_url: str, *, allow_empty: bool = False) -> str:
    """Validate and normalize an HTTP/HTTPS base URL, adding http:// if omitted."""
    if not isinstance(raw_url, str):
        raise ValueError("URL inválida (esperado texto).")
    cleaned = raw_url.strip().rstrip("/")
    if not cleaned:
        if allow_empty:
            return ""
        raise ValueError("URL não pode ser vazia.")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError(f"URL contém espaços inválidos: {raw_url}")
    candidate = cleaned if "://" in cleaned else f"http://{cleaned}"
    parsed = urllib.parse.urlsplit(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"URL inválida (use http:// ou https://): {raw_url}")
    return candidate.rstrip("/")


# Garante timeout finito e positivo em segundos para clientes HTTP.
def _safe_timeout(value: float, default: float = 15.0) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num) or num <= 0.0:
        return default
    return min(300.0, max(0.5, num))


# Extrai mensagem curta de erro de respostas JSON FastAPI ou texto bruto.
def extract_error_detail(status_code: int, raw_bytes: bytes) -> str:
    """Extract a concise sanitized error message from an HTTP response body."""
    if not raw_bytes:
        return f"HTTP {status_code}"
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "detail" in parsed:
            detail = parsed["detail"]
            if isinstance(detail, str) and detail.strip():
                return f"HTTP {status_code}: {detail.strip()[:120]}"
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.debug("Corpo de erro não-JSON (%s): %s", status_code, exc)
    return f"HTTP {status_code}: {text[:100]}" if text else f"HTTP {status_code}"


# Verifica /api/v1/org/info para detectar Pix sem credenciais em ambiente local.
def preflight_check(cfg: TargetConfig) -> PreflightResult:
    """Probe /api/v1/org/info to detect missing local Pix configuration before running."""
    warnings = list(cfg.discovery_notes)
    try:
        api_base = normalize_http_url(cfg.api_base_url)
    except ValueError as exc:
        warnings.append(f"URL da API inválida no pré-check: {exc}")
        return PreflightResult(reachable=False, warnings=warnings)

    url = f"{api_base}/api/v1/org/info"
    timeout = min(5.0, _safe_timeout(cfg.timeout_s))
    req = urllib.request.Request(url=url, headers={"Accept": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            raw_body = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw_body)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            warnings.append("Pré-check /org/info recebeu 429 (janela ainda ativa); prosseguindo.")
            return PreflightResult(reachable=True, warnings=warnings)
        warnings.append(f"Pré-check /org/info retornou HTTP {exc.code}.")
        return PreflightResult(reachable=False, warnings=warnings)
    except json.JSONDecodeError:
        warnings.append(
            f"Pré-check /org/info em {url} retornou resposta não-JSON "
            "(verifique se a URL aponta para a API FastAPI)."
        )
        return PreflightResult(reachable=False, warnings=warnings)
    except Exception as exc:
        warnings.append(f"Pré-check falhou ao conectar em {url}: {type(exc).__name__}.")
        return PreflightResult(reachable=False, warnings=warnings)

    if not isinstance(data, dict):
        warnings.append("Pré-check /org/info retornou JSON inesperado (esperado objeto).")
        return PreflightResult(reachable=False, warnings=warnings)

    provider = str(data.get("payment_provider") or "").strip()
    pix_key = str(data.get("pix_key") or "").strip()
    if cfg.target == "local" and provider == "asaas" and not pix_key:
        cfg.skip_pix_write = True
        warnings.append(
            "Local com payment_provider=asaas e pix_key vazio em /org/info; "
            "POST /donations/pix ignorado para evitar 503 (recrie o Docker ou defina PIX_KEY)."
        )
        return PreflightResult(
            reachable=True,
            payment_provider=provider,
            pix_key_configured=False,
            warnings=warnings,
        )

    return PreflightResult(
        reachable=True,
        payment_provider=provider,
        pix_key_configured=bool(pix_key) or provider == "asaas",
        warnings=warnings,
    )


# Gera um CPF sintético com 11 dígitos e dígitos verificadores MOD-11 válidos.
def generate_valid_cpf(rng: random.Random | None = None) -> str:
    """Generate a synthetically valid 11-digit Brazilian CPF (MOD-11)."""
    gen = rng or random.Random()  # noqa: S311 - dado sintético não-criptográfico para teste
    while True:
        base = [gen.randint(0, 9) for _ in range(9)]
        if len(set(base)) > 1:
            break

    for check_idx in (9, 10):
        total = sum(base[i] * (check_idx + 1 - i) for i in range(check_idx))
        digit = (total * 10) % 11
        if digit == 10:
            digit = 0
        base.append(digit)
    return "".join(str(d) for d in base)


# Monta corpo JSON e headers válidos para rotas de escrita (contato e Pix).
def build_request_data(
    spec: EndpointSpec,
    cfg: TargetConfig,
    rng: random.Random,
) -> tuple[dict[str, str], dict[str, Any] | None]:
    """Build valid headers and JSON body for an endpoint request."""
    headers: dict[str, str] = {"Accept": "application/json"}
    if spec.requires_admin and cfg.admin_api_key:
        headers["X-Admin-Key"] = cfg.admin_api_key

    if spec.method != "POST":
        return headers, None

    headers["Content-Type"] = "application/json"
    full_name = f"{rng.choice(_FIRST_NAMES)} {rng.choice(_LAST_NAMES)}"

    if spec.key == "write_contact":
        # Categoria 'duvidas' testa Firestore sem disparar e-mails de doação de alimentos.
        body = {
            "category": "duvidas",
            "sender_name": f"{full_name} (Teste Carga)",
            "sender_contact": f"carga.{uuid4().hex[:8]}@exemplo.ong.br",
            "message": "Mensagem automática de verificação de carga da plataforma ONG CAINE.",
            "lgpd_consent": True,
        }
        return headers, body

    if spec.key == "write_donation_pix":
        headers["Idempotency-Key"] = f"loadtest-{uuid4()}"
        body = {
            "amount_cents": 500,
            "donor_name": f"{full_name} (Teste)",
            "donor_email": f"doador.{uuid4().hex[:8]}@exemplo.ong.br",
            "donor_cpf": generate_valid_cpf(rng),
        }
        return headers, body

    return headers, {}


# Controla a cadência por rota com janela de 60s e espaçamento uniforme (token bucket).
class RoutePacer:
    """Thread/async-safe per-route pacer enforcing steady rate below 60 req/min."""

    def __init__(self, max_rpm_per_route: int, *, uniform_spacing: bool = True) -> None:
        self._max_rpm = max(1, max_rpm_per_route)
        self._uniform_spacing = uniform_spacing
        self._min_interval_s = (60.0 / self._max_rpm) if uniform_spacing else 0.0
        self._lock = threading.Lock()
        self._windows: dict[str, deque[float]] = {}
        self._last_hit: dict[str, float] = {}

    @staticmethod
    def _weighted_pick(endpoints: list[EndpointSpec], rng: random.Random) -> EndpointSpec:
        weights = [max(0, int(e.weight)) for e in endpoints]
        if sum(weights) <= 0:
            return rng.choice(endpoints)
        return rng.choices(endpoints, weights=weights, k=1)[0]

    def pick_ready_endpoint(
        self,
        endpoints: list[EndpointSpec],
        rng: random.Random,
        *,
        respect_limit: bool,
    ) -> EndpointSpec | None:
        if not endpoints:
            return None
        if not respect_limit:
            return self._weighted_pick(endpoints, rng)

        now = time.monotonic()
        with self._lock:
            candidates: list[EndpointSpec] = []
            for spec in endpoints:
                win = self._windows.setdefault(spec.key, deque())
                while win and now - win[0] >= 60.0:
                    win.popleft()
                if len(win) >= self._max_rpm:
                    continue
                last = self._last_hit.get(spec.key)
                if self._uniform_spacing and last is not None:
                    if now - last < self._min_interval_s:
                        continue
                candidates.append(spec)
            if not candidates:
                return None
            chosen = self._weighted_pick(candidates, rng)
            self._windows[chosen.key].append(now)
            self._last_hit[chosen.key] = now
            return chosen


# Orquestra a execução de todos os estágios de um TestProfile e reporta progresso ao vivo.
class LoadTestRunner:
    """Executes staged load test profiles against local or Vercel targets."""

    def __init__(
        self,
        cfg: TargetConfig,
        profile: TestProfile,
        *,
        on_tick: Callable[[dict[str, Any]], None] | None = None,
        stop_event: threading.Event | None = None,
        shared_pacer: RoutePacer | None = None,
        run_preflight: bool = True,
    ) -> None:
        self._cfg = cfg
        self._profile = profile
        self._on_tick = on_tick
        self._stop_event = stop_event or threading.Event()
        self._pacer = shared_pacer or RoutePacer(cfg.safe_route_rpm)
        self._run_preflight = run_preflight
        self._donation_lock = threading.Lock()
        self._created_donation_ids: deque[str] = deque(maxlen=50)
        self._started_monotonic = 0.0
        self._endpoints: list[EndpointSpec] = []
        self._aggregator: MetricsAggregator | None = None

    # Emite snapshot ao callback externo sem deixar exceções de UI derrubarem o motor.
    def _safe_emit_tick(self, snap: dict[str, Any]) -> None:
        if self._on_tick is None:
            return
        try:
            self._on_tick(snap)
        except Exception as exc:
            logger.warning("Erro no callback on_tick ignorado: %s", exc)

    # Executa o teste de forma síncrona (seguro para CLI, threads e loops já ativos).
    def run(self) -> TestSummary:
        """Run preflight (optional) and all stages, returning the final TestSummary."""
        preflight_warnings = list(self._cfg.discovery_notes)
        preflight_reachable = True
        try:
            self._cfg.api_base_url = normalize_http_url(self._cfg.api_base_url)
            if self._cfg.include_front and self._cfg.front_base_url:
                self._cfg.front_base_url = normalize_http_url(
                    self._cfg.front_base_url, allow_empty=True
                )
        except ValueError as exc:
            preflight_reachable = False
            preflight_warnings.append(str(exc))

        if preflight_reachable and self._run_preflight:
            pre = preflight_check(self._cfg)
            preflight_warnings = pre.warnings
            preflight_reachable = pre.reachable

        self._endpoints = get_active_endpoints(self._cfg)
        self._aggregator = MetricsAggregator(
            profile=self._profile,
            target=self._cfg.target,
            api_url=self._cfg.api_base_url,
            front_url=self._cfg.front_base_url,
            preflight_warnings=preflight_warnings,
        )

        if not preflight_reachable or not self._endpoints:
            return self._aggregator.finalize(cancelled=False)

        self._started_monotonic = time.perf_counter()
        try:
            if HAS_HTTPX:
                self._run_async_entrypoint()
            else:
                self._run_threaded_urllib()
        except Exception as exc:
            logger.exception("Falha inesperada durante a execução do motor de carga: %s", exc)
            self._aggregator.add_warning(
                f"Erro interno no motor de carga ({type(exc).__name__}): {exc}"
            )

        return self._aggregator.finalize(cancelled=self._stop_event.is_set())

    # Executa a rotina assíncrona com fallback de thread caso já haja event loop ativo.
    def _run_async_entrypoint(self) -> None:
        try:
            asyncio.get_running_loop()
            loop_active = True
        except RuntimeError:
            loop_active = False

        if not loop_active:
            asyncio.run(self._run_async_httpx())
            return

        errors: list[BaseException] = []

        def runner_thread() -> None:
            try:
                asyncio.run(self._run_async_httpx())
            except BaseException as exc:  # pragma: no cover - proteção defensiva
                errors.append(exc)

        helper = threading.Thread(target=runner_thread, daemon=True)
        helper.start()
        helper.join()
        if errors:
            raise errors[0]

    # Filtra donation_status quando nenhuma doação Pix foi criada nesta execução ainda.
    def _eligible_endpoints(self) -> list[EndpointSpec]:
        with self._donation_lock:
            has_donation = bool(self._created_donation_ids)
        if has_donation:
            return self._endpoints
        return [ep for ep in self._endpoints if ep.key != "donation_status"]

    # Resolve a URL completa da rota, preenchendo {donation_id} no polling de status.
    def _build_url(self, spec: EndpointSpec, rng: random.Random) -> str:
        base = self._cfg.front_base_url if spec.is_front else self._cfg.api_base_url
        path = spec.path
        if spec.key == "donation_status":
            with self._donation_lock:
                ids = list(self._created_donation_ids)
            chosen_id = rng.choice(ids) if ids else "missing"
            path = path.replace("{donation_id}", chosen_id)
        return f"{base}{path}"

    # Armazena donation_id retornado por POST /donations/pix para polling em seguida.
    def _maybe_capture_donation_id(
        self, spec: EndpointSpec, status_code: int, raw_bytes: bytes
    ) -> None:
        if spec.key != "write_donation_pix" or status_code != 201:
            return
        try:
            payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
            if not isinstance(payload, dict):
                return
            donation_id = str(payload.get("donation_id") or "").strip()
            if donation_id:
                with self._donation_lock:
                    self._created_donation_ids.append(donation_id)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            logger.debug("Resposta Pix sem donation_id legível: %s", exc)

    # Executa via asyncio + httpx.AsyncClient com pooling de conexões.
    async def _run_async_httpx(self) -> None:
        assert _httpx is not None
        assert self._aggregator is not None
        limits = _httpx.Limits(max_connections=120, max_keepalive_connections=40)
        timeout = _httpx.Timeout(_safe_timeout(self._cfg.timeout_s))
        async with _httpx.AsyncClient(
            limits=limits,
            timeout=timeout,
            follow_redirects=True,
        ) as client:
            tick_stop = asyncio.Event()
            ticker = asyncio.create_task(self._tick_loop_async(tick_stop))
            try:
                for stage in self._profile.stages:
                    if self._stop_event.is_set():
                        break
                    await self._run_stage_async(client, stage)
            finally:
                tick_stop.set()
                if not ticker.done():
                    try:
                        await asyncio.wait_for(ticker, timeout=1.0)
                    except asyncio.TimeoutError:  # noqa: UP024 - compatibilidade Python < 3.11
                        ticker.cancel()
                        with suppress(asyncio.CancelledError):
                            await ticker
                else:
                    with suppress(asyncio.CancelledError):
                        await ticker
                self._safe_emit_tick(self._aggregator.snapshot())

    # Emite snapshots de progresso a cada segundo durante a execução assíncrona.
    async def _tick_loop_async(self, tick_stop: asyncio.Event) -> None:
        assert self._aggregator is not None
        while not tick_stop.is_set() and not self._stop_event.is_set():
            try:
                await asyncio.wait_for(tick_stop.wait(), timeout=1.0)
                break
            except asyncio.TimeoutError:  # noqa: UP024 - compatibilidade Python < 3.11
                self._safe_emit_tick(self._aggregator.snapshot())

    # Executa um único estágio gerenciando o pool de workers assíncronos.
    async def _run_stage_async(self, client: Any, stage: LoadStage) -> None:
        assert self._aggregator is not None
        concurrency = max(1, int(stage.concurrency))
        duration_s = (
            max(0.1, float(stage.duration_s)) if math.isfinite(stage.duration_s) else 1.0
        )
        self._aggregator.set_stage(stage.name, concurrency)
        stage_end = time.perf_counter() + duration_s

        async def worker(worker_id: int) -> None:
            rng = random.Random(hash((worker_id, stage.name, time.time_ns())))  # noqa: S311
            while not self._stop_event.is_set() and time.perf_counter() < stage_end:
                spec = self._pacer.pick_ready_endpoint(
                    self._eligible_endpoints(),
                    rng,
                    respect_limit=stage.respect_rate_limit,
                )
                if spec is None:
                    await asyncio.sleep(0.1)
                    continue

                await self._execute_httpx_request(client, spec, rng)
                if stage.think_time_ms > 0 and not self._stop_event.is_set():
                    jitter = rng.uniform(0.75, 1.25)
                    await asyncio.sleep((stage.think_time_ms / 1000.0) * jitter)

        tasks = [asyncio.create_task(worker(idx)) for idx in range(concurrency)]
        await asyncio.gather(*tasks)

    # Dispara uma requisição individual via httpx e registra latência/status no agregador.
    async def _execute_httpx_request(
        self,
        client: Any,
        spec: EndpointSpec,
        rng: random.Random,
    ) -> None:
        assert self._aggregator is not None
        t0 = time.perf_counter()
        status_code = 0
        resp_bytes = 0
        err_detail = ""
        try:
            url = self._build_url(spec, rng)
            headers, body = build_request_data(spec, self._cfg, rng)
            resp = await client.request(
                method=spec.method,
                url=url,
                headers=headers,
                json=body,
            )
            status_code = int(resp.status_code)
            raw_content = resp.content
            resp_bytes = len(raw_content)
            self._maybe_capture_donation_id(spec, status_code, raw_content)
            if status_code not in spec.expected_statuses and status_code != 429:
                err_detail = extract_error_detail(status_code, raw_content)
        except Exception as exc:
            err_detail = f"{type(exc).__name__}: {exc}"

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self._aggregator.record(
            RequestSample(
                elapsed_s=time.perf_counter() - self._started_monotonic,
                endpoint_key=spec.key,
                endpoint_label=spec.label,
                method=spec.method,
                layer=spec.layer,
                status_code=status_code,
                latency_ms=elapsed_ms,
                response_bytes=resp_bytes,
                expected_statuses=spec.expected_statuses,
                error_detail=err_detail,
            )
        )

    # Fallback com biblioteca padrão (urllib + threads) quando httpx não está instalado.
    def _run_threaded_urllib(self) -> None:
        assert self._aggregator is not None
        stop_ticker = threading.Event()

        def ticker() -> None:
            assert self._aggregator is not None
            while not stop_ticker.wait(1.0) and not self._stop_event.is_set():
                self._safe_emit_tick(self._aggregator.snapshot())

        ticker_thread = threading.Thread(target=ticker, daemon=True)
        ticker_thread.start()
        try:
            for stage in self._profile.stages:
                if self._stop_event.is_set():
                    break
                self._run_stage_urllib(stage)
        finally:
            stop_ticker.set()
            ticker_thread.join(timeout=1.5)
            self._safe_emit_tick(self._aggregator.snapshot())

    # Executa um estágio usando ThreadPoolExecutor e urllib.request.
    def _run_stage_urllib(self, stage: LoadStage) -> None:
        assert self._aggregator is not None
        concurrency = max(1, int(stage.concurrency))
        duration_s = (
            max(0.1, float(stage.duration_s)) if math.isfinite(stage.duration_s) else 1.0
        )
        self._aggregator.set_stage(stage.name, concurrency)
        stage_end = time.perf_counter() + duration_s

        def worker(worker_id: int) -> None:
            rng = random.Random(hash((worker_id, stage.name, time.time_ns())))  # noqa: S311
            while not self._stop_event.is_set() and time.perf_counter() < stage_end:
                spec = self._pacer.pick_ready_endpoint(
                    self._eligible_endpoints(),
                    rng,
                    respect_limit=stage.respect_rate_limit,
                )
                if spec is None:
                    time.sleep(0.1)
                    continue

                self._execute_urllib_request(spec, rng)
                if stage.think_time_ms > 0 and not self._stop_event.is_set():
                    time.sleep((stage.think_time_ms / 1000.0) * rng.uniform(0.75, 1.25))

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(worker, idx) for idx in range(concurrency)]
            for fut in futures:
                try:
                    fut.result()
                except Exception as exc:
                    logger.warning("Erro inesperado em worker urllib: %s", exc)

    # Executa uma chamada HTTP síncrona usando urllib.request.
    def _execute_urllib_request(self, spec: EndpointSpec, rng: random.Random) -> None:
        assert self._aggregator is not None
        t0 = time.perf_counter()
        status_code = 0
        resp_bytes = 0
        err_detail = ""
        timeout = _safe_timeout(self._cfg.timeout_s)
        try:
            url = self._build_url(spec, rng)
            if not url.startswith(("http://", "https://")):
                raise ValueError(f"Esquema de URL não suportado: {url}")
            headers, body = build_request_data(spec, self._cfg, rng)
            raw_body = json.dumps(body).encode("utf-8") if body is not None else None
            req = urllib.request.Request(  # noqa: S310 - esquema http/https validado acima
                url=url, data=raw_body, headers=headers, method=spec.method
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                status_code = int(resp.status)
                raw_content = resp.read()
                resp_bytes = len(raw_content)
                self._maybe_capture_donation_id(spec, status_code, raw_content)
        except urllib.error.HTTPError as exc:
            status_code = int(exc.code)
            try:
                raw_content = exc.read() or b""
            except Exception as read_exc:
                logger.debug("Falha ao ler corpo de erro HTTP %s: %s", status_code, read_exc)
                raw_content = b""
            finally:
                with suppress(Exception):
                    exc.close()
            resp_bytes = len(raw_content)
            if status_code not in spec.expected_statuses and status_code != 429:
                err_detail = extract_error_detail(status_code, raw_content)
        except Exception as exc:
            err_detail = f"{type(exc).__name__}: {exc}"

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self._aggregator.record(
            RequestSample(
                elapsed_s=time.perf_counter() - self._started_monotonic,
                endpoint_key=spec.key,
                endpoint_label=spec.label,
                method=spec.method,
                layer=spec.layer,
                status_code=status_code,
                latency_ms=elapsed_ms,
                response_bytes=resp_bytes,
                expected_statuses=spec.expected_statuses,
                error_detail=err_detail,
            )
        )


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
    """Display load engine diagnostics and usage guidance when invoked directly."""
    _configure_console_streams()
    try:
        sample_cfg = build_target_config("local", auto_detect_local=False)
        endpoints = get_active_endpoints(sample_cfg)
        backend = "httpx (async)" if HAS_HTTPX else "urllib (fallback em threads)"
        _safe_print("[load_tests/engine.py] Módulo interno do motor de requisições de carga.")
        _safe_print(f"  Cliente HTTP ativo: {backend}")
        _safe_print(f"  Rotas padrão configuradas (modo local sem front): {len(endpoints)}")
        _safe_print("\nPara executar os testes contra o servidor, utilize:")
        _safe_print("  - Interface gráfica: python load_tests/gui_app.py")
        _safe_print("  - Suíte completa:    python load_tests/run_all.py --target local")
        _safe_print("  - Smoke test:        python load_tests/smoke_test.py --target local")
        return 0
    except KeyboardInterrupt:
        _safe_print("\n[!] Execução interrompida pelo usuário.", stderr=True)
        return 130
    except Exception as exc:
        _safe_print(
            f"\n[Erro inesperado em engine.py] {type(exc).__name__}: {exc}", stderr=True
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
