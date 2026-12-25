"""맞추기 작업의 네 가지 일(group-kb 명세 "맞추기 작업", 티켓 04).

작업 하나가 지식베이스 하나의 색인을 그 지식베이스에 지금 든 그룹에 맞춘다. 벡터 색인 만들기, 색인
상태가 없는 문서에 색인 작업 넣기, 소속 밖 그룹의 조각 지우기, 물러난 버전 비우기를 차례로 한다.
묶음 크기를 작게 넣어 묶음이 여럿 도는 모양을 만들고, 시험은 시간을 재지 않는다.
"""

from contextlib import AbstractAsyncContextManager
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.interleaving import FailingCommitUnitOfWork
from tests.support.pipeline import Pipeline
from tests.support.reconcile_world import (
    add_document,
    chunk_count,
    claim_reconcile,
    has_index,
    queued_index_job_documents,
    reconcile_deps,
    save_state,
    version_without_index,
    write_chunks,
)

from rag_engine.app.reconcile_knowledge_base import ReconcileCounts, run_reconcile
from rag_engine.domain.entities import IndexStateStatus, IndexVersion, IndexVersionStatus
from rag_engine.domain.errors import AttemptLostError, ErrorCode, TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork


async def _reconcile(
    pipeline: Pipeline, *, document_batch: int = 500, chunk_batch: int = 1000
) -> ReconcileCounts:
    job = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    deps = reconcile_deps(pipeline, document_batch=document_batch, chunk_batch=chunk_batch)
    return await run_reconcile(deps, job)


async def _remove_group(pipeline: Pipeline, group_id: UUID) -> None:
    """지식베이스에서 그룹을 뺀다. 그룹 소속 요청이 하는 일이고, 이 시험에는 그 요청이 없다."""
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "DELETE FROM knowledge_base_groups"
                " WHERE knowledge_base_id = :knowledge_base AND group_id = :group"
            ),
            {"knowledge_base": pipeline.knowledge_base.id, "group": group_id},
        )


class _FailsOnBegin:
    """`nth`번째 `begin()`만 일시 실패로 터뜨리고 나머지는 실제 작업 단위에 맡긴다. 묶음 사이에서
    작업자가 끊긴 모양을 만든다."""

    def __init__(self, inner: UnitOfWork, nth: int) -> None:
        self._inner = inner
        self._nth = nth
        self._calls = 0

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        self._calls += 1
        if self._calls == self._nth:
            raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "시험용 일시 실패")
        return self._inner.begin()


# 첫째 일 ----------------------------------------------------------------------------------


async def test_색인이_없는_살아_있는_버전에만_벡터_색인을_만든다(pipeline: Pipeline) -> None:
    building = await version_without_index(pipeline, IndexVersionStatus.BUILDING)
    retired = await version_without_index(pipeline, IndexVersionStatus.RETIRED)

    counts = await _reconcile(pipeline)

    assert counts.vector_indexes_created == 1
    assert await has_index(pipeline, building)
    assert not await has_index(pipeline, retired)
    # 다시 돌려도 이미 있는 색인은 만들지 않는다.
    assert (await _reconcile(pipeline)).vector_indexes_created == 0


async def test_지식베이스가_삭제됐으면_벡터_색인도_색인_작업도_만들지_않는다(
    pipeline: Pipeline,
) -> None:
    await add_document(pipeline, pipeline.group, "가.docx")
    job = await claim_reconcile(pipeline, new_id())

    counts = await run_reconcile(reconcile_deps(pipeline), job)

    assert not counts.knowledge_base_found
    assert counts.vector_indexes_created == counts.index_jobs_enqueued == counts.chunks_deleted == 0
    assert await queued_index_job_documents(pipeline) == []


# 둘째 일 ----------------------------------------------------------------------------------


async def test_색인_상태가_없는_문서마다_색인_작업을_넣는다(pipeline: Pipeline) -> None:
    documents = [await add_document(pipeline, pipeline.group, f"{n}.docx") for n in range(5)]
    failed = await add_document(pipeline, pipeline.group, "실패.docx")
    await save_state(pipeline, failed, pipeline.version, IndexStateStatus.FAILED)
    outside = await pipeline.add_group("밖")
    await add_document(pipeline, outside, "밖.docx")

    # 묶음이 둘 크기라 세 묶음으로 나눠 훑는다.
    counts = await _reconcile(pipeline, document_batch=2)

    expected = sorted(document.id for document in documents)
    assert counts.index_jobs_enqueued == 5
    assert await queued_index_job_documents(pipeline) == expected


async def test_이미_색인_작업이_대기_중인_문서에는_작업을_더_넣지_않는다(
    pipeline: Pipeline,
) -> None:
    waiting = await add_document(pipeline, pipeline.group, "대기.docx")
    fresh = await add_document(pipeline, pipeline.group, "새.docx")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(waiting.id, new_id(), pipeline.clock[0])

    counts = await _reconcile(pipeline)

    assert counts.index_jobs_enqueued == 1
    assert await queued_index_job_documents(pipeline) == sorted([waiting.id, fresh.id])


async def test_묶음_사이에서_멈춰도_다시_돌면_남은_문서만_넣는다(pipeline: Pipeline) -> None:
    documents = [await add_document(pipeline, pipeline.group, f"{n}.docx") for n in range(5)]
    job = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    # 첫째 일이 `begin()` 한 번, 둘째 일의 첫 묶음이 두 번째, 둘째 묶음이 세 번째다.
    interrupted = _FailsOnBegin(pipeline.unit_of_work, nth=3)

    with pytest.raises(TransientFailure):
        await run_reconcile(
            reconcile_deps(pipeline, unit_of_work=interrupted, document_batch=2), job
        )

    # 커밋한 첫 묶음의 문서 둘은 작업이 이미 들어 있다.
    assert len(await queued_index_job_documents(pipeline)) == 2

    counts = await run_reconcile(reconcile_deps(pipeline, document_batch=2), job)

    assert counts.index_jobs_enqueued == 3
    assert await queued_index_job_documents(pipeline) == sorted(d.id for d in documents)


async def test_묶음의_커밋_전에_일시_실패하면_그_묶음은_남지_않고_다시_돌면_넣는다(
    pipeline: Pipeline,
) -> None:
    documents = [await add_document(pipeline, pipeline.group, f"{n}.docx") for n in range(5)]
    job = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    # 둘째 묶음(세 번째 작업 단위)이 작업을 넣은 뒤 커밋하지 못한다.
    failing = FailingCommitUnitOfWork(pipeline.unit_of_work, fail_on=3)

    with pytest.raises(TransientFailure):
        await run_reconcile(reconcile_deps(pipeline, unit_of_work=failing, document_batch=2), job)

    queued = await queued_index_job_documents(pipeline)
    assert len(queued) == 2, f"끊긴 뒤 대기 작업이 {len(queued)}개 남았다"

    counts = await run_reconcile(reconcile_deps(pipeline, document_batch=2), job)

    assert counts.index_jobs_enqueued == 3
    assert await queued_index_job_documents(pipeline) == sorted(d.id for d in documents)


# 셋째 일 ----------------------------------------------------------------------------------


async def test_지식베이스에서_빠진_그룹의_조각을_묶음씩_지운다(pipeline: Pipeline) -> None:
    leaving = await pipeline.add_group("빠질 그룹")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(
            pipeline.knowledge_base.id, leaving.id
        )
    staying_document = await add_document(pipeline, pipeline.group, "남음.docx")
    leaving_document = await add_document(pipeline, leaving, "빠짐.docx")
    for document in (staying_document, leaving_document):
        await save_state(pipeline, document, pipeline.version, IndexStateStatus.INDEXED)
    await write_chunks(pipeline, staying_document, pipeline.version, 3)
    await write_chunks(pipeline, leaving_document, pipeline.version, 5)
    await _remove_group(pipeline, leaving.id)

    # 조각 묶음이 둘 크기라 2, 2, 1개씩 지우고, 한 조각도 못 지운 빈 묶음에서 멈춘다.
    counts = await _reconcile(pipeline, chunk_batch=2)

    assert counts.chunks_deleted == 5
    assert await chunk_count(pipeline, leaving_document) == 0
    assert await chunk_count(pipeline, staying_document) == 3
    # 빠진 그룹의 문서는 이제 지식베이스에 속하지 않으므로 색인 작업도 넣지 않는다.
    assert await queued_index_job_documents(pipeline) == []


async def test_조각을_묶음씩_지우다_멈춰도_다시_돌면_남은_조각만_지운다(
    pipeline: Pipeline,
) -> None:
    leaving = await pipeline.add_group("빠질 그룹")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(
            pipeline.knowledge_base.id, leaving.id
        )
    leaving_document = await add_document(pipeline, leaving, "빠짐.docx")
    await save_state(pipeline, leaving_document, pipeline.version, IndexStateStatus.INDEXED)
    await write_chunks(pipeline, leaving_document, pipeline.version, 5)
    await _remove_group(pipeline, leaving.id)
    job = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    # 첫째 일이 `begin()` 한 번, 둘째 일(훑을 문서 없음)이 두 번째, 셋째 일의 첫 묶음이 세 번째,
    # 둘째 묶음이 네 번째다.
    interrupted = _FailsOnBegin(pipeline.unit_of_work, nth=4)

    with pytest.raises(TransientFailure):
        await run_reconcile(reconcile_deps(pipeline, unit_of_work=interrupted, chunk_batch=2), job)

    # 커밋한 첫 묶음의 조각 둘은 이미 지워졌다.
    assert await chunk_count(pipeline, leaving_document) == 3

    counts = await run_reconcile(reconcile_deps(pipeline, chunk_batch=2), job)

    assert counts.chunks_deleted == 3
    assert await chunk_count(pipeline, leaving_document) == 0


# 넷째 일 ----------------------------------------------------------------------------------


async def _retired_with_chunks(pipeline: Pipeline) -> IndexVersion:
    retired = await version_without_index(pipeline, IndexVersionStatus.RETIRED)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.create_version_index(retired)
    document = await add_document(pipeline, pipeline.group, "옛.docx")
    await write_chunks(pipeline, document, retired, 3)
    return retired


async def test_물러난_버전의_색인과_조각을_비운다(pipeline: Pipeline) -> None:
    retired = await _retired_with_chunks(pipeline)

    counts = await _reconcile(pipeline, chunk_batch=2)

    assert counts.versions_cleaned == 1
    assert not await has_index(pipeline, retired)


@pytest.mark.parametrize(
    "knowledge_base_id", [None, new_id()], ids=["주인_없음", "삭제된_지식베이스"]
)
async def test_지식베이스가_없어도_물러난_버전은_비운다(
    pipeline: Pipeline, knowledge_base_id: UUID | None
) -> None:
    retired = await _retired_with_chunks(pipeline)
    job = await claim_reconcile(pipeline, knowledge_base_id)

    counts = await run_reconcile(reconcile_deps(pipeline), job)

    assert not counts.knowledge_base_found
    assert counts.versions_cleaned == 1
    assert not await has_index(pipeline, retired)


# 작업 담당 기록 ---------------------------------------------------------------------------


async def test_작업_담당_기록을_잃은_맞추기_작업은_아무것도_남기지_않는다(
    pipeline: Pipeline,
) -> None:
    await add_document(pipeline, pipeline.group, "가.docx")
    claimed = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    # 기한이 끝나 다른 작업자가 가져간 것처럼 시도 횟수를 올린다.
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE jobs SET attempts = attempts + 1 WHERE id = :id"), {"id": claimed.id}
        )

    with pytest.raises(AttemptLostError):
        await run_reconcile(reconcile_deps(pipeline), claimed)

    assert await queued_index_job_documents(pipeline) == []
