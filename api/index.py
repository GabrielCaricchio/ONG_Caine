from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import ValidationError

BACK_DIR = str(Path(__file__).resolve().parents[1] / "back")
if BACK_DIR not in sys.path:
    sys.path.insert(0, BACK_DIR)

from app.core.logging import redact_pii  # noqa: E402

logger = logging.getLogger(__name__)


def _build_degraded_app(exc: Exception) -> FastAPI:
    if isinstance(exc, ValidationError):
        fields = ", ".join(str(err.get("loc", ("config",))[-1]) for err in exc.errors())
        detail = f"Configuracao invalida nas variaveis de ambiente: {fields}."
    elif isinstance(exc, RuntimeError):
        detail = redact_pii(str(exc))
    else:
        detail = f"Falha ao inicializar API ({type(exc).__name__})."

    logger.error("Vercel API startup degraded: %s", detail)
    fallback = FastAPI(title="ONG CAINE API (Degraded)")

    @fallback.api_route(
        "/{full_path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )
    async def degraded_handler(full_path: str = "") -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "path": full_path, "detail": detail},
        )

    return fallback


try:
    from app.main import create_app

    app = create_app()
except Exception as startup_exc:  # pragma: no cover - verified via test_api_index fallback
    app = _build_degraded_app(startup_exc)
