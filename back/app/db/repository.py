# Responsabilidade da pasta: define modelos, contratos de persistência e implementação do repositório.
# Responsabilidade deste arquivo: implementa a parte correspondente de repository.
from __future__ import annotations

import asyncio
from typing import Any, Protocol

from fastapi import Request
from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter
from google.oauth2 import service_account

from app.core.config import Settings
from app.db.models import (
    COLLECTION_CONTACT_MESSAGES,
    COLLECTION_DONATIONS,
    COLLECTION_PROJECTS,
    COLLECTION_PUBLICATIONS,
    COLLECTION_SYSTEM_STATE,
    COLLECTION_WEBHOOK_EVENTS,
    INITIAL_PROJECTS,
    ContactMessageRecord,
    DonationRecord,
    ProjectRecord,
    PublicationRecord,
    WebhookEventRecord,
    utcnow,
)


# DatabaseRepository: organiza dados e comportamentos relacionados.
class DatabaseRepository(Protocol):
    """Persistence contract implemented by Cloud Firestore and test repositories."""

# ensure_ready: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna None.
    async def ensure_ready(self) -> None: ...

# close: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna None.
    async def close(self) -> None: ...

# get_donation: recebe self: valor não anotado, donation_id: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def get_donation(self, donation_id: str) -> DonationRecord | None: ...

# get_donation_by_idempotency_key: recebe self: valor não anotado, idempotency_key: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def get_donation_by_idempotency_key(
        self, idempotency_key: str
    ) -> DonationRecord | None: ...

# get_donation_by_provider_payment_id: recebe self: valor não anotado, provider_payment_id: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def get_donation_by_provider_payment_id(
        self, provider_payment_id: str
    ) -> DonationRecord | None: ...

# create_donation: recebe self: valor não anotado, record: DonationRecord; executa a responsabilidade descrita pelo nome e retorna DonationRecord.
    async def create_donation(self, record: DonationRecord) -> DonationRecord: ...

# update_donation_status: recebe self: valor não anotado, donation_id: str, new_status: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def update_donation_status(
        self, donation_id: str, new_status: str
    ) -> DonationRecord | None: ...

# list_donations: recebe self: valor não anotado, limit: int; executa a responsabilidade descrita pelo nome e retorna list[DonationRecord].
    async def list_donations(self, limit: int = 50) -> list[DonationRecord]: ...

# get_transparency_summary: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna tuple[int, int].
    async def get_transparency_summary(self) -> tuple[int, int]: ...

# record_webhook_event_if_new: recebe self: valor não anotado, event_id: str, event_type: str; executa a responsabilidade descrita pelo nome e retorna bool.
    async def record_webhook_event_if_new(self, event_id: str, event_type: str) -> bool: ...

# create_contact_message: recebe self: valor não anotado, record: ContactMessageRecord; executa a responsabilidade descrita pelo nome e retorna ContactMessageRecord.
    async def create_contact_message(
        self, record: ContactMessageRecord
    ) -> ContactMessageRecord: ...

# list_contact_messages: recebe self: valor não anotado, limit: int; executa a responsabilidade descrita pelo nome e retorna list[ContactMessageRecord].
    async def list_contact_messages(self, limit: int = 50) -> list[ContactMessageRecord]: ...

# list_projects: recebe self: valor não anotado, only_active: bool; executa a responsabilidade descrita pelo nome e retorna list[ProjectRecord].
    async def list_projects(self, *, only_active: bool) -> list[ProjectRecord]: ...

# get_project: recebe self: valor não anotado, project_id: str; executa a responsabilidade descrita pelo nome e retorna ProjectRecord | None.
    async def get_project(self, project_id: str) -> ProjectRecord | None: ...

# create_project: recebe self: valor não anotado, record: ProjectRecord; executa a responsabilidade descrita pelo nome e retorna ProjectRecord.
    async def create_project(self, record: ProjectRecord) -> ProjectRecord: ...

# update_project: recebe self: valor não anotado, project_id: str, updates: dict[str, Any]; executa a responsabilidade descrita pelo nome e retorna ProjectRecord | None.
    async def update_project(
        self, project_id: str, updates: dict[str, Any]
    ) -> ProjectRecord | None: ...

# delete_project: recebe self: valor não anotado, project_id: str; executa a responsabilidade descrita pelo nome e retorna bool.
    async def delete_project(self, project_id: str) -> bool: ...

# list_publications: recebe self: valor não anotado, only_published: bool; executa a responsabilidade descrita pelo nome e retorna list[PublicationRecord].
    async def list_publications(self, *, only_published: bool) -> list[PublicationRecord]: ...

# get_publication: recebe self: valor não anotado, publication_id: str; executa a responsabilidade descrita pelo nome e retorna PublicationRecord | None.
    async def get_publication(self, publication_id: str) -> PublicationRecord | None: ...

# create_publication: recebe self: valor não anotado, record: PublicationRecord; executa a responsabilidade descrita pelo nome e retorna PublicationRecord.
    async def create_publication(self, record: PublicationRecord) -> PublicationRecord: ...

# update_publication: recebe self: valor não anotado, publication_id: str, updates: dict[str, Any]; executa a responsabilidade descrita pelo nome e retorna PublicationRecord | None.
    async def update_publication(
        self, publication_id: str, updates: dict[str, Any]
    ) -> PublicationRecord | None: ...

# delete_publication: recebe self: valor não anotado, publication_id: str; executa a responsabilidade descrita pelo nome e retorna bool.
    async def delete_publication(self, publication_id: str) -> bool: ...


# FirestoreRepository: organiza dados e comportamentos relacionados.
class FirestoreRepository:
    """Async Cloud Firestore repository bound to FastAPI app state."""

# __init__: recebe self: valor não anotado, settings: Settings; executa a responsabilidade descrita pelo nome e retorna None.
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: firestore.AsyncClient | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None
        self._seeded = False
        self._lock = asyncio.Lock()

# _build_client: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna firestore.AsyncClient.
    def _build_client(self) -> firestore.AsyncClient:
        sa_info = self._settings.parse_service_account_info()
        project_id = (
            self._settings.firebase_project_id.strip()
            or (str(sa_info["project_id"]) if sa_info else "")
        )
        database_id = self._settings.firebase_database_id.strip() or "(default)"

        if sa_info is not None:
            creds = service_account.Credentials.from_service_account_info(sa_info)  # type: ignore[no-untyped-call]
            return firestore.AsyncClient(
                project=project_id,
                database=database_id,
                credentials=creds,
            )

        if (
            self._settings.has_google_application_credentials_file
            or self._settings.has_firestore_emulator
        ):
            return firestore.AsyncClient(
                project=project_id or None,
                database=database_id,
            )

        raise RuntimeError(
            "Configuracao Firebase Firestore ausente: defina FIREBASE_PROJECT_ID e "
            "FIREBASE_SERVICE_ACCOUNT_JSON (ou FIRESTORE_EMULATOR_HOST)."
        )

# _get_client: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna firestore.AsyncClient.
    def _get_client(self) -> firestore.AsyncClient:
        current_loop = asyncio.get_running_loop()
        if self._client is None or self._client_loop is not current_loop:
            if self._client is not None:
                self._client.close()  # type: ignore[no-untyped-call]
            self._client = self._build_client()
            self._client_loop = current_loop
        return self._client

# ensure_ready: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna None.
    async def ensure_ready(self) -> None:
        if self._seeded:
            return
        async with self._lock:
            if self._seeded:
                return
            client = self._get_client()
            marker_ref = client.collection(COLLECTION_SYSTEM_STATE).document("projects_seeded")
            marker_snap = await marker_ref.get()
            if marker_snap.exists:
                self._seeded = True
                return

            batch = client.batch()
            batch.create(marker_ref, {"value": "1", "seeded_at": utcnow()})
            for item in INITIAL_PROJECTS:
                proj = ProjectRecord(
                    title=str(item["title"]),
                    tag=str(item["tag"]),
                    description=str(item["description"]),
                    status=str(item["status"]),
                    display_order=int(item["display_order"]),
                )
                batch.set(client.collection(COLLECTION_PROJECTS).document(proj.id), proj.to_dict())
            try:
                await batch.commit()
            except AlreadyExists:
                pass
            self._seeded = True

# close: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna None.
    async def close(self) -> None:
        if self._client is not None:
            self._client.close()  # type: ignore[no-untyped-call]
            self._client = None
            self._client_loop = None

# get_donation: recebe self: valor não anotado, donation_id: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def get_donation(self, donation_id: str) -> DonationRecord | None:
        snap = await self._get_client().collection(COLLECTION_DONATIONS).document(donation_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        return DonationRecord.from_dict(snap.id, data)

# get_donation_by_idempotency_key: recebe self: valor não anotado, idempotency_key: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def get_donation_by_idempotency_key(
        self, idempotency_key: str
    ) -> DonationRecord | None:
        query = (
            self._get_client()
            .collection(COLLECTION_DONATIONS)
            .where(filter=FieldFilter("idempotency_key", "==", idempotency_key))
            .limit(1)
        )
        docs = [doc async for doc in query.stream()]
        if not docs:
            return None
        return DonationRecord.from_dict(docs[0].id, docs[0].to_dict() or {})

# get_donation_by_provider_payment_id: recebe self: valor não anotado, provider_payment_id: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def get_donation_by_provider_payment_id(
        self, provider_payment_id: str
    ) -> DonationRecord | None:
        query = (
            self._get_client()
            .collection(COLLECTION_DONATIONS)
            .where(filter=FieldFilter("provider_payment_id", "==", provider_payment_id))
            .limit(1)
        )
        docs = [doc async for doc in query.stream()]
        if not docs:
            return None
        return DonationRecord.from_dict(docs[0].id, docs[0].to_dict() or {})

# create_donation: recebe self: valor não anotado, record: DonationRecord; executa a responsabilidade descrita pelo nome e retorna DonationRecord.
    async def create_donation(self, record: DonationRecord) -> DonationRecord:
        await (
            self._get_client()
            .collection(COLLECTION_DONATIONS)
            .document(record.id)
            .set(record.to_dict())
        )
        return record

# update_donation_status: recebe self: valor não anotado, donation_id: str, new_status: str; executa a responsabilidade descrita pelo nome e retorna DonationRecord | None.
    async def update_donation_status(
        self, donation_id: str, new_status: str
    ) -> DonationRecord | None:
        doc_ref = self._get_client().collection(COLLECTION_DONATIONS).document(donation_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return None
        now = utcnow()
        await doc_ref.update({"status": new_status, "updated_at": now})
        updated = DonationRecord.from_dict(snap.id, snap.to_dict() or {})
        updated.status = new_status
        updated.updated_at = now
        return updated

# list_donations: recebe self: valor não anotado, limit: int; executa a responsabilidade descrita pelo nome e retorna list[DonationRecord].
    async def list_donations(self, limit: int = 50) -> list[DonationRecord]:
        query = (
            self._get_client()
            .collection(COLLECTION_DONATIONS)
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        return [
            DonationRecord.from_dict(doc.id, doc.to_dict() or {}) async for doc in query.stream()
        ]

# get_transparency_summary: recebe self: valor não anotado; executa a responsabilidade descrita pelo nome e retorna tuple[int, int].
    async def get_transparency_summary(self) -> tuple[int, int]:
        filtered_query: Any = self._get_client().collection(COLLECTION_DONATIONS).where(
            filter=FieldFilter("status", "==", "succeeded")
        )
        agg_query: Any = filtered_query.count(alias="total_count").sum(
            "amount_cents", alias="total_cents"
        )
        rows = await agg_query.get()
        if not rows or not rows[0]:
            return (0, 0)
        values = {entry.alias: int(entry.value or 0) for entry in rows[0]}
        return (values.get("total_count", 0), values.get("total_cents", 0))

# record_webhook_event_if_new: recebe self: valor não anotado, event_id: str, event_type: str; executa a responsabilidade descrita pelo nome e retorna bool.
    async def record_webhook_event_if_new(self, event_id: str, event_type: str) -> bool:
        event = WebhookEventRecord(event_id=event_id, event_type=event_type)
        doc_ref = self._get_client().collection(COLLECTION_WEBHOOK_EVENTS).document(event_id)
        try:
            await doc_ref.create(event.to_dict())
        except AlreadyExists:
            return False
        return True

# create_contact_message: recebe self: valor não anotado, record: ContactMessageRecord; executa a responsabilidade descrita pelo nome e retorna ContactMessageRecord.
    async def create_contact_message(
        self, record: ContactMessageRecord
    ) -> ContactMessageRecord:
        await (
            self._get_client()
            .collection(COLLECTION_CONTACT_MESSAGES)
            .document(record.id)
            .set(record.to_dict())
        )
        return record

# list_contact_messages: recebe self: valor não anotado, limit: int; executa a responsabilidade descrita pelo nome e retorna list[ContactMessageRecord].
    async def list_contact_messages(self, limit: int = 50) -> list[ContactMessageRecord]:
        query = (
            self._get_client()
            .collection(COLLECTION_CONTACT_MESSAGES)
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
        )
        return [
            ContactMessageRecord.from_dict(doc.id, doc.to_dict() or {})
            async for doc in query.stream()
        ]

# list_projects: recebe self: valor não anotado, only_active: bool; executa a responsabilidade descrita pelo nome e retorna list[ProjectRecord].
    async def list_projects(self, *, only_active: bool) -> list[ProjectRecord]:
        base = self._get_client().collection(COLLECTION_PROJECTS)
        query: Any = (
            base.where(filter=FieldFilter("status", "==", "active")) if only_active else base
        )
        query = query.order_by("display_order", direction=firestore.Query.ASCENDING).order_by(
            "created_at", direction=firestore.Query.ASCENDING
        )
        return [
            ProjectRecord.from_dict(doc.id, doc.to_dict() or {}) async for doc in query.stream()
        ]

# get_project: recebe self: valor não anotado, project_id: str; executa a responsabilidade descrita pelo nome e retorna ProjectRecord | None.
    async def get_project(self, project_id: str) -> ProjectRecord | None:
        snap = await self._get_client().collection(COLLECTION_PROJECTS).document(project_id).get()
        if not snap.exists:
            return None
        return ProjectRecord.from_dict(snap.id, snap.to_dict() or {})

# create_project: recebe self: valor não anotado, record: ProjectRecord; executa a responsabilidade descrita pelo nome e retorna ProjectRecord.
    async def create_project(self, record: ProjectRecord) -> ProjectRecord:
        await (
            self._get_client()
            .collection(COLLECTION_PROJECTS)
            .document(record.id)
            .set(record.to_dict())
        )
        return record

# update_project: recebe self: valor não anotado, project_id: str, updates: dict[str, Any]; executa a responsabilidade descrita pelo nome e retorna ProjectRecord | None.
    async def update_project(
        self, project_id: str, updates: dict[str, Any]
    ) -> ProjectRecord | None:
        doc_ref = self._get_client().collection(COLLECTION_PROJECTS).document(project_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return None
        payload = {**updates, "updated_at": utcnow()}
        await doc_ref.update(payload)
        merged = {**(snap.to_dict() or {}), **payload}
        return ProjectRecord.from_dict(snap.id, merged)

# delete_project: recebe self: valor não anotado, project_id: str; executa a responsabilidade descrita pelo nome e retorna bool.
    async def delete_project(self, project_id: str) -> bool:
        doc_ref = self._get_client().collection(COLLECTION_PROJECTS).document(project_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return False
        await doc_ref.delete()
        return True

# list_publications: recebe self: valor não anotado, only_published: bool; executa a responsabilidade descrita pelo nome e retorna list[PublicationRecord].
    async def list_publications(self, *, only_published: bool) -> list[PublicationRecord]:
        base = self._get_client().collection(COLLECTION_PUBLICATIONS)
        if only_published:
            query: Any = (
                base.where(filter=FieldFilter("is_published", "==", True))
                .order_by("published_at", direction=firestore.Query.DESCENDING)
                .order_by("created_at", direction=firestore.Query.DESCENDING)
            )
        else:
            query = base.order_by("created_at", direction=firestore.Query.DESCENDING)
        return [
            PublicationRecord.from_dict(doc.id, doc.to_dict() or {})
            async for doc in query.stream()
        ]

# get_publication: recebe self: valor não anotado, publication_id: str; executa a responsabilidade descrita pelo nome e retorna PublicationRecord | None.
    async def get_publication(self, publication_id: str) -> PublicationRecord | None:
        snap = (
            await self._get_client()
            .collection(COLLECTION_PUBLICATIONS)
            .document(publication_id)
            .get()
        )
        if not snap.exists:
            return None
        return PublicationRecord.from_dict(snap.id, snap.to_dict() or {})

# create_publication: recebe self: valor não anotado, record: PublicationRecord; executa a responsabilidade descrita pelo nome e retorna PublicationRecord.
    async def create_publication(self, record: PublicationRecord) -> PublicationRecord:
        await (
            self._get_client()
            .collection(COLLECTION_PUBLICATIONS)
            .document(record.id)
            .set(record.to_dict())
        )
        return record

# update_publication: recebe self: valor não anotado, publication_id: str, updates: dict[str, Any]; executa a responsabilidade descrita pelo nome e retorna PublicationRecord | None.
    async def update_publication(
        self, publication_id: str, updates: dict[str, Any]
    ) -> PublicationRecord | None:
        doc_ref = self._get_client().collection(COLLECTION_PUBLICATIONS).document(publication_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return None
        current = snap.to_dict() or {}
        now = utcnow()
        payload = {**updates, "updated_at": now}
        if payload.get("is_published") is True and current.get("published_at") is None:
            payload.setdefault("published_at", now)
        await doc_ref.update(payload)
        merged = {**current, **payload}
        return PublicationRecord.from_dict(snap.id, merged)

# delete_publication: recebe self: valor não anotado, publication_id: str; executa a responsabilidade descrita pelo nome e retorna bool.
    async def delete_publication(self, publication_id: str) -> bool:
        doc_ref = self._get_client().collection(COLLECTION_PUBLICATIONS).document(publication_id)
        snap = await doc_ref.get()
        if not snap.exists:
            return False
        await doc_ref.delete()
        return True


# get_db_repo: recebe request: Request; executa a responsabilidade descrita pelo nome e retorna DatabaseRepository.
async def get_db_repo(request: Request) -> DatabaseRepository:
    repo: DatabaseRepository = request.app.state.db
    await repo.ensure_ready()
    return repo
