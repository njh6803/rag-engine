"""지식베이스를 만드는 유스케이스(group-kb 명세 "지식베이스의 생성과 수정", 티켓 06).

화면에서 정하는 것은 이름, 설명, 넣을 그룹, 청킹, 리랭커 사용, 최소 점수 기본값이다. 임베딩 서버의
주소·모델·차원은 기본 지식베이스에 적힌 값을 베낀다. 준비 명령이 모든 지식베이스의 그 값을 설정
파일의 값으로 맞추므로 기본 지식베이스의 값이 곧 설치의 값이다. 서버 프로세스의 설정에서 읽지 않는
까닭은 서버가 임베딩 주소 설정 없이도 뜨게 되어 있기 때문이다.

적지 않은 칸은 청킹이 제품의 기본값(구조 우선, 512, 64), 리랭커 사용이 설치에 리랭커가 있을 때
켬이고 없을 때 끔, 최소 점수가 비움이다. 설정 파일의 청킹 값은 기본 지식베이스를 처음 만들 때만
쓰인다. 리랭커를 켜면 서버가 읽는 설정의 리랭커 주소와 모델을 지식베이스에 적는다.

한 작업 단위에서 지식베이스와 첫 현재 색인 판과 소속을 만들고 맞추기 작업을 넣는다. 벡터 색인
(HNSW)은 요청이 아니라 맞추기 작업이 만든다. 요청에 걸리는 시간이 그 설치의 조각 표에 매이지
않게 하려는 것이다. 잠금 순서는 어드바이저리 잠금(지식베이스 설정), 그룹 행(함께 읽는 잠금),
지식베이스 행, 색인 판, 작업 행이다.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from rag_engine.app.default_records import lock_group_shared
from rag_engine.domain.entities import (
    ChunkingConfig,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
)
from rag_engine.domain.errors import (
    ErrorCode,
    InvalidInput,
    KnowledgeBaseNameTakenError,
    RequestError,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.knowledge_base_rules import (
    DEFAULT_CHUNKING,
    InvalidKnowledgeBaseSetting,
    RerankerRuleViolation,
    check_chunking,
    check_min_score,
    check_reranker_rules,
)
from rag_engine.domain.ports import ComputeIndexElements, UnitOfWork
from rag_engine.domain.resource_names import InvalidResourceName, check_description, normalize_name

_NAME_KIND = "invalid_name"
_DESCRIPTION_KIND = "invalid_description"
_SETTING_KIND = "invalid_setting"


@dataclass(frozen=True, slots=True)
class RerankerServer:
    """서버가 읽는 설정의 리랭커 서버. 주소가 있으면 설치에 리랭커 서버가 있는 것이다."""

    url: str | None
    model: str | None

    @property
    def installed(self) -> bool:
        return self.url is not None


@dataclass(frozen=True, slots=True)
class NewKnowledgeBase:
    """생성 요청의 칸. `chunking`, `reranker_enabled`, `min_score`를 `None`으로 두면 적지 않은
    것이다."""

    name: str
    description: str = ""
    group_ids: tuple[UUID, ...] = ()
    chunking: ChunkingConfig | None = None
    reranker_enabled: bool | None = None
    min_score: float | None = None


async def create_knowledge_base(
    unit_of_work: UnitOfWork,
    compute_elements: ComputeIndexElements,
    request: NewKnowledgeBase,
    *,
    reranker: RerankerServer,
    request_id: UUID,
    now: datetime,
) -> UUID:
    """지식베이스를 만들고 그 UUID를 낸다. 이름이나 설명, 청킹, 최소 점수가 규칙에 어긋나면 422
    `validation_error`(`loc`이 어긋난 칸)이고, 리랭커 규칙을 어기면 422
    `min_score_requires_reranker`나 `reranker_not_installed`다. 같은 이름이 있으면 409
    `knowledge_base_name_taken`, 없는 그룹을 적으면 404 `group_not_found`다."""
    name = _checked_name(request.name)
    description = _checked_description(request.description)
    try:
        chunking = (
            DEFAULT_CHUNKING
            if request.chunking is None
            else check_chunking(
                request.chunking.strategy,
                request.chunking.max_tokens,
                request.chunking.overlap_tokens,
            )
        )
        min_score = check_min_score(request.min_score)
    except InvalidKnowledgeBaseSetting as error:
        raise InvalidInput(error.loc, _SETTING_KIND, str(error)) from None
    enabled = reranker.installed if request.reranker_enabled is None else request.reranker_enabled
    try:
        check_reranker_rules(
            installed=reranker.installed,
            stored_enabled=False,
            stored_min_score=None,
            enabled=enabled,
            min_score=min_score,
        )
    except RerankerRuleViolation as error:
        raise RequestError(error.code, str(error)) from None

    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        await catalog.lock_knowledge_base_settings()
        # 그룹 행은 ID 순으로 함께 읽는 잠금을 잡아, 같은 그룹을 지우는 작업 단위가 먼저 끝났으면
        # 없는 그룹을 받는다.
        for group_id in sorted(set(request.group_ids)):
            await lock_group_shared(catalog, group_id)
        default = await catalog.get_default_knowledge_base()
        if default is None:
            raise RuntimeError("기본 지식베이스가 없다")
        knowledge_base = KnowledgeBase(
            id=new_id(),
            name=name,
            description=description,
            embedding_endpoint=default.embedding_endpoint,
            embedding_model=default.embedding_model,
            embedding_dimensions=default.embedding_dimensions,
            reranker_endpoint=reranker.url if enabled else None,
            reranker_model=reranker.model if enabled else None,
            chunking=chunking,
            current_index_version_id=None,
            is_default=False,
            min_score=min_score,
            reranker_enabled=enabled,
        )
        try:
            await catalog.create_knowledge_base(knowledge_base)
        except KnowledgeBaseNameTakenError:
            raise RequestError(
                ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN, "같은 이름의 지식베이스가 이미 있다"
            ) from None
        version = _first_version(knowledge_base, compute_elements, now)
        await catalog.add_index_version(version)
        await catalog.switch_current_version(knowledge_base.id, version.id)
        for group_id in sorted(set(request.group_ids)):
            await catalog.add_group_to_knowledge_base(knowledge_base.id, group_id)
        await transaction.jobs.enqueue_reconcile(knowledge_base.id, request_id, now)
        return knowledge_base.id


def _first_version(
    knowledge_base: KnowledgeBase, compute_elements: ComputeIndexElements, now: datetime
) -> IndexVersion:
    elements = compute_elements(
        knowledge_base.embedding_model,
        knowledge_base.embedding_dimensions,
        knowledge_base.chunking,
    )
    return IndexVersion(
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
    )


def _checked_name(name: str) -> str:
    try:
        return normalize_name(name)
    except InvalidResourceName as error:
        raise InvalidInput(("name",), _NAME_KIND, str(error)) from None


def _checked_description(description: str) -> str:
    try:
        return check_description(description)
    except InvalidResourceName as error:
        raise InvalidInput(("description",), _DESCRIPTION_KIND, str(error)) from None
