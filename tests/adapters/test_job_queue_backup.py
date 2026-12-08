"""`JobQueue` 어댑터의 백업 작업 몫(backup-upgrade 티켓 05, 명세 "한 번에 하나와 끊긴 백업").

기한이 지난 도는 `backup` 작업은 작업자가 다시 꺼내지 않고 닫는 쪽만 가져간다. 가져가는 갱신은
작업자가 기한이 지난 작업을 다시 꺼낼 때와 같은 조건을 걸어 두 쪽이 함께 봐도 한쪽만 가져간다. 백업
작업을 넣는 길은 아직 없어서 시험이 작업 행을 직접 놓는다.
"""

import asyncio
from datetime import datetime, timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW

from rag_engine.adapters.postgres import job_queue, tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import NON_INDEX_JOB_KINDS, Job, JobKind, JobStatus, JsonValue
from rag_engine.domain.errors import AttemptLostError, ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome

LEASE_SECONDS = 600.0
EXPIRED = NOW - timedelta(seconds=1)


async def _insert_job(
    engine: AsyncEngine,
    *,
    kind: JobKind = JobKind.BACKUP,
    status: JobStatus = JobStatus.RUNNING,
    leased_until: datetime | None = EXPIRED,
    worker_id: str | None = "작업자-1",
    attempts: int = 1,
    options: dict[str, JsonValue] | None = None,
) -> UUID:
    job_id = new_id()
    async with engine.begin() as connection:
        await connection.execute(
            sa.insert(tables.jobs).values(
                id=job_id,
                kind=kind.value,
                options={"trigger": "now"} if options is None else options,
                status=status.value,
                attempts=attempts,
                run_after=NOW - timedelta(hours=1),
                leased_until=leased_until,
                worker_id=worker_id,
                request_id=new_id(),
                created_at=NOW - timedelta(hours=1),
                started_at=NOW - timedelta(minutes=30),
            )
        )
    return job_id


async def _read(unit_of_work: PostgresUnitOfWork, job_id: UUID) -> Job:
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.get(job_id)
    assert job is not None
    return job


async def _take(unit_of_work: PostgresUnitOfWork, worker: str, now: datetime) -> Job | None:
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.claim_expired_backup(worker, now, LEASE_SECONDS)


async def test_작업자는_기한이_지난_도는_백업_작업을_다시_꺼내지_않는다(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 작업자가 `backup` 작업을 꺼내는 길은 09가 지으면서 그 종류를 꺼내는 묶음에 더한다. 더한 뒤에도
    # 기한이 지난 도는 행은 다시 꺼내지 않아야 하므로 이 시험은 묶음에 `backup`을 더해 놓고 본다.
    monkeypatch.setattr(
        job_queue,
        "_NON_INDEX_KINDS",
        sorted(kind.value for kind in NON_INDEX_JOB_KINDS | {JobKind.BACKUP}),
    )
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert_job(engine)

    async with unit_of_work.begin() as transaction:
        claimed = await transaction.jobs.claim("작업자-2", NOW, LEASE_SECONDS)

    assert claimed is None


async def test_작업자는_대기_중인_백업_작업은_꺼내고_다른_종류의_기한이_지난_작업은_다시_꺼낸다(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        job_queue,
        "_NON_INDEX_KINDS",
        sorted(kind.value for kind in NON_INDEX_JOB_KINDS | {JobKind.BACKUP}),
    )
    unit_of_work = PostgresUnitOfWork(engine)
    queued = await _insert_job(
        engine, status=JobStatus.QUEUED, leased_until=None, worker_id=None, attempts=0
    )
    async with unit_of_work.begin() as transaction:
        first = await transaction.jobs.claim("작업자-2", NOW, LEASE_SECONDS)
    cleanup = await _insert_job(engine, kind=JobKind.CLEANUP, options={})
    async with unit_of_work.begin() as transaction:
        second = await transaction.jobs.claim("작업자-3", NOW, LEASE_SECONDS)

    assert first is not None
    assert first.id == queued
    assert second is not None
    assert (second.id, second.worker_id, second.attempts) == (cleanup, "작업자-3", 2)


async def test_닫는_쪽은_기한이_지난_도는_백업_작업을_가져가며_담당과_시도_횟수와_기한이_바뀐다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job_id = await _insert_job(engine, options={"trigger": "now", "stem": "rag-engine-x"})

    taken = await _take(unit_of_work, "닫는-쪽", NOW)

    assert taken is not None
    assert taken.id == job_id
    assert (taken.status, taken.worker_id, taken.attempts) == (JobStatus.RUNNING, "닫는-쪽", 2)
    assert taken.leased_until == NOW + timedelta(seconds=LEASE_SECONDS)
    assert taken.options == {"trigger": "now", "stem": "rag-engine-x"}
    assert taken.started_at == NOW - timedelta(minutes=30)


async def test_기한이_지나지_않았거나_대기_중이거나_다른_종류이면_가져가지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert_job(engine, leased_until=NOW + timedelta(seconds=1))
    await _insert_job(engine, kind=JobKind.CLEANUP, options={}, leased_until=EXPIRED)
    await _insert_job(
        engine, status=JobStatus.SUCCEEDED, leased_until=None, worker_id="작업자-1", attempts=1
    )

    assert await _take(unit_of_work, "닫는-쪽", NOW) is None


async def test_대기_중인_백업_작업은_가져가지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert_job(
        engine, status=JobStatus.QUEUED, leased_until=None, worker_id=None, attempts=0
    )

    assert await _take(unit_of_work, "닫는-쪽", NOW) is None


async def test_두_연결이_함께_가져가려_해도_한쪽만_가져간다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert_job(engine)

    results = await asyncio.gather(
        _take(unit_of_work, "닫는-쪽-1", NOW), _take(unit_of_work, "닫는-쪽-2", NOW)
    )

    assert sorted(result is None for result in results) == [False, True]


async def test_가져간_뒤_기한이_다시_지나야_다음에_본_쪽이_다시_가져간다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert_job(engine)
    await _take(unit_of_work, "닫는-쪽-1", NOW)

    too_early = await _take(unit_of_work, "닫는-쪽-2", NOW + timedelta(seconds=LEASE_SECONDS - 1))
    again = await _take(unit_of_work, "닫는-쪽-2", NOW + timedelta(seconds=LEASE_SECONDS))

    assert too_early is None
    assert again is not None
    assert (again.worker_id, again.attempts) == ("닫는-쪽-2", 3)


async def test_도는_백업_작업이_있는지는_도는_상태만_본다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert_job(engine, kind=JobKind.CLEANUP, options={})
    await _insert_job(engine, status=JobStatus.SUCCEEDED, leased_until=None)
    queued = await _insert_job(
        engine, status=JobStatus.QUEUED, leased_until=None, worker_id=None, attempts=0
    )
    async with unit_of_work.begin() as transaction:
        waiting = await transaction.jobs.has_running_backup()
    async with engine.begin() as connection:
        await connection.execute(
            sa.update(tables.jobs).where(tables.jobs.c.id == queued).values(status="running")
        )
    async with unit_of_work.begin() as transaction:
        running = await transaction.jobs.has_running_backup()

    assert (waiting, running) == (False, True)


async def test_옵션_갱신은_자기가_맡은_도는_행일_때만_먹는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job_id = await _insert_job(engine)
    taken = await _take(unit_of_work, "닫는-쪽", NOW)
    assert taken is not None

    async with unit_of_work.begin() as transaction:
        applied = await transaction.jobs.update_options(taken, {"trigger": "now", "stem": "줄기"})

    assert applied is True
    assert (await _read(unit_of_work, job_id)).options == {"trigger": "now", "stem": "줄기"}


async def test_다른_쪽이_가져간_행에는_옵션_갱신이_먹지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job_id = await _insert_job(engine)
    first = await _take(unit_of_work, "닫는-쪽-1", NOW)
    assert first is not None
    later = NOW + timedelta(seconds=LEASE_SECONDS)
    await _take(unit_of_work, "닫는-쪽-2", later)

    async with unit_of_work.begin() as transaction:
        applied = await transaction.jobs.update_options(first, {"trigger": "command"})

    assert applied is False
    assert (await _read(unit_of_work, job_id)).options == {"trigger": "now"}


async def test_이미_닫힌_행에는_옵션_갱신이_먹지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job_id = await _insert_job(engine)
    taken = await _take(unit_of_work, "닫는-쪽", NOW)
    assert taken is not None
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.finish(taken, JobOutcome(JobStatus.SUCCEEDED, None), NOW)

    async with unit_of_work.begin() as transaction:
        applied = await transaction.jobs.update_options(taken, {"trigger": "command"})

    assert applied is False
    assert (await _read(unit_of_work, job_id)).options == {"trigger": "now"}


async def test_닫기는_옵션을_함께_쓰고_옵션을_주지_않으면_그대로_둔다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    kept = await _insert_job(engine, options={"trigger": "now", "stem": "유지"})
    taken = await _take(unit_of_work, "닫는-쪽", NOW)
    assert taken is not None
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.finish(
            taken, JobOutcome(JobStatus.FAILED, ErrorCode.INTERRUPTED), NOW
        )
    marked = await _insert_job(engine, options={"trigger": "now"})
    second = await _take(unit_of_work, "닫는-쪽", NOW)
    assert second is not None

    async with unit_of_work.begin() as transaction:
        await transaction.jobs.finish(
            second,
            JobOutcome(JobStatus.FAILED, ErrorCode.INTERRUPTED),
            NOW,
            options={"trigger": "now", "record_unwritten": True},
        )

    kept_row = await _read(unit_of_work, kept)
    marked_row = await _read(unit_of_work, marked)
    assert (kept_row.status, kept_row.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
    assert kept_row.options == {"trigger": "now", "stem": "유지"}
    assert marked_row.options == {"trigger": "now", "record_unwritten": True}
    assert marked_row.finished_at == NOW


async def test_다른_쪽이_가져간_행의_닫기는_잃었다고_알리고_행을_바꾸지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job_id = await _insert_job(engine)
    first = await _take(unit_of_work, "닫는-쪽-1", NOW)
    assert first is not None
    await _take(unit_of_work, "닫는-쪽-2", NOW + timedelta(seconds=LEASE_SECONDS))

    with pytest.raises(AttemptLostError):
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.finish(first, JobOutcome(JobStatus.SUCCEEDED, None), NOW)

    assert (await _read(unit_of_work, job_id)).status is JobStatus.RUNNING
