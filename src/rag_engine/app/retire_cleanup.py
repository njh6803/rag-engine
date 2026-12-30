"""물러난 버전의 정리(명세 "수집 파이프라인과 작업"의 버전 전환 항목).

전환을 커밋한 뒤 작업자가 트랜잭션 밖에서 한다. 검색 사본의 컬렉션을 먼저 지운다 (qdrant-search
명세 "버전 전환과 물러난 버전 정리"). 지우지 못한 버전은 조각도 색인도 건드리지 않아 다음에 다시
한다. 그다음 HNSW 색인을 지우고(그래야 조각을 지울 때 색인을 함께 고치지 않는다), 조각은 상수 크기의
묶음마다 별도 트랜잭션에서 지운다. 큰 지식베이스에서 한 트랜잭션을 길게 하지 않기 위해서다. 정리는
멱등이고 겹쳐 돌아도 안전하다. 그 사이에 작업자가 죽거나, 전환 전에 대상 버전을 읽은 작업이 정리
뒤에 그 버전에 조각을 써서 남은 것은 검색에 보이지 않으며, 다음 정리가 다시 지운다.

사본의 상태 줄은 조각 지우기를 마친 뒤에 지운다. 조각을 지운 뒤 죽어 줄만 남은 버전도 정리할
버전으로 나온다.

컬렉션을 지우지 못했을 때는 부르는 쪽이 둘로 갈린다. 작업자가 작업을 마칠 때마다 도는 정리와 맞추기
작업은 그 차례를 끝낸다. 재색인 시작은 컬렉션을 지우는 데 쓰는 시간을 모두 합쳐
`collection_seconds`까지로 묶고, 시간이 남으면 나머지 버전을 이어서 한다.

주인 없는 버전(삭제한 지식베이스의 버전, group-kb 명세 "지식베이스 삭제")은 조각 뒤에 삭제 보관함의
조각도 묶음으로 비우고 버전 행까지 지운다. 행을 지울 때 조각이나 보관 조각이 다시 생겼으면 행을
남기고, 정리가 비울 버전을 찾는 조건이 주인 없는 버전을 행이 있는 동안 늘 내므로 다음 정리가 다시
비운다.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import IndexMaintenance, SearchCopy

# 조각을 한 번에 지우는 수. 한 트랜잭션이 잡는 행 잠금과 걸리는 시간을 일정하게 묶는다.
CLEAN_BATCH_CHUNKS: Final = 1000


@dataclass(frozen=True, slots=True)
class CleanedVersion:
    """정리한 물러난 버전 하나와 지운 조각 수. 지식베이스 칸은 주인 없는 버전에서 비어 있다."""

    index_version_id: UUID
    knowledge_base_id: UUID | None
    chunks_deleted: int


async def clean_retired_versions(
    maintenance: IndexMaintenance,
    search_copy: SearchCopy,
    knowledge_base_id: UUID | None = None,
    *,
    batch_chunks: int = CLEAN_BATCH_CHUNKS,
    collection_seconds: float | None = None,
    on_undeleted: Callable[[UUID, CopyFailureReason], None] | None = None,
) -> list[CleanedVersion]:
    """남은 색인, 조각, 사본 상태 줄이 있는 물러난 버전과 주인 없는 버전을 정리해 버전마다 결과를
    낸다. 지식베이스를 주면 그 지식베이스의 물러난 버전만이다.

    컬렉션을 지우지 못한 버전은 결과에 없고 `on_undeleted`로 알린다. `collection_seconds`가 없으면
    처음 지우지 못한 데서 차례를 끝내고, 있으면 그 시간 안에서 다음 버전을 잇는다."""
    cleaned: list[CleanedVersion] = []
    remaining = collection_seconds
    for version in await maintenance.list_versions_to_clean(knowledge_base_id):
        copy_id = await maintenance.get_version_copy(version.id)
        if copy_id is not None:
            if remaining is not None and remaining <= 0:
                continue
            started = asyncio.get_running_loop().time()
            reason = await _delete_collection(search_copy, copy_id, remaining)
            if remaining is not None:
                remaining -= asyncio.get_running_loop().time() - started
            if reason is not None:
                if on_undeleted is not None:
                    on_undeleted(version.id, reason)
                if collection_seconds is None:
                    break
                continue
        await maintenance.drop_version_index(version.id)
        deleted = 0
        while batch := await maintenance.delete_version_chunks(version.id, batch_chunks):
            deleted += batch
        if version.knowledge_base_id is None:
            while await maintenance.delete_version_archived_chunks(version.id, batch_chunks):
                pass
        await maintenance.delete_version_copy(version.id)
        if version.knowledge_base_id is None:
            await maintenance.delete_ownerless_version(version.id)
        cleaned.append(CleanedVersion(version.id, version.knowledge_base_id, deleted))
    return cleaned


async def _delete_collection(
    search_copy: SearchCopy, copy_id: UUID, seconds: float | None
) -> CopyFailureReason | None:
    """컬렉션 하나를 지운다. 지우지 못했으면 그 사유를 낸다. 시간이 다 된 것은 닿지 않음이다."""
    try:
        async with asyncio.timeout(seconds):
            await search_copy.delete_collection(copy_id)
    except TimeoutError:
        return CopyFailureReason.UNREACHABLE
    except SearchCopyError as error:
        return error.reason
    return None
