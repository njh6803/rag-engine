"""검색 사본이 막힌 까닭을 읽는다(qdrant-search 명세 "Qdrant가 멈추거나 거절할 때").

Qdrant에 컬렉션의 목록을 짧게(어댑터의 1초) 묻고, 사본의 줄과 반영 대기 표시에 적힌 까닭을 읽어
하나를 고른다. 고르는 규칙은 `domain/search_copy.py`의 `choose_copy_block`이다. 채우지 못한 사본을
만난 검색과 대시보드(`server/admin_dashboard_api.py`)가 부른다. 진단 묶음(`app/diag_qdrant.py`)은
기다리는 시간과 읽기의 실패를 따로 다루므로 고르는 규칙만 함께 쓴다. 대시보드만 키 문제를 한 번 더
갈라, 서버가 물은 답은 정상인데 적힌 까닭 때문에 고른 것이면 작업자의 키만 틀린 것으로 본다.
"""

from dataclasses import dataclass
from uuid import UUID

from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import SearchCopy, UnitOfWork
from rag_engine.domain.search_copy import CopyBlock, choose_copy_block


@dataclass(frozen=True, slots=True)
class FoundCopyBlock:
    """고른 까닭(`block`, 없으면 `None`)과, 서버가 Qdrant에 물어 받은 답(`asked`, 정상이면
    `None`)."""

    block: CopyBlock | None
    asked: CopyFailureReason | None

    @property
    def only_worker_key_rejected(self) -> bool:
        """작업자에 적은 키만 틀린 것으로 보는 때인지. 서버의 키는 받아들여지므로 이미 채운 사본의
        검색은 된다. 적힌 까닭은 작업자가 컬렉션을 만들거나 반영에 성공해 지울 때까지 남아, 키를
        고친 직후에도 잠깐 참일 수 있다."""
        return self.block is CopyBlock.BAD_KEY and self.asked is None


async def find_copy_block(
    unit_of_work: UnitOfWork, search_copy: SearchCopy, index_version_id: UUID | None
) -> CopyBlock | None:
    """그 버전(`None`이면 모든 버전)의 사본이 막힌 까닭. 없으면 `None`이다."""
    found = await find_copy_block_with_answer(unit_of_work, search_copy, index_version_id)
    return found.block


async def find_copy_block_with_answer(
    unit_of_work: UnitOfWork, search_copy: SearchCopy, index_version_id: UUID | None
) -> FoundCopyBlock:
    """`find_copy_block`의 까닭에 물어 받은 답을 함께 낸다. 적힌 까닭을 읽는 작업 단위를
    끝낸 뒤에 Qdrant에 물으므로 답을 기다리는 동안 데이터베이스 연결을 쥐지 않는다."""
    async with unit_of_work.begin() as transaction:
        recorded = await transaction.index.list_copy_failure_reasons(index_version_id)
    asked = await _ask(search_copy)
    return FoundCopyBlock(choose_copy_block(asked, recorded), asked)


async def _ask(search_copy: SearchCopy) -> CopyFailureReason | None:
    try:
        await search_copy.check_access()
    except SearchCopyError as error:
        return error.reason
    return None
