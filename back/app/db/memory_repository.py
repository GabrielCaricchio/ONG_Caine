# Responsabilidade da pasta: define modelos, contratos de persistência e implementação do
# repositório.
# Responsabilidade: implementa em memória o contrato de persistência para testes.
from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from app.db.models import (
    INITIAL_PROJECTS,
    ContactMessageRecord,
    DonationRecord,
    ProjectRecord,
    PublicationRecord,
    WebhookEventRecord,
    utcnow,
)


# Repositório isolado em memória que imita as operações persistentes sem depender do Firestore.
class InMemoryRepository:
    """In-memory DatabaseRepository used strictly in automated tests (APP_ENV=test)."""

# Inicializa coleções vazias e marcador de carga inicial dos projetos de exemplo.
    def __init__(self) -> None:
        self._donations: dict[str, DonationRecord] = {}
        self._webhook_events: dict[str, WebhookEventRecord] = {}
        self._contact_messages: dict[str, ContactMessageRecord] = {}
        self._projects: dict[str, ProjectRecord] = {}
        self._publications: dict[str, PublicationRecord] = {}
        self._system_state: dict[str, str] = {}
        self._seeded = False

# Garante que os projetos iniciais sejam inseridos uma única vez antes do uso do repositório.
    async def ensure_ready(self) -> None:
        if self._seeded:
            return
        if "projects_seeded" not in self._system_state:
            for item in INITIAL_PROJECTS:
                proj = ProjectRecord(
                    title=str(item["title"]),
                    tag=str(item["tag"]),
                    description=str(item["description"]),
                    status=str(item["status"]),
                    display_order=int(item["display_order"]),
                )
                self._projects[proj.id] = proj
            self._system_state["projects_seeded"] = "1"
        self._seeded = True

# Mantém compatibilidade com o contrato assíncrono; armazenamento em memória não exige fechamento.
    async def close(self) -> None:
        return None

# Busca doação pelo ID e retorna uma cópia isolada para evitar mutações externas do armazenamento.
# get_donation: função assíncrona; recebe a própria instância (`self`), donation_id (str); retorna
# DonationRecord | None.
    async def get_donation(self, donation_id: str) -> DonationRecord | None:
        item = self._donations.get(donation_id)
        return deepcopy(item) if item is not None else None

# Localiza uma cobrança previamente criada pela chave idempotente para impedir duplicação.
# get_donation_by_idempotency_key: função assíncrona; recebe a própria instância (`self`),
# idempotency_key
# (str); retorna DonationRecord | None.
    async def get_donation_by_idempotency_key(
        self, idempotency_key: str
    ) -> DonationRecord | None:
        for item in self._donations.values():
            if item.idempotency_key == idempotency_key:
                return deepcopy(item)
        return None

# Relaciona o identificador remoto do pagamento à doação salva, ou retorna None se não houver.
# get_donation_by_provider_payment_id: função assíncrona; recebe a própria instância (`self`),
# provider_payment_id (str); retorna DonationRecord | None.
    async def get_donation_by_provider_payment_id(
        self, provider_payment_id: str
    ) -> DonationRecord | None:
        for item in self._donations.values():
            if item.provider_payment_id == provider_payment_id:
                return deepcopy(item)
        return None

# Armazena uma cópia da nova doação e devolve outra cópia para separar estado interno/externo.
# create_donation: função assíncrona; recebe a própria instância (`self`), record
# (DonationRecord); retorna
# DonationRecord.
    async def create_donation(self, record: DonationRecord) -> DonationRecord:
        stored = deepcopy(record)
        self._donations[stored.id] = stored
        return deepcopy(stored)

# Atualiza status e data de alteração da doação; não altera nada e retorna None se não encontrada.
# update_donation_status: função assíncrona; recebe a própria instância (`self`), donation_id
# (str),
# new_status (str); retorna DonationRecord | None.
    async def update_donation_status(
        self, donation_id: str, new_status: str
    ) -> DonationRecord | None:
        item = self._donations.get(donation_id)
        if item is None:
            return None
        item.status = new_status
        item.updated_at = utcnow()
        return deepcopy(item)

# Lista as doações mais recentes primeiro e limita a quantidade de registros retornados.
# list_donations: função assíncrona; recebe a própria instância (`self`), limit (int); retorna
# list[DonationRecord].
    async def list_donations(self, limit: int = 50) -> list[DonationRecord]:
        items = sorted(self._donations.values(), key=lambda x: x.created_at, reverse=True)
        return [deepcopy(item) for item in items[:limit]]

# Soma quantidade e valor em centavos apenas de doações confirmadas para a página de
# transparência.
    async def get_transparency_summary(self) -> tuple[int, int]:
        confirmed = [d for d in self._donations.values() if d.status == "succeeded"]
        return (len(confirmed), sum(d.amount_cents for d in confirmed))

# Verifica em memória se o evento de webhook já foi processado anteriormente.
    async def has_webhook_event(self, event_id: str) -> bool:
        return event_id in self._webhook_events

# Registra evento somente se inédito e retorna False para repetição, garantindo idempotência.
# record_webhook_event_if_new: função assíncrona; recebe a própria instância (`self`), event_id
# (str),
# event_type (str); retorna bool.
    async def record_webhook_event_if_new(self, event_id: str, event_type: str) -> bool:
        if event_id in self._webhook_events:
            return False
        self._webhook_events[event_id] = WebhookEventRecord(
            event_id=event_id,
            event_type=event_type,
        )
        return True

# Armazena a mensagem de contato minimizada e devolve uma cópia do registro persistido.
# create_contact_message: função assíncrona; recebe a própria instância (`self`), record
# (ContactMessageRecord); retorna ContactMessageRecord.
    async def create_contact_message(
        self, record: ContactMessageRecord
    ) -> ContactMessageRecord:
        stored = deepcopy(record)
        self._contact_messages[stored.id] = stored
        return deepcopy(stored)

# Lista mensagens mais recentes primeiro respeitando o limite solicitado pelo painel.
# list_contact_messages: função assíncrona; recebe a própria instância (`self`), limit (int);
# retorna
# list[ContactMessageRecord].
    async def list_contact_messages(self, limit: int = 50) -> list[ContactMessageRecord]:
        items = sorted(self._contact_messages.values(), key=lambda x: x.created_at, reverse=True)
        return [deepcopy(item) for item in items[:limit]]

# Exclui mensagem de contato pelo ID e informa se o registro existia em memória.
    async def delete_contact_message(self, message_id: str) -> bool:
        return self._contact_messages.pop(message_id, None) is not None

# Anonimiza campos pessoais de uma doação preservando valores agregados de transparência.
    async def anonymize_donation(self, donation_id: str) -> DonationRecord | None:
        item = self._donations.get(donation_id)
        if item is None:
            return None
        now = utcnow()
        item.donor_name = None
        item.donor_doc_hash = None
        item.donor_doc_masked = None
        item.donor_email_hash = None
        item.is_anonymous = True
        item.anonymized_at = now
        item.retention_expires_at = None
        item.updated_at = now
        return deepcopy(item)

# Remove mensagens expiradas e anonimiza PII de doações cujo prazo de retenção venceu.
    async def purge_expired_pii(self, *, now: datetime | None = None) -> tuple[int, int]:
        cutoff = now or utcnow()
        expired_msg_ids = [
            msg_id
            for msg_id, msg in self._contact_messages.items()
            if msg.retention_expires_at is not None and msg.retention_expires_at <= cutoff
        ]
        for msg_id in expired_msg_ids:
            self._contact_messages.pop(msg_id, None)

        anonymized_count = 0
        for donation in self._donations.values():
            if donation.retention_expires_at is None or donation.retention_expires_at > cutoff:
                continue
            has_pii = any(
                val is not None
                for val in (
                    donation.donor_name,
                    donation.donor_doc_hash,
                    donation.donor_doc_masked,
                    donation.donor_email_hash,
                )
            )
            if not has_pii and donation.anonymized_at is not None:
                continue
            donation.donor_name = None
            donation.donor_doc_hash = None
            donation.donor_doc_masked = None
            donation.donor_email_hash = None
            donation.is_anonymous = True
            donation.anonymized_at = cutoff
            donation.retention_expires_at = None
            donation.updated_at = cutoff
            anonymized_count += 1

        return (len(expired_msg_ids), anonymized_count)

# Lista projetos ordenados e, quando solicitado, exclui os que estão arquivados.
    async def list_projects(self, *, only_active: bool) -> list[ProjectRecord]:
        await self.ensure_ready()
        items = [
            p for p in self._projects.values() if (not only_active or p.status == "active")
        ]
        items.sort(key=lambda p: (p.display_order, p.created_at))
        return [deepcopy(p) for p in items]

# Busca projeto por ID e devolve uma cópia para isolar alterações feitas pelo chamador.
# get_project: função assíncrona; recebe a própria instância (`self`), project_id (str); retorna
# ProjectRecord | None.
    async def get_project(self, project_id: str) -> ProjectRecord | None:
        item = self._projects.get(project_id)
        return deepcopy(item) if item is not None else None

# Armazena uma cópia do projeto criado e devolve o registro sem expor o objeto interno.
# create_project: função assíncrona; recebe a própria instância (`self`), record
# (ProjectRecord); retorna
# ProjectRecord.
    async def create_project(self, record: ProjectRecord) -> ProjectRecord:
        stored = deepcopy(record)
        self._projects[stored.id] = stored
        return deepcopy(stored)

# Aplica campos parciais ao projeto, atualiza timestamp e retorna None quando o ID não existe.
# update_project: função assíncrona; recebe a própria instância (`self`), project_id (str),
# updates
# (dict[str, Any]); retorna ProjectRecord | None.
    async def update_project(
        self, project_id: str, updates: dict[str, Any]
    ) -> ProjectRecord | None:
        item = self._projects.get(project_id)
        if item is None:
            return None
        for key, value in updates.items():
            setattr(item, key, value)
        item.updated_at = utcnow()
        return deepcopy(item)

# Remove projeto pelo ID e indica se havia um registro para remover.
    async def delete_project(self, project_id: str) -> bool:
        return self._projects.pop(project_id, None) is not None

# Lista publicações visíveis ou todas para o painel e ordena por data de publicação/criação.
# list_publications: função assíncrona; recebe a própria instância (`self`); retorna
# list[PublicationRecord].
    async def list_publications(self, *, only_published: bool) -> list[PublicationRecord]:
        items = [
            p
            for p in self._publications.values()
            if (not only_published or p.is_published is True)
        ]
        if only_published:
            epoch = datetime.min.replace(tzinfo=UTC)
            items.sort(
                key=lambda p: (p.published_at or epoch, p.created_at),
                reverse=True,
            )
        else:
            items.sort(key=lambda p: p.created_at, reverse=True)
        return [deepcopy(p) for p in items]

# Busca publicação pelo ID e devolve cópia isolada ou None quando ausente.
# get_publication: função assíncrona; recebe a própria instância (`self`), publication_id (str);
# retorna
# PublicationRecord | None.
    async def get_publication(self, publication_id: str) -> PublicationRecord | None:
        item = self._publications.get(publication_id)
        return deepcopy(item) if item is not None else None

# Persiste uma cópia da publicação criada e retorna o registro independente do estado interno.
# create_publication: função assíncrona; recebe a própria instância (`self`), record
# (PublicationRecord);
# retorna PublicationRecord.
    async def create_publication(self, record: PublicationRecord) -> PublicationRecord:
        stored = deepcopy(record)
        self._publications[stored.id] = stored
        return deepcopy(stored)

# Atualiza campos editoriais e datas de publicação, retornando None se a publicação não existir.
# update_publication: função assíncrona; recebe a própria instância (`self`), publication_id
# (str), updates
# (dict[str, Any]); retorna PublicationRecord | None.
    async def update_publication(
        self, publication_id: str, updates: dict[str, Any]
    ) -> PublicationRecord | None:
        item = self._publications.get(publication_id)
        if item is None:
            return None
        for key, value in updates.items():
            setattr(item, key, value)
        now = utcnow()
        if updates.get("is_published") is True and item.published_at is None:
            item.published_at = now
        item.updated_at = now
        return deepcopy(item)

# Remove publicação pelo ID e informa se encontrou um registro para excluir.
# delete_publication: função assíncrona; recebe a própria instância (`self`), publication_id
# (str); retorna
# bool.
    async def delete_publication(self, publication_id: str) -> bool:
        return self._publications.pop(publication_id, None) is not None
