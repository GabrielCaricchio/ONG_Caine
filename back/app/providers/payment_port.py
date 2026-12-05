# Responsabilidade da pasta: implementa integrações externas de pagamento e notificação.
# Responsabilidade deste arquivo: implementa a parte correspondente de payment_port.
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


# Classe PixChargeRequest: representa amount_cents, idempotency_key, donor_name, donor_email,
# donor_tax_id.
@dataclass(frozen=True, slots=True)
class PixChargeRequest:
    amount_cents: int
    idempotency_key: str
    donor_name: str = ""
    donor_email: str = ""
    donor_tax_id: str = ""


# Classe PixChargeResult: representa provider, provider_payment_id, pix_copy_paste, qr_image_url,
# expires_at.
@dataclass(frozen=True, slots=True)
class PixChargeResult:
    provider: str
    provider_payment_id: str
    pix_copy_paste: str
    qr_image_url: str | None
    expires_at: datetime | None


# Classe VerifiedWebhookEvent: representa event_id, event_type, provider_payment_id,
# alternate_payment_id.
@dataclass(frozen=True, slots=True)
class VerifiedWebhookEvent:
    event_id: str
    event_type: str
    provider_payment_id: str | None
    alternate_payment_id: str | None = None


# Classe PaymentGateway: representa dados relacionados.
class PaymentGateway(Protocol):
    """Port implemented by Pix payment providers."""

# create_pix_charge: função; recebe self (não informado), request (PixChargeRequest); retorna
# PixChargeResult.
    def create_pix_charge(self, request: PixChargeRequest) -> PixChargeResult: ...

# verify_webhook: função; recebe self (não informado), payload (bytes), signature (str); retorna
# VerifiedWebhookEvent.
    def verify_webhook(self, payload: bytes, signature: str) -> VerifiedWebhookEvent: ...

# get_payment_status: função; recebe self (não informado), provider_payment_id (str); retorna str.
    def get_payment_status(self, provider_payment_id: str) -> str: ...
