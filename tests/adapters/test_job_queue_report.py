"""작업 대기열의 포트가 진단 묶음의 작업 집계를 센다(diag-bundle 티켓 10, 명세 "사실 칸", "서버
시험과 계약 시험").

테스트 PostgreSQL의 작업 표에 줄을 직접 넣어 본다. 시각은 시험이 고정한다. 작업의 옵션, 문서와
원천의 ID는 집계에 실리지 않는다.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.diag_activity import ErrorCodeCount, JobCount, JobQueueReport
from rag_engine.domain.entities import JobKind, JobStatus
from rag_engine.domain.identifiers import new_id

NOW = datetime(2026, 12, 16, 5, 0, tzinfo=UTC)


async def _insert(
    engine: AsyncEngine,
    kind: JobKind,
    status: JobStatus,
    *,
    created_at: datetime = NOW - timedelta(minutes=1),
    started_at: datetime | None = None,
    error_code: str | None = None,
    options: dict[str, object] | None = None,
) -> UUID:
    job_id = new_id()
    async with engine.begin() as connection:
        await connection.execute(
            sa.insert(tables.jobs).values(
                id=job_id,
                kind=kind.value,
                status=status.value,
                options=options or {},
                run_after=created_at,
                last_error_code=error_code,
                request_id=new_id(),
                created_at=created_at,
                started_at=started_at,
            )
        )
    return job_id


async def _report(engine: AsyncEngine) -> JobQueueReport:
    unit_of_work = PostgresUnitOfWork(engine)
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.queue_report(NOW)


async def test_작업이_없으면_집계가_모두_비어_있다(engine: AsyncEngine) -> None:
    report = await _report(engine)

    assert (list(report.counts), list(report.error_codes)) == ([], [])
    assert (report.oldest_queued_seconds, report.last_started_at) == (None, None)


async def test_종류와_상태의_짝마다_센다(engine: AsyncEngine) -> None:
    await _insert(engine, JobKind.CLEANUP, JobStatus.SUCCEEDED)
    await _insert(engine, JobKind.BACKUP, JobStatus.QUEUED)
    await _insert(engine, JobKind.BACKUP, JobStatus.SUCCEEDED)
    await _insert(engine, JobKind.BACKUP, JobStatus.SUCCEEDED)

    report = await _report(engine)

    assert list(report.counts) == [
        JobCount(JobKind.BACKUP, JobStatus.QUEUED, 1),
        JobCount(JobKind.BACKUP, JobStatus.SUCCEEDED, 2),
        JobCount(JobKind.CLEANUP, JobStatus.SUCCEEDED, 1),
    ]


async def test_마지막_오류_코드마다_세고_오류가_없는_작업은_세지_않는다(
    engine: AsyncEngine,
) -> None:
    await _insert(engine, JobKind.BACKUP, JobStatus.FAILED, error_code="parse_failed")
    await _insert(engine, JobKind.BACKUP, JobStatus.FAILED, error_code="parse_failed")
    await _insert(engine, JobKind.CLEANUP, JobStatus.FAILED, error_code="worker_lost")
    await _insert(engine, JobKind.CLEANUP, JobStatus.SUCCEEDED)

    report = await _report(engine)

    assert list(report.error_codes) == [
        ErrorCodeCount("parse_failed", 2),
        ErrorCodeCount("worker_lost", 1),
    ]


async def test_가장_오래_기다린_작업의_나이는_대기_상태_가운데_가장_먼저_넣은_것으로_잰다(
    engine: AsyncEngine,
) -> None:
    await _insert(engine, JobKind.BACKUP, JobStatus.QUEUED, created_at=NOW - timedelta(hours=2))
    await _insert(engine, JobKind.CLEANUP, JobStatus.QUEUED, created_at=NOW - timedelta(minutes=5))
    # 더 오래된 작업이어도 대기 상태가 아니면 세지 않는다.
    await _insert(engine, JobKind.CLEANUP, JobStatus.SUCCEEDED, created_at=NOW - timedelta(days=3))

    report = await _report(engine)

    assert report.oldest_queued_seconds == 7200, (
        f"대기 중인 작업만 재야 하는데 가장 오래 기다린 나이가 {report.oldest_queued_seconds}초이다"
    )


async def test_대기_작업이_없으면_나이가_비어_있다(engine: AsyncEngine) -> None:
    await _insert(engine, JobKind.BACKUP, JobStatus.RUNNING, created_at=NOW - timedelta(days=3))

    assert (await _report(engine)).oldest_queued_seconds is None


async def test_마지막_시작_시각은_작업의_시작_시각_가운데_가장_늦은_것이다(
    engine: AsyncEngine,
) -> None:
    early = NOW - timedelta(hours=3)
    late = NOW - timedelta(minutes=20)
    await _insert(engine, JobKind.BACKUP, JobStatus.SUCCEEDED, started_at=early)
    await _insert(engine, JobKind.CLEANUP, JobStatus.RUNNING, started_at=late)
    await _insert(engine, JobKind.BACKUP, JobStatus.QUEUED, started_at=None)

    assert (await _report(engine)).last_started_at == late


async def test_가장_오래_기다린_나이는_소수점_아래를_버린다(engine: AsyncEngine) -> None:
    await _insert(
        engine, JobKind.CLEANUP, JobStatus.QUEUED, created_at=NOW - timedelta(seconds=90.9)
    )

    report = await _report(engine)

    assert report.oldest_queued_seconds == 90, f"나이가 {report.oldest_queued_seconds}초이다"


async def test_넣은_시각이_기준보다_뒤여도_나이는_음수가_아니라_0이다(engine: AsyncEngine) -> None:
    await _insert(engine, JobKind.CLEANUP, JobStatus.QUEUED, created_at=NOW + timedelta(seconds=5))

    report = await _report(engine)

    assert report.oldest_queued_seconds == 0, f"나이가 {report.oldest_queued_seconds}초이다"


async def test_작업의_옵션은_집계에_실리지_않는다(engine: AsyncEngine) -> None:
    marker = "표지-옵션-ZXQ"
    await _insert(engine, JobKind.BACKUP, JobStatus.QUEUED, options={"note": marker})

    report = await _report(engine)

    assert marker not in repr(report)
