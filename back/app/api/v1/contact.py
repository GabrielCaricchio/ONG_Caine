# Responsabilidade da pasta: define os endpoints HTTP da API, valida parâmetros e escolhe respostas.
# Responsabilidade deste arquivo: implementa a parte correspondente de contact.
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, field_validator

from app.core.config import Settings
from app.core.security import hash_pii
from app.db.models import ContactMessageRecord
from app.db.repository import DatabaseRepository, get_db_repo
from app.providers.email_notifier import ConfiguredEmailNotifier, EmailNotifier

router = APIRouter(prefix="/contact", tags=["contact"])


# get_email_notifier: recebe settings: Settings; executa a responsabilidade descrita pelo nome e retorna EmailNotifier.
def get_email_notifier(settings: Settings) -> EmailNotifier:
    return ConfiguredEmailNotifier(settings)


# _mask_contact: recebe raw: str; executa a responsabilidade descrita pelo nome e retorna str.
def _mask_contact(raw: str) -> str:
    clean = raw.strip()
    if "@" in clean:
        local, domain = clean.split("@", 1)
        prefix = local[:2] if len(local) >= 2 else "*"
        return f"{prefix}***@{domain}"
    if len(clean) <= 4:
        return "****"
    return f"{'*' * (len(clean) - 4)}{clean[-4:]}"


# CreateContactRequest: organiza dados e comportamentos relacionados.
class CreateContactRequest(BaseModel):
    category: Literal["alimentos", "voluntariado", "duvidas"]
    sender_name: str = Field(min_length=2, max_length=120)
    sender_contact: str = Field(min_length=5, max_length=120)
    message: str = Field(min_length=10, max_length=2000)
    lgpd_consent: bool

    @field_validator("lgpd_consent")
    @classmethod
# must_consent: recebe cls: valor não anotado, value: bool; executa a responsabilidade descrita pelo nome e retorna bool.
    def must_consent(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Consentimento LGPD obrigatorio.")
        return value


# ContactResponse: organiza dados e comportamentos relacionados.
class ContactResponse(BaseModel):
    message_id: str
    category: str
    status: str
    notification_sent: bool = False


@router.post("", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
# submit_contact: recebe payload: CreateContactRequest, request: Request, repo: Annotated[DatabaseRepository, Depends(get_db_repo)]; executa a responsabilidade descrita pelo nome e retorna ContactResponse.
async def submit_contact(
    payload: CreateContactRequest,
    request: Request,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> ContactResponse:
    settings: Settings = request.app.state.settings
    raw_contact = payload.sender_contact.strip()
    normalized_contact = raw_contact.lower()
    clean_name = payload.sender_name.strip()
    clean_message = payload.message.strip()

    notification_sent = False
    if payload.category == "alimentos":
        notifier = get_email_notifier(settings)
        try:
            notification_sent = await notifier.send_food_donation_notification(
                sender_name=clean_name,
                sender_contact=raw_contact,
                message=clean_message,
            )
        except Exception:
            notification_sent = False

    record = await repo.create_contact_message(
        ContactMessageRecord(
            category=payload.category,
            sender_name=clean_name,
            sender_contact_masked=_mask_contact(normalized_contact),
            sender_contact_hash=hash_pii(normalized_contact, salt=settings.pii_hash_salt),
            message=clean_message,
            lgpd_consent=True,
            email_notified=notification_sent,
        )
    )
    return ContactResponse(
        message_id=record.id,
        category=record.category,
        status="received",
        notification_sent=notification_sent,
    )
