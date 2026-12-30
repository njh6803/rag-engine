"""작업·문서·그룹 이름 조회의 응답 모델(명세 "관리 API"). 경로의 `v1`이 버전이다(원칙 VII).

칸을 더하는 것은 같은 버전이고 칸을 지우거나 뜻을 바꾸면 `v2`다. 다만 정식 릴리스에 아직 실리지
않은 칸은, 정식 릴리스에 실린 호출이 받던 결과를 바꾸지 않는 한 `v1` 그대로 지우거나 뜻을 바꾼다
(원칙 VII, ADR 0031). 시각은 UTC `Z`로 낸다(ADR 0015). `status`는 문서에서는 `received`, `parsed`,
`failed`, `skipped`, `deleted` 다섯이고, 색인 상태에서는 `pending`, `indexed`, `failed`이거나 그
버전에 색인 상태 행이 없으면 null이다. 건너뜀(`skipped`)은 실패가 아니다. 암호가
걸렸거나(`encrypted`) 색인할 글이 없어서(`no_text`) 색인할 것이 없는 문서이고, 까닭은 문서의
`skip_reason`에 실린다. 건너뛴 문서의 색인 상태는 조각 0개인 `indexed`다.
"""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, JsonValue

from rag_engine.app.admin_groups import retention_ends_at
from rag_engine.app.admin_queries import DocumentReport, IndexReport, JobReport
from rag_engine.domain.entities import (
    CopyWaiting,
    DocumentNotice,
    DocumentState,
    GroupUsage,
    IndexStateStatus,
    IndexVersionStatus,
    Job,
    JobKind,
    JobStatus,
    OverallStatus,
    SkipReason,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.server.tool_support import METADATA


def _utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC)


type UtcTime = Annotated[datetime, AfterValidator(_utc)]


class IndexStatusResponse(BaseModel):
    """문서가 지식베이스 하나의 살아 있는 버전 하나에 반영된 모양."""

    model_config = ConfigDict(frozen=True)

    knowledge_base_id: UUID = Field(description="지식베이스의 UUID")
    knowledge_base: str = Field(description="지식베이스 이름")
    index_version: IndexVersionStatus = Field(
        description="`current`(현재 버전)나 `building`(만드는 중인 버전)"
    )
    status: IndexStateStatus | None = Field(description="그 버전에 색인 상태 행이 없으면 null")
    chunk_count: int = Field(description="그 버전에 든 그 문서의 조각 수")
    error_code: ErrorCode | None = Field(description="색인이 실패했을 때의 오류 코드")
    old_settings: bool = Field(
        description="그 버전의 그 문서 조각에 옛 설정으로 만든 것(새 설정의 조각을 만들지 못해 옮겨"
        " 담은 것)이 있는지. 검색이 보는 버전에 있으면 옛 설정의 조각으로 검색된다"
    )
    missing_by_model: bool = Field(
        description="그 버전에 그 문서의 조각이 없는 것이 임베딩 모델을 바꾼 재색인 때문인지."
        " 그 뒤로 문서의 내용이 바뀌었으면 거짓이다"
    )
    model_changed: bool = Field(
        description="현재 버전을 만든 임베딩 모델이나 차원이 지금 설치의 것과 다른지. 참이면 새"
        " 색인으로 바뀔 때까지 그 지식베이스의 검색이 오류로 답할 수 있다. 만드는 중인 버전에서는"
        " 거짓이다"
    )
    copy_waiting: CopyWaiting | None = Field(
        description="그 버전의 그 문서 조각이 검색 사본(Qdrant)에 반영되기를 기다리면 그 까닭."
        " `queued`는 까닭이 적히지 않은 것, `unreachable`은 저장소에 닿지 못한 것, `bad_key`는 비밀"
        " 키가 다른 것, `no_space`는 저장소의 디스크에 자리가 없는 것, `rejected`는 그 밖의"
        " 거절이다."
        " 기다리는 것이 없으면 null이다. 조각은 바뀌지 않고 사본만 다시 채우는 중이면 문서가"
        " 거절당했거나 문서가 `ingesting`이고 까닭이 있을 때만 낸다"
    )

    @staticmethod
    def of(report: IndexReport) -> "IndexStatusResponse":
        return IndexStatusResponse(
            knowledge_base_id=report.knowledge_base_id,
            knowledge_base=report.knowledge_base,
            index_version=report.version,
            status=report.state,
            chunk_count=report.chunk_count,
            error_code=report.error_code,
            old_settings=report.old_settings,
            missing_by_model=report.missing_by_model,
            model_changed=report.model_changed,
            copy_waiting=report.copy_waiting,
        )


class DocumentResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    key: str
    title: str
    source: str
    group_id: UUID = Field(description="문서가 속한 그룹의 UUID")
    group: str
    mime: str
    size_bytes: int
    status: DocumentState = Field(description="지운 문서는 `deleted`다")
    error_code: ErrorCode | None = Field(
        description="`status`가 `failed`인 문서의 오류 코드. 파싱을 마친 뒤의 실패가 색인 상태에"
        " 적히면 `indexes[].error_code`에 남고, 화면 상태가 그 실패를 보이면"
        " `overall_error_code`에도 나온다"
    )
    overall_status: OverallStatus = Field(
        description="화면이 보일 문서 상태. 임시 삭제는 `deleted`, 색인 작업이 아직 실행 중이"
        " 아닌 대기는 `waiting`, 수집 중은 `ingesting`, 성공은 `indexed`, 파싱을 마쳤지만 그룹이"
        " 어느 지식베이스에도 들지 않아 검색에 나오지 않는 문서는 `no_knowledge_base`, 건너뜀은"
        " `skipped`,"
        " 실패는 `failed`다. 색인이 성공했어도 조각이 바뀐 것이 검색 사본에 아직 반영되지 않았거나"
        " 저장소가 그 문서를 거절했으면 `ingesting`이다. 문서 상태와 색인 작업, 지식베이스마다 볼"
        " 버전의 색인 상태와 반영 대기 표시로 서버가 정한다. 재색인으로 만드는 중인 버전은 상태를"
        " 바꾸지 않는다"
    )
    overall_error_code: ErrorCode | None = Field(
        description="`overall_status`가 `failed`일 때 그 사유. 문서의 오류 코드이거나 실패한 버전의"
        " 오류 코드다"
    )
    skip_reason: SkipReason | None = Field(
        description="문서를 건너뛴 까닭(`encrypted`, `no_text`). 건너뛴 문서에만 있다."
        " 건너뛴 문서를 지우면 상태가 `deleted`로 보여도 까닭은 남는다"
    )
    metadata: dict[str, JsonValue]
    updated_at: UtcTime
    created_at: UtcTime
    deleted_at: UtcTime | None
    indexes: list[IndexStatusResponse] = Field(
        description="지식베이스 이름 순이고 한 지식베이스 안에서는 현재 버전이 먼저다."
        " 지운 문서는 비어 있다"
    )
    notice: DocumentNotice | None = Field(
        description="화면이 문서 상태 아래에 적는 한 줄의 갈래. `waiting_unreachable`,"
        " `waiting_no_space`, `waiting_refused`는 `ingesting`인 문서가 검색 사본에 반영되기를"
        " 기다리는 까닭(닿지 못함, 디스크에 자리가 없음, 거절)이고 다른 갈래보다 앞이다."
        " `not_searchable`은 실패했고 문서가"
        " 든 지식베이스 가운데 조각이 없는 곳이 있거나 든 지식베이스가 없는 것, `old_settings`는"
        " 옛 설정의 조각으로 검색되는 것(`not_searchable`이나 `waiting_*`가 아니면 상태와"
        " 상관없다),"
        " `still_searchable`은 실패했지만 검색은 그대로 되는 것이다. `indexes[].model_changed`인"
        " 지식베이스에 기대서는 뒤의 둘을 내지 않는다. 한 줄이 없으면 null이다."
        " 글은 화면이 정한다"
    )

    @staticmethod
    def of(report: DocumentReport) -> "DocumentResponse":
        document = report.document
        return DocumentResponse(
            id=document.id,
            key=document.key,
            title=document.title,
            source=report.source,
            group_id=document.group_id,
            group=report.group,
            mime=document.mime,
            size_bytes=document.size_bytes,
            status=document.state,
            error_code=document.error_code,
            overall_status=report.overall_status,
            overall_error_code=report.overall_error_code,
            skip_reason=document.skip_reason,
            metadata=METADATA.validate_python(document.metadata),
            updated_at=document.updated_at,
            created_at=document.created_at,
            deleted_at=document.deleted_at,
            indexes=[IndexStatusResponse.of(index) for index in report.indexes],
            notice=report.notice,
        )


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int = Field(
        description="거른 조건에 맞는 문서의 전체 수. `limit`과 `after`는 보지 않는다"
    )


class DocumentRestoredResponse(BaseModel):
    """문서 복구의 응답. 복구한 뒤의 문서와, 색인 작업을 넣었으면 그 작업의 식별자다
    (`GET /jobs/{id}`로 본다). 되돌릴 조각이 없는 버전이 있거나, 옛 설정의 조각이 돌아왔거나, 앞선
    색인이 실패한 문서면 작업을 넣는다."""

    model_config = ConfigDict(frozen=True)

    document: DocumentResponse
    job_id: UUID | None = Field(description="넣은 색인 작업의 ID. 넣지 않았으면 null")


class DocumentReingestedResponse(BaseModel):
    """문서 하나 다시 수집의 응답. 받은 상태로 돌린 뒤의 문서와, 새로 넣은 색인 작업의 식별자다
    (`GET /jobs/{id}`로 본다)."""

    model_config = ConfigDict(frozen=True)

    document: DocumentResponse
    job_id: UUID = Field(description="새로 넣은 색인 작업의 ID")


class FailedDocumentsReingestedResponse(BaseModel):
    """실패한 문서를 한꺼번에 다시 수집한 응답. 다시 수집할 문서가 없으면 둘 다 0이다."""

    model_config = ConfigDict(frozen=True)

    reingested: int = Field(description="이 요청이 다시 수집을 건 문서 수")
    remaining: int = Field(
        description=(
            "요청의 시간 한도(20초)가 지나 손대지 못한 문서 수. 0보다 크면 같은 요청을 다시 보내면"
            " 남은 실패 문서부터 이어 간다"
        )
    )


class JobResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    kind: JobKind
    document_id: UUID | None = Field(description="색인 작업만 문서를 가리킨다")
    source: str | None = Field(description="원천 단위 작업이 가리키는 원천의 이름. 그 밖에는 null")
    status: JobStatus = Field(description="그 작업이 끝난 모양이다. 문서의 결과가 아니다")
    attempts: int
    run_after: UtcTime
    leased_until: UtcTime | None
    worker_id: str | None
    last_error_code: ErrorCode | None
    request_id: UUID
    created_at: UtcTime
    started_at: UtcTime | None
    finished_at: UtcTime | None

    @staticmethod
    def of(job: Job, source: str | None) -> "JobResponse":
        return JobResponse(
            id=job.id,
            kind=job.kind,
            document_id=job.document_id,
            source=source,
            status=job.status,
            attempts=job.attempts,
            run_after=job.run_after,
            leased_until=job.leased_until,
            worker_id=job.worker_id,
            last_error_code=job.last_error_code,
            request_id=job.request_id,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )


class JobListResponse(BaseModel):
    jobs: list[JobResponse]


class JobDetailResponse(BaseModel):
    """작업 행과 그 문서의 결과. 수집이 끝났는지는 작업의 상태가 아니라 문서의 상태와 색인 상태,
    그리고 `active_jobs_remain`으로 본다. 넣은 문서를 찾을 수 있는지는 작업이 아니라 문서의
    상태(`indexed`)로 본다."""

    model_config = ConfigDict(frozen=True)

    job: JobResponse
    document: DocumentResponse | None
    active_jobs_remain: bool = Field(
        description="같은 문서에 대기·실행 중인 작업이 남았는지(이 작업 자신이 그렇다면 참)."
        " 작업이 없어도 검색 사본에 반영되기 전이면 넣은 문서를 아직 찾을 수 없다. 찾을 수 있는지는"
        " 작업이 아니라 문서의 상태로 본다"
    )

    @staticmethod
    def of(report: JobReport) -> "JobDetailResponse":
        return JobDetailResponse(
            job=JobResponse.of(report.job, report.source),
            document=None if report.document is None else DocumentResponse.of(report.document),
            active_jobs_remain=report.active_jobs_remain,
        )


class KnowledgeBaseRefResponse(BaseModel):
    """지식베이스 하나를 가리키는 짧은 값."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="지식베이스의 UUID")
    name: str = Field(description="지식베이스 이름")


class GroupResponse(BaseModel):
    """그룹 하나와 그 그룹에 걸린 수. 그룹 목록과 원천 만들기 창의 그룹 칸이 쓴다."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(
        description=(
            "그룹의 UUID. 수집 API의 `group`, 문서 목록의 `group`, 원천 만들기의 `group`에 적는다"
        )
    )
    name: str = Field(description="그룹 이름")
    description: str = Field(description="그룹의 설명. 적지 않았으면 빈 글자")
    is_default: bool = Field(
        description="기본 그룹인지. 그룹을 적지 않은 수집과 원천 만들기가 이 그룹을 쓴다"
    )

    knowledge_bases: list[KnowledgeBaseRefResponse] = Field(
        description="이 그룹이 든 지식베이스(UUID와 이름). 이름 순이다. 어느 지식베이스에도 들지"
        " 않았으면 비어 있다"
    )
    document_count: int = Field(description="지워지지 않은 문서의 수")
    source_count: int = Field(
        description="지워지지 않은 가져오는 원천의 수. 밀어 넣는 원천은 세지 않는다"
    )

    @staticmethod
    def of(usage: GroupUsage) -> "GroupResponse":
        return GroupResponse(
            id=usage.group.id,
            name=usage.group.name,
            description=usage.group.description,
            is_default=usage.group.is_default,
            knowledge_bases=[
                KnowledgeBaseRefResponse(id=ref.id, name=ref.name) for ref in usage.knowledge_bases
            ],
            document_count=usage.document_count,
            source_count=usage.source_count,
        )


class GroupDetailResponse(GroupResponse):
    """그룹 하나의 응답. 삭제 창이 쓰는 수를 더 싣는다."""

    deleted_document_count: int = Field(
        description="임시 삭제했고 아직 완전히 지우지 않은 문서의 수"
    )
    deleted_source_count: int = Field(description="지운 뒤 보관 중인 가져오는 원천의 수")
    retention_ends_at: datetime | None = Field(
        description="보관 중인 문서와 원천이 가장 늦게 보관 기간을 마치는 때. 없으면 null"
    )

    @staticmethod
    def detail_of(usage: GroupUsage, retention_days: int) -> "GroupDetailResponse":
        return GroupDetailResponse(
            **GroupResponse.of(usage).model_dump(),
            deleted_document_count=usage.deleted_document_count,
            deleted_source_count=usage.deleted_source_count,
            retention_ends_at=retention_ends_at(usage, retention_days),
        )


class GroupListResponse(BaseModel):
    groups: list[GroupResponse]
