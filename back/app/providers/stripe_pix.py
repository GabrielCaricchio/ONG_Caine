from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import stripe

from app.providers.payment_port import PixChargeRequest, PixChargeResult, VerifiedWebhookEvent


class StripePixProvider:
    """Stripe adapter strictly restricted to BRL Pix PaymentIntents."""

    def __init__(
        self,
        *,
        client: stripe.StripeClient,
        webhook_secret: str,
        expires_seconds: int = 3600,
        return_url: str | None = None,
    ) -> None:
        self._client = client
        self._webhook_secret = webhook_secret
        self._expires_seconds = expires_seconds
        self._return_url = (return_url or "").strip()

    def create_pix_charge(self, request: PixChargeRequest) -> PixChargeResult:
        billing_details: dict[str, Any] = {
            "name": request.donor_name or "Doador ONG CAINE",
        }
        if request.donor_email:
            billing_details["email"] = request.donor_email

        payment_method_data: dict[str, Any] = {
            "type": "pix",
            "billing_details": billing_details,
        }
        params: dict[str, Any] = {
            "amount": request.amount_cents,
            "currency": "brl",
            "allowed_payment_method_types": ["pix"],
            "confirm": True,
            "payment_method_data": payment_method_data,
            "payment_method_options": {
                "pix": {"expires_after_seconds": self._expires_seconds},
            },
            "metadata": {
                "source": "ong-caine-web",
                "idempotency_key": request.idempotency_key,
            },
        }
        if self._return_url:
            params["return_url"] = self._return_url
        if request.donor_tax_id:
            params["payment_method_data"]["billing_details"]["tax_id"] = request.donor_tax_id

        pi = self._client.v1.payment_intents.create(
            params=params,  # type: ignore[arg-type]
            options={"idempotency_key": request.idempotency_key},
        )
        qr_info = pi.next_action.pix_display_qr_code if pi.next_action else None
        if qr_info is None or not qr_info.data:
            raise RuntimeError("Stripe nao retornou QR Code Pix.")

        expires_at = (
            datetime.fromtimestamp(qr_info.expires_at, tz=UTC)
            if qr_info.expires_at
            else None
        )
        return PixChargeResult(
            provider="stripe",
            provider_payment_id=pi.id,
            pix_copy_paste=qr_info.data,
            qr_image_url=qr_info.image_url_png,
            expires_at=expires_at,
        )

    def verify_webhook(self, payload: bytes, signature: str) -> VerifiedWebhookEvent:
        if not self._webhook_secret:
            raise ValueError("STRIPE_WEBHOOK_SECRET nao configurado.")

        parsed_meta: dict[str, Any] = {}
        try:
            decoded = json.loads(payload.decode("utf-8"))
            if isinstance(decoded, dict):
                parsed_meta = decoded
        except (UnicodeDecodeError, json.JSONDecodeError):
            parsed_meta = {}

        if parsed_meta.get("object") == "v2.core.event":
            notification = self._client.parse_event_notification(
                payload, signature, self._webhook_secret
            )
            related_obj = getattr(notification, "related_object", None)
            provider_payment_id = getattr(related_obj, "id", None)
            if provider_payment_id is None:
                fetcher = getattr(notification, "fetch_related_object", None)
                if callable(fetcher):
                    provider_payment_id = getattr(fetcher(), "id", None)
            return VerifiedWebhookEvent(
                event_id=str(notification.id),
                event_type=str(notification.type),
                provider_payment_id=(
                    str(provider_payment_id) if provider_payment_id is not None else None
                ),
            )

        event = stripe.Webhook.construct_event(payload, signature, self._webhook_secret)
        event_dict = event.to_dict() if hasattr(event, "to_dict") else dict(event)
        data_obj = (event_dict.get("data") or {}).get("object") or {}
        raw_payment_id = data_obj.get("id") if isinstance(data_obj, dict) else None
        return VerifiedWebhookEvent(
            event_id=str(event_dict["id"]),
            event_type=str(event_dict["type"]),
            provider_payment_id=str(raw_payment_id) if raw_payment_id is not None else None,
        )

    def get_payment_status(self, provider_payment_id: str) -> str:
        pi = self._client.v1.payment_intents.retrieve(provider_payment_id)
        status = str(getattr(pi, "status", "") or "")
        mapping = {
            "succeeded": "succeeded",
            "canceled": "expired",
            "requires_payment_method": "failed",
        }
        return mapping.get(status, "pending")
