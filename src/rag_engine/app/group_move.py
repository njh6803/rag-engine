"""문서의 그룹이 바뀔 때 지식베이스를 다루는 일과, 가져오는 원천의 그룹을 바꾼 뒤 문서를 새 그룹으로
옮기는 작업(group-kb 명세 "가져오는 원천의 그룹 바꾸기", 티켓 11).

원천의 그룹은 요청(`PullSources.update`)이 원천 행에 바로 쓰고, 문서를 옮기는 일은 작업자가 하는
원천 단위 작업(`move_source_group`)이 한다. 원천의 문서 가운데 그룹이 원천의 그룹이 아닌 것(지워지지
않은 문서와 임시 삭제 문서)을 `BATCH_SIZE`건씩 묶어 묶음마다 작업 단위 하나에서 옮긴다. 지워지지
않은 문서는 세대를 올리고, 새 그룹이 들지 않은 지식베이스에서 조각과 색인 상태를 지우고, 조각의
복사 칸을 고친다. 색인 작업은 새 그룹만 든 지식베이스가 있거나 색인이 끝나지 않은 문서에만
넣는다(`_needs_indexing`). 두 그룹이 함께 든 지식베이스에만 남는 문서는 조각을 그대로 둔다.
세대를 올리는 까닭은 그 문서를 색인하던 작업이 옛 그룹으로 조각을 쓰지 못하게 하려는 것이다.
임시 삭제 문서는 조각이 삭제 보관함에만 있어 문서 행(그룹과 고친 시각)과 보관 조각의 그룹만
바꾼다. 도중에 죽으면 다른 작업자가 옛 그룹에 남은 문서부터 잇는다.

잠금 순서는 원천 행, 문서 행(ID 순), 지식베이스 행(ID 순), 색인 버전 행, 작업 행이다. 묶음의 문서
행을 모두 잠근 뒤 지식베이스 행을 한꺼번에 잠그고, 색인 작업은 묶음의 문서를 모두 고친 뒤에 넣는다
(`delete_source`와 같은 까닭이다). `lock_for_group_change`와 `leave_knowledge_bases`는 수집의 그룹
변경도 쓴다.
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.job_attempt import hold_attempt
from rag_engine.app.lock_targets import lock_in_order
from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import (
    Document,
    DocumentStatus,
    IndexStateStatus,
    IndexVersionStatus,
    Job,
    JobStatus,
    KnowledgeBase,
)
from rag_engine.domain.ports import JobOutcome, LockMode, Transaction, UnitOfWork

# 그룹 옮기기 작업이 작업 단위 하나에서 옮기는 문서 수(명세 "가져오는 원천의 그룹 바꾸기").
BATCH_SIZE: Final = 50


async def lock_for_group_change(
    transaction: Transaction,
    previous_group_ids: Collection[UUID],
    group_id: UUID,
    *,
    chunks_of: Sequence[UUID],
) -> dict[UUID, list[KnowledgeBase]]:
    """문서가 드는 지식베이스는 `FOR SHARE`로 잠그고, 문서가 떠나는 이전 그룹마다 빠지는
    지식베이스를 낸다. 그룹이 바뀌면 이전 그룹이 든 지식베이스는 모두 `FOR UPDATE`로 잠근다. 잠그는
    사이에 새 그룹이 그 지식베이스에서 빠지면 문서가 빠지는 곳이 되기 때문이다. 잠근 뒤에 소속을
    다시 읽어 (`lock_targets`와 같은 차례) 문서가 빠지는 지식베이스를 낸다. 소속을 처음 읽은 뒤 이전
    그룹이 새로 든 지식베이스는 잠그지 못했으므로 빠지는 곳으로 치지 않는다. 그 지식베이스에서
    재색인이 시작되면 만드는 중인 버전에 이 문서의 `pending`이 남을 수 있고, 그것은 뒤에 도는 색인
    작업이 걷는다(`stranded_pending`). 모두 ID 순으로 하나씩 잠가 다른 수집과 교착하지 않는다.
    잠금이 풀리길 기다리는 일은 있다."""
    catalog = transaction.catalog
    modes = {
        knowledge_base.id: LockMode.SHARE
        for knowledge_base in await catalog.list_knowledge_bases_of_group(group_id)
    }
    # 그룹이 바뀌면 이전 그룹이 든 지식베이스가 문서가 빠지는 곳의 후보다. 잠근 것만 후보로 친다.
    leaving: dict[UUID, set[UUID]] = {}
    for previous_group_id in set(previous_group_ids) - {group_id}:
        previous = await catalog.list_knowledge_bases_of_group(previous_group_id)
        leaving[previous_group_id] = {knowledge_base.id for knowledge_base in previous}
        modes.update(dict.fromkeys(leaving[previous_group_id], LockMode.UPDATE))
    await lock_in_order(transaction, modes)
    if not leaving:
        return {}
    # 문서가 빠지는 곳은 전환 검사를 부르므로 조각을 고치기 전에 버전 행도 잠근다. 옮기는 문서
    # (`chunks_of`)의 조각이 있는 버전도 함께 잡는다. 맞추기가 아직 비우지 않은 조각의 버전은 잠그지
    # 않은 지식베이스의 것이라, 조각을 한 번 쓴 뒤에 그 버전 행을 새로 잡으면 ID 순으로 잡는 차례가
    # 깨져 다른 작업 단위와 서로를 기다릴 수 있다.
    await catalog.lock_live_index_versions(
        [kb_id for kb_id, mode in modes.items() if mode is LockMode.UPDATE], chunks_of=chunks_of
    )
    containing = await catalog.list_knowledge_bases_of_group(group_id)
    staying = {knowledge_base.id for knowledge_base in containing}
    departing: dict[UUID, list[KnowledgeBase]] = {}
    for previous_group_id, locked in leaving.items():
        departing[previous_group_id] = [
            knowledge_base
            for knowledge_base in await catalog.list_knowledge_bases_of_group(previous_group_id)
            if knowledge_base.id not in staying and knowledge_base.id in locked
        ]
    return departing


async def leave_knowledge_bases(
    transaction: Transaction, document: Document, departing: Sequence[KnowledgeBase]
) -> None:
    """빠지는 지식베이스의 살아 있는 버전에서 문서의 조각과 색인 상태를 지운다. 만드는 중인 버전이면
    그 색인 상태가 사라져 버전이 전환될 수 있으므로 전환 검사를 부른다."""
    for knowledge_base in departing:
        for version in await transaction.catalog.list_live_index_versions(knowledge_base.id):
            await transaction.index.delete_chunks(document.id, version.id)
            await transaction.index.delete_state(document.id, version.id)
            if version.status is IndexVersionStatus.BUILDING:
                await check_version_switch(transaction, version)


async def move_source_documents(
    unit_of_work: UnitOfWork, job: Job, now: Callable[[], datetime]
) -> JobOutcome:
    """그룹 옮기기 작업 하나를 끝까지 돌린다. 원천의 그룹이 아닌 문서가 없을 때까지 묶음을
    되풀이한다."""
    while await _move_batch(unit_of_work, job, now):
        pass
    return JobOutcome(JobStatus.SUCCEEDED, None)


async def _move_batch(unit_of_work: UnitOfWork, job: Job, now: Callable[[], datetime]) -> bool:
    """묶음 하나를 옮긴다. 더 옮길 문서가 남았을 수 있으면 참이다."""
    async with unit_of_work.begin() as transaction:
        source = await transaction.catalog.lock_source_shared(job.target_source_id)
        if source is None or source.group_id is None:
            raise RuntimeError("그룹 옮기기 작업이 가리키는 원천에 그룹이 없다")
        ids = await transaction.documents.list_ids_of_source_outside_group(
            source.id, source.group_id, BATCH_SIZE
        )
        if not ids:
            return False
        documents = await _lock_documents(transaction, ids, source.group_id)
        departing = await lock_for_group_change(
            transaction,
            {document.group_id for document in documents if document.deleted_at is None},
            source.group_id,
            chunks_of=[document.id for document in documents if document.deleted_at is None],
        )
        reindexed: list[UUID] = []
        for document in documents:
            moved = replace(document, group_id=source.group_id, modified_at=now())
            if document.deleted_at is not None:
                await transaction.documents.update(moved)
                await transaction.index.set_archived_chunk_group(moved.id, source.group_id)
                continue
            moved = replace(moved, generation=document.generation + 1)
            await transaction.documents.update(moved)
            await leave_knowledge_bases(transaction, moved, departing.get(document.group_id, []))
            await transaction.index.update_chunk_copies(moved)
            if await _needs_indexing(transaction, moved, document.group_id):
                reindexed.append(moved.id)
        for document_id in reindexed:
            await transaction.jobs.enqueue(document_id, job.request_id, now())
        await hold_attempt(transaction, job)
        return True


async def _needs_indexing(
    transaction: Transaction, document: Document, previous_group_id: UUID
) -> bool:
    """옮긴 문서에 색인 작업이 필요한가. 새 그룹만 든 지식베이스가 있으면 거기에 조각을 만들어야
    한다. 그런 곳이 없어도 색인이 지금 내용으로 끝나지 않은 문서(실패, 대기, 내용이 바뀐 직후)는
    넣는다. 세대를 올려 돌던 작업을 그만두게 했으므로, 넣지 않으면 남는 지식베이스를 채울 작업이
    없다."""
    catalog = transaction.catalog
    previous = await catalog.list_knowledge_bases_of_group(previous_group_id)
    previous_ids = {knowledge_base.id for knowledge_base in previous}
    current = await catalog.list_knowledge_bases_of_group(document.group_id)
    if any(knowledge_base.id not in previous_ids for knowledge_base in current):
        return True
    if document.status not in (DocumentStatus.PARSED, DocumentStatus.SKIPPED):
        return True
    for knowledge_base in current:
        for version in await catalog.list_live_index_versions(knowledge_base.id):
            state = await transaction.index.get_state(document.id, version.id)
            if (
                state is None
                or state.status is not IndexStateStatus.INDEXED
                or state.built_content_hash != document.content_hash
            ):
                return True
    return False


async def _lock_documents(
    transaction: Transaction, ids: Sequence[UUID], group_id: UUID
) -> list[Document]:
    """문서 행을 ID 순으로 잠그고, 그 사이 사라졌거나 완전히 지워졌거나 이미 옮겨진(동기화가 그
    문서를 다시 넣었다) 문서는 뺀다."""
    locked: list[Document] = []
    for document_id in ids:
        document = await transaction.documents.lock(document_id)
        if document is not None and document.purged_at is None and document.group_id != group_id:
            locked.append(document)
    return locked
