"""끝내 실패한 문서는 "대기"나 "성공"이 아니라 "실패"로 보인다(admin 티켓 24).

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 `process_job`을 돌린다.
임베딩 서버는 `TeiStub`이고, 화면의 상태와 까닭은 `get_document_report`로 본다. 장면 번호는 티켓의
표와 같다. 앞에서 파싱에 실패했거나 건너뛴 문서는 그렇게 답하는 가짜 파싱 실행기로 만들고, 그다음
처리는 진짜 파서가 맡는다. 다음 시도까지의 기다림은 시계를 옮겨 건너뛴다.
"""

from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import (
    FailingRunner,
    TransientFailingRunner,
    rejecting_embedder_for,
)
from tests.support.pipeline import BACKOFF_BASE_SECONDS, LEASE_SECONDS, Pipeline
from tests.support.scripted_connectors import ScriptedFolder, ScriptedRegistry
from tests.support.sync_world import make_pull_source, run_sync

from rag_engine.adapters.postgres.catalog import PostgresCatalog
from rag_engine.adapters.postgres.unit_of_work import (
    PostgresTransaction,
    PostgresUnitOfWork,
)
from rag_engine.app.admin_dashboard import read_dashboard
from rag_engine.app.admin_queries import get_document_report, list_document_reports
from rag_engine.app.job_failure import exhaust
from rag_engine.app.reingest_document import reingest_document
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.connectors import ConnectorCallTimedOutError
from rag_engine.domain.entities import (
    Document,
    DocumentStatus,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    IngestAction,
    Job,
    KnowledgeBase,
    OverallStatus,
    Source,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import LockMode, Transaction, UnitOfWork
from rag_engine.worker.processing import process_job, run_once

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")
EMBEDDINGS = "/v1/embeddings"
FAR_FUTURE = 3 * 24 * 3600.0

Shown = tuple[OverallStatus, ErrorCode | None]
PriorDocument = Callable[[Pipeline], Awaitable[UUID]]
FAILED = OverallStatus.FAILED
INGESTING: Shown = (OverallStatus.INGESTING, None)
INDEXED: Shown = (OverallStatus.INDEXED, None)


def _policy(max_attempts: int) -> RetryPolicy:
    return RetryPolicy(max_attempts=max_attempts, backoff_base_seconds=BACKOFF_BASE_SECONDS)


async def _attempt(
    pipeline: Pipeline, retry: RetryPolicy, registry: ScriptedRegistry | None = None
) -> None:
    """꺼낼 수 있는 시각까지 시계를 건너뛰어 작업 하나를 꺼내 한 번 시도한다."""
    job = await pipeline.claim(later=FAR_FUTURE)
    await process_job(pipeline.deps(retry=retry, connectors=registry), job)


async def _exhaust(pipeline: Pipeline) -> None:
    """한 번뿐인 시도로 재시도를 다 쓴다."""
    await _attempt(pipeline, _policy(1))


async def _die(pipeline: Pipeline) -> None:
    """작업자가 번번이 죽는다. 꺼내기만 하고 담당 기록이 만료되게 둔 뒤 한 번 더 꺼내 처리한다."""
    await pipeline.claim(later=FAR_FUTURE)
    pipeline.clock[0] += timedelta(seconds=LEASE_SECONDS)
    await _attempt(pipeline, _policy(1))


async def _work(pipeline: Pipeline) -> None:
    await run_once(pipeline.deps(), worker_id="작업자", lease_seconds=LEASE_SECONDS)


async def _shown(pipeline: Pipeline, document_id: UUID) -> Shown:
    report = await get_document_report(pipeline.unit_of_work, document_id)
    return report.overall_status, report.overall_error_code


async def _document(pipeline: Pipeline, document_id: UUID) -> Document:
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
    assert document is not None
    return document


async def _state(pipeline: Pipeline, document_id: UUID, version_id: UUID) -> IndexState | None:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.index.get_state(document_id, version_id)


async def _lose_original(pipeline: Pipeline, document_id: UUID) -> None:
    """서버가 보관한 원본을 읽지 못하게 한다."""
    path = (await _document(pipeline, document_id)).blob_path
    assert path is not None
    await pipeline.blob_store.delete(path)


async def _new_document(pipeline: Pipeline, data: bytes = 휴가, group: UUID | None = None) -> UUID:
    return (await pipeline.ingest(data, group=group)).document_id


async def _indexed_document(pipeline: Pipeline) -> UUID:
    document_id = await _new_document(pipeline)
    await _work(pipeline)
    return document_id


async def _parse_failed_document(pipeline: Pipeline, group: UUID | None = None) -> UUID:
    document_id = await _new_document(pipeline, group=group)
    job = await pipeline.claim()
    runner = FailingRunner(ErrorCode.PARSE_FAILED)
    await process_job(pipeline.deps(parse_runner=runner), job)
    return document_id


async def _skipped_document(pipeline: Pipeline, group: UUID | None = None) -> UUID:
    document_id = await _new_document(pipeline, group=group)
    job = await pipeline.claim()
    runner = FailingRunner(ErrorCode.ENCRYPTED_DOCUMENT)
    await process_job(pipeline.deps(parse_runner=runner), job)
    return document_id


async def _embedding_rejected_document(pipeline: Pipeline) -> UUID:
    document_id = await _new_document(pipeline)
    job = await pipeline.claim()
    rejecting = rejecting_embedder_for(
        pipeline.pool, {pipeline.version.id}, ErrorCode.EMBEDDING_REJECTED
    )
    await process_job(pipeline.deps(embedder_for=rejecting), job)
    return document_id


async def _reingest(pipeline: Pipeline, document_id: UUID) -> None:
    await reingest_document(
        pipeline.unit_of_work, document_id, request_id=new_id(), now=pipeline.clock[0]
    )


async def test_장면_1_원본을_읽지_못한_새_문서는_실패로_보인다(pipeline: Pipeline) -> None:
    document_id = await _new_document(pipeline)
    await _lose_original(pipeline, document_id)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.BLOB_STORE_ERROR)


async def test_장면_2_작업자가_번번이_죽은_새_문서는_실패로_보인다(pipeline: Pipeline) -> None:
    document_id = await _new_document(pipeline)

    await _die(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.WORKER_LOST)


async def _crash() -> None:
    raise RuntimeError("예기치 못한 오류")


async def test_장면_3_파싱하다_짐작하지_못한_예외가_난_새_문서는_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    document_id = await _new_document(pipeline)
    job = await pipeline.claim()

    await process_job(pipeline.deps(parse_runner=FailingRunner(before_failing=_crash)), job)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.INTERNAL_ERROR)


async def test_장면_4_새_내용의_원본을_읽지_못하면_실패로_보인다(pipeline: Pipeline) -> None:
    document_id = await _indexed_document(pipeline)
    await pipeline.ingest(출장)
    await _lose_original(pipeline, document_id)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.BLOB_STORE_ERROR)


async def test_장면_5_저장한_파싱_결과를_다시_쓰는_다시_수집은_수집_중을_거쳐_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    document_id = await _embedding_rejected_document(pipeline)
    await _reingest(pipeline, document_id)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _attempt(pipeline, _policy(2))
    assert await _shown(pipeline, document_id) == INGESTING
    await _attempt(pipeline, _policy(2))

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.EMBEDDING_UNAVAILABLE)


@pytest.mark.parametrize(
    "prior",
    [_parse_failed_document, _skipped_document],
    ids=["장면_6_파싱_실패", "장면_7_건너뜀"],
)
async def test_장면_6_7_다시_수집한_문서의_원본을_읽지_못하면_실패로_보인다(
    pipeline: Pipeline, prior: PriorDocument
) -> None:
    document_id = await prior(pipeline)
    await _reingest(pipeline, document_id)
    await _lose_original(pipeline, document_id)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.BLOB_STORE_ERROR)


async def _revert_document(pipeline: Pipeline) -> UUID:
    """성공한 문서의 내용을 바꿨다가 처리되기 전에 되돌린 문서."""
    document_id = await _indexed_document(pipeline)
    await pipeline.ingest(출장)
    await pipeline.ingest(휴가)
    return document_id


async def test_장면_8_되돌린_내용의_조각이_검색되면_임베딩이_끝내_실패해도_성공으로_보인다(
    pipeline: Pipeline,
    copy_world: CopyWorld,
) -> None:
    document_id = await _revert_document(pipeline)
    chunks = await pipeline.chunk_texts(document_id)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _exhaust(pipeline)
    await copy_world.drain()

    assert await _shown(pipeline, document_id) == INDEXED
    assert await pipeline.chunk_texts(document_id) == chunks


async def test_되돌린_문서의_작업자가_번번이_죽어도_지금_내용의_조각이_있으면_성공으로_보인다(
    pipeline: Pipeline,
    copy_world: CopyWorld,
) -> None:
    document_id = await _revert_document(pipeline)
    chunks = await pipeline.chunk_texts(document_id)

    await _die(pipeline)
    await copy_world.drain()

    assert await _shown(pipeline, document_id) == INDEXED
    assert await pipeline.chunk_texts(document_id) == chunks


async def test_장면_9_건너뛴_문서의_임베딩이_끝내_실패하면_수집_중을_거쳐_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    document_id = await _skipped_document(pipeline)
    await _reingest(pipeline, document_id)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _attempt(pipeline, _policy(2))
    assert await _shown(pipeline, document_id) == INGESTING
    await _attempt(pipeline, _policy(2))

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.EMBEDDING_UNAVAILABLE)


async def test_장면_11_파싱에_실패했던_문서의_임베딩이_끝내_실패하면_이번_까닭이_보인다(
    pipeline: Pipeline,
) -> None:
    document_id = await _parse_failed_document(pipeline)
    await _reingest(pipeline, document_id)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _attempt(pipeline, _policy(2))
    assert await _shown(pipeline, document_id) == INGESTING
    await _attempt(pipeline, _policy(2))

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.EMBEDDING_UNAVAILABLE)


async def test_장면_12_파싱에_실패한_문서를_다시_올리고_원본을_읽지_못하면_이번_까닭이_보인다(
    pipeline: Pipeline,
) -> None:
    document_id = await _parse_failed_document(pipeline)
    again = await pipeline.ingest(휴가)
    assert again.action is IngestAction.REQUEUED
    await _lose_original(pipeline, document_id)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.BLOB_STORE_ERROR)


async def _skipped_pulled_document(
    pipeline: Pipeline,
) -> tuple[Source, ScriptedFolder, ScriptedRegistry, UUID]:
    """암호가 걸렸다고 답하는 실행기로 건너뛴, 가져온 문서."""
    source = await make_pull_source(pipeline)
    folder = ScriptedFolder()
    folder.put("규정.docx", 휴가, "m1")
    registry = ScriptedRegistry(folder)
    await run_sync(
        pipeline, source, registry, parse_runner=FailingRunner(ErrorCode.ENCRYPTED_DOCUMENT)
    )
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get_by_key(source.id, "규정.docx")
    assert document is not None
    return source, folder, registry, document.id


async def test_장면_10_모두_다시_읽기가_넣은_건너뛴_문서의_임베딩이_끝내_실패하면_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    source, _, registry, document_id = await _skipped_pulled_document(pipeline)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await run_sync(pipeline, source, registry, reread=True, retry=_policy(2))
    assert await _shown(pipeline, document_id) == INGESTING
    await _attempt(pipeline, _policy(2), registry)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.EMBEDDING_UNAVAILABLE)


async def test_장면_13_모두_다시_읽기가_넣은_건너뛴_문서의_원본을_읽지_못하면_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    source, folder, registry, document_id = await _skipped_pulled_document(pipeline)
    folder.fetches.clear()

    def break_after_sync(key: str) -> None:
        # 동기화가 파일을 한 번 읽은 뒤, 색인 작업의 읽기부터 고장 난다.
        if len(folder.fetches) > 1:
            folder.fetch_errors[key] = ConnectorCallTimedOutError()

    folder.on_fetch = break_after_sync

    await run_sync(pipeline, source, registry, reread=True, retry=_policy(1))

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.SOURCE_UNREADABLE)


@pytest.mark.parametrize(
    "prior", [_parse_failed_document, _skipped_document], ids=["파싱_실패", "건너뜀"]
)
@pytest.mark.parametrize("change", ["새_내용", "그룹_바꾸기"])
async def test_앞_결과가_있는_문서를_바꿔_넣고_임베딩이_끝내_실패하면_이번_까닭이_보인다(
    pipeline: Pipeline, prior: PriorDocument, change: str
) -> None:
    document_id = await prior(pipeline)
    if change == "새_내용":
        await pipeline.ingest(출장)
    else:
        group = await pipeline.add_group("새 그룹")
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.catalog.add_group_to_knowledge_base(
                pipeline.knowledge_base.id, group.id
            )
        await pipeline.ingest(휴가, group=group.id)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.EMBEDDING_UNAVAILABLE)


async def test_실패가_된_문서는_다시_수집이_받고_고장을_풀면_성공이_된다(
    pipeline: Pipeline,
    copy_world: CopyWorld,
) -> None:
    document_id = await _new_document(pipeline)
    path = (await _document(pipeline, document_id)).blob_path
    assert path is not None
    await _lose_original(pipeline, document_id)
    await _exhaust(pipeline)

    await _reingest(pipeline, document_id)
    await pipeline.blob_store.write(path, 휴가)
    await _work(pipeline)
    await copy_world.drain()

    assert await _shown(pipeline, document_id) == INDEXED


async def test_실패가_된_올린_문서는_같은_파일을_다시_올리면_requeued다(
    pipeline: Pipeline,
) -> None:
    document_id = await _skipped_document(pipeline)
    await _reingest(pipeline, document_id)
    await _lose_original(pipeline, document_id)
    await _exhaust(pipeline)

    again = await pipeline.ingest(휴가)

    assert again.action is IngestAction.REQUEUED
    assert again.job_id is not None


async def test_실패가_된_가져온_문서가_internal_error면_모두_다시_읽기만_다시_넣는다(
    pipeline: Pipeline,
    copy_world: CopyWorld,
) -> None:
    source = await make_pull_source(pipeline)
    folder = ScriptedFolder()
    folder.put("규정.docx", 휴가, "m1")
    registry = ScriptedRegistry(folder)
    await run_sync(pipeline, source, registry, parse_runner=FailingRunner(before_failing=_crash))
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get_by_key(source.id, "규정.docx")
    assert document is not None
    assert await _shown(pipeline, document.id) == (FAILED, ErrorCode.INTERNAL_ERROR)

    await run_sync(pipeline, source, registry)
    assert await pipeline.job_statuses(document.id) == ["failed"]
    await run_sync(pipeline, source, registry, reread=True)
    await copy_world.drain()

    assert await pipeline.job_statuses(document.id) == ["failed", "succeeded"]
    assert await _shown(pipeline, document.id) == INDEXED


async def test_실패가_된_문서는_실패_거르기와_대시보드의_실패_수에_든다(
    pipeline: Pipeline,
) -> None:
    document_id = await _new_document(pipeline)
    await _lose_original(pipeline, document_id)
    await _exhaust(pipeline)

    listed = {
        status: [
            report.document.id
            for report in (
                await list_document_reports(
                    pipeline.unit_of_work,
                    state=None,
                    overall_statuses=(status,),
                    group=None,
                    source=None,
                    key=None,
                    limit=10,
                    after=None,
                )
            ).reports
        ]
        for status in (OverallStatus.FAILED, OverallStatus.WAITING)
    }
    dashboard = await read_dashboard(
        pipeline.unit_of_work, pipeline.deps().search_timings, pipeline.clock[0]
    )

    assert listed == {OverallStatus.FAILED: [document_id], OverallStatus.WAITING: []}
    assert (dashboard.documents.failed, dashboard.documents.waiting) == (1, 0)


def _settled_job(runner: ErrorCode) -> str:
    """건너뜀은 작업이 `succeeded`로, 파싱의 영구 실패는 `failed`로 끝난다."""
    return "succeeded" if runner is ErrorCode.ENCRYPTED_DOCUMENT else "failed"


@pytest.mark.parametrize(
    "runner", [ErrorCode.ENCRYPTED_DOCUMENT, ErrorCode.PARSE_FAILED], ids=["건너뜀", "실패"]
)
async def test_번번이_죽은_작업은_먼저_넣은_작업이_끝낸_건너뜀과_실패를_덮지_않는다(
    pipeline: Pipeline, runner: ErrorCode
) -> None:
    document_id = await _new_document(pipeline)
    earlier = await pipeline.claim()
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])
    await pipeline.claim("worker-2")  # 뒤에 넣은 이 작업은 작업자가 죽는다.
    await process_job(pipeline.deps(parse_runner=FailingRunner(runner)), earlier)
    settled = await _shown(pipeline, document_id)
    pipeline.clock[0] += timedelta(seconds=LEASE_SECONDS)

    await _attempt(pipeline, _policy(1))

    assert await _shown(pipeline, document_id) == settled


@pytest.mark.parametrize(
    "runner", [ErrorCode.ENCRYPTED_DOCUMENT, ErrorCode.PARSE_FAILED], ids=["건너뜀", "실패"]
)
async def test_번번이_죽은_작업은_다른_작업이_끝낸_건너뜀과_실패를_덮지_않는다(
    pipeline: Pipeline, runner: ErrorCode
) -> None:
    document_id = await _new_document(pipeline)
    await pipeline.claim(later=FAR_FUTURE)  # 이 작업은 작업자가 죽는다.
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])
    later = await pipeline.claim("worker-2")
    await process_job(pipeline.deps(parse_runner=FailingRunner(runner)), later)
    settled = await _shown(pipeline, document_id)
    pipeline.clock[0] += timedelta(seconds=LEASE_SECONDS)

    await _attempt(pipeline, _policy(1))

    assert await _shown(pipeline, document_id) == settled
    assert await pipeline.job_statuses(document_id) == ["failed", _settled_job(runner)]


@pytest.mark.parametrize("earlier_dies", [True, False], ids=["뒤_작업이_끝냄", "먼저_작업이_끝냄"])
async def test_번번이_죽은_작업은_다른_작업이_건너뛴_뒤_지식베이스에_든_문서를_덮지_않는다(
    pipeline: Pipeline, *, earlier_dies: bool
) -> None:
    group = await pipeline.add_group("밖")
    document_id = await _new_document(pipeline, group=group.id)
    earlier = await pipeline.claim()
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])
    later = await pipeline.claim("worker-2")
    pipeline.clock[0] += timedelta(seconds=1)
    runner = FailingRunner(ErrorCode.ENCRYPTED_DOCUMENT)
    await process_job(pipeline.deps(parse_runner=runner), later if earlier_dies else earlier)
    _, joined = await pipeline.add_knowledge_base("뒤에 든 곳", group)
    pipeline.clock[0] += timedelta(seconds=LEASE_SECONDS)

    await _attempt(pipeline, _policy(1))

    assert await _shown(pipeline, document_id) == (OverallStatus.SKIPPED, None)
    # 새 버전에 색인 상태를 쓰지 않아야 맞추기 작업이 그 문서를 다시 넣는다.
    assert await _state(pipeline, document_id, joined.id) is None


async def _exhaust_dead(pipeline: Pipeline, *jobs: Job) -> None:
    """작업자가 모두 죽어, 꺼내 둔 작업들이 이 차례로 재시도 소진된다."""
    pipeline.clock[0] += timedelta(seconds=1)
    for job in jobs:
        await exhaust(pipeline.deps(), job, ErrorCode.WORKER_LOST)


async def test_뒤에_꺼낸_작업이_아무것도_쓰지_못하고_끝나도_새_내용은_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    document_id = await _new_document(pipeline)
    first = await pipeline.claim()
    await pipeline.ingest(출장)
    second = await pipeline.claim("worker-2")

    # 뒤에 꺼낸 작업은 먼저 작업이 실행 중이라 문서에 쓰지 않고 끝난다.
    await _exhaust_dead(pipeline, second, first)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.WORKER_LOST)


async def test_뒤에_꺼낸_작업이_아무것도_쓰지_못하고_끝나도_재색인의_pending을_남기지_않는다(
    pipeline: Pipeline,
) -> None:
    document_id = await _skipped_document(pipeline)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])
    first = await pipeline.claim()
    building = await pipeline.add_building_version()
    async with pipeline.unit_of_work.begin() as transaction:
        now = pipeline.clock[0]
        await transaction.index.create_pending_states(building.id, [document_id], now)
        await transaction.jobs.enqueue(document_id, new_id(), now)
    second = await pipeline.claim("worker-2")

    await _exhaust_dead(pipeline, second, first)

    state = await _state(pipeline, document_id, building.id)
    assert state is not None
    assert state.status is IndexStateStatus.FAILED


async def test_다시_대기한_작업을_다시_넣은_뒤_번번이_죽으면_이번_까닭이_보인다(
    pipeline: Pipeline,
) -> None:
    group = await pipeline.add_group("밖")
    document_id = await _new_document(pipeline, group=group.id)
    first = await pipeline.claim()
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])
    second = await pipeline.claim("worker-2")
    skipping = FailingRunner(ErrorCode.ENCRYPTED_DOCUMENT)
    await process_job(pipeline.deps(parse_runner=skipping), second)
    await process_job(pipeline.deps(parse_runner=TransientFailingRunner()), first)
    _, joined = await pipeline.add_knowledge_base("뒤에 든 곳", group)
    pipeline.clock[0] += timedelta(seconds=1)
    async with pipeline.unit_of_work.begin() as transaction:
        # 맞추기 작업처럼 문서 상태를 두고 넣는다. 다시 대기 중인 앞 작업의 행을 다시 쓴다.
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])

    await _die(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.WORKER_LOST)
    state = await _state(pipeline, document_id, joined.id)
    assert state is not None
    assert state.status is IndexStateStatus.FAILED


async def test_지식베이스에_들지_않은_그룹의_새_문서도_끝내_실패하면_실패로_보인다(
    pipeline: Pipeline,
) -> None:
    group = await pipeline.add_group("밖")
    document_id = await _new_document(pipeline, group=group.id)
    await _lose_original(pipeline, document_id)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.BLOB_STORE_ERROR)


async def test_지식베이스에_들지_않은_그룹의_파싱_실패_문서를_다시_올려도_이번_까닭이_보인다(
    pipeline: Pipeline,
) -> None:
    group = await pipeline.add_group("밖")
    document_id = await _parse_failed_document(pipeline, group=group.id)
    again = await pipeline.ingest(휴가, group=group.id)
    assert again.action is IngestAction.REQUEUED
    await _lose_original(pipeline, document_id)

    await _exhaust(pipeline)

    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.BLOB_STORE_ERROR)


async def test_지식베이스_둘_가운데_한쪽만_실패하면_다른_쪽의_조각과_상태는_그대로다(
    pipeline: Pipeline,
) -> None:
    _, other = await pipeline.add_knowledge_base("둘째", pipeline.group)
    document_id = await _new_document(pipeline)
    job = await pipeline.claim()
    rejecting = rejecting_embedder_for(pipeline.pool, {other.id}, ErrorCode.EMBEDDING_REJECTED)
    await process_job(pipeline.deps(embedder_for=rejecting), job)
    chunks = await pipeline.chunk_texts(document_id)
    before = await _state(pipeline, document_id, pipeline.version.id)
    await pipeline.ingest(휴가)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _exhaust(pipeline)

    assert await pipeline.chunk_texts(document_id) == chunks
    assert await _state(pipeline, document_id, pipeline.version.id) == before
    failed = await _state(pipeline, document_id, other.id)
    assert failed is not None
    assert (failed.status, failed.error_code) == (
        IndexStateStatus.FAILED,
        ErrorCode.EMBEDDING_UNAVAILABLE,
    )


async def _delete_state(pipeline: Pipeline, document_id: UUID, version: IndexVersion) -> None:
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.delete_state(document_id, version.id)
        await check_version_switch(transaction, version)


async def test_재색인하는_동안_다시_수집한_건너뛴_문서가_끝내_실패해도_새_버전이_실패를_안고_바뀐다(
    pipeline: Pipeline,
) -> None:
    building = await pipeline.add_building_version()
    await pipeline.keep_pending(building)
    document_id = await _skipped_document(pipeline)
    skipped = await _state(pipeline, document_id, building.id)
    assert skipped is not None and skipped.chunk_count == 0
    async with pipeline.unit_of_work.begin() as transaction:
        placeholder = await transaction.documents.get_by_key(pipeline.source.id, "자리표시.docx")
    assert placeholder is not None
    await _reingest(pipeline, document_id)
    pipeline.stub.fail(EMBEDDINGS, 503)

    await _exhaust(pipeline)
    await _delete_state(pipeline, placeholder.id, building)

    async with pipeline.unit_of_work.begin() as transaction:
        switched = await transaction.catalog.get_index_version(building.id)
    assert switched is not None and switched.status is IndexVersionStatus.CURRENT
    assert await _shown(pipeline, document_id) == (FAILED, ErrorCode.EMBEDDING_UNAVAILABLE)


async def test_색인_작업이_결과를_쓰지_않는_현재_버전의_앞_결과는_남는다(
    pipeline: Pipeline,
) -> None:
    document_id = await _embedding_rejected_document(pipeline)
    before = await _state(pipeline, document_id, pipeline.version.id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET embedding_model = '다른/모델' WHERE id = :id"),
            {"id": pipeline.knowledge_base.id},
        )
    building = await pipeline.add_building_version()
    await pipeline.keep_pending(building)
    await pipeline.ingest(휴가)

    await _exhaust(pipeline)

    assert await _state(pipeline, document_id, pipeline.version.id) == before


class _BeforeBegin:
    """`before`번째 작업 단위를 열기 직전에 한 번 끼어든다."""

    def __init__(self, inner: UnitOfWork, before: int, interrupt: Callable[[], Awaitable[None]]):
        self._inner = inner
        self._before = before
        self._interrupt = interrupt
        self._begun = 0

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        self._begun += 1
        if self._begun == self._before:
            await self._interrupt()
        async with self._inner.begin() as transaction:
            yield transaction


async def test_저장한_파싱_결과를_다시_쓰기_직전에_새_내용이_오면_문서를_parsed로_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    document_id = await _embedding_rejected_document(pipeline)
    await _reingest(pipeline, document_id)
    job = await pipeline.claim()

    async def upload_new_content() -> None:
        await pipeline.ingest(출장)

    # 첫째 작업 단위가 문서를 맡고, 둘째가 저장한 파싱 결과를 읽고, 셋째가 `parsed`를 쓴다.
    unit_of_work = _BeforeBegin(pipeline.unit_of_work, 3, upload_new_content)
    await process_job(pipeline.deps(unit_of_work=unit_of_work), job)

    assert (await _document(pipeline, document_id)).status is DocumentStatus.RECEIVED


class _JoinsBeforeLockCatalog(PostgresCatalog):
    """지식베이스 행을 잠그기 직전에 `join`을 부른다. 잠글 지식베이스를 고른 뒤라, 그때 생긴 것은
    잠금을 쥐지 않은 대상이 된다."""

    def __init__(self, connection: AsyncConnection, join: Callable[[], Awaitable[None]]) -> None:
        super().__init__(connection)
        self._join = join

    async def lock_knowledge_bases(
        self, knowledge_base_ids: Sequence[UUID], mode: LockMode
    ) -> list[KnowledgeBase]:
        await self._join()
        return await super().lock_knowledge_bases(knowledge_base_ids, mode)


class _JoinsBeforeLockUnitOfWork(PostgresUnitOfWork):
    """첫 잠금 직전에 한 번만 `join`을 부르는 작업 단위."""

    def __init__(self, engine: AsyncEngine, join: Callable[[], Awaitable[None]]) -> None:
        super().__init__(engine)
        self._test_engine = engine
        self._join: Callable[[], Awaitable[None]] | None = join

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[PostgresTransaction]:
        async with self._test_engine.connect() as connection, connection.begin():
            transaction = PostgresTransaction(connection)
            transaction.catalog = _JoinsBeforeLockCatalog(connection, self._join_once)
            yield transaction

    async def _join_once(self) -> None:
        join, self._join = self._join, None
        if join is not None:
            await join()


async def test_앞_결과를_지우는_사이에_지식베이스가_늘어도_채우지_않는_버전의_앞_결과는_남는다(
    pipeline: Pipeline,
) -> None:
    document_id = await _embedding_rejected_document(pipeline)
    before = await _state(pipeline, document_id, pipeline.version.id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET embedding_model = '다른/모델' WHERE id = :id"),
            {"id": pipeline.knowledge_base.id},
        )
    await _reingest(pipeline, document_id)
    job = await pipeline.claim()

    async def join() -> None:
        await pipeline.add_knowledge_base("새 곳", pipeline.group)

    unit_of_work = _JoinsBeforeLockUnitOfWork(pipeline.engine, join)
    await process_job(pipeline.deps(unit_of_work=unit_of_work), job)

    after = await _state(pipeline, document_id, pipeline.version.id)
    assert after == before, f"남아야 하는 앞 결과가 이렇게 됐다: {after}"
