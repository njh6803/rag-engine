"""원천 관리의 유스케이스(source-sync 명세 "관리 API", 스토리 1). 밀어 넣는 원천을 만들고, 목록과
하나를 본다.

원천 이름의 규칙(`rag_engine.domain.source_names`)은 입구가 판정한다. 같은 이름이 이미 있으면(지운
원천 포함) 409 `source_already_exists`다. 보기에는 지워지지 않은 문서를 문서 상태로 센 수가 든다.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from rag_engine.app.source_lookup import require_source
from rag_engine.domain.entities import (
    DocumentCounts,
    JobKind,
    JobStatus,
    Source,
    SourceKind,
    SyncRecord,
)
from rag_engine.domain.errors import ErrorCode, RequestError, SourceAlreadyExistsError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork


@dataclass(frozen=True, slots=True)
class SourceChange:
    """원천을 지우거나 복구하거나 새 그룹으로 옮기는 작업이 아직 끝나지 않은 동안의 진행(admin 명세
    "원천 삭제와 복구의 진행", group-kb 명세 "가져오는 원천의 그룹 바꾸기"). `kind`는 그 작업의
    종류(`delete_source`, `restore_source`, `move_source_group`)이고 `status`는 대기(`queued`)나
    실행 중(`running`)이다. `remaining_documents`는 아직 옮기지 않은 문서의 수다."""

    kind: JobKind
    job_id: UUID
    status: JobStatus
    remaining_documents: int


@dataclass(frozen=True, slots=True)
class SourceReport:
    """원천 보기. `group`은 가져오는 원천의 그룹 이름이고 밀어 넣는 원천에서는 `None`이다.
    `change`는 원천 삭제, 복구, 그룹 옮기기 작업이 대기 중이거나 도는 동안만 있고 그 밖에는
    `None`이다."""

    source: Source
    documents: DocumentCounts
    group: str | None = None
    last_sync: SyncRecord | None = None
    change: SourceChange | None = None


async def create_push_source(unit_of_work: UnitOfWork, name: str, *, now: datetime) -> SourceReport:
    source = Source(new_id(), name, SourceKind.PUSH, now)
    try:
        async with unit_of_work.begin() as transaction:
            await transaction.catalog.create_source(source)
    except SourceAlreadyExistsError:
        raise RequestError(
            ErrorCode.SOURCE_ALREADY_EXISTS, "같은 이름의 원천이 이미 있다"
        ) from None
    return SourceReport(source, DocumentCounts(total=0, failed=0, skipped=0))


async def list_source_reports(
    unit_of_work: UnitOfWork, *, include_deleted: bool = False
) -> list[SourceReport]:
    """지운 원천은 `include_deleted`를 켜야 낸다."""
    async with unit_of_work.begin() as transaction:
        return [
            await source_report(transaction, source)
            for source in await transaction.catalog.list_sources()
            if include_deleted or source.deleted_at is None
        ]


async def get_source_report(unit_of_work: UnitOfWork, name: str) -> SourceReport:
    async with unit_of_work.begin() as transaction:
        return await source_report(transaction, await require_source(transaction, name))


async def source_report(transaction: Transaction, source: Source) -> SourceReport:
    group = (
        None
        if source.group_id is None
        else await transaction.catalog.get_group_by_id(source.group_id)
    )
    documents = await transaction.documents.count_documents_of_source(source.id)
    return SourceReport(
        source,
        documents,
        None if group is None else group.name,
        await transaction.sync_records.latest_for_source(source.id),
        await _source_change(transaction, source, documents),
    )


async def _source_change(
    transaction: Transaction, source: Source, documents: DocumentCounts
) -> SourceChange | None:
    job = await transaction.jobs.find_active_source_job(
        source.id, (JobKind.DELETE_SOURCE, JobKind.RESTORE_SOURCE, JobKind.MOVE_SOURCE_GROUP)
    )
    if job is None:
        return None
    # 작업을 시작할 때의 전체 수는 어디에도 적어 두지 않으므로 그때그때 센다.
    remaining = await _remaining_documents(transaction, source, documents, job.kind)
    return SourceChange(job.kind, job.id, job.status, remaining)


async def _remaining_documents(
    transaction: Transaction, source: Source, documents: DocumentCounts, kind: JobKind
) -> int:
    """지우는 작업은 지워지지 않은 문서를, 복구 작업은 원천과 함께 지워졌다는 표시가 남은 문서를,
    그룹 옮기기 작업은 원천의 그룹이 아닌 문서를 옮긴다."""
    if kind is JobKind.DELETE_SOURCE:
        return documents.total
    if kind is JobKind.RESTORE_SOURCE:
        return await transaction.documents.count_deleted_with_source(source.id)
    if source.group_id is None:
        raise RuntimeError("그룹 옮기기 작업이 가리키는 원천에 그룹이 없다")
    return await transaction.documents.count_of_source_outside_group(source.id, source.group_id)
