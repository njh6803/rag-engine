"""대시보드 집계의 유스케이스(admin 명세 "화면이 쓰는 조회", 스토리 28, 30).

문서는 임시 삭제하지 않은 것을 화면의 문서 상태(`overall_status`)로 센다. 조각은 지식베이스마다 현재
버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수(색인 상태에 적힌 수)의 합이고, 만드는 중인
버전과 물러난 버전의 조각은 세지 않는다. 검색 지연은 최근 24시간의
건수와 전체 시간의 p50, p95다(`SearchTimingStore`가 요청할 때 계산한다). 원천 표와 색인 칸은 이
집계가 아니라 이미 있는 원천 목록과 지식베이스 목록으로 그린다.

실패한 문서는 검색되는 것과 검색되지 않는 것, 까닭(오류 코드)마다의 수를 함께 낸다(qdrant-search
명세 "화면: 대시보드", 티켓 06). 문서 수의 `failed`는 그 집계의 합이라 두 수의 합과 어긋나지
않는다.

검색 사본을 채우고 있으면 지식베이스마다의 진행을 함께 낸다(같은 명세 "화면: 대시보드", 티켓 20).
채우는 중이거나 기다리는 지식베이스와, 지금 채우는 것 가운데 가장 먼저 시작한 때보다 뒤에 다 채운
지식베이스다. 조각이 없는 지식베이스와 만드는 중인 색인 버전의 사본(재색인의 진행 줄이 보인다)은
넣지 않는다.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from rag_engine.app.copy_progress import VersionCopy, measure_version_copies
from rag_engine.domain.entities import (
    DocumentQuery,
    FailedDocumentTally,
    KnowledgeBase,
    OverallStatus,
    SearchLatency,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import SearchTimingStore, Transaction, UnitOfWork
from rag_engine.domain.search_copy import (
    SEARCH_COPY_FORMAT_VERSION,
    CopyProgress,
    CopyReadiness,
)

SEARCH_LATENCY_WINDOW: Final = timedelta(hours=24)
# 까닭을 하나씩 보이는 수. 나머지는 가짓수와 문서 수로 묶는다.
LISTED_REASONS: Final = 5
_COUNTED: Final = (
    OverallStatus.WAITING,
    OverallStatus.INGESTING,
    OverallStatus.INDEXED,
    OverallStatus.NO_KNOWLEDGE_BASE,
    OverallStatus.SKIPPED,
)


@dataclass(frozen=True, slots=True)
class DocumentTotals:
    """임시 삭제하지 않은 문서를 화면의 문서 상태로 센 값. `total`은 여섯의 합이다."""

    total: int
    waiting: int
    ingesting: int
    indexed: int
    no_knowledge_base: int
    skipped: int
    failed: int


@dataclass(frozen=True, slots=True)
class FailureReason:
    error_code: ErrorCode
    documents: int


@dataclass(frozen=True, slots=True)
class FailedDocuments:
    """실패한 문서를 한 번씩 센 값. `searchable`은 앞서 만든 조각으로든 지금 조각으로든 계속
    검색되는 문서이고 `not_searchable`은 한 지식베이스에서라도 조각이 없거나 볼 버전이 없는
    문서다. `not_searchable_all_by_model`은 검색되지 않는 문서가 있고 모두 임베딩 모델을 바꾼
    재색인 때문이라는 뜻이다. `reasons`는 많은 까닭부터(같으면 코드 이름의 차례)
    `LISTED_REASONS`가지이고 나머지의 가짓수가 `other_reasons`, 문서 수가 `other_documents`다."""

    searchable: int
    not_searchable: int
    not_searchable_all_by_model: bool
    reasons: tuple[FailureReason, ...]
    other_reasons: int
    other_documents: int


@dataclass(frozen=True, slots=True)
class PreparingKnowledgeBase:
    """지식베이스 하나의 현재 색인 버전 사본의 진행."""

    knowledge_base_id: UUID
    name: str
    progress: CopyProgress


@dataclass(frozen=True, slots=True)
class DashboardReport:
    documents: DocumentTotals
    chunks: int
    search_latency: SearchLatency
    window_hours: int
    failed_documents: FailedDocuments
    preparing: tuple[PreparingKnowledgeBase, ...]


async def read_dashboard(
    unit_of_work: UnitOfWork, timings: SearchTimingStore, now: datetime
) -> DashboardReport:
    async with unit_of_work.begin() as transaction:
        counts = {
            status: await transaction.documents.count_documents(
                DocumentQuery(
                    state=None,
                    group_id=None,
                    key=None,
                    limit=0,
                    after=None,
                    overall_statuses=(status,),
                )
            )
            for status in _COUNTED
        }
        failed = _summarize_failures(await transaction.index.tally_failed_documents())
        failed_total = failed.searchable + failed.not_searchable
        chunks = 0
        knowledge_bases = await transaction.catalog.list_knowledge_bases()
        preparing = await _preparing(transaction, knowledge_bases)
        for knowledge_base in knowledge_bases:
            current_id = knowledge_base.current_index_version_id
            if current_id is not None:
                groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base.id)
                by_group = await transaction.index.sum_chunks_by_group(
                    current_id, [group.id for group in groups]
                )
                chunks += sum(by_group.values())
    latency = await timings.summarize(now - SEARCH_LATENCY_WINDOW, now)
    return DashboardReport(
        documents=DocumentTotals(
            total=sum(counts.values()) + failed_total,
            waiting=counts[OverallStatus.WAITING],
            ingesting=counts[OverallStatus.INGESTING],
            indexed=counts[OverallStatus.INDEXED],
            no_knowledge_base=counts[OverallStatus.NO_KNOWLEDGE_BASE],
            skipped=counts[OverallStatus.SKIPPED],
            failed=failed_total,
        ),
        chunks=chunks,
        search_latency=latency,
        window_hours=int(SEARCH_LATENCY_WINDOW.total_seconds() // 3600),
        failed_documents=failed,
        preparing=preparing,
    )


async def _preparing(
    transaction: Transaction, knowledge_bases: Sequence[KnowledgeBase]
) -> tuple[PreparingKnowledgeBase, ...]:
    """지식베이스 목록의 차례를 지킨다. 현재 버전의 사본이 모두 쓸 수 있으면 조각을 세지
    않는다."""
    targets = {
        target.index_version_id: target for target in await transaction.index.list_copy_targets()
    }
    current = [
        (knowledge_base, target)
        for knowledge_base in knowledge_bases
        if knowledge_base.current_index_version_id is not None
        and (target := targets.get(knowledge_base.current_index_version_id)) is not None
    ]
    if all(target.usable_copy_id is not None for _, target in current):
        return ()
    copies = await measure_version_copies(transaction, [target for _, target in current])
    measured = [
        (knowledge_base, copies[target.index_version_id])
        for knowledge_base, target in current
        if copies[target.index_version_id].progress.total_chunks > 0
    ]
    pending = [copy for _, copy in measured if copy.progress.state is not CopyReadiness.READY]
    if not pending:
        return ()
    started = min(
        (
            copy.target.fill_started_at
            for copy in pending
            if copy.target.fill_started_at is not None
            and copy.target.format_version == SEARCH_COPY_FORMAT_VERSION
        ),
        default=None,
    )
    return tuple(
        PreparingKnowledgeBase(knowledge_base.id, knowledge_base.name, copy.progress)
        for knowledge_base, copy in measured
        if copy.progress.state is not CopyReadiness.READY or _filled_after(copy, started)
    )


def _filled_after(copy: VersionCopy, started: datetime | None) -> bool:
    return (
        started is not None
        and copy.target.filled_at is not None
        and copy.target.filled_at > started
    )


def _summarize_failures(tallies: Sequence[FailedDocumentTally]) -> FailedDocuments:
    by_code: Counter[ErrorCode] = Counter()
    for tally in tallies:
        by_code[tally.error_code] += tally.documents
    ordered = sorted(by_code.items(), key=lambda item: (-item[1], item[0].value))
    listed, others = ordered[:LISTED_REASONS], ordered[LISTED_REASONS:]
    missing = [tally for tally in tallies if not tally.searchable]
    return FailedDocuments(
        searchable=sum(tally.documents for tally in tallies if tally.searchable),
        not_searchable=sum(tally.documents for tally in missing),
        not_searchable_all_by_model=bool(missing) and all(tally.by_model for tally in missing),
        reasons=tuple(FailureReason(code, documents) for code, documents in listed),
        other_reasons=len(others),
        other_documents=sum(documents for _, documents in others),
    )
