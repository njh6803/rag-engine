"""재색인 시작(명세 "수집 파이프라인과 작업"의 재색인 시작 항목, 티켓 14).

먼저 트랜잭션 밖에서 그 지식베이스의 물러난 버전에 남은 정리를 한다. 검색 저장소가 답하지 않거나
앞 색인의 조각이 많이 남아도 재색인이 곧 시작되게, 치우는 데에는 컬렉션과 조각을 모두 합쳐
`CLEANUP_SECONDS`까지만 쓴다. 지우는 도중인 묶음은 끊지 않아 그만큼은 넘을 수 있다. 지우지 못했거나
남긴 것은 다음 정리가 다시 한다. 그 뒤 작업 단위 하나에서
지식베이스 행을 `FOR UPDATE`로 잠그고(잠금 순서는 문서 행, 지식베이스 행, 색인 버전 행, 작업 행이다.
이 작업 단위는 문서 행을 잠그지 않는다) 만드는 중인 버전이 있으면 `reindex_in_progress`다. 없으면
지식베이스의 지금 설정을 적은 새 버전을 `building`으로 만들고, 그 지식베이스의 그룹에 든 살아 있는
문서마다 색인 상태 `pending`을 쓰고 `index_document` 작업을 넣는다. 조각 표는 잠그지 않으므로 조각을
쓰는 작업 단위 가운데 같은 행(지식베이스, 색인 버전, 문서, 작업)을 잡는 것과만 서로를 기다린다.

문서 행을 `FOR UPDATE`로 잠그지 않는 까닭은 색인 상태와 작업 행을 넣을 때 외래 키 검사가 문서 행에
`FOR KEY SHARE`를 걸기 때문이다. 대기 작업이 이미 있는 문서는 그 작업 행을 잠가 두고 새 작업을 넣지
않는다. 작업자가 꺼낼 때의 `SKIP LOCKED`는 잠긴 작업을 이 작업 단위가 커밋될 때까지 건너뛰므로, 그
작업은 새 버전도 대상 버전으로 읽는다. 지운 문서에는 `pending`도 작업도 넣지 않는다. 문서가 하나도
없으면 같은 작업 단위에서 전환한다.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.admin_knowledge_bases import reindex_reasons
from rag_engine.app.reindex_record import changed_chunking_fields
from rag_engine.app.retire_cleanup import clean_retired_versions
from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import IndexVersion, IndexVersionStatus
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import (
    ComputeIndexElements,
    IndexMaintenance,
    LockMode,
    SearchCopy,
    UnitOfWork,
)

# 재색인 시작이 물러난 버전에 남은 것(컬렉션과 조각)을 치우는 데 쓰는 시간의 합(초). 부르는 때에
# 읽는다.
CLEANUP_SECONDS: Final = 5.0


@dataclass(frozen=True, slots=True)
class ReindexStarted:
    """시작한 재색인. `jobs_enqueued`는 새로 넣은 작업 수다(대기 작업이 이미 있던 문서는 그 작업이
    맡아 세지 않는다)."""

    index_version_id: UUID
    jobs_enqueued: int


async def start_reindex(
    unit_of_work: UnitOfWork,
    maintenance: IndexMaintenance,
    search_copy: SearchCopy,
    compute_elements: ComputeIndexElements,
    knowledge_base_id: UUID,
    *,
    request_id: UUID,
    now: datetime,
) -> ReindexStarted:
    async with unit_of_work.begin() as transaction:
        found = await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id)
    if found is None:
        raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
    await clean_retired_versions(
        maintenance, search_copy, found.id, cleanup_seconds=CLEANUP_SECONDS
    )
    async with unit_of_work.begin() as transaction:
        locked = await transaction.catalog.lock_knowledge_bases([found.id], LockMode.UPDATE)
        if not locked:
            # 읽은 뒤 잠그기 전에 삭제됐다.
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        (knowledge_base,) = locked
        # 문서가 하나도 없으면 아래에서 곧바로 전환하므로 버전 행도 먼저 잠근다.
        await transaction.catalog.lock_live_index_versions([knowledge_base.id])
        live = await transaction.catalog.list_live_index_versions(knowledge_base.id)
        if any(version.status is IndexVersionStatus.BUILDING for version in live):
            raise RequestError(ErrorCode.REINDEX_IN_PROGRESS, "이 지식베이스는 재색인 중이다")
        elements = compute_elements(
            knowledge_base.embedding_model,
            knowledge_base.embedding_dimensions,
            knowledge_base.chunking,
        )
        current = next((v for v in live if v.status is IndexVersionStatus.CURRENT), None)
        document_ids = await transaction.documents.list_live_document_ids(knowledge_base.id)
        # 까닭과 바뀐 칸은 새 버전을 만들기 전의 현재 버전과 설정을 견준 지금 값이다. 뒤에 현재
        # 버전이나 설정이 바뀌면 다시 낼 수 없어 지금 적는다.
        reasons = reindex_reasons(knowledge_base, current, elements, len(document_ids))
        changed = (
            ()
            if current is None
            else changed_chunking_fields(current.chunking, knowledge_base.chunking)
        )
        version = IndexVersion(
            id=new_id(),
            knowledge_base_id=knowledge_base.id,
            schema_version=elements.schema_version,
            embedding_endpoint=knowledge_base.embedding_endpoint,
            embedding_model=elements.embedding_model,
            embedding_dimensions=elements.embedding_dimensions,
            chunking=knowledge_base.chunking,
            chunking_hash=elements.chunking_hash,
            tokenizer_version=elements.tokenizer_version,
            status=IndexVersionStatus.BUILDING,
            created_at=now,
            retired_at=None,
            reindex_reasons=reasons,
            changed_chunking=changed,
        )
        await transaction.catalog.add_index_version(version)
        await transaction.index.create_pending_states(version.id, document_ids, now)
        enqueued = await transaction.jobs.enqueue_missing(document_ids, request_id, now)
        await check_version_switch(transaction, version)
    return ReindexStarted(version.id, enqueued)
