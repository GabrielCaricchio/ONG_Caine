# Responsabilidade da pasta: inicializa a aplicação FastAPI e conecta configuração, banco e rotas.
# Responsabilidade: monta FastAPI, conecta serviços, rotas e proteções HTTP.
from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.api.v1.admin import internal_router as internal_admin_router
from app.api.v1.admin import router as admin_router
from app.api.v1.contact import router as contact_router
from app.api.v1.donations import router as donations_router
from app.api.v1.health import router as health_router
from app.api.v1.org import router as org_router
from app.api.v1.projects import router as projects_router
from app.api.v1.publications import router as publications_router
from app.api.v1.transparency import router as transparency_router
from app.api.v1.webhooks import router as webhooks_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, redact_pii
from app.core.security import (
    RateLimitMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.db.memory_repository import InMemoryRepository
from app.db.repository import DatabaseRepository, FirestoreRepository

logger = logging.getLogger(__name__)


# Seleciona repositório injetado, armazenamento de teste ou Firestore conforme configuração.
# _resolve_repository: função; recebe cfg (Settings), db (DatabaseRepository | None); retorna
# DatabaseRepository.
def _resolve_repository(cfg: Settings, db: DatabaseRepository | None) -> DatabaseRepository:
    if db is not None:
        return db
    has_creds = bool(
        cfg.firebase_service_account_json.strip()
        or cfg.has_google_application_credentials_file
        or cfg.has_firestore_emulator
    )
    if cfg.app_env == "test" and not has_creds:
        return InMemoryRepository()
    return FirestoreRepository(cfg)


# Cria uma aplicação mínima que responde 503 quando a inicialização Vercel falha.
def _create_degraded_app(exc: Exception) -> FastAPI:
    if isinstance(exc, ValidationError):
        fields = ", ".join(str(err.get("loc", ("config",))[-1]) for err in exc.errors())
        detail = f"Configuracao invalida nas variaveis de ambiente: {fields}."
    elif isinstance(exc, RuntimeError):
        detail = redact_pii(str(exc))
    else:
        detail = f"Falha ao inicializar API ({type(exc).__name__})."

    logger.error("API startup degraded on Vercel: %s", detail)
    fallback = FastAPI(title="ONG CAINE API (Degraded)")

# Responde a qualquer caminho com diagnóstico seguro do modo degradado.
    @fallback.api_route(
        "/{full_path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )
    async def degraded_handler(full_path: str = "") -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "path": full_path, "detail": detail},
            headers={
                "Cache-Control": "no-store, private",
                "X-Content-Type-Options": "nosniff",
            },
        )

    return fallback


# Valida configurações e compõe middleware, dependências, ciclo de vida e rotas da API.
# Recebe configurações/repositório opcionais para permitir injeção e testes.
# create_app: função; recebe settings (Settings | None), db (DatabaseRepository | None); retorna
# FastAPI.
def create_app(
    settings: Settings | None = None,
    db: DatabaseRepository | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    cfg.validate_production_safety()
    configure_logging()
    repo = _resolve_repository(cfg, db)

# Fecha conexões no encerramento; o seed inicial roda sob demanda na primeira leitura.
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await repo.close()

    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        docs_url="/api/docs" if cfg.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.db = repo

# Registra o tipo da falha inesperada e retorna resposta genérica sem expor detalhes internos.
# unhandled_exception_handler: função assíncrona; recebe _request (Request), exc (Exception);
# retorna JSONResponse.
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled API exception: %s", type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "Erro interno inesperado."})

    app.add_middleware(
        RateLimitMiddleware,
        default_limit=cfg.rate_limit_public,
        redis_url=cfg.redis_url,
        rate_limit_backend=cfg.rate_limit_backend,
        trusted_proxy_ips=cfg.trusted_proxy_list,
        trust_vercel_headers=cfg.resolved_trust_vercel_headers,
    )
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=cfg.max_request_body_bytes)
    app.add_middleware(SecurityHeadersMiddleware, is_production=(cfg.app_env == "production"))
    if cfg.trusted_hosts != ["*"]:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=cfg.trusted_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_origin_regex=cfg.allowed_origin_regex or None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Idempotency-Key", "X-Admin-Key"],
    )

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(donations_router, prefix="/api/v1")
    app.include_router(webhooks_router, prefix="/api/v1")
    app.include_router(contact_router, prefix="/api/v1")
    app.include_router(org_router, prefix="/api/v1")
    app.include_router(projects_router, prefix="/api/v1")
    app.include_router(publications_router, prefix="/api/v1")
    app.include_router(transparency_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    app.include_router(internal_admin_router, prefix="/api/v1")

    # Fallback local/container para /api/flags fora da Vercel (Nginx/Hostinger/Azure).
    @app.get("/api/flags", tags=["flags"], include_in_schema=False)
    async def get_fallback_feature_flags(response: Response) -> dict[str, object]:
        response.headers["Cache-Control"] = "no-store"
        return {
            "flags": {
                "publications-page": True,
                "food-donation-email": True,
                "asaas-pix-enabled": True,
            },
            "source": "fallback",
        }

    return app


# Cria a aplicação normal ou converte falhas de inicialização em modo degradado na Vercel.
def _create_entrypoint_app() -> FastAPI:
    if os.getenv("VERCEL") == "1":
        try:
            return create_app()
        except Exception as startup_exc:
            return _create_degraded_app(startup_exc)
    return create_app()


app = _create_entrypoint_app()
