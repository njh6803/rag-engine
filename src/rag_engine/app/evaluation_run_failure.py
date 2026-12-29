"""평가 작업이 실패로 끝날 때 평가 실행도 함께 닫는다(eval-screen 티켓 09, 10, 명세 "평가 실행",
"취소").

유스케이스 `run_evaluation`은 자기 실행을 스스로 닫는다. 그 밖의 길에서 실패한 시도의 평가 작업
행을 닫는 작업 단위(영구 실패의 마무리, 재시도 소진, `worker_lost`, `internal_error`, 다시 예약이
거절된 시도)는 같은 작업 단위에서 `close_failed_run`을 부른다. 다시 예약하기와 되돌리기가 이미
끝났거나 삭제된 실행을 만나면 `closed_outcome`으로 닫는다. 잠금 순서는 실행 행이 먼저이고 작업
행이 마지막이라, 작업 행을 잠그기(`hold_attempt`) 전에 실행 행이 잠겨 있어야 한다.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from rag_engine.domain.entities import Job, JobKind, JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_runs import ACTIVE_RUN_STATUSES, EvaluationRun, RunStatus
from rag_engine.domain.ports import JobOutcome, Transaction

_ENDED_JOB: Final = frozenset({JobStatus.SUCCEEDED, JobStatus.FAILED})
_CANCELLED: Final = JobOutcome(JobStatus.FAILED, ErrorCode.EVALUATION_CANCELLED)


@dataclass(slots=True)
class EvaluationProgress:
    """이 시도가 실행을 잡았을 때 저장돼 있던 결과의 수. 잡기 전에 실패했으면 `None`이다. 일시
    실패한 뒤 저장된 수가 이보다 많으면 나아간 시도라 시도 횟수에 세지 않는다."""

    measured_at_claim: int | None = None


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
    if run.status is RunStatus.CANCELLED:
        return _CANCELLED
    if run.failure_code is None:
        return JobOutcome(JobStatus.SUCCEEDED, None)
    return JobOutcome(JobStatus.FAILED, run.failure_code)


async def close_failed_run(
    transaction: Transaction, job: Job, outcome: JobOutcome, now: datetime
) -> JobOutcome:
    """평가 작업을 `outcome`의 오류 코드로 닫기 전에 그 실행을 닫고, 작업에 적을 끝 상태를 낸다.
    실행이 이미 끝났거나 없으면 `closed_outcome`이 작업의 끝이다. 완료 커밋은 적용됐는데 응답만
    잃은 시도가 여기로 와도 성공이 남는다. 평가 작업이 아니거나 오류 코드가 없으면 `outcome`
    그대로다."""
    if job.kind is not JobKind.RUN_EVALUATION or outcome.error_code is None:
        return outcome
    run = await transaction.evaluation_runs.lock(job.evaluation_run_id)
    if run is not None and run.status in ACTIVE_RUN_STATUSES:
        await transaction.evaluation_runs.fail(run.id, outcome.error_code, now)
        return outcome
    return await closed_outcome(transaction, job, run)
