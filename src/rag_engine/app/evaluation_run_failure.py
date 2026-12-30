"""평가 작업이나 판정 작업이 실패로 끝날 때 평가 실행의 상태(판정이면 판정의 상태)도 함께
닫는다(eval-screen 티켓 09, 10, 23, 명세 "평가 실행", "취소", "LLM 관련성 판정").

유스케이스 `run_evaluation`과 `judge_evaluation`은 자기 실행을 스스로 닫는다. 그 밖의 길에서 실패한
시도의 작업
행을 닫는 작업 단위(영구 실패의 마무리, 재시도 소진, `worker_lost`, `internal_error`, 다시 예약이
거절된 시도)는 같은 작업 단위에서 `close_failed_run`을 부른다. 다시 예약하기와 되돌리기가 이미
끝났거나 삭제된 실행을 만나면 `closed_outcome`으로 닫는다. 잠금 순서는 실행 행이 먼저이고 작업
행이 마지막이라, 작업 행을 잠그기(`hold_attempt`) 전에 실행 행이 잠겨 있어야 한다.

판정 작업은 실행의 상태가 아니라 판정의 상태와 작업의 ID로 가린다. 취소하거나 다시 건 판정의 옛
작업은 자기 것이 아니다.
"""

from datetime import datetime
from typing import Final

from rag_engine.domain.entities import EVALUATION_JOB_KINDS, Job, JobKind, JobStatus
from rag_engine.domain.errors import ErrorCode, JudgeFailureCategory
from rag_engine.domain.evaluation_judgments import JudgmentStatus
from rag_engine.domain.evaluation_runs import ACTIVE_RUN_STATUSES, EvaluationRun, RunStatus
from rag_engine.domain.ports import JobOutcome, Transaction

_ENDED_JOB: Final = frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED})
_CANCELLED: Final = JobOutcome(JobStatus.FAILED, ErrorCode.EVALUATION_CANCELLED)


def still_runs(job: Job, run: EvaluationRun) -> bool:
    """그 작업이 아직 그 실행(판정 작업이면 그 판정)을 돌 수 있는지."""
    if job.kind is JobKind.JUDGE_EVALUATION:
        return run.judgment.owned_by(job.id)
    return run.status in ACTIVE_RUN_STATUSES


async def closed_outcome(
    transaction: Transaction, job: Job, run: EvaluationRun | None
) -> JobOutcome:
    """이미 끝났거나 삭제된 실행의 작업이 놓일 상태. 취소된 실행의 작업은
    `evaluation_cancelled`, 실패로 닫힌 실행의 작업은 그 코드로 닫는다. 삭제된 실행은 작업 행이
    이미 끝나 있으면 그 상태와 코드를 두고(닫은 커밋의 응답만 잃은 시도다), 아니면
    `evaluation_cancelled`다."""
    if run is None:
        stored = await transaction.jobs.get(job.id)
        if stored is not None and stored.status in _ENDED_JOB:
            return JobOutcome(stored.status, stored.last_error_code)
        return _CANCELLED
    if job.kind is JobKind.JUDGE_EVALUATION:
        return _closed_judgment(job, run)
    if run.status is RunStatus.CANCELLED:
        return _CANCELLED
    if run.failure_code is None:
        return JobOutcome(JobStatus.SUCCEEDED, None)
    return JobOutcome(JobStatus.FAILED, run.failure_code)


def _closed_judgment(job: Job, run: EvaluationRun) -> JobOutcome:
    """끝났거나 자기 것이 아닌 판정의 작업. 이 작업이 끝낸 판정(응답만 잃은 시도)은 그 끝을
    따르고, 판정이 실패로 닫혔으면 그 코드, 그 밖에는 `evaluation_cancelled`다."""
    judgment = run.judgment
    if judgment.job_id == job.id:
        if judgment.status is JudgmentStatus.COMPLETED:
            return JobOutcome(JobStatus.SUCCEEDED, None)
        if judgment.status is JudgmentStatus.STOPPED:
            return JobOutcome(JobStatus.FAILED, ErrorCode.LLM_EXPORT_NOT_ALLOWED)
    if judgment.status is JudgmentStatus.FAILED and judgment.failure_code is not None:
        return JobOutcome(JobStatus.FAILED, judgment.failure_code)
    return _CANCELLED


async def close_failed_run(
    transaction: Transaction,
    job: Job,
    outcome: JobOutcome,
    now: datetime,
    category: JudgeFailureCategory | None = None,
) -> JobOutcome:
    """평가나 판정의 작업을 `outcome`의 오류 코드로 닫기 전에 그 실행(판정이면 판정)을 닫고, 작업에
    적을 끝 상태를 낸다. 이미 끝났거나 없거나 자기 것이 아니면 `closed_outcome`이 작업의 끝이다.
    완료 커밋은 적용됐는데 응답만 잃은 시도가 여기로 와도 성공이 남는다. 평가나 판정의 작업이
    아니거나 오류 코드가 없으면 `outcome` 그대로다. `category`는 판정기 때문에 실패한 갈래다."""
    if job.kind not in EVALUATION_JOB_KINDS or outcome.error_code is None:
        return outcome
    run = await transaction.evaluation_runs.lock(job.evaluation_run_id)
    if run is None or not still_runs(job, run):
        return await closed_outcome(transaction, job, run)
    if job.kind is JobKind.JUDGE_EVALUATION:
        await transaction.evaluation_runs.finish_judgment(
            run.id, JudgmentStatus.FAILED, now, code=outcome.error_code, category=category
        )
    else:
        await transaction.evaluation_runs.fail(run.id, outcome.error_code, now)
    return outcome
