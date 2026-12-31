"""문서나 원천을 지우고 복구하는 일이 재색인과 겹쳐도 둘 다 끝나는지 본다(qdrant-search 09, 명세
"서로를 기다리지 않음"과 "재색인 시작과 문서 삭제"). 조각을 고쳐 반영 대기 표시를 남기는 일이 버전이
물러나는 세 자리와 겹쳐도 둘 다 끝나고 물러난 버전에 표시가 남지 않는지도 본다(qdrant-search 10,
장면 "물러난 버전의 표시").

실제 테스트 PostgreSQL 위에서 한쪽을 작업 단위 가운데에 멈춰 두고 다른 쪽을 시작한다. 잠그는 차례를
어긴 것은 `tests/support/lock_order.py`가 이 시험들에서도 함께 본다.
"""

import asyncio
import inspect
from collections.abc import Coroutine
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from functools import cache
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import run_cleanup_at
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.gates import Gate, GatedUnitOfWork, Point
from tests.support.interleaving import rejecting_embedder_for
from tests.support.pipeline import LEASE_SECONDS, MAX_UPLOAD_BYTES, Pipeline
from tests.support.reconcile_world import claim_reconcile, reconcile_deps
from tests.support.reindex import (
    MOMENT_SECONDS,
    outcome_of,
    set_chunk_tokens,
    start,
    start_until_blocked,
)
from tests.support.search_copy_marks import clear_marks, marked, marks_on_retired

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app.add_knowledge_base_group import add_knowledge_base_group
from rag_engine.app.delete_document import delete_document
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.delete_source import delete_source_documents, request_source_deletion
from rag_engine.app.index_document import index_document
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.app.reconcile_knowledge_base import run_reconcile
from rag_engine.app.reindex import start_reindex
from rag_engine.app.reingest_failed_documents import reingest_failed_documents
from rag_engine.app.remove_knowledge_base_group import remove_knowledge_base_group
from rag_engine.app.restore_source import request_source_restoration, restore_source_documents
from rag_engine.domain.entities import (
    IndexState,
    IndexStateStatus,
    IndexVersionStatus,
    Job,
    Source,
    SourceKind,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork
from rag_engine.worker.processing import process_job, run_once

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

RETENTION_DAYS = 30
LATER = NOW + timedelta(days=1)


# 저장한 DOCX 에는 만든 시각이 들어가 같은 글이어도 바이트가 달라질 수 있다. 다시 올리는 장면이
# 내용이 바뀐 수집의 길로 새지 않게 제목마다 한 번만 만든다.
@cache
def _docx(title: str) -> bytes:
    return docx_bytes(title, "연차휴가는 입사 일 년 뒤부터 발생한다.")


async def _source(pipeline: Pipeline, name: str) -> Source:
    source = Source(new_id(), name, SourceKind.PUSH, NOW)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.create_source(source)
    return source


async def _ingest(
    pipeline: Pipeline,
    key: str,
    *,
    source: Source | None = None,
    group_id: UUID | None = None,
    updated_at: datetime | None = None,
    unit_of_work: UnitOfWork | None = None,
) -> UUID:
    result = await ingest_document(
        unit_of_work or pipeline.unit_of_work,
        pipeline.blob_store,
        IngestRequest(
            filename=key,
            data=_docx(key),
            key=None,
            group=group_id,
            metadata={},
            updated_at=updated_at,
            source=None if source is None else source.name,
        ),
        request_id=new_id(),
        now=NOW,
        max_upload_bytes=MAX_UPLOAD_BYTES,
    )
    return result.document_id


async def _work(pipeline: Pipeline) -> None:
    """대기 중인 작업을 종류와 상관없이 모두 돌린다."""
    await run_once(pipeline.deps(), worker_id="worker-work", lease_seconds=LEASE_SECONDS)


async def _claimed(pipeline: Pipeline, document_id: UUID) -> Job:
    """대기 중인 작업 가운데 `document_id`의 색인 작업을 꺼낸다. 다른 작업은 먼저 돌린다."""
    while True:
        job = await pipeline.claim()
        if job.document_id == document_id:
            return job
        await index_document(pipeline.deps(), job)


async def _status_and_state(
    pipeline: Pipeline, knowledge_base_id: UUID, version_id: UUID, document_id: UUID
) -> tuple[IndexVersionStatus, IndexStateStatus | None]:
    async with pipeline.unit_of_work.begin() as transaction:
        versions = await transaction.catalog.list_index_versions(knowledge_base_id)
        state = await transaction.index.get_state(document_id, version_id)
    found = next(version for version in versions if version.id == version_id)
    return found.status, None if state is None else state.status


async def _finish(task: "asyncio.Task[object]") -> None:
    """태스크가 끝나기를 기다리고, 시간 안에 끝나지 않으면 취소한 뒤 끝나기를 기다린다.
    결과와 예외는 부른 쪽이 읽는다."""
    await asyncio.wait([task], timeout=MOMENT_SECONDS)
    task.cancel()  # 이미 끝난 태스크에는 아무 일도 하지 않는다
    await asyncio.wait([task])


async def _overlap(
    pipeline: Pipeline,
    gate: Gate,
    first: Coroutine[object, object, object],
    second: Coroutine[object, object, object],
) -> None:
    """`first`가 관문에 멈춘 동안 `second`를 시작해 행 잠금을 기다리게 한 뒤 풀어, 둘 다 끝나는지
    본다. 서로를 기다리면 PostgreSQL 이 한쪽을 취소해 실패가 된다."""
    running = asyncio.create_task(first)
    other: asyncio.Task[object] | None = None
    try:
        await asyncio.wait_for(gate.reached.wait(), timeout=MOMENT_SECONDS)
        other = await start_until_blocked(pipeline.engine, second)
        assert not other.done(), "겹치지 않았다. 둘째가 잠금을 기다리지 않고 끝났다"
    finally:
        # 앞의 단언이 실패해도 관문을 풀고 두 태스크가 끝난 뒤에 나가, 잠금을 쥔 태스크가 시험의
        # 뒷정리와 겹치지 않게 한다.
        gate.release.set()
        await _finish(running)
        if other is not None:
            await _finish(other)
        elif inspect.getcoroutinestate(second) == inspect.CORO_CREATED:
            second.close()  # 시작하기 전에 실패했다
    assert other is not None
    results = await asyncio.gather(running, other, return_exceptions=True)
    assert [outcome_of(result) for result in results] == ["성공", "성공"]


@dataclass(frozen=True, slots=True)
class _Switching:
    """재색인이 만드는 중인 버전에 마지막 문서 하나만 남은 세계. 그 문서의 색인 작업이 끝나면 버전이
    바뀐다."""

    building_id: UUID
    last_job: Job
    other_id: UUID


async def _about_to_switch(pipeline: Pipeline, *, other_source: Source | None = None) -> _Switching:
    other = await _ingest(pipeline, "휴가.docx", source=other_source)
    last = await _ingest(pipeline, "규정.docx")
    await _work(pipeline)
    started = await start(pipeline)
    await reflect(pipeline)
    last_job = await _claimed(pipeline, last)
    if await _has_queued_job(pipeline, other):
        await index_document(pipeline.deps(), await pipeline.claim())
    return _Switching(started.index_version_id, last_job, other)


async def _has_queued_job(pipeline: Pipeline, document_id: UUID) -> bool:
    return "queued" in await pipeline.job_statuses(document_id)


async def _assert_switched(pipeline: Pipeline, building_id: UUID) -> None:
    async with pipeline.unit_of_work.begin() as transaction:
        version = await transaction.catalog.get_index_version(building_id)
    assert version is not None
    assert version.status is IndexVersionStatus.CURRENT


async def _switch(pipeline: Pipeline, world: _Switching, gate: Gate | None = None) -> None:
    unit_of_work = None if gate is None else GatedUnitOfWork(pipeline.engine, gate)
    await index_document(pipeline.deps(unit_of_work=unit_of_work), world.last_job)


@pytest.mark.parametrize("first", ["전환", "삭제"])
async def test_문서_삭제와_버전_전환이_겹쳐도_둘_다_끝난다(pipeline: Pipeline, first: str) -> None:
    world = await _about_to_switch(pipeline)

    async def delete(gate: Gate | None = None) -> None:
        unit_of_work = (
            pipeline.unit_of_work if gate is None else GatedUnitOfWork(pipeline.engine, gate)
        )
        await delete_document(unit_of_work, "휴가.docx", source_name=None, now=NOW)

    if first == "전환":
        gate = Gate("after_switch")
        await _overlap(pipeline, gate, _switch(pipeline, world, gate), delete())
    else:
        gate = Gate("after_archive")
        await _overlap(pipeline, gate, delete(gate), _switch(pipeline, world))
    await reflect(pipeline)

    await _assert_switched(pipeline, world.building_id)


@pytest.mark.parametrize("first", ["전환", "원천 삭제"])
async def test_원천_삭제와_버전_전환이_겹쳐도_둘_다_끝난다(pipeline: Pipeline, first: str) -> None:
    source = await _source(pipeline, "지울 원천")
    world = await _about_to_switch(pipeline, other_source=source)
    await request_source_deletion(pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW)
    job = await pipeline.claim("worker-delete")

    async def delete(gate: Gate | None = None) -> None:
        unit_of_work = (
            pipeline.unit_of_work if gate is None else GatedUnitOfWork(pipeline.engine, gate)
        )
        await delete_source_documents(unit_of_work, job)

    if first == "전환":
        gate = Gate("after_switch")
        await _overlap(pipeline, gate, _switch(pipeline, world, gate), delete())
    else:
        gate = Gate("after_archive")
        await _overlap(pipeline, gate, delete(gate), _switch(pipeline, world))
    await reflect(pipeline)

    await _assert_switched(pipeline, world.building_id)


async def _delete_source_now(pipeline: Pipeline, source: Source) -> None:
    """원천 삭제를 요청하고 그 작업까지 끝낸다. 작업이 남아 있으면 복구 요청이 거절된다."""
    await request_source_deletion(pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW)
    await _work(pipeline)


async def _restoration_job(pipeline: Pipeline, source: Source) -> Job:
    await request_source_restoration(
        pipeline.unit_of_work,
        source.name,
        request_id=new_id(),
        now=NOW,
        retention_days=RETENTION_DAYS,
    )
    return await pipeline.claim("worker-restore")


@pytest.mark.parametrize("first", ["전환", "원천 복구"])
async def test_원천_복구와_버전_전환이_겹쳐도_둘_다_끝난다(pipeline: Pipeline, first: str) -> None:
    source = await _source(pipeline, "지운 원천")
    removed = await _ingest(pipeline, "휴가.docx", source=source)
    last = await _ingest(pipeline, "규정.docx")
    await _work(pipeline)
    await _delete_source_now(pipeline, source)
    started = await start(pipeline)
    await reflect(pipeline)
    world = _Switching(started.index_version_id, await _claimed(pipeline, last), removed)
    job = await _restoration_job(pipeline, source)

    async def restore(gate: Gate | None = None) -> None:
        unit_of_work = (
            pipeline.unit_of_work if gate is None else GatedUnitOfWork(pipeline.engine, gate)
        )
        await restore_source_documents(unit_of_work, job, lambda: NOW)

    if first == "전환":
        gate = Gate("after_switch")
        await _overlap(pipeline, gate, _switch(pipeline, world, gate), restore())
    else:
        gate = Gate("after_restore")
        await _overlap(pipeline, gate, restore(gate), _switch(pipeline, world))

    # 복구가 넣은 색인 작업까지 돌린 뒤에 본다.
    await _work(pipeline)
    await _assert_switched(pipeline, world.building_id)


async def test_남은_대기를_지우는_색인_작업과_원천_삭제가_겹쳐도_둘_다_끝난다(
    pipeline: Pipeline,
) -> None:
    # 색인 작업의 문서는 `영업` 그룹이고 그 그룹은 첫 지식베이스만 든다. 나중에 만든 "인사"는 원천의
    # 문서가 든 그룹을 들고, 색인 작업의 문서의 '대기'가 남아 있다. 원천 삭제는 둘을 ID 차례로
    # 잠그고, 색인 작업은 "인사"의 '대기'를 지운 뒤 첫 지식베이스의 앞 결과를 지운다.
    sales = await pipeline.add_group("영업")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(pipeline.knowledge_base.id, sales.id)
    source = await _source(pipeline, "지울 원천")
    await _ingest(pipeline, "휴가.docx", source=source)
    document_id = await _ingest(pipeline, "규정.docx", group_id=sales.id)
    await _work(pipeline)
    joining, _ = await pipeline.add_knowledge_base("인사", pipeline.group)
    building = await start_reindex(
        pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        joining.id,
        request_id=new_id(),
        now=NOW,
    )
    async with pipeline.unit_of_work.begin() as transaction:
        for version_id, status, error_code in (
            (building.index_version_id, IndexStateStatus.PENDING, None),
            (pipeline.version.id, IndexStateStatus.FAILED, ErrorCode.PARSE_FAILED),
        ):
            await transaction.index.save_state(
                IndexState(
                    document_id=document_id,
                    index_version_id=version_id,
                    status=status,
                    chunk_count=0,
                    built_content_hash=None,
                    error_code=error_code,
                    updated_at=NOW,
                )
            )
        await transaction.jobs.enqueue(document_id, new_id(), NOW)
    indexing = await _claimed(pipeline, document_id)
    await request_source_deletion(pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW)
    deletion = await pipeline.claim("worker-delete")
    gate = Gate("after_state_delete")

    await _overlap(
        pipeline,
        gate,
        index_document(
            pipeline.deps(unit_of_work=GatedUnitOfWork(pipeline.engine, gate)), indexing
        ),
        delete_source_documents(pipeline.unit_of_work, deletion),
    )


async def test_지식베이스_삭제와_물러난_버전에도_조각이_남은_문서의_삭제가_겹쳐도_둘_다_끝난다(
    pipeline: Pipeline,
) -> None:
    # "인사"는 재색인을 한 번 해 물러난 버전과 현재 버전에 모두 조각이 있고, 그룹을 뺀 뒤 맞추기가
    # 아직 돌지 않았다. 문서 삭제는 "인사"를 잠그지 않고 두 버전 행을 ID 차례로 잡는다.
    other = await pipeline.add_group("영업")
    joining, first_version = await pipeline.add_knowledge_base("인사", other)
    document_id = await _ingest(pipeline, "휴가.docx", group_id=other.id)
    await _work(pipeline)
    await start_reindex(
        pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        joining.id,
        request_id=new_id(),
        now=NOW,
    )
    # 작업자(`_work`)는 작업을 마친 뒤 물러난 버전의 조각을 지운다. 그 조각이 남은 때를 보려고 색인
    # 작업만 부른다.
    await index_document(pipeline.deps(), await pipeline.claim())
    await reflect(pipeline)
    assert await pipeline.chunk_texts(document_id, first_version)
    await remove_knowledge_base_group(
        pipeline.unit_of_work, joining.id, other.id, request_id=new_id(), now=NOW
    )
    gate = Gate("before_knowledge_base_delete")

    await _overlap(
        pipeline,
        gate,
        delete_knowledge_base(
            GatedUnitOfWork(pipeline.engine, gate), joining.id, request_id=new_id(), now=NOW
        ),
        delete_document(pipeline.unit_of_work, "휴가.docx", source_name=None, now=NOW),
    )


async def test_남은_조각의_버전을_쥔_재색인_시작과_원천_삭제가_겹쳐도_둘_다_끝난다(
    pipeline: Pipeline,
) -> None:
    # 원천 삭제는 둘째 문서의 조각이 남은 "인사"의 버전 행을 잡아야 하고, "인사"의 재색인 시작은 그
    # 버전 행을 쥔 채 작업을 넣고 커밋 전에 멈춘다.
    source = await _source(pipeline, "지울 원천")
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    await _ingest(pipeline, "휴가.docx", source=source)
    await _ingest(pipeline, "규정.docx", source=source, group_id=other.id)
    await _work(pipeline)
    await request_source_deletion(pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW)
    job = await pipeline.claim("worker-delete")
    await remove_knowledge_base_group(
        pipeline.unit_of_work, joining.id, other.id, request_id=new_id(), now=NOW
    )
    gate = Gate("after_enqueue_missing")

    await _overlap(
        pipeline,
        gate,
        start_reindex(
            GatedUnitOfWork(pipeline.engine, gate),
            PostgresIndexMaintenance(pipeline.engine),
            pipeline.search_copy,
            compute_index_elements,
            joining.id,
            request_id=new_id(),
            now=NOW,
        ),
        delete_source_documents(pipeline.unit_of_work, job),
    )


async def _join(pipeline: Pipeline, knowledge_base_id: UUID) -> None:
    await add_knowledge_base_group(
        pipeline.unit_of_work, knowledge_base_id, pipeline.group.id, request_id=new_id(), now=NOW
    )


async def test_남은_조각이_서로_엇갈린_문서_둘을_함께_지워도_둘_다_끝난다(
    pipeline: Pipeline,
) -> None:
    # 두 지식베이스가 서로 상대 문서의 그룹을 뺐고 맞추기가 아직 돌지 않아, 저마다 상대 문서의
    # 조각이 남았다. 두 삭제는 서로 다른 지식베이스를 잠그고 두 버전 행을 모두 잡는다.
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(joining.id, pipeline.group.id)
        await transaction.catalog.add_group_to_knowledge_base(pipeline.knowledge_base.id, other.id)
    await _ingest(pipeline, "휴가.docx")
    await _ingest(pipeline, "규정.docx", group_id=other.id)
    await _work(pipeline)
    for knowledge_base_id, group_id in (
        (joining.id, pipeline.group.id),
        (pipeline.knowledge_base.id, other.id),
    ):
        await remove_knowledge_base_group(
            pipeline.unit_of_work, knowledge_base_id, group_id, request_id=new_id(), now=NOW
        )
    gate = Gate("after_version_lock")

    await _overlap(
        pipeline,
        gate,
        delete_document(
            GatedUnitOfWork(pipeline.engine, gate), "휴가.docx", source_name=None, now=NOW
        ),
        delete_document(pipeline.unit_of_work, "규정.docx", source_name=None, now=NOW),
    )


async def test_삭제_도중에_그룹을_넣고_재색인해도_맡은_작업_없는_대기가_남지_않는다(
    pipeline: Pipeline,
) -> None:
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    document_id = await _ingest(pipeline, "휴가.docx")
    await _work(pipeline)
    gate = Gate("before_archive")
    deleting = asyncio.create_task(
        delete_document(
            GatedUnitOfWork(pipeline.engine, gate), "휴가.docx", source_name=None, now=NOW
        )
    )
    try:
        await asyncio.wait_for(gate.reached.wait(), timeout=MOMENT_SECONDS)

        # 삭제는 "인사"를 잠그지 않았고, 재색인은 커밋 전의 문서를 살아 있는 것으로 읽는다.
        await _join(pipeline, joining.id)
        started = await start_reindex(
            pipeline.unit_of_work,
            PostgresIndexMaintenance(pipeline.engine),
            pipeline.search_copy,
            compute_index_elements,
            joining.id,
            request_id=new_id(),
            now=NOW,
        )
    finally:
        gate.release.set()
        await _finish(deleting)
    await deleting

    # 삭제는 잠그지 않은 지식베이스를 새로 잠그지 않고, 남은 '대기'를 색인 작업에 맡긴다.
    building_id = started.index_version_id
    assert await _status_and_state(pipeline, joining.id, building_id, document_id) == (
        IndexVersionStatus.BUILDING,
        IndexStateStatus.PENDING,
    )
    assert (await pipeline.job_statuses(document_id))[-1] == "queued"
    await _work(pipeline)
    assert await _status_and_state(pipeline, joining.id, building_id, document_id) == (
        IndexVersionStatus.CURRENT,
        None,
    )


@pytest.mark.parametrize(
    "point", ["after_archive", "after_restore"], ids=["원천 삭제", "원천 복구"]
)
async def test_묶음을_옮기는_중에_그룹을_새로_든_지식베이스에는_옮기는_작업이_쓰지_않는다(
    pipeline: Pipeline, point: Point
) -> None:
    restoring = point == "after_restore"
    source = await _source(pipeline, "원천")
    await _ingest(pipeline, "휴가.docx", source=source)
    last = await _ingest(pipeline, "규정.docx", source=source)
    await _work(pipeline)
    other = await pipeline.add_group("영업")
    joining, version = await pipeline.add_knowledge_base("인사", other)
    gate = Gate(point)
    unit_of_work = GatedUnitOfWork(pipeline.engine, gate)
    if restoring:
        await _delete_source_now(pipeline, source)
        job = await _restoration_job(pipeline, source)
        moving = asyncio.create_task(restore_source_documents(unit_of_work, job, lambda: NOW))
    else:
        await request_source_deletion(
            pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW
        )
        job = await pipeline.claim("worker-delete")
        moving = asyncio.create_task(delete_source_documents(unit_of_work, job))
    try:
        await asyncio.wait_for(gate.reached.wait(), timeout=MOMENT_SECONDS)

        # 앞 문서의 조각을 고친 뒤에 "인사"가 그 그룹을 든다. 뒤 문서는 "인사"를 새로 잠그지 않는다.
        await _join(pipeline, joining.id)
    finally:
        gate.release.set()
        await _finish(moving)
    await moving

    async with pipeline.unit_of_work.begin() as transaction:
        written = await transaction.index.get_state(last, version.id)
    assert written is None
    if restoring:
        # 복구한 문서는 새로 든 지식베이스를 그 문서의 색인 작업이 채운다.
        assert (await pipeline.job_statuses(last))[-1] == "queued"
        await _work(pipeline)
        async with pipeline.unit_of_work.begin() as transaction:
            state = await transaction.index.get_state(last, version.id)
        assert state is not None
        assert state.status is IndexStateStatus.INDEXED


async def test_모두_다시_수집과_문서_삭제가_겹쳐도_서로를_기다리지_않는다(
    pipeline: Pipeline,
) -> None:
    """한 묶음의 뒤쪽 문서를 지우는 중에 '모두 다시 수집'이 온다. 앞 문서를 잠그며 지식베이스 행까지
    잡으면, 삭제는 그 지식베이스를 기다리고 요청은 지우는 문서를 기다려 한쪽이 취소된다."""
    first = await _ingest(pipeline, "가.docx")
    second = await _ingest(pipeline, "나.docx")
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE documents SET status = 'failed', error_code = 'parse_failed'")
        )
        await connection.execute(sa.text("DELETE FROM jobs"))
    gate = Gate("before_knowledge_base_lock")
    gated = GatedUnitOfWork(pipeline.engine, gate)

    await _overlap(
        pipeline,
        gate,
        delete_document(gated, "나.docx", source_name=None, now=NOW),
        reingest_failed_documents(pipeline.unit_of_work, request_id=new_id(), now=NOW),
    )

    assert "queued" in await pipeline.job_statuses(first)
    assert "queued" not in await pipeline.job_statuses(second)


def _overlapped(pipeline: Pipeline, gate: Gate | None) -> UnitOfWork:
    return pipeline.unit_of_work if gate is None else GatedUnitOfWork(pipeline.engine, gate)


# 아래 두 장면의 수집은 내용과 그룹이 같고 갱신일만 다르다. 지식베이스 행을 잠그지 않고 조각을
# 고치므로, 버전이 물러나는 일과 겹치는 것을 표시를 남기는 문장의 버전 행 잠금만이 막는다.


@pytest.mark.parametrize("first", ["전환", "갱신일만 바뀐 수집"])
async def test_갱신일만_바뀐_수집과_버전_전환이_겹쳐도_물러난_버전에_표시가_없다(
    pipeline: Pipeline, first: str
) -> None:
    world = await _about_to_switch(pipeline)
    await clear_marks(pipeline.engine)

    async def touch(gate: Gate | None = None) -> None:
        await _ingest(
            pipeline, "휴가.docx", updated_at=LATER, unit_of_work=_overlapped(pipeline, gate)
        )

    if first == "전환":
        gate = Gate("after_switch")
        await _overlap(pipeline, gate, _switch(pipeline, world, gate), touch())
        # 먼저 끝난 전환 뒤에 온 수집은 새 현재 버전에 표시를 남긴다.
        assert (world.other_id, world.building_id) in await marked(pipeline.engine)
    else:
        gate = Gate("after_chunk_copies")
        await _overlap(pipeline, gate, touch(gate), _switch(pipeline, world))
        # 먼저 끝난 수집이 새 버전에 표시를 남겨, 그것을 반영할 때까지 바뀌지 않는다.
        async with pipeline.unit_of_work.begin() as transaction:
            waiting = await transaction.catalog.get_index_version(world.building_id)
        assert waiting is not None and waiting.status is IndexVersionStatus.BUILDING
        assert (world.other_id, world.building_id) in await marked(pipeline.engine)
        await reflect(pipeline)

    await _assert_switched(pipeline, world.building_id)
    assert await marks_on_retired(pipeline.engine) == set()


@pytest.mark.parametrize("first", ["삭제", "갱신일만 바뀐 수집"])
async def test_갱신일만_바뀐_수집과_재색인_중인_지식베이스의_삭제가_겹쳐도_표시가_남지_않는다(
    pipeline: Pipeline, first: str
) -> None:
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    document_id = await _ingest(pipeline, "휴가.docx", group_id=other.id)
    await _ingest(pipeline, "규정.docx", group_id=other.id)
    await _work(pipeline)
    await set_chunk_tokens(pipeline)
    started = await start_reindex(
        pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        joining.id,
        request_id=new_id(),
        now=NOW,
    )
    # 문서 하나만 색인해, 나머지의 대기가 남아 만드는 중인 버전이 살아 있게 한다.
    await index_document(pipeline.deps(), await _claimed(pipeline, document_id))
    async with pipeline.unit_of_work.begin() as transaction:
        building = await transaction.catalog.get_index_version(started.index_version_id)
    assert building is not None and building.status is IndexVersionStatus.BUILDING
    assert await pipeline.chunk_texts(document_id, building)
    await clear_marks(pipeline.engine)

    async def touch(gate: Gate | None = None) -> None:
        await _ingest(
            pipeline,
            "휴가.docx",
            group_id=other.id,
            updated_at=LATER,
            unit_of_work=_overlapped(pipeline, gate),
        )

    def remove(gate: Gate | None = None) -> Coroutine[object, object, None]:
        return delete_knowledge_base(
            _overlapped(pipeline, gate), joining.id, request_id=new_id(), now=NOW
        )

    if first == "삭제":
        gate = Gate("after_knowledge_base_delete")
        await _overlap(pipeline, gate, remove(gate), touch())
    else:
        gate = Gate("after_chunk_copies")
        await _overlap(pipeline, gate, touch(gate), remove())

    assert await marked(pipeline.engine) == set()


@pytest.mark.parametrize("first", ["물러서기", "표시"])
async def test_표시를_남기는_일과_재색인을_물리는_일이_겹쳐도_물러난_버전에_표시가_없다(
    pipeline: Pipeline, first: str
) -> None:
    # 갱신일만 바뀐 수집은 색인에 실패한 문서를 다시 맡으며 지식베이스 행을 잠근다. 버전 행 잠금만
    # 남는 겹침을 보려고 조각의 복사 칸을 고치는 메서드를 바로 부른다.
    document_id = await _ingest(pipeline, "규정.docx")
    await _work(pipeline)
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    job = await _claimed(pipeline, document_id)
    rejecting = rejecting_embedder_for(
        pipeline.pool, [started.index_version_id], ErrorCode.EMBEDDING_REJECTED
    )
    await clear_marks(pipeline.engine)

    async def withdraw(gate: Gate | None = None) -> None:
        deps = pipeline.deps(unit_of_work=_overlapped(pipeline, gate), embedder_for=rejecting)
        await process_job(deps, job)

    async def touch(gate: Gate | None = None) -> None:
        async with _overlapped(pipeline, gate).begin() as transaction:
            document = await transaction.documents.get(document_id)
            assert document is not None
            await transaction.index.update_chunk_copies(replace(document, updated_at=LATER))

    if first == "물러서기":
        gate = Gate("after_retire")
        await _overlap(pipeline, gate, withdraw(gate), touch())
    else:
        gate = Gate("after_chunk_copies")
        await _overlap(pipeline, gate, touch(gate), withdraw())

    async with pipeline.unit_of_work.begin() as transaction:
        building = await transaction.catalog.get_index_version(started.index_version_id)
    assert building is not None and building.status is IndexVersionStatus.RETIRED
    assert await marks_on_retired(pipeline.engine) == set()
    assert (document_id, pipeline.version.id) in await marked(pipeline.engine)


@pytest.mark.parametrize("first", ["삭제", "맞추기"])
async def test_맞추기의_남은_조각_비우기와_문서_삭제가_겹쳐도_둘_다_끝난다(
    pipeline: Pipeline, first: str
) -> None:
    # 그룹을 뺀 뒤 맞추기가 아직 돌지 않았다. 문서 삭제는 "인사"를 잠그지 않고 그 버전 행만 잡은 뒤
    # 조각을 옮긴다. 맞추기가 조각 행을 버전 행보다 먼저 잠그면 둘이 서로를 기다린다.
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    await _ingest(pipeline, "휴가.docx", group_id=other.id)
    await _work(pipeline)
    await remove_knowledge_base_group(
        pipeline.unit_of_work, joining.id, other.id, request_id=new_id(), now=NOW
    )
    job = await claim_reconcile(pipeline, joining.id)
    gate = Gate("after_version_lock" if first == "삭제" else "after_leftover_delete")

    def deleting(at: Gate | None) -> Coroutine[object, object, object]:
        return delete_document(_overlapped(pipeline, at), "휴가.docx", source_name=None, now=NOW)

    def reconciling(at: Gate | None) -> Coroutine[object, object, object]:
        return run_reconcile(reconcile_deps(pipeline, unit_of_work=_overlapped(pipeline, at)), job)

    if first == "삭제":
        await _overlap(pipeline, gate, deleting(gate), reconciling(None))
    else:
        await _overlap(pipeline, gate, reconciling(gate), deleting(None))


def _reindexing(
    pipeline: Pipeline, gate: Gate | None, knowledge_base_id: UUID
) -> Coroutine[object, object, object]:
    return start_reindex(
        _overlapped(pipeline, gate),
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        knowledge_base_id,
        request_id=new_id(),
        now=NOW,
    )


@pytest.mark.parametrize("first", ["재색인 시작", "갱신일만 바뀐 수집"])
async def test_갱신일만_바뀐_수집과_재색인_시작이_겹쳐도_둘_다_끝난다(
    pipeline: Pipeline, first: str
) -> None:
    # 재색인 시작과 갱신일만 바뀐 수집은 같은 버전 행을 잡는다. 어느 쪽이 먼저여도 둘 다 끝난다.
    await _ingest(pipeline, "휴가.docx")
    await _work(pipeline)
    gate = Gate("after_enqueue_missing" if first == "재색인 시작" else "after_chunk_copies")

    def touching(at: Gate | None) -> Coroutine[object, object, object]:
        unit_of_work = _overlapped(pipeline, at)
        return _ingest(pipeline, "휴가.docx", updated_at=LATER, unit_of_work=unit_of_work)

    if first == "재색인 시작":
        reindex = _reindexing(pipeline, gate, pipeline.knowledge_base.id)
        await _overlap(pipeline, gate, reindex, touching(None))
    else:
        reindex = _reindexing(pipeline, None, pipeline.knowledge_base.id)
        await _overlap(pipeline, gate, touching(gate), reindex)


async def test_그룹을_바꾸는_수집과_남은_조각이_있는_지식베이스의_재색인_시작이_겹쳐도_끝난다(
    pipeline: Pipeline,
) -> None:
    # 문서의 그룹 "영업"이 "인사"에서 빠졌고 맞추기가 아직 돌지 않아 "인사"에 조각이 남았다. 그룹을
    # 바꾸는 수집은 "총무"의 조각을 지운 뒤 "인사"에 남은 조각의 그룹도 고친다. "인사"는 잠그지
    # 않는다.
    other = await pipeline.add_group("영업")
    leftover, _ = await pipeline.add_knowledge_base("인사", other)
    await pipeline.add_knowledge_base("총무", other)
    await _ingest(pipeline, "휴가.docx", group_id=other.id)
    await _work(pipeline)
    await remove_knowledge_base_group(
        pipeline.unit_of_work, leftover.id, other.id, request_id=new_id(), now=NOW
    )
    gate = Gate("after_enqueue_missing")

    await _overlap(
        pipeline,
        gate,
        _reindexing(pipeline, gate, leftover.id),
        _ingest(pipeline, "휴가.docx"),
    )


async def test_원천_정리와_남은_조각이_있는_지식베이스의_재색인_시작이_겹쳐도_끝난다(
    pipeline: Pipeline,
) -> None:
    # 원천 삭제 작업이 돌기 전에 보관 기간이 지나면 정리 작업이 살아 있는 문서째 지운다. 둘째
    # 문서의 그룹 "영업"은 "인사"에서 빠졌고 맞추기가 아직 돌지 않아 "인사"에 조각이 남았다. 재색인
    # 시작과 정리가 겹쳐도 둘 다 끝나는지 본다. 재색인 시작이 조각 표를 잠그지 않게 된 뒤
    # (qdrant-search 19)로는, 정리가 "인사"의 버전 행을 뒤늦게 새로 기다리게 고쳐도 이 장면은
    # 통과한다.
    source = await _source(pipeline, "인사 서버")
    other = await pipeline.add_group("영업")
    leftover, _ = await pipeline.add_knowledge_base("인사", other)
    await _ingest(pipeline, "휴가.docx", source=source)
    await _ingest(pipeline, "규정.docx", source=source, group_id=other.id)
    await _work(pipeline)
    await remove_knowledge_base_group(
        pipeline.unit_of_work, leftover.id, other.id, request_id=new_id(), now=NOW
    )
    await request_source_deletion(pipeline.unit_of_work, source.name, request_id=new_id(), now=NOW)
    gate = Gate("after_enqueue_missing")

    await _overlap(
        pipeline,
        gate,
        _reindexing(pipeline, gate, leftover.id),
        run_cleanup_at(pipeline, days_later=RETENTION_DAYS + 1),
    )
