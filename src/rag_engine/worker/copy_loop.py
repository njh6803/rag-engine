"""작업자의 반영 반복(qdrant-search 명세 "밀린 표시를 훑는 반영 반복").

작업을 처리하는 슬롯과 따로 돈다. 뜨자마자 한 번, 그 뒤에는 `poll_seconds`마다 한 차례를 돈다. 한
차례에 일이 진행됐으면 쉬지 않고 이어 돈다. 진행된 것이 없거나 쉬어야 하는 보고(문서와 상관없는
까닭, 컬렉션이 없다는 답, 데이터베이스의 일시 실패)면 다음 차례까지 쉰다. 컬렉션의 목록을 견주는
것은 1분마다다. 종료 신호가 오면 보내던 요청을 마치고 나가고, 못 마친 것은 표시가 남아 다음에
이어진다.

작업자가 뜨면 표시 없이 어긋난 사본을 한 번 견주고 주인 없는 컬렉션을 지운다(`check_copies`). 검색
저장소에 닿지 못하거나 데이터베이스가 일시 실패면 다음 차례에 다시 해, 처음 닿은 때에 견준다. 그
밖의 예외면 견주기를 그만두고 하루 한 번 도는 정리 작업에 맡긴다. 견주기가 남긴 표시는 반영이 이어서
고친다.

로그에는 채우기의 시작과 끝, 견준 버전, 지운 주인 없는 컬렉션의 수, 반영하지 못한 까닭을 남긴다.
까닭은 바뀔 때 한 번만 남긴다. UUID, 수, 시간만 싣는다(원칙 V). 예외는 종류만 남기고, 반영은 다음
차례에 다시 한다. 색인 작업이 사본을 고치며 한 일도 여기서 남긴다(`log_job_report`).
"""

import asyncio
import logging
from typing import Final
from uuid import UUID

from rag_engine.adapters.log_format import log_event
from rag_engine.app.check_copies import CopyCheck, check_copies
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import (
    SHARED_REASONS,
    CopyDeps,
    CopyFailed,
    CopyReport,
    SentRequest,
)
from rag_engine.domain.errors import CopyFailureReason, TransientFailure
from rag_engine.worker.copy_events import log_compared, log_copy_failed

logger = logging.getLogger(__name__)

# 컬렉션의 목록을 견주는 간격(초).
_COMPARE_EVERY_SECONDS: Final = 60.0


async def run_copy_loop(deps: CopyDeps, stop: asyncio.Event, *, poll_seconds: float) -> None:
    """`stop`이 설 때까지 사본을 채우고 밀린 표시를 반영한다."""
    failures = _FailureLog()
    clock = asyncio.get_running_loop().time
    compare_at = clock()
    checking = True
    while not stop.is_set():
        if checking:
            check = await _compare_at_startup(deps, stop)
            if check is not None:
                _log_check(check, failures)
                checking = not check.reached
        comparison = Comparison.DUE if clock() >= compare_at else Comparison.NOT_DUE
        if comparison is Comparison.DUE:
            compare_at = clock() + _COMPARE_EVERY_SECONDS
        report = await run_copy_cycle(deps, comparison=comparison, stopping=stop.is_set)
        _log_report(report, failures)
        if report.progressed and not report.resting:
            continue
        try:
            async with asyncio.timeout(poll_seconds):
                await stop.wait()
        except TimeoutError:
            pass


async def _compare_at_startup(deps: CopyDeps, stop: asyncio.Event) -> CopyCheck | None:
    """뜰 때의 견주기를 한 번 해 본 보고를 낸다. 데이터베이스가 일시 실패면 `None`이라 다음 차례에
    다시 한다. 그 밖의 예외는 남기고 빈 보고를 내 그만둔다. 견주기의 실패가 반영 반복을 멈추지
    않는다."""
    try:
        return await check_copies(deps.unit_of_work, deps.search_copy, stopping=stop.is_set)
    except TransientFailure as error:
        _log_error(error)
        return None
    except Exception as error:
        _log_error(error)
        return CopyCheck()


def _log_check(check: CopyCheck, failures: "_FailureLog") -> None:
    log_compared(logger, check.compared)
    if check.orphans_removed:
        log_event(logger, "copy_orphans_removed", collections=check.orphans_removed)
    failures.write(CopyReport(failures=check.failures))


def log_job_report(report: CopyReport, request_id: UUID) -> None:
    """색인 작업이 사본을 고치며 한 일을 남긴다. 사본이 받지 못한 것은 표시에 까닭이 적히고, 반영
    반복이 다시 넣다가 또 받지 못하면 그때 남긴다. 반복은 색인 작업의 성공을 모르므로, 앞서 같은
    까닭을 남긴 뒤 그것이 풀린 것을 스스로 보지 못했으면 다시 남기지 않는다. 컬렉션이 없다는 답만은
    사본을 새로 채우기 시작해 반복이 그 답을 다시 만나지 않으므로 여기서 남긴다."""
    _log_fills(report)
    for failure in report.failures:
        if failure.reason is CopyFailureReason.MISSING:
            log_copy_failed(logger, failure)
    for error in report.errors:
        log_event(
            logger,
            "job_copy_failed",
            level=logging.ERROR,
            request_id=request_id,
            exception=error,
        )


def _log_report(report: CopyReport, failures: "_FailureLog") -> None:
    _log_fills(report)
    failures.write(report)
    for error in report.errors:
        _log_error(error)


def _log_fills(report: CopyReport) -> None:
    for started in report.started:
        log_event(
            logger,
            "copy_fill_started",
            index_version_id=str(started.index_version_id),
            documents=started.documents,
        )
    for finished in report.finished:
        log_event(
            logger,
            "copy_fill_finished",
            duration_ms=finished.seconds * 1000,
            index_version_id=str(finished.index_version_id),
        )


def _log_error(error: Exception) -> None:
    """예외의 메시지는 싣지 않는다(`log_event`가 종류와 프레임만 싣는다)."""
    if isinstance(error, TransientFailure):
        log_event(
            logger,
            "copy_loop_database_unavailable",
            level=logging.WARNING,
            error_code=error.code.value,
        )
        return
    log_event(logger, "copy_loop_failed", level=logging.ERROR, exception=error)


class _FailureLog:
    """반영하지 못한 까닭을 바뀔 때 한 번만 남긴다. 문서와 상관없는 까닭은 하나로 세고, 그 밖의
    까닭은 (버전, 문서)마다 센다. 그 자리가 다시 성공하면 잊는다."""

    def __init__(self) -> None:
        self._shared: CopyFailureReason | None = None
        self._own: dict[tuple[UUID | None, UUID | None], CopyFailureReason] = {}

    def write(self, report: CopyReport) -> None:
        self._forget_recovered(report)
        for failure in report.failures:
            if self._changed(failure):
                log_copy_failed(logger, failure)

    def _changed(self, failure: CopyFailed) -> bool:
        if failure.reason in SHARED_REASONS:
            previous, self._shared = self._shared, failure.reason
        else:
            key = (failure.index_version_id, failure.document_id)
            previous = self._own.get(key)
            self._own[key] = failure.reason
        return previous is not failure.reason

    def _forget_recovered(self, report: CopyReport) -> None:
        for document_id, index_version_id in report.reflected:
            self._own.pop((index_version_id, document_id), None)
        for index_version_id in report.created:
            self._own.pop((index_version_id, None), None)
        # 버전과 상관없는 까닭은 컬렉션의 목록을 읽지 못한 것이다.
        if report.compared:
            self._own.pop((None, None), None)
        # 검색 저장소가 답했으면 풀린 것으로 본다. 자리가 없음은 조각을 넣은 때에만 풀린 것으로
        # 본다.
        answered = bool(report.sent or report.created or report.compared) and not report.resting
        if answered and (
            self._shared is not CopyFailureReason.NO_SPACE or SentRequest.UPSERT in report.sent
        ):
            self._shared = None
