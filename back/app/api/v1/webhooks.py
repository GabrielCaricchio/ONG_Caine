from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app.core.config import Settings
from app.db.repository import DatabaseRepository, get_db_repo
from app.providers.factory import build_payment_gateway
from app.providers.payment_port import PaymentGateway

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

_STATUS_MAP = {
    "payment_intent.succeeded": "succeeded",
    "v1.payment_intent.succeeded": "succeeded",
    "payment_intent.payment_failed": "failed",
    "v1.payment_intent.payment_failed": "failed",
    "payment_intent.canceled": "expired",
    "v1.payment_intent.canceled": "expired",
}


def get_payment_gateway(settings: Settings) -> PaymentGateway:
    return build_payment_gateway(settings)


@router.post("/stripe")
async def handle_stripe_webhook(
    request: Request,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
) -> dict[str, bool]:
    if not stripe_signature:
        raise HTTPException(status_code=400, detail="Cabecalho Stripe-Signature ausente.")

    payload = await request.body()
    settings: Settings = request.app.state.settings
    gateway = get_payment_gateway(settings)

    try:
        event = gateway.verify_webhook(payload, stripe_signature)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Assinatura webhook invalida.") from exc

    is_new = await repo.record_webhook_event_if_new(event.event_id, event.event_type)
    if not is_new:
        return {"processed": False, "duplicate": True}

    new_status = _STATUS_MAP.get(event.event_type)
    if new_status and event.provider_payment_id:
        donation = await repo.get_donation_by_provider_payment_id(event.provider_payment_id)
        if donation is not None:
            await repo.update_donation_status(donation.id, new_status)

    return {"processed": True, "duplicate": False}
