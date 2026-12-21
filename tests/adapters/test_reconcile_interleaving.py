"""맞추기 작업이 다른 작업 단위와 엇갈리는 순간(group-kb 티켓 04, 명세 "맞추기 작업").

- 같은 지식베이스의 맞추기 작업 둘이 같은 버전의 벡터 색인을 함께 만들려 해도 뒤의 작업이 실패하지
  않고 색인은 하나뿐이다. 둘째 작업은 첫째 작업의 작업 단위가 끝나기를 지식베이스 행 잠금에서
  기다린 뒤 이미 만들어진 색인을 본다.
- 일시 실패한 맞추기 작업을 다시 예약하는 작업 단위와, 같은 지식베이스에 맞추기 작업을 넣는 아직
  커밋하지 않은 요청이 겹친다. 어느 쪽이 먼저여도 대기 중인 맞추기 작업은 하나이고 어느 쪽도
  유일성 위반으로 터지지 않는다. 다시 예약하는 쪽이 늦으면 그 작업은 실패로 끝나고 요청이 넣은
  작업이 남는다. 요청이 늦으면 다시 예약한 작업에 합쳐진다.
- 대기 작업에 합쳐지는 요청이 아직 커밋하지 않았으면 작업자는 그 행을 꺼내지 못하고, 커밋한 뒤에는
  새 요청의 ID를 단 그 작업을 꺼낸다.
- 다시 예약한 맞추기 작업을 작업자가 다시 꺼내 이어서 돌리면 남은 일을 마친다.
"""

import asyncio

import sqlalchemy as sa
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.reconcile_world import (
    claim_reconcile,
    has_index,
    reconcile_deps,
    version_without_index,
)
from tests.support.reindex import MOMENT_SECONDS, wait_for_lock_waiter

from rag_engine.app.job_failure import reschedule
from rag_engine.app.reconcile_knowledge_base import run_reconcile
from rag_engine.domain.entities import IndexVersionStatus, JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id


async def _reconcile_rows(pipeline: Pipeline) -> list[tuple[str, int]]:
    """맞추기 작업 행의 (상태, 시도 횟수)를 만든 순서로 낸다."""
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT status, attempts FROM jobs WHERE kind = 'reconcile_knowledge_base'"
                " ORDER BY id"
            )
        )
        return [(row.status, row.attempts) for row in rows]


async def test_두_맞추기_작업이_같은_버전의_색인을_함께_만들어도_뒤의_작업이_실패하지_않는다(
    pipeline: Pipeline,
) -> None:
    building = await version_without_index(pipeline, IndexVersionStatus.BUILDING)
    first_job = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    second_job = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    # 첫째 작업은 색인을 만들고 커밋하기 직전에 멈춘다. 그 작업 단위는 지식베이스 행 잠금을 쥔다.
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    first = asyncio.create_task(
        run_reconcile(reconcile_deps(pipeline, unit_of_work=pausing), first_job)
    )
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    second = asyncio.create_task(run_reconcile(reconcile_deps(pipeline), second_job))
    await wait_for_lock_waiter(pipeline, second)
    pausing.release.set()
    first_counts, second_counts = await asyncio.wait_for(
        asyncio.gather(first, second), timeout=MOMENT_SECONDS
    )

    assert first_counts.vector_indexes_created == 1
    assert second_counts.vector_indexes_created == 0
    assert await has_index(pipeline, building)


async def test_다시_예약이_커밋_전_맞추기_요청과_겹치면_작업은_실패로_끝나고_요청의_작업이_남는다(
    pipeline: Pipeline,
) -> None:
    running = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async def enqueue() -> None:
        async with pausing.begin() as transaction:
            await transaction.jobs.enqueue_reconcile(
                pipeline.knowledge_base.id, new_id(), pipeline.clock[0]
            )

    requesting = asyncio.create_task(enqueue())
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    rescheduling = asyncio.create_task(
        reschedule(pipeline.deps(), running, ErrorCode.DATABASE_UNAVAILABLE)
    )
    await wait_for_lock_waiter(pipeline, rescheduling)
    pausing.release.set()
    await asyncio.wait_for(requesting, timeout=MOMENT_SECONDS)
    outcome = await asyncio.wait_for(rescheduling, timeout=MOMENT_SECONDS)

    assert outcome.status is JobStatus.FAILED
    assert outcome.error_code is ErrorCode.DATABASE_UNAVAILABLE
    assert await _reconcile_rows(pipeline) == [("failed", 1), ("queued", 0)]


async def test_맞추기_요청이_커밋_전_다시_예약과_겹치면_다시_예약한_작업에_합쳐진다(
    pipeline: Pipeline,
) -> None:
    running = await claim_reconcile(pipeline, pipeline.knowledge_base.id)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    rescheduling = asyncio.create_task(
        reschedule(pipeline.deps(unit_of_work=pausing), running, ErrorCode.DATABASE_UNAVAILABLE)
    )
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    async def enqueue() -> None:
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.jobs.enqueue_reconcile(
                pipeline.knowledge_base.id, new_id(), pipeline.clock[0]
            )

    requesting = asyncio.create_task(enqueue())
    await wait_for_lock_waiter(pipeline, requesting)
    pausing.release.set()
    outcome = await asyncio.wait_for(rescheduling, timeout=MOMENT_SECONDS)
    await asyncio.wait_for(requesting, timeout=MOMENT_SECONDS)

    assert outcome.status is JobStatus.QUEUED
    assert await _reconcile_rows(pipeline) == [("queued", 1)]


async def test_합쳐진_대기_작업은_요청이_커밋하기_전에는_작업자가_꺼내지_못한다(
    pipeline: Pipeline,
) -> None:
    knowledge_base_id = pipeline.knowledge_base.id
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue_reconcile(knowledge_base_id, new_id(), pipeline.clock[0])
    new_request = new_id()
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async def merge() -> None:
        async with pausing.begin() as transaction:
            await transaction.jobs.enqueue_reconcile(
                knowledge_base_id, new_request, pipeline.clock[0]
            )

    merging = asyncio.create_task(merge())
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    # 합쳐 쓴 행은 요청의 작업 단위가 커밋할 때까지 잠겨 있어, 작업자의 꺼내기는 그 행을 건너뛴다.
    async with pipeline.unit_of_work.begin() as transaction:
        during = await transaction.jobs.claim("worker-2", pipeline.clock[0], LEASE_SECONDS)
    pausing.release.set()
    await asyncio.wait_for(merging, timeout=MOMENT_SECONDS)
    claimed = await pipeline.claim()

    assert during is None
    assert claimed.reconcile_knowledge_base_id == knowledge_base_id
    assert claimed.request_id == new_request


async def test_다시_예약한_맞추기_작업을_다시_꺼내_돌리면_남은_일을_마친다(
    pipeline: Pipeline,
) -> None:
    building = await version_without_index(pipeline, IndexVersionStatus.BUILDING)
    running = await claim_reconcile(pipeline, pipeline.knowledge_base.id)

    outcome = await reschedule(pipeline.deps(), running, ErrorCode.DATABASE_UNAVAILABLE)
    # 다시 예약한 작업은 물러난 뒤의 시각부터 꺼낼 수 있다.
    again = await pipeline.claim(later=3600.0)
    counts = await run_reconcile(reconcile_deps(pipeline), again)

    assert outcome.status is JobStatus.QUEUED
    assert again.id == running.id
    assert counts.vector_indexes_created == 1
    assert await has_index(pipeline, building)
