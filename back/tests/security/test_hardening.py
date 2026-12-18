# Responsabilidade da pasta: contém testes unitários, de integração e de segurança do back-end.
# Responsabilidade: verifica limites, headers e validação de entradas HTTP.
import importlib
import json
import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.memory_repository import InMemoryRepository
from app.main import create_app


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


# test_production_safety_rejects_default_or_missing_secrets: função; não recebe argumentos
# externos; retorna None.
def test_production_safety_rejects_default_or_missing_secrets() -> None:
    with pytest.raises(RuntimeError, match="PII_HASH_SALT"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="dev-only-salt-change-in-production",
                admin_api_key="a-very-strong-admin-key-123456",
                asaas_api_key="dummy-asaas-key-for-test",
                asaas_webhook_token="dummy-webhook-token-for-test",
            )
        )

    with pytest.raises(RuntimeError, match="ASAAS_WEBHOOK_TOKEN"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="prod-random-salt-1234567890",
                admin_api_key="a-very-strong-admin-key-123456",
                payment_provider="asaas",
                asaas_api_key="dummy-asaas-key-for-test",
                asaas_webhook_token="short",
            )
        )

    with pytest.raises(RuntimeError, match="ADMIN_API_KEY"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="prod-random-salt-1234567890",
                admin_api_key="",
                asaas_api_key="dummy-asaas-key-for-test",
                asaas_webhook_token="dummy-webhook-token-for-test",
            )
        )

    with pytest.raises(RuntimeError, match="ASAAS_WEBHOOK_TOKEN"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="prod-random-salt-1234567890",
                admin_api_key="a-very-strong-admin-key-123456",
                payment_provider="asaas",
                asaas_api_key="dummy-asaas-key-for-test",
                asaas_webhook_token="short",
            )
        )


# test_request_size_limit_returns_413: função assíncrona; não recebe argumentos externos;
# retorna None.
async def test_request_size_limit_returns_413() -> None:
    settings = Settings(
        app_env="test",
        max_request_body_bytes=256,
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            oversized = {"message": "x" * 600}
            resp = await client.post("/api/v1/contact", json=oversized)
            assert resp.status_code == 413
    finally:
        await app.state.db.close()


# test_rate_limit_is_actually_enforced_with_429: função assíncrona; não recebe argumentos
# externos; retorna None.
async def test_rate_limit_is_actually_enforced_with_429() -> None:
    settings = Settings(
        app_env="test",
        rate_limit_public="2/minute",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            r1 = await client.get("/api/v1/health")
            r2 = await client.get("/api/v1/health")
            r3 = await client.get("/api/v1/health")
            assert r1.status_code == 200
            assert r2.status_code == 200
            assert r3.status_code == 429
    finally:
        await app.state.db.close()


# test_admin_authentication_failures_are_rate_limited_across_routes: função assíncrona; não
# recebe argumentos externos; retorna None.
async def test_admin_authentication_failures_are_rate_limited_across_routes() -> None:
    settings = Settings(
        app_env="test",
        admin_api_key="test-admin-key-1234567890",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            for _ in range(5):
                response = await client.get(
                    "/api/v1/admin/messages",
                    headers={"X-Admin-Key": "invalid"},
                )
                assert response.status_code == 401

            blocked = await client.get(
                "/api/v1/admin/donations",
                headers={"X-Admin-Key": settings.admin_api_key},
            )
            assert blocked.status_code == 429
            assert blocked.headers["Retry-After"] == "60"
    finally:
        await app.state.db.close()


# test_webhook_authentication_failures_are_rate_limited: garante proteção contra força bruta
# no endpoint de webhook Asaas após 5 falhas 401 por minuto.
async def test_webhook_authentication_failures_are_rate_limited() -> None:
    settings = Settings(
        app_env="test",
        payment_provider="asaas",
        asaas_api_key="$aact_prod_dummy_for_test",
        asaas_webhook_token="very-strong-webhook-token-123",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            for _ in range(5):
                resp = await client.post(
                    "/api/v1/webhooks/asaas",
                    content=b"{}",
                    headers={"asaas-access-token": "wrong"},
                )
                assert resp.status_code == 401

            blocked = await client.post(
                "/api/v1/webhooks/asaas",
                content=b"{}",
                headers={"asaas-access-token": "very-strong-webhook-token-123"},
            )
            assert blocked.status_code == 429
            assert blocked.headers["Retry-After"] == "60"
    finally:
        await app.state.db.close()


# test_hsts_header_present_in_production_and_errors_sanitized: função assíncrona; não recebe
# argumentos externos;
# retorna None.
async def test_hsts_header_present_in_production_and_errors_sanitized() -> None:
    settings = Settings(
        app_env="production",
        firebase_project_id="ong-caine-prod",
        firebase_service_account_json=_dummy_sa_json(),
        pii_hash_salt="prod-salt-1234567890abcdef",
        admin_api_key="prod-admin-key-1234567890abcdef",
        payment_provider="static_pix",
        pix_key="00000000000",
    )
    app = create_app(settings=settings, db=InMemoryRepository())

# _boom: função assíncrona; não recebe argumentos externos; retorna None.
    @app.get("/api/v1/_boom_test")
    async def _boom() -> None:
        raise RuntimeError("sensitive internal stack trace")

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="https://ongcaine.org",
        ) as client:
            health = await client.get("/api/v1/health")
            assert health.status_code == 200
            assert "strict-transport-security" in health.headers

            boom = await client.get("/api/v1/_boom_test")
            assert boom.status_code == 500
            assert boom.json() == {"detail": "Erro interno inesperado."}
    finally:
        await app.state.db.close()


# test_vercel_env_exports_app_with_firebase_settings: função; recebe o fixture monkeypatch;
# retorna None.
def test_vercel_env_exports_app_with_firebase_settings(monkeypatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "ong-caine-prod")
    monkeypatch.setenv("FIREBASE_SERVICE_ACCOUNT_JSON", _dummy_sa_json())
    monkeypatch.setenv("PII_HASH_SALT", "prod-salt-1234567890abcdef")
    monkeypatch.setenv("ADMIN_API_KEY", "prod-admin-key-1234567890abcdef")
    monkeypatch.setenv("PAYMENT_PROVIDER", "static_pix")
    monkeypatch.setenv("PIX_KEY", "71696297478")

    from app.core.config import get_settings

    get_settings.cache_clear()
    sys.modules.pop("api.index", None)
    sys.modules.pop("app.main", None)

    try:
        repo_root = str(Path(__file__).resolve().parents[3])
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        mod = importlib.import_module("api.index")
        assert hasattr(mod, "app")
        assert mod.app.title == "ONG CAINE API"
    finally:
        for key in (
            "VERCEL",
            "APP_ENV",
            "FIREBASE_PROJECT_ID",
            "FIREBASE_SERVICE_ACCOUNT_JSON",
            "PII_HASH_SALT",
            "ADMIN_API_KEY",
            "PAYMENT_PROVIDER",
            "PIX_KEY",
        ):
            monkeypatch.delenv(key, raising=False)
        get_settings.cache_clear()
        sys.modules.pop("api.index", None)
        sys.modules.pop("app.main", None)


# test_production_safety_rejects_docker_placeholders_and_low_entropy: função; não recebe
# argumentos externos; retorna None.
def test_production_safety_rejects_docker_placeholders_and_low_entropy() -> None:
    with pytest.raises(RuntimeError, match="ADMIN_API_KEY"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="prod-random-salt-1234567890",
                admin_api_key="change-me-local-admin-key",
                payment_provider="static_pix",
                pix_key="00000000000",
            )
        )

    with pytest.raises(RuntimeError, match="PII_HASH_SALT"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="change-me-local-hash-salt-1234",
                admin_api_key="prod-admin-key-1234567890abcdef",
                payment_provider="static_pix",
                pix_key="00000000000",
            )
        )

    with pytest.raises(RuntimeError, match="ADMIN_API_KEY"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="prod-random-salt-1234567890",
                admin_api_key="aaaaaaaaaaaaaaaa",
                payment_provider="static_pix",
                pix_key="00000000000",
            )
        )

    with pytest.raises(RuntimeError, match="REDIS_URL"):
        create_app(
            Settings(
                app_env="production",
                firebase_project_id="ong-caine-prod",
                firebase_service_account_json=_dummy_sa_json(),
                pii_hash_salt="prod-random-salt-1234567890",
                admin_api_key="prod-admin-key-1234567890abcdef",
                payment_provider="static_pix",
                pix_key="00000000000",
                rate_limit_backend="redis",
                redis_url="",
            )
        )


# test_request_size_limit_rejects_streaming_body_without_content_length: função assíncrona;
# não recebe argumentos externos; retorna None.
async def test_request_size_limit_rejects_streaming_body_without_content_length() -> None:
    settings = Settings(
        app_env="test",
        max_request_body_bytes=256,
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)

    async def _chunked_body():
        for _ in range(10):
            yield b"a" * 64

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.post(
                "/api/v1/contact",
                content=_chunked_body(),
                headers={"Content-Type": "application/json"},
            )
            assert resp.status_code == 413
    finally:
        await app.state.db.close()


# test_rate_limit_respects_trusted_proxy_and_ignores_spoofed_headers: função assíncrona;
# não recebe argumentos externos; retorna None.
async def test_rate_limit_respects_trusted_proxy_and_ignores_spoofed_headers() -> None:
    settings = Settings(
        app_env="test",
        rate_limit_public="1/minute",
        trusted_proxy_ips="127.0.0.1/32",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            r1 = await client.get(
                "/api/v1/health",
                headers={"X-Forwarded-For": "198.51.100.1"},
            )
            r2 = await client.get(
                "/api/v1/health",
                headers={"X-Forwarded-For": "198.51.100.2"},
            )
            r3 = await client.get(
                "/api/v1/health",
                headers={"X-Forwarded-For": "198.51.100.1"},
            )
            assert r1.status_code == 200
            assert r2.status_code == 200
            assert r3.status_code == 429
    finally:
        await app.state.db.close()


# test_lazy_seeding_avoids_eager_firestore_read_on_startup: função assíncrona; não recebe
# argumentos externos; retorna None.
async def test_lazy_seeding_avoids_eager_firestore_read_on_startup() -> None:
    ensure_calls = 0
    repo = InMemoryRepository()
    orig_ensure_ready = repo.ensure_ready

    async def _tracked_ensure_ready() -> None:
        nonlocal ensure_calls
        ensure_calls += 1
        await orig_ensure_ready()

    repo.ensure_ready = _tracked_ensure_ready  # type: ignore[method-assign]
    app = create_app(
        settings=Settings(app_env="test", pii_hash_salt="test-salt-1234567890"),
        db=repo,
    )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        assert (await client.get("/api/v1/health")).status_code == 200
        assert (await client.get("/api/v1/org/info")).status_code == 200
        assert (await client.get("/api/v1/transparency/summary")).status_code == 200
        assert ensure_calls == 0

        proj = await client.get("/api/v1/projects")
        assert proj.status_code == 200
        assert ensure_calls == 1
        assert len(proj.json()["items"]) == 3


# test_cors_origin_regex_supports_vercel_preview_deployments: função assíncrona; não recebe
# argumentos externos; retorna None.
async def test_cors_origin_regex_supports_vercel_preview_deployments() -> None:
    settings = Settings(
        app_env="test",
        allowed_origins="https://ongcaine.vercel.app",
        allowed_origin_regex=r"^https://ongcaine(-[a-z0-9-]+)?\.vercel\.app$",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="https://ongcaine-git-feature.vercel.app",
        ) as client:
            preflight = await client.options(
                "/api/v1/projects",
                headers={
                    "Origin": "https://ongcaine-git-feature.vercel.app",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert preflight.status_code == 200
            assert (
                preflight.headers.get("access-control-allow-origin")
                == "https://ongcaine-git-feature.vercel.app"
            )
    finally:
        await app.state.db.close()


# test_public_cache_headers_and_etag_304_vs_sensitive_no_store: função assíncrona; não recebe
# argumentos externos; retorna None.
async def test_public_cache_headers_and_etag_304_vs_sensitive_no_store() -> None:
    settings = Settings(
        app_env="test",
        admin_api_key="test-admin-key-1234567890",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    await app.state.db.ensure_ready()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            org_resp = await client.get("/api/v1/org/info")
            assert org_resp.status_code == 200
            assert (
                org_resp.headers["cache-control"]
                == "public, max-age=60, s-maxage=300, stale-while-revalidate=600"
            )
            assert "Origin" in org_resp.headers.get("vary", "")

            proj_resp = await client.get("/api/v1/projects")
            assert proj_resp.status_code == 200
            assert proj_resp.headers["cache-control"] == "public, max-age=0, must-revalidate"
            etag = proj_resp.headers.get("etag")
            assert etag

            proj_304 = await client.get("/api/v1/projects", headers={"If-None-Match": etag})
            assert proj_304.status_code == 304
            assert proj_304.content == b""
            assert "Origin" in proj_304.headers.get("vary", "")

            pub_resp = await client.get("/api/v1/publications")
            assert pub_resp.status_code == 200
            assert pub_resp.headers["cache-control"] == "public, max-age=0, must-revalidate"

            transp_resp = await client.get("/api/v1/transparency/summary")
            assert transp_resp.status_code == 200
            assert transp_resp.headers["cache-control"] == "public, max-age=0, must-revalidate"

            health_resp = await client.get("/api/v1/health")
            assert health_resp.headers["cache-control"] == "no-store, private"

            admin_resp = await client.get(
                "/api/v1/admin/system-status",
                headers={"X-Admin-Key": settings.admin_api_key},
            )
            assert admin_resp.status_code == 200
            assert admin_resp.headers["cache-control"] == "no-store, private"
    finally:
        await app.state.db.close()


# test_non_vercel_flags_endpoint_returns_default_flags: função assíncrona; não recebe argumentos
# externos; retorna None.
async def test_non_vercel_flags_endpoint_returns_default_flags() -> None:
    app = create_app(Settings(app_env="test", pii_hash_salt="test-salt-1234567890"))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.get("/api/flags")
            assert resp.status_code == 200
            assert resp.json() == {
                "flags": {
                    "publications-page": True,
                    "food-donation-email": True,
                    "asaas-pix-enabled": True,
                },
                "source": "fallback",
            }
            assert resp.headers["cache-control"] == "no-store"
    finally:
        await app.state.db.close()


# test_degraded_app_disables_caching_and_sets_nosniff: função assíncrona; não recebe argumentos
# externos; retorna None.
async def test_degraded_app_disables_caching_and_sets_nosniff() -> None:
    from app.main import _create_degraded_app

    degraded = _create_degraded_app(RuntimeError("falha simulada"))
    async with AsyncClient(
        transport=ASGITransport(app=degraded),
        base_url="http://testserver",
    ) as client:
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 503
        assert resp.headers["cache-control"] == "no-store, private"
        assert resp.headers["x-content-type-options"] == "nosniff"


# test_pix_donation_runs_gateway_off_event_loop: função assíncrona; não recebe argumentos
# externos; retorna None.
async def test_pix_donation_runs_gateway_off_event_loop() -> None:
    import asyncio
    import threading
    from unittest.mock import patch

    from app.providers.payment_port import PixChargeResult

    event_loop_thread = threading.get_ident()
    gateway_threads: list[int] = []

    class _ThreadInspectingGateway:
        def create_pix_charge(self, req):
            gateway_threads.append(threading.get_ident())
            return PixChargeResult(
                provider="asaas",
                provider_payment_id="pay_thread_check",
                pix_copy_paste="000201THREAD",
                qr_image_url=None,
                expires_at=None,
            )

        def verify_webhook(self, payload, signature):
            raise NotImplementedError

        def get_payment_status(self, provider_payment_id):
            gateway_threads.append(threading.get_ident())
            return "pending"

    settings = Settings(
        app_env="test",
        payment_provider="asaas",
        asaas_api_key="$aact_prod_dummy",
        asaas_webhook_token="wh_dummy",
        pix_key="chave-nao-exposta@ong.org",
        pii_hash_salt="test-salt-1234567890",
    )
    app = create_app(settings=settings)
    try:
        with patch(
            "app.api.v1.donations.get_payment_gateway",
            return_value=_ThreadInspectingGateway(),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                resp = await client.post(
                    "/api/v1/donations/pix",
                    json={
                        "amount_cents": 2000,
                        "donor_name": "Doador Teste",
                        "donor_cpf": "52998224725",
                    },
                )
                assert resp.status_code == 201
                assert resp.json()["pix_key"] is None
                donation_id = resp.json()["donation_id"]
                status_resp = await client.get(f"/api/v1/donations/{donation_id}/status")
                assert status_resp.status_code == 200
        await asyncio.sleep(0)
        assert len(gateway_threads) == 2
        assert all(tid != event_loop_thread for tid in gateway_threads)
    finally:
        await app.state.db.close()
