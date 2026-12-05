# Responsabilidade da pasta: define os endpoints HTTP da API, valida parâmetros e escolhe respostas.
# Responsabilidade deste arquivo: implementa a parte correspondente de health.
from __future__ import annotations

from fastapi import APIRouter, Request

from app.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


# health_check: função assíncrona; recebe request (Request); retorna dict[str, str].
@router.get("/health")
async def health_check(request: Request) -> dict[str, str]:
    settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
    return {
        "status": "ok",
        "service": settings.service_name,
        "env": settings.app_env,
        "database": "firestore",
        "payment_provider": settings.payment_provider,
    }
