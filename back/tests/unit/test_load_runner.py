# Responsabilidade da pasta: reúne os testes unitários do back-end e da suíte de carga.
# Responsabilidade deste arquivo: valida autodetecção, pré-check, token bucket, abort e métricas.
from __future__ import annotations

import json
import random
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from load_tests import config as lt_config  # noqa: E402
from load_tests.cli_common import build_common_parser  # noqa: E402
from load_tests.config import (  # noqa: E402
    EndpointSpec,
    LoadStage,
    TestProfile,
    build_target_config,
    detect_local_endpoints,
    get_active_endpoints,
)
from load_tests.engine import (  # noqa: E402
    LoadTestRunner,
    RoutePacer,
    generate_valid_cpf,
    normalize_http_url,
    preflight_check,
)
from load_tests.metrics import MetricsAggregator, RequestSample, percentile  # noqa: E402
from load_tests.reporting import (  # noqa: E402
    ReportIOError,
    export_csv_report,
    export_html_report,
    load_saved_reports,
    save_json_report,
)

from app.core.security import validate_cpf  # noqa: E402


# Garante que a autodetecção local escolhe Docker (8080) quando ativo e ignora 5173 fechada.
def test_detect_local_endpoints_prefers_docker_8080(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_open(_host: str, port: int, _timeout: float = 0.35) -> bool:
        return port in {8000, 8080}

    monkeypatch.setattr(lt_config, "_is_port_open", fake_open)
    detected = detect_local_endpoints()

    assert detected.mode == "docker"
    assert detected.api_base_url == "http://127.0.0.1:8000"
    assert detected.front_base_url == "http://127.0.0.1:8080"
    assert detected.include_front is True


# Garante fallback para Vite (5173) ou desativação limpa de GET / quando sem front local.
def test_detect_local_endpoints_vite_and_api_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lt_config, "_is_port_open", lambda _h, p, _t=0.35: p in {8000, 5173})
    vite_det = detect_local_endpoints()
    assert vite_det.mode == "vite"
    assert vite_det.front_base_url == "http://localhost:5173"
    assert vite_det.include_front is True

    monkeypatch.setattr(lt_config, "_is_port_open", lambda _h, p, _t=0.35: p == 8000)
    api_only = detect_local_endpoints()
    assert api_only.mode == "api_only"
    assert api_only.include_front is False
    assert api_only.front_base_url == ""


# Garante que informar só --api-url ainda autodetecta a porta do front local ativo.
def test_build_target_config_keeps_partial_autodetection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lt_config, "_is_port_open", lambda _h, p, _t=0.35: p in {8000, 5173})
    cfg = build_target_config("local", api_url="http://127.0.0.1:18000")
    assert cfg.api_base_url == "http://127.0.0.1:18000"
    assert cfg.front_base_url == "http://localhost:5173"
    assert cfg.include_front is True


# Garante que o pré-check desativa POST /donations/pix local quando asaas está sem pix_key.
def test_preflight_check_skips_local_pix_when_unconfigured() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(
                json.dumps({"payment_provider": "asaas", "pix_key": ""}).encode("utf-8")
            )

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cfg = build_target_config(
            "local",
            api_url=f"http://127.0.0.1:{port}",
            front_url="",
            include_front=False,
        )
        res = preflight_check(cfg)
        assert res.reachable is True
        assert res.pix_key_configured is False
        assert cfg.skip_pix_write is True
        keys = {spec.key for spec in get_active_endpoints(cfg)}
        assert "write_donation_pix" not in keys
        assert "donation_status" not in keys
    finally:
        server.shutdown()
        server.server_close()


# Garante abort imediato quando a API está fora do ar sem desperdiçar a duração do teste.
def test_runner_aborts_immediately_when_api_is_unreachable() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    closed_port = sock.getsockname()[1]
    sock.close()

    cfg = build_target_config(
        "local",
        api_url=f"http://127.0.0.1:{closed_port}",
        front_url="",
        include_front=False,
        timeout_s=1.0,
    )
    profile = TestProfile(
        test_type="load",
        title="Load",
        subtitle="Teste",
        stages=[LoadStage("steady", 20.0, 4, respect_rate_limit=True)],
    )
    t0 = time.perf_counter()
    summary = LoadTestRunner(cfg, profile, run_preflight=True).run()
    elapsed = time.perf_counter() - t0

    assert elapsed < 3.0
    assert summary.total_requests == 0
    assert summary.verdict == "FALHA"
    assert any("Pré-checagem" in line for line in summary.diagnosis)


# Garante teto por janela de 60s e espaçamento uniforme anti-rajada no RoutePacer.
def test_shared_route_pacer_caps_and_spaces_uniformly() -> None:
    spec = EndpointSpec(
        key="api_health",
        label="GET /api/v1/health",
        method="GET",
        path="/api/v1/health",
        layer="api",
        weight=10,
        description="health",
    )
    rng = random.Random(42)  # noqa: S311 - semente determinística de teste

    burst_pacer = RoutePacer(max_rpm_per_route=3, uniform_spacing=False)
    picks = [burst_pacer.pick_ready_endpoint([spec], rng, respect_limit=True) for _ in range(5)]
    assert sum(1 for p in picks if p is not None) == 3
    assert picks[3] is None and picks[4] is None

    steady_pacer = RoutePacer(max_rpm_per_route=40, uniform_spacing=True)
    first = steady_pacer.pick_ready_endpoint([spec], rng, respect_limit=True)
    second_immediate = steady_pacer.pick_ready_endpoint([spec], rng, respect_limit=True)
    assert first is spec
    assert second_immediate is None


# Garante encadeamento POST /donations/pix -> GET /donations/{id}/status e captura de erro 503.
def test_runner_chains_donation_status_and_records_error_detail() -> None:
    seen_paths: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen_paths.append(self.path)
            if self.path == "/api/v1/org/info":
                self._json(200, {"payment_provider": "static_pix", "pix_key": "dev@pix.local"})
            elif self.path == "/api/v1/donations/don-42/status":
                self._json(200, {"donation_id": "don-42", "status": "pending"})
            elif self.path == "/api/v1/projects":
                self._json(503, {"detail": "Firestore indisponivel"})
            else:
                self._json(200, {"status": "ok"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            seen_paths.append(self.path)
            self._json(201, {"donation_id": "don-42", "status": "pending"})

        def _json(self, code: int, body: dict[str, object]) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cfg = build_target_config(
            "local",
            api_url=f"http://127.0.0.1:{port}",
            front_url="",
            include_front=False,
        )
        profile = TestProfile(
            test_type="smoke",
            title="Smoke",
            subtitle="Teste",
            stages=[LoadStage("run", 3.5, 2, respect_rate_limit=True, think_time_ms=40)],
            max_expected_5xx_pct=100.0,
        )
        summary = LoadTestRunner(
            cfg,
            profile,
            shared_pacer=RoutePacer(40, uniform_spacing=False),
        ).run()
        assert summary.total_requests > 0
        assert "/api/v1/donations/don-42/status" in seen_paths
        assert any("Firestore indisponivel" in item for item in summary.error_samples)
    finally:
        server.shutdown()
        server.server_close()


# Garante que os CPFs sintéticos gerados passam na validação MOD-11 oficial do back-end.
def test_generated_cpfs_pass_backend_validator() -> None:
    rng = random.Random(123)  # noqa: S311 - semente determinística de teste
    for _ in range(20):
        cpf = generate_valid_cpf(rng)
        assert validate_cpf(cpf) == cpf


# Garante separação de latência 2xx vs 429 no diagnóstico de estresse.
def test_metrics_separates_2xx_latency_from_429_rejections() -> None:
    profile = TestProfile(
        test_type="stress",
        title="Stress",
        subtitle="Teste",
        stages=[LoadStage("ramp", 2.0, 4, respect_rate_limit=False)],
        allow_rate_limit_429=True,
    )
    agg = MetricsAggregator(profile, "local", "http://127.0.0.1:8000", "http://127.0.0.1:8080")
    agg.record(
        RequestSample(
            0.2, "projects", "GET /api/v1/projects", "GET", "firestore_read", 200, 140.0, 200
        )
    )
    for i in range(4):
        agg.record(
            RequestSample(
                0.5 + i * 0.1,
                "projects",
                "GET /api/v1/projects",
                "GET",
                "firestore_read",
                429,
                3.0,
                50,
            )
        )
    summary = agg.finalize()
    assert summary.verdict == "APROVADO"
    assert summary.p95_2xx_ms == 140.0
    assert summary.p50_ms == 3.0
    assert any("2xx reais" in line for line in summary.diagnosis)


# Garante que todos os arquivos CLI de load_tests/ respondem a --help incluindo --no-flags.
def test_load_test_cli_scripts_help() -> None:
    scripts = (
        "smoke_test.py",
        "load_test.py",
        "soak_test.py",
        "spike_test.py",
        "stress_test.py",
        "run_all.py",
    )
    for script in scripts:
        res = subprocess.run(  # noqa: S603 - caminhos internos fixos do repositório
            [sys.executable, str(_REPO_ROOT / "load_tests" / script), "--help"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, f"{script} falhou: {res.stderr}"
        assert "--no-flags" in res.stdout


# Garante normalização de URLs e rejeição de argumentos CLI numéricos ou esquemas inválidos.
def test_normalize_http_url_and_cli_validation() -> None:
    assert normalize_http_url("127.0.0.1:8000/") == "http://127.0.0.1:8000"
    assert normalize_http_url("https://ongcaine.vercel.app/") == "https://ongcaine.vercel.app"
    with pytest.raises(ValueError, match="URL inválida"):
        normalize_http_url("ftp://ongcaine.vercel.app")

    parser = build_common_parser("teste")
    for bad_args in (
        ["--timeout", "-1"],
        ["--duration", "nan"],
        ["--users", "0"],
        ["--api-url", "ftp://invalido"],
    ):
        with pytest.raises(SystemExit):
            parser.parse_args(bad_args)


# Garante que preflight_check trata resposta 200 HTML/não-JSON sem quebrar com AttributeError.
def test_preflight_handles_non_json_200_response() -> None:
    class HtmlHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body>Proxy Error</body></html>")

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), HtmlHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        cfg = build_target_config(
            "local", api_url=f"http://127.0.0.1:{port}", front_url="", include_front=False
        )
        res = preflight_check(cfg)
        assert res.reachable is False
        assert any("não-JSON" in w for w in res.warnings)
    finally:
        server.shutdown()
        server.server_close()


# Garante sanitização contra NaN, Inf e valores negativos em RequestSample e percentile.
def test_metrics_sanitizes_nan_inf_and_negatives() -> None:
    sample = RequestSample(
        elapsed_s=float("nan"),
        endpoint_key="k",
        endpoint_label="GET /",
        method="GET",
        layer="api",
        status_code=-5,
        latency_ms=float("inf"),
        response_bytes=-10,
    )
    assert sample.elapsed_s == 0.0
    assert sample.latency_ms == 0.0
    assert sample.status_code == 0
    assert sample.response_bytes == 0
    assert percentile([float("nan"), 10.0, float("inf")], 50) == 10.0


# Garante sanitização CSV contra fórmulas, erro tipado ReportIOError e histórico tolerante.
def test_reporting_protections(tmp_path: Path) -> None:
    profile = TestProfile(
        test_type="smoke",
        title="Smoke",
        subtitle="Teste",
        stages=[LoadStage("run", 1.0, 1)],
    )
    agg = MetricsAggregator(profile, "local", "http://127.0.0.1:8000", "")
    agg.record(RequestSample(0.1, "bad", "=CMD()", "GET", "api", 200, 12.0, 10))
    summary = agg.finalize()

    csv_path = tmp_path / "out.csv"
    export_csv_report(summary, csv_path)
    csv_text = csv_path.read_text(encoding="utf-8-sig")
    assert "'=CMD()" in csv_text

    # Tentar exportar HTML apontando para um diretório existente deve levantar ReportIOError.
    with pytest.raises(ReportIOError):
        export_html_report(summary, tmp_path)

    # Histórico JSON inválido (array JSON em vez de objeto) deve ser ignorado sem exceção.
    (tmp_path / "broken.json").write_text("[1, 2, 3]", encoding="utf-8")
    assert load_saved_reports(tmp_path) == []

    # save_json_report usando diretório que na verdade é um arquivo retorna None sem abortar.
    blocker_file = tmp_path / "not_a_dir"
    blocker_file.write_text("x", encoding="utf-8")
    assert save_json_report(summary, output_dir=blocker_file) is None
