"""`JobQueue` 어댑터의 맞추기 작업 넣기와 재예약(group-kb 명세 "맞추기 작업").

같은 지식베이스의 대기 맞추기 작업은 부분 유일 색인으로 하나라서, 넣는 쪽은 한 문장으로 있는 행을
다시 쓴다(그 행을 잠근 채 커밋한다). 실행 중인 작업은 대기 중인 것으로 세지 않는다.
"""

from datetime import timedelta
from uuid import UUID

import psycopg
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW, make_document, seed_source_and_group

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import Job, JobKind, JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id


def _statuses(database_url: str, knowledge_base_id: UUID | None) -> list[str]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT status FROM jobs WHERE kind = 'reconcile_knowledge_base'"
            " AND (options ->> 'knowledge_base_id') IS NOT DISTINCT FROM %s ORDER BY id",
            [None if knowledge_base_id is None else str(knowledge_base_id)],
        ).fetchall()
    return [status for (status,) in rows]


async def _enqueue(unit_of_work: PostgresUnitOfWork, knowledge_base_id: UUID | None) -> Job:
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.enqueue_reconcile(knowledge_base_id, new_id(), NOW)


async def _claim(unit_of_work: PostgresUnitOfWork) -> Job:
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.claim("worker-1", NOW, 60.0)
    assert job is not None
    return job


async def test_맞추기_작업을_넣으면_지식베이스_UUID를_옵션에_담은_대기_작업이_생긴다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()
    request_id = new_id()

    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.enqueue_reconcile(knowledge_base_id, request_id, NOW)

    assert (job.kind, job.status, job.attempts) == (
        JobKind.RECONCILE_KNOWLEDGE_BASE,
        JobStatus.QUEUED,
        0,
    )
    assert (job.document_id, job.source_id, job.request_id) == (None, None, request_id)
    assert job.run_after == NOW
    assert job.reconcile_knowledge_base_id == knowledge_base_id


async def test_UUID를_비운_맞추기_작업은_지식베이스를_가리키지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)

    job = await _enqueue(unit_of_work, None)

    assert job.reconcile_knowledge_base_id is None
    assert job.options == {}


async def test_같은_연결로_열다섯_번_넘게_넣어도_준비된_문장이_부분_색인을_찾는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()

    for _ in range(15):
        await _enqueue(unit_of_work, knowledge_base_id)

    assert _statuses(empty_database_url, knowledge_base_id) == ["queued"]


async def test_대기_작업이_있는_지식베이스에_다시_넣으면_새_행_없이_그_작업이_맡는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()
    first = await _enqueue(unit_of_work, knowledge_base_id)
    second_request = new_id()

    async with unit_of_work.begin() as transaction:
        second = await transaction.jobs.enqueue_reconcile(knowledge_base_id, second_request, NOW)

    assert second.id == first.id
    assert second.request_id == second_request
    assert _statuses(empty_database_url, knowledge_base_id) == ["queued"]


async def test_UUID를_비운_대기_작업이_있어도_다시_넣으면_그_작업이_맡는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    first = await _enqueue(unit_of_work, None)

    second = await _enqueue(unit_of_work, None)

    assert second.id == first.id
    assert _statuses(empty_database_url, None) == ["queued"]


async def test_이미_있는_대기_작업의_실행_시각을_뒤로_미루지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()
    first = await _enqueue(unit_of_work, knowledge_base_id)

    async with unit_of_work.begin() as transaction:
        later = await transaction.jobs.enqueue_reconcile(
            knowledge_base_id, new_id(), NOW + timedelta(minutes=5)
        )

    assert later.id == first.id
    assert later.run_after == NOW


async def test_실행_중인_작업은_대기_중인_것으로_세지_않아_대기_작업이_하나_생긴다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()
    running = await _enqueue(unit_of_work, knowledge_base_id)
    await _claim(unit_of_work)

    queued = await _enqueue(unit_of_work, knowledge_base_id)
    again = await _enqueue(unit_of_work, knowledge_base_id)

    assert queued.id != running.id
    assert again.id == queued.id
    assert _statuses(empty_database_url, knowledge_base_id) == ["running", "queued"]


async def test_지식베이스가_다르면_대기_작업을_따로_둔다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    first, second = new_id(), new_id()

    a = await _enqueue(unit_of_work, first)
    b = await _enqueue(unit_of_work, second)
    c = await _enqueue(unit_of_work, None)

    assert len({a.id, b.id, c.id}) == 3
    assert _statuses(empty_database_url, first) == ["queued"]
    assert _statuses(empty_database_url, second) == ["queued"]
    assert _statuses(empty_database_url, None) == ["queued"]


async def test_맞추기_작업은_색인_작업보다_먼저_꺼낸다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    document = make_document(source, group)
    async with unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
        await transaction.jobs.enqueue(document.id, new_id(), NOW - timedelta(minutes=5))
    reconcile = await _enqueue(unit_of_work, new_id())

    first = await _claim(unit_of_work)

    assert first.id == reconcile.id
    assert first.status is JobStatus.RUNNING


async def test_같은_지식베이스의_대기_작업이_있으면_실행_중인_맞추기_작업은_다시_예약되지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()
    await _enqueue(unit_of_work, knowledge_base_id)
    running = await _claim(unit_of_work)
    queued = await _enqueue(unit_of_work, knowledge_base_id)

    async with unit_of_work.begin() as transaction:
        rescheduled = await transaction.jobs.reschedule(
            running, NOW + timedelta(seconds=30), ErrorCode.DATABASE_UNAVAILABLE
        )

    assert rescheduled is False
    assert _statuses(empty_database_url, knowledge_base_id) == ["running", "queued"]
    assert queued.status is JobStatus.QUEUED


async def test_UUID를_비운_대기_작업이_있어도_실행_중인_맞추기_작업은_다시_예약되지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _enqueue(unit_of_work, None)
    running = await _claim(unit_of_work)
    await _enqueue(unit_of_work, None)

    async with unit_of_work.begin() as transaction:
        rescheduled = await transaction.jobs.reschedule(
            running, NOW + timedelta(seconds=30), ErrorCode.DATABASE_UNAVAILABLE
        )

    assert rescheduled is False
    assert _statuses(empty_database_url, None) == ["running", "queued"]


async def test_다른_지식베이스의_대기_작업은_재예약을_막지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    knowledge_base_id = new_id()
    await _enqueue(unit_of_work, knowledge_base_id)
    running = await _claim(unit_of_work)
    await _enqueue(unit_of_work, new_id())

    async with unit_of_work.begin() as transaction:
        rescheduled = await transaction.jobs.reschedule(
            running, NOW + timedelta(seconds=30), ErrorCode.DATABASE_UNAVAILABLE
        )

    assert rescheduled is True
    assert _statuses(empty_database_url, knowledge_base_id) == ["queued"]


async def test_대기_작업이_없으면_실행_중인_맞추기_작업을_백오프_뒤로_다시_예약한다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _enqueue(unit_of_work, new_id())
    running = await _claim(unit_of_work)
    later = NOW + timedelta(seconds=30)

    async with unit_of_work.begin() as transaction:
        rescheduled = await transaction.jobs.reschedule(
            running, later, ErrorCode.DATABASE_UNAVAILABLE
        )
        job = await transaction.jobs.get(running.id)

    assert rescheduled is True
    assert job is not None
    assert (job.status, job.run_after, job.last_error_code) == (
        JobStatus.QUEUED,
        later,
        ErrorCode.DATABASE_UNAVAILABLE,
    )
