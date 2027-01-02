"""지식베이스 관리 조회의 유스케이스(명세 "관리 API"의 지식베이스 목록과 조회, 스토리 33).

지식베이스마다 이름, 설명, 문서 수, 현재 색인 버전, "재색인 필요", 만드는 중인 버전의 진행을 낸다.
"재색인 필요"는 지식베이스의 지금 설정에서 계산한 버전 요소 넷이 현재 버전의 넷과 다른가로 정한다
(ADR 0008). 현재 버전이 아직 없으면 필요하다. 그 까닭은 코드의 목록(`reindex_reasons`)으로 낸다.
화면과 `migrate`의 한 줄은 이 목록만 본다. 진행은 만드는 중인 버전의 색인 상태 표를 상태마다 세어
낸다. 낸다. 조회는 토큰의 지식베이스 범위를 보지 않는다. 관리 API는 `admin` 토큰의 몫이다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from rag_engine.app.copy_progress import measure_version_copies
from rag_engine.domain.entities import (
    Group,
    IndexElements,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
    ReindexMisses,
    ReindexReason,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.evaluation_runs import DeletionImpact, RunOwner
from rag_engine.domain.ports import ComputeIndexElements, Transaction, UnitOfWork
from rag_engine.domain.search_copy import CopyProgress, CopyVersionReport


@dataclass(frozen=True, slots=True)
class BuildProgress:
    """만드는 중인 버전에서 문서의 색인 상태를 센 값. `total`은 색인 상태 행의 수다. 재색인을 시작한
    뒤에 지식베이스에 든 문서는 색인 상태가 없어 세지 않는다. 색인 상태가 성공이어도 검색 사본에
    아직 반영하지 못한 문서는 `pending`으로 센다."""

    version: IndexVersion
    number: int
    pending: int
    indexed: int
    failed: int

    @property
    def total(self) -> int:
        return self.pending + self.indexed + self.failed


@dataclass(frozen=True, slots=True)
class KnowledgeBaseGroupLine:
    """지식베이스에 든 그룹 하나와 그 그룹의 지워지지 않은 문서 수, 현재 버전의 조각 수(현재 버전이
    없으면 0)."""

    group: Group
    document_count: int
    chunk_count: int


@dataclass(frozen=True, slots=True)
class KnowledgeBaseCopy:
    """지식베이스의 살아 있는 버전(현재 버전과 만드는 중인 버전)마다의 검색 사본. 버전이 없으면
    `None`이다."""

    current: CopyVersionReport | None
    building: CopyVersionReport | None

    @property
    def versions(self) -> tuple[CopyVersionReport, ...]:
        """있는 것만, 현재 버전부터."""
        return tuple(each for each in (self.current, self.building) if each is not None)


@dataclass(frozen=True, slots=True)
class KnowledgeBaseReport:
    """`chunk_count`는 현재 버전에 든 조각의 수(현재 버전이 없으면 0)이고, `numbers`는 그
    지식베이스의 색인 버전마다의 번호다. 번호는 버전을 만든 시각의 차례로 1부터 세고, 물러난 버전의
    줄은 지워지지 않아 당겨지지 않는다. `groups`는 든 그룹을 이름 순으로 낸 것이다. 조각 수는
    지식베이스의 그룹 집합에 드는 그룹의 색인 상태에 적힌 조각 수를 더한 값이라, 그룹을 빼 낸 직후
    아직 비우지 못한 조각이 섞이지 않는다. `last_reindex`는 마지막으로 끝난 재색인의 버전이고
    재색인한 적이 없으면 `None`이다. `search_copy`는 진단 묶음만 읽고 그 밖에는 `None`이다."""

    knowledge_base: KnowledgeBase
    document_count: int
    current: IndexVersion | None
    building: BuildProgress | None
    reindex_needed: bool
    reindex_reasons: tuple[ReindexReason, ...]
    chunk_count: int
    numbers: Mapping[UUID, int]
    last_reindex: IndexVersion | None = None
    groups: tuple[KnowledgeBaseGroupLine, ...] = ()
    search_copy: KnowledgeBaseCopy | None = None


@dataclass(frozen=True, slots=True)
class KnowledgeBaseDetail:
    """목록의 칸에 모든 색인 버전(물러난 버전 포함, 최근 순)과 삭제 확인 창이 쓰는 것,
    `reindex_misses`(현재 버전의 목록에 있고 지금도 실패인 문서의 수)와 `copy_progress`(현재 버전
    검색 사본의 진행. 현재 버전이 없으면 `None`)를 더한 것."""

    report: KnowledgeBaseReport
    versions: tuple[IndexVersion, ...]
    deletion: DeletionImpact
    reindex_misses: ReindexMisses
    copy_progress: CopyProgress | None


async def list_knowledge_base_reports(
    unit_of_work: UnitOfWork, compute_elements: ComputeIndexElements
) -> list[KnowledgeBaseReport]:
    async with unit_of_work.begin() as transaction:
        return await _reports(transaction, compute_elements)


async def list_knowledge_base_reports_with_search_copy(
    unit_of_work: UnitOfWork, compute_elements: ComputeIndexElements
) -> list[KnowledgeBaseReport]:
    """살아 있는 버전의 검색 사본까지 읽은 지식베이스 보고(진단 묶음)."""
    async with unit_of_work.begin() as transaction:
        return [
            replace(report, search_copy=await _search_copy(transaction, report))
            for report in await _reports(transaction, compute_elements)
        ]


async def _reports(
    transaction: Transaction, compute_elements: ComputeIndexElements
) -> list[KnowledgeBaseReport]:
    reports: list[KnowledgeBaseReport] = []
    for knowledge_base in await transaction.catalog.list_knowledge_bases():
        versions = await transaction.catalog.list_index_versions(knowledge_base.id)
        reports.append(await _report(transaction, compute_elements, knowledge_base, versions))
    return reports


async def _search_copy(transaction: Transaction, report: KnowledgeBaseReport) -> KnowledgeBaseCopy:
    current, building = report.current, report.building
    return KnowledgeBaseCopy(
        current=(None if current is None else await transaction.index.read_copy_report(current.id)),
        building=(
            None
            if building is None
            else await transaction.index.read_copy_report(building.version.id)
        ),
    )


async def get_knowledge_base_detail(
    unit_of_work: UnitOfWork, compute_elements: ComputeIndexElements, knowledge_base_id: UUID
) -> KnowledgeBaseDetail:
    async with unit_of_work.begin() as transaction:
        knowledge_base = await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id)
        if knowledge_base is None:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        # 번호표와 버전 목록이 한 번 읽은 같은 목록에서 나와야 한다. 두 번 읽으면 그 사이에 재색인이
        # 버전을 하나 만들었을 때 목록에 번호가 없는 버전이 든다.
        versions = tuple(await transaction.catalog.list_index_versions(knowledge_base.id))
        report = await _report(transaction, compute_elements, knowledge_base, versions)
        return KnowledgeBaseDetail(
            report=report,
            reindex_misses=(
                ReindexMisses(searchable=0, missing=0, missing_by_model=0)
                if report.current is None
                else await transaction.index.count_reindex_misses(report.current.id)
            ),
            versions=versions,
            copy_progress=await _current_copy(transaction, report.current),
            deletion=await transaction.evaluation_runs.deletion_impact(
                RunOwner(knowledge_base_id=knowledge_base.id)
            ),
        )


async def _current_copy(
    transaction: Transaction, current: IndexVersion | None
) -> CopyProgress | None:
    if current is None:
        return None
    targets = [
        target
        for target in await transaction.index.list_copy_targets()
        if target.index_version_id == current.id
    ]
    copies = await measure_version_copies(transaction, targets)
    # 현재 버전을 읽은 뒤에 그 버전이 물러나면 살아 있는 버전의 목록에 없다.
    copy = copies.get(current.id)
    return None if copy is None else copy.progress


async def _report(
    transaction: Transaction,
    compute_elements: ComputeIndexElements,
    knowledge_base: KnowledgeBase,
    versions: Sequence[IndexVersion],
) -> KnowledgeBaseReport:
    current = next((v for v in versions if v.status is IndexVersionStatus.CURRENT), None)
    building = next((v for v in versions if v.status is IndexVersionStatus.BUILDING), None)
    wanted = compute_elements(
        knowledge_base.embedding_model, knowledge_base.embedding_dimensions, knowledge_base.chunking
    )
    document_count = await transaction.documents.count_live_documents(knowledge_base.id)
    numbers = version_numbers(versions)
    groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base.id)
    group_ids = [group.id for group in groups]
    documents_by_group = await transaction.documents.count_live_documents_by_group(group_ids)
    chunks_by_group = (
        {}
        if current is None
        else await transaction.index.sum_chunks_by_group(current.id, group_ids)
    )
    return KnowledgeBaseReport(
        knowledge_base=knowledge_base,
        document_count=document_count,
        current=current,
        building=(
            None
            if building is None
            else await _progress(transaction, building, numbers[building.id])
        ),
        reindex_needed=current is None or current.elements != wanted,
        reindex_reasons=reindex_reasons(knowledge_base, current, wanted, document_count),
        chunk_count=sum(chunks_by_group.values()),
        numbers=numbers,
        last_reindex=_last_reindex(versions),
        groups=tuple(
            KnowledgeBaseGroupLine(
                group=group,
                document_count=documents_by_group.get(group.id, 0),
                chunk_count=chunks_by_group.get(group.id, 0),
            )
            for group in groups
        ),
    )


def reindex_reasons(
    knowledge_base: KnowledgeBase,
    current: IndexVersion | None,
    wanted: IndexElements,
    document_count: int,
) -> tuple[ReindexReason, ...]:
    """지식베이스를 다시 색인해야 하는 까닭. 색인 버전에 이미 적힌 설정과 해시와 버전으로 가르고
    새 칸이나 표를 더하지 않는다. 필요 없으면 빈 튜플이다.

    조각 나누기 설정이 다르면 해시도 다르지만 까닭은 설정 쪽 하나다. 설정은 같은데 해시만 다르면
    조각 나누기의 구현이나 문장을 나누는 분석기가 달라진 것이다(`chunker_changed`). 현재 버전이
    없을 때는 지워지지 않은 문서가 하나라도 있어야 `no_current_version`을 낸다. 문서가 없으면
    다시 색인할 것이 없다. 반환 차례는 `ReindexReason`의 선언 순서다."""
    if current is None:
        return (ReindexReason.NO_CURRENT_VERSION,) if document_count > 0 else ()
    settings_changed = current.chunking != knowledge_base.chunking
    found = {
        ReindexReason.EMBEDDING_CHANGED: (
            current.embedding_model != wanted.embedding_model
            or current.embedding_dimensions != wanted.embedding_dimensions
        ),
        ReindexReason.CHUNKING_SETTINGS_CHANGED: settings_changed,
        ReindexReason.CHUNKER_CHANGED: (
            not settings_changed and current.chunking_hash != wanted.chunking_hash
        ),
        ReindexReason.TOKENIZER_CHANGED: current.tokenizer_version != wanted.tokenizer_version,
        ReindexReason.SCHEMA_CHANGED: current.schema_version != wanted.schema_version,
    }
    return tuple(reason for reason in ReindexReason if found.get(reason, False))


def version_numbers(versions: Sequence[IndexVersion]) -> dict[UUID, int]:
    """버전을 만든 시각의 차례로 1부터 센 번호. 시각이 같으면 식별자(UUIDv7, 시간순) 차례다."""
    ordered = sorted(versions, key=lambda version: (version.created_at, version.id))
    return {version.id: number for number, version in enumerate(ordered, start=1)}


def _last_reindex(versions: Sequence[IndexVersion]) -> IndexVersion | None:
    """마지막으로 끝난 재색인의 버전. 만든 차례(식별자 UUIDv7)로 고른다. 번호의 차례인 요청 시각은
    지식베이스를 잠그기 전에 받아, 나중에 만든 버전이 더 작은 번호를 받을 수 있다. 화면의 재색인
    기록 표도 식별자 차례다. 가장 먼저 만든 버전은 첫 색인이라 재색인이 아니고, 만드는 중인 버전은
    아직 끝나지 않았다."""
    first = min((version.id for version in versions), default=None)
    finished = (
        version
        for version in versions
        if version.id != first and version.status is not IndexVersionStatus.BUILDING
    )
    return max(finished, key=lambda version: version.id, default=None)


async def _progress(transaction: Transaction, version: IndexVersion, number: int) -> BuildProgress:
    counts = await transaction.index.count_progress_states(version.id)
    return BuildProgress(
        version=version,
        number=number,
        pending=counts.get(IndexStateStatus.PENDING, 0),
        indexed=counts.get(IndexStateStatus.INDEXED, 0),
        failed=counts.get(IndexStateStatus.FAILED, 0),
    )
