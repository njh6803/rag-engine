"""재색인 기록에 적을 값을 짓는다(qdrant-search 명세 "재색인 기록과 새 조각을 만들지 못한 문서").

재색인을 시작하는 작업 단위(`reindex.start_reindex`)가 까닭과 바뀐 청킹 칸을, 버전을 바꾸거나 물리는
작업 단위(`version_switch.check_version_switch`)가 실패의 두 수와 가장 많은 오류 코드를 적는다.
"""

from collections.abc import Sequence

from rag_engine.domain.entities import ChunkingConfig, ChunkingField, FailureTally, FailureTotals
from rag_engine.domain.errors import ErrorCode


def changed_chunking_fields(
    before: ChunkingConfig, after: ChunkingConfig
) -> tuple[ChunkingField, ...]:
    """두 청킹 설정에서 값이 다른 칸의 이름. 차례는 `ChunkingField`의 선언 순서다."""
    changed = {
        ChunkingField.STRATEGY: before.strategy != after.strategy,
        ChunkingField.MAX_TOKENS: before.max_tokens != after.max_tokens,
        ChunkingField.OVERLAP_TOKENS: before.overlap_tokens != after.overlap_tokens,
    }
    return tuple(field for field in ChunkingField if changed[field])


def failure_totals(tallies: Sequence[FailureTally]) -> FailureTotals:
    """묶음을 더해 실패의 두 수를 내고 가장 많은 오류 코드를 고른다. 수가 같으면 코드 이름의 차례로
    앞선 것이다."""
    by_code: dict[ErrorCode, int] = {}
    for tally in tallies:
        if tally.error_code is not None:
            by_code[tally.error_code] = by_code.get(tally.error_code, 0) + tally.count
    return FailureTotals(
        searchable=sum(tally.count for tally in tallies if tally.searchable),
        missing=sum(tally.count for tally in tallies if not tally.searchable),
        top_code=min(by_code, key=lambda code: (-by_code[code], code), default=None),
    )
