"""LLM 관련성 판정을 걸 수 있는지 보고 대기열에 넣는 일(eval-screen 티켓 23, 명세 "LLM 관련성
판정"). 관리 API의 걸기와 평가 시작, 일정 저장, 평가를 끝낸 작업자가 함께 쓴다.

실제 판정은 `judge_evaluation`이 한다.
"""

from datetime import datetime
from uuid import UUID

from rag_engine.domain.entities import KnowledgeBase
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.evaluation_runs import EvaluationRun
from rag_engine.domain.ports import Transaction


def judge_problem(knowledge_base: KnowledgeBase, *, judge_configured: bool) -> RequestError | None:
    """판정을 걸지 못하게 하는 첫째 까닭. 없으면 `None`이다. 지식베이스가 내보내기를 허용하지
    않으면 `llm_export_not_allowed`, 판정기가 설정되어 있지 않으면 `judge_not_configured`다."""
    if not knowledge_base.llm_export_allowed:
        return RequestError(
            ErrorCode.LLM_EXPORT_NOT_ALLOWED, "지식베이스가 LLM으로 내보내기를 허용하지 않는다"
        )
    if not judge_configured:
        return RequestError(ErrorCode.JUDGE_NOT_CONFIGURED, "판정기가 설정되어 있지 않다")
    return None


async def queue_judgment(
    transaction: Transaction,
    run: EvaluationRun,
    identity: JudgeIdentity,
    *,
    request_id: UUID,
    now: datetime,
) -> None:
    """그 실행의 판정 작업을 넣고 실행에 대기로 적는다. 앞 판정과 모델이나 지시문의 버전 번호가
    다르면 앞의 판정값을 비운다. 같으면 남겨 이어서 판정한다. 실행 행을 잠근 작업 단위에서
    부른다."""
    job_id = await transaction.jobs.enqueue_judgment(run.id, request_id, now)
    recorded = run.judgment
    if (recorded.model, recorded.prompt_version) != (identity.model, identity.prompt_version):
        await transaction.evaluation_runs.clear_verdicts(run.id)
    await transaction.evaluation_runs.queue_judgment(run.id, job_id, identity)
