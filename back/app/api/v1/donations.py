# Responsabilidade da pasta: define os endpoints HTTP da API, valida parâmetros e escolhe
# respostas.
# Responsabilidade: valida doações Pix, cria cobranças e consulta status.
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.logging import redact_pii
from app.core.security import hash_pii, mask_document, validate_cpf
from app.db.models import DonationRecord, utcnow
from app.db.repository import DatabaseRepository, get_db_repo
from app.providers.asaas_pix import AsaasApiError
from app.providers.factory import build_payment_gateway, build_static_pix_gateway
from app.providers.payment_port import PaymentGateway, PixChargeRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/donations", tags=["donations"])

_RECONCILABLE_STATUSES = {"succeeded", "failed", "expired"}
_EMAIL_FORMAT_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# Constrói o gateway Pix configurado para que a rota use o provedor selecionado.
# Recebe settings de execução e retorna a implementação do contrato PaymentGateway.
def get_payment_gateway(settings: Settings) -> PaymentGateway:
    return build_payment_gateway(settings)


# Traduz o identificador interno do provedor em um rótulo legível para a resposta da API.
def _provider_label(provider: str) -> str:
    return "Asaas Pix" if provider == "asaas" else "Pix Direto — Chave da ONG"


# Indica se a doação usou Pix estático como contingência do provedor Asaas.
def _is_fallback(settings: Settings, provider: str) -> bool:
    return settings.payment_provider == "asaas" and provider == "static_pix"


# Indica se a chave Pix direta deve ser incluída na resposta pública da cobrança.
def _exposed_pix_key(settings: Settings, provider: str) -> str | None:
    if provider == "static_pix" or settings.expose_pix_key_publicly:
        return settings.pix_key.strip() or None
    return None


# Formata centavos como reais para compor mensagens de validação exibidas ao cliente.
def _format_brl(cents: int) -> str:
    return f"{cents / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# Modelo de entrada da criação Pix; valida limites monetários, nome obrigatório e CPF.
class CreatePixDonationRequest(BaseModel):
    amount_cents: int
    donor_name: str = Field(..., min_length=1, max_length=120)
    donor_email: str = Field(default="", max_length=160)
    donor_cpf: str = Field(default="", max_length=18)
    is_anonymous: bool = False
    privacy_acknowledged: bool = True

# Exige ciência da política de privacidade quando enviada explicitamente pelo cliente.
    @field_validator("privacy_acknowledged")
    @classmethod
    def check_privacy_acknowledged(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Ciencia da politica de privacidade obrigatoria.")
        return value

# Rejeita nome vazio ou composto apenas por espaços e retorna o texto normalizado.
    @field_validator("donor_name")
    @classmethod
    def check_donor_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Informe o nome do doador.")
        return cleaned

# Permite e-mail vazio; quando preenchido, valida formato básico sem espaços.
    @field_validator("donor_email")
    @classmethod
    def check_donor_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            return ""
        if not _EMAIL_FORMAT_RE.match(cleaned):
            raise ValueError("Informe um e-mail valido.")
        return cleaned

# Rejeita valores abaixo/acima dos limites aceitos e retorna o valor validado.
    @field_validator("amount_cents")
    @classmethod
    def check_amount_cents(cls, value: int) -> int:
        if value < 500:
            raise ValueError("O valor mínimo da doação é R$ 5,00.")
        if value > 1_000_000:
            raise ValueError("O valor máximo da doação é R$ 10.000,00.")
        return value

# Permite CPF vazio quando aplicável; caso informado, retorna seus dígitos validados.
    @field_validator("donor_cpf")
    @classmethod
    def check_cpf(cls, value: str) -> str:
        if not value.strip():
            return ""
        return validate_cpf(value)


# Modelo da resposta de criação, incluindo cobrança Pix, provedor, contingência e vencimento.
# Contém donation_id, status, amount_cents, currency, provider,
# fallback_used, provider_label, pix_copy_paste, ....
class PixDonationResponse(BaseModel):
    donation_id: str
    status: str
    amount_cents: int
    currency: str
    provider: str
    fallback_used: bool = False
    provider_label: str = "Asaas Pix"
    pix_copy_paste: str
    pix_key: str | None = None
    qr_image_url: str | None
    expires_at: datetime | None


# Modelo da resposta de consulta do status e dos metadados da doação.
# Contém donation_id, status, amount_cents, currency, provider,
# fallback_used, expires_at.
class DonationStatusResponse(BaseModel):
    donation_id: str
    status: str
    amount_cents: int
    currency: str
    provider: str = "asaas"
    fallback_used: bool = False
    expires_at: datetime | None


# Cria uma cobrança Pix, aplica idempotência e contingência configurada e persiste apenas dados
# necessários da doação; recebe payload e contexto da aplicação e retorna os dados para pagamento.
# create_pix_donation: função assíncrona; recebe payload (CreatePixDonationRequest), request
# (Request), repo (Annotated[DatabaseRepository, Depends(get_db_repo)]), idempotency_key
# (Annotated[str | None, Header(alias='Idempotency-Key')]); retorna PixDonationResponse.
@router.post("/pix", response_model=PixDonationResponse, status_code=status.HTTP_201_CREATED)
async def create_pix_donation(
    payload: CreatePixDonationRequest,
    request: Request,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> PixDonationResponse:
    settings: Settings = request.app.state.settings
    if payload.amount_cents < settings.min_donation_cents:
        raise HTTPException(
            status_code=422,
            detail=f"O valor mínimo da doação é R$ {_format_brl(settings.min_donation_cents)}.",
        )
    if payload.amount_cents > settings.max_donation_cents:
        raise HTTPException(
            status_code=422,
            detail=f"O valor máximo da doação é R$ {_format_brl(settings.max_donation_cents)}.",
        )

    if settings.payment_provider == "asaas" and not payload.donor_cpf:
        raise HTTPException(
            status_code=422,
            detail="CPF obrigatorio para pagamento Pix via Asaas.",
        )

    idem = (idempotency_key or str(uuid4()))[:128]
    canonical_payload = json.dumps(
        {
            "amount_cents": payload.amount_cents,
            "donor_cpf": payload.donor_cpf,
            "donor_name": payload.donor_name.strip(),
            "donor_email": payload.donor_email.strip().lower(),
            "is_anonymous": payload.is_anonymous,
        },
        sort_keys=True,
    )
    payload_hash = hash_pii(
        canonical_payload,
        salt=settings.pii_hash_salt,
        purpose="idempotency_payload",
    )
    existing = await repo.get_donation_by_idempotency_key(idem)
    if existing is not None:
        if (
            existing.idempotency_payload_hash is not None
            and existing.idempotency_payload_hash != payload_hash
        ):
            raise HTTPException(
                status_code=409,
                detail="Idempotency-Key ja utilizada com parametros diferentes.",
            )
        return PixDonationResponse(
            donation_id=existing.id,
            status=existing.status,
            amount_cents=existing.amount_cents,
            currency=existing.currency,
            provider=existing.provider,
            fallback_used=_is_fallback(settings, existing.provider),
            provider_label=_provider_label(existing.provider),
            pix_copy_paste=existing.pix_copy_paste,
            pix_key=_exposed_pix_key(settings, existing.provider),
            qr_image_url=existing.qr_image_url,
            expires_at=existing.expires_at,
        )

    charge_req = PixChargeRequest(
        amount_cents=payload.amount_cents,
        idempotency_key=idem,
        donor_name=payload.donor_name.strip(),
        donor_email=payload.donor_email.strip().lower(),
        donor_tax_id=payload.donor_cpf,
    )

    try:
        gateway = get_payment_gateway(settings)
        charge = await run_in_threadpool(gateway.create_pix_charge, charge_req)
    except AsaasApiError as exc:
        if exc.status_code in {400, 422}:
            raise HTTPException(
                status_code=422,
                detail="Dados invalidos para gerar cobranca Pix no provedor.",
            ) from exc
        err_msg = redact_pii(str(exc))
        if not settings.pix_key.strip():
            logger.warning(
                "Asaas Pix unavailable (%s: %s) and no PIX_KEY configured.",
                type(exc).__name__,
                err_msg,
            )
            raise HTTPException(
                status_code=502,
                detail="Nao foi possivel gerar a cobranca Pix via Asaas no momento.",
            ) from exc
        logger.warning(
            "Asaas Pix failed (%s: %s); falling back to static_pix.",
            type(exc).__name__,
            err_msg,
        )
        charge = await run_in_threadpool(
            build_static_pix_gateway(settings).create_pix_charge,
            charge_req,
        )
    except httpx.HTTPError as exc:
        err_msg = redact_pii(str(exc))
        if not settings.pix_key.strip():
            logger.warning(
                "Asaas Pix unavailable (%s: %s) and no PIX_KEY configured.",
                type(exc).__name__,
                err_msg,
            )
            raise HTTPException(
                status_code=502,
                detail="Nao foi possivel gerar a cobranca Pix via Asaas no momento.",
            ) from exc
        logger.warning(
            "Asaas Pix failed (%s: %s); falling back to static_pix.",
            type(exc).__name__,
            err_msg,
        )
        charge = await run_in_threadpool(
            build_static_pix_gateway(settings).create_pix_charge,
            charge_req,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Pagamento Pix indisponivel: "
                "configure ASAAS_API_KEY ou PIX_KEY no ambiente."
            ),
        ) from exc

    now = utcnow()
    retention_until = now + timedelta(days=settings.lgpd_donation_pii_retention_days)
    persisted_name = None if payload.is_anonymous else (payload.donor_name.strip() or None)
    donation = await repo.create_donation(
        DonationRecord(
            amount_cents=payload.amount_cents,
            currency="brl",
            provider=charge.provider,
            provider_payment_id=charge.provider_payment_id,
            idempotency_key=idem,
            idempotency_payload_hash=payload_hash,
            status="pending",
            donor_name=persisted_name,
            is_anonymous=payload.is_anonymous,
            donor_doc_hash=(
                hash_pii(payload.donor_cpf, salt=settings.pii_hash_salt, purpose="cpf")
                if payload.donor_cpf
                else None
            ),
            donor_doc_masked=mask_document(payload.donor_cpf) if payload.donor_cpf else None,
            donor_email_hash=(
                hash_pii(
                    payload.donor_email.strip().lower(),
                    salt=settings.pii_hash_salt,
                    purpose="donation_email",
                )
                if payload.donor_email.strip()
                else None
            ),
            pix_copy_paste=charge.pix_copy_paste,
            qr_image_url=charge.qr_image_url,
            expires_at=charge.expires_at,
            privacy_notice_version=settings.lgpd_policy_version,
            retention_expires_at=retention_until,
        )
    )

    return PixDonationResponse(
        donation_id=donation.id,
        status=donation.status,
        amount_cents=donation.amount_cents,
        currency=donation.currency,
        provider=donation.provider,
        fallback_used=_is_fallback(settings, donation.provider),
        provider_label=_provider_label(donation.provider),
        pix_copy_paste=donation.pix_copy_paste,
        pix_key=_exposed_pix_key(settings, donation.provider),
        qr_image_url=donation.qr_image_url,
        expires_at=donation.expires_at,
    )


# Consulta a doação e reconcilia status pendente com Asaas quando disponível; retorna status
# atual.
# get_donation_status: função assíncrona; recebe donation_id (str), request (Request), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna DonationStatusResponse.
@router.get("/{donation_id}/status", response_model=DonationStatusResponse)
async def get_donation_status(
    donation_id: str,
    request: Request,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> DonationStatusResponse:
    donation = await repo.get_donation(donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")

    settings: Settings = request.app.state.settings
    if (
        donation.provider == "asaas"
        and donation.status == "pending"
        and donation.provider_payment_id
    ):
        try:
            gateway = get_payment_gateway(settings)
            remote_status = await run_in_threadpool(
                gateway.get_payment_status,
                donation.provider_payment_id,
            )
            if remote_status in _RECONCILABLE_STATUSES and remote_status != donation.status:
                updated = await repo.update_donation_status(donation.id, remote_status)
                if updated is not None:
                    donation = updated
        except Exception as exc:
            logger.warning(
                "Asaas status reconciliation skipped (%s).",
                type(exc).__name__,
            )

    return DonationStatusResponse(
        donation_id=donation.id,
        status=donation.status,
        amount_cents=donation.amount_cents,
        currency=donation.currency,
        provider=donation.provider,
        fallback_used=_is_fallback(settings, donation.provider),
        expires_at=donation.expires_at,
    )
