# Responsabilidade da pasta: implementa integrações externas de pagamento e notificação.
# Responsabilidade deste arquivo: implementa a parte correspondente de payment_port.
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
# PixChargeRequest: organiza dados e comportamentos relacionados.
class PixChargeRequest:
    amount_cents: int
    idempotency_key: str
    donor_name: str = ""
    donor_email: str = ""
    donor_tax_id: str = ""


@dataclass(frozen=True, slots=True)
# PixChargeResult: organiza dados e comportamentos relacionados.
class PixChargeResult:
    provider: str
    provider_payment_id: str
    pix_copy_paste: str
    qr_image_url: str | None
    expires_at: datetime | None


@dataclass(frozen=True, slots=True)
# VerifiedWebhookEvent: organiza dados e comportamentos relacionados.
class VerifiedWebhookEvent:
    event_id: str
    event_type: str
    provider_payment_id: str | None
    alternate_payment_id: str | None = None


# PaymentGateway: organiza dados e comportamentos relacionados.
class PaymentGateway(Protocol):
    """Port implemented by Pix payment providers."""

# create_pix_charge: recebe self: valor não anotado, request: PixChargeRequest; executa a responsabilidade descrita pelo nome e retorna PixChargeResult.
    def create_pix_charge(self, request: PixChargeRequest) -> PixChargeResult: ...

# verify_webhook: recebe self: valor não anotado, payload: bytes, signature: str; executa a responsabilidade descrita pelo nome e retorna VerifiedWebhookEvent.
    def verify_webhook(self, payload: bytes, signature: str) -> VerifiedWebhookEvent: ...

# get_payment_status: recebe self: valor não anotado, provider_payment_id: str; executa a responsabilidade descrita pelo nome e retorna str.
    def get_payment_status(self, provider_payment_id: str) -> str: ...
