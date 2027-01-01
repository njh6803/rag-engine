"""평가 세트의 관리 API(eval-screen 명세 "관리 API"). 관리자, 시스템 관리자, 관리 토큰이 부른다
(`operate`). 경로의 `v1`이 버전이다(원칙 VII). 평가는 MCP로 열지 않는다.

`GET /evaluation-sets`는 최근에 만든 세트부터 내고 `limit`과 `after`로 이어 읽으며 세트의 전체 수를
함께 낸다. 세트마다 질의의 수, 기대 근거가 지금 문서와 맞지 않는 질의의 수, 평가를 돌린
지식베이스를 싣는다. `GET /evaluation-sets/{set_id}`는 확인할 질의의 수를 까닭마다 나누고, 쓰인
꼬리표와 세트의 문서가 지식베이스마다 몇 건 들어 있는지를 더한다.
`POST /evaluation-sets`는 질의가 없는 세트를 만들고 201, `PATCH /evaluation-sets/{set_id}`는 이름과
설명 가운데 보낸 것만 고치고("수정한 때"는 그대로다), `DELETE …`는 세트를 삭제하고 204다. 세트에
딸린 질의와 기대 근거, 평가 실행과 평가 일정도 함께 삭제된다. 대기 중이거나 도는 평가가 있으면
409 `evaluation_in_progress`이고, `GET /evaluation-sets/{set_id}`는 삭제 확인 창이 쓰는 칸을 함께
낸다.

CSV 셋(명세 "CSV"). `POST /evaluation-sets/imports`는 CSV의 질의를 담은 새 세트를 만들고 201,
`POST /evaluation-sets/{set_id}/imports`는 `mode`가 `replace`면 지금 질의를 모두 삭제하고 파일의
질의를 넣고 `append`면 뒤에 더한다. 둘 다 `multipart/form-data`이고 파일은 10MiB까지다(넘으면 413
`upload_too_large`). `GET /evaluation-sets/{set_id}/export`는 같은 모양의 CSV를 `text/csv`로 낸다.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Form, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_csv import (
    CsvImport,
    ImportMode,
    export_evaluation_set,
    import_evaluation_queries,
    import_evaluation_set,
)
from rag_engine.app.evaluation_sets import (
    EvaluationSetReport,
    EvaluationSetSummary,
    EvidenceAttention,
    KnowledgeBaseCoverage,
    create_evaluation_set,
    delete_evaluation_set,
    get_evaluation_set,
    list_evaluation_sets,
    update_evaluation_set,
)
from rag_engine.app.ingest import ensure_within_upload_limit
from rag_engine.domain.evaluation_csv import CSV_MAX_BYTES
from rag_engine.domain.evaluation_sets import EvaluationSet
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.domain.ports import QueryStyleEstimator, UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, After, Limit
from rag_engine.server.admin_evaluation_deletion_models import DeletionImpactFields
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.original_headers import content_disposition
from rag_engine.server.problems import (
    CsvInvalidProblem,
    EvaluationInProgressProblem,
    ProblemDetails,
    TooManyQueriesProblem,
    ValidationProblem,
)

_NAME_DESCRIPTION = (
    "평가 세트의 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 이상 "
    "100자 이하이고 줄 바꿈이나 탭 같은 제어 문자를 담지 않는다. 같은 이름의 세트가 "
    "있으면 409다. 대소문자는 가린다"
)
_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트가 없다(`evaluation_set_not_found`)",
    }
}
_IN_PROGRESS: dict[int | str, dict[str, object]] = {
    409: {
        "model": EvaluationInProgressProblem,
        "description": "대기 중이거나 도는 평가가 있다(`evaluation_in_progress`)",
    }
}
_NAME_TAKEN: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "같은 이름의 평가 세트가 이미 있다(`evaluation_set_name_taken`)",
    }
}
_UPLOAD_PROBLEMS: dict[int | str, dict[str, object]] = {
    413: {
        "model": ProblemDetails,
        "description": "파일이 10MiB를 넘는다(`upload_too_large`)",
    },
    422: {
        "model": CsvInvalidProblem | TooManyQueriesProblem | ValidationProblem | ProblemDetails,
        "description": "틀린 줄이 있거나(`csv_invalid`, 본문은 `CsvInvalidProblem`) 글자를 읽지 "
        "못했거나(`csv_not_decodable`) 저장하면 질의 수의 상한을 넘거나(`too_many_queries`) "
        "입력이 틀렸다(`validation_error`). 어느 때든 아무것도 저장하지 않는다",
    },
}
_FILE_DESCRIPTION = "평가 세트의 CSV. UTF-8이나 CP949이고 10MiB까지다"
_CSV_MEDIA_TYPE = "text/csv; charset=utf-8"


class CreateEvaluationSetRequest(BaseModel):
    """평가 세트 생성의 본문."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(description=_NAME_DESCRIPTION)]
    description: Annotated[str, Field(description="세트의 설명. 500자 이하이고 비어도 된다")] = ""


# 아래 두 폼 모델의 이름은 계약 파일의 스키마 이름이 된다. 파일과 글 칸을 따로 받던 때에 FastAPI가
# 짓던 이름을 그대로 둔다(화면의 API 코드와 계약 파일로 코드를 만든 프로그램이 그 이름을 쓴다).
class Body_import_evaluation_set(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: UploadFile = Field(description=_FILE_DESCRIPTION)
    name: str = Field(description=_NAME_DESCRIPTION)
    description: str = Field(default="", description="세트의 설명. 500자 이하이고 비어도 된다")


class Body_import_evaluation_queries(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: UploadFile = Field(description=_FILE_DESCRIPTION)
    mode: ImportMode = Field(
        description="`replace`면 지금 질의를 모두 삭제하고 파일의 질의를 넣는다. "
        "`append`면 뒤에 더하고 같은 질의가 있어도 합치지 않는다"
    )


class UpdateEvaluationSetRequest(BaseModel):
    """평가 세트 수정의 본문. 보낸 칸만 고친다."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str | None,
        Field(description="새 이름. 규칙은 생성과 같다. 적지 않으면 그대로 둔다"),
    ] = None
    description: Annotated[
        str | None,
        Field(description="새 설명. 빈 글자는 설명을 비운다. 적지 않으면 그대로 둔다"),
    ] = None


class EvaluationSetResponse(BaseModel):
    """평가 세트 하나."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(description="평가 세트의 이름")
    description: str = Field(description="평가 세트의 설명")
    modified_at: datetime = Field(
        description="질의나 기대 근거가 마지막으로 바뀐 때(UTC). 이름과 설명의 수정은 세지 않는다"
    )
    created_at: datetime = Field(description="만든 때(UTC)")

    @staticmethod
    def of(evaluation_set: EvaluationSet) -> "EvaluationSetResponse":
        return EvaluationSetResponse(
            id=evaluation_set.id,
            name=evaluation_set.name,
            description=evaluation_set.description,
            modified_at=evaluation_set.modified_at,
            created_at=evaluation_set.created_at,
        )


class EvaluatedKnowledgeBaseResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(description="지식베이스의 이름")


class EvaluationSetSummaryResponse(EvaluationSetResponse):
    """평가 세트 목록의 한 줄."""

    query_count: int = Field(description="세트의 질의 수")
    evaluated_knowledge_bases: list[EvaluatedKnowledgeBaseResponse] = Field(
        description="이 세트의 평가가 대기 중이거나 한 번이라도 돌기 시작한 지식베이스. "
        "이름순이고, 그런 지식베이스가 없으면 비어 있다"
    )
    needs_check_count: int = Field(
        description="기대 근거가 지금 문서와 맞지 않아 확인이 필요한 질의의 수"
    )

    @staticmethod
    def of_summary(summary: EvaluationSetSummary) -> "EvaluationSetSummaryResponse":
        return EvaluationSetSummaryResponse(
            **EvaluationSetResponse.of(summary.evaluation_set).model_dump(),
            query_count=summary.query_count,
            needs_check_count=summary.needs_check_count,
            evaluated_knowledge_bases=[
                EvaluatedKnowledgeBaseResponse(id=line.id, name=line.name)
                for line in summary.evaluated_knowledge_bases
            ],
        )


class EvaluationSetListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    total: int = Field(description="쪽과 무관한 평가 세트의 전체 수")
    evaluation_sets: list[EvaluationSetSummaryResponse]


class NeedsCheckProblem(BaseModel):
    """확인이 필요한 까닭 하나."""

    model_config = ConfigDict(frozen=True)

    problem: EvidenceProblem = Field(
        description="기대 근거가 지금 문서와 맞지 않는 까닭. 뒤에 늘 수 있다"
    )
    query_count: int = Field(description="이 까닭의 기대 근거가 하나라도 있는 질의의 수")


class NeedsCheckKnowledgeBase(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(description="지식베이스의 이름")


class NeedsCheckResponse(BaseModel):
    """기대 근거가 지금 문서와 맞지 않는 질의."""

    model_config = ConfigDict(frozen=True)

    query_count: int = Field(description="확인이 필요한 질의의 수")
    problems: list[NeedsCheckProblem] = Field(
        description="까닭마다의 수. 없는 까닭은 싣지 않는다. 한 질의에 까닭이 여럿일 수 있어 "
        "더한 값이 `query_count`보다 클 수 있다"
    )
    knowledge_base: NeedsCheckKnowledgeBase | None = Field(
        description="`document_not_in_knowledge_base`를 가릴 때 댄 지식베이스. 이 세트로 가장 "
        "최근에 평가를 시작한 것이고, 평가를 돌린 적이 없으면 null이며 그 까닭을 세지 않는다"
    )

    @staticmethod
    def of(attention: EvidenceAttention) -> "NeedsCheckResponse":
        target = attention.target
        return NeedsCheckResponse(
            query_count=attention.query_count,
            problems=[
                NeedsCheckProblem(problem=problem, query_count=count)
                for problem, count in attention.counts.items()
            ],
            knowledge_base=(
                None if target is None else NeedsCheckKnowledgeBase(id=target.id, name=target.name)
            ),
        )


class KnowledgeBaseCoverageResponse(BaseModel):
    """지식베이스 하나에 세트의 문서가 몇 건 들어 있는지."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(description="지식베이스의 이름")
    current_version_number: int | None = Field(
        description="현재 색인 버전의 번호. 현재 버전이 없으면 null"
    )
    reranker_enabled: bool = Field(description="이 지식베이스가 리랭커를 쓰는지")
    reindexing: bool = Field(description="재색인 중인지")
    document_count: int = Field(
        description="세트의 문서 가운데 지금 있고 삭제되지 않았으며 이 지식베이스에 드는 문서의 수"
    )

    @staticmethod
    def of(line: KnowledgeBaseCoverage) -> "KnowledgeBaseCoverageResponse":
        return KnowledgeBaseCoverageResponse(
            id=line.id,
            name=line.name,
            current_version_number=line.current_version_number,
            reranker_enabled=line.reranker_enabled,
            reindexing=line.reindexing,
            document_count=line.document_count,
        )


class EvaluationSetDetailResponse(EvaluationSetResponse, DeletionImpactFields):
    """평가 세트 하나와, 그 기대 근거를 지금 문서에 대어 본 결과."""

    query_count: int = Field(description="세트의 질의 수")
    tags: list[str] = Field(description="세트의 질의에 붙은 꼬리표. 한 번씩, 글자 순")
    document_count: int = Field(
        description="기대 근거가 가리키는 서로 다른 문서의 수. 없거나 삭제된 문서도 센다"
    )
    needs_check: NeedsCheckResponse
    knowledge_bases: list[KnowledgeBaseCoverageResponse] = Field(
        description="설치의 모든 지식베이스"
    )

    @staticmethod
    def of_report(report: EvaluationSetReport) -> "EvaluationSetDetailResponse":
        return EvaluationSetDetailResponse(
            **EvaluationSetResponse.of(report.evaluation_set).model_dump(),
            query_count=report.query_count,
            tags=list(report.tags),
            **dict(DeletionImpactFields.of_impact(report.deletion)),
            document_count=report.document_count,
            needs_check=NeedsCheckResponse.of(report.attention),
            knowledge_bases=[
                KnowledgeBaseCoverageResponse.of(line) for line in report.knowledge_bases
            ],
        )


class EvaluationSetImportResponse(BaseModel):
    """CSV를 올린 결과. 수는 모두 올린 파일의 것이다."""

    model_config = ConfigDict(frozen=True)

    evaluation_set: EvaluationSetResponse
    received_line_count: int = Field(description="머리 줄과 빈 줄을 뺀 줄의 수")
    query_count: int = Field(description="저장한 질의의 수")
    evidence_count: int = Field(description="저장한 기대 근거의 수")
    document_only_evidence_count: int = Field(description="그 가운데 문서만 적은 것의 수")
    estimated_style_count: int = Field(description="문체를 비워 서버가 추정한 질의의 수")
    needs_check: NeedsCheckResponse

    @staticmethod
    def of(imported: CsvImport) -> "EvaluationSetImportResponse":
        return EvaluationSetImportResponse(
            evaluation_set=EvaluationSetResponse.of(imported.evaluation_set),
            received_line_count=imported.received_line_count,
            query_count=imported.query_count,
            evidence_count=imported.evidence_count,
            document_only_evidence_count=imported.document_only_evidence_count,
            estimated_style_count=imported.estimated_style_count,
            needs_check=NeedsCheckResponse.of(imported.attention),
        )


async def _read_upload(file: UploadFile) -> bytes:
    if file.size is not None:
        ensure_within_upload_limit(file.size, CSV_MAX_BYTES)
    return await file.read()


def build_admin_evaluation_set_router(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    clock: Callable[[], datetime],
    *,
    max_queries: int,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/evaluation-sets", operation_id="list_evaluation_sets")
    async def evaluation_sets(
        limit: Limit = DEFAULT_LIMIT, after: After = None
    ) -> EvaluationSetListResponse:
        found = await list_evaluation_sets(unit_of_work, limit, after)
        return EvaluationSetListResponse(
            total=found.total,
            evaluation_sets=[
                EvaluationSetSummaryResponse.of_summary(item) for item in found.summaries
            ],
        )

    @router.post(
        "/evaluation-sets",
        status_code=201,
        responses=_NAME_TAKEN,
        operation_id="create_evaluation_set",
    )
    async def create(body: CreateEvaluationSetRequest) -> EvaluationSetResponse:
        created = await create_evaluation_set(unit_of_work, body.name, body.description, clock())
        return EvaluationSetResponse.of(created)

    @router.get(
        "/evaluation-sets/{set_id}", responses=_NOT_FOUND, operation_id="get_evaluation_set"
    )
    async def evaluation_set(set_id: UUID) -> EvaluationSetDetailResponse:
        return EvaluationSetDetailResponse.of_report(await get_evaluation_set(unit_of_work, set_id))

    @router.patch(
        "/evaluation-sets/{set_id}",
        responses={**_NOT_FOUND, **_NAME_TAKEN},
        operation_id="update_evaluation_set",
    )
    async def update(set_id: UUID, body: UpdateEvaluationSetRequest) -> EvaluationSetResponse:
        changed = await update_evaluation_set(
            unit_of_work, set_id, name=body.name, description=body.description
        )
        return EvaluationSetResponse.of(changed)

    @router.delete(
        "/evaluation-sets/{set_id}",
        status_code=204,
        responses={**_NOT_FOUND, **_IN_PROGRESS},
        operation_id="delete_evaluation_set",
    )
    async def delete(set_id: UUID) -> Response:
        await delete_evaluation_set(unit_of_work, set_id)
        return Response(status_code=204)

    @router.post(
        "/evaluation-sets/imports",
        status_code=201,
        responses={**_NAME_TAKEN, **_UPLOAD_PROBLEMS},
        operation_id="import_evaluation_set",
    )
    async def import_set(
        form: Annotated[Body_import_evaluation_set, Form(media_type="multipart/form-data")],
    ) -> EvaluationSetImportResponse:
        imported = await import_evaluation_set(
            unit_of_work,
            estimate_style,
            name=form.name,
            description=form.description,
            data=await _read_upload(form.file),
            max_queries=max_queries,
            now=clock(),
        )
        return EvaluationSetImportResponse.of(imported)

    @router.post(
        "/evaluation-sets/{set_id}/imports",
        responses={**_NOT_FOUND, **_UPLOAD_PROBLEMS},
        operation_id="import_evaluation_queries",
    )
    async def import_queries(
        set_id: UUID,
        form: Annotated[Body_import_evaluation_queries, Form(media_type="multipart/form-data")],
    ) -> EvaluationSetImportResponse:
        imported = await import_evaluation_queries(
            unit_of_work,
            estimate_style,
            set_id,
            mode=form.mode,
            data=await _read_upload(form.file),
            max_queries=max_queries,
            now=clock(),
        )
        return EvaluationSetImportResponse.of(imported)

    @router.get(
        "/evaluation-sets/{set_id}/export",
        response_class=Response,
        responses={
            200: {
                "description": "BOM이 붙은 UTF-8, CRLF의 CSV. 올리는 파일과 같은 여덟 칸이다",
                "content": {"text/csv": {"schema": {"type": "string"}}},
            },
            **_NOT_FOUND,
        },
        operation_id="export_evaluation_set",
    )
    async def export_set(set_id: UUID) -> Response:
        exported = await export_evaluation_set(unit_of_work, set_id)
        return Response(
            exported.data,
            media_type=_CSV_MEDIA_TYPE,
            headers={
                "Content-Disposition": content_disposition(
                    f"{exported.name.replace('/', '_')}.csv"
                ),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    return router
