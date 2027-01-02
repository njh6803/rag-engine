"""검색 사본을 채우기 시작하고 컬렉션을 만든다(qdrant-search 명세 "사본 채우기").

채우기는 사본의 상태 줄을 새로 적고 조각이 있는 문서마다 표시를 남기는 일이다. 조각을 넣는 일은
반영 반복(`reflect_marks.py`)이 그 표시를 보고 한다. 임베딩 서버를 부르지 않고 파일도 다시 읽지
않는다.

시작하는 때는 넷이다. 살아 있는 버전에 줄이 없음, 형식 버전이 다름, 넣기나 지우기가 404, 만든
컬렉션이 목록에 없음이다. 앞의 둘은 `prepare_copy`가, 셋째는 반영이, 넷째는 `find_lost_copies`가
`start_fill`을 부른다.
"""

from uuid import UUID

from rag_engine.app.copy_report import (
    SHARED_REASONS,
    CopyDeps,
    CopyFailed,
    CopyReport,
    FillStarted,
    finished_fill,
    guarded,
)
from rag_engine.app.version_switch import check_version_switch, lock_for_switch
from rag_engine.domain.entities import IndexVersionStatus
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import LockMode
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION, CopyTarget


async def start_fill(
    deps: CopyDeps, index_version_id: UUID, *, replaces: UUID | None
) -> CopyReport:
    """그 버전의 사본을 새 UUID로 채우기 시작한다. 지식베이스 행과 버전 행을 잠근 뒤 버전이 살아
    있고 사본이 여전히 `replaces`인지 보므로, 그사이 다른 작업자가 시작했으면 아무것도 하지 않는다.
    옛 컬렉션은 커밋한 뒤 지운다."""
    async with deps.unit_of_work.begin() as transaction:
        version = await transaction.catalog.get_index_version(index_version_id)
        if version is None or version.knowledge_base_id is None:
            return CopyReport()
        knowledge_base_ids = [version.knowledge_base_id]
        await transaction.catalog.lock_knowledge_bases(knowledge_base_ids, LockMode.UPDATE)
        await transaction.catalog.lock_live_index_versions(knowledge_base_ids)
        version = await transaction.catalog.get_index_version(index_version_id)
        if version is None or version.status is IndexVersionStatus.RETIRED:
            return CopyReport()
        copy_id = new_id()
        documents = await transaction.index.try_start_copy_fill(
            index_version_id, copy_id, deps.now(), replaces=replaces
        )
    if documents is None:
        return CopyReport()
    if replaces is not None:
        await _drop_collection(deps, replaces)
    return CopyReport(started=(FillStarted(index_version_id, copy_id, documents),))


async def _drop_collection(deps: CopyDeps, copy_id: UUID) -> None:
    """옛 컬렉션을 지운다. 지우지 못한 것은 주인 없는 컬렉션으로 남는다."""
    try:
        await deps.search_copy.delete_collection(copy_id)
    except SearchCopyError:
        return


async def find_lost_copies(deps: CopyDeps) -> CopyReport:
    """만든 적이 있는 컬렉션이 없어졌는지 목록과 견주고, 없어진 사본의 채우기를 새로 시작한다.
    사본의 줄을 먼저 읽고 목록을 그다음에 읽는다. 차례를 바꾸면 그사이에 만든 컬렉션을 없어진 것으로
    안다."""
    async with deps.unit_of_work.begin() as transaction:
        targets = await transaction.index.list_copy_targets()
    try:
        existing = await deps.search_copy.list_collections()
    except SearchCopyError as error:
        return await record_shared_failure(deps, error.reason)
    report = CopyReport(compared=True)
    for target in targets:
        if target.collection_created_at is None or target.copy_id in existing:
            continue
        report += await guarded(start_fill(deps, target.index_version_id, replaces=target.copy_id))
    return report


async def record_shared_failure(deps: CopyDeps, reason: CopyFailureReason) -> CopyReport:
    """문서와 상관없는 까닭이면 남은 표시 모두에 적는다."""
    if reason in SHARED_REASONS:
        async with deps.unit_of_work.begin() as transaction:
            await transaction.index.record_failure_on_all_marks(reason, deps.now())
    return CopyReport(failures=(CopyFailed(reason),))


async def prepare_copy(deps: CopyDeps, target: CopyTarget) -> CopyReport:
    """사본이 없거나 형식 버전이 다르면 채우기를 시작하고, 시작했지만 컬렉션이 없으면 만든다."""
    report = CopyReport()
    copy_id = target.copy_id
    if copy_id is None or target.format_version != SEARCH_COPY_FORMAT_VERSION:
        report = await start_fill(deps, target.index_version_id, replaces=copy_id)
        if not report.started:
            return report
        copy_id = report.started[0].copy_id
    elif target.collection_created_at is not None:
        return report
    return report + await guarded(_create_collection(deps, target, copy_id))


async def _create_collection(deps: CopyDeps, target: CopyTarget, copy_id: UUID) -> CopyReport:
    try:
        await deps.search_copy.create_collection(copy_id, target.dimensions)
    except SearchCopyError as error:
        return await _record_creation_failure(deps, target, copy_id, error.reason)
    return await _record_creation(deps, target.index_version_id, copy_id)


async def _record_creation(deps: CopyDeps, version_id: UUID, copy_id: UUID) -> CopyReport:
    now = deps.now()
    async with deps.unit_of_work.begin() as transaction:
        building = await lock_for_switch(transaction, version_id)
        if not await transaction.index.record_collection_created(version_id, copy_id, now):
            return CopyReport()
        # 조각이 없는 버전은 컬렉션을 만들자마자 다 채운 것이다.
        since = await transaction.index.try_mark_copy_filled(version_id, now)
        if building is not None:
            await check_version_switch(transaction, building)
    report = CopyReport(created=(version_id,), finished=finished_fill(version_id, since, now))
    return report + await guarded(_clear_unanswered(deps))


async def _clear_unanswered(deps: CopyDeps) -> CopyReport:
    """컬렉션을 만들었으면 검색 저장소가 답한 것이라, 남은 표시의 닿지 못함과 키가 다름을
    지운다."""
    async with deps.unit_of_work.begin() as transaction:
        await transaction.index.clear_mark_failures(
            (CopyFailureReason.UNREACHABLE, CopyFailureReason.BAD_KEY)
        )
    return CopyReport()


async def _record_creation_failure(
    deps: CopyDeps, target: CopyTarget, copy_id: UUID, reason: CopyFailureReason
) -> CopyReport:
    """까닭을 사본의 줄에 적는다. 조각이 없는 지식베이스는 표시가 없어 적을 다른 자리가 없다.
    문서와 상관없는 까닭이면 남은 표시에도 적는다. 사본이 아직 없는 버전의 표시는 반영이 고르지
    않아, 여기서 적지 않으면 까닭이 남지 않는다."""
    version_id = target.index_version_id
    now = deps.now()
    async with deps.unit_of_work.begin() as transaction:
        if not await transaction.index.record_collection_failure(version_id, copy_id, reason, now):
            return CopyReport()
        if reason in SHARED_REASONS:
            await transaction.index.record_failure_on_all_marks(reason, now)
    return CopyReport(failures=(CopyFailed(reason, version_id),))
