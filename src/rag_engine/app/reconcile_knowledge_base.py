"""맞추기 작업의 유스케이스(group-kb 명세 "맞추기 작업", 티켓 04).

지식베이스 하나의 색인을 그 지식베이스에 지금 든 그룹(소속)에 맞춘다. 소속을 바꾸는 요청은 소속만
바꾸고 이 작업에 색인 맞추기를 맡긴다(그룹 넣기 `add_knowledge_base_group`과 그룹 빼기
`remove_knowledge_base_group`이 그 요청이고, 지식베이스 생성과 하루 한 번 도는 정리 작업도 이 작업을
넣는다. 지식베이스 삭제 `delete_knowledge_base`와 정리 작업은 주인 없는 버전을 비우려고 지식베이스를
비운 작업도 넣는다). 작업자가 여기서 네 가지를 한다. 앞의 셋은
옵션에 지식베이스 UUID가 있고 그 지식베이스가 남아 있을 때만 한다.

1. 벡터 색인 만들기. 지식베이스 행을 `FOR UPDATE`로 잡은 뒤 살아 있는 버전을 다시 읽어 색인이 없는
   버전에만 만들고, 다 만들어 커밋할 때까지 그 잠금을 쥔다. 함께 읽는 잠금으로 잡으면 같은
   지식베이스의 작업 둘이 서로를 막지 않아 같은 이름의 색인을 함께 만들려 한다(뒤의 작업이
   `23505`로 실패한다). 만드는 사이에 지식베이스가 삭제돼 색인 버전 행이 없는 벡터 색인이 남는
   일도 이 잠금이 막는다.
2. 색인 작업 넣기. 그 지식베이스에 든 그룹의 지워지지 않은 문서 가운데 살아 있는 버전에 색인 상태가
   없는 문서에 색인 작업을 넣는다. 문서 ID 차례로 묶음씩 훑고 묶음마다 작업 단위를 따로 쓴다.
   대기 작업이 이미 있는 문서는 그 작업이 맡는다. 색인 상태가 실패로 적힌 문서는 상태가 있어
   넣지 않는다.
3. 남은 조각 비우기. 살아 있는 버전의 조각 가운데 그룹이 그 지식베이스에 들어 있지 않은 것을
   묶음씩 지운다. 묶음마다 작업 단위를 따로 쓰고, 지식베이스 행을 `FOR SHARE`로 잡은 뒤 소속과
   살아 있는 버전을 다시 읽는다. 다른 작업 단위가 잠근 조각은 건너뛰고 다음에 다시 본다.
4. 물러난 버전 비우기. 작업자가 작업 하나를 마칠 때마다 도는 물러난 버전 정리를
   부른다(`retire_cleanup`).

지식베이스가 이미 삭제됐으면 넷째만 한다. 묶음마다 커밋하므로 중간에 멈춰도 한 일은 남고 다시
돌면 남은 것만 한다. 쓰는 작업 단위는 끝에서 `hold_attempt`로 작업 담당 기록을 잃지 않았는지 보고,
잃었으면 그 작업 단위를 롤백한다. 잠금 순서는 지식베이스 행, 색인 버전 행, 작업 행이다. 셋째 일의
`delete_chunks_outside_groups`는 조각을 지우기 전에 버전 행을 함께 읽는 잠금으로 잡는다. 둘째 일은
지식베이스 행을 잠그지 않고 읽기만 하며, 문서 ID 순으로 문서마다 대기 작업을 넣거나 있는 것을 잠근다
(`enqueue_missing`). 소속을 바꾸는 요청과 겹치는 틈 가운데
첫째 일과 셋째 일은 그 요청의 잠금 차례(그룹 넣기는 그룹 행, 지식베이스 행, 작업 행. 그룹 빼기는
지식베이스 행, 작업 행)가 맡는다. 문서 단위의 쓰기와 겹치는 틈은 그 쓰기가 지식베이스 행을 잠근 뒤
소속을 다시 읽어(`lock_targets`) 막는다.
둘째 일은 지식베이스 행을 잠그지 않으므로, 둘째 일이 도는 중에 들어온 그룹은 그 요청이 커밋 뒤에
넣는 새 맞추기 작업이 맡는다(대기 작업의 유일 색인은 `queued`만 세므로, 실행 중인 작업 옆에
새 대기 작업이 따로 선다).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.job_attempt import hold_attempt
from rag_engine.app.retire_cleanup import CLEAN_BATCH_CHUNKS, clean_retired_versions
from rag_engine.domain.entities import Job
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.ports import IndexMaintenance, LockMode, SearchCopy, UnitOfWork

# 둘째 일의 묶음 하나가 훑는 문서 수.
DOCUMENT_BATCH: Final = 500


@dataclass(frozen=True, slots=True)
class ReconcileDeps:
    """맞추기 작업이 부르는 포트와 시계, 묶음 크기. 묶음 크기는 시험이 작게 넣는다."""

    unit_of_work: UnitOfWork
    maintenance: IndexMaintenance
    search_copy: SearchCopy
    now: Callable[[], datetime]
    document_batch: int = DOCUMENT_BATCH
    chunk_batch: int = CLEAN_BATCH_CHUNKS
    # 물러난 버전의 컬렉션을 지우지 못했을 때 부른다. 로그는 부른 쪽이 남긴다.
    on_undeleted: Callable[[UUID, CopyFailureReason], None] | None = None


@dataclass(frozen=True, slots=True)
class ReconcileCounts:
    """맞추기 작업이 한 일의 수. 작업자 로그가 싣는다. `knowledge_base_found`가 거짓이면
    지식베이스가 이미 삭제됐거나 UUID가 비어 앞의 셋을 하지 않았다."""

    knowledge_base_found: bool
    vector_indexes_created: int
    index_jobs_enqueued: int
    chunks_deleted: int
    versions_cleaned: int


async def run_reconcile(deps: ReconcileDeps, job: Job) -> ReconcileCounts:
    """네 가지 일을 차례로 하고 한 일의 수를 낸다. 작업 담당 기록을 잃으면 `AttemptLostError`를
    올린다."""
    knowledge_base_id = job.reconcile_knowledge_base_id
    created = enqueued = deleted = 0
    found = False
    if knowledge_base_id is not None:
        built = await _create_vector_indexes(deps, job, knowledge_base_id)
        if built is not None:
            found = True
            created = built
            enqueued = await _enqueue_index_jobs(deps, job, knowledge_base_id)
            deleted = await _delete_leftover_chunks(deps, job, knowledge_base_id)
    cleaned = await clean_retired_versions(
        deps.maintenance,
        deps.search_copy,
        batch_chunks=deps.chunk_batch,
        on_undeleted=deps.on_undeleted,
    )
    return ReconcileCounts(
        knowledge_base_found=found,
        vector_indexes_created=created,
        index_jobs_enqueued=enqueued,
        chunks_deleted=deleted,
        versions_cleaned=len(cleaned),
    )


# 첫째 일 ----------------------------------------------------------------------------------


async def _create_vector_indexes(
    deps: ReconcileDeps, job: Job, knowledge_base_id: UUID
) -> int | None:
    """색인이 없는 살아 있는 버전에 벡터 색인을 만들고 만든 수를 낸다. 지식베이스가 삭제됐으면
    `None`이다."""
    async with deps.unit_of_work.begin() as transaction:
        locked = await transaction.catalog.lock_knowledge_bases(
            [knowledge_base_id], LockMode.UPDATE
        )
        if not locked:
            return None
        created = 0
        for version in await transaction.catalog.list_live_index_versions(knowledge_base_id):
            if not await transaction.index.has_version_index(version.id):
                await transaction.index.create_version_index(version)
                created += 1
        if created:
            await hold_attempt(transaction, job)
        return created


# 둘째 일 ----------------------------------------------------------------------------------


async def _enqueue_index_jobs(deps: ReconcileDeps, job: Job, knowledge_base_id: UUID) -> int:
    """색인 상태가 없는 문서에 색인 작업을 넣고 새로 넣은 수를 낸다. 문서 ID를 커서로 삼아 이미 훑은
    문서를 다시 보지 않는다(작업을 넣어도 색인이 끝나기 전에는 상태가 없다)."""
    enqueued = 0
    after: UUID | None = None
    while True:
        async with deps.unit_of_work.begin() as transaction:
            if await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id) is None:
                return enqueued
            ids = await transaction.documents.list_document_ids_missing_state(
                knowledge_base_id, after, deps.document_batch
            )
            if not ids:
                return enqueued
            # 재색인 시작과 같이 대기 작업이 있는 문서는 그 작업 행을 잠가 두고 새로 넣지 않는다.
            enqueued += await transaction.jobs.enqueue_missing(ids, job.request_id, deps.now())
            await hold_attempt(transaction, job)
        after = ids[-1]
        if len(ids) < deps.document_batch:
            return enqueued


# 셋째 일 ----------------------------------------------------------------------------------


async def _delete_leftover_chunks(deps: ReconcileDeps, job: Job, knowledge_base_id: UUID) -> int:
    """그룹이 지식베이스에 들어 있지 않은 조각을 묶음씩 지우고 지운 수를 낸다. 한 묶음에서 잠긴
    조각을 건너뛰어도 묶음이 다 차지 않았다고 멈추지 않고 다음 묶음에서 다시 본다. 한 조각도 지우지
    못한 묶음이 나오면 남은 것이 없거나 다른 작업 단위가 잠근 것뿐이므로 멈추고, 그것은 다음 맞추기
    작업이 본다."""
    total = 0
    while True:
        async with deps.unit_of_work.begin() as transaction:
            locked = await transaction.catalog.lock_knowledge_bases(
                [knowledge_base_id], LockMode.SHARE
            )
            if not locked:
                return total
            versions = await transaction.catalog.list_live_index_versions(knowledge_base_id)
            deleted = await transaction.index.delete_chunks_outside_groups(
                knowledge_base_id, [version.id for version in versions], deps.chunk_batch
            )
            if deleted:
                await hold_attempt(transaction, job)
        total += deleted
        if deleted == 0:
            return total
