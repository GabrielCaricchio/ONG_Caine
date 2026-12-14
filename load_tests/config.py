# Responsabilidade da pasta: reúne os testes de carga da ONG CAINE (CLI, executor e GUI).
# Responsabilidade: define alvos (Local/Vercel), autodetecção local, rotas e perfis de teste.
from __future__ import annotations

import socket
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

TargetName = Literal["local", "vercel"]
TestTypeName = Literal["smoke", "load", "stress", "spike", "soak"]
LayerName = Literal["front", "node", "api", "firestore_read", "firestore_write", "admin"]

VERCEL_SITE_URL = "https://ongcaine.vercel.app"
LOCAL_API_URL = "http://127.0.0.1:8000"
LOCAL_DOCKER_URL = "http://127.0.0.1:8080"
LOCAL_FRONT_URL = "http://localhost:5173"
LOCAL_ADMIN_KEY = "change-me-local-admin-key"
REPORTS_DIR = Path(__file__).resolve().parent / "reports"


# Descreve uma rota monitorada pelos testes de carga e seu peso de tráfego realista.
@dataclass(frozen=True)
class EndpointSpec:
    """Specification of an HTTP endpoint targeted by the load test suite."""

    key: str
    label: str
    method: Literal["GET", "POST"]
    path: str
    layer: LayerName
    weight: int
    description: str
    is_front: bool = False
    vercel_only: bool = False
    requires_admin: bool = False
    expected_statuses: tuple[int, ...] = (200,)


# Matriz completa de rotas mapeadas da arquitetura ONG CAINE (React, Node, FastAPI, Firestore).
ENDPOINT_SPECS: tuple[EndpointSpec, ...] = (
    EndpointSpec(
        key="front_home",
        label="GET /",
        method="GET",
        path="/",
        layer="front",
        weight=16,
        is_front=True,
        description="Página React/Vite (ou Nginx/CDN Vercel) entregue ao navegador.",
    ),
    EndpointSpec(
        key="node_flags",
        label="GET /api/flags",
        method="GET",
        path="/api/flags",
        layer="node",
        weight=12,
        vercel_only=True,
        description="Função serverless Node/TS na Vercel para feature flags.",
    ),
    EndpointSpec(
        key="api_health",
        label="GET /api/v1/health",
        method="GET",
        path="/api/v1/health",
        layer="api",
        weight=14,
        description="Healthcheck FastAPI puro (sem consulta ao Firestore).",
    ),
    EndpointSpec(
        key="api_org_info",
        label="GET /api/v1/org/info",
        method="GET",
        path="/api/v1/org/info",
        layer="api",
        weight=12,
        description="Informações públicas da ONG e provedor Pix configurado.",
    ),
    EndpointSpec(
        key="firestore_projects",
        label="GET /api/v1/projects",
        method="GET",
        path="/api/v1/projects",
        layer="firestore_read",
        weight=18,
        description="Consulta de projetos ativos no Cloud Firestore.",
    ),
    EndpointSpec(
        key="firestore_publications",
        label="GET /api/v1/publications",
        method="GET",
        path="/api/v1/publications",
        layer="firestore_read",
        weight=15,
        description="Consulta de publicações visíveis no Cloud Firestore.",
    ),
    EndpointSpec(
        key="firestore_transparency",
        label="GET /api/v1/transparency/summary",
        method="GET",
        path="/api/v1/transparency/summary",
        layer="firestore_read",
        weight=14,
        description="Agregação count/sum de doações confirmadas no Firestore.",
    ),
    EndpointSpec(
        key="write_contact",
        label="POST /api/v1/contact",
        method="POST",
        path="/api/v1/contact",
        layer="firestore_write",
        weight=5,
        expected_statuses=(201,),
        description="Validação Pydantic/LGPD, HMAC-SHA256 e gravação em contact_messages.",
    ),
    EndpointSpec(
        key="write_donation_pix",
        label="POST /api/v1/donations/pix",
        method="POST",
        path="/api/v1/donations/pix",
        layer="firestore_write",
        weight=4,
        expected_statuses=(201,),
        description="Validação CPF MOD-11, Idempotency-Key, Asaas/BR Code e gravação Pix.",
    ),
    EndpointSpec(
        key="donation_status",
        label="GET /api/v1/donations/{id}/status",
        method="GET",
        path="/api/v1/donations/{donation_id}/status",
        layer="firestore_read",
        weight=5,
        description="Polling do status da doação Pix recém-criada no Firestore.",
    ),
    EndpointSpec(
        key="admin_system_status",
        label="GET /api/v1/admin/system-status",
        method="GET",
        path="/api/v1/admin/system-status",
        layer="admin",
        weight=2,
        requires_admin=True,
        description="Status operacional administrativo protegido por X-Admin-Key.",
    ),
    EndpointSpec(
        key="admin_projects",
        label="GET /api/v1/admin/projects",
        method="GET",
        path="/api/v1/admin/projects",
        layer="admin",
        weight=2,
        requires_admin=True,
        description="Listagem administrativa completa de projetos no Firestore.",
    ),
    EndpointSpec(
        key="admin_messages",
        label="GET /api/v1/admin/messages?limit=20",
        method="GET",
        path="/api/v1/admin/messages?limit=20",
        layer="admin",
        weight=2,
        requires_admin=True,
        description="Listagem administrativa de mensagens mascaradas no Firestore.",
    ),
    EndpointSpec(
        key="admin_donations",
        label="GET /api/v1/admin/donations?limit=20",
        method="GET",
        path="/api/v1/admin/donations?limit=20",
        layer="admin",
        weight=2,
        requires_admin=True,
        description="Listagem administrativa de doações mascaradas no Firestore.",
    ),
    EndpointSpec(
        key="admin_publications",
        label="GET /api/v1/admin/publications",
        method="GET",
        path="/api/v1/admin/publications",
        layer="admin",
        weight=2,
        requires_admin=True,
        description="Listagem administrativa completa de publicações no Firestore.",
    ),
)


# Resultado da sondagem de portas locais para escolher Docker (8080) ou Vite (5173).
@dataclass(frozen=True)
class LocalDetectionResult:
    """Detected local ports and recommended URLs for API and front-end."""

    api_base_url: str
    front_base_url: str
    include_front: bool
    mode: Literal["docker", "vite", "api_only", "offline"]
    notes: list[str] = field(default_factory=list)


# Verifica rapidamente se uma porta TCP local está aceitando conexões.
def _is_port_open(host: str, port: int, timeout_s: float = 0.35) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout_s)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


# Detecta automaticamente quais portas locais (8000, 8080, 5173) estão ativas no ambiente.
def detect_local_endpoints(timeout_s: float = 0.35) -> LocalDetectionResult:
    """Probe local ports to select Docker (8080) or Vite (5173) alongside FastAPI (8000)."""
    api_8000 = _is_port_open("127.0.0.1", 8000, timeout_s)
    nginx_8080 = _is_port_open("127.0.0.1", 8080, timeout_s)
    vite_5173 = _is_port_open("127.0.0.1", 5173, timeout_s)

    notes: list[str] = []
    if nginx_8080:
        api_url = LOCAL_API_URL if api_8000 else LOCAL_DOCKER_URL
        if not api_8000:
            notes.append("Porta 8000 fechada; roteando API via proxy Nginx em 127.0.0.1:8080.")
        else:
            notes.append("Ambiente Docker detectado (API 127.0.0.1:8000 + Front 127.0.0.1:8080).")
        return LocalDetectionResult(
            api_base_url=api_url,
            front_base_url=LOCAL_DOCKER_URL,
            include_front=True,
            mode="docker",
            notes=notes,
        )

    if vite_5173:
        notes.append("Ambiente Dev detectado (API 127.0.0.1:8000 + Vite localhost:5173).")
        return LocalDetectionResult(
            api_base_url=LOCAL_API_URL,
            front_base_url=LOCAL_FRONT_URL,
            include_front=True,
            mode="vite",
            notes=notes,
        )

    if api_8000:
        notes.append(
            "Nenhum front local detectado nas portas 8080/5173; rota GET / desativada."
        )
        return LocalDetectionResult(
            api_base_url=LOCAL_API_URL,
            front_base_url="",
            include_front=False,
            mode="api_only",
            notes=notes,
        )

    notes.append(
        "Nenhum serviço local ativo nas portas 8000, 8080 ou 5173; usando padrão 127.0.0.1:8000."
    )
    return LocalDetectionResult(
        api_base_url=LOCAL_API_URL,
        front_base_url="",
        include_front=False,
        mode="offline",
        notes=notes,
    )


# Armazena configuração de execução para ambiente Local ou Vercel.
@dataclass
class TargetConfig:
    """Runtime target configuration for local or Vercel load tests."""

    target: TargetName
    api_base_url: str
    front_base_url: str = ""
    include_front: bool = True
    include_node_flags: bool = False
    admin_api_key: str = ""
    timeout_s: float = 15.0
    rate_limit_rpm: int = 60
    safe_route_rpm: int = 40
    discovery_notes: list[str] = field(default_factory=list)
    skip_pix_write: bool = False

    # Normaliza URLs removendo barra final para compor caminhos com segurança.
    def __post_init__(self) -> None:
        self.api_base_url = self.api_base_url.strip().rstrip("/")
        self.front_base_url = self.front_base_url.strip().rstrip("/")
        self.admin_api_key = self.admin_api_key.strip()


# Constrói TargetConfig com autodetecção local ou URLs explícitas.
def build_target_config(
    target: TargetName = "local",
    *,
    api_url: str | None = None,
    front_url: str | None = None,
    include_front: bool = True,
    include_node_flags: bool | None = None,
    admin_api_key: str = "",
    timeout_s: float = 15.0,
    auto_detect_local: bool = True,
) -> TargetConfig:
    """Create a normalized TargetConfig for local or Vercel environments."""
    notes: list[str] = []
    if target == "vercel":
        resolved_api = (api_url or VERCEL_SITE_URL).strip().rstrip("/")
        resolved_front = (front_url or resolved_api).strip().rstrip("/")
        resolved_flags = True if include_node_flags is None else include_node_flags
        resolved_include_front = include_front and bool(resolved_front)
    else:
        detected = detect_local_endpoints() if auto_detect_local else None
        resolved_api = (
            api_url
            if api_url is not None
            else (detected.api_base_url if detected is not None else LOCAL_API_URL)
        ).strip().rstrip("/")
        if front_url is not None:
            resolved_front = front_url.strip().rstrip("/")
            resolved_include_front = include_front and bool(resolved_front)
        elif detected is not None:
            resolved_front = detected.front_base_url
            resolved_include_front = include_front and detected.include_front
        else:
            resolved_front = LOCAL_DOCKER_URL
            resolved_include_front = include_front and bool(resolved_front)
        if detected is not None and api_url is None and front_url is None:
            notes.extend(detected.notes)
        elif detected is not None and api_url is None:
            notes.append(f"API local detectada automaticamente em {resolved_api}.")
        elif detected is not None and front_url is None and include_front:
            if detected.front_base_url:
                notes.append(f"Front local detectado automaticamente em {resolved_front}.")
            else:
                notes.append("Nenhum front local detectado nas portas 8080/5173; GET / desativado.")
        resolved_flags = False if include_node_flags is None else include_node_flags

    return TargetConfig(
        target=target,
        api_base_url=resolved_api,
        front_base_url=resolved_front,
        include_front=resolved_include_front,
        include_node_flags=resolved_flags,
        admin_api_key=admin_api_key,
        timeout_s=timeout_s,
        discovery_notes=notes,
    )


# Filtra as rotas habilitadas conforme ambiente, credenciais e estado do provedor Pix.
def get_active_endpoints(cfg: TargetConfig) -> list[EndpointSpec]:
    """Return active endpoint specs matching the current target configuration."""
    active: list[EndpointSpec] = []
    for spec in ENDPOINT_SPECS:
        if spec.is_front and not cfg.include_front:
            continue
        if spec.vercel_only and not cfg.include_node_flags:
            continue
        if spec.requires_admin and not cfg.admin_api_key:
            continue
        if cfg.skip_pix_write and spec.key in {"write_donation_pix", "donation_status"}:
            continue
        active.append(spec)
    return active


# Define um estágio temporal dentro de um perfil de carga (rampa, pico, platô).
@dataclass(frozen=True)
class LoadStage:
    """Single stage inside a load test execution profile."""

    name: str
    duration_s: float
    concurrency: int
    respect_rate_limit: bool = True
    think_time_ms: int = 200


# Descreve o plano completo de execução e critérios de validação de um tipo de teste.
@dataclass
class TestProfile:
    """Complete execution profile and pass/fail thresholds for one test type."""

    __test__ = False

    test_type: TestTypeName
    title: str
    subtitle: str
    stages: list[LoadStage] = field(default_factory=list)
    cold_start_window_s: float = 3.0
    max_expected_5xx_pct: float = 1.0
    allow_rate_limit_429: bool = False

    # Soma a duração total prevista considerando todos os estágios do teste.
    @property
    def total_duration_s(self) -> float:
        return sum(stage.duration_s for stage in self.stages)

    # Retorna a maior concorrência simultânea atingida ao longo dos estágios.
    @property
    def peak_concurrency(self) -> int:
        return max((stage.concurrency for stage in self.stages), default=1)


# Gera o perfil padrão ou customizado para cada um dos 5 tipos de teste de carga.
def build_test_profile(
    test_type: TestTypeName,
    *,
    duration_s: float | None = None,
    users: int | None = None,
) -> TestProfile:
    """Build calibrated default or customized stages for a given test type."""
    if test_type == "smoke":
        d = max(4.0, duration_s if duration_s is not None else 10.0)
        u = max(1, users if users is not None else 2)
        return TestProfile(
            test_type="smoke",
            title="Smoke Test (Fumaça)",
            subtitle="Valida disponibilidade, rotas GET/POST e conexão inicial com Firestore.",
            stages=[
                LoadStage(
                    "Aquecimento e verificação",
                    d,
                    u,
                    respect_rate_limit=True,
                    think_time_ms=350,
                )
            ],
            cold_start_window_s=3.0,
            max_expected_5xx_pct=0.0,
            allow_rate_limit_429=False,
        )

    if test_type == "load":
        d = max(6.0, duration_s if duration_s is not None else 25.0)
        u = max(1, users if users is not None else 6)
        return TestProfile(
            test_type="load",
            title="Load Test (Carga Normal)",
            subtitle="Simula tráfego esperado distribuído nas rotas respeitando <60 req/min/rota.",
            stages=[
                LoadStage("Carga sustentável", d, u, respect_rate_limit=True, think_time_ms=220)
            ],
            cold_start_window_s=3.0,
            max_expected_5xx_pct=1.0,
            allow_rate_limit_429=False,
        )

    if test_type == "stress":
        total_d = max(12.0, duration_s if duration_s is not None else 30.0)
        peak_u = max(4, users if users is not None else 32)
        step = total_d / 4.0
        levels = [
            max(2, round(peak_u * 0.15)),
            max(4, round(peak_u * 0.35)),
            max(6, round(peak_u * 0.65)),
            peak_u,
        ]
        return TestProfile(
            test_type="stress",
            title="Stress Test (Estresse)",
            subtitle="Sobe carga em degraus para achar saturação, Rate Limit (429) e gargalos.",
            stages=[
                LoadStage(
                    f"Degrau 1 ({levels[0]} VUs)",
                    step,
                    levels[0],
                    respect_rate_limit=True,
                    think_time_ms=150,
                ),
                LoadStage(
                    f"Degrau 2 ({levels[1]} VUs)",
                    step,
                    levels[1],
                    respect_rate_limit=False,
                    think_time_ms=60,
                ),
                LoadStage(
                    f"Degrau 3 ({levels[2]} VUs)",
                    step,
                    levels[2],
                    respect_rate_limit=False,
                    think_time_ms=20,
                ),
                LoadStage(
                    f"Degrau 4 ({levels[3]} VUs)",
                    step,
                    levels[3],
                    respect_rate_limit=False,
                    think_time_ms=0,
                ),
            ],
            cold_start_window_s=3.0,
            max_expected_5xx_pct=5.0,
            allow_rate_limit_429=True,
        )

    if test_type == "spike":
        total_d = max(10.0, duration_s if duration_s is not None else 25.0)
        peak_u = max(6, users if users is not None else 28)
        base_u = max(1, round(peak_u * 0.1))
        d_pre = round(total_d * 0.2, 2)
        d_peak = round(total_d * 0.4, 2)
        d_rec = max(2.0, round(total_d - d_pre - d_peak, 2))
        return TestProfile(
            test_type="spike",
            title="Spike Test (Pico Súbito)",
            subtitle="Rajada repentina para medir cold starts simultâneos e recuperação pós-pico.",
            stages=[
                LoadStage(
                    "Baseline inicial", d_pre, base_u, respect_rate_limit=True, think_time_ms=250
                ),
                LoadStage("Pico súbito", d_peak, peak_u, respect_rate_limit=False, think_time_ms=0),
                LoadStage("Recuperação", d_rec, base_u, respect_rate_limit=True, think_time_ms=250),
            ],
            cold_start_window_s=3.0,
            max_expected_5xx_pct=5.0,
            allow_rate_limit_429=True,
        )

    # soak
    d = max(15.0, duration_s if duration_s is not None else 60.0)
    u = max(1, users if users is not None else 4)
    return TestProfile(
        test_type="soak",
        title="Soak / Endurance Test (Estabilidade)",
        subtitle="Carga contínua constante para detectar degradação de latência ao longo do tempo.",
        stages=[LoadStage("Carga contínua", d, u, respect_rate_limit=True, think_time_ms=300)],
        cold_start_window_s=4.0,
        max_expected_5xx_pct=1.0,
        allow_rate_limit_429=False,
    )
