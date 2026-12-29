"""평가 작업이 실패로 끝날 때 평가 실행도 함께 닫는다(eval-screen 티켓 09, 명세 "평가 실행").

유스케이스 `run_evaluation`은 자기 실행을 스스로 닫는다. 그 밖의 길에서 실패한 시도의 평가 작업
행을 닫는 작업 단위(영구 실패의 마무리, 재시도 소진, `worker_lost`, `internal_error`, 다시 예약이
거절된 시도)는 같은 작업 단위에서 `close_failed_run`을 부른다. 다시 예약하기가 이미 끝난 실행을
만나면 `closed_outcome`으로 닫는다. 잠금 순서는 실행 행이 먼저이고 작업 행이 마지막이라, 작업 행을
잠그기(`hold_attempt`) 전에 실행 행이 잠겨 있어야 한다.
"""

from datetime import datetime

from rag_engine.domain.entities import Job, JobKind, JobStatus
from rag_engine.domain.evaluation_runs import ACTIVE_RUN_STATUSES, EvaluationRun
from rag_engine.domain.ports import JobOutcome, Transaction


def closed_outcome(run: EvaluationRun | None) -> JobOutcome:
    """이미 끝난(또는 없는) 실행의 작업이 놓일 상태. 실패로 닫힌 실행의 작업은 그 코드로 닫는다."""
    if run is None or run.failure_code is None:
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
    return closed_outcome(run)
