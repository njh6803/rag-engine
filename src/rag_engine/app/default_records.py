"""기본 레코드 보장(명세 "관리 명령"의 `migrate`). 마이그레이션 뒤 기본 원천 둘(`default`,
`upload`)과 기본 그룹·지식베이스, 첫 현재 색인 버전이 있게 하고, 모든 지식베이스의 임베딩 서버와
리랭커 서버의 값을 설정 파일의 값으로 맞춘다. 멱등이다. 원천 둘은 모두 밀어 넣는 원천이다.

기본 그룹과 기본 지식베이스는 이름이 아니라 "기본" 표시로 찾고, 표시가 선 것이 없을 때만 만든다.
이름을 고친 뒤에도 같은 것이 나오므로 다음 준비 명령이 `default`를 하나 더 만들지 않는다. 둘을 잇는
것은 둘 가운데 하나라도 이번에 만들었을 때뿐이다. 운영자가 기본 지식베이스에서 기본 그룹을 뺀 뒤에는
다시 잇지 않는다(group-kb 명세 "준비 명령과 설정 파일", ADR 0029).

설정 파일의 청킹과 최소 점수 값은 기본 지식베이스를 처음 만들 때만 쓰인다. 그 뒤에는 화면이 주인이라
이 보장은 두 값을 고치지 않는다. 임베딩 서버의 주소·모델·차원과 리랭커 서버의 주소·모델은 설정
파일이 주인이라 돌 때마다 모든 지식베이스에 맞춘다. 리랭커는 지식베이스의 "리랭커 사용"이 참일 때만
적고, 설정 파일에 리랭커 주소가 없으면 모두 비운다. "리랭커 사용" 칸 자체는 건드리지 않아 설치에서
리랭커를 뺐다가 다시 넣어도 지식베이스마다의 선택이 남는다.

작업 단위의 맨 앞에서 고정 키의 어드바이저리 잠금을 잡고(`lock_knowledge_base_settings`), 그 뒤의 새
문장에서 지식베이스 목록을 읽어 모든 행을 ID 순으로 `FOR UPDATE`로 잠근 뒤 쓴다. 준비 명령은 서버와
작업자가 도는 동안에도 다시 돌 수 있어서, 리랭커 사용을 끄는 수정이나 지식베이스를 만드는 요청과
겹쳐도 틀린 값이 남지 않게 하려는 것이다. 기본 지식베이스 행만 따로 잠그지 않는 까닭은 재색인 시작이
그 행을 쥔 채 오래 돌기 때문이고, 모든 행을 잠그는 이 자리는 설치처가 서비스를 띄울 때만 돌아 겹침이
드물다.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from rag_engine.domain.entities import (
    MAX_EMBEDDING_DIMENSIONS,
    ChunkingConfig,
    Group,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
    Source,
    SourceKind,
)
from rag_engine.domain.errors import ConfigurationError, ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Catalog, ComputeIndexElements, LockMode, UnitOfWork

DEFAULT_NAME = "default"


async def require_group(catalog: Catalog, group_id: UUID | None) -> Group:
    """UUID로 가리킨 그룹을 읽고 그 행을 함께 읽는 잠금(`FOR SHARE`)으로 잡는다. 적지 않았으면
    (`None`) "기본" 표시가 선 기본 그룹이다. 그 UUID의 그룹이 없으면 404 `group_not_found`다. 그룹을
    지우는 작업 단위가 고치는 잠금으로 잡고 있으면 그것이 끝나기를 기다린 뒤 없는 그룹을
    받는다(group-kb 명세 "그룹"). 수집과 가져오는 원천 만들기가 함께 쓴다."""
    found = (
        await catalog.get_default_group()
        if group_id is None
        else await catalog.get_group_by_id(group_id)
    )
    if found is None:
        raise RequestError(ErrorCode.GROUP_NOT_FOUND, "그 UUID의 그룹이 없다")
    return await lock_group_shared(catalog, found.id)


async def lock_group_shared(catalog: Catalog, group_id: UUID) -> Group:
    """그룹 행을 함께 읽는 잠금으로 잡고 잠근 뒤의 값을 낸다. 지워졌으면 404 `group_not_found`다.
    그룹을 새로 골라 쓰는 작업 단위는 문서나 원천을 쓰기 전에 이 잠금으로 그룹이 아직 있는지 본다.
    잠금 순서는 원천 행, 그룹 행, 문서 행, 지식베이스 행, 작업 행이다."""
    locked = await catalog.lock_group(group_id, LockMode.SHARE)
    if locked is None:
        raise RequestError(ErrorCode.GROUP_NOT_FOUND, "그 UUID의 그룹이 없다")
    return locked


# 관리자 페이지가 파일을 올릴 때 수집 API의 `source`에 적는 밀어 넣는 원천이다(source-sync 명세
# "따르는 것과 범위"). 업로드에 끝점을 따로 두지 않는다.
UPLOAD_NAME = "upload"


@dataclass(frozen=True, slots=True)
class DefaultKnowledgeBaseSettings:
    """설정 파일(`RAG_DEFAULT_*`)이 정하는 값. 임베딩 서버와 리랭커 서버의 값은 돌 때마다 모든
    지식베이스에 맞춘다. 청킹과 최소 점수는 기본 지식베이스를 처음 만들 때만 쓴다. 리랭커가 없으면
    끝점과 모델이 모두 `None`이다. `min_score`는 검색의 최소 점수 기본값이고 `None`이면 거르지
    않는다. 리랭커가 없는데 값이 있는 조합은 기본 지식베이스를 처음 만들 때 거부한다."""

    embedding_url: str
    embedding_model: str
    embedding_dimensions: int
    reranker_url: str | None
    reranker_model: str | None
    chunking: ChunkingConfig
    min_score: float | None


async def ensure_default_records(
    unit_of_work: UnitOfWork,
    settings: DefaultKnowledgeBaseSettings,
    compute_elements: ComputeIndexElements,
    now: datetime,
) -> None:
    if settings.embedding_dimensions > MAX_EMBEDDING_DIMENSIONS:
        raise ConfigurationError(
            f"임베딩 차원은 {MAX_EMBEDDING_DIMENSIONS} 이하여야 한다"
            f"(설정은 {settings.embedding_dimensions})"
        )
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        await catalog.lock_knowledge_base_settings()
        await catalog.add_source(Source(new_id(), DEFAULT_NAME, SourceKind.PUSH, now))
        await catalog.add_source(Source(new_id(), UPLOAD_NAME, SourceKind.PUSH, now))
        group, created_group = await _ensure_default_group(catalog)
        knowledge_base, created_knowledge_base = await _ensure_default_knowledge_base(
            catalog, settings, compute_elements
        )
        if created_group or created_knowledge_base:
            await catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
        await _match_installation_values(catalog, settings)

        default = await _require_default_knowledge_base(catalog)
        if default.current_index_version_id is None:
            elements = compute_elements(
                default.embedding_model, default.embedding_dimensions, default.chunking
            )
            version = IndexVersion(
                id=new_id(),
                knowledge_base_id=default.id,
                schema_version=elements.schema_version,
                embedding_endpoint=default.embedding_endpoint,
                embedding_model=elements.embedding_model,
                embedding_dimensions=elements.embedding_dimensions,
                chunking=default.chunking,
                chunking_hash=elements.chunking_hash,
                tokenizer_version=elements.tokenizer_version,
                status=IndexVersionStatus.BUILDING,
                created_at=now,
                retired_at=None,
            )
            await catalog.add_index_version(version)
            await catalog.switch_current_version(default.id, version.id)
            # 버전 행을 만드는 작업 단위가 조각 표에 쓸 것을 다 쓴 뒤 커밋 직전에 만든다.
            await transaction.index.create_version_index(version)


async def _ensure_default_group(catalog: Catalog) -> tuple[Group, bool]:
    """ "기본" 표시가 선 그룹을 낸다. 없으면 이름 `default`로 만든다. 만들었는지를 함께 낸다."""
    found = await catalog.get_default_group()
    if found is not None:
        return found, False
    await catalog.add_group(Group(new_id(), DEFAULT_NAME, "", is_default=True))
    created = await catalog.get_default_group()
    if created is None:
        raise RuntimeError("기본 그룹이 없다")
    return created, True


async def _ensure_default_knowledge_base(
    catalog: Catalog, settings: DefaultKnowledgeBaseSettings, compute_elements: ComputeIndexElements
) -> tuple[KnowledgeBase, bool]:
    """ "기본" 표시가 선 지식베이스를 낸다. 없으면 설정 파일의 청킹과 최소 점수로 만든다.
    만들었는지를 함께 낸다."""
    found = await catalog.get_default_knowledge_base()
    if found is not None:
        return found, False
    if settings.min_score is not None and settings.reranker_url is None:
        # 최소 점수는 리랭크 점수에 거는 값이라 리랭커가 없으면 쓸 수 없다. 값은 싣지 않는다.
        raise ConfigurationError(
            "RAG_DEFAULT_MIN_SCORE는 리랭커가 있어야 쓸 수 있다. "
            "RAG_DEFAULT_RERANKER_URL을 적거나 RAG_DEFAULT_MIN_SCORE를 비운다"
        )
    # 모르는 청킹 전략은 만들기 전에 여기서 거부된다.
    compute_elements(settings.embedding_model, settings.embedding_dimensions, settings.chunking)
    await catalog.add_knowledge_base(_new_knowledge_base(settings))
    return await _require_default_knowledge_base(catalog), True


async def _require_default_knowledge_base(catalog: Catalog) -> KnowledgeBase:
    found = await catalog.get_default_knowledge_base()
    if found is None:
        raise RuntimeError("기본 지식베이스가 없다")
    return found


def _new_knowledge_base(settings: DefaultKnowledgeBaseSettings) -> KnowledgeBase:
    has_reranker = settings.reranker_url is not None
    return KnowledgeBase(
        id=new_id(),
        name=DEFAULT_NAME,
        description="",
        embedding_endpoint=settings.embedding_url,
        embedding_model=settings.embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
        reranker_endpoint=settings.reranker_url,
        reranker_model=settings.reranker_model,
        chunking=settings.chunking,
        current_index_version_id=None,
        is_default=True,
        min_score=settings.min_score,
        reranker_enabled=has_reranker,
        llm_export_allowed=False,
    )


async def _match_installation_values(
    catalog: Catalog, settings: DefaultKnowledgeBaseSettings
) -> None:
    """모든 지식베이스에 임베딩 서버와 리랭커 서버의 값을 설정 파일의 값으로 적는다. 목록은 잠금을
    잡은 뒤의 새 문장에서 읽고, 행은 ID 순으로 고치는 잠금으로 잡은 뒤 "리랭커 사용"을 읽는다."""
    listed = await catalog.list_knowledge_bases()
    locked = await catalog.lock_knowledge_bases(
        [knowledge_base.id for knowledge_base in listed], LockMode.UPDATE
    )
    # 끝점을 고칠 버전 행은 지식베이스 차례가 아니라 버전 ID 차례로 먼저 잡는다.
    await catalog.lock_live_index_versions([knowledge_base.id for knowledge_base in locked])
    for knowledge_base in locked:
        wanted = _with_installation_values(knowledge_base, settings)
        if wanted != knowledge_base:
            await catalog.update_knowledge_base(wanted)
        await _follow_moved_endpoint(catalog, knowledge_base, settings)


def _with_installation_values(
    knowledge_base: KnowledgeBase, settings: DefaultKnowledgeBaseSettings
) -> KnowledgeBase:
    wanted = replace(
        knowledge_base,
        embedding_endpoint=settings.embedding_url,
        embedding_model=settings.embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
    )
    if settings.reranker_url is None:
        return replace(wanted, reranker_endpoint=None, reranker_model=None)
    if knowledge_base.reranker_enabled:
        return replace(
            wanted, reranker_endpoint=settings.reranker_url, reranker_model=settings.reranker_model
        )
    return wanted


async def _follow_moved_endpoint(
    catalog: Catalog, knowledge_base: KnowledgeBase, settings: DefaultKnowledgeBaseSettings
) -> None:
    """임베딩 모델과 차원이 설정과 같고 끝점만 다른 살아 있는 버전(만드는 중인 버전 포함)의 끝점을
    고친다. 같은 모델이 다른 주소로 옮긴 것이라 재색인이 아니다."""
    for version in await catalog.list_live_index_versions(knowledge_base.id):
        same_model = (
            version.embedding_model == settings.embedding_model
            and version.embedding_dimensions == settings.embedding_dimensions
        )
        if same_model and version.embedding_endpoint != settings.embedding_url:
            await catalog.update_index_version_endpoint(version.id, settings.embedding_url)
