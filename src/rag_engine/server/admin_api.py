"""작업·문서·그룹 이름 조회의 관리 API(명세 "관리 API", 스토리 7, 8과 "화면이 쓰는 조회"). 모두
`admin` 토큰의 몫이다(인증 미들웨어가 `reader`의 REST를 막는다).

목록은 최근 순이고 커서는 마지막으로 본 ID다(UUIDv7이 시간순이라 ID 비교로 한다). 그룹은 UUID로
거르고, 없는 그룹의 UUID로 거른 문서 목록은 오류가 아니라 빈 목록이고 없는 원천 이름도 같다.
"""

from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Query

from rag_engine.app.admin_groups import list_groups
from rag_engine.app.admin_queries import (
    get_document_report,
    get_job_report,
    list_document_reports,
    list_jobs,
)
from rag_engine.domain.entities import DocumentState, JobStatus, OverallStatus
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_models import (
    DocumentListResponse,
    DocumentResponse,
    GroupListResponse,
    GroupResponse,
    JobDetailResponse,
    JobListResponse,
    JobResponse,
)
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails

DEFAULT_LIMIT: Final = 50
MAX_LIMIT: Final = 200

type Limit = Annotated[
    int, Query(ge=1, le=MAX_LIMIT, description=f"한 번에 낼 개수(기본 {DEFAULT_LIMIT})")
]
type After = Annotated[UUID | None, Query(description="마지막으로 본 항목의 ID. 그 다음부터 낸다")]

_JOB_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 ID의 작업이 없다(`job_not_found`)"},
}
_DOCUMENT_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 ID의 문서가 없다(`document_not_found`)"},
}


def build_admin_query_router(unit_of_work: UnitOfWork) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/jobs/{job_id}", responses=_JOB_NOT_FOUND, operation_id="get_job")
    async def job(job_id: UUID) -> JobDetailResponse:
        return JobDetailResponse.of(await get_job_report(unit_of_work, job_id))

    @router.get("/jobs", operation_id="list_jobs")
    async def jobs(
        status: Annotated[JobStatus | None, Query(description="이 상태의 작업만")] = None,
        limit: Limit = DEFAULT_LIMIT,
        after: After = None,
    ) -> JobListResponse:
        found = await list_jobs(unit_of_work, status=status, limit=limit, after=after)
        return JobListResponse(jobs=[JobResponse.of(item.job, item.source) for item in found])

    @router.get(
        "/documents/{document_id}", responses=_DOCUMENT_NOT_FOUND, operation_id="get_document"
    )
    async def document(document_id: UUID) -> DocumentResponse:
        return DocumentResponse.of(await get_document_report(unit_of_work, document_id))

    @router.get("/documents", operation_id="list_documents")
    async def documents(
        status: Annotated[DocumentState | None, Query(description="이 상태의 문서만")] = None,
        group: Annotated[UUID | None, Query(description="이 그룹 UUID의 문서만")] = None,
        source: Annotated[str | None, Query(description="이 원천 이름의 문서만")] = None,
        key: Annotated[
            str | None,
            Query(description="그 키의 문서를 찾는다. `source`가 없으면 모든 원천에서 찾는다"),
        ] = None,
        overall_status: Annotated[
            list[OverallStatus] | None,
            Query(
                description="화면의 문서 상태가 이 가운데 하나인 문서만. 여러 번 적을 수 있다."
                " `status`와 함께 적으면 둘 다 맞는 문서만 낸다"
            ),
        ] = None,
        q: Annotated[
            str | None,
            Query(description="제목이나 키에 이 글이 든 문서만(대소문자를 가르지 않는다)"),
        ] = None,
        limit: Limit = DEFAULT_LIMIT,
        after: After = None,
    ) -> DocumentListResponse:
        page = await list_document_reports(
            unit_of_work,
            state=status,
            overall_statuses=tuple(overall_status or ()),
            text=q,
            group=group,
            source=source,
            key=key,
            limit=limit,
            after=after,
        )
        return DocumentListResponse(
            documents=[DocumentResponse.of(item) for item in page.reports], total=page.total
        )

    @router.get("/groups", operation_id="list_groups")
    async def groups() -> GroupListResponse:
        found = await list_groups(unit_of_work)
        return GroupListResponse(groups=[GroupResponse.of(group) for group in found])

    return router
