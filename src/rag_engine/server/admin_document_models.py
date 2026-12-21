"""문서 화면이 읽는 조각 목록과 파싱 결과의 응답 모델(명세 "화면이 쓰는 조회", 스토리 37).

경로의 `v1`이 버전이다(원칙 VII). 두 응답의 글은 문서의 내용이다. 화면은 이 글을 글자로만 그린다.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.admin_document_views import ChunkPage, ContentPage
from rag_engine.domain.entities import Block, BlockKind, ChunkListing, ChunkLocation


class ChunkLocationResponse(BaseModel):
    """조각의 근거 위치. 조각이 덮는 블록들에서 만든다."""

    model_config = ConfigDict(frozen=True)

    page: int | None = Field(description="첫 블록의 쪽 번호(1부터). 쪽이 없는 형식은 null")
    section: list[str] = Field(
        description="절 경로의 제목 글을 바깥에서 안쪽 순으로. 절이 없으면 빈 목록"
    )
    block_kind: BlockKind = Field(description="첫 블록의 종류")
    block_range: tuple[int, int] = Field(
        description="덮은 블록 순번의 처음과 끝(0부터, 양 끝 포함)."
        " 파싱 결과의 `ordinal`과 같은 순번이다"
    )

    @staticmethod
    def of(location: ChunkLocation) -> "ChunkLocationResponse":
        return ChunkLocationResponse(
            page=location.page,
            section=list(location.section),
            block_kind=location.block_kind,
            block_range=location.block_range,
        )


class ChunkResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    ordinal: int = Field(description="그 버전 안의 조각 차례(0부터). `after`가 이 값을 받는다")
    text: str
    token_count: int
    location: ChunkLocationResponse

    @staticmethod
    def of(chunk: ChunkListing) -> "ChunkResponse":
        return ChunkResponse(
            id=chunk.id,
            ordinal=chunk.ordinal,
            text=chunk.text,
            token_count=chunk.token_count,
            location=ChunkLocationResponse.of(chunk.location),
        )


class ChunkListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    knowledge_base: str | None = Field(
        description="조각을 읽은 지식베이스 이름."
        " 그 문서의 그룹이 어느 지식베이스에도 들지 않았으면 null"
    )
    index_version: int | None = Field(
        description="읽은 버전의 번호(그 지식베이스에서 만든 차례, 1부터). 현재 버전이 있으면"
        " 그 버전이고 없으면 만드는 중인 버전이다. 살아 있는 버전이 없으면 null"
    )
    chunks: list[ChunkResponse] = Field(
        description="`ordinal` 순이다. 임시 삭제한 문서와 아직 색인하지 않은 문서는 빈 목록이다"
    )
    total: int = Field(
        description="그 버전에 든 그 문서의 조각 수. `limit`과 `after`는 보지 않는다"
    )

    @staticmethod
    def of(page: ChunkPage) -> "ChunkListResponse":
        return ChunkListResponse(
            knowledge_base=page.knowledge_base,
            index_version=page.index_version,
            chunks=[ChunkResponse.of(chunk) for chunk in page.chunks],
            total=page.total,
        )


class BlockResponse(BaseModel):
    """파서가 낸 블록 하나. 표 블록의 글은 행마다 한 줄이고 칸은 ` | `로 잇는다."""

    model_config = ConfigDict(frozen=True)

    ordinal: int = Field(description="문서 안의 순번(0부터). 조각의 `block_range`가 가리킨다")
    kind: BlockKind
    text: str
    level: int | None = Field(description="제목 블록의 수준(1부터). 그 밖의 블록은 null")
    page: int | None = Field(description="쪽 번호(1부터). 쪽이 없는 형식은 null")

    @staticmethod
    def of(block: Block) -> "BlockResponse":
        return BlockResponse(
            ordinal=block.ordinal,
            kind=block.kind,
            text=block.text,
            level=block.level,
            page=block.page,
        )


class ContentResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    blocks: list[BlockResponse] = Field(
        description="`ordinal` 순이다. 아직 파싱하지 않은 문서는 빈 목록이다"
    )
    total: int = Field(description="문서의 블록 전체 수. `start`와 `limit`은 보지 않는다")

    @staticmethod
    def of(page: ContentPage) -> "ContentResponse":
        return ContentResponse(
            blocks=[BlockResponse.of(block) for block in page.blocks], total=page.total
        )
