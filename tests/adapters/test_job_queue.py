"""`JobQueue` 어댑터의 작업 넣기(명세 "수집 파이프라인과 작업", ADR 0009).

같은 문서의 대기 작업은 부분 유일 색인으로 하나라서 넣는 쪽이 있는 행을 다시 쓴다. 알림(`NOTIFY
rag_jobs`)은 커밋 때 간다.
"""

import asyncio
from datetime import timedelta
from uuid import UUID

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW, make_document, seed_source_and_group
from tests.support.reindex import (
    MOMENT_SECONDS,
    POLL_LIMIT,
    POLL_SECONDS,
    lock_waiters,
    outcome_of,
)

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


async def _seed_documents(unit_of_work: PostgresUnitOfWork, *keys: str) -> list[Document]:
    """문서를 키 순서대로 만들어 낸다. 문서 ID는 만든 순서대로 커진다."""
    source, group = await seed_source_and_group(unit_of_work)
    documents = [make_document(source, group, key=key) for key in keys]
    async with unit_of_work.begin() as transaction:
        for document in documents:
            await transaction.documents.add(document)
    assert [d.id for d in documents] == sorted(d.id for d in documents)
    return documents


async def test_없는_문서에만_넣고_있는_대기_작업은_고치지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    waiting, fresh = await _seed_documents(unit_of_work, "대기.docx", "새.docx")
    first_request = new_id()
    later = NOW + timedelta(minutes=5)
    async with unit_of_work.begin() as transaction:
        existing = await transaction.jobs.enqueue(waiting.id, first_request, later)
    second_request = new_id()

    async with await psycopg.AsyncConnection.connect(
        empty_database_url, autocommit=True
    ) as listener:
        await listener.execute("LISTEN rag_jobs")
        async with unit_of_work.begin() as transaction:
            enqueued = await transaction.jobs.enqueue_missing(
                [fresh.id, waiting.id], second_request, NOW
            )
        notes = [note async for note in listener.notifies(timeout=2.0, stop_after=1)]

    assert enqueued == 1, f"새로 넣은 수가 {enqueued}이다"
    async with unit_of_work.begin() as transaction:
        kept = await transaction.jobs.get(existing.id)
        jobs = await transaction.jobs.list_jobs(None, 10, None)
    assert kept is not None
    assert (kept.run_after, kept.request_id) == (later, first_request), "있는 대기 작업을 고쳤다"
    added = [job for job in jobs if job.document_id == fresh.id]
    assert [(job.status, job.run_after, job.request_id) for job in added] == [
        (JobStatus.QUEUED, NOW, second_request)
    ]
    assert [note.channel for note in notes] == ["rag_jobs"], f"알림 {len(notes)}개를 받았다"


async def test_문서가_바인드_파라미터_한도를_넘어도_대기_작업이_없는_문서에만_넣는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    queued = await _seed_document(unit_of_work)
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(queued.id, new_id(), NOW)
    # 작업 행 하나에 바인드 파라미터가 일곱이라, 한 문장에 보내면 1만 문서가 한도(65535)를 넘는다.
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO documents SELECT (jsonb_populate_record(d, jsonb_build_object("
            "'id', gen_random_uuid(), 'key', 'k' || n))).*"
            " FROM documents AS d, generate_series(1, 9999) AS n"
        )
        ids = [row[0] for row in connection.execute("SELECT id FROM documents").fetchall()]

    async with unit_of_work.begin() as transaction:
        enqueued = await transaction.jobs.enqueue_missing(ids, new_id(), NOW)

    assert len(ids) == 10_000
    assert enqueued == 9_999, f"새로 넣은 수가 {enqueued}이다"


async def _wait_for_lock_waiters(engine: AsyncEngine, count: int) -> None:
    """이 데이터베이스에서 행 잠금을 기다리는 백엔드가 `count`개가 될 때까지 본다."""
    waiting = 0
    for _ in range(POLL_LIMIT):
        waiting = await lock_waiters(engine)
        if waiting >= count:
            return
        await asyncio.sleep(POLL_SECONDS)
    raise AssertionError(f"행 잠금을 기다리는 연결이 {waiting}개다(기대 {count}개)")


async def _enqueue_overlapping(
    engine: AsyncEngine, gate_job: Job, first_ids: list[UUID], second_ids: list[UUID]
) -> list[str]:
    """`gate_job`의 행을 다른 연결이 쥔 채 두 작업 단위가 차례로 `enqueue_missing`을 하게 한 뒤
    놓는다. 앞 호출이 기다리기 시작한 것을 본 뒤에 뒤 호출을 시작하고, 놓으면 앞 호출이 그 행을 먼저
    얻는 것을 전제로 한다. 이 전제가 어긋나면 고친 코드는 그대로 초록이고 되돌린 코드는 놓칠 수
    있다(전제는 변이 표의 빨강으로 본다)."""
    unit_of_work = PostgresUnitOfWork(engine)

    async def enqueue(document_ids: list[UUID]) -> None:
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.enqueue_missing(document_ids, new_id(), NOW)

    async with engine.begin() as gate:
        await gate.execute(
            sa.text("SELECT id FROM jobs WHERE id = :id FOR UPDATE"), {"id": gate_job.id}
        )
        first = asyncio.create_task(enqueue(first_ids))
        await _wait_for_lock_waiters(engine, 1)
        second = asyncio.create_task(enqueue(second_ids))
        await _wait_for_lock_waiters(engine, 2)

    finished = await asyncio.wait_for(
        asyncio.gather(first, second, return_exceptions=True), timeout=MOMENT_SECONDS
    )
    return [outcome_of(result) for result in finished]


async def test_문서_ID를_섞어_넘겨도_대기_작업_넣기는_교착하지_않는다(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 넘긴 순서대로 묶으면 앞 호출의 묶음이 `[back, earlier]`와 `[front]`가 되어 뒤 문서를 먼저
    # 잠근다.
    monkeypatch.setattr(job_queue, "_ENQUEUE_BATCH", 2)
    unit_of_work = PostgresUnitOfWork(engine)
    earlier, front, back = await _seed_documents(unit_of_work, "이른.docx", "앞.docx", "뒤.docx")
    async with unit_of_work.begin() as transaction:
        back_job = await transaction.jobs.enqueue(back.id, new_id(), NOW)
        await transaction.jobs.enqueue(front.id, new_id(), NOW)

    outcomes = await _enqueue_overlapping(
        engine, back_job, [back.id, earlier.id, front.id], [front.id, back.id]
    )

    assert outcomes == ["성공", "성공"]
