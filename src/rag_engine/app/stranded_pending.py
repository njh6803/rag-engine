"""문서를 기다릴 까닭이 없는 지식베이스에 남은 `pending`을 걷는다(group-kb 티켓 11).

문서의 그룹을 바꾸거나 문서를 삭제하는 작업 단위는 그때의 지식베이스 목록을 읽어 잠근다. 읽은 뒤에
그 그룹을 새로 든 지식베이스는 잠그지 못하고, 그 지식베이스의 재색인 시작이 바뀌기 전의 문서를
읽으면 만드는 중인 버전에 `pending`이 남는다. 색인 작업은 문서의 그룹이 든 버전에만 쓰고 지워진
문서에는 쓰지 않으므로, 걷지 않으면 그 버전은 전환되지 않는다.

재색인 시작은 `pending`을 쓰면서 그 문서의 색인 작업도 대기열에 두고, 색인 작업의 첫째 단계는 문서
행을 잠근 뒤에 돌아 바뀐 문서를 본다. 그래서 첫째 단계가 여기를 부른다. 문서를 삭제하는 작업
단위는 색인 작업을 지우므로 스스로 잠근 지식베이스의 `pending`은 지우고 전환 검사를 부르고, 잠그지
않은 지식베이스의 `pending`이 남으면 색인 작업을 다시 넣는다(`delete_document`).

첫째 단계는 지식베이스 행을 한꺼번에 잠근다(qdrant-search 명세 "반영 대기 표시"). 그래서 걷을 곳을
먼저 낸 뒤(`stranded_knowledge_base_ids`) 부른 쪽이 잠그고, 걷는 것은 잠근 곳만이다.
"""

from collections.abc import Collection
from uuid import UUID

from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import Document, IndexVersion
from rag_engine.domain.ports import Transaction


async def stranded_knowledge_base_ids(transaction: Transaction, document: Document) -> set[UUID]:
    """문서의 `pending`을 걷을 지식베이스. 만드는 중인 버전에 `pending`이 남았는데 지식베이스에
    문서의 그룹이 없는 곳이다. 지워진 문서면 모든 지식베이스가 그렇다. 부른 쪽이 이것을
    `FOR UPDATE`로 잠그고 살아 있는 버전 행도 잠근 뒤 `clear_stranded_pending`에 준다."""
    return {
        version.knowledge_base_id
        for version in await _stranded(transaction, document)
        if version.knowledge_base_id is not None
    }


async def clear_stranded_pending(
    transaction: Transaction, document: Document, locked: Collection[UUID]
) -> None:
    """`locked`의 지식베이스 가운데 문서의 `pending`을 걷을 곳에서 색인 상태를 지우고 전환 검사를
    부른다. 문서 행을 잠근 작업 단위가 작업 행을 잠그기 전에 부른다(잠금 순서는 문서 행,
    지식베이스 행, 색인 버전 행, 작업 행이다). 잠근 뒤에 소속을 다시 읽어 그사이 문서의 그룹이 든
    지식베이스의 `pending`은 남긴다. 잠근 뒤에 새로 생긴 `pending`은 재색인 시작이 넣은 색인 작업이
    걷는다."""
    for version in await _stranded(transaction, document):
        if version.knowledge_base_id not in locked:
            continue
        await transaction.index.delete_state(document.id, version.id)
        await check_version_switch(transaction, version)


async def _stranded(transaction: Transaction, document: Document) -> list[IndexVersion]:
    pending = await transaction.index.list_pending_versions(document.id)
    if not pending:
        return []
    holding = await _waiting_knowledge_base_ids(transaction, document)
    return [version for version in pending if version.knowledge_base_id not in holding]


async def _waiting_knowledge_base_ids(transaction: Transaction, document: Document) -> set[UUID]:
    """이 문서의 색인을 기다려야 하는 지식베이스. 지워진 문서를 기다리는 곳은 없다."""
    if document.deleted_at is not None:
        return set()
    found = await transaction.catalog.list_knowledge_bases_of_group(document.group_id)
    return {knowledge_base.id for knowledge_base in found}
