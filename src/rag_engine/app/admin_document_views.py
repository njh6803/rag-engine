"""문서 화면이 읽는 조각 목록과 파싱 결과(명세 "화면이 쓰는 조회", 스토리 37).

조각 목록은 지식베이스 하나의 볼 버전(현재 버전, 없으면 만드는 중인 버전)에 든 그 문서의 조각을
차례대로 낸다. `knowledge_base`는 지식베이스의 UUID이고, 비우면 그 문서의 그룹이 든 지식베이스
가운데 이름순으로 첫째를 본다. 임시 삭제한 문서(지움 표시가 선 원천의 문서 포함)는 조각이 삭제
보관함에 있고 검색되지 않으므로 빈 목록이다. 파싱 결과는 문서의 최신 파싱 결과 행에서 블록을
차례대로 낸다. 파싱하기 전의 문서는 빈 목록이고, 임시 삭제한 문서도 그 행이 남아 있어 그대로 읽는다.
삭제 보관 기간이 지나 영구 삭제한 문서(`purge`)는 그 행도 지워져 빈 목록이다. 두 조회 모두 토큰의
지식베이스 범위를 보지 않는다(관리 API는 `admin` 토큰의 몫이다). 조각과 파싱 결과의 글은 문서의
내용이라 로그에 남기지 않는다(원칙 V).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from rag_engine.domain.entities import (
    Block,
    ChunkListing,
    Document,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import Transaction, UnitOfWork


@dataclass(frozen=True, slots=True)
class ChunkPage:
    """조각 목록의 한 쪽. 볼 지식베이스나 버전이 없으면 `knowledge_base`나 `index_version`이
    `None`이다. `index_version`은 그 지식베이스에서 버전을 만든 차례(1부터)이고 `total`은 `limit`과
    `after`를 보지 않은, 그 버전에 든 그 문서의 조각 수다."""

    knowledge_base: str | None
    index_version: int | None
    chunks: list[ChunkListing]
    total: int


@dataclass(frozen=True, slots=True)
class ContentPage:
    """파싱 결과의 한 쪽. `total`은 문서의 블록 전체 수다."""

    blocks: list[Block]
    total: int


async def get_document_chunks(
    unit_of_work: UnitOfWork,
    document_id: UUID,
    *,
    knowledge_base: UUID | None,
    limit: int,
    after: int | None,
) -> ChunkPage:
    async with unit_of_work.begin() as transaction:
        document = await _document(transaction, document_id)
        base = await _knowledge_base_to_see(transaction, document, knowledge_base)
        if base is None:
            return ChunkPage(None, None, [], 0)
        # 볼 버전과 번호를 한 번 읽은 같은 목록에서 낸다. 두 번 읽으면 그 사이에 지식베이스 삭제가
        # 커밋돼, 고른 버전이 없는 목록에서 번호를 찾는다.
        versions = await transaction.catalog.list_index_versions(base.id)
        version = _version_to_see(versions)
        if version is None:
            return ChunkPage(base.name, None, [], 0)
        number = _version_number(versions, version)
        if await _is_deleted(transaction, document):
            return ChunkPage(base.name, number, [], 0)
        return ChunkPage(
            knowledge_base=base.name,
            index_version=number,
            chunks=await transaction.index.list_chunk_page(document.id, version.id, after, limit),
            total=await transaction.index.count_chunks(document.id, version.id),
        )


async def get_document_content(
    unit_of_work: UnitOfWork, document_id: UUID, *, start: int, limit: int
) -> ContentPage:
    async with unit_of_work.begin() as transaction:
        document = await _document(transaction, document_id)
        content = await transaction.documents.get_content(document.id)
        if content is None:
            return ContentPage([], 0)
        blocks = list(content.blocks)
        return ContentPage(blocks[start : start + limit], len(blocks))


async def _document(transaction: Transaction, document_id: UUID) -> Document:
    document = await transaction.documents.get(document_id)
    if document is None:
        raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
    return document


async def _is_deleted(transaction: Transaction, document: Document) -> bool:
    if document.deleted_at is not None:
        return True
    source = await transaction.catalog.get_source_by_id(document.source_id)
    return source is not None and source.deleted_at is not None


async def _knowledge_base_to_see(
    transaction: Transaction, document: Document, knowledge_base_id: UUID | None
) -> KnowledgeBase | None:
    """UUID를 주면 그 지식베이스이고, 그 문서의 그룹이 든 것이어야 한다. 비우면 이름순 첫째다."""
    candidates = sorted(
        await transaction.catalog.list_knowledge_bases_of_group(document.group_id),
        key=lambda found: found.name,
    )
    if knowledge_base_id is None:
        return candidates[0] if candidates else None
    if await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id) is None:
        raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
    for found in candidates:
        if found.id == knowledge_base_id:
            return found
    raise RequestError(
        ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "그 문서의 그룹이 든 지식베이스가 아니다"
    )


def _version_to_see(versions: Sequence[IndexVersion]) -> IndexVersion | None:
    """현재 버전이고, 없으면 만드는 중인 버전이다. 둘 다 없으면 `None`이다."""
    for status in (IndexVersionStatus.CURRENT, IndexVersionStatus.BUILDING):
        for version in versions:
            if version.status is status:
                return version
    return None


def _version_number(versions: Sequence[IndexVersion], version: IndexVersion) -> int:
    """그 지식베이스에서 버전을 만든 차례(1부터). 버전 목록이 ID의 내림차순이라 끝에서부터 센다."""
    return len(versions) - [found.id for found in versions].index(version.id)
