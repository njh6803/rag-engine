"""작업 단위를 어댑터 호출 하나의 앞이나 뒤에서 멈추는 시험 도우미(qdrant-search 09).

`PausingUnitOfWork`(`interleaving.py`)는 커밋 직전에만 멈춘다. 여기는 지식베이스 행은 잠갔고 조각은
아직 고치지 않은 자리처럼 작업 단위의 가운데에서 멈춘다. 일시 오류를 일시 실패로 바꾸지 않아 교착은
드라이버의 예외 그대로 올라온다.
"""

import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal, override
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from rag_engine.adapters.postgres.catalog import PostgresCatalog
from rag_engine.adapters.postgres.job_queue import PostgresJobQueue
from rag_engine.adapters.postgres.unit_of_work import PostgresTransaction
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.domain.entities import Document, KnowledgeBase
from rag_engine.domain.ports import LockMode

type Point = Literal[
    "before_archive",
    "after_archive",
    "after_restore",
    "after_state_delete",
    "after_switch",
    "after_enqueue_missing",
    "before_knowledge_base_delete",
    "after_version_lock",
    "before_knowledge_base_lock",
    "after_chunk_copies",
    "after_leftover_delete",
    "after_retire",
    "after_knowledge_base_delete",
]


class Gate:
    """작업 단위가 `point`에 처음 닿으면 `reached`를 세우고 `release`가 설 때까지 멈춘다."""

    def __init__(self, point: Point) -> None:
        self._point = point
        self.reached = asyncio.Event()
        self.release = asyncio.Event()

    async def pass_through(self, point: Point) -> None:
        if point == self._point and not self.reached.is_set():
            self.reached.set()
            await self.release.wait()


class _GatedVectorIndex(PostgresVectorIndex):
    def __init__(self, connection: AsyncConnection, gate: Gate) -> None:
        super().__init__(connection)
        self._gate = gate

    @override
    async def archive_chunks(self, document_id: UUID, archived_at: datetime) -> None:
        await self._gate.pass_through("before_archive")
        await super().archive_chunks(document_id, archived_at)
        await self._gate.pass_through("after_archive")

    @override
    async def restore_archived_chunks(
        self, document: Document, index_version_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        restored = await super().restore_archived_chunks(document, index_version_ids)
        await self._gate.pass_through("after_restore")
        return restored

    @override
    async def delete_state(self, document_id: UUID, index_version_id: UUID) -> None:
        await super().delete_state(document_id, index_version_id)
        await self._gate.pass_through("after_state_delete")

    @override
    async def update_chunk_copies(self, document: Document) -> None:
        await super().update_chunk_copies(document)
        await self._gate.pass_through("after_chunk_copies")

    @override
    async def delete_chunks_outside_groups(
        self, knowledge_base_id: UUID, index_version_ids: Sequence[UUID], limit: int
    ) -> int:
        deleted = await super().delete_chunks_outside_groups(
            knowledge_base_id, index_version_ids, limit
        )
        await self._gate.pass_through("after_leftover_delete")
        return deleted


class _GatedJobQueue(PostgresJobQueue):
    def __init__(self, connection: AsyncConnection, gate: Gate) -> None:
        super().__init__(connection)
        self._gate = gate

    @override
    async def enqueue_missing(
        self, document_ids: Sequence[UUID], request_id: UUID, now: datetime
    ) -> int:
        enqueued = await super().enqueue_missing(document_ids, request_id, now)
        await self._gate.pass_through("after_enqueue_missing")
        return enqueued


class _GatedCatalog(PostgresCatalog):
    def __init__(self, connection: AsyncConnection, gate: Gate) -> None:
        super().__init__(connection)
        self._gate = gate

    @override
    async def lock_knowledge_bases(
        self, knowledge_base_ids: Sequence[UUID], mode: LockMode
    ) -> list[KnowledgeBase]:
        await self._gate.pass_through("before_knowledge_base_lock")
        return await super().lock_knowledge_bases(knowledge_base_ids, mode)

    @override
    async def lock_live_index_versions(
        self, knowledge_base_ids: Sequence[UUID], *, chunks_of: Sequence[UUID] = ()
    ) -> None:
        await super().lock_live_index_versions(knowledge_base_ids, chunks_of=chunks_of)
        await self._gate.pass_through("after_version_lock")

    @override
    async def switch_current_version(self, knowledge_base_id: UUID, new_version_id: UUID) -> None:
        await super().switch_current_version(knowledge_base_id, new_version_id)
        await self._gate.pass_through("after_switch")

    @override
    async def delete_knowledge_base(self, knowledge_base_id: UUID, now: datetime) -> None:
        await self._gate.pass_through("before_knowledge_base_delete")
        await super().delete_knowledge_base(knowledge_base_id, now)
        await self._gate.pass_through("after_knowledge_base_delete")

    @override
    async def retire_index_version(self, version_id: UUID) -> None:
        await super().retire_index_version(version_id)
        await self._gate.pass_through("after_retire")


class GatedUnitOfWork:
    """`gate`의 자리에서 멈추는 작업 단위."""

    def __init__(self, engine: AsyncEngine, gate: Gate) -> None:
        self._engine = engine
        self._gate = gate

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[PostgresTransaction]:
        async with self._engine.connect() as connection, connection.begin():
            transaction = PostgresTransaction(connection)
            transaction.index = _GatedVectorIndex(connection, self._gate)
            transaction.catalog = _GatedCatalog(connection, self._gate)
            transaction.jobs = _GatedJobQueue(connection, self._gate)
            yield transaction
