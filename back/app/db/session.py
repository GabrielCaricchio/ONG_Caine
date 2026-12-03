from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Request
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.db.models import Base, Project, SystemState

_INITIAL_PROJECTS: tuple[dict[str, Any], ...] = (
    {
        "title": "Acolhimento às famílias e cuidadores",
        "tag": "Escuta e orientação",
        "description": (
            "Rodas de conversa, encaminhamento solidário e apoio contínuo a mães, pais e "
            "cuidadores de pessoas com deficiência e TEA."
        ),
        "status": "active",
        "display_order": 1,
    },
    {
        "title": "Desenvolvimento e autonomia",
        "tag": "Atividades inclusivas",
        "description": (
            "Ações educativas e oficinas pensadas para estimular habilidades sociais, expressão "
            "e convivência segura no próprio tempo."
        ),
        "status": "active",
        "display_order": 2,
    },
    {
        "title": "Rede solidária de alimentos",
        "tag": "Segurança alimentar",
        "description": (
            "Arrecadação e distribuição de cestas básicas e itens essenciais para famílias "
            "acompanhadas pela ONG."
        ),
        "status": "active",
        "display_order": 3,
    },
)


def _ensure_contact_email_notified_column(sync_conn: Any) -> None:
    inspector = inspect(sync_conn)
    columns = {col["name"] for col in inspector.get_columns("contact_messages")}
    if "email_notified" not in columns:
        sync_conn.execute(
            text(
                "ALTER TABLE contact_messages "
                "ADD COLUMN email_notified BOOLEAN NOT NULL DEFAULT FALSE"
            )
        )


class DatabaseManager:
    """Async SQLAlchemy engine and session factory bound to app state."""

    def __init__(self, database_url: str) -> None:
        engine_kwargs: dict[str, Any] = {"future": True}
        if os.getenv("VERCEL") == "1" and database_url.startswith("postgresql+asyncpg://"):
            engine_kwargs["poolclass"] = NullPool
        self.engine: AsyncEngine = create_async_engine(database_url, **engine_kwargs)
        self.session_factory = async_sessionmaker(
            self.engine, expire_on_commit=False, class_=AsyncSession
        )
        self._schema_ready = False
        self._lock = asyncio.Lock()

    async def ensure_schema(self) -> None:
        if self._schema_ready:
            return
        async with self._lock:
            if self._schema_ready:
                return
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
                await conn.run_sync(_ensure_contact_email_notified_column)
            await self._seed_initial_projects()
            self._schema_ready = True

    async def _seed_initial_projects(self) -> None:
        async with self.session_factory() as session:
            already_seeded = await session.get(SystemState, "projects_seeded")
            if already_seeded is not None:
                return
            for item in _INITIAL_PROJECTS:
                session.add(Project(**item))
            session.add(SystemState(key="projects_seeded", value="1"))
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()

    async def dispose(self) -> None:
        await self.engine.dispose()


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    db: DatabaseManager = request.app.state.db
    await db.ensure_schema()
    async with db.session_factory() as session:
        yield session
