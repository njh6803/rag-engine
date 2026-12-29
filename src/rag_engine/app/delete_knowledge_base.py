"""지식베이스를 삭제하는 유스케이스(group-kb 명세 "지식베이스 삭제", 티켓 10).

삭제하는 요청은 한 작업 단위에서 일곱 가지를 한다. 지식베이스 행을 고치는 잠금으로 잡고(없으면 404
`knowledge_base_not_found`, 기본 지식베이스면 409 `knowledge_base_protected`), 딸린 평가 일정과
실행의 행을 잠가 대기 중이거나 도는 평가가 있으면 409 `evaluation_in_progress`로 거절하고(끝난
실행은 지식베이스와 함께 삭제된다. eval-screen 티켓 09), 그 지식베이스의 색인
버전에 적힌 색인 상태를 모두 지우고, 소속을 지우고, 색인 버전들을 주인 없는 버전으로 돌리고,
지식베이스 행을 지우고, 맞추기 작업을 넣는다.

조각 행과 벡터 색인은 요청이 지우지 않는다. 지식베이스 행이 사라진 순간부터 그 지식베이스의 검색과
조회는 `knowledge_base_not_found`이고, 조각이 차지한 자리는 맞추기 작업이 뒤에서 비운다(지식베이스를
비운 작업이고 넷째 일만 한다). 재색인 중인 지식베이스도 삭제하고, 만드는 중이던 버전도 주인 없는
버전이 된다. 삭제한 지식베이스의 UUID는 인증 토큰의 범위에 남긴다(ADR 0029). 지우면 범위를 적은
토큰이 모든 지식베이스를 보게 되기 때문이다.

지식베이스 행을 고치는 잠금으로 잡으므로, 문서 단위의 쓰기(`lock_targets`)와 맞추기 작업이 벡터
색인을 만드는 작업 단위는 이 요청보다 온전히 앞서거나 온전히 뒤선다. 뒤선 쪽은 지식베이스 행을
잠그려다 그 행이 없는 것을 보고 그 지식베이스에 아무것도 쓰지 않는다.
"""

from datetime import datetime
from uuid import UUID

from rag_engine.domain.errors import ErrorCode, EvaluationInProgressError, RequestError
from rag_engine.domain.evaluation_runs import RunOwner
from rag_engine.domain.ports import LockMode, UnitOfWork


async def delete_knowledge_base(
    unit_of_work: UnitOfWork,
    knowledge_base_id: UUID,
    *,
    request_id: UUID,
    now: datetime,
) -> None:
    """지식베이스를 삭제하고 주인 없는 버전을 비울 맞추기 작업을 넣는다."""
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        locked = await catalog.lock_knowledge_bases([knowledge_base_id], LockMode.UPDATE)
        if not locked:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        if locked[0].is_default:
            raise RequestError(
                ErrorCode.KNOWLEDGE_BASE_PROTECTED, "기본 지식베이스는 삭제할 수 없다"
            )
        # 색인 버전 행과 그 버전의 사본 상태, 반영 대기 표시의 행은 지식베이스 행을 잠근 바로 뒤에
        # 잡는다. 아래의 평가 행은 잠금 차례에서 이 행들의 뒤다(qdrant-search 명세 "반영 대기
        # 표시").
        await catalog.lock_all_index_versions(knowledge_base_id)
        # 일정과 실행의 행은 지우기 전에 잠근다. 대기 중이거나 도는 평가가 있으면 거절한다.
        blocking = await transaction.evaluation_runs.lock_for_deletion(
            RunOwner(knowledge_base_id=knowledge_base_id)
        )
        if blocking:
            raise EvaluationInProgressError(tuple(run.id for run in blocking))
        for version in await catalog.list_index_versions(knowledge_base_id):
            await transaction.index.delete_states_of_version(version.id)
        await catalog.delete_knowledge_base(knowledge_base_id, now)
        await transaction.jobs.enqueue_reconcile(None, request_id, now)
