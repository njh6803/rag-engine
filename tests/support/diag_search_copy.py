"""진단 묶음의 시험이 쓰는 검색 사본의 가짜(qdrant-search 23). Qdrant에 물어 본 답만 정해 둔다.

진단 묶음은 사본의 일 가운데 물어 보는 일(`probe`)만 부른다. 다른 일을 부르면
`UnreachedSearchCopy`처럼 시험이 실패한다. 진짜 Qdrant의 답을 읽는 것은
`tests/adapters/test_qdrant_probe.py`가 본다.
"""

from typing import Final

from tests.support.search_copy import UnreachedSearchCopy

from rag_engine.domain.search_copy import CopyStoreProbe

HEALTHY_PROBE: Final = CopyStoreProbe(
    host="qdrant", port=6333, failure=None, unreachable_reason=None, version="1.20.0"
)


class ProbedSearchCopy(UnreachedSearchCopy):
    def __init__(self, probe: CopyStoreProbe = HEALTHY_PROBE) -> None:
        self._answer = probe
        self.limits: list[float] = []

    async def probe(self, *, limit_seconds: float) -> CopyStoreProbe:
        self.limits.append(limit_seconds)
        return self._answer
