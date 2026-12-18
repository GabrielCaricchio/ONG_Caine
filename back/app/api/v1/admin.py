# Responsabilidade da pasta: define os endpoints HTTP da API, valida parâmetros e escolhe
# respostas.
# Responsabilidade: protege a gestão de doações, mensagens, projetos e publicações.
from __future__ import annotations

import hmac
import logging
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, StringConstraints, field_validator
from starlette.concurrency import run_in_threadpool

from app.api.v1.projects import ProjectItem, PublicProjectsResponse, to_project_item
from app.api.v1.publications import (
    PublicationItem,
    PublicPublicationsResponse,
    to_publication_item,
)
from app.core.config import Settings
from app.core.security import require_admin_key
from app.db.models import ProjectRecord, PublicationRecord
from app.db.repository import DatabaseRepository, get_db_repo
from app.providers.asaas_pix import AsaasApiError
from app.providers.email_notifier import ConfiguredEmailNotifier
from app.providers.factory import build_payment_gateway
from app.providers.payment_port import PaymentGateway

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_key)],
)
internal_router = APIRouter(prefix="/internal", tags=["internal"])

_SYNCABLE_STATUSES = {"succeeded", "failed", "expired"}


# Autoriza execuções agendadas de manutenção LGPD por CRON_SECRET ou X-Admin-Key.
def require_cron_or_admin_key(
    request: Request,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    x_admin_key: Annotated[str | None, Header(alias="X-Admin-Key")] = None,
) -> None:
    settings: Settings = request.app.state.settings
    expected_cron = str(settings.cron_secret or "").strip()
    expected_admin = str(settings.admin_api_key or "").strip()
    if not expected_cron and not expected_admin:
        raise HTTPException(status_code=503, detail="Acesso interno nao configurado.")

    if expected_cron and authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
        if token and hmac.compare_digest(token, expected_cron):
            return
    if expected_admin and x_admin_key and hmac.compare_digest(x_admin_key, expected_admin):
        return
    raise HTTPException(status_code=401, detail="Credencial interna invalida.")


# Constrói o gateway de pagamento para consultar uma cobrança Asaas durante a sincronização.
def get_payment_gateway(settings: Settings) -> PaymentGateway:
    return build_payment_gateway(settings)


# Normaliza URL de imagem vazia para None e rejeita endereços inválidos ou fora de HTTPS.
def _validate_https_image_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValueError("cover_image_url contem caracteres invalidos.")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("cover_image_url deve ser uma URL HTTPS valida sem credenciais.")
    return cleaned


# Esquema de cada mensagem apresentada no painel, usando contato mascarado para reduzir exposição.
# Contém id, category, sender_name, sender_contact_masked, message,
# email_notified, created_at.
class AdminMessageItem(BaseModel):
    id: str
    category: str
    sender_name: str
    sender_contact_masked: str
    message: str
    lgpd_consent_at: datetime | None = None
    lgpd_consent_version: str | None = None
    email_notified: bool = False
    created_at: datetime


# Envelope da lista paginada de mensagens retornada ao painel.
class AdminMessagesResponse(BaseModel):
    items: list[AdminMessageItem]


# Esquema de doação administrativa, incluindo status, flag de anonimato e documento mascarado.
# Contém id, amount_cents, currency, provider, status, donor_name,
# is_anonymous, donor_doc_masked, created_at.
class AdminDonationItem(BaseModel):
    id: str
    amount_cents: int
    currency: str
    provider: str
    status: str
    donor_name: str | None
    is_anonymous: bool = False
    donor_doc_masked: str | None
    anonymized_at: datetime | None = None
    created_at: datetime


# Envelope da lista de doações retornada ao painel.
class AdminDonationsResponse(BaseModel):
    items: list[AdminDonationItem]


# Resultado mínimo de uma ação administrativa sobre uma doação.
class AdminDonationActionResponse(BaseModel):
    donation_id: str
    status: str


# Estado operacional sem credenciais, exibido no painel administrativo.
# Contém database_mode, payment_provider, asaas_configured,
# pix_key_configured, email_configured.
class AdminSystemStatusResponse(BaseModel):
    database_mode: str
    payment_provider: str
    asaas_configured: bool
    pix_key_configured: bool
    email_configured: bool


# Confirmação padronizada de exclusão com identificador do registro removido.
class AdminDeleteResponse(BaseModel):
    deleted: bool
    id: str


# Resultado de anonimização LGPD sobre uma doação existente.
class AdminDonationAnonymizeResponse(BaseModel):
    donation_id: str
    is_anonymous: bool
    anonymized_at: datetime


# Contadores devolvidos após execução de expurgo/anonimização por vencimento de retenção.
class AdminLgpdPurgeResponse(BaseModel):
    messages_deleted: int
    donations_anonymized: int


# Dados de criação de projeto com limites de tamanho e valores permitidos para status/ordem.
class AdminProjectCreateRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    tag: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)
    ]
    status: Literal["active", "archived"] = "active"
    display_order: int = Field(default=0, ge=0, le=1000)


# Campos opcionais de atualização parcial do projeto, validados pelos mesmos limites da criação.
class AdminProjectUpdateRequest(BaseModel):
    title: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)
    ] = None
    tag: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)
    ] = None
    description: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)
    ] = None
    status: Literal["active", "archived"] | None = None
    display_order: int | None = Field(default=None, ge=0, le=1000)


# Dados obrigatórios de criação de publicação e configuração de sua visibilidade inicial.
# Contém title, category, summary, content,
# cover_image_url, is_published.
class AdminPublicationCreateRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)]
    category: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=400)]
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=10000)
    ]
    cover_image_url: str | None = Field(default=None, max_length=500)
    is_published: bool = True

# Aplica a validação de HTTPS à imagem de capa e retorna URL normalizada ou None.
    @field_validator("cover_image_url")
    @classmethod
    def check_cover_image_url(cls, value: str | None) -> str | None:
        return _validate_https_image_url(value)


# Campos opcionais para alterar conteúdo, imagem ou visibilidade de uma publicação existente.
# Contém title, category, summary, content,
# cover_image_url, is_published.
class AdminPublicationUpdateRequest(BaseModel):
    title: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)
    ] = None
    category: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)
    ] = None
    summary: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=5, max_length=400)
    ] = None
    content: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=10, max_length=10000)
    ] = None
    cover_image_url: str | None = Field(default=None, max_length=500)
    is_published: bool | None = None

# Aplica a validação de HTTPS à imagem de capa durante uma atualização parcial.
    @field_validator("cover_image_url")
    @classmethod
    def check_cover_image_url(cls, value: str | None) -> str | None:
        return _validate_https_image_url(value)


# Informa modos e integrações configurados sem expor chaves ou outros segredos.
@router.get("/system-status", response_model=AdminSystemStatusResponse)
async def get_system_status(request: Request) -> AdminSystemStatusResponse:
    settings: Settings = request.app.state.settings
    return AdminSystemStatusResponse(
        database_mode="persistent",
        payment_provider=settings.payment_provider,
        asaas_configured=bool(
            settings.asaas_api_key.strip() and settings.asaas_webhook_token.strip()
        ),
        pix_key_configured=bool(settings.pix_key.strip()),
        email_configured=ConfiguredEmailNotifier(settings).is_configured,
    )


# Lista mensagens recentes com os dados de contato mascarados; recebe limite e repositório,
# retorna o envelope AdminMessagesResponse.
# list_contact_messages: função assíncrona; recebe repo (Annotated[DatabaseRepository,
# Depends(get_db_repo)]), limit (Annotated[int, Query(ge=1, le=100)]); retorna
# AdminMessagesResponse.
@router.get("/messages", response_model=AdminMessagesResponse)
async def list_contact_messages(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminMessagesResponse:
    rows = await repo.list_contact_messages(limit=limit)
    logger.info("Admin audit action=list_messages count=%d", len(rows))
    return AdminMessagesResponse(
        items=[
            AdminMessageItem(
                id=row.id,
                category=row.category,
                sender_name=row.sender_name,
                sender_contact_masked=row.sender_contact_masked,
                message=row.message,
                lgpd_consent_at=row.lgpd_consent_at,
                lgpd_consent_version=row.lgpd_consent_version,
                email_notified=bool(row.email_notified),
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


# Lista doações recentes com valores e dados de identificação minimizados para o painel.
# list_donations: função assíncrona; recebe repo (Annotated[DatabaseRepository,
# Depends(get_db_repo)]), limit (Annotated[int, Query(ge=1, le=100)]); retorna
# AdminDonationsResponse.
@router.get("/donations", response_model=AdminDonationsResponse)
async def list_donations(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminDonationsResponse:
    rows = await repo.list_donations(limit=limit)
    logger.info("Admin audit action=list_donations count=%d", len(rows))
    return AdminDonationsResponse(
        items=[
            AdminDonationItem(
                id=row.id,
                amount_cents=row.amount_cents,
                currency=row.currency,
                provider=row.provider,
                status=row.status,
                donor_name=None if row.is_anonymous else row.donor_name,
                is_anonymous=bool(row.is_anonymous),
                donor_doc_masked=None if row.is_anonymous else row.donor_doc_masked,
                anonymized_at=row.anonymized_at,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


# Remove definitivamente uma mensagem de contato para atender pedidos de eliminação LGPD.
@router.delete("/messages/{message_id}", response_model=AdminDeleteResponse)
async def delete_contact_message(
    message_id: str,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDeleteResponse:
    deleted = await repo.delete_contact_message(message_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Mensagem nao encontrada.")
    logger.info("Admin audit action=delete_message id=%s", message_id)
    return AdminDeleteResponse(deleted=True, id=message_id)


# Anonimiza dados pessoais de uma doação preservando valores agregados de transparência.
@router.patch(
    "/donations/{donation_id}/anonymize",
    response_model=AdminDonationAnonymizeResponse,
)
async def anonymize_donation(
    donation_id: str,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDonationAnonymizeResponse:
    updated = await repo.anonymize_donation(donation_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    logger.info("Admin audit action=anonymize_donation id=%s", donation_id)
    return AdminDonationAnonymizeResponse(
        donation_id=updated.id,
        is_anonymous=bool(updated.is_anonymous),
        anonymized_at=updated.anonymized_at or datetime.now(UTC),
    )


# Executa expurgo de mensagens vencidas e anonimização de PII de doações expiradas.
@router.post("/lgpd/purge", response_model=AdminLgpdPurgeResponse)
async def purge_expired_lgpd_data(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminLgpdPurgeResponse:
    deleted_messages, anonymized_donations = await repo.purge_expired_pii()
    logger.info(
        "Admin audit action=lgpd_purge deleted_messages=%d anonymized_donations=%d",
        deleted_messages,
        anonymized_donations,
    )
    return AdminLgpdPurgeResponse(
        messages_deleted=deleted_messages,
        donations_anonymized=anonymized_donations,
    )


# Endpoint interno agendável (Vercel Cron) protegido por CRON_SECRET ou X-Admin-Key.
@internal_router.get(
    "/lgpd/purge",
    response_model=AdminLgpdPurgeResponse,
    dependencies=[Depends(require_cron_or_admin_key)],
)
async def scheduled_lgpd_purge(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminLgpdPurgeResponse:
    deleted_messages, anonymized_donations = await repo.purge_expired_pii()
    logger.info(
        "Scheduled audit action=lgpd_purge deleted_messages=%d anonymized_donations=%d",
        deleted_messages,
        anonymized_donations,
    )
    return AdminLgpdPurgeResponse(
        messages_deleted=deleted_messages,
        donations_anonymized=anonymized_donations,
    )


# Confirma apenas doações Pix estáticas; impede confirmação manual de pagamentos Asaas.
# confirm_static_pix_donation: função assíncrona; recebe donation_id (str), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna AdminDonationActionResponse.
@router.patch("/donations/{donation_id}/confirm", response_model=AdminDonationActionResponse)
async def confirm_static_pix_donation(
    donation_id: str,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDonationActionResponse:
    donation = await repo.get_donation(donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    if donation.provider != "static_pix":
        raise HTTPException(
            status_code=409,
            detail="Doacoes Asaas sao confirmadas exclusivamente via webhook autenticado.",
        )
    updated = await repo.update_donation_status(donation.id, "succeeded")
    final_status = updated.status if updated is not None else "succeeded"
    return AdminDonationActionResponse(donation_id=donation.id, status=final_status)


# Marca como expirada uma doação Pix estática pendente e rejeita estados incompatíveis.
# reject_static_pix_donation: função assíncrona; recebe donation_id (str), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna AdminDonationActionResponse.
@router.patch("/donations/{donation_id}/reject", response_model=AdminDonationActionResponse)
async def reject_static_pix_donation(
    donation_id: str,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDonationActionResponse:
    donation = await repo.get_donation(donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    if donation.provider != "static_pix":
        raise HTTPException(
            status_code=409,
            detail="Doacoes Asaas sao gerenciadas exclusivamente pelo Asaas.",
        )
    if donation.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="Apenas doacoes Pix pendentes podem ser rejeitadas.",
        )
    updated = await repo.update_donation_status(donation.id, "expired")
    final_status = updated.status if updated is not None else "expired"
    return AdminDonationActionResponse(donation_id=donation.id, status=final_status)


# Consulta o status remoto de uma cobrança Asaas e persiste somente estados reconciliáveis.
# sync_asaas_donation: função assíncrona; recebe donation_id (str), request (Request), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna AdminDonationActionResponse.
@router.post("/donations/{donation_id}/sync", response_model=AdminDonationActionResponse)
async def sync_asaas_donation(
    donation_id: str,
    request: Request,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDonationActionResponse:
    donation = await repo.get_donation(donation_id)
    if donation is None:
        raise HTTPException(status_code=404, detail="Doacao nao encontrada.")
    if donation.provider != "asaas" or not donation.provider_payment_id:
        raise HTTPException(
            status_code=409,
            detail="Sincronizacao Asaas disponivel apenas para doacoes Asaas.",
        )
    settings: Settings = request.app.state.settings
    try:
        gateway = get_payment_gateway(settings)
        remote_status = await run_in_threadpool(
            gateway.get_payment_status,
            donation.provider_payment_id,
        )
    except (AsaasApiError, httpx.HTTPError, ValueError) as exc:
        logger.warning("Admin Asaas sync failed (%s).", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Nao foi possivel consultar o status do pagamento no Asaas.",
        ) from exc

    current_status = donation.status
    can_transition = not (donation.status == "succeeded" and remote_status == "expired")
    if can_transition and remote_status in _SYNCABLE_STATUSES and remote_status != donation.status:
        updated = await repo.update_donation_status(donation.id, remote_status)
        if updated is not None:
            current_status = updated.status
    return AdminDonationActionResponse(donation_id=donation.id, status=current_status)


# Lista todos os projetos, incluindo arquivados, para a gestão administrativa.
# list_admin_projects: função assíncrona; recebe repo (Annotated[DatabaseRepository,
# Depends(get_db_repo)]); retorna PublicProjectsResponse.
@router.get("/projects", response_model=PublicProjectsResponse)
async def list_admin_projects(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> PublicProjectsResponse:
    rows = await repo.list_projects(only_active=False)
    return PublicProjectsResponse(items=[to_project_item(row) for row in rows])


# Cria um projeto a partir dos campos validados e devolve o modelo de resposta da API.
# create_project: função assíncrona; recebe payload (AdminProjectCreateRequest), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna ProjectItem.
@router.post("/projects", response_model=ProjectItem, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: AdminProjectCreateRequest,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> ProjectItem:
    project = await repo.create_project(
        ProjectRecord(
            title=payload.title.strip(),
            tag=payload.tag.strip(),
            description=payload.description.strip(),
            status=payload.status,
            display_order=payload.display_order,
        )
    )
    return to_project_item(project)


# Atualiza apenas os campos enviados, retorna 404 quando não existe e devolve o projeto
# resultante.
# update_project: função assíncrona; recebe project_id (str), payload (AdminProjectUpdateRequest),
# repo (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna ProjectItem.
@router.patch("/projects/{project_id}", response_model=ProjectItem)
async def update_project(
    project_id: str,
    payload: AdminProjectUpdateRequest,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> ProjectItem:
    updates = {
        k: (v.strip() if isinstance(v, str) else v)
        for k, v in payload.model_dump(exclude_unset=True).items()
    }
    project = await repo.update_project(project_id, updates)
    if project is None:
        raise HTTPException(status_code=404, detail="Projeto nao encontrado.")
    return to_project_item(project)


# Remove o projeto indicado e retorna confirmação; responde 404 se não houver registro.
# delete_project: função assíncrona; recebe project_id (str), repo (Annotated[DatabaseRepository,
# Depends(get_db_repo)]); retorna AdminDeleteResponse.
@router.delete("/projects/{project_id}", response_model=AdminDeleteResponse)
async def delete_project(
    project_id: str,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDeleteResponse:
    deleted = await repo.delete_project(project_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Projeto nao encontrado.")
    return AdminDeleteResponse(deleted=True, id=project_id)


# Lista publicações publicadas e não publicadas para a gestão administrativa.
# list_admin_publications: função assíncrona; recebe repo (Annotated[DatabaseRepository,
# Depends(get_db_repo)]); retorna PublicPublicationsResponse.
@router.get("/publications", response_model=PublicPublicationsResponse)
async def list_admin_publications(
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> PublicPublicationsResponse:
    rows = await repo.list_publications(only_published=False)
    return PublicPublicationsResponse(items=[to_publication_item(row) for row in rows])


# Cria uma publicação e define a data de publicação somente quando ela começa visível.
# create_publication: função assíncrona; recebe payload (AdminPublicationCreateRequest), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna PublicationItem.
@router.post("/publications", response_model=PublicationItem, status_code=status.HTTP_201_CREATED)
async def create_publication(
    payload: AdminPublicationCreateRequest,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> PublicationItem:
    publication = await repo.create_publication(
        PublicationRecord(
            title=payload.title.strip(),
            category=payload.category.strip(),
            summary=payload.summary.strip(),
            content=payload.content.strip(),
            cover_image_url=payload.cover_image_url,
            is_published=payload.is_published,
            published_at=datetime.now(UTC) if payload.is_published else None,
        )
    )
    return to_publication_item(publication)


# Atualiza os campos enviados e retorna a publicação resultante ou 404 quando não encontrada.
# update_publication: função assíncrona; recebe publication_id (str), payload
# (AdminPublicationUpdateRequest), repo (Annotated[DatabaseRepository, Depends(get_db_repo)]);
# retorna PublicationItem.
@router.patch("/publications/{publication_id}", response_model=PublicationItem)
async def update_publication(
    publication_id: str,
    payload: AdminPublicationUpdateRequest,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> PublicationItem:
    updates = {
        k: (v.strip() if isinstance(v, str) else v)
        for k, v in payload.model_dump(exclude_unset=True).items()
    }
    publication = await repo.update_publication(publication_id, updates)
    if publication is None:
        raise HTTPException(status_code=404, detail="Publicacao nao encontrada.")
    return to_publication_item(publication)


# Remove a publicação indicada e retorna confirmação ou 404 quando não encontrada.
# delete_publication: função assíncrona; recebe publication_id (str), repo
# (Annotated[DatabaseRepository, Depends(get_db_repo)]); retorna AdminDeleteResponse.
@router.delete("/publications/{publication_id}", response_model=AdminDeleteResponse)
async def delete_publication(
    publication_id: str,
    repo: Annotated[DatabaseRepository, Depends(get_db_repo)],
) -> AdminDeleteResponse:
    deleted = await repo.delete_publication(publication_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Publicacao nao encontrada.")
    return AdminDeleteResponse(deleted=True, id=publication_id)
