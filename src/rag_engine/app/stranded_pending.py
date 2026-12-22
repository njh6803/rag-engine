"""문서를 기다릴 까닭이 없는 지식베이스에 남은 `pending`을 걷는다(group-kb 티켓 11).

문서의 그룹을 바꾸거나 문서를 삭제하는 작업 단위는 그때의 지식베이스 목록을 읽어 잠근다. 읽은 뒤에
그 그룹을 새로 든 지식베이스는 잠그지 못하고, 그 지식베이스의 재색인 시작이 바뀌기 전의 문서를
읽으면 만드는 중인 버전에 `pending`이 남는다. 색인 작업은 문서의 그룹이 든 버전에만 쓰고 지워진
문서에는 쓰지 않으므로, 걷지 않으면 그 버전은 전환되지 않는다.

재색인 시작은 `pending`을 쓰면서 그 문서의 색인 작업도 대기열에 두고, 색인 작업의 첫째 단계는 문서
행을 잠근 뒤에 돌아 바뀐 문서를 본다. 그래서 첫째 단계가 여기를 부른다. 문서를 삭제하는 작업
단위는 색인 작업을 지우므로, `pending`을 지운 버전의 전환 검사를 스스로 부른다
(`delete_document.delete_locked_document`).
"""

from uuid import UUID

from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import Document
from rag_engine.domain.ports import LockMode, Transaction


async def clear_stranded_pending(transaction: Transaction, document: Document) -> None:
    """만드는 중인 버전 가운데 지식베이스에 문서의 그룹이 없는 것에서 문서의 색인 상태를 지우고 전환
    검사를 부른다. 지워진 문서면 모든 지식베이스가 그렇다. 문서 행을 잠근 작업 단위가 작업 행을
    잠그기 전에 부른다(잠금 순서는 문서 행, 지식베이스 행, 작업 행이다). 지울 것이 보이면 지식베이스
    행을 `FOR UPDATE`로 잠근 뒤에 소속을 다시 읽어, 그사이 문서의 그룹이 든 지식베이스의
    `pending`은 남긴다."""
    pending = await transaction.index.list_pending_versions(document.id)
    if not pending:
        return
    holding = await _waiting_knowledge_base_ids(transaction, document)
    stranded = [version for version in pending if version.knowledge_base_id not in holding]
    if not stranded:
        return
    await transaction.catalog.lock_knowledge_bases(
        [v.knowledge_base_id for v in stranded if v.knowledge_base_id is not None],
        LockMode.UPDATE,
    )
    holding = await _waiting_knowledge_base_ids(transaction, document)
    for version in stranded:
        if version.knowledge_base_id in holding:
            continue
        await transaction.index.delete_state(document.id, version.id)
        await check_version_switch(transaction, version)


async def _waiting_knowledge_base_ids(transaction: Transaction, document: Document) -> set[UUID]:
    """이 문서의 색인을 기다려야 하는 지식베이스. 지워진 문서를 기다리는 곳은 없다."""
    if document.deleted_at is not None:
        return set()
    found = await transaction.catalog.list_knowledge_bases_of_group(document.group_id)
    return {knowledge_base.id for knowledge_base in found}
