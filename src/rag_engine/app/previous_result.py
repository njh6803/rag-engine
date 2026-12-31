"""문서를 다시 맡을 때 앞 결과가 남긴 색인 상태를 가려낸다(admin 티켓 24).

색인 작업의 첫째 단계가 부른다. 건너뜀은 조각이 0개인 `indexed`를, 파싱과 임베딩의 실패와 재시도
소진은 `failed`를 색인 상태에 적어 둔다. 문서를 다시 넣는 길(다시 수집, 같은 파일이나 새 내용
올리기, 그룹 바꾸기, 동기화)은 이 값을 그대로 둔다. 남겨 두면 다음 시도를 기다리는 동안 화면이 앞
결과를 보이고, 내용이 그대로인 문서는 재시도를 다 써도 `job_failure.exhaust`가 "지금 내용으로
색인되지 않은 버전"에서 빼서 앞 결과가 남는다. 치우는 모양은 버전에 따라 다르다. 현재 버전의
행은 지우고, 만드는 중인 버전의 행은 `pending`으로 바꾼다(`index_document`). 만드는 중인 버전의
행을 지우면 전환 검사가 이 문서를 기다리지 않아 다시 처리하는 사이에 버전이 바뀌거나 물러난다.
현재 버전의 행을 지우면 색인 상태가 아직 없는 모양이 되고, 남겨 둔 조각은 그대로 검색된다. 다만
문서 상태가 `failed`나 `skipped`로 남은 문서는 행을 지워도 파싱을 마치기 전까지 화면이 앞 결과를
보인다(같은 파일 다시 올리기와 동기화는 문서 상태를 바꾸지 않는다). 조각이
있는 `indexed`는 지금 검색되는 것이라 두고, 재색인이 써 둔 `pending`도 둔다. 색인 작업이 결과를 쓰지
않는 현재 버전 (`unservable_current_ids`)의 행도 둔다. 지우면 재색인할 때까지 "수집 중"으로 남는다.

치우기는 `pending`을 늘리기만 해 전환 검사의 첫 조건을 새로 채우지 못하므로 전환 검사를 부르지
않는다. 그래서 지식베이스 행은 함께 읽는 잠금이다(`Exclusive.NONE`). 앞 결과가 남은 버전이
없으면(처음 올린 문서, 성공한 문서의 재색인) 지식베이스 행을 잠그지 않는다. 첫째 단계는 지식베이스
행을 한꺼번에 잠그므로(qdrant-search 명세 "반영 대기 표시"), 잠글 곳을 먼저
내고(`previous_result_knowledge_base_ids`) 부른 쪽이 잠근 뒤에 치울 버전을
낸다(`previous_result_versions`).
"""

from collections.abc import Collection, Sequence
from uuid import UUID

from rag_engine.app.live_versions import live_index_versions, unservable_current_ids
from rag_engine.app.lock_targets import Exclusive, lock_targets
from rag_engine.domain.entities import Document, IndexState, IndexStateStatus, IndexVersion
from rag_engine.domain.ports import Transaction


async def previous_result_knowledge_base_ids(
    transaction: Transaction, document: Document
) -> set[UUID]:
    """앞 결과를 치우려면 함께 읽는 잠금으로 잡을 지식베이스. 앞 결과가 남은 살아 있는 버전이 하나도
    없으면 비고, 있으면 문서의 그룹이 든 지식베이스 모두다."""
    versions = await live_index_versions(transaction, document.group_id)
    if not await _with_previous_result(transaction, document, versions):
        return set()
    found = await transaction.catalog.list_knowledge_bases_of_group(document.group_id)
    return {knowledge_base.id for knowledge_base in found}


async def previous_result_versions(
    transaction: Transaction, document: Document, locked: Collection[UUID]
) -> list[IndexVersion]:
    """앞 결과의 색인 상태가 남은 살아 있는 버전 가운데 `locked`의 지식베이스 것을 낸다. 문서 행을
    잠근 작업 단위가 지식베이스 행을 잠근 뒤, 작업 행(`hold_attempt`)을 잠그기 전에 부른다. 치우는
    일은 부른 쪽이 작업 행 조건을 본 뒤에 한다."""
    if not locked:
        return []
    targets = await lock_targets(transaction, document.group_id, Exclusive.NONE, held=locked)
    # 잠그지 못한 버전까지 센다. `writable`만 넘기면, 그사이 지식베이스가 늘어 잠근 것이 채우지 않는
    # 버전뿐일 때 빈 집합이 나와 그 버전의 앞 결과를 지운다.
    live = await live_index_versions(transaction, document.group_id)
    unservable = await unservable_current_ids(transaction, document.group_id, live)
    return await _with_previous_result(
        transaction,
        document,
        [version for version in targets.writable if version.id not in unservable],
    )


async def _with_previous_result(
    transaction: Transaction, document: Document, versions: Sequence[IndexVersion]
) -> list[IndexVersion]:
    found: list[IndexVersion] = []
    for version in versions:
        state = await transaction.index.get_state(document.id, version.id)
        if state is not None and _is_previous_result(state):
            found.append(version)
    return found


def _is_previous_result(state: IndexState) -> bool:
    """실패이거나 조각이 하나도 없는 성공(건너뜀)인가."""
    if state.status is IndexStateStatus.FAILED:
        return True
    return state.status is IndexStateStatus.INDEXED and state.chunk_count == 0
