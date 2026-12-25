"""`JobQueue` 어댑터의 작업 넣기(명세 "수집 파이프라인과 작업", ADR 0009).

같은 문서의 대기 작업은 부분 유일 색인으로 하나라서 넣는 쪽이 있는 행을 다시 쓴다. 알림(`NOTIFY
rag_jobs`)은 커밋 때 간다.
"""

import asyncio
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW, make_document, seed_source_and_group
from tests.support.reindex import MOMENT_SECONDS, POLL_LIMIT, POLL_SECONDS, lock_waiters

from rag_engine.adapters.postgres import job_queue
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import Document, Job, JobKind, JobStatus
from rag_engine.domain.identifiers import new_id


async def _seed_document(unit_of_work: PostgresUnitOfWork) -> Document:
    source, group = await seed_source_and_group(unit_of_work)
    document = make_document(source, group)
    async with unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
    return document


def _rows(database_url: str, document_id: UUID) -> list[tuple[str, str, int]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        return connection.execute(
            "SELECT id::text, status, attempts FROM jobs WHERE document_id = %s ORDER BY id",
            [document_id],
        ).fetchall()


async def test_작업을_넣으면_대기_상태로_지금_돌_수_있게_들어간다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    document = await _seed_document(unit_of_work)
    request_id = new_id()

    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.enqueue(document.id, request_id, NOW)

    assert (job.kind, job.status, job.attempts) == (JobKind.INDEX_DOCUMENT, JobStatus.QUEUED, 0)
    assert (job.document_id, job.request_id) == (document.id, request_id)
    assert (job.run_after, job.created_at) == (NOW, NOW)
    assert (job.leased_until, job.worker_id, job.raised_generation) == (None, None, None)
    assert (job.last_error_code, job.started_at, job.finished_at) == (None, None, None)


async def test_같은_연결로_열다섯_번_넘게_넣어도_준비된_문장이_부분_색인을_찾는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    document = await _seed_document(unit_of_work)

    for _ in range(15):
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.enqueue(document.id, new_id(), NOW)

    assert len(_rows(empty_database_url, document.id)) == 1


async def test_대기_작업이_있는_문서에_다시_넣으면_새_행_없이_그_행을_다시_쓴다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    document = await _seed_document(unit_of_work)
    async with unit_of_work.begin() as transaction:
        first = await transaction.jobs.enqueue(document.id, new_id(), NOW)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute("UPDATE jobs SET attempts = 3 WHERE id = %s", [first.id])
    second_request = new_id()
    later = NOW + timedelta(minutes=5)

    async with unit_of_work.begin() as transaction:
        second = await transaction.jobs.enqueue(document.id, second_request, later)

    assert second.id == first.id
    assert (second.run_after, second.request_id) == (later, second_request)
    assert (second.attempts, second.created_at) == (3, NOW)
    assert _rows(empty_database_url, document.id) == [(str(first.id), "queued", 3)]


async def test_실행_중인_작업이_있어도_새_대기_작업은_들어간다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    document = await _seed_document(unit_of_work)
    async with unit_of_work.begin() as transaction:
        running = await transaction.jobs.enqueue(document.id, new_id(), NOW)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute("UPDATE jobs SET status = 'running' WHERE id = %s", [running.id])

    async with unit_of_work.begin() as transaction:
        queued = await transaction.jobs.enqueue(document.id, new_id(), NOW)

    assert queued.id != running.id
    assert sorted(status for _, status, _ in _rows(empty_database_url, document.id)) == [
        "queued",
        "running",
    ]


async def test_같은_문서에_동시에_넣어도_대기_작업은_하나다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    document = await _seed_document(unit_of_work)

    async def enqueue() -> UUID:
        async with unit_of_work.begin() as transaction:
            return (await transaction.jobs.enqueue(document.id, new_id(), NOW)).id

    first, second = await asyncio.gather(enqueue(), enqueue())

    assert first == second
    assert len(_rows(empty_database_url, document.id)) == 1


async def test_알림은_커밋_때_가고_롤백하면_가지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    document = await _seed_document(unit_of_work)

    class Abort(Exception):
        pass

    async with await psycopg.AsyncConnection.connect(
        empty_database_url, autocommit=True
    ) as listener:
        await listener.execute("LISTEN rag_jobs")

        with pytest.raises(Abort):
            async with unit_of_work.begin() as transaction:
                await transaction.jobs.enqueue(document.id, new_id(), NOW)
                raise Abort
        assert [note async for note in listener.notifies(timeout=0.5)] == []

        async with unit_of_work.begin() as transaction:
            await transaction.jobs.enqueue(document.id, new_id(), NOW)
            assert [note async for note in listener.notifies(timeout=0.5)] == []
        notes = [note async for note in listener.notifies(timeout=2.0, stop_after=1)]

    assert [note.channel for note in notes] == ["rag_jobs"]


async def test_대기_작업을_지우면_그_문서의_대기_작업만_사라지고_다른_상태의_작업은_남는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    document = make_document(source, group, key="지울.docx")
    other = make_document(source, group, key="남는.docx")
    async with unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
        await transaction.documents.add(other)
        running = await transaction.jobs.enqueue(document.id, new_id(), NOW)
        claimed = await transaction.jobs.claim("worker-1", NOW, 600.0)
        assert claimed is not None and claimed.id == running.id
        await transaction.jobs.enqueue(document.id, new_id(), NOW)
        await transaction.jobs.enqueue(other.id, new_id(), NOW)

    async with unit_of_work.begin() as transaction:
        await transaction.jobs.delete_queued(document.id)

    assert [row[1] for row in _rows(empty_database_url, document.id)] == ["running"]
    assert [row[1] for row in _rows(empty_database_url, other.id)] == ["queued"]


async def test_대기_작업을_잠글_문서가_바인드_파라미터_한도를_넘어도_대기_문서만_잠근다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    queued = await _seed_document(unit_of_work)
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(queued.id, new_id(), NOW)
    unknown = [new_id() for _ in range(70_000)]

    async with unit_of_work.begin() as transaction:
        locked = await transaction.jobs.lock_queued_documents(
            [*unknown[:35_000], queued.id, *unknown[35_000:]]
        )

    assert locked == {queued.id}, f"잠긴 문서가 {len(locked)}개로 나왔다"


@dataclass(frozen=True, slots=True)
class _ReversedJobs:
    """문서 ID 순서는 `front`, `back`인데 대기 작업의 ID 순서는 반대인 두 문서. `earlier_id`는
    문서가 없는 ID이고 두 문서의 ID보다 작다."""

    earlier_id: UUID
    front_job: Job
    back_job: Job
    front: UUID
    back: UUID


async def _seed_reversed_jobs(unit_of_work: PostgresUnitOfWork) -> _ReversedJobs:
    earlier_id = new_id()
    source, group = await seed_source_and_group(unit_of_work)
    front = make_document(source, group, key="앞.docx")
    back = make_document(source, group, key="뒤.docx")
    async with unit_of_work.begin() as transaction:
        await transaction.documents.add(front)
        await transaction.documents.add(back)
        back_job = await transaction.jobs.enqueue(back.id, new_id(), NOW)
        front_job = await transaction.jobs.enqueue(front.id, new_id(), NOW)
    assert earlier_id < front.id < back.id
    assert back_job.id < front_job.id
    return _ReversedJobs(earlier_id, front_job, back_job, front.id, back.id)


async def _wait_for_lock_waiters(engine: AsyncEngine, count: int) -> None:
    """이 데이터베이스에서 행 잠금을 기다리는 백엔드가 `count`개가 될 때까지 본다."""
    waiting = 0
    for _ in range(POLL_LIMIT):
        waiting = await lock_waiters(engine)
        if waiting >= count:
            return
        await asyncio.sleep(POLL_SECONDS)
    raise AssertionError(f"행 잠금을 기다리는 연결이 {waiting}개다(기대 {count}개)")


def _outcome(result: set[UUID] | BaseException) -> set[UUID] | str:
    """실패한 호출은 번역 전 SQLSTATE로 낸다. 어댑터는 교착도 다른 일시 실패도 같은
    `TransientFailure`로 올려, 그것만으로는 무엇이 났는지 가를 수 없다."""
    if isinstance(result, set):
        return result
    cause = result.__context__
    if isinstance(cause, DBAPIError) and isinstance(cause.orig, psycopg.Error):
        return f"실패 {cause.orig.sqlstate}"
    return f"실패 {type(result).__name__}"


async def _lock_overlapping(
    engine: AsyncEngine, gate_job: Job, first_ids: list[UUID], second_ids: list[UUID]
) -> list[set[UUID] | str]:
    """`gate_job`의 행을 다른 연결이 쥔 채 두 작업 단위가 차례로 대기 작업을 잠그게 한 뒤 놓는다. 앞
    호출이 기다리기 시작한 것을 본 뒤에 뒤 호출을 시작하고, 놓으면 앞 호출이 그 행을 먼저 얻는 것을
    전제로 한다. 이 전제가 어긋나면 고친 코드는 그대로 초록이고 되돌린 코드는 놓칠 수 있다(전제는
    변이 표의 빨강으로 본다)."""
    unit_of_work = PostgresUnitOfWork(engine)

    async def lock(document_ids: list[UUID]) -> set[UUID]:
        async with unit_of_work.begin() as transaction:
            return await transaction.jobs.lock_queued_documents(document_ids)

    async with engine.begin() as gate:
        await gate.execute(
            sa.text("SELECT id FROM jobs WHERE id = :id FOR UPDATE"), {"id": gate_job.id}
        )
        first = asyncio.create_task(lock(first_ids))
        await _wait_for_lock_waiters(engine, 1)
        second = asyncio.create_task(lock(second_ids))
        await _wait_for_lock_waiters(engine, 2)

    finished = await asyncio.wait_for(
        asyncio.gather(first, second, return_exceptions=True), timeout=MOMENT_SECONDS
    )
    return [_outcome(result) for result in finished]


async def test_한쪽의_묶음_경계를_지나_겹친_대기_작업_잠금은_교착하지_않는다(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 재색인 시작은 문서를 묶음으로 나눠 잠그고, 맞추기 작업은 한 묶음을 문장 하나로 잠근다. 앞
    # 호출의 묶음은 `[earlier_id, front]`와 `[back]`이고 뒤 호출의 묶음은 `[front, back]` 하나다.
    monkeypatch.setattr(job_queue, "_LOCK_BATCH", 2)
    jobs = await _seed_reversed_jobs(PostgresUnitOfWork(engine))

    locked = await _lock_overlapping(
        engine,
        jobs.front_job,
        [jobs.earlier_id, jobs.front, jobs.back],
        [jobs.front, jobs.back],
    )

    assert locked == [{jobs.front, jobs.back}, {jobs.front, jobs.back}]


async def test_문서_ID를_섞어_넘겨도_대기_작업_잠금은_교착하지_않는다(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 넘긴 순서대로 묶으면 앞 호출의 묶음이 `[back, earlier_id]`와 `[front]`가 되어 뒤 문서를 먼저
    # 잠근다.
    monkeypatch.setattr(job_queue, "_LOCK_BATCH", 2)
    jobs = await _seed_reversed_jobs(PostgresUnitOfWork(engine))

    locked = await _lock_overlapping(
        engine,
        jobs.back_job,
        [jobs.back, jobs.earlier_id, jobs.front],
        [jobs.front, jobs.back],
    )

    assert locked == [{jobs.front, jobs.back}, {jobs.front, jobs.back}]
