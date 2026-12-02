"""지식베이스 관리 조회의 유스케이스(명세 "관리 API"의 지식베이스 목록과 조회, 스토리 33).

지식베이스마다 이름, 설명, 문서 수, 현재 색인 판, "재색인 필요", 건설 중인 판의 진행을 낸다.
"재색인 필요"는 지식베이스의 지금 설정에서 계산한 판 요소 넷이 현재 판의 넷과 다른가로 정한다
(ADR 0008). 현재 판이 아직 없으면 필요하다. 진행은 건설 중인 판의 색인 상태 표를 상태마다 세어 낸다.
조회는 토큰의 지식베이스 범위를 보지 않는다. 관리 API는 `admin` 토큰의 몫이다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from rag_engine.domain.entities import (
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import ComputeIndexElements, Transaction, UnitOfWork


@dataclass(frozen=True, slots=True)
class BuildProgress:
    """건설 중인 판에서 문서의 색인 상태를 센 값. `total`은 색인 상태 행의 수다. 재색인을 시작한
    뒤에 지식베이스에 든 문서는 색인 상태가 없어 세지 않는다."""

    version: IndexVersion
    pending: int
    indexed: int
    failed: int

    @property
    def total(self) -> int:
        return self.pending + self.indexed + self.failed


@dataclass(frozen=True, slots=True)
class KnowledgeBaseReport:
    """`chunk_count`는 현재 판에 든 조각의 수(현재 판이 없으면 0)이고, `numbers`는 그 지식베이스의
    색인 판마다의 번호다. 번호는 판을 만든 시각의 차례로 1부터 세고, 물러난 판의 줄은 지워지지
    않아 당겨지지 않는다."""

    knowledge_base: KnowledgeBase
    document_count: int
    current: IndexVersion | None
    building: BuildProgress | None
    reindex_needed: bool
    chunk_count: int
    numbers: Mapping[UUID, int]


@dataclass(frozen=True, slots=True)
class KnowledgeBaseDetail:
    """목록의 칸에 모든 색인 판(물러난 판 포함, 최근 순)을 더한 것."""

    report: KnowledgeBaseReport
    versions: tuple[IndexVersion, ...]


async def list_knowledge_base_reports(
    unit_of_work: UnitOfWork, compute_elements: ComputeIndexElements
) -> list[KnowledgeBaseReport]:
    async with unit_of_work.begin() as transaction:
        reports: list[KnowledgeBaseReport] = []
        for knowledge_base in await transaction.catalog.list_knowledge_bases():
            versions = await transaction.catalog.list_index_versions(knowledge_base.id)
            reports.append(await _report(transaction, compute_elements, knowledge_base, versions))
        return reports


async def get_knowledge_base_detail(
    unit_of_work: UnitOfWork, compute_elements: ComputeIndexElements, name: str
) -> KnowledgeBaseDetail:
    async with unit_of_work.begin() as transaction:
        knowledge_base = await transaction.catalog.get_knowledge_base(name)
        if knowledge_base is None:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        # 번호표와 판 목록이 한 번 읽은 같은 목록에서 나와야 한다. 두 번 읽으면 그 사이에 재색인이
        # 판을 하나 만들었을 때 목록에 번호가 없는 판이 든다.
        versions = tuple(await transaction.catalog.list_index_versions(knowledge_base.id))
        return KnowledgeBaseDetail(
            report=await _report(transaction, compute_elements, knowledge_base, versions),
            versions=versions,
        )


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
    return KnowledgeBaseReport(
        knowledge_base=knowledge_base,
        document_count=await transaction.documents.count_live_documents(knowledge_base.id),
        current=current,
        building=None if building is None else await _progress(transaction, building),
        reindex_needed=current is None or current.elements != wanted,
        chunk_count=(
            0 if current is None else await transaction.index.count_version_chunks(current.id)
        ),
        numbers=_numbers(versions),
    )


def _numbers(versions: Sequence[IndexVersion]) -> dict[UUID, int]:
    """판을 만든 시각의 차례로 1부터 센 번호. 시각이 같으면 식별자(UUIDv7, 시간순) 차례다."""
    ordered = sorted(versions, key=lambda version: (version.created_at, version.id))
    return {version.id: number for number, version in enumerate(ordered, start=1)}


async def _progress(transaction: Transaction, version: IndexVersion) -> BuildProgress:
    counts = await transaction.index.count_states(version.id)
    return BuildProgress(
        version=version,
        pending=counts.get(IndexStateStatus.PENDING, 0),
        indexed=counts.get(IndexStateStatus.INDEXED, 0),
        failed=counts.get(IndexStateStatus.FAILED, 0),
    )
