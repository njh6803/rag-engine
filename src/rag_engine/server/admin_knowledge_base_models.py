"""지식베이스 관리 API의 응답 모델(명세 "관리 API"). 경로의 `v1`이 버전이다(원칙 VII).

칸을 더하는 것은 같은 버전이고 칸을 지우거나 뜻을 바꾸면 `v2`다. 다만 정식 릴리스에 아직 실리지
않은 칸은, 정식 릴리스에 실린 호출이 받던 결과를 바꾸지 않는 한 `v1` 그대로 지우거나 뜻을 바꾼다
(원칙 VII, ADR 0031). 시각은 UTC `Z`로 낸다(ADR 0015).
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.admin_knowledge_bases import (
    BuildProgress,
    KnowledgeBaseDetail,
    KnowledgeBaseGroupLine,
    KnowledgeBaseReport,
)
from rag_engine.app.installation import Installation
from rag_engine.app.reindex import ReindexStarted
from rag_engine.domain.entities import IndexVersion, IndexVersionStatus, ReindexReason
from rag_engine.domain.knowledge_base_rules import search_blocked
from rag_engine.server.admin_evaluation_deletion_models import DeletionImpactFields
from rag_engine.server.admin_models import UtcTime


class ChunkingResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy: str
    max_tokens: int
    overlap_tokens: int


class IndexVersionResponse(BaseModel):
    """색인 버전. 요소 넷은 스키마 버전, 임베딩 모델과 차원, 청킹 설정 해시, 토크나이저 버전이다."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    number: int = Field(
        description="그 지식베이스에서 버전을 만든 시각의 차례(1부터)."
        " 화면의 '색인 버전 3'의 번호다"
    )
    status: IndexVersionStatus
    schema_version: int
    embedding_endpoint: str
    embedding_model: str
    embedding_dimensions: int
    chunking: ChunkingResponse
    chunking_hash: str
    tokenizer_version: str
    created_at: UtcTime
    retired_at: UtcTime | None

    @staticmethod
    def of(version: IndexVersion, number: int) -> "IndexVersionResponse":
        return IndexVersionResponse(
            id=version.id,
            number=number,
            status=version.status,
            schema_version=version.schema_version,
            embedding_endpoint=version.embedding_endpoint,
            embedding_model=version.embedding_model,
            embedding_dimensions=version.embedding_dimensions,
            chunking=ChunkingResponse(
                strategy=version.chunking.strategy,
                max_tokens=version.chunking.max_tokens,
                overlap_tokens=version.chunking.overlap_tokens,
            ),
            chunking_hash=version.chunking_hash,
            tokenizer_version=version.tokenizer_version,
            created_at=version.created_at,
            retired_at=version.retired_at,
        )


class BuildProgressResponse(BaseModel):
    """만드는 중인 버전의 진행. 색인 상태 행을 상태마다 센 값이다. 재색인을 시작한 뒤에 지식베이스에
    든 문서는 만드는 중인 버전에 색인 상태가 없어 세지 않는다."""

    model_config = ConfigDict(frozen=True)

    index_version_id: UUID
    number: int = Field(
        description="만드는 중인 버전의 번호. 현재 버전의 번호와 같은 차례로 센다."
        " 화면의 '색인 버전 4를 만듭니다'의 번호다"
    )
    total: int
    pending: int
    indexed: int
    failed: int

    @staticmethod
    def of(progress: BuildProgress) -> "BuildProgressResponse":
        return BuildProgressResponse(
            index_version_id=progress.version.id,
            number=progress.number,
            total=progress.total,
            pending=progress.pending,
            indexed=progress.indexed,
            failed=progress.failed,
        )


class KnowledgeBaseGroupResponse(BaseModel):
    """지식베이스에 든 그룹 하나. 문서와 조각의 수는 그 그룹만의 수다."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str
    is_default: bool
    document_count: int = Field(description="그 그룹의 지워지지 않은 문서 수")
    chunk_count: int = Field(
        description="그 그룹의 문서가 현재 색인 버전에 가진 조각 수. 색인 상태에 적힌 수의 합이다"
    )

    @staticmethod
    def of(line: KnowledgeBaseGroupLine) -> "KnowledgeBaseGroupResponse":
        return KnowledgeBaseGroupResponse(
            id=line.group.id,
            name=line.group.name,
            is_default=line.group.is_default,
            document_count=line.document_count,
            chunk_count=line.chunk_count,
        )


class InstallationResponse(BaseModel):
    """설치가 정하는 값. 화면의 "설치가 정하는 것" 절과 지식베이스 생성 창이 쓴다."""

    model_config = ConfigDict(frozen=True)

    embedding_model: str
    embedding_dimensions: int
    reranker_installed: bool = Field(description="설치에 리랭커 서버가 있는지")
    reranker_model: str | None = Field(description="리랭커 서버의 모델. 서버가 없으면 null")
    default_chunking: ChunkingResponse = Field(description="생성 창이 처음 채울 청킹 값")
    chunking_strategies: list[str] = Field(description="고를 수 있는 청킹 전략")

    @staticmethod
    def of(installation: Installation) -> "InstallationResponse":
        return InstallationResponse(
            embedding_model=installation.embedding_model,
            embedding_dimensions=installation.embedding_dimensions,
            reranker_installed=installation.reranker_installed,
            reranker_model=installation.reranker_model,
            default_chunking=ChunkingResponse(
                strategy=installation.default_chunking.strategy,
                max_tokens=installation.default_chunking.max_tokens,
                overlap_tokens=installation.default_chunking.overlap_tokens,
            ),
            chunking_strategies=list(installation.chunking_strategies),
        )


class KnowledgeBaseResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID = Field(
        description="지식베이스의 UUID. 지식베이스를 가리키는 모든 요청이 이 값을 쓴다"
    )
    name: str
    description: str
    is_default: bool = Field(description="기본 지식베이스인지. 지식베이스를 적지 않은 호출이 쓴다")
    document_count: int = Field(description="그룹 집합에 드는 그룹의, 지워지지 않은 문서 수")
    chunk_count: int = Field(
        description="현재 색인 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합"
        "(색인 상태에 적힌 수). 현재 버전이 없으면 0"
    )
    current_index_version: IndexVersionResponse | None = Field(
        description="현재 색인 버전. 아직 없으면 null"
    )
    reindex_needed: bool = Field(
        description="지식베이스의 지금 설정에서 계산한 버전 요소가 현재 버전과 다르면 참"
    )
    reindex_reasons: list[ReindexReason] = Field(
        description="다시 색인해야 하는 까닭의 코드 목록. 필요 없으면 빈 목록이다. 현재 버전이 없고"
        " 문서도 없으면 `reindex_needed`는 참이어도 빈 목록이다"
    )
    building: BuildProgressResponse | None = Field(
        description="만드는 중인 버전의 진행. 재색인 중이 아니면 null"
    )
    groups: list[KnowledgeBaseGroupResponse] = Field(description="든 그룹. 이름 순")
    search_blocked: bool = Field(
        description="최소 점수 기본값이 있는데 쓸 리랭커가 없어 검색이 `search_unavailable`로"
        " 거부되는 상태면 참"
    )
    llm_export_allowed: bool = Field(
        description="LLM으로 내보내기 허용. 참이면 검색 평가의 LLM 판정이 이 지식베이스의 질의와"
        " 조각의 글을 설치 밖의 LLM으로 보낼 수 있다"
    )

    @staticmethod
    def of(report: KnowledgeBaseReport) -> "KnowledgeBaseResponse":
        return KnowledgeBaseResponse(
            id=report.knowledge_base.id,
            name=report.knowledge_base.name,
            description=report.knowledge_base.description,
            is_default=report.knowledge_base.is_default,
            document_count=report.document_count,
            chunk_count=report.chunk_count,
            current_index_version=None
            if report.current is None
            else IndexVersionResponse.of(report.current, report.numbers[report.current.id]),
            reindex_needed=report.reindex_needed,
            reindex_reasons=list(report.reindex_reasons),
            building=None if report.building is None else BuildProgressResponse.of(report.building),
            groups=[KnowledgeBaseGroupResponse.of(line) for line in report.groups],
            search_blocked=search_blocked(report.knowledge_base),
            llm_export_allowed=report.knowledge_base.llm_export_allowed,
        )


class KnowledgeBaseListResponse(BaseModel):
    knowledge_bases: list[KnowledgeBaseResponse]
    installation: InstallationResponse


class KnowledgeBaseSettingsResponse(BaseModel):
    """지식베이스의 지금 설정. 다음 재색인이 새 버전에 적는 값이다."""

    model_config = ConfigDict(frozen=True)

    embedding_endpoint: str
    embedding_model: str
    embedding_dimensions: int
    reranker_endpoint: str | None
    reranker_model: str | None
    chunking: ChunkingResponse
    reranker_enabled: bool = Field(
        description="리랭커 사용. 설치에서 리랭커를 뺐다가 다시 넣어도 이 선택은 남는다"
    )
    min_score: float | None = Field(
        description="검색의 최소 점수 기본값. 비어 있으면 거르지 않는다(null)"
    )


class KnowledgeBaseDetailResponse(KnowledgeBaseResponse, DeletionImpactFields):
    settings: KnowledgeBaseSettingsResponse
    index_versions: list[IndexVersionResponse] = Field(
        description="물러난 버전까지 모든 색인 버전. 최근 순"
    )
    installation: InstallationResponse
    reader_token_count: int = Field(
        description=(
            "이 지식베이스를 범위에 적은, 회수되지 않은 읽기 토큰의 수. 범위를 적지 않은 토큰은"
            " 세지 않는다"
        )
    )

    @staticmethod
    def detail_of(
        detail: KnowledgeBaseDetail, installation: Installation, reader_token_count: int
    ) -> "KnowledgeBaseDetailResponse":
        base = KnowledgeBaseResponse.of(detail.report)
        knowledge_base = detail.report.knowledge_base
        return KnowledgeBaseDetailResponse(
            **base.model_dump(),
            **dict(DeletionImpactFields.of_impact(detail.deletion)),
            settings=KnowledgeBaseSettingsResponse(
                embedding_endpoint=knowledge_base.embedding_endpoint,
                embedding_model=knowledge_base.embedding_model,
                embedding_dimensions=knowledge_base.embedding_dimensions,
                reranker_endpoint=knowledge_base.reranker_endpoint,
                reranker_model=knowledge_base.reranker_model,
                chunking=ChunkingResponse(
                    strategy=knowledge_base.chunking.strategy,
                    max_tokens=knowledge_base.chunking.max_tokens,
                    overlap_tokens=knowledge_base.chunking.overlap_tokens,
                ),
                reranker_enabled=knowledge_base.reranker_enabled,
                min_score=knowledge_base.min_score,
            ),
            index_versions=[
                IndexVersionResponse.of(version, detail.report.numbers[version.id])
                for version in detail.versions
            ],
            installation=InstallationResponse.of(installation),
            reader_token_count=reader_token_count,
        )


class ReindexResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    index_version_id: UUID = Field(description="새로 만든 색인 버전(만드는 중이다)의 ID")
    jobs_enqueued: int = Field(
        description="새로 넣은 작업 수. 대기 작업이 이미 있던 문서는 그 작업이 맡아 세지 않는다"
    )

    @staticmethod
    def of(started: ReindexStarted) -> "ReindexResponse":
        return ReindexResponse(
            index_version_id=started.index_version_id, jobs_enqueued=started.jobs_enqueued
        )
