"""문서가 드는 살아 있는 색인 버전(명세 "수집 파이프라인과 작업"의 대상 버전)."""

from collections.abc import Sequence
from uuid import UUID

from rag_engine.domain.entities import IndexVersion, IndexVersionStatus, KnowledgeBase
from rag_engine.domain.ports import Transaction


async def live_index_versions(transaction: Transaction, group_id: UUID) -> list[IndexVersion]:
    """그 그룹이 든 모든 지식베이스의 현재 버전과 만드는 중인 버전."""
    versions: list[IndexVersion] = []
    for knowledge_base in await transaction.catalog.list_knowledge_bases_of_group(group_id):
        versions.extend(await transaction.catalog.list_live_index_versions(knowledge_base.id))
    return versions


def model_changed(knowledge_base: KnowledgeBase, version: IndexVersion) -> bool:
    """버전을 만든 임베딩 모델이나 차원이 지금 설치의 것과 다른가. 지식베이스에 적힌 값은 지금 설정
    파일의 값이고(`migrate`가 적는다) 버전에 적힌 것은 만들 때의 값이다. 서버가 별칭으로 아는
    이름으로 바꾼 것도 다른 모델로 센다."""
    return (knowledge_base.embedding_model, knowledge_base.embedding_dimensions) != (
        version.embedding_model,
        version.embedding_dimensions,
    )


async def unservable_current_ids(
    transaction: Transaction, group_id: UUID, versions: Sequence[IndexVersion]
) -> set[UUID]:
    """`versions` 가운데 새 조각을 만들지 않을 현재 버전(ADR 0008 이력 2026-12-23). 모델이나 차원이
    바뀐(`model_changed`) 현재 버전은 더는 채울 수 없다고 본다. 만드는 중인 버전의 값은 보지 않는다.
    `versions`에 그 밖의 버전이 하나도 없으면 빈 집합이다. 그때(지식베이스 하나가 재색인을 시작하기
    전)는 건너뛰지 않고 전처럼 실패한다."""
    served = {
        knowledge_base.id: knowledge_base
        for knowledge_base in await transaction.catalog.list_knowledge_bases_of_group(group_id)
    }
    unservable = {
        version.id
        for version in versions
        if version.status is IndexVersionStatus.CURRENT
        and version.knowledge_base_id is not None
        and version.knowledge_base_id in served
        and model_changed(served[version.knowledge_base_id], version)
    }
    return unservable if len(unservable) < len(versions) else set()
