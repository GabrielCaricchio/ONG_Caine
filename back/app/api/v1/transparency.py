# Responsabilidade da pasta: define os endpoints HTTP da API, valida parâmetros e escolhe respostas.
# Responsabilidade deste arquivo: implementa a parte correspondente de transparency.
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.db.repository import DatabaseRepository, get_db_repo

router = APIRouter(prefix="/transparency", tags=["transparency"])


# TransparencySummaryResponse: organiza dados e comportamentos relacionados.
class TransparencySummaryResponse(BaseModel):
    total_confirmed_donations: int
    total_confirmed_cents: int
    currency: str


@router.get("/summary", response_model=TransparencySummaryResponse)
# get_transparency_summary: recebe repo: Annotated[DatabaseRepository, Depends(get_db_repo)]; executa a responsabilidade descrita pelo nome e retorna TransparencySummaryResponse.
async def get_transparency_summary(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> TransparencySummaryResponse:
    total_donations, total_cents = await repo.get_transparency_summary()
    return TransparencySummaryResponse(
        total_confirmed_donations=total_donations,
        total_confirmed_cents=total_cents,
        currency="brl",
    )
