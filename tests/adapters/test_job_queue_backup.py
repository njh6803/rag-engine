"""`JobQueue` 어댑터의 "도는 `backup` 작업이 있는가"(backup-upgrade 명세 "원본 지우기 미루기").

원본을 지우는 쪽이 지우기 직전에 묻는다. 도는 상태의 `backup` 작업이면 기한이 지났어도 센다. 끊긴
백업은 닫힐 때까지 원본 지우기를 미룬다. 대기 중인 작업은 아직 덤프를 뜨지 않았으므로 세지 않는다.
"""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW
from tests.support.backup_jobs import add_backup_job, finish_backup_jobs

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.identifiers import new_id


async def _running_backup(engine: AsyncEngine) -> bool:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        return await transaction.jobs.has_running_backup()


async def test_작업_표에_백업_작업이_없으면_도는_백업이_없다(engine: AsyncEngine) -> None:
    assert not await _running_backup(engine)


async def test_도는_상태의_백업_작업이_있으면_도는_백업이_있다(engine: AsyncEngine) -> None:
    await add_backup_job(engine, JobStatus.RUNNING)

    assert await _running_backup(engine)


async def test_기한이_지난_도는_백업_작업도_닫힐_때까지_센다(engine: AsyncEngine) -> None:
    await add_backup_job(engine, JobStatus.RUNNING, leased_until=NOW - timedelta(hours=1))

    assert await _running_backup(engine)


async def test_대기_중인_백업_작업만_있으면_도는_백업이_없다(engine: AsyncEngine) -> None:
    await add_backup_job(engine, JobStatus.QUEUED)

    assert not await _running_backup(engine)


async def test_끝난_백업_작업은_세지_않는다(engine: AsyncEngine) -> None:
    await add_backup_job(engine, JobStatus.RUNNING)
    await finish_backup_jobs(engine, JobStatus.SUCCEEDED)
    after_success = await _running_backup(engine)
    await add_backup_job(engine, JobStatus.RUNNING)
    await finish_backup_jobs(engine, JobStatus.FAILED)

    assert not after_success
    assert not await _running_backup(engine)


async def test_도는_정리_작업은_백업_작업이_아니다(engine: AsyncEngine) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        queued = await transaction.jobs.enqueue_cleanup(NOW - timedelta(days=1), new_id(), NOW)
        assert queued is not None
        await transaction.jobs.claim("작업자-1", NOW, 600.0)

    assert not await _running_backup(engine)
