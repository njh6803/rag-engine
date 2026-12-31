"""전환 검사와 버전 전환(명세 "수집 파이프라인과 작업", qdrant-search 명세 "버전 전환과 물러난
버전 정리").

검사는 차례로 넷을 본다. ① `pending`이 남았으면 끝낸다. ② 바꾸지 않고 물릴 재색인이면 바로
물린다. ③ 검색 사본이 따라오지 못했으면 끝낸다. 조각이 있는 버전은 지금 형식의 사본을 다 채웠고
반영을 기다리는 표시가 없어야 한다('값이 잘못됨'은 빼고 세되, 뺀 것이 있으면 조각이 있는 문서
가운데 표시가 없는 것이 하나는 있어야 한다). ④ 현재 버전으로 바꾼다. ②가 ③보다
먼저라 검색 저장소가 멈춰 있어도 실패한 재색인은 바로 끝난다. ③이 있어 색인 상태를 쓰는 작업
단위만으로는 전환이 끝나지 않으므로 표시를 지우는 작업 단위, '값이 잘못됨'을 적는 작업 단위, 사본을
다 채웠다고 적는 작업 단위(셋 다 `lock_for_switch`를 먼저 부른다)와 1분마다의 검사(`copy_cycle`)도
이 검사를 부른다.

만드는 중인 버전에서 문서의 색인 상태를 쓰거나 지운 작업 단위가 그 뒤에 부른다. 예를 들면 색인
작업(`index_document`)의 색인 상태 쓰기, 파싱과 임베딩의 영구 실패와 재시도 소진(셋 다
`index_failure.mark_version_failed`로 적고, 그 작업 단위에서 쓸 것을 모두 쓴 뒤에 부른다), 그룹을
바꾸는 수집(`ingest`)의 색인 상태 지우기, 삭제(`delete_document`)의 색인 상태 지우기, 남은 `pending`
걷기(`stranded_pending`), 재색인 시작(문서가 하나도 없는 지식베이스)이다.
문서를 다시 맡으며 앞 결과의 색인 상태(`failed`, 조각 0개의 `indexed`)를 치우는 작업 단위
(`previous_result`)는 `pending`을 늘리기만 해 전환 검사의 첫 조건을 새로 채우지 못하므로 부르지
않는다. 같은 내용의 복구(`restore_chunks.restore_chunks`)는 만드는 중인 버전에 `indexed`를 써도
부르지 않는다. 그 버전에 색인 상태가 없던 문서의 `indexed` 한 행은 전환 검사의 첫 조건을 새로 채우지
못하고, 복구는 지식베이스 행을 `FOR SHARE`로 잠그므로 `FOR UPDATE`로 올리다 같은 지식베이스의
복구끼리 교착할 수 있어서다.

`pending`이 없어도 바꾸지 않고 물리는 때가 있다. 실패한 문서가 있고 새 설정으로 조각을 만든 문서가
하나도 없으며 현재 버전에 검색할 조각이 있을 때다(임베딩 서버가 멈춘 채의 재색인). 그때는 만들던
버전을 `retired`로 쓰고, 현재 버전에 색인 상태가 없거나 `pending`인 실패 문서에는 현재 버전에도
실패를 적는다. 그러지 않으면 맡은 작업이 없는 문서가 "수집 중"으로 남는다.

바꾸든 물리든 같은 작업 단위에서 그 버전에 재색인 결과를 적는다(재색인 기록). 바꾸면 새 조각을
만들지 못한 문서의 목록(`reindex_misses`)도 적고, 물리면 적지 않는다. 지식베이스를 만들 때의 첫
색인은 이 검사를 지나지 않아 기록이 없다.
"""

from collections.abc import Mapping
from uuid import UUID

from rag_engine.app.reindex_record import failure_totals
from rag_engine.domain.entities import (
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    ReindexOutcome,
)
from rag_engine.domain.ports import LockMode, Transaction


async def lock_for_switch(transaction: Transaction, index_version_id: UUID) -> IndexVersion | None:
    """표시를 지우거나 '값이 잘못됨'을 적거나 다 채웠다고 적는 작업 단위가 그 앞에 부른다. 만드는
    중인 버전이면 지식베이스 행과 살아 있는 버전 행을 잠그고 그 버전을 내며, 부르는 쪽은 일을 마친
    뒤 `check_version_switch`를 부른다. 사본의 상태 줄과 표시보다 지식베이스와 버전 행이 먼저라
    앞에서 잠근다. 만드는 중이 아닌 버전은 바뀔 일이 없어 잠그지 않고 `None`이다."""
    version = await transaction.catalog.get_index_version(index_version_id)
    if (
        version is None
        or version.knowledge_base_id is None
        or version.status is not IndexVersionStatus.BUILDING
    ):
        return None
    await transaction.catalog.lock_knowledge_bases([version.knowledge_base_id], LockMode.UPDATE)
    await transaction.catalog.lock_live_index_versions([version.knowledge_base_id])
    return version


async def check_version_switch(transaction: Transaction, version: IndexVersion) -> None:
    """지식베이스 행을 `FOR UPDATE`로 잠그고, 그 버전이 아직 만드는 중이며 색인 상태가 모두
    `indexed`나 `failed`면(`pending`이 없으면) 같은 작업 단위에서 버전을 전환하거나 물린다. 전환은
    검색 사본이 따라온 뒤에만 한다. 잠금이 검사부터 전환까지를 지식베이스마다 직렬화해, 마지막 두
    문서를 동시에 끝낸 작업자 둘이 서로를 `pending`으로 보고 둘 다 전환하지 않는 일이 없다. 부르는
    쪽이 들고 있는 `version`은 잠그기 전에 읽은 것일 수 있어, 잠근 뒤에 버전의 상태를 다시
    읽는다(그사이 다른 쪽이 전환했으면 아무것도 하지 않는다)."""
    if version.knowledge_base_id is None:
        # 주인 없는 버전은 만드는 중일 수 없다(지식베이스 삭제가 `retired`로 돌린다).
        return
    await transaction.catalog.lock_knowledge_bases([version.knowledge_base_id], LockMode.UPDATE)
    locked = await transaction.catalog.get_index_version(version.id)
    if locked is None or locked.status is not IndexVersionStatus.BUILDING:
        return
    counts = await transaction.index.count_states(version.id)
    if counts.get(IndexStateStatus.PENDING, 0) > 0:
        return
    kept = await _current_to_keep(transaction, version.knowledge_base_id, version.id, counts)
    if kept is None and not await transaction.index.is_copy_ready_to_switch(version.id):
        return
    await transaction.catalog.record_reindex_result(
        version.id,
        ReindexOutcome.SWITCHED if kept is None else ReindexOutcome.KEPT,
        failure_totals(await transaction.index.count_unbuilt_failures(version.id)),
    )
    if kept is None:
        # 앞 버전이 물러나기 전에 적는다. 모델 때문에 빠졌는지는 앞 버전의 조각을 보고 정한다.
        await transaction.index.record_reindex_misses(
            version.id,
            await _replaced_model_version(transaction, version.knowledge_base_id, locked),
        )
        await transaction.catalog.switch_current_version(version.knowledge_base_id, version.id)
        return
    await transaction.index.copy_failures(version.id, kept.id)
    await transaction.catalog.retire_index_version(version.id)


async def _replaced_model_version(
    transaction: Transaction, knowledge_base_id: UUID, building: IndexVersion
) -> UUID | None:
    """임베딩 모델이나 차원이 새 버전과 달라 조각을 옮겨 담을 수 없는 현재 버전. 같거나 현재
    버전이 없으면 `None`이다."""
    for version in await transaction.catalog.list_live_index_versions(knowledge_base_id):
        if version.status is IndexVersionStatus.CURRENT and not version.same_embedding(building):
            return version.id
    return None


async def _current_to_keep(
    transaction: Transaction,
    knowledge_base_id: UUID,
    building_id: UUID,
    counts: Mapping[IndexStateStatus, int],
) -> IndexVersion | None:
    """바꾸지 않고 물릴 재색인이면 그대로 둘 현재 버전을 낸다. 현재 버전이 없거나 검색할 조각이
    없으면 바꿔도 잃는 것이 없어 `None`이다."""
    if counts.get(IndexStateStatus.FAILED, 0) == 0:
        return None
    if await transaction.index.has_newly_built_chunks(building_id):
        return None
    for version in await transaction.catalog.list_live_index_versions(knowledge_base_id):
        if version.status is IndexVersionStatus.CURRENT:
            searchable = await transaction.index.has_searchable_chunks(version.id)
            return version if searchable else None
    return None
