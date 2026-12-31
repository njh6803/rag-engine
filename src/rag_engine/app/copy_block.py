"""검색 사본이 막힌 까닭을 읽는다(qdrant-search 명세 "Qdrant가 멈추거나 거절할 때").

Qdrant에 컬렉션의 목록을 짧게(어댑터의 1초) 묻고, 사본의 줄과 반영 대기 표시에 적힌 까닭을 읽어
하나를 고른다. 고르는 규칙은 `domain/search_copy.py`의 `choose_copy_block`이다. 채우지 못한 사본을
만난 검색과 대시보드(`server/admin_dashboard_api.py`)가 부른다. 진단 묶음(`app/diag_qdrant.py`)은
기다리는 시간과 읽기의 실패를 따로 다루므로 고르는 규칙만 함께 쓴다.
"""

from uuid import UUID

from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import SearchCopy, UnitOfWork
from rag_engine.domain.search_copy import CopyBlock, choose_copy_block


async def find_copy_block(
    unit_of_work: UnitOfWork, search_copy: SearchCopy, index_version_id: UUID | None
) -> CopyBlock | None:
    """그 버전(`None`이면 모든 버전)의 사본이 막힌 까닭. 없으면 `None`이다. 적힌 까닭을 읽는 작업
    단위를 끝낸 뒤에 Qdrant에 물으므로 답을 기다리는 동안 데이터베이스 연결을 쥐지 않는다."""
    async with unit_of_work.begin() as transaction:
        recorded = await transaction.index.list_copy_failure_reasons(index_version_id)
    return choose_copy_block(await _ask(search_copy), recorded)


async def _ask(search_copy: SearchCopy) -> CopyFailureReason | None:
    try:
        await search_copy.check_access()
    except SearchCopyError as error:
        return error.reason
    return None
