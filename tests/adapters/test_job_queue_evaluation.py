"""`JobQueue` 어댑터의 평가 작업(eval-screen 티켓 09).

평가 작업은 옵션의 `run_id`로 평가 실행을 가리키고, 조건부 고유 색인이 같은 실행의 둘째 대기 작업을
막는다. 작업자가 평가를 이미 돌리고 있으면 평가와 판정의 종류를 빼고 꺼낸다.
"""

from datetime import timedelta

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW, make_document, seed_source_and_group

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import EVALUATION_JOB_KINDS, Job, JobKind
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id

LEASE_SECONDS = 600.0
LATER = NOW + timedelta(minutes=2)


async def _enqueued(unit_of_work: PostgresUnitOfWork) -> Job:
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue_evaluation(new_id(), new_id(), NOW)
        job = await transaction.jobs.claim("작업자-1", NOW, LEASE_SECONDS)
    assert job is not None
    return job


async def _queued_twin(engine: AsyncEngine, job: Job, kind: JobKind) -> None:
    """같은 실행을 가리키는 대기 작업. 정상 흐름은 만들지 않는 모양이라 유일 색인의 갈래를 보려고
    바로 넣는다."""
    async with engine.begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO jobs (id, kind, options, status, run_after, attempts, request_id,"
                " created_at) VALUES (:id, :kind, jsonb_build_object('run_id', CAST(:run AS text)),"
                " 'queued', :now, 0, :request, :now)"
            ),
            {
                "id": new_id(),
                "kind": kind.value,
                "run": str(job.evaluation_run_id),
                "now": NOW,
                "request": new_id(),
            },
        )


async def test_평가_작업은_실행의_식별자를_담아_대기에_든다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    run_id = new_id()

    async with unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue_evaluation(run_id, new_id(), NOW)
        job = await transaction.jobs.claim("작업자-1", NOW, LEASE_SECONDS)

    assert job is not None
    assert (job.kind, job.evaluation_run_id) == (JobKind.RUN_EVALUATION, run_id)


async def test_평가를_빼고_꺼내면_색인_작업만_나오고_평가는_대기에_남는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    document = make_document(source, group, key="규정.pdf")
    async with unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
        await transaction.jobs.enqueue_evaluation(new_id(), new_id(), NOW)
        await transaction.jobs.enqueue(document.id, new_id(), LATER)

    async with unit_of_work.begin() as transaction:
        first = await transaction.jobs.claim(
            "작업자-1", LATER, LEASE_SECONDS, excluding=EVALUATION_JOB_KINDS
        )
        second = await transaction.jobs.claim(
            "작업자-1", LATER, LEASE_SECONDS, excluding=EVALUATION_JOB_KINDS
        )
        third = await transaction.jobs.claim("작업자-2", LATER, LEASE_SECONDS)

    assert first is not None and first.kind is JobKind.INDEX_DOCUMENT
    assert second is None
    assert third is not None and third.kind is JobKind.RUN_EVALUATION


async def test_같은_실행의_대기_작업이_있으면_평가_작업을_다시_예약하지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job = await _enqueued(unit_of_work)
    await _queued_twin(engine, job, JobKind.RUN_EVALUATION)

    async with unit_of_work.begin() as transaction:
        rescheduled = await transaction.jobs.reschedule(job, LATER, ErrorCode.EMBEDDING_UNAVAILABLE)

    assert rescheduled is False


async def test_같은_실행의_판정_작업과_다른_실행의_작업은_다시_예약을_막지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job = await _enqueued(unit_of_work)
    await _queued_twin(engine, job, JobKind.JUDGE_EVALUATION)
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue_evaluation(new_id(), new_id(), NOW)

    async with unit_of_work.begin() as transaction:
        rescheduled = await transaction.jobs.reschedule(job, LATER, ErrorCode.EMBEDDING_UNAVAILABLE)

    assert rescheduled is True, f"남의 대기 작업이 막아 다시 예약이 {rescheduled}다"
