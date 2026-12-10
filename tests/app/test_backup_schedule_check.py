"""작업자의 일정 확인이 백업 예약의 때를 보고 백업 작업을 넣는다(backup-upgrade 티켓 11, 명세
"백업 예약", "한 번에 하나와 끊긴 백업", 스토리 2, 7, 12, 25).

선례는 가져오는 원천의 일정 확인 시험(`test_schedule_check.py`)이다. 시계를 기다리지 않고 "지금
시각"을 넣어 일정 확인을 한 번 돌린다. 실제 테스트 PostgreSQL 위에서 `backup` 작업 행과 예약의 다음
실행 시각을 읽어 판정한다.
"""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_schedule_world import (
    add_backup_schedule,
    backup_job_rows,
    close_backup_jobs,
    schedule_named,
)
from tests.support.schedule_sources import CHECK_TIME, SEOUL_CALCULATOR

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.backup_schedules import BackupSchedules
from rag_engine.app.request_backup import request_backup_now
from rag_engine.app.schedule_check import check_backup_schedules
from rag_engine.domain.backups import BackupJobOptions, BackupTrigger
from rag_engine.domain.identifiers import new_id

PAST = CHECK_TIME - timedelta(minutes=5)
NEXT_HOUR = datetime(2026, 11, 20, 22, 0, tzinfo=UTC)
GENEROUS = 20.0


async def test_때가_된_켜진_예약에_백업_작업을_넣고_다음_실행_시각을_지금_다음으로_옮긴다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    daily = await add_backup_schedule(unit_of_work, "daily", next_run_at=PAST)

    started = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    [job] = await backup_job_rows(engine)
    assert job.status == "queued"
    assert (
        job.options == BackupJobOptions(BackupTrigger.SCHEDULE, schedule_id=daily.id).to_mapping()
    )
    assert [(item.schedule_name, item.schedule_id, item.job_id) for item in started] == [
        ("daily", daily.id, job.id)
    ]
    assert (await schedule_named(unit_of_work, "daily")).next_run_at == NEXT_HOUR


async def test_같은_시각으로_한_번_더_돌려도_백업_작업이_하나다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await add_backup_schedule(unit_of_work, "daily", next_run_at=PAST)

    first = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)
    second = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    assert len(first) == 1
    assert second == []
    assert len(await backup_job_rows(engine)) == 1


async def test_작업자가_꺼져_여러_번_놓친_예약도_한_번만_넣고_지금_다음의_시각으로_옮긴다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await add_backup_schedule(unit_of_work, "daily", next_run_at=CHECK_TIME - timedelta(days=3))

    await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    assert len(await backup_job_rows(engine)) == 1
    assert (await schedule_named(unit_of_work, "daily")).next_run_at == NEXT_HOUR


async def test_다음_실행_시각이_아직_오지_않았으면_넣지_않고_정각이면_넣는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    later = await add_backup_schedule(
        unit_of_work, "later", next_run_at=CHECK_TIME + timedelta(seconds=1)
    )

    assert await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME) == []
    assert await backup_job_rows(engine) == []
    assert (await schedule_named(unit_of_work, "later")).next_run_at == later.next_run_at

    exact = await add_backup_schedule(unit_of_work, "exact", next_run_at=CHECK_TIME)
    started = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)
    assert [item.schedule_id for item in started] == [exact.id]


async def test_꺼진_예약에는_때가_지났어도_백업_작업을_넣지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await add_backup_schedule(unit_of_work, "off", enabled=False, next_run_at=None)
    await add_backup_schedule(unit_of_work, "stale", enabled=False, next_run_at=PAST)

    started = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    assert started == []
    assert await backup_job_rows(engine) == []
    assert (await schedule_named(unit_of_work, "stale")).next_run_at == PAST


async def test_대기_중이거나_도는_백업_작업이_있으면_넣지_않고_다음_실행_시각도_옮기지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await add_backup_schedule(unit_of_work, "daily", next_run_at=PAST)
    earlier = await request_backup_now(unit_of_work, request_id=new_id(), now=PAST)

    started = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    assert started == []
    assert [job.id for job in await backup_job_rows(engine)] == [earlier.id]
    assert (await schedule_named(unit_of_work, "daily")).next_run_at == PAST


async def test_앞_백업이_끝난_뒤의_일정_확인에서_다시_넣고_그때_다음_실행_시각을_옮긴다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    daily = await add_backup_schedule(unit_of_work, "daily", next_run_at=PAST)
    await request_backup_now(unit_of_work, request_id=new_id(), now=PAST)
    await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)
    await close_backup_jobs(engine)

    started = await check_backup_schedules(
        unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME + timedelta(seconds=5)
    )

    assert [item.schedule_id for item in started] == [daily.id]
    assert len(await backup_job_rows(engine)) == 2
    assert (await schedule_named(unit_of_work, "daily")).next_run_at == NEXT_HOUR


async def test_두_예약의_때가_겹치면_하나만_넣고_다른_하나는_앞_백업이_끝난_뒤에_넣는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    first = await add_backup_schedule(unit_of_work, "first", next_run_at=PAST)
    second = await add_backup_schedule(unit_of_work, "second", next_run_at=PAST)

    together = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    assert [item.schedule_id for item in together] == [first.id]
    assert (await schedule_named(unit_of_work, "first")).next_run_at == NEXT_HOUR
    assert (await schedule_named(unit_of_work, "second")).next_run_at == PAST

    await close_backup_jobs(engine)
    later = await check_backup_schedules(
        unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME + timedelta(seconds=5)
    )

    assert [item.schedule_id for item in later] == [second.id]
    assert (await schedule_named(unit_of_work, "second")).next_run_at == NEXT_HOUR


async def test_더_오래_밀린_예약이_먼저_들어간다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await add_backup_schedule(unit_of_work, "a-recent", next_run_at=PAST)
    older = await add_backup_schedule(
        unit_of_work, "z-older", next_run_at=PAST - timedelta(hours=2)
    )

    started = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME)

    assert [item.schedule_id for item in started] == [older.id]


async def test_꺼_둔_동안_지난_때의_백업은_다시_켜도_몰아서_만들지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    schedules = BackupSchedules(unit_of_work, SEOUL_CALCULATOR)
    await add_backup_schedule(unit_of_work, "daily", next_run_at=CHECK_TIME + timedelta(hours=1))
    await schedules.disable("daily", now=CHECK_TIME)
    turned_on = CHECK_TIME + timedelta(hours=3, minutes=10)  # 꺼 둔 동안 22시와 23시가 지났다.

    await schedules.enable("daily", now=turned_on)
    started = await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=turned_on)

    assert started == []
    assert await backup_job_rows(engine) == []
    following = (await schedule_named(unit_of_work, "daily")).next_run_at
    assert following is not None
    assert following == datetime(2026, 11, 21, 1, 0, tzinfo=UTC)
    assert following > turned_on


async def test_예약을_끄는_요청이_행을_잡고_있으면_일정_확인은_기다리지_않고_건너뛴다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    await add_backup_schedule(unit_of_work, "daily", next_run_at=PAST)

    async with unit_of_work.begin() as editing:
        locked = await editing.backup_schedules.lock_by_name("daily")
        assert locked is not None
        started = await asyncio.wait_for(
            check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=CHECK_TIME), GENEROUS
        )
        assert started == []
        await editing.backup_schedules.update(
            replace(locked, enabled=False, next_run_at=None, updated_at=CHECK_TIME)
        )

    after = await schedule_named(unit_of_work, "daily")
    assert (after.enabled, after.next_run_at) == (False, None)
    assert await backup_job_rows(engine) == []


async def test_꺼진_예약에는_다음_실행_시각을_다시_적지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    daily = await add_backup_schedule(unit_of_work, "daily", enabled=False, next_run_at=None)

    async with unit_of_work.begin() as transaction:
        written = await transaction.backup_schedules.set_next_run_at(daily.id, NEXT_HOUR)

    assert written is False
    assert (await schedule_named(unit_of_work, "daily")).next_run_at is None
