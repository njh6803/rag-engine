"""반영 대기 표시(`search_copy_marks`)를 읽고 지우는 시험 도우미(qdrant-search 10)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True, slots=True)
class Mark:
    """표시 한 줄."""

    document_id: UUID
    index_version_id: UUID
    number: int
    left_by_filling: bool
    left_by_chunk_change: bool
    first_marked_at: datetime
    failure_code: str | None
    failed_at: datetime | None


async def all_marks(engine: AsyncEngine) -> list[Mark]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT document_id, index_version_id, number, left_by_filling,"
                " left_by_chunk_change, first_marked_at, failure_code, failed_at"
                " FROM search_copy_marks ORDER BY document_id, index_version_id"
            )
        )
        return [Mark(*row) for row in rows]


async def marked(engine: AsyncEngine) -> set[tuple[UUID, UUID]]:
    """표시가 남은 (문서, 버전)."""
    return {(mark.document_id, mark.index_version_id) for mark in await all_marks(engine)}


async def marks_on_retired(engine: AsyncEngine) -> set[tuple[UUID, UUID]]:
    """물러난 버전에 남은 표시의 (문서, 버전)."""
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT m.document_id, m.index_version_id FROM search_copy_marks m"
                " JOIN index_versions v ON v.id = m.index_version_id WHERE v.status = 'retired'"
            )
        )
        return {(row[0], row[1]) for row in rows}


async def clear_marks(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(sa.text("DELETE FROM search_copy_marks"))
