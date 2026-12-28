"""오류 응답을 짓는다. 본문은 Problem Details(`application/problem+json`)이고 요청 ID를 싣는다
(ADR 0015). 미들웨어(FastAPI 앱 바깥)와 예외 처리기가 같은 길을 쓴다."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from starlette.responses import JSONResponse

from rag_engine.domain.errors import (
    ErrorCode,
    EvaluationInProgressError,
    EvidenceRefusedError,
    GroupNotEmptyError,
    TooManyQueriesError,
)
from rag_engine.server.problems import (
    ERROR_STATUS,
    ERROR_TITLE,
    PROBLEM_MEDIA_TYPE,
    EvaluationInProgressProblem,
    EvidenceRefusedProblem,
    GroupNotEmptyProblem,
    ProblemDetails,
    TooManyQueriesProblem,
    ValidationIssue,
    ValidationProblem,
)


def problem_response(
    code: ErrorCode,
    request_id: UUID,
    *,
    detail: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    problem = ProblemDetails(
        title=ERROR_TITLE[code],
        status=ERROR_STATUS[code],
        code=code,
        request_id=request_id,
        detail=detail,
    )
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=problem.status,
        headers=headers,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def group_not_empty_response(error: GroupNotEmptyError, request_id: UUID) -> JSONResponse:
    """409 `group_not_empty` 응답. 남은 것의 수 넷과 보관 기간이 끝나는 때를 본문에 싣는다."""
    code = ErrorCode.GROUP_NOT_EMPTY
    problem = GroupNotEmptyProblem(
        title=ERROR_TITLE[code],
        status=ERROR_STATUS[code],
        code=code,
        request_id=request_id,
        detail=str(error),
        document_count=error.document_count,
        deleted_document_count=error.deleted_document_count,
        source_count=error.source_count,
        deleted_source_count=error.deleted_source_count,
        retention_ends_at=error.retention_ends_at,
    )
    return JSONResponse(
        problem.model_dump(mode="json"),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def too_many_queries_response(error: TooManyQueriesError, request_id: UUID) -> JSONResponse:
    """422 `too_many_queries` 응답. 상한과 넘은 수를 본문에 싣는다."""
    code = ErrorCode.TOO_MANY_QUERIES
    problem = TooManyQueriesProblem(
        title=ERROR_TITLE[code],
        status=ERROR_STATUS[code],
        code=code,
        request_id=request_id,
        detail=str(error),
        max_queries=error.max_queries,
        excess=error.excess,
    )
    return JSONResponse(
        problem.model_dump(mode="json"),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def evidence_refused_response(error: EvidenceRefusedError, request_id: UUID) -> JSONResponse:
    """맞지 않는 기대 근거의 422 응답. 어느 기대 근거인지를 본문에 싣는다."""
    problem = EvidenceRefusedProblem(
        title=ERROR_TITLE[error.code],
        status=ERROR_STATUS[error.code],
        code=error.code,
        request_id=request_id,
        detail=str(error),
        evidence_index=error.evidence_index,
    )
    return JSONResponse(
        problem.model_dump(mode="json"),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def evaluation_in_progress_response(
    error: EvaluationInProgressError, request_id: UUID
) -> JSONResponse:
    """409 `evaluation_in_progress` 응답. 삭제를 막는 평가 실행의 UUID를 본문에 싣는다."""
    code = ErrorCode.EVALUATION_IN_PROGRESS
    problem = EvaluationInProgressProblem(
        title=ERROR_TITLE[code],
        status=ERROR_STATUS[code],
        code=code,
        request_id=request_id,
        detail=str(error),
        run_ids=list(error.run_ids),
    )
    return JSONResponse(
        problem.model_dump(mode="json"),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def validation_response(request_id: UUID, issues: Sequence[ValidationIssue]) -> JSONResponse:
    problem = ValidationProblem(
        title=ERROR_TITLE[ErrorCode.VALIDATION_ERROR],
        status=ERROR_STATUS[ErrorCode.VALIDATION_ERROR],
        code=ErrorCode.VALIDATION_ERROR,
        request_id=request_id,
        errors=list(issues),
    )
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
    )
