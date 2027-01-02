"""검색 사본을 채우는 진행을 읽는다(qdrant-search 명세 "화면: 대시보드", "화면: 지식베이스").

진행을 적는 칸은 없고 읽을 때 센다. 전체는 그 버전의 조각 수이고 남은 것은 반영 대기 표시가
있는 문서의 조각 수다(쓸 수 있는 사본은 모두 채운 것으로 센다). 대시보드와 지식베이스 하나의 조회가
함께 쓴다.
"""

from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from rag_engine.domain.ports import Transaction
from rag_engine.domain.search_copy import CopyProgress, CopyTarget, FillChunks, measure_copy

_NO_CHUNKS = FillChunks(total=0, left_to_fill=0)


@dataclass(frozen=True, slots=True)
class VersionCopy:
    """살아 있는 색인 버전 하나의 사본과 그 진행."""

    target: CopyTarget
    progress: CopyProgress


async def measure_version_copies(
    transaction: Transaction, targets: Collection[CopyTarget]
) -> dict[UUID, VersionCopy]:
    """`targets`의 버전마다의 진행을 색인 버전 UUID로 묶어 낸다."""
    counts = await transaction.index.count_fill_chunks(
        [target.index_version_id for target in targets]
    )
    return {
        target.index_version_id: VersionCopy(
            target, measure_copy(target, counts.get(target.index_version_id, _NO_CHUNKS))
        )
        for target in targets
    }
