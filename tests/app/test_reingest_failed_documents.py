"""실패한 문서를 한꺼번에 다시 수집하기(qdrant-search 티켓 06, 명세 "실패한 문서를 한꺼번에 다시
수집하기").

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 돈다. 임베딩 서버는
`TeiStub`이고, 실패한 문서를 만들 때만 파서를 실패하는 것으로 바꾼다. 그때 상태가 '실패'인
문서만 고르고, 문서마다 하는 일은 하나씩 누르는 '다시 수집'과 같다. 묶음마다 작업 단위 하나로
커밋하고, 시간 한도는 인자라 시험이 20초를 기다리지 않는다. 문서 삭제와 겹쳐도 서로를 기다리다
취소되지 않는지는 `test_lock_order_overlaps.py`가 본다.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import timedelta
from typing import override
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from tests.records import NOW
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import FailingCommitUnitOfWork, FailingRunner, PausingUnitOfWork
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pipeline import Pipeline
from tests.support.reindex import start_until_blocked

from rag_engine.adapters.postgres.unit_of_work import PostgresTransaction
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.app.admin_queries import get_document_report, list_document_reports
from rag_engine.app.delete_document import delete_document
from rag_engine.app.delete_source import request_source_deletion
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.app.reingest_failed_documents import (
    FailedReingestion,
    reingest_failed_documents,
)
from rag_engine.domain.entities import (
    Document,
    DocumentStatus,
    IndexState,
    OverallStatus,
    Source,
    SourceKind,
)
from rag_engine.domain.errors import ErrorCode, TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork
from rag_engine.worker.processing import run_once

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
암호_PDF = pdf_bytes([PdfPage(text_block("제1조 휴가"))], user_password="secret")


async def _work(pipeline: Pipeline) -> None:
    await run_once(pipeline.deps(), worker_id="작업자", lease_seconds=600.0)


async def _ingest(pipeline: Pipeline, key: str, *, source: Source | None = None) -> UUID:
    result = await ingest_document(
        pipeline.unit_of_work,
        pipeline.blob_store,
        IngestRequest(
            filename=key,
            data=휴가,
            key=None,
            group=None,
            metadata={},
            updated_at=None,
            source=None if source is None else source.name,
        ),
        request_id=new_id(),
        now=NOW,
        max_upload_bytes=1_000_000,
    )
    return result.document_id


async def _fail(pipeline: Pipeline, key: str, *, source: Source | None = None) -> UUID:
    """파싱이 영구 실패한 문서(`failed`, `parse_failed`)를 만든다. 대기 중인 작업이 없어야 한다."""
    document_id = await _ingest(pipeline, key, source=source)
    deps = pipeline.deps(parse_runner=FailingRunner(ErrorCode.PARSE_FAILED))
    await run_once(deps, worker_id="작업자", lease_seconds=600.0)
    return document_id


async def _source(pipeline: Pipeline, name: str) -> Source:
    source = Source(new_id(), name, SourceKind.PUSH, NOW)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.create_source(source)
    return source


async def _document(pipeline: Pipeline, document_id: UUID) -> Document:
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
    assert document is not None
    return document


async def _status(pipeline: Pipeline, document_id: UUID) -> OverallStatus:
    return (await get_document_report(pipeline.unit_of_work, document_id)).overall_status


async def _reingest_all(
    pipeline: Pipeline,
    *,
    unit_of_work: UnitOfWork | None = None,
    time_limit: float = 20.0,
    batch_size: int = 50,
) -> FailedReingestion:
    return await reingest_failed_documents(
        unit_of_work or pipeline.unit_of_work,
        request_id=new_id(),
        now=NOW,
        time_limit=time_limit,
        batch_size=batch_size,
    )


async def _listed_as_failed(pipeline: Pipeline) -> int:
    page = await list_document_reports(
        pipeline.unit_of_work,
        state=None,
        overall_statuses=(OverallStatus.FAILED,),
        group=None,
        source=None,
        key=None,
        limit=200,
        after=None,
    )
    return page.total


class _BeforeBegin:
    """`begin()`의 `before`번째 작업 단위를 열기 직전에 `action`을 한 번 돌린다. 고른 뒤 묶음이
    잠그기 전에 문서나 원천이 바뀌는 때를 만든다."""

    def __init__(
        self, inner: UnitOfWork, before: int, action: Callable[[], Awaitable[object]]
    ) -> None:
        self._inner = inner
        self._before = before
        self._action = action
        self._begun = 0

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        self._begun += 1
        if self._begun == self._before:
            await self._action()
        async with self._inner.begin() as transaction:
            yield transaction


class _StateReads(PostgresVectorIndex):
    def __init__(self, connection: AsyncConnection, read: list[UUID]) -> None:
        super().__init__(connection)
        self._read = read

    @override
    async def get_state(self, document_id: UUID, index_version_id: UUID) -> IndexState | None:
        self._read.append(document_id)
        return await super().get_state(document_id, index_version_id)


class _WatchingStateReads:
    """어느 문서의 색인 상태를 읽었는지 적는 작업 단위."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self.read: list[UUID] = []

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[PostgresTransaction]:
        async with self._engine.connect() as connection, connection.begin():
            transaction = PostgresTransaction(connection)
            transaction.index = _StateReads(connection, self.read)
            yield transaction


async def test_실패한_문서만_다시_수집하고_건너뛴_문서와_성공한_문서는_그대로다(
    pipeline: Pipeline,
) -> None:
    indexed = await _ingest(pipeline, "성공.docx")
    skipped = (await pipeline.ingest(암호_PDF, "암호.pdf")).document_id
    await _work(pipeline)
    parse_failed = await _fail(pipeline, "파싱실패.docx")
    index_failed = await _ingest(pipeline, "색인실패.docx")
    await _work(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE document_index_states SET status = 'failed',"
                " error_code = 'embedding_rejected' WHERE document_id = :document"
            ),
            {"document": index_failed},
        )
    before = {one: await _document(pipeline, one) for one in (indexed, skipped)}
    assert await _listed_as_failed(pipeline) == 2

    result = await _reingest_all(pipeline)

    assert result == FailedReingestion(reingested=2, remaining=0)
    for failed in (parse_failed, index_failed):
        assert await _status(pipeline, failed) is OverallStatus.WAITING
        assert (await pipeline.job_statuses(failed))[-1] == "queued"
    after = await _document(pipeline, parse_failed)
    assert (after.status, after.error_code) == (DocumentStatus.RECEIVED, None)
    assert {one: await _document(pipeline, one) for one in before} == before
    assert await _status(pipeline, skipped) is OverallStatus.SKIPPED
    assert await _listed_as_failed(pipeline) == 0


async def test_문서_상태가_실패인_문서는_색인_상태를_읽지_않고_건다(pipeline: Pipeline) -> None:
    # 문서 행이 실패면 색인 상태와 무관하게 화면의 상태가 실패라, 20초 한도 안에서 읽을 까닭이 없다.
    failed = await _fail(pipeline, "파싱실패.docx")
    watched = _WatchingStateReads(pipeline.engine)

    result = await _reingest_all(pipeline, unit_of_work=watched)

    assert result == FailedReingestion(reingested=1, remaining=0)
    assert watched.read == []
    assert await _status(pipeline, failed) is OverallStatus.WAITING


async def test_임시_삭제한_실패_문서와_지운_원천의_실패_문서는_고르지_않는다(
    pipeline: Pipeline,
) -> None:
    source = await _source(pipeline, "지울 원천")
    in_deleted_source = await _fail(pipeline, "원천.docx", source=source)
    deleted = await _fail(pipeline, "지움.docx")
    await request_source_deletion(pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW)
    await delete_document(pipeline.unit_of_work, "지움.docx", source_name=None, now=NOW)

    result = await _reingest_all(pipeline)

    assert result == FailedReingestion(reingested=0, remaining=0)
    for one in (in_deleted_source, deleted):
        assert "queued" not in await pipeline.job_statuses(one)


async def test_고른_뒤_원천이_지워진_문서는_건너뛰고_나머지를_이어_간다(
    pipeline: Pipeline,
) -> None:
    source = await _source(pipeline, "지울 원천")
    first = await _fail(pipeline, "가.docx")
    gone = await _fail(pipeline, "나.docx", source=source)
    last = await _fail(pipeline, "다.docx")

    async def delete_source() -> None:
        await request_source_deletion(
            pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW
        )

    # 첫째 작업 단위가 문서를 고르고 그 뒤가 묶음이다. 둘째 묶음 앞에서 지운다.
    watched = _BeforeBegin(pipeline.unit_of_work, 3, delete_source)

    result = await _reingest_all(pipeline, unit_of_work=watched, batch_size=1)

    assert result == FailedReingestion(reingested=2, remaining=0)
    assert await _status(pipeline, first) is OverallStatus.WAITING
    assert await _status(pipeline, last) is OverallStatus.WAITING
    assert "queued" not in await pipeline.job_statuses(gone)


async def test_시간_한도가_지나면_남은_수를_답하고_다시_부르면_남은_문서부터_잇는다(
    pipeline: Pipeline,
) -> None:
    failed = [await _fail(pipeline, f"{number}.docx") for number in range(5)]

    first = await _reingest_all(pipeline, time_limit=0.0, batch_size=2)
    second = await _reingest_all(pipeline, time_limit=0.0, batch_size=2)
    third = await _reingest_all(pipeline, time_limit=0.0, batch_size=2)

    assert [first, second, third] == [
        FailedReingestion(reingested=2, remaining=3),
        FailedReingestion(reingested=2, remaining=1),
        FailedReingestion(reingested=1, remaining=0),
    ]
    for one in failed:
        assert (await pipeline.job_statuses(one)).count("queued") == 1


async def test_다시_실패한_문서가_있어도_아직_손대지_않은_문서를_먼저_건다(
    pipeline: Pipeline,
) -> None:
    failed = [await _fail(pipeline, f"{number}.docx") for number in range(3)]

    # 요청마다 시각이 흐른다. 건 문서는 다음 요청 전에 작업자가 돌려 다시 실패한다.
    for hour, one in enumerate(failed, start=1):
        pipeline.clock[0] = NOW + timedelta(hours=hour)
        result = await reingest_failed_documents(
            pipeline.unit_of_work,
            request_id=new_id(),
            now=pipeline.clock[0],
            time_limit=0.0,
            batch_size=1,
        )
        assert result.reingested == 1
        assert await _status(pipeline, one) is OverallStatus.WAITING, hour
        deps = pipeline.deps(parse_runner=FailingRunner(ErrorCode.PARSE_FAILED))
        await run_once(deps, worker_id="작업자", lease_seconds=600.0)
        assert await _status(pipeline, one) is OverallStatus.FAILED


async def test_도중에_끊겨도_앞의_묶음은_남는다(pipeline: Pipeline) -> None:
    failed = [await _fail(pipeline, f"{number}.docx") for number in range(3)]
    # 첫째 작업 단위가 문서를 고르고, 둘째가 첫 묶음, 셋째(둘째 묶음)의 커밋이 끊긴다.
    broken = FailingCommitUnitOfWork(pipeline.unit_of_work, fail_on=3)

    with pytest.raises(TransientFailure):
        await _reingest_all(pipeline, unit_of_work=broken, batch_size=2)

    queued = ["queued" in await pipeline.job_statuses(one) for one in failed]
    assert queued == [True, True, False]
    assert await _status(pipeline, failed[2]) is OverallStatus.FAILED
    assert await _reingest_all(pipeline) == FailedReingestion(reingested=1, remaining=0)


async def test_두_번_함께_눌러도_문서마다_작업이_하나다(pipeline: Pipeline) -> None:
    failed = [await _fail(pipeline, f"{number}.docx") for number in range(3)]
    before = {one: (await _document(pipeline, one)).generation for one in failed}
    # 첫째 요청을 첫 묶음의 커밋 직전에 멈춰, 둘째 요청이 같은 문서를 고른 뒤 그 문서 행을 기다리게
    # 한다.
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=2)
    first = asyncio.create_task(_reingest_all(pipeline, unit_of_work=paused))
    await asyncio.wait_for(paused.paused.wait(), timeout=10.0)
    second = await start_until_blocked(pipeline.engine, _reingest_all(pipeline))
    assert not second.done()
    paused.release.set()

    results = [await first, await second]

    assert results == [
        FailedReingestion(reingested=3, remaining=0),
        FailedReingestion(reingested=0, remaining=0),
    ]
    for one in failed:
        assert (await pipeline.job_statuses(one)).count("queued") == 1
        assert (await _document(pipeline, one)).generation == before[one] + 1
