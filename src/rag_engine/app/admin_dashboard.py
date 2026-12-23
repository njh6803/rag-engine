"""대시보드 집계의 유스케이스(admin 명세 "화면이 쓰는 조회", 스토리 28, 30).

문서는 임시 삭제하지 않은 것을 화면의 문서 상태(`overall_status`)로 센다. 조각은 지식베이스마다 현재
버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수(색인 상태에 적힌 수)의 합이고, 만드는 중인
버전과 물러난 버전의 조각은 세지 않는다. 검색 지연은 최근 24시간의
건수와 전체 시간의 p50, p95다(`SearchTimingStore`가 요청할 때 계산한다). 원천 표와 색인 칸은 이
집계가 아니라 이미 있는 원천 목록과 지식베이스 목록으로 그린다.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from rag_engine.domain.entities import DocumentQuery, OverallStatus, SearchLatency
from rag_engine.domain.ports import SearchTimingStore, UnitOfWork

SEARCH_LATENCY_WINDOW: Final = timedelta(hours=24)
_COUNTED: Final = (
    OverallStatus.WAITING,
    OverallStatus.INGESTING,
    OverallStatus.INDEXED,
    OverallStatus.NO_KNOWLEDGE_BASE,
    OverallStatus.SKIPPED,
    OverallStatus.FAILED,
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
class DashboardReport:
    documents: DocumentTotals
    chunks: int
    search_latency: SearchLatency
    window_hours: int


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
        chunks = 0
        for knowledge_base in await transaction.catalog.list_knowledge_bases():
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
            total=sum(counts.values()),
            waiting=counts[OverallStatus.WAITING],
            ingesting=counts[OverallStatus.INGESTING],
            indexed=counts[OverallStatus.INDEXED],
            no_knowledge_base=counts[OverallStatus.NO_KNOWLEDGE_BASE],
            skipped=counts[OverallStatus.SKIPPED],
            failed=counts[OverallStatus.FAILED],
        ),
        chunks=chunks,
        search_latency=latency,
        window_hours=int(SEARCH_LATENCY_WINDOW.total_seconds() // 3600),
    )
