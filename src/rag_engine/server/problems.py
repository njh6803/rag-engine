"""에러 봉투. RFC 9457 Problem Details에 우리 `code`를 더한 모양이다(ADR 0015).

REST의 오류 응답(`application/problem+json`)과 MCP 도구 오류가 같은 `code`를 쓴다. 어느 오류든
`detail`에 질의나 문서 내용을 넣지 않는다(원칙 V).
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Final, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import ErrorDetails

from rag_engine.domain.errors import (
    PROBLEM_ERROR_CODES,
    TOOL_ERROR_CODES,
    ErrorCode,
    SearchUnavailableCause,
)
from rag_engine.domain.evaluation_csv import CsvColumn, CsvReason

PROBLEM_MEDIA_TYPE: Final = "application/problem+json"

# 코드마다 내는 HTTP 상태. 도구 오류의 `status`도 같은 표를 쓴다. `invalid_argument`는 도구 입력의
# 검증 실패라 REST의 `validation_error`와 같은 422다.
ERROR_STATUS: Final[Mapping[ErrorCode, int]] = {
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.TOKEN_EXPIRED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.INVALID_ARGUMENT: 422,
    ErrorCode.DOCUMENT_NOT_FOUND: 404,
    ErrorCode.KNOWLEDGE_BASE_NOT_FOUND: 404,
    ErrorCode.GROUP_NOT_FOUND: 404,
    ErrorCode.EVALUATION_SET_NOT_FOUND: 404,
    ErrorCode.EVALUATION_SET_NAME_TAKEN: 409,
    ErrorCode.EVALUATION_QUERY_NOT_FOUND: 404,
    ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND: 404,
    ErrorCode.EVALUATION_QUERY_CHANGED: 409,
    ErrorCode.TOO_MANY_EVIDENCE: 422,
    ErrorCode.TOO_MANY_QUERIES: 422,
    ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND: 422,
    ErrorCode.PASSAGE_NOT_IN_DOCUMENT: 422,
    ErrorCode.PAGE_NOT_IN_DOCUMENT: 422,
    ErrorCode.CSV_INVALID: 422,
    ErrorCode.CSV_NOT_DECODABLE: 422,
    ErrorCode.GROUP_NAME_TAKEN: 409,
    ErrorCode.GROUP_NOT_EMPTY: 409,
    ErrorCode.GROUP_PROTECTED: 409,
    ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN: 409,
    ErrorCode.MIN_SCORE_REQUIRES_RERANKER: 422,
    ErrorCode.RERANKER_NOT_INSTALLED: 422,
    ErrorCode.EVALUATION_RUN_NOT_FOUND: 404,
    ErrorCode.EVALUATION_SET_EMPTY: 409,
    ErrorCode.KNOWLEDGE_BASE_NOT_INDEXED: 409,
    ErrorCode.EVALUATION_IN_PROGRESS: 409,
    ErrorCode.EVALUATION_NOT_RUNNING: 409,
    ErrorCode.EVALUATION_NOT_COMPLETED: 409,
    ErrorCode.LLM_EXPORT_NOT_ALLOWED: 409,
    ErrorCode.JUDGE_NOT_CONFIGURED: 409,
    ErrorCode.JUDGMENT_IN_PROGRESS: 409,
    ErrorCode.JUDGMENT_NOT_RUNNING: 409,
    ErrorCode.KNOWLEDGE_BASE_PROTECTED: 409,
    ErrorCode.JOB_NOT_FOUND: 404,
    ErrorCode.TOKEN_NOT_FOUND: 404,
    ErrorCode.SOURCE_NOT_FOUND: 404,
    ErrorCode.UPLOAD_TOO_LARGE: 413,
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: 415,
    ErrorCode.REINDEX_IN_PROGRESS: 409,
    ErrorCode.SOURCE_ALREADY_EXISTS: 409,
    ErrorCode.WRONG_SOURCE_KIND: 409,
    ErrorCode.SOURCE_FOLDER_OVERLAP: 409,
    ErrorCode.SYNC_IN_PROGRESS: 409,
    ErrorCode.SYNC_RECORD_NOT_FOUND: 404,
    ErrorCode.SYNC_NOT_RUNNING: 409,
    ErrorCode.SOURCE_DELETED: 409,
    ErrorCode.SOURCE_PROTECTED: 409,
    ErrorCode.SOURCE_NOT_DELETED: 409,
    ErrorCode.SOURCE_CHANGE_IN_PROGRESS: 409,
    ErrorCode.SOURCE_RETENTION_EXPIRED: 409,
    ErrorCode.DOCUMENT_NOT_DELETED: 409,
    ErrorCode.DOCUMENT_NOT_RETRYABLE: 409,
    ErrorCode.FOLDER_NOT_FOUND: 404,
    ErrorCode.ORIGINAL_CHANGED: 409,
    ErrorCode.ORIGINAL_UNAVAILABLE: 409,
    ErrorCode.ACCOUNT_NOT_FOUND: 404,
    ErrorCode.ACCOUNT_ALREADY_EXISTS: 409,
    ErrorCode.ACCOUNT_PROTECTED: 409,
    ErrorCode.ACCOUNT_DISABLED: 409,
    ErrorCode.ACCOUNT_LOCKED: 409,
    ErrorCode.LINK_UNUSABLE: 404,
    ErrorCode.BACKUP_NOT_FOUND: 404,
    ErrorCode.BACKUP_IN_PROGRESS: 409,
    ErrorCode.BACKUP_SCHEDULE_NOT_FOUND: 404,
    ErrorCode.BACKUP_SCHEDULE_NAME_TAKEN: 409,
    ErrorCode.EVALUATION_SCHEDULE_NOT_FOUND: 404,
    ErrorCode.EVALUATION_SCHEDULE_EXISTS: 409,
    ErrorCode.DIAGNOSTIC_BUNDLE_NOT_FOUND: 404,
    ErrorCode.DIAGNOSTIC_BUNDLE_IN_PROGRESS: 409,
    ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE: 503,
    ErrorCode.DIAGNOSTIC_BUNDLE_WRITE_FAILED: 503,
    ErrorCode.SOURCE_UNREADABLE: 503,
    ErrorCode.SEARCH_UNAVAILABLE: 503,
    ErrorCode.INTERNAL_ERROR: 500,
}


# 코드마다 사람이 읽는 짧은 제목. REST 오류 응답과 도구 오류가 같은 표를 쓴다.
ERROR_TITLE: Final[Mapping[ErrorCode, str]] = {
    ErrorCode.UNAUTHENTICATED: "인증이 필요하다",
    ErrorCode.TOKEN_EXPIRED: "토큰이 만료되었다",
    ErrorCode.FORBIDDEN: "권한이 없다",
    ErrorCode.VALIDATION_ERROR: "입력이 올바르지 않다",
    ErrorCode.INVALID_ARGUMENT: "입력이 올바르지 않다",
    ErrorCode.DOCUMENT_NOT_FOUND: "문서를 찾을 수 없다",
    ErrorCode.KNOWLEDGE_BASE_NOT_FOUND: "지식베이스를 찾을 수 없다",
    ErrorCode.GROUP_NOT_FOUND: "그룹을 찾을 수 없다",
    ErrorCode.EVALUATION_SET_NOT_FOUND: "평가 세트를 찾을 수 없다",
    ErrorCode.EVALUATION_SET_NAME_TAKEN: "같은 이름의 평가 세트가 이미 있다",
    ErrorCode.EVALUATION_QUERY_NOT_FOUND: "평가 세트의 질의를 찾을 수 없다",
    ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND: "빠진 정답 후보를 찾을 수 없다",
    ErrorCode.EVALUATION_QUERY_CHANGED: "평가 세트의 질의를 찾지 못했거나 바뀌었다",
    ErrorCode.TOO_MANY_EVIDENCE: "질의의 기대 근거가 상한을 넘는다",
    ErrorCode.TOO_MANY_QUERIES: "평가 세트의 질의 수가 상한을 넘는다",
    ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND: "기대 근거의 문서를 찾을 수 없다",
    ErrorCode.PASSAGE_NOT_IN_DOCUMENT: "기대 근거의 글귀가 문서에 없다",
    ErrorCode.PAGE_NOT_IN_DOCUMENT: "기대 근거의 쪽이 문서에 없다",
    ErrorCode.CSV_INVALID: "CSV에 틀린 줄이 있다",
    ErrorCode.CSV_NOT_DECODABLE: "파일의 글자를 읽을 수 없다",
    ErrorCode.GROUP_NAME_TAKEN: "같은 이름의 그룹이 이미 있다",
    ErrorCode.GROUP_NOT_EMPTY: "문서나 원천이 남은 그룹이다",
    ErrorCode.GROUP_PROTECTED: "지울 수 없는 그룹이다",
    ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN: "같은 이름의 지식베이스가 이미 있다",
    ErrorCode.MIN_SCORE_REQUIRES_RERANKER: "최소 점수에는 리랭커가 필요하다",
    ErrorCode.RERANKER_NOT_INSTALLED: "설치에 리랭커 서버가 없다",
    ErrorCode.EVALUATION_RUN_NOT_FOUND: "평가 실행을 찾을 수 없다",
    ErrorCode.EVALUATION_SET_EMPTY: "평가 세트에 질의가 없다",
    ErrorCode.KNOWLEDGE_BASE_NOT_INDEXED: "지식베이스에 현재 색인 버전이 없다",
    ErrorCode.EVALUATION_IN_PROGRESS: "대기 중이거나 도는 평가가 있다",
    ErrorCode.EVALUATION_NOT_RUNNING: "대기 중이거나 도는 평가가 아니다",
    ErrorCode.EVALUATION_NOT_COMPLETED: "끝까지 돌지 않은 평가다",
    ErrorCode.LLM_EXPORT_NOT_ALLOWED: "지식베이스가 LLM으로 내보내기를 허용하지 않는다",
    ErrorCode.JUDGE_NOT_CONFIGURED: "판정기가 설정되어 있지 않다",
    ErrorCode.JUDGMENT_IN_PROGRESS: "대기 중이거나 도는 판정이 이미 있다",
    ErrorCode.JUDGMENT_NOT_RUNNING: "대기 중이거나 도는 판정이 아니다",
    ErrorCode.KNOWLEDGE_BASE_PROTECTED: "지울 수 없는 지식베이스다",
    ErrorCode.JOB_NOT_FOUND: "작업을 찾을 수 없다",
    ErrorCode.TOKEN_NOT_FOUND: "토큰을 찾을 수 없다",
    ErrorCode.SOURCE_NOT_FOUND: "원천을 찾을 수 없다",
    ErrorCode.UPLOAD_TOO_LARGE: "업로드가 너무 크다",
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: "지원하지 않는 형식이다",
    ErrorCode.REINDEX_IN_PROGRESS: "재색인이 이미 진행 중이다",
    ErrorCode.SOURCE_ALREADY_EXISTS: "같은 이름의 원천이 이미 있다",
    ErrorCode.WRONG_SOURCE_KIND: "원천의 갈래가 맞지 않는다",
    ErrorCode.SOURCE_FOLDER_OVERLAP: "다른 원천의 폴더와 겹친다",
    ErrorCode.SYNC_IN_PROGRESS: "같은 원천의 동기화가 이미 진행 중이다",
    ErrorCode.SYNC_RECORD_NOT_FOUND: "동기화 기록을 찾을 수 없다",
    ErrorCode.SYNC_NOT_RUNNING: "돌고 있는 동기화가 아니다",
    ErrorCode.SOURCE_DELETED: "지운 원천이다",
    ErrorCode.SOURCE_PROTECTED: "지울 수 없는 원천이다",
    ErrorCode.SOURCE_NOT_DELETED: "지워지지 않은 원천이다",
    ErrorCode.SOURCE_CHANGE_IN_PROGRESS: "원천의 앞선 삭제, 복구, 그룹 옮기기 작업이 끝나지 않았다",
    ErrorCode.SOURCE_RETENTION_EXPIRED: "보관 기간이 지나 복구할 수 없다",
    ErrorCode.DOCUMENT_NOT_DELETED: "지워지지 않은 문서다",
    ErrorCode.DOCUMENT_NOT_RETRYABLE: "다시 수집할 수 없는 문서다",
    ErrorCode.FOLDER_NOT_FOUND: "폴더를 찾을 수 없다",
    ErrorCode.ORIGINAL_CHANGED: "원천의 파일이 바뀌었다",
    ErrorCode.ORIGINAL_UNAVAILABLE: "원본을 낼 수 없는 문서다",
    ErrorCode.ACCOUNT_NOT_FOUND: "계정을 찾을 수 없다",
    ErrorCode.ACCOUNT_ALREADY_EXISTS: "같은 이름의 계정이 이미 있다",
    ErrorCode.ACCOUNT_PROTECTED: "시스템 관리자의 계정에는 할 수 없다",
    ErrorCode.ACCOUNT_DISABLED: "비활성 계정이다",
    ErrorCode.ACCOUNT_LOCKED: "계정이 잠겨 있다",
    ErrorCode.LINK_UNUSABLE: "쓸 수 없는 링크다",
    ErrorCode.BACKUP_NOT_FOUND: "백업을 찾을 수 없다",
    ErrorCode.BACKUP_IN_PROGRESS: "만드는 중인 백업이다",
    ErrorCode.BACKUP_SCHEDULE_NOT_FOUND: "백업 예약을 찾을 수 없다",
    ErrorCode.BACKUP_SCHEDULE_NAME_TAKEN: "같은 이름의 백업 예약이 이미 있다",
    ErrorCode.EVALUATION_SCHEDULE_NOT_FOUND: "평가 일정을 찾을 수 없다",
    ErrorCode.EVALUATION_SCHEDULE_EXISTS: "그 짝에 평가 일정이 이미 있다",
    ErrorCode.DIAGNOSTIC_BUNDLE_NOT_FOUND: "진단 묶음을 찾을 수 없다",
    ErrorCode.DIAGNOSTIC_BUNDLE_IN_PROGRESS: "이미 진단 묶음을 생성하는 중이다",
    ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE: "진단 묶음 폴더를 쓸 수 없다",
    ErrorCode.DIAGNOSTIC_BUNDLE_WRITE_FAILED: "진단 묶음을 쓰지 못했다",
    ErrorCode.SOURCE_UNREADABLE: "원천을 읽을 수 없다",
    ErrorCode.SEARCH_UNAVAILABLE: "검색을 쓸 수 없다",
    ErrorCode.INTERNAL_ERROR: "서버 내부 오류",
}


_EVIDENCE_REFUSAL_CODES: Final = frozenset(
    {
        ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND,
        ErrorCode.PASSAGE_NOT_IN_DOCUMENT,
        ErrorCode.PAGE_NOT_IN_DOCUMENT,
    }
)


class _ProblemBase(BaseModel):
    """오류 모델들이 함께 쓰는 칸. 어느 코드를 받는지는 모델마다 다르다."""

    model_config = ConfigDict(frozen=True)

    type: str = Field(default="about:blank", description="문제 유형. 지금은 늘 `about:blank`다.")
    title: str = Field(description="사람이 읽는 짧은 제목")
    status: int = Field(description="HTTP 상태 코드")
    code: ErrorCode = Field(description="기계가 읽는 오류 코드")
    request_id: UUID = Field(description="요청 ID(UUIDv7). 응답 헤더 `X-Request-Id`와 같다")
    detail: str | None = Field(default=None, description="자세한 설명(선택)")

    @model_validator(mode="after")
    def _status_matches_code(self) -> Self:
        expected = ERROR_STATUS[self.code]
        if self.status != expected:
            raise ValueError(f"`{self.code}`의 상태는 {expected}이다(받은 값 {self.status})")
        return self


class ProblemDetails(_ProblemBase):
    """REST 오류 응답의 본문. `detail`은 선택이고 질의나 문서 내용을 담지 않는다."""

    @field_validator("code")
    @classmethod
    def _code_is_listed(cls, code: ErrorCode) -> ErrorCode:
        if code not in PROBLEM_ERROR_CODES:
            raise ValueError(f"Problem Details의 코드가 아니다: {code}")
        return code


class SearchUnavailableProblem(_ProblemBase):
    """검색 시험의 503 `search_unavailable` 응답. 까닭을 가를 수 있으면 `cause`를 싣고, 그 밖의
    까닭(시간 제한, 데이터베이스에 닿지 못함, 색인 버전이 바뀌는 중, 리랭커의 실패, 리랭커가 없는데
    최소 점수가 있음, 그 밖의 임베딩 실패)이면 칸이 없다(qdrant-search 명세 "관리 API")."""

    cause: SearchUnavailableCause | None = Field(
        default=None,
        description=(
            "검색하지 못한 까닭. `qdrant_unreachable`(Qdrant에 닿지 못함),"
            " `qdrant_refused`(Qdrant가 거절함), `search_copy_filling`(검색 사본을 채우는 중),"
            " `embedding_model_changed`(임베딩 모델이 바뀜). 그 밖의 까닭이면 칸이 없다"
        ),
    )

    @field_validator("code")
    @classmethod
    def _code_is_search_unavailable(cls, code: ErrorCode) -> ErrorCode:
        if code is not ErrorCode.SEARCH_UNAVAILABLE:
            raise ValueError("이 응답의 코드는 search_unavailable 하나다")
        return code


class GroupNotEmptyProblem(_ProblemBase):
    """409 `group_not_empty` 응답. 삭제하려던 그룹에 남은 것의 수 넷과 보관 기간이 가장 늦게 끝나는
    때를 싣는다(group-kb 명세 "관리 API")."""

    document_count: int = Field(description="지워지지 않은 문서의 수")
    deleted_document_count: int = Field(
        description="임시 삭제했고 아직 완전히 지우지 않은 문서의 수"
    )
    source_count: int = Field(description="지워지지 않은 가져오는 원천의 수")
    deleted_source_count: int = Field(description="지운 뒤 보관 중인 가져오는 원천의 수")
    retention_ends_at: datetime | None = Field(
        description="그 문서와 원천 가운데 보관 기간이 가장 늦게 끝나는 때. 없으면 null"
    )

    @field_validator("code")
    @classmethod
    def _code_is_group_not_empty(cls, code: ErrorCode) -> ErrorCode:
        if code is not ErrorCode.GROUP_NOT_EMPTY:
            raise ValueError("이 응답의 코드는 group_not_empty 하나다")
        return code


class TooManyQueriesProblem(_ProblemBase):
    """422 `too_many_queries` 응답. 추가를 거절한 평가 세트의 질의 수 상한과, 추가했다면 상한을
    넘었을 수를 싣는다(eval-screen 명세 "관리 API")."""

    max_queries: int = Field(description="평가 세트 하나의 질의 수 상한")
    excess: int = Field(description="추가했다면 상한을 넘었을 질의의 수")

    @field_validator("code")
    @classmethod
    def _code_is_too_many_queries(cls, code: ErrorCode) -> ErrorCode:
        if code is not ErrorCode.TOO_MANY_QUERIES:
            raise ValueError("이 응답의 코드는 too_many_queries 하나다")
        return code


class EvaluationInProgressProblem(_ProblemBase):
    """409 `evaluation_in_progress` 응답. 삭제를 막는 평가 실행의 UUID를 싣는다(eval-screen 명세
    "일이 겹칠 때")."""

    run_ids: list[UUID] = Field(description="대기 중이거나 도는 평가 실행의 UUID")

    @field_validator("code")
    @classmethod
    def _code_is_evaluation_in_progress(cls, code: ErrorCode) -> ErrorCode:
        if code is not ErrorCode.EVALUATION_IN_PROGRESS:
            raise ValueError("이 응답의 코드는 evaluation_in_progress 하나다")
        return code


class EvidenceRefusedProblem(_ProblemBase):
    """422 `evidence_document_not_found`, `passage_not_in_document`, `page_not_in_document` 응답.
    저장을 거절하게 한 기대 근거가 어느 것인지 싣는다(eval-screen 명세 "평가 세트")."""

    evidence_index: int = Field(
        description="저장을 거절하게 한 기대 근거의 자리. 요청에 적은 목록에서 0부터 센다. "
        "새로 적은 기대 근거 가운데 지금 문서와 맞지 않는 첫째다"
    )

    @field_validator("code")
    @classmethod
    def _code_is_evidence_refusal(cls, code: ErrorCode) -> ErrorCode:
        if code not in _EVIDENCE_REFUSAL_CODES:
            raise ValueError(f"기대 근거를 거절하는 코드가 아니다: {code}")
        return code


class CsvLineProblem(BaseModel):
    """CSV의 틀린 곳 하나. 질의와 글귀 칸의 값은 싣지 않는다. 다만 머리 줄이 없는 파일은 첫 줄의
    글이 모르는 이름으로 실린다."""

    model_config = ConfigDict(frozen=True)

    line: int = Field(description="파일의 줄 번호(1부터). 여러 줄에 걸친 기록은 시작한 줄이다")
    column: CsvColumn | None = Field(
        description="틀린 칸. 줄 전체이거나 머리 줄의 모르는 이름이면 null"
    )
    reason: CsvReason = Field(description="까닭. 뒤에 늘 수 있다")
    value: str | None = Field(
        description="문체, 쪽, 머리 줄의 모르는 이름의 값(50자까지). 그 밖에는 null"
    )
    cells: int | None = Field(description="칸 수가 다른 줄의 칸 수. 그 밖에는 null")


class CsvInvalidProblem(_ProblemBase):
    """422 `csv_invalid` 응답. 올린 CSV의 틀린 곳을 싣는다(eval-screen 명세 "CSV")."""

    line_errors: list[CsvLineProblem] = Field(description="틀린 곳. 파일의 차례대로 처음 100곳까지")
    error_count: int = Field(description="틀린 곳의 수")
    bad_line_count: int = Field(description="틀린 곳이 있는 줄의 수")

    @field_validator("code")
    @classmethod
    def _code_is_csv_invalid(cls, code: ErrorCode) -> ErrorCode:
        if code is not ErrorCode.CSV_INVALID:
            raise ValueError("이 응답의 코드는 csv_invalid 하나다")
        return code


class ValidationIssue(BaseModel):
    """입력 검증 오류 하나. 입력 값(`input`)과 `ctx`는 싣지 않는다."""

    model_config = ConfigDict(frozen=True)

    loc: list[str | int] = Field(description="오류가 난 입력의 위치")
    type: str = Field(description="오류 유형")
    msg: str = Field(description="오류 메시지")


_UNION_TAG_ISSUES: Final = frozenset({"union_tag_not_found", "union_tag_invalid"})
_UUID_ISSUE_MESSAGE: Final = "Input should be a valid UUID"


def validation_issue_of(issue: ErrorDetails) -> ValidationIssue:
    """pydantic의 검증 오류 하나를 응답의 오류 하나로 옮긴다. 판별 유니온의 갈래 칸이 없거나
    틀린 오류는 위치가 `body`에서 끝난다. 그래서 위치 끝에 칸 이름을 더한다. 칸이 틀린 오류
    (`union_tag_invalid`)는 글이 클라이언트가 보낸 갈래 값을 되울리므로 그 값 대신 받을 수 있는
    값을 싣는다. 칸이 없는 오류(`union_tag_not_found`)의 글에는 보낸 값이 없어 그대로 둔다.
    UUID가 아닌 입력(`uuid_parsing`)의 글도 `found `m` at 0`처럼 보낸 글자와 길이를 되울리므로
    고정 문구로 바꾼다(원칙 V)."""
    location = list(issue["loc"])
    message = issue["msg"]
    context = issue.get("ctx")
    if issue["type"] == "uuid_parsing":
        message = _UUID_ISSUE_MESSAGE
    if issue["type"] in _UNION_TAG_ISSUES and context is not None:
        # pydantic은 칸 이름과 받을 수 있는 값을 따옴표로 감싸 싣는다(`'kind'`, `'push', 'pull'`).
        location.append(str(context.get("discriminator", "")).strip("'"))
        if issue["type"] == "union_tag_invalid":
            expected = context.get("expected_tags", "")
            message = f"Input tag does not match any of the expected tags: {expected}"
    return ValidationIssue(loc=location, type=issue["type"], msg=message)


class ValidationProblem(_ProblemBase):
    """422 응답. `code`는 `validation_error`이고 `errors`가 더 붙는다."""

    errors: list[ValidationIssue] = Field(description="검증 오류 목록")

    @field_validator("code")
    @classmethod
    def _code_is_validation_error(cls, code: ErrorCode) -> ErrorCode:
        if code is not ErrorCode.VALIDATION_ERROR:
            raise ValueError("검증 오류의 코드는 validation_error 하나다")
        return code


class ToolError(_ProblemBase):
    """MCP 도구 오류. `isError`가 참인 결과의 글 내용 하나에 이 모양의 JSON 문자열이 든다.

    인증 실패는 도구에 닿기 전에 미들웨어가 401로 낸다(Problem Details).
    """

    @field_validator("code")
    @classmethod
    def _code_is_tool_code(cls, code: ErrorCode) -> ErrorCode:
        if code not in TOOL_ERROR_CODES:
            raise ValueError(f"도구 오류의 코드가 아니다: {code}")
        return code
