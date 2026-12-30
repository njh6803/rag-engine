"""검색 사본을 채우고 반영하는 시험의 세계(qdrant-search 11).

`Pipeline`(실제 PostgreSQL) 위에 진짜 Qdrant의 사본을 더한다. `drain`은 작업자를 띄우지 않고 반영
반복을 밀린 것이 없을 때까지 돌린다. 뒤의 티켓도 이 도우미를 쓴다. 서버를 띄우는 왕복 시험은
`drain_database`를 쓴다.
"""

from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

import httpx
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.search_copy import FaultySearchCopy

from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.database_url import database_name
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy, collection_prefix
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyDeps, CopyReport
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.domain.entities import Chunk, IndexVersion
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork
from rag_engine.domain.search_copy import CopyTarget
from rag_engine.worker.processing import run_once

type CopiedValues = dict[UUID, tuple[UUID, UUID, datetime]]

# 반영 반복이 끝나지 않는 결함이 있으면 시험이 매달리지 않고 여기서 실패한다.
_MOST_CYCLES = 50


class _CopiesHidden:
    """검색 사본의 줄이 하나도 없는 것처럼 보이는 작업 단위."""

    def __init__(self, inner: UnitOfWork) -> None:
        self._inner = inner

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        async with self._inner.begin() as transaction:
            transaction.index.list_copy_targets = _no_copies
            yield transaction


async def _no_copies() -> list[CopyTarget]:
    return []


@dataclass(frozen=True, slots=True)
class CopyState:
    copy_id: UUID
    format_version: int
    fill_started_at: datetime
    collection_created_at: datetime | None
    filled_at: datetime | None
    rejection_code: str | None
    rejected_at: datetime | None


@dataclass(frozen=True, slots=True)
class CopyWorld:
    pipeline: Pipeline
    qdrant: QdrantSearchCopy
    faulty: FaultySearchCopy

    @property
    def deps(self) -> CopyDeps:
        return copy_deps(
            self.pipeline.unit_of_work,
            self.pipeline.engine,
            self.faulty,
            lambda: self.pipeline.clock[0],
        )

    async def index(
        self,
        key: str,
        text: str = "연차휴가는 입사 일 년 뒤부터 발생한다.",
        *,
        group: UUID | None = None,
    ) -> UUID:
        """문서를 넣고 색인까지 마친다. 색인 작업에게는 사본이 아직 없는 것처럼 보여, 넣은 문서의
        표시가 남는다. 반영 반복의 시험은 그 표시에서 시작한다."""
        result = await self.pipeline.ingest(docx_bytes(key, text), key, group=group)
        await self._run_jobs(
            self.pipeline.deps(unit_of_work=_CopiesHidden(self.pipeline.unit_of_work))
        )
        return result.document_id

    async def work(self) -> None:
        """밀린 작업을 돌린다. 색인 작업은 쓸 수 있는 사본을 함께 고친다."""
        await self._run_jobs(self.pipeline.deps())

    async def _run_jobs(self, deps: IndexDocumentDeps) -> None:
        while await run_once(deps, worker_id="worker-copy", lease_seconds=LEASE_SECONDS) > 0:
            pass

    async def drain(self) -> list[CopyReport]:
        return await drain(self.deps)

    async def state(self, version: IndexVersion | None = None) -> CopyState | None:
        return await copy_state(self.pipeline.engine, (version or self.pipeline.version).id)

    async def stored(self, version: IndexVersion | None = None) -> CopiedValues:
        """사본에 든 조각의 값."""
        state = await self.state(version)
        assert state is not None, "사본의 줄이 없다"
        return await copied(self.qdrant, state.copy_id)

    async def expected(self, version: IndexVersion | None = None) -> CopiedValues:
        """조각 표가 말하는, 사본에 들어 있어야 하는 값."""
        return await table_values(self.pipeline.engine, (version or self.pipeline.version).id)

    async def fill_chunks(self, document_id: UUID, count: int) -> None:
        """문서의 조각을 `count`개로 갈아 끼운다. 첫 조각을 본뜬다. 조각이 많아 요청이 여러 번
        나가는 장면이 쓴다."""
        version = self.pipeline.version.id
        async with self.pipeline.unit_of_work.begin() as transaction:
            document = await transaction.documents.get(document_id)
            (first, *_) = await transaction.index.list_chunks(document_id, version)
            assert document is not None
            await transaction.index.replace_chunks(
                document_id,
                version,
                [
                    Chunk(
                        id=new_id(),
                        document_id=document_id,
                        index_version_id=version,
                        ordinal=ordinal,
                        text=first.text,
                        token_count=first.token_count,
                        location=first.location,
                        embedding=first.embedding,
                        keyword_text=first.text,
                        source_content_hash=first.source_content_hash,
                        group_id=document.group_id,
                        updated_at=document.updated_at,
                        effective_date=document.effective_date,
                        access_groups=document.access_groups,
                    )
                    for ordinal in range(count)
                ],
            )

    async def forget_fill(self, version: IndexVersion | None = None) -> None:
        """채운 적이 없던 것처럼 사본의 줄을 지운다."""
        async with self.pipeline.engine.begin() as connection:
            await connection.execute(
                sa.text("DELETE FROM search_copies WHERE index_version_id = :version"),
                {"version": (version or self.pipeline.version).id},
            )

    def with_pipeline(self, pipeline: Pipeline) -> "CopyWorld":
        return replace(self, pipeline=pipeline)


def copy_deps(
    unit_of_work: PostgresUnitOfWork,
    engine: AsyncEngine,
    search_copy: FaultySearchCopy | QdrantSearchCopy,
    now: Callable[[], datetime],
) -> CopyDeps:
    return CopyDeps(
        unit_of_work=unit_of_work,
        search_copy=search_copy,
        locks=PostgresCopyLocks(engine),
        now=now,
    )


async def drain(deps: CopyDeps) -> list[CopyReport]:
    """반영 반복을 밀린 것이 없을 때까지 돌린다. 반영 중에 난 예기치 않은 예외는 올린다. 처음
    한 번은 컬렉션의 목록도 견준다."""
    reports: list[CopyReport] = []
    for cycle in range(_MOST_CYCLES):
        report = await run_copy_cycle(
            deps,
            comparison=Comparison.DUE if cycle == 0 else Comparison.NOT_DUE,
            stopping=lambda: False,
        )
        reports.append(report)
        if report.errors:
            raise ExceptionGroup("반영 반복의 예외", list(report.errors))
        if not report.progressed:
            return reports
    raise AssertionError(f"{_MOST_CYCLES}번을 돌려도 반영이 끝나지 않았다")


async def drain_database(database_url: str, qdrant_url: str, qdrant_api_key: str) -> None:
    """설정에 적힌 데이터베이스의 밀린 표시를 시험용 Qdrant의 사본에 반영한다."""
    engine = create_engine(database_url)
    search_copy = QdrantSearchCopy(qdrant_url, qdrant_api_key, database_name(database_url))
    try:
        reports = await drain(
            copy_deps(PostgresUnitOfWork(engine), engine, search_copy, lambda: datetime.now(UTC))
        )
        # 시험용 Qdrant가 거절하면 사본이 덜 찬 채로 시험이 이어지므로 여기서 알린다.
        failures = [failure for report in reports for failure in report.failures]
        assert not failures, failures
    finally:
        await search_copy.aclose()
        await engine.dispose()


def drop_database_collections(
    database_url: str, qdrant_url: str | None, qdrant_api_key: str | None
) -> None:
    """그 데이터베이스의 앞머리를 단 컬렉션을 지운다. 시험용 Qdrant를 준비하지 않았으면 만든 것도
    없다."""
    if qdrant_url is None or qdrant_api_key is None:
        return
    prefix = collection_prefix(database_name(database_url))
    with httpx.Client(
        base_url=qdrant_url, headers={"api-key": qdrant_api_key}, trust_env=False
    ) as client:
        listed = client.get("/collections").raise_for_status().json()
        for collection in listed["result"]["collections"]:
            if collection["name"].startswith(prefix):
                client.delete(f"/collections/{collection['name']}").raise_for_status()


async def copy_state(engine: AsyncEngine, version_id: UUID) -> CopyState | None:
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT copy_id, format_version, fill_started_at, collection_created_at,"
                " filled_at, rejection_code, rejected_at FROM search_copies"
                " WHERE index_version_id = :version"
            ),
            {"version": version_id},
        )
        row = rows.one_or_none()
    return None if row is None else CopyState(*row)


async def copied(search_copy: QdrantSearchCopy, copy_id: UUID) -> CopiedValues:
    return {
        values.chunk_id: (values.document_id, values.group_id, values.updated_at)
        async for values in search_copy.chunk_values(copy_id)
    }


async def table_values(engine: AsyncEngine, version_id: UUID) -> CopiedValues:
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT id, document_id, group_id, updated_at FROM chunks"
                " WHERE index_version_id = :version"
            ),
            {"version": version_id},
        )
        return {row[0]: (row[1], row[2], row[3]) for row in rows}
