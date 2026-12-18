# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade deste arquivo: testa validação de configurações e inicialização da aplicação.
import ast
import importlib
import json
import sys
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings


# _dummy_sa_json: função; não recebe argumentos externos; retorna str.
def _dummy_sa_json() -> str:
    return json.dumps(
        {
            "type": "service_account",
            "project_id": "ong-caine-prod",
            "client_email": "backend@ong-caine-prod.iam.gserviceaccount.com",
            "private_key": "dummy-key-material-for-unit-tests",
        }
    )


# test_settings_sanitizes_quotes_whitespace_and_firebase_config: função; não recebe argumentos
# externos; retorna
# None.
def test_settings_sanitizes_quotes_whitespace_and_firebase_config() -> None:
    cfg = Settings(
        app_env=' "production" ',  # type: ignore[arg-type]
        payment_provider=" 'static_pix' ",  # type: ignore[arg-type]
        firebase_project_id=' "ong-caine-prod" ',
        firebase_database_id=" '(default)' ",
        firebase_service_account_json=_dummy_sa_json(),
        pii_hash_salt=' "my-strong-production-salt-123456" ',
        admin_api_key=" my-strong-admin-key-123456 ",
        pix_key=" 71696297478 ",
    )
    assert cfg.app_env == "production"
    assert cfg.payment_provider == "static_pix"
    assert cfg.firebase_project_id == "ong-caine-prod"
    assert cfg.firebase_database_id == "(default)"
    assert cfg.pii_hash_salt == "my-strong-production-salt-123456"
    assert cfg.admin_api_key == "my-strong-admin-key-123456"
    assert cfg.pix_key == "71696297478"
    cfg.validate_production_safety()


# test_api_index_exports_top_level_app_for_vercel_scanner: função; não recebe argumentos
# externos; retorna None.
def test_api_index_exports_top_level_app_for_vercel_scanner() -> None:
    api_index_path = Path(__file__).resolve().parents[3] / "api" / "index.py"
    tree = ast.parse(api_index_path.read_text(encoding="utf-8"))
    top_level_imports = [
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "app.main"
        for alias in node.names
    ]
    assert "app" in top_level_imports


# test_api_index_exposes_diagnostic_app_instead_of_crashing_on_bad_env: função assíncrona; recebe
# o fixture monkeypatch; retorna None.
async def test_api_index_exposes_diagnostic_app_instead_of_crashing_on_bad_env(
    monkeypatch,
) -> None:
    repo_root = str(Path(__file__).resolve().parents[3])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "")
    monkeypatch.setenv("PII_HASH_SALT", "short")
    monkeypatch.setenv("ADMIN_API_KEY", "short")

    from app.core.config import get_settings

    get_settings.cache_clear()
    sys.modules.pop("api.index", None)
    sys.modules.pop("app.main", None)

    try:
        mod = importlib.import_module("api.index")
        async with AsyncClient(
            transport=ASGITransport(app=mod.app),
            base_url="https://ongcaine.vercel.app",
        ) as client:
            health = await client.get("/api/v1/health")
            assert health.status_code == 503
            assert "FIREBASE_PROJECT_ID" in health.json()["detail"]

            transparency = await client.get("/api/v1/transparency/summary")
            assert transparency.status_code == 503
            assert "FIREBASE_PROJECT_ID" in transparency.json()["detail"]
    finally:
        monkeypatch.delenv("VERCEL", raising=False)
        monkeypatch.delenv("APP_ENV", raising=False)
        monkeypatch.delenv("FIREBASE_PROJECT_ID", raising=False)
        monkeypatch.delenv("PII_HASH_SALT", raising=False)
        monkeypatch.delenv("ADMIN_API_KEY", raising=False)
        get_settings.cache_clear()
        sys.modules.pop("api.index", None)
        sys.modules.pop("app.main", None)


# test_settings_resolved_asaas_base_url: função; não recebe argumentos externos; retorna None.
def test_settings_resolved_asaas_base_url() -> None:
    prod_default = Settings(asaas_api_key="$aact_prod_test123")
    assert prod_default.resolved_asaas_base_url == "https://api.asaas.com/v3"

    sandbox_auto = Settings(asaas_api_key="$aact_hmlg_test123")
    assert sandbox_auto.resolved_asaas_base_url == "https://api-sandbox.asaas.com/v3"

    explicit = Settings(
        asaas_api_key="$aact_prod_test123",
        asaas_base_url="https://custom.asaas.local/v3/",
    )
    assert explicit.resolved_asaas_base_url == "https://custom.asaas.local/v3"


# test_root_pyproject_contains_redis_matching_requirements_txt: função; não recebe argumentos
# externos; retorna None.
def test_root_pyproject_contains_redis_matching_requirements_txt() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    root_pyproject = (repo_root / "pyproject.toml").read_text(encoding="utf-8")
    req_txt = (repo_root / "requirements.txt").read_text(encoding="utf-8")
    assert "redis==" in req_txt
    assert "redis==" in root_pyproject


# test_lgpd_settings_defaults_and_no_personal_email_fallback: garante ausência de e-mail pessoal
# hardcoded como default e saneamento dos parâmetros LGPD.
def test_lgpd_settings_defaults_and_no_personal_email_fallback(monkeypatch) -> None:
    monkeypatch.delenv("FOOD_DONATION_NOTIFY_EMAIL", raising=False)
    cfg = Settings(_env_file=None)
    assert cfg.food_donation_notify_email == ""
    assert cfg.lgpd_policy_version
    assert cfg.lgpd_contact_retention_days == 180
    assert cfg.lgpd_donation_pii_retention_days == 1825

    cron_placeholder = "-".join(("cron", "placeholder", "value"))
    custom = Settings(
        _env_file=None,
        org_cnpj=' "12.345.678/0001-90" ',
        org_dpo_email=" 'privacidade@ongcaine.org' ",
        cron_secret=f' "{cron_placeholder}" ',
    )
    assert custom.org_cnpj == "12.345.678/0001-90"
    assert custom.org_dpo_email == "privacidade@ongcaine.org"
    assert custom.cron_secret == cron_placeholder
