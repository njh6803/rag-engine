"""작업자의 일정 확인 반복(source-sync 명세 "일정과 일정 확인", ADR 0022).

일정 확인은 작업을 처리하는 슬롯과 따로 돈다. 슬롯이 모두 오래 걸리는 작업에 잡혀 있어도 일정이
밀리지 않게 하려는 것이다. `poll_seconds`마다 `check_schedules`를 한 번 부르고, 종료 신호가 오면
기다리던 중이라도 바로 나간다. 확인이 실패하면(데이터베이스에 닿지 못했거나 예기치 않은 예외) 로그만
남기고 다음 주기에 다시 한다. 시각이 지난 원천은 다음 확인에서 그대로 시각이 지난 채로 남아 있다.

같은 확인이 하루에 한 번 정리 작업도 넣고(`check_cleanup`), 때가 된 켜진 백업 예약에는 백업
작업을 넣는다(`check_backup_schedules`, backup-upgrade 명세 "백업 예약"). 때가 된 켜진 평가 일정에는
회차를 넣는다(`check_evaluation_schedules`, eval-screen 명세 "일정과 알림"). 로그는 동기화 작업을
넣었거나 앞 동기화와 겹쳐 넣지 못했을 때, 정리 작업과 백업 작업을 넣었을 때, 평가의 회차를 넣었을
때만 한 줄씩 남긴다. 아무 일도 없는 주기는 조용하다. 원천과 예약의 이름, 일정·실행·기록·요청 ID만
싣고 설정 값은 싣지 않는다(원칙 V).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.adapters.log_format import FieldValue, log_event, log_event_fields
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.app.schedule_check import (
    ScheduledEvaluation,
    ScheduledSync,
    check_backup_schedules,
    check_cleanup,
    check_evaluation_schedules,
    check_schedules,
)
from rag_engine.domain.errors import ErrorCode, TransientFailure
from rag_engine.domain.evaluation_runs import RunStatus
from rag_engine.domain.ports import ScheduleCalculator, UnitOfWork

logger = logging.getLogger(__name__)

# 평가 일정의 회차가 남긴 실행의 상태마다의 로그 이름.
_EVALUATION_EVENTS: Final = {
    RunStatus.QUEUED: "schedule_evaluation_enqueued",
    RunStatus.NOT_STARTED: "schedule_evaluation_skipped",
    RunStatus.FAILED: "schedule_evaluation_failed",
}


@dataclass(frozen=True, slots=True)
class ScheduleDeps:
    """일정 확인에 필요한 것. 슬롯의 작업 단위를 세어 보는 시험이 있어서, 일정 확인은 자기 작업
    단위를 따로 받는다. `now`는 "지금 시각"이고 `reranker_installed`는 이 설치에 리랭커 서버가
    있는지다. 평가의 회차가 손으로 시작하는 요청과 같은 확인을 한다."""

    unit_of_work: UnitOfWork
    calculator: ScheduleCalculator
    now: Callable[[], datetime]
    backup_closing: BackupClosingDeps | None = None
    reranker_installed: bool = field(kw_only=True)


async def run_schedule_loop(
    schedules: ScheduleDeps, stop: asyncio.Event, *, poll_seconds: float
) -> None:
    """`stop`이 설 때까지 `poll_seconds`마다 일정을 한 번 확인한다."""
    while not stop.is_set():
        await check_once(schedules)
        try:
            async with asyncio.timeout(poll_seconds):
                await stop.wait()
        except TimeoutError:
            pass


async def check_once(schedules: ScheduleDeps) -> None:
    """일정 확인 한 번(원천의 동기화 일정, 정리 작업, 백업 예약, 평가 일정, 끊긴 백업 닫기)과 그
    로그. 실패는 밖으로 내지 않고 로그로만 남긴다. 하나가 실패해도 나머지를 돌린다."""
    await _guarded("sources", _check_sources, schedules)
    await _guarded("cleanup", _check_cleanup, schedules)
    await _guarded("backups", _check_backups, schedules)
    await _guarded("evaluations", _check_evaluations, schedules)
    if schedules.backup_closing is not None:
        # 이 도우미는 실패를 스스로 로그로 남기고 밖으로 내지 않는다.
        await close_and_log(
            logger, schedules.unit_of_work, schedules.backup_closing, schedules.now()
        )


async def _check_sources(schedules: ScheduleDeps) -> None:
    handled = await check_schedules(
        schedules.unit_of_work, schedules.calculator, now=schedules.now()
    )
    for item in handled:
        _log_handled(item)


async def _check_cleanup(schedules: ScheduleDeps) -> None:
    job = await check_cleanup(schedules.unit_of_work, schedules.calculator, now=schedules.now())
    if job is not None:
        log_event(
            logger, "schedule_cleanup_enqueued", request_id=job.request_id, job_id=str(job.id)
        )


async def _check_backups(schedules: ScheduleDeps) -> None:
    started = await check_backup_schedules(
        schedules.unit_of_work, schedules.calculator, now=schedules.now()
    )
    for item in started:
        log_event(
            logger,
            "schedule_backup_enqueued",
            request_id=item.request_id,
            schedule=item.schedule_name,
            job_id=str(item.job_id),
        )


async def _check_evaluations(schedules: ScheduleDeps) -> None:
    async for item in check_evaluation_schedules(
        schedules.unit_of_work,
        schedules.calculator,
        reranker_installed=schedules.reranker_installed,
        now=schedules.now(),
    ):
        _log_evaluation(item)


def _log_evaluation(item: ScheduledEvaluation) -> None:
    event = _EVALUATION_EVENTS[item.status]
    fields: dict[str, FieldValue] = {
        "schedule_id": str(item.schedule_id),
        "run_id": str(item.run_id),
    }
    if item.status is RunStatus.NOT_STARTED and item.reason is not None:
        fields["reason"] = item.reason.value
    if item.status is RunStatus.FAILED and item.reason is not None:
        fields["error_code"] = item.reason.value
    level = logging.WARNING if item.status is RunStatus.FAILED else logging.INFO
    log_event_fields(logger, event, fields, level=level, request_id=item.request_id)


async def _guarded(
    name: str, check: Callable[[ScheduleDeps], Awaitable[None]], schedules: ScheduleDeps
) -> None:
    """`name`은 어느 확인(`sources`, `cleanup`, `backups`, `evaluations`)이 실패했는지 로그에
    남기려는 이름이다."""
    try:
        await check(schedules)
    except TransientFailure as failure:
        log_event(
            logger,
            "schedule_check_failed",
            level=logging.WARNING,
            check=name,
            error_code=failure.code.value,
        )
    except Exception as error:
        # 일정 확인이 죽으면 일정이 모두 선다. 예외의 종류는 가리지 않고 알린 뒤 다음 주기에 다시
        # 한다.
        log_event(logger, "schedule_check_failed", level=logging.ERROR, check=name, exception=error)


def _log_handled(item: ScheduledSync) -> None:
    if item.started:
        log_event(
            logger,
            "schedule_sync_enqueued",
            request_id=item.request_id,
            source=item.source,
            sync_record_id=str(item.sync_record_id),
            job_id=str(item.job_id),
        )
        return
    log_event(
        logger,
        "schedule_sync_skipped",
        request_id=item.request_id,
        source=item.source,
        sync_record_id=str(item.sync_record_id),
        reason=ErrorCode.SYNC_IN_PROGRESS.value,
    )
