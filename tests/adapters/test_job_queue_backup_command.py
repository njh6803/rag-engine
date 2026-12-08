"""`JobQueue` 어댑터의 백업 명령 몫(backup-upgrade 티켓 06, 명세 "한 번에 하나와 끊긴 백업").

관리 명령은 자기 `backup` 작업 행을 도는 상태로 스스로 넣거나, 이미 대기 중인 행을 조건을 건 갱신
하나로 맡는다. 두 길 모두 "있는지 보는 일"과 "바꾸는 일"이 한 문장이라 두 쪽이 함께 시도해도
한쪽만 먹는다. 기한을 늘리는 갱신은 백업 작업이면 도는 상태일 때만 먹어서, 닫은 행을 되살리지
않는다.
"""

import asyncio
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import Job, JobKind, JobStatus, JsonValue
from rag_engine.domain.errors import AttemptLostError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome

LEASE_SECONDS = 600.0
OPTIONS: dict[str, JsonValue] = {"trigger": "command", "stem": "rag-engine-x-command"}


async def _insert(
    engine: AsyncEngine,
    *,
    kind: JobKind = JobKind.BACKUP,
    status: JobStatus = JobStatus.QUEUED,
    options: dict[str, JsonValue] | None = None,
) -> UUID:
    job_id = new_id()
    running = status is JobStatus.RUNNING
    async with engine.begin() as connection:
        await connection.execute(
            sa.insert(tables.jobs).values(
                id=job_id,
                kind=kind.value,
                options={"trigger": "now"} if options is None else options,
                status=status.value,
                attempts=1 if running else 0,
                run_after=NOW - timedelta(hours=1),
                leased_until=NOW + timedelta(hours=1) if running else None,
                worker_id="다른-작업자" if running else None,
                request_id=new_id(),
                created_at=NOW - timedelta(hours=1),
                started_at=NOW - timedelta(minutes=30) if running else None,
            )
        )
    return job_id


async def _read(unit_of_work: PostgresUnitOfWork, job_id: UUID) -> Job:
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.get(job_id)
    assert job is not None
    return job


async def _start(unit_of_work: PostgresUnitOfWork, worker: str = "명령-1") -> Job | None:
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.start_backup_job(
            OPTIONS, worker, new_id(), NOW, LEASE_SECONDS
        )


async def _active(unit_of_work: PostgresUnitOfWork) -> Job | None:
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.find_active_backup()


async def test_대기나_도는_백업_작업이_없으면_없다고_낸다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert(engine, kind=JobKind.CLEANUP, status=JobStatus.RUNNING, options={})
    await _insert(engine, status=JobStatus.SUCCEEDED)
    await _insert(engine, status=JobStatus.FAILED)

    assert await _active(unit_of_work) is None


@pytest.mark.parametrize("status", [JobStatus.QUEUED, JobStatus.RUNNING])
async def test_대기_중이거나_도는_백업_작업을_낸다(engine: AsyncEngine, status: JobStatus) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job_id = await _insert(engine, status=status)

    found = await _active(unit_of_work)

    assert found is not None
    assert (found.id, found.status) == (job_id, status)


async def test_백업_작업을_도는_상태로_넣으면_담당과_기한과_옵션이_채워진다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)

    job = await _start(unit_of_work)

    assert job is not None
    assert (job.kind, job.status, job.worker_id, job.attempts) == (
        JobKind.BACKUP,
        JobStatus.RUNNING,
        "명령-1",
        1,
    )
    assert job.leased_until == NOW + timedelta(seconds=LEASE_SECONDS)
    assert job.started_at == NOW
    assert job.options == OPTIONS
    assert (job.document_id, job.source_id) == (None, None)
    assert await _read(unit_of_work, job.id) == job


@pytest.mark.parametrize("status", [JobStatus.QUEUED, JobStatus.RUNNING])
async def test_대기나_도는_백업_작업이_있으면_넣지_않는다(
    engine: AsyncEngine, status: JobStatus
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    existing = await _insert(engine, status=status)

    assert await _start(unit_of_work) is None

    async with engine.connect() as connection:
        count = await connection.scalar(sa.select(sa.func.count()).select_from(tables.jobs))
    assert count == 1
    assert (await _read(unit_of_work, existing)).status is status


async def test_닫힌_백업_작업이_있으면_다시_넣을_수_있다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    first = await _start(unit_of_work)
    assert first is not None
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.finish(first, JobOutcome(JobStatus.SUCCEEDED, None), NOW)

    second = await _start(unit_of_work, "명령-2")

    assert second is not None
    assert second.id != first.id


async def test_두_명령이_함께_넣으려_해도_한쪽만_넣는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)

    results = await asyncio.gather(_start(unit_of_work, "명령-1"), _start(unit_of_work, "명령-2"))

    assert sorted(result is None for result in results) == [False, True]


async def test_정리_작업이_돌아도_백업_작업을_넣을_수_있다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await _insert(engine, kind=JobKind.CLEANUP, status=JobStatus.RUNNING, options={})

    assert await _start(unit_of_work) is not None


async def test_대기_중인_백업_작업을_맡으면_도는_상태가_되고_옵션이_바뀐다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    queued_id = await _insert(engine, options={"trigger": "schedule", "schedule_id": str(new_id())})
    queued = await _read(unit_of_work, queued_id)

    async with unit_of_work.begin() as transaction:
        claimed = await transaction.jobs.claim_queued_backup(
            queued, OPTIONS, "명령-1", NOW, LEASE_SECONDS
        )

    assert claimed is not None
    assert (claimed.id, claimed.status, claimed.worker_id, claimed.attempts) == (
        queued_id,
        JobStatus.RUNNING,
        "명령-1",
        1,
    )
    assert claimed.leased_until == NOW + timedelta(seconds=LEASE_SECONDS)
    assert claimed.started_at == NOW
    assert claimed.options == OPTIONS


async def test_이미_다른_쪽이_맡은_행은_맡지_못한다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    queued = await _read(unit_of_work, await _insert(engine))
    async with unit_of_work.begin() as transaction:
        first = await transaction.jobs.claim_queued_backup(
            queued, OPTIONS, "명령-1", NOW, LEASE_SECONDS
        )
    assert first is not None

    async with unit_of_work.begin() as transaction:
        second = await transaction.jobs.claim_queued_backup(
            queued, {"trigger": "now"}, "명령-2", NOW, LEASE_SECONDS
        )

    assert second is None
    stored = await _read(unit_of_work, queued.id)
    assert (stored.worker_id, stored.options) == ("명령-1", OPTIONS)


async def test_두_명령이_함께_대기_행을_맡으려_해도_한쪽만_맡는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    queued = await _read(unit_of_work, await _insert(engine))

    async def claim(worker: str) -> Job | None:
        async with unit_of_work.begin() as transaction:
            return await transaction.jobs.claim_queued_backup(
                queued, OPTIONS, worker, NOW, LEASE_SECONDS
            )

    results = await asyncio.gather(claim("명령-1"), claim("명령-2"))

    assert sorted(result is None for result in results) == [False, True]


async def test_백업_작업의_기한_늘리기는_도는_행일_때만_먹는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job = await _start(unit_of_work)
    assert job is not None
    later = NOW + timedelta(hours=2)

    async with unit_of_work.begin() as transaction:
        await transaction.jobs.extend_lease(job, later)

    assert (await _read(unit_of_work, job.id)).leased_until == later


async def test_닫은_백업_작업의_기한은_늘리지_않고_잃었다고_알린다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    job = await _start(unit_of_work)
    assert job is not None
    async with unit_of_work.begin() as transaction:
        await transaction.jobs.finish(job, JobOutcome(JobStatus.SUCCEEDED, None), NOW)

    with pytest.raises(AttemptLostError):
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.extend_lease(job, NOW + timedelta(hours=2))

    assert (await _read(unit_of_work, job.id)).leased_until is None


async def test_예약의_이름은_켜진_예약일_때만_낸다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    schedule_id = new_id()
    async with engine.begin() as connection:
        await connection.execute(
            sa.insert(tables.backup_schedules).values(
                id=schedule_id,
                name="매일",
                schedule="0 2 * * *",
                retention=7,
                enabled=True,
                next_run_at=NOW,
                created_at=NOW,
                updated_at=NOW,
            )
        )

    async def name(target: UUID) -> str | None:
        async with unit_of_work.begin() as transaction:
            return await transaction.backup_schedules.name_if_enabled(target)

    enabled = await name(schedule_id)
    async with engine.begin() as connection:
        await connection.execute(
            sa.update(tables.backup_schedules)
            .where(tables.backup_schedules.c.id == schedule_id)
            .values(enabled=False)
        )
    disabled = await name(schedule_id)
    missing = await name(new_id())

    assert (enabled, disabled, missing) == ("매일", None, None)
