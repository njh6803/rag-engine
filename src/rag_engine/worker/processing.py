"""작업자의 작업 처리와 한 번 돌기 입구(명세 "수집 파이프라인과 작업", 티켓 07, 13).

`run_once`는 지금 꺼낼 수 있는 작업을 더는 없을 때까지 하나씩 꺼내 처리하고 돌아온다. 테스트와 첫
왕복이 쓰는 입구다. 상시로 도는 작업자(`LISTEN`, 폴링, 동시 처리, 종료 신호)는 `service.py`다.

`lease_seconds`를 주면 처리하는 동안 그 삼분의 일마다 작업 담당 기록의 기한을 늘린다. 연장이 작업
행 조건에 걸리면 작업 담당 기록의 기한이 끝나 다른 작업자가 가져간 것이라 처리를 멈추고 그 시도를
버린다. 시도 횟수를 이미 다 쓴 작업을 작업 담당 기록 인수로 꺼냈으면 다시 돌리지 않고
`worker_lost`로 끝낸다. 동기 CPU 호출(청킹의 문장 분리와 키워드 토큰화)은 이벤트 루프 안에서
부르므로 아주 큰 문서에서는 연장이 늦을 수 있다. 그래도 작업 담당 기록을 잃은 시도는 작업 행 조건에
걸려 문서에도 작업 행에도 쓰지 못하므로 데이터는 어긋나지 않는다. 다만 인수마다 시도 횟수가
오르므로, 작업 담당 기록의 기한보다 오래 루프를 막는 문서는 인수가 되풀이되다 `worker_lost`로 끝날
수 있다.

작업 하나는 `job_started`와 `job_finished` 이벤트를 남기고, 끝낸 뒤 물러난 버전에 남은 것을 정리하면
`retired_version_cleaned`(버전 ID, 지식베이스 ID, 지운 조각 수)를, 정리가 실패하면
`retired_cleanup_failed`를, 검색 컬렉션을 지우지 못하면 `copy_failed`(버전 ID, 까닭)를 남긴다.
정리 작업은 견준 버전마다 `copy_compared`(버전 ID, 견준 조각 수, 어긋났는데 표시가 없던 문서 수)를
남긴다.
요청 ID는 작업 행이 든 수집 요청의 ID다.
싣는 칸은 작업 ID, 종류, 문서 ID, 시도 횟수, 결과, 오류 코드, 파싱·임베딩·쓰기 지연이고 문서의 키와
제목은 싣지 않는다(원칙 V). 결과는 작업이 시도 뒤에 놓인 상태다. 성공은 `succeeded`, 영구 실패는
`failed`, 다시 예약한 일시 실패는 `queued`, 작업 담당 기록을 잃은 시도는 `lost`이고, 오류 코드는
실패한 시도의 것이다(이미 끝난 평가 실행의 작업은 그 실행의 끝을 싣는다). 실패한 시도도 그때까지의
지연을 싣는다.

파싱의 영구 실패는 08이 문서와 색인에 적고 이 모듈이 작업을 재시도 없이 `failed`와 그 코드로
끝낸다. 일시 실패는 시도가 남아 있으면 백오프 뒤로 다시 예약하고 다 썼으면 재시도 소진으로 끝낸다.
어느 갈래에도 들지 않는 예외는 `job_crashed`를 남기고 `internal_error`로 다시 예약하지 않고
재시도 소진과 같이 끝낸다(`app/job_failure.py`).
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum, auto
from typing import Final
from uuid import UUID

from rag_engine.adapters.log_format import log_event, log_event_fields
from rag_engine.app.cleanup import CleanupCounts, CleanupDeps, run_cleanup
from rag_engine.app.delete_source import delete_source_documents
from rag_engine.app.evaluation_run_failure import close_failed_run
from rag_engine.app.group_move import move_source_documents
from rag_engine.app.index_document import (
    IndexDocumentDeps,
    IndexResult,
    IndexTimer,
    IndexTimings,
    index_document,
)
from rag_engine.app.job_failure import (
    exhaust,
    return_evaluation,
    saved_result_count,
    settle_transient_failure,
)
from rag_engine.app.judge_evaluation import judge_evaluation
from rag_engine.app.reconcile_knowledge_base import (
    ReconcileCounts,
    ReconcileDeps,
    run_reconcile,
)
from rag_engine.app.restore_source import restore_source_documents
from rag_engine.app.retire_cleanup import clean_retired_versions
from rag_engine.app.run_evaluation import run_evaluation
from rag_engine.app.sync_source import (
    SyncCounts,
    SyncDeps,
    SyncLogLevel,
    SyncLogLine,
    close_after_source_deleted,
    sync_source,
)
from rag_engine.domain.backups import BackupJobOptions
from rag_engine.domain.entities import EVALUATION_JOB_KINDS, Job, JobKind, JobStatus
from rag_engine.domain.errors import (
    AttemptLostError,
    ErrorCode,
    JudgeUnavailable,
    RagEngineError,
    TransientFailure,
)
from rag_engine.domain.ports import JobOutcome, Transaction
from rag_engine.worker.backup_job import run_backup_job
from rag_engine.worker.copy_events import log_compared, log_copy_failed, log_undeleted
from rag_engine.worker.copy_loop import log_job_report

logger = logging.getLogger(__name__)

_MS_PER_SECOND: Final = 1000.0
_LOG_LEVELS: Final = {SyncLogLevel.INFO: logging.INFO, SyncLogLevel.WARNING: logging.WARNING}
# 작업 담당 기록의 기한 안에서 연장하는 횟수. 간격은 앞 연장이 끝난 뒤부터 센다. 연장 한 번이 그
# 기한의 삼분의 일 안에 실패로 돌아오면 기한이 끝나기 전에 한 번 더 시도한다.
_EXTENSIONS_PER_LEASE: Final = 3

type _Settle = Callable[[IndexDocumentDeps, Job, ErrorCode], Awaitable[JobOutcome]]
type _Evaluation = Callable[[IndexDocumentDeps, Job], Coroutine[object, object, JobOutcome]]


class _JobRow(Enum):
    """작업 행을 누가 쓰는가. 다시 예약하기, 재시도 소진, 평가 유스케이스는 잠금 순서 안에서 자기
    작업 단위가 이미 쓰고(`WRITTEN`), 나머지는 `process_job`이 이어서 끝낸다(`PENDING`)."""

    PENDING = auto()
    WRITTEN = auto()


@dataclass(frozen=True, slots=True)
class _Settled:
    """시도가 끝난 모양. `outcome`이 `None`이면 작업 담당 기록을 잃은 시도다."""

    outcome: JobOutcome | None
    timings: IndexTimings
    job_row: _JobRow = _JobRow.PENDING


async def run_once(deps: IndexDocumentDeps, *, worker_id: str, lease_seconds: float) -> int:
    """꺼낼 수 있는 작업을 모두 처리하고 처리한 수를 낸다."""
    processed = 0
    while True:
        async with deps.unit_of_work.begin() as transaction:
            job = await transaction.jobs.claim(worker_id, deps.now(), lease_seconds)
        if job is None:
            return processed
        await process_job(deps, job, lease_seconds=lease_seconds)
        processed += 1


async def process_job(
    deps: IndexDocumentDeps,
    job: Job,
    *,
    lease_seconds: float | None = None,
    stop: asyncio.Event | None = None,
) -> None:
    """꺼낸 작업 하나를 처리한다. `lease_seconds`가 `None`이면 작업 담당 기록의 기한을 늘리지 않는다
    (한 번에 끝나는 시험용이다. 작업자는 항상 그 기한을 준다). `stop`은 작업자가 받은 멈추라는
    신호이고 백업 작업과 평가·판정 작업이 본다. 백업 작업은 멈춰 `interrupted`로 닫고, 평가 작업은
    도는 질의를, 판정 작업은 보낸 요청의 답을 버리고 작업을 대기 중으로 되돌린다. 주지 않으면 멈추지
    않는다."""
    started = time.perf_counter()
    log_event(
        logger,
        "job_started",
        request_id=job.request_id,
        job_id=str(job.id),
        kind=job.kind.value,
        document_id=_text(job.document_id),
        source_id=_text(job.source_id),
        attempts=job.attempts,
    )
    if job.kind is JobKind.BACKUP:
        settled = await _run_backup(deps, job, stop if stop is not None else asyncio.Event())
    else:
        settled = await _run(deps, job, lease_seconds, stop)
    outcome, timings = settled.outcome, settled.timings
    if outcome is not None and settled.job_row is _JobRow.PENDING:
        outcome = await _finish(deps, job, outcome)
    log_event(
        logger,
        "job_finished",
        level=logging.INFO if outcome is None or outcome.error_code is None else logging.WARNING,
        request_id=job.request_id,
        duration_ms=(time.perf_counter() - started) * _MS_PER_SECOND,
        job_id=str(job.id),
        kind=job.kind.value,
        document_id=_text(job.document_id),
        source_id=_text(job.source_id),
        attempts=job.attempts,
        result="lost" if outcome is None else outcome.status.value,
        error_code=None
        if outcome is None or outcome.error_code is None
        else outcome.error_code.value,
        parse_ms=timings.parse_ms,
        embedding_ms=timings.embedding_ms,
        write_ms=timings.write_ms,
    )
    await _clean_retired_versions(deps, job)


def _text(identifier: UUID | None) -> str | None:
    return None if identifier is None else str(identifier)


async def _clean_retired_versions(deps: IndexDocumentDeps, job: Job) -> None:
    """작업을 마친 뒤 물러난 버전에 남은 검색 컬렉션, 색인, 조각을 트랜잭션 밖에서 정리한다.
    전환은 어느 작업이 마지막 `pending`을 끝냈는가에 달려 있고 반영 반복이 커밋하기도 해, 이
    작업이 전환했는지는 묻지 않고 남은 것이 있는지만 본다. 반영 반복이 전환해 남은 것은 다음 작업,
    재색인 시작, 하루 한 번의 정리 작업이 치운다. 정리가 실패해도 작업의 결과는
    그대로이고 다음 정리가 다시 지운다."""
    try:
        cleaned = await clean_retired_versions(
            deps.maintenance,
            deps.search_copy,
            on_undeleted=lambda version_id, reason: log_undeleted(logger, job, version_id, reason),
        )
    except Exception as error:  # 정리의 실패가 이미 끝난 작업을 되돌리지 않는다
        log_event(
            logger,
            "retired_cleanup_failed",
            level=logging.ERROR,
            request_id=job.request_id,
            exception=error,
        )
        return
    for version in cleaned:
        log_event(
            logger,
            "retired_version_cleaned",
            request_id=job.request_id,
            index_version_id=str(version.index_version_id),
            knowledge_base_id=_text(version.knowledge_base_id),
            chunks_deleted=version.chunks_deleted,
        )


async def _finish(deps: IndexDocumentDeps, job: Job, outcome: JobOutcome) -> JobOutcome | None:
    """작업 행을 끝낸 상태로 쓴다. 끝내기 직전에 작업 담당 기록을 잃었으면 작업 행은 새 작업자의
    것이라 쓰지 못하고 `None`을 낸다."""
    try:
        async with deps.unit_of_work.begin() as transaction:
            # 평가나 판정의 작업을 실패로 닫으면 실행(판정)도 같은 작업 단위에서 닫는다.
            outcome = await close_failed_run(transaction, job, outcome, deps.now())
            await transaction.jobs.finish(job, outcome, deps.now())
    except AttemptLostError:
        return None
    return outcome


async def _run(
    deps: IndexDocumentDeps,
    job: Job,
    lease_seconds: float | None,
    stop: asyncio.Event | None,
) -> _Settled:
    """유스케이스를 돌려 끝난 모양을 낸다. 작업 담당 기록을 잃은 시도는 끝낼 작업 행이 이미 남의
    것이라 끝난 모양이 `None`이다. 일시 실패는 다시 예약하거나 재시도 소진으로, 어느 갈래에도 들지
    않는 예외는 `internal_error`로 재시도 소진과 같이 끝낸다. 시도를 이미 다 쓴 작업을 작업 담당
    기록 인수로 꺼낸 시도는 유스케이스를 돌리지 않고 `worker_lost`로 재시도 소진과 같이 끝낸다.
    실패한 시도도 그때까지의 지연을 싣는다."""
    timer = IndexTimer()
    measured_before: int | None = None
    if deps.retry.is_overrun(job.attempts):
        return await _settle(deps, job, timer, ErrorCode.WORKER_LOST, exhaust)
    try:
        if job.kind in EVALUATION_JOB_KINDS:
            measured_before = await saved_result_count(deps, job)
        result: IndexResult = await _dispatch(deps, job, timer, lease_seconds, stop)
    except AttemptLostError:
        return _Settled(None, timer.timings())
    except TransientFailure as failure:
        category = failure.category if isinstance(failure, JudgeUnavailable) else None
        return await _settle(
            deps,
            job,
            timer,
            failure.code,
            lambda deps, job, code: settle_transient_failure(
                deps, job, code, measured_before, category
            ),
        )
    except RagEngineError as error:
        return _Settled(JobOutcome(JobStatus.FAILED, error.code), timer.timings())
    except Exception as error:  # 어느 갈래에도 들지 않는 예외는 `internal_error`다
        _log_crashed(job, error)
        return await _settle(deps, job, timer, ErrorCode.INTERNAL_ERROR, exhaust)
    if job.kind in EVALUATION_JOB_KINDS:
        # 평가와 판정은 실행과 작업 행을 같은 작업 단위에서 스스로 닫는다.
        return _Settled(result.outcome, result.timings, _JobRow.WRITTEN)
    return _Settled(result.outcome, result.timings)


async def _run_backup(deps: IndexDocumentDeps, job: Job, stop: asyncio.Event) -> _Settled:
    """백업 작업을 처리한다. 백업을 만드는 유스케이스가 기한 늘리기와 작업 행 닫기를 스스로 하므로
    닫은 상태로 돌려준다(`_JobRow.WRITTEN`). 다른 종류와 달리 일시 실패도 다시 예약하지 않는다. 한
    번 실패하면 실패 기록 하나를 남기고 끝내는 것이 명세다. 유스케이스가 닫지 못한 채 예외로 끝나면
    (데이터베이스에 닿지 못했다, 짐작하지 못한 오류) 작업 행은 도는 상태로 남고, 기한이 지난 뒤
    끊긴 백업을 닫는 쪽(`close_interrupted_backups`)이 `interrupted` 기록과 함께 닫는다."""
    timings = IndexTimer().timings()
    if deps.backup is None:
        raise RuntimeError("이 작업자는 백업 작업을 만들 수단을 받지 못했다")
    try:
        options = BackupJobOptions.from_mapping(job.options)
    except ValueError:
        # 옵션 칸을 읽지 못하면 파일 없이 내부 오류로 닫는다. 작업 행은 아직 도는 상태다.
        return _Settled(JobOutcome(JobStatus.FAILED, ErrorCode.INTERNAL_ERROR), timings)
    try:
        outcome = await run_backup_job(deps.backup, job, options, stop=stop)
    except TransientFailure as failure:
        log_event(
            logger,
            "backup_job_abandoned",
            level=logging.WARNING,
            request_id=job.request_id,
            job_id=str(job.id),
            error_code=failure.code.value,
        )
        return _Settled(None, timings)
    except Exception as error:  # 어느 갈래에도 들지 않는 예외도 작업을 다시 예약하지 않는다
        _log_crashed(job, error)
        return _Settled(None, timings)
    return _Settled(outcome, timings, _JobRow.WRITTEN)


def _log_crashed(job: Job, error: Exception) -> None:
    log_event(
        logger,
        "job_crashed",
        level=logging.ERROR,
        request_id=job.request_id,
        exception=error,
    )


async def _dispatch(
    deps: IndexDocumentDeps,
    job: Job,
    timer: IndexTimer,
    lease_seconds: float | None,
    stop: asyncio.Event | None,
) -> IndexResult:
    """작업의 종류로 유스케이스를 고른다. 색인 작업은 `index_document`, 동기화 작업은
    `sync_source`, 원천 삭제 작업은 `delete_source_documents`, 원천 복구 작업은
    `restore_source_documents`, 그룹 옮기기 작업은
    `move_source_documents`, 정리 작업은 `run_cleanup`, 맞추기 작업은 `run_reconcile`, 평가 작업은
    `run_evaluation`, 판정 작업은 `judge_evaluation`이다."""
    if job.kind is JobKind.INDEX_DOCUMENT:
        indexed = await _leased(deps, job, lease_seconds, lambda: index_document(deps, job, timer))
        log_job_report(indexed.copies, job.request_id)
        return indexed
    if job.kind is JobKind.SYNC_SOURCE:
        sync_deps = _sync_deps(deps)
        counts = SyncCounts()
        outcome = await _leased(
            deps,
            job,
            lease_seconds,
            lambda: sync_source(sync_deps, job, counts),
            on_source_deleted=lambda: close_after_source_deleted(sync_deps, job, counts),
        )
        return IndexResult(outcome=outcome, timings=timer.timings())
    if job.kind is JobKind.DELETE_SOURCE:
        outcome = await _leased(
            deps,
            job,
            lease_seconds,
            lambda: delete_source_documents(deps.unit_of_work, job),
        )
        return IndexResult(outcome=outcome, timings=timer.timings())
    if job.kind is JobKind.RESTORE_SOURCE:
        outcome = await _leased(
            deps,
            job,
            lease_seconds,
            lambda: restore_source_documents(deps.unit_of_work, job, deps.now),
        )
        return IndexResult(outcome=outcome, timings=timer.timings())
    if job.kind is JobKind.MOVE_SOURCE_GROUP:
        outcome = await _leased(
            deps,
            job,
            lease_seconds,
            lambda: move_source_documents(deps.unit_of_work, job, deps.now),
        )
        return IndexResult(outcome=outcome, timings=timer.timings())
    if job.kind is JobKind.CLEANUP:
        counts = await _leased(
            deps, job, lease_seconds, lambda: run_cleanup(_cleanup_deps(deps), job)
        )
        _log_cleanup(job, counts)
        return IndexResult(JobOutcome(JobStatus.SUCCEEDED, None), timer.timings())
    if job.kind is JobKind.RECONCILE_KNOWLEDGE_BASE:
        reconciled = await _leased(
            deps, job, lease_seconds, lambda: run_reconcile(_reconcile_deps(deps, job), job)
        )
        _log_reconcile(job, reconciled)
        return IndexResult(JobOutcome(JobStatus.SUCCEEDED, None), timer.timings())
    if job.kind in EVALUATION_JOB_KINDS:
        usecase = run_evaluation if job.kind is JobKind.RUN_EVALUATION else judge_evaluation
        outcome = await _leased(
            deps, job, lease_seconds, lambda: _evaluate(deps, job, stop, usecase)
        )
        return IndexResult(outcome=outcome, timings=timer.timings())
    raise RuntimeError("이 작업자가 처리하지 못하는 종류의 작업이다")


async def _evaluate(
    deps: IndexDocumentDeps,
    job: Job,
    stop: asyncio.Event | None,
    usecase: _Evaluation,
) -> JobOutcome:
    """평가나 판정을 돌리다가 종료 신호가 서면, 돌던 질의(보낸 판정 요청)를 기다리지 않고 취소한 뒤
    작업을 대기 중으로 되돌린다. 취소가 닿기 전에 끝난 결과는 버리지 않는다."""
    if stop is None:
        return await usecase(deps, job)
    work = asyncio.create_task(usecase(deps, job))
    stopping = asyncio.create_task(stop.wait())
    try:
        await asyncio.wait({work, stopping}, return_when=asyncio.FIRST_COMPLETED)
        if work.done():
            return work.result()
        work.cancel()
        await asyncio.gather(work, return_exceptions=True)
        if not work.cancelled():
            error = work.exception()
            if error is None:
                return work.result()
            # 멈추는 중에 난 오류다. 다시 꺼낸 시도가 같은 일을 하므로 작업을 되돌린다.
            log_event(
                logger,
                "evaluation_stop_error",
                level=logging.WARNING,
                request_id=job.request_id,
                exception=error,
            )
        return await return_evaluation(deps, job)
    finally:
        work.cancel()
        stopping.cancel()
        await asyncio.gather(work, stopping, return_exceptions=True)


def _cleanup_deps(deps: IndexDocumentDeps) -> CleanupDeps:
    return CleanupDeps(
        unit_of_work=deps.unit_of_work,
        blob_store=deps.blob_store,
        now=deps.now,
        deleted_retention_days=deps.deleted_retention_days,
        sync_record_retention_days=deps.sync_record_retention_days,
        search_timings=deps.search_timings,
        search_timing_retention_days=deps.search_timing_retention_days,
        evaluation_retention_days=deps.evaluation_retention_days,
        search_copy=deps.search_copy,
    )


def _log_cleanup(job: Job, counts: CleanupCounts) -> None:
    """정리 작업이 끝에 남기는 한 줄. 개수만 싣고 문서의 키와 원천의 이름은 싣지 않는다(원칙 V)."""
    log_event(
        logger,
        "cleanup_finished",
        request_id=job.request_id,
        job_id=str(job.id),
        documents_purged=counts.documents_purged,
        sources_purged=counts.sources_purged,
        blobs_removed=counts.blobs_removed,
        sync_records_deleted=counts.sync_records_deleted,
        jobs_requeued=counts.jobs_requeued,
        search_timings_deleted=counts.search_timings_deleted,
        evaluation_runs_deleted=counts.evaluation_runs_deleted,
        rerank_scores_deleted=counts.rerank_scores_deleted,
        judgment_records_deleted=counts.judgment_records_deleted,
        reconcile_jobs_requested=counts.reconcile_jobs_requested,
        orphan_collections_removed=counts.copy_check.orphans_removed,
    )
    log_compared(logger, counts.copy_check.compared, request_id=job.request_id)
    for failure in counts.copy_check.failures:
        log_copy_failed(logger, failure, request_id=job.request_id)


def _reconcile_deps(deps: IndexDocumentDeps, job: Job) -> ReconcileDeps:
    return ReconcileDeps(
        unit_of_work=deps.unit_of_work,
        maintenance=deps.maintenance,
        search_copy=deps.search_copy,
        now=deps.now,
        on_undeleted=lambda version_id, reason: log_undeleted(logger, job, version_id, reason),
    )


def _log_reconcile(job: Job, counts: ReconcileCounts) -> None:
    """맞추기 작업이 끝에 남기는 한 줄. 개수만 싣고 문서의 키, 그룹과 지식베이스의 이름은 싣지
    않는다(원칙 V)."""
    log_event(
        logger,
        "reconcile_finished",
        request_id=job.request_id,
        job_id=str(job.id),
        knowledge_base_id=_text(job.reconcile_knowledge_base_id),
        knowledge_base_found=counts.knowledge_base_found,
        vector_indexes_created=counts.vector_indexes_created,
        index_jobs_enqueued=counts.index_jobs_enqueued,
        chunks_deleted=counts.chunks_deleted,
        versions_cleaned=counts.versions_cleaned,
    )


def _sync_deps(deps: IndexDocumentDeps) -> SyncDeps:
    return SyncDeps(
        unit_of_work=deps.unit_of_work,
        connectors=deps.connectors,
        source_read_timeout_seconds=deps.source_read_timeout_seconds,
        max_upload_bytes=deps.max_upload_bytes,
        now=deps.now,
        log=_log_sync_line,
    )


def _log_sync_line(line: SyncLogLine) -> None:
    log_event_fields(
        logger,
        line.event,
        line.fields,
        level=_LOG_LEVELS[line.level],
        request_id=line.request_id,
        duration_ms=line.duration_ms,
    )


class _LeaseEnd(Enum):
    """작업 담당 기록의 기한을 늘리는 쪽이 일을 멈추라고 알리는 까닭. `LOST`는 작업 담당 기록을
    잃은 것이고, `SOURCE_DELETED`는 동기화가 가리키는 원천에 지움 표시가 선 것이다."""

    LOST = auto()
    SOURCE_DELETED = auto()


async def _leased[Result](
    deps: IndexDocumentDeps,
    job: Job,
    lease_seconds: float | None,
    make_work: Callable[[], Coroutine[object, object, Result]],
    *,
    on_source_deleted: Callable[[], Awaitable[Result]] | None = None,
) -> Result:
    """유스케이스를 돌리면서 작업 담당 기록의 기한을 늘린다. 연장이 작업 담당 기록을 잃었다고 알리면
    유스케이스를 취소하고 `AttemptLostError`를 올린다. 동기화의 연장이 원천의 지움 표시를 보면
    유스케이스를 취소하고 `on_source_deleted`로 그 시도를 마무리한다(시도를 버리지 않는다).
    유스케이스가 끝나거나 실패하면 연장을 멈춘다."""
    if lease_seconds is None:
        return await make_work()
    work = asyncio.create_task(make_work())
    keeper = asyncio.create_task(_keep_lease(deps, job, lease_seconds))
    try:
        await asyncio.wait({work, keeper}, return_when=asyncio.FIRST_COMPLETED)
        if work.done():
            return work.result()
        ended = keeper.result()
        if ended is _LeaseEnd.SOURCE_DELETED and on_source_deleted is not None:
            work.cancel()
            await asyncio.gather(work, return_exceptions=True)
            if not work.cancelled():
                # 취소가 닿기 전에 처리가 끝났다. 끝난 결과를 버리지 않는다.
                return work.result()
            return await on_source_deleted()
        raise AttemptLostError
    finally:
        work.cancel()
        keeper.cancel()
        await asyncio.gather(work, keeper, return_exceptions=True)


def extension_interval_seconds(lease_seconds: float) -> float:
    """작업 담당 기록의 기한을 늘리는 간격. 그 기한의 삼분의 일이다."""
    return lease_seconds / _EXTENSIONS_PER_LEASE


async def _source_is_deleted(transaction: Transaction, job: Job) -> bool:
    """동기화 작업이 가리키는 원천에 지움 표시가 섰는가. 다른 종류의 작업은 묻지 않는다. 원천 삭제
    작업은 지움 표시가 선 원천에서 돌고, 색인 작업은 첫째 단계가 스스로 본다."""
    if job.kind is not JobKind.SYNC_SOURCE:
        return False
    source = await transaction.catalog.get_source_by_id(job.target_source_id)
    return source is not None and source.deleted_at is not None


async def _keep_lease(deps: IndexDocumentDeps, job: Job, lease_seconds: float) -> _LeaseEnd:
    """작업 담당 기록의 기한을 그 삼분의 일마다 늘린다. 연장이 작업 행 조건에 걸려 작업 담당 기록을
    잃은 것이 드러나거나 동기화가 가리키는 원천에 지움 표시가 선 것을 보면 그 까닭을 알리며
    돌아온다. 그 밖의 이유로 연장하지 못한 것(일시 실패, 잠금 대기 시간 초과 같은 예기치 않은
    오류)은 알리고 다음 간격에 다시 한다. 연장이 죽어 건강한 작업이 같이 실패하는 것보다, 계속
    실패해 작업 담당 기록의 기한이 끝나고 다른 작업자가 인수하는 쪽이 안전하다."""
    while True:
        await asyncio.sleep(extension_interval_seconds(lease_seconds))
        try:
            async with deps.unit_of_work.begin() as transaction:
                await transaction.jobs.extend_lease(
                    job, deps.now() + timedelta(seconds=lease_seconds)
                )
                if await _source_is_deleted(transaction, job):
                    return _LeaseEnd.SOURCE_DELETED
        except AttemptLostError:
            return _LeaseEnd.LOST
        except TransientFailure:
            log_event(
                logger,
                "lease_extension_failed",
                level=logging.WARNING,
                request_id=job.request_id,
                job_id=str(job.id),
            )
        except Exception as error:  # 연장의 예기치 않은 오류가 처리 중인 작업을 죽이지 않게 한다
            log_event(
                logger,
                "lease_extension_failed",
                level=logging.ERROR,
                request_id=job.request_id,
                job_id=str(job.id),
                exception=error,
            )


async def _settle(
    deps: IndexDocumentDeps, job: Job, timer: IndexTimer, code: ErrorCode, settle: _Settle
) -> _Settled:
    """실패한 시도를 `settle`로 마무리한다. 일시 실패는 시도가 남았으면 다시 예약하는
    `settle_transient_failure`, 어느 갈래에도 들지 않는 예외는 바로 끝내는 `exhaust`를 받는다.
    작업 행은 `settle` 안에서 이미 썼다."""
    try:
        outcome = await settle(deps, job, code)
    except AttemptLostError:
        return _Settled(None, timer.timings())
    return _Settled(outcome, timer.timings(), _JobRow.WRITTEN)
