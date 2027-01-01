"""수집 API의 요청·응답 모델. 경로의 `v1`이 버전이다(원칙 VII, 명세 "수집 API").

칸을 더하는 것은 같은 버전이고 칸을 지우거나 뜻을 바꾸면 `v2`다. 다만 정식 릴리스에 아직 실리지
않은 칸은, 정식 릴리스에 실린 호출이 받던 결과를 바꾸지 않는 한 `v1` 그대로 지우거나 뜻을 바꾼다
(원칙 VII, ADR 0031). 요청은 multipart다. `IngestFields`가 글 칸이고, 경로는 파일 `file`을 더한
`Body_ingest_document` 하나로 받는다. 폼 전체를 한 모델로 받아야 모르는 칸을 거절할 수 있다.
"""

import math
from typing import Annotated, Final
from uuid import UUID

from fastapi import UploadFile
from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
    ValidationError,
    field_validator,
)

from rag_engine.domain.entities import IngestAction
from rag_engine.server.source_name import SourceName

_METADATA: Final = TypeAdapter(dict[str, JsonValue])
_NUL: Final = "\x00"


def _is_finite(value: JsonValue) -> bool:
    """pydantic의 JSON 파서는 `NaN`과 `Infinity`를 받지만 JSON이 아니고 jsonb 열도 거부한다."""
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_is_finite(item) for item in value)
    if isinstance(value, dict):
        return all(_is_finite(item) for item in value.values())
    return True


def _has_nul(value: JsonValue) -> bool:
    """PostgreSQL의 글 칸과 jsonb는 NUL 문자를 받지 않는다. 값과 객체의 키를 모두 본다."""
    if isinstance(value, str):
        return _NUL in value
    if isinstance(value, list):
        return any(_has_nul(item) for item in value)
    if isinstance(value, dict):
        return any(_NUL in key or _has_nul(item) for key, item in value.items())
    return False


def _reject_nul(value: str) -> str:
    if _NUL in value:
        raise ValueError("NUL 문자(\\u0000)를 담을 수 없다")
    return value


# 삭제 요청의 키(쿼리 매개변수). 키는 text 칸에 들어가므로 비어 있거나 NUL을 담으면 422다.
DocumentKey = Annotated[
    str,
    Field(min_length=1, description="지울 문서의 키. URL 인코딩한 쿼리 매개변수다"),
    AfterValidator(_reject_nul),
]


class IngestFields(BaseModel):
    """`POST /api/v1/ingest/documents`의 폼 칸(파일 제외)."""

    model_config = ConfigDict(frozen=True)

    key: str | None = Field(default=None, description="원천 안의 문서 키. 없으면 파일 이름이다")
    source: SourceName | None = Field(
        default=None,
        description="문서를 넣을 밀어 넣는 원천의 이름. 없으면 `default`다",
    )
    group: UUID | None = Field(default=None, description="그룹의 UUID. 없으면 기본 그룹이다")
    metadata: dict[str, JsonValue] = Field(
        default_factory=dict, description="문서의 메타데이터(JSON 객체 문자열로 받는다)"
    )
    updated_at: AwareDatetime | None = Field(
        default=None, description="문서의 갱신일(ISO 8601, 오프셋 포함). 없으면 수집 시각이다"
    )

    @field_validator("metadata", mode="before")
    @classmethod
    def _parse_metadata(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        try:
            return _METADATA.validate_json(value)
        except ValidationError as error:
            raise ValueError("metadata는 JSON 객체 문자열이어야 한다") from error

    @field_validator("metadata")
    @classmethod
    def _metadata_is_storable(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        if not _is_finite(value):
            raise ValueError("metadata는 NaN이나 무한대를 담을 수 없다")
        if _has_nul(value):
            raise ValueError("metadata는 NUL 문자(\\u0000)를 담을 수 없다")
        return value

    @field_validator("key")
    @classmethod
    def _text_has_no_nul(cls, value: str | None) -> str | None:
        if value is not None and _NUL in value:
            raise ValueError("NUL 문자(\\u0000)를 담을 수 없다")
        return value


# 이 이름은 계약 파일의 스키마 이름이 된다. 파일과 글 칸을 따로 받던 때에 FastAPI가 짓던 이름을
# 그대로 둔다(화면의 API 코드와 계약 파일로 코드를 만든 프로그램이 그 이름을 쓴다).
class Body_ingest_document(IngestFields):
    model_config = ConfigDict(extra="forbid")

    file: UploadFile = Field(description="문서 파일(PDF, DOCX, HWPX)")


class IngestResponse(BaseModel):
    """수집 응답. `job_id`는 작업이 없으면 null이다.

    작업이 없는 경우는 `unchanged`와, 보관 조각이 대상 버전을 모두 채운 `restored`와, 조각이 없는
    건너뜀 문서의 `restored`다. 다만 모두 채웠어도 옛 설정의 조각이 돌아왔거나 앞선 색인이 실패한
    문서면 작업이 있다.
    """

    model_config = ConfigDict(frozen=True)

    action: IngestAction = Field(description="수집이 문서에 한 일")
    document_id: UUID = Field(description="문서의 식별자(UUIDv7)")
    job_id: UUID | None = Field(description="넣은 작업의 식별자. 작업이 없으면 null")
