from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import asc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Project
from app.db.session import get_db_session

router = APIRouter(prefix="/projects", tags=["projects"])


class ProjectItem(BaseModel):
    id: str
    title: str
    tag: str
    description: str
    status: str
    display_order: int
    created_at: datetime
    updated_at: datetime


class PublicProjectsResponse(BaseModel):
    items: list[ProjectItem]


def to_project_item(row: Project) -> ProjectItem:
    return ProjectItem(
        id=row.id,
        title=row.title,
        tag=row.tag,
        description=row.description,
        status=row.status,
        display_order=row.display_order,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=PublicProjectsResponse)
async def list_public_projects(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PublicProjectsResponse:
    rows = (
        await session.scalars(
            select(Project)
            .where(Project.status == "active")
            .order_by(asc(Project.display_order), asc(Project.created_at))
        )
    ).all()
    return PublicProjectsResponse(items=[to_project_item(row) for row in rows])
