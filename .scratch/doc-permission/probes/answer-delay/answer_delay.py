"""제품의 Qdrant 어댑터로 후보를 물을 때, 받는 후보의 수에 따라 40ms쯤 더 걸리는 구간이 있는지 잰다.

볼 수 있는 조각이 적은 요청자는 받는 후보도 적다. 그 답의 크기가 어떤 구간에 들면 느려지는 것을
`filter-recall`을 재다가 봤다. 제품의 어댑터(`QdrantSearchCopy`)를 그대로 불러 같은 일이 생기는지
보고, 답을 압축하지 말라는 머리(`accept-encoding: identity`)를 더하면 없어지는지 본다.

쓰는 법: uv run python answer_delay.py
환경 변수: PROBE_QDRANT_URL, PROBE_VECTORS(`filter-recall`의 fill이 적은 .npz의 경로)
"""

import asyncio
import os
import statistics
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

import httpx
import numpy as np

from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.domain.entities import SearchFilter
from rag_engine.domain.search_copy import CopyChunk, CopyQuery

SIZES = (1, 5, 10, 15, 20, 25, 30, 35, 40, 50, 75, 100)
ASKS, CANDIDATES = 20, 50
loaded = np.load(os.environ["PROBE_VECTORS"])


def vector(row: np.ndarray) -> tuple[float, ...]:
    """임베딩 서버가 보내는 것처럼 float32를 가장 짧게 적은 글에서 읽은 값."""
    return tuple(float(str(x)) for x in row)


async def fill(copy: QdrantSearchCopy, copy_id: UUID) -> dict[int, UUID]:
    """조각이 저마다 `SIZES`의 수만큼 든 그룹을 만든다. 조각마다 낱말 하나가 같다."""
    await copy.create_collection(copy_id, loaded["vectors"].shape[1])
    groups = {size: uuid4() for size in SIZES}
    now, at = datetime.now(UTC), 0
    chunks: list[CopyChunk] = []
    for size, group in groups.items():
        for _ in range(size):
            words = {"문서": 1, f"낱말{at}": 2}
            chunks.append(
                CopyChunk(uuid4(), uuid4(), group, now, vector(loaded["vectors"][at]), words)
            )
            at += 1
    await copy.upsert_chunks(copy_id, chunks)
    return groups


async def measure(copy: QdrantSearchCopy, copy_id: UUID, groups: dict[int, UUID]) -> None:
    for size, group in groups.items():
        took, vectors, words = [], 0, 0
        for at in range(ASKS):
            query = CopyQuery(
                vector=vector(loaded["queries"][at]),
                words=("문서",),
                candidates=CANDIDATES,
                filter=SearchFilter(group_ids=(group,)),
            )
            began = time.perf_counter()
            found = await copy.search_candidates(copy_id, query, limit_seconds=10)
            took.append((time.perf_counter() - began) * 1000)
            vectors, words = len(found.by_vector), len(found.by_words)
        print(
            f"  볼 수 있는 조각 {size}개(벡터 후보 {vectors}개, 낱말 후보 {words}개): 가운데값"
            f" {statistics.median(took):.1f}ms, 가장 느린 것 {max(took):.1f}ms"
        )


async def main() -> None:
    copy, copy_id = QdrantSearchCopy(os.environ["PROBE_QDRANT_URL"], "none", "probe"), uuid4()
    print("httpx", httpx.__version__, "Qdrant", end=" ")
    print(httpx.get(os.environ["PROBE_QDRANT_URL"], trust_env=False).json()["version"])
    try:
        groups = await fill(copy, copy_id)
        print("제품의 어댑터 그대로")
        await measure(copy, copy_id, groups)
        copy._client.headers["accept-encoding"] = "identity"
        print("답을 압축하지 말라는 머리를 더함")
        await measure(copy, copy_id, groups)
    finally:
        await copy.delete_collection(copy_id)
        await copy.aclose()


asyncio.run(main())
