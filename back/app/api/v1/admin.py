from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.projects import ProjectItem, PublicProjectsResponse, to_project_item
from app.api.v1.publications import (
    PublicationItem,
    PublicPublicationsResponse,
    to_publication_item,
)
from app.core.config import Settings
from app.core.security import require_admin_key
from app.db.models import ContactMessage, Donation, Project, Publication
from app.db.session import get_db_session
from app.providers.email_notifier import ConfiguredEmailNotifier
from app.providers.factory import build_payment_gateway
from app.providers.payment_port import PaymentGateway

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_key)],
)

_SYNCABLE_STATUSES = {"succeeded", "failed", "expired"}


def get_payment_gateway(settings: Settings) -> PaymentGateway:
    return build_payment_gateway(settings)


def _validate_https_image_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not cleaned.startswith("https://"):
        raise ValueError("cover_image_url deve iniciar com https://.")
    return cleaned


class AdminMessageItem(BaseModel):
    id: str
    category: str
    sender_name: str
    sender_contact_masked: str
    message: str
    email_notified: bool = False
    created_at: datetime


class AdminMessagesResponse(BaseModel):
    items: list[AdminMessageItem]


class AdminDonationItem(BaseModel):
    id: str
    amount_cents: int
    currency: str
    provider: str
    status: str
    donor_name: str | None
    donor_doc_masked: str | None
    created_at: datetime


class AdminDonationsResponse(BaseModel):
    items: list[AdminDonationItem]


class AdminDonationActionResponse(BaseModel):
    donation_id: str
    status: str


class AdminSystemStatusResponse(BaseModel):
    database_mode: str
    payment_provider: str
    stripe_configured: bool
    pix_key_configured: bool
    email_configured: bool


class AdminDeleteResponse(BaseModel):
    deleted: bool
    id: str


class AdminProjectCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    tag: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=2000)
    status: Literal["active", "archived"] = "active"
    display_order: int = Field(default=0, ge=0, le=1000)


class AdminProjectUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    tag: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, min_length=5, max_length=2000)
    status: Literal["active", "archived"] | None = None
    display_order: int | None = Field(default=None, ge=0, le=1000)


class AdminPublicationCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    category: str = Field(min_length=2, max_length=60)
    summary: str = Field(min_length=5, max_length=400)
    content: str = Field(min_length=10, max_length=10000)
    cover_image_url: str | None = Field(default=None, max_length=500)
    is_published: bool = True

    @field_validator("cover_image_url")
    @classmethod
    def check_cover_image_url(cls, value: str | None) -> str | None:
        return _validate_https_image_url(value)


class AdminPublicationUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    category: str | None = Field(default=None, min_length=2, max_length=60)
    summary: str | None = Field(default=None, min_length=5, max_length=400)
    content: str | None = Field(default=None, min_length=10, max_length=10000)
    cover_image_url: str | None = Field(default=None, max_length=500)
    is_published: bool | None = None

    @field_validator("cover_image_url")
    @classmethod
    def check_cover_image_url(cls, value: str | None) -> str | None:
        return _validate_https_image_url(value)


@router.get("/system-status", response_model=AdminSystemStatusResponse)
async def get_system_status(request: Request) -> AdminSystemStatusResponse:
    settings: Settings = request.app.state.settings
    return AdminSystemStatusResponse(
        database_mode="ephemeral" if settings.is_ephemeral_db else "persistent",
        payment_provider=settings.payment_provider,
        stripe_configured=bool(
            settings.stripe_secret_key.strip() and settings.stripe_webhook_secret.strip()
        ),
        pix_key_configured=bool(settings.pix_key.strip()),
        email_configured=ConfiguredEmailNotifier(settings).is_configured,
    )


@router.get("/messages", response_model=AdminMessagesResponse)
async def list_contact_messages(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminMessagesResponse:
    rows = (
        await session.scalars(
            select(ContactMessage).order_by(desc(ContactMessage.created_at)).limit(limit)
        )
    ).all()
    return AdminMessagesResponse(
        items=[
            AdminMessageItem(
                id=row.id,
                category=row.category,
                sender_name=row.sender_name,
                sender_contact_masked=row.sender_contact_masked,
                message=row.message,
                email_notified=bool(row.email_notified),
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.get("/donations", response_model=AdminDonationsResponse)
async def list_donations(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminDonationsResponse:
    rows = (
        await session.scalars(
            select(Donation).order_by(desc(Donation.created_at)).limit(limit)
        )
    ).all()
    return AdminDonationsResponse(
        items=[
            AdminDonationItem(
                id=row.id,
                amount_cents=row.amount_cents,
                currency=row.currency,
                provider=row.provider,
                status=row.status,
                donor_name=row.donor_name,
                donor_doc_masked=row.donor_doc_masked,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.patch("/donations/{donation_id}/confirm", response_model=AdminDonationActionResponse)
async def confirm_static_pix_donation(
    donation_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminDonationActionResponse:
    donation = await session.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    if donation.provider != "static_pix":
        raise HTTPException(
            status_code=409,
            detail="Doacoes Stripe sao confirmadas exclusivamente via webhook assinado.",
        )
    donation.status = "succeeded"
    await session.commit()
    return AdminDonationActionResponse(donation_id=donation.id, status=donation.status)


@router.patch("/donations/{donation_id}/reject", response_model=AdminDonationActionResponse)
async def reject_static_pix_donation(
    donation_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminDonationActionResponse:
    donation = await session.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    if donation.provider != "static_pix":
        raise HTTPException(
            status_code=409,
            detail="Doacoes Stripe sao gerenciadas exclusivamente pela Stripe.",
        )
    if donation.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="Apenas doacoes Pix pendentes podem ser rejeitadas.",
        )
    donation.status = "expired"
    await session.commit()
    return AdminDonationActionResponse(donation_id=donation.id, status=donation.status)


@router.post("/donations/{donation_id}/sync", response_model=AdminDonationActionResponse)
async def sync_stripe_donation(
    donation_id: str,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminDonationActionResponse:
    donation = await session.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    if donation.provider != "stripe" or not donation.provider_payment_id:
        raise HTTPException(
            status_code=409,
            detail="Sincronizacao Stripe disponivel apenas para doacoes Stripe.",
        )
    settings: Settings = request.app.state.settings
    try:
        gateway = get_payment_gateway(settings)
        remote_status = gateway.get_payment_status(donation.provider_payment_id)
    except (stripe.StripeError, ValueError) as exc:
        logger.warning("Admin Stripe sync failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Nao foi possivel consultar o status do pagamento na Stripe.",
        ) from exc

    if remote_status in _SYNCABLE_STATUSES and remote_status != donation.status:
        donation.status = remote_status
        await session.commit()
    return AdminDonationActionResponse(donation_id=donation.id, status=donation.status)


@router.get("/projects", response_model=PublicProjectsResponse)
async def list_admin_projects(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicProjectsResponse:
    rows = (
        await session.scalars(
            select(Project).order_by(asc(Project.display_order), asc(Project.created_at))
        )
    ).all()
    return PublicProjectsResponse(items=[to_project_item(row) for row in rows])


@router.post("/projects", response_model=ProjectItem, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: AdminProjectCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectItem:
    project = Project(
        title=payload.title.strip(),
        tag=payload.tag.strip(),
        description=payload.description.strip(),
        status=payload.status,
        display_order=payload.display_order,
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return to_project_item(project)


@router.patch("/projects/{project_id}", response_model=ProjectItem)
async def update_project(
    project_id: str,
    payload: AdminProjectUpdateRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectItem:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Projeto nao encontrado.")
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(project, field_name, value)
    await session.commit()
    await session.refresh(project)
    return to_project_item(project)


@router.delete("/projects/{project_id}", response_model=AdminDeleteResponse)
async def delete_project(
    project_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminDeleteResponse:
    project = await session.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Projeto nao encontrado.")
    await session.delete(project)
    await session.commit()
    return AdminDeleteResponse(deleted=True, id=project_id)


@router.get("/publications", response_model=PublicPublicationsResponse)
async def list_admin_publications(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicPublicationsResponse:
    rows = (
        await session.scalars(select(Publication).order_by(desc(Publication.created_at)))
    ).all()
    return PublicPublicationsResponse(items=[to_publication_item(row) for row in rows])


@router.post("/publications", response_model=PublicationItem, status_code=status.HTTP_201_CREATED)
async def create_publication(
    payload: AdminPublicationCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicationItem:
    publication = Publication(
        title=payload.title.strip(),
        category=payload.category.strip(),
        summary=payload.summary.strip(),
        content=payload.content.strip(),
        cover_image_url=payload.cover_image_url,
        is_published=payload.is_published,
        published_at=datetime.now(UTC) if payload.is_published else None,
    )
    session.add(publication)
    await session.commit()
    await session.refresh(publication)
    return to_publication_item(publication)


@router.patch("/publications/{publication_id}", response_model=PublicationItem)
async def update_publication(
    publication_id: str,
    payload: AdminPublicationUpdateRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicationItem:
    publication = await session.get(Publication, publication_id)
    if publication is None:
        raise HTTPException(status_code=404, detail="Publicacao nao encontrada.")
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(publication, field_name, value)
    if updates.get("is_published") is True and publication.published_at is None:
        publication.published_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(publication)
    return to_publication_item(publication)


@router.delete("/publications/{publication_id}", response_model=AdminDeleteResponse)
async def delete_publication(
    publication_id: str,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminDeleteResponse:
    publication = await session.get(Publication, publication_id)
    if publication is None:
        raise HTTPException(status_code=404, detail="Publicacao nao encontrada.")
    await session.delete(publication)
    await session.commit()
    return AdminDeleteResponse(deleted=True, id=publication_id)
