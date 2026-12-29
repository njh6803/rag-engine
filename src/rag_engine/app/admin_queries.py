"""관리 조회의 유스케이스(명세 "관리 API"의 작업 조회와 문서 조회, 스토리 7, 8).

작업의 상태는 그 작업이 끝난 모양이지 문서의 색인 결과가 아니다(수집 파이프라인의 넷째 단계). 그래서
작업 조회는 작업 행에 그 문서의 결과(문서 조회와 같은 상태, 오류 코드, 지식베이스마다의 색인 상태)와
같은 문서에 대기·실행 중인 작업이 남았는지를 더해 낸다. 세대 대조에 걸려 `succeeded`로 끝난 작업도
뒤 작업이 남았으면 남았다고 낸다.

문서의 색인 상태는 문서의 그룹이 든 지식베이스마다 살아 있는 버전(현재 버전과 만드는 중인 버전)별로
낸다. 지운 문서는 색인 상태 행이 모두 지워지므로 색인 상태를 내지 않는다. 이 조회는 토큰의
지식베이스 범위를 보지 않는다. 관리 API는 `admin` 토큰의 몫이다.
"""

from dataclasses import dataclass, replace
from uuid import UUID

from rag_engine.app.live_versions import model_changed
from rag_engine.domain.entities import (
    Document,
    DocumentNotice,
    DocumentQuery,
    DocumentState,
    DocumentStatus,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    Job,
    JobStatus,
    OverallStatus,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import Transaction, UnitOfWork


@dataclass(frozen=True, slots=True)
class IndexReport:
    """지식베이스 하나의 살아 있는 버전 하나에 대한 문서의 색인 상태. `state`가 `None`이면 그 버전에
    색인 상태 행이 없다. `chunk_count`와 `old_settings`는 색인 상태가 아니라 지금 있는 조각에서
    읽는다. 다시 수집을 맡으면 앞의 실패 상태가 지워지거나 `pending`과 조각 수 0으로 바뀔 수 있기
    때문이다. `missing_by_model`은 조각이 없는 것이 임베딩 모델을 바꾼 재색인 때문이고 그 뒤로
    내용이 바뀌지 않았다는 뜻이다. `model_changed`는 현재 버전을 만든 모델이나 차원이 지금 설치의
    것과 달라 그 지식베이스의 검색이 질의를 임베딩하지 못할 수 있다는 뜻이다."""

    knowledge_base_id: UUID
    knowledge_base: str
    version: IndexVersionStatus
    state: IndexStateStatus | None
    chunk_count: int
    error_code: ErrorCode | None
    old_settings: bool
    missing_by_model: bool
    model_changed: bool


@dataclass(frozen=True, slots=True)
class DocumentReport:
    """문서 하나와 그 색인 상태. `overall_status`는 화면이 보일 문서 상태이고 `overall_error_code`는
    실패일 때 그 사유다(문서의 오류 코드이거나 실패한 버전의 오류 코드). `notice`는 상태 아래 한
    줄의 갈래이고 한 줄이 없으면 `None`이다."""

    document: Document
    source: str
    group: str
    indexes: tuple[IndexReport, ...]
    overall_status: OverallStatus
    overall_error_code: ErrorCode | None
    notice: DocumentNotice | None


@dataclass(frozen=True, slots=True)
class DocumentPage:
    """문서 목록의 한 쪽. `total`은 `limit`과 `after`를 보지 않은, 걸러진 문서의 전체 수다."""

    reports: list[DocumentReport]
    total: int


@dataclass(frozen=True, slots=True)
class JobReport:
    """작업 행과 그 문서의 결과. `active_jobs_remain`은 그 문서에 대기·실행 중인 작업이 있는지다
    (이 작업 자신이 아직 그렇다면 참이다)."""

    job: Job
    document: DocumentReport | None  # 원천 단위 작업(동기화 등)은 문서가 없다
    active_jobs_remain: bool
    source: str | None = None  # 원천 단위 작업이 가리키는 원천의 이름


@dataclass(frozen=True, slots=True)
class JobItem:
    """작업 목록의 항목. 원천 단위 작업은 그 원천의 이름(`source`)을 함께 낸다."""

    job: Job
    source: str | None


async def get_job_report(unit_of_work: UnitOfWork, job_id: UUID) -> JobReport:
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.get(job_id)
        if job is None:
            raise RequestError(ErrorCode.JOB_NOT_FOUND, "작업을 찾을 수 없다")
        if job.document_id is None:
            return JobReport(
                job=job,
                document=None,
                active_jobs_remain=False,
                source=await _source_name(transaction, job),
            )
        document = await transaction.documents.get(job.document_id)
        if document is None:
            raise RuntimeError("작업이 가리키는 문서가 없다")
        return JobReport(
            job=job,
            document=await document_report(transaction, document),
            active_jobs_remain=await transaction.jobs.has_active_job(document.id),
        )


async def list_jobs(
    unit_of_work: UnitOfWork, *, status: JobStatus | None, limit: int, after: UUID | None
) -> list[JobItem]:
    async with unit_of_work.begin() as transaction:
        jobs = await transaction.jobs.list_jobs(status, limit, after)
        return [JobItem(job, await _source_name(transaction, job)) for job in jobs]


async def _source_name(transaction: Transaction, job: Job) -> str | None:
    """원천 단위 작업이 가리키는 원천의 이름. 원천을 가리키지 않는 작업은 `None`이다."""
    if job.source_id is None:
        return None
    source = await transaction.catalog.get_source_by_id(job.source_id)
    return None if source is None else source.name


async def get_document_report(unit_of_work: UnitOfWork, document_id: UUID) -> DocumentReport:
    async with unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
        if document is None:
            raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
        return await document_report(transaction, document)


async def list_document_reports(
    unit_of_work: UnitOfWork,
    *,
    state: DocumentState | None,
    overall_statuses: tuple[OverallStatus, ...] = (),
    text: str | None = None,
    group: UUID | None,
    source: str | None,
    key: str | None,
    limit: int,
    after: UUID | None,
) -> DocumentPage:
    """없는 그룹 UUID와 없는 원천 이름은 오류가 아니라 맞는 문서가 없는 것이다(검색의 그룹 필터와
    같다). `source`를 적지 않고 `key`만 적으면 모든 원천에서 그 키의 문서를 찾는다."""
    async with unit_of_work.begin() as transaction:
        source_id: UUID | None = None
        if source is not None:
            found_source = await transaction.catalog.get_source(source)
            if found_source is None:
                return DocumentPage([], 0)
            source_id = found_source.id
        query = DocumentQuery(
            state=state,
            group_id=group,
            key=key,
            limit=limit,
            after=after,
            source_id=source_id,
            overall_statuses=overall_statuses,
            text=text,
        )
        documents = await transaction.documents.list_documents(query)
        return DocumentPage(
            reports=[await document_report(transaction, document) for document in documents],
            total=await transaction.documents.count_documents(query),
        )


async def document_report(transaction: Transaction, document: Document) -> DocumentReport:
    source = await transaction.catalog.get_source_by_id(document.source_id)
    group = await transaction.catalog.get_group_by_id(document.group_id)
    if source is None or group is None:
        raise RuntimeError("문서가 가리키는 원천이나 그룹이 없다")
    if source.deleted_at is not None and document.deleted_at is None:
        # 지움 표시가 선 원천의 문서는 작업자가 옮기기 전에도 지워진 문서로 보인다.
        document = replace(document, deleted_at=source.deleted_at)
    indexes = () if document.deleted_at is not None else await _indexes(transaction, document)
    job_active = (
        document.deleted_at is None
        and document.status is DocumentStatus.RECEIVED
        and await transaction.jobs.has_running_job(document.id)
    )
    overall_status, overall_error_code = _overall_status(document, indexes, job_active=job_active)
    return DocumentReport(
        document=document,
        source=source.name,
        group=group.name,
        indexes=indexes,
        overall_status=overall_status,
        overall_error_code=overall_error_code,
        notice=_notice(indexes, overall_status),
    )


def row_overall_status(document: Document) -> OverallStatus | None:
    """색인 상태와 작업을 읽지 않아도 문서 행만으로 정해지는 화면의 문서 상태. 행만으로 정할 수
    없으면 None이다. 지운 원천의 문서는 부르는 쪽이 `deleted_at`을 채워서 넘기거나 먼저 거른다."""
    if document.deleted_at is not None:
        return OverallStatus.DELETED
    if document.status is DocumentStatus.FAILED:
        return OverallStatus.FAILED
    if document.status is DocumentStatus.SKIPPED:
        return OverallStatus.SKIPPED
    return None


def _overall_status(
    document: Document, indexes: tuple[IndexReport, ...], *, job_active: bool
) -> tuple[OverallStatus, ErrorCode | None]:
    """화면이 보일 문서 상태와, 실패일 때 그 사유. 먼저 맞는 것이 값이다. 같은 규칙을 SQL로 옮긴
    것이 문서 목록의 상태 거르기(`adapters/postgres/overall_status.py`)다."""
    settled = row_overall_status(document)
    if settled is OverallStatus.FAILED:
        return settled, document.error_code or ErrorCode.INTERNAL_ERROR
    if settled is not None:
        return settled, None
    if document.status is DocumentStatus.RECEIVED:
        return (OverallStatus.INGESTING if job_active else OverallStatus.WAITING), None
    visible = _visible_indexes(indexes)
    if not visible:
        return OverallStatus.NO_KNOWLEDGE_BASE, None
    if any(index.state in (None, IndexStateStatus.PENDING) for index in visible):
        return OverallStatus.INGESTING, None
    for index in visible:
        if index.state is IndexStateStatus.FAILED:
            return OverallStatus.FAILED, index.error_code or ErrorCode.INTERNAL_ERROR
    return OverallStatus.INDEXED, None


def _visible_indexes(indexes: tuple[IndexReport, ...]) -> list[IndexReport]:
    """지식베이스마다 볼 버전 하나. 한 지식베이스 안에서 현재 버전이 만드는 중인 버전보다 앞이므로
    처음 만난 버전이 현재 버전이고, 현재 버전이 없으면 만드는 중인 버전이다. 재색인으로 만드는 중인
    버전이 따로 있어도 그 버전의 진행은 문서의 상태를 바꾸지 않는다."""
    first: dict[UUID, IndexReport] = {}
    for index in indexes:
        first.setdefault(index.knowledge_base_id, index)
    return list(first.values())


def _notice(
    indexes: tuple[IndexReport, ...], overall_status: OverallStatus
) -> DocumentNotice | None:
    """상태 아래 한 줄의 갈래. 먼저 맞는 것이 값이다. 검색이 보는 버전(`_visible_indexes`)의 조각만
    본다. 지운 문서는 `indexes`가 비어 있어 값이 없다. 모델이 바뀐 지식베이스에 기대어 검색된다고는
    말하지 않는다. 옛 설정의 조각은 모델이 그대로인 지식베이스의 것만 세고, "검색은 그대로"는 바뀐
    곳이 하나라도 있으면 내지 않는다."""
    visible = _visible_indexes(indexes)
    failed = overall_status is OverallStatus.FAILED
    if failed and (not visible or any(index.chunk_count == 0 for index in visible)):
        return DocumentNotice.NOT_SEARCHABLE
    if any(index.old_settings and not index.model_changed for index in visible):
        return DocumentNotice.OLD_SETTINGS
    if failed and not any(index.model_changed for index in visible):
        return DocumentNotice.STILL_SEARCHABLE
    return None


def _building_last(version: IndexVersion) -> bool:
    return version.status is not IndexVersionStatus.CURRENT


async def _indexes(transaction: Transaction, document: Document) -> tuple[IndexReport, ...]:
    """지식베이스 이름 순으로, 한 지식베이스 안에서는 현재 버전이 만드는 중인 버전보다 앞이다."""
    reports: list[IndexReport] = []
    knowledge_bases = await transaction.catalog.list_knowledge_bases_of_group(document.group_id)
    for knowledge_base in sorted(knowledge_bases, key=lambda found: found.name):
        versions = await transaction.catalog.list_live_index_versions(knowledge_base.id)
        for version in sorted(versions, key=_building_last):
            state = await transaction.index.get_state(document.id, version.id)
            chunks = await transaction.index.summarize_chunks(document.id, version.id)
            # 누락은 새 색인으로 바꿀 때만 적으므로 만드는 중인 버전에는 묻지 않는다.
            missing_by_model = (
                version.status is IndexVersionStatus.CURRENT
                and chunks.count == 0
                and await transaction.index.is_missing_by_model(
                    document.id, version.id, document.content_hash
                )
            )
            reports.append(
                IndexReport(
                    knowledge_base_id=knowledge_base.id,
                    knowledge_base=knowledge_base.name,
                    version=version.status,
                    state=None if state is None else state.status,
                    chunk_count=chunks.count,
                    error_code=None if state is None else state.error_code,
                    old_settings=chunks.old_settings,
                    missing_by_model=missing_by_model,
                    model_changed=version.status is IndexVersionStatus.CURRENT
                    and model_changed(knowledge_base, version),
                )
            )
    return tuple(reports)
