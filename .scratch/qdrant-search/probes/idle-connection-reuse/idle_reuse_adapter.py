"""`idle_reuse.py`의 5초 조건을 제품의 Qdrant 어댑터(`QdrantSearchCopy`)로 밟는다.

시험용 Qdrant(127.0.0.1:56333, `compose.test.yml`)가 떠 있어야 한다. 간격과
요청(`GET /collections`)은 `idle_reuse.py`와 같고, 클라이언트의 설정은 어댑터의 것을 그대로 쓴다.
그래서 고치기 전과 뒤의 코드에서 돌리면 어댑터의 변경이 견줘진다.

    uv run python .scratch/qdrant-search/probes/idle-connection-reuse/idle_reuse_adapter.py <회차>
"""

import asyncio
import io
import sys

import httpx

from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.domain.errors import SearchCopyError

URL = "http://127.0.0.1:56333"
KEY = "rag-test-qdrant-key"


async def probe(gap: float, rounds: int) -> int:
    """간격 하나에서 난 실패의 수."""
    failures = 0
    search_copy = QdrantSearchCopy(URL, KEY, "idle-reuse-probe")
    try:
        # `check_access`는 제한이 1초라, 어댑터 여럿을 만드는 동안 SSL 컨텍스트를 짓느라 루프가
        # 멈추면 첫 요청이 시간 초과가 난다. 같은 요청을 보내고 제한이 긴 쪽을 쓴다.
        await search_copy.list_collections()
        for _ in range(rounds):
            await asyncio.sleep(gap)
            try:
                await search_copy.list_collections()
            except SearchCopyError:
                failures += 1
    finally:
        await search_copy.aclose()
    return failures


async def main() -> None:
    # Windows에서 파일로 돌리면 줄 끝이 CRLF가 된다. 저장소는 LF만 쓴다.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    rounds = int(sys.argv[1])
    async with httpx.AsyncClient(trust_env=False) as client:
        version = (await client.get(f"{URL}/", headers={"api-key": KEY})).json()["version"]
    gaps = [4.980 + step * 0.002 for step in range(21)]
    found = await asyncio.gather(*(probe(gap, rounds) for gap in gaps))
    print(f"httpx {httpx.__version__}, Qdrant {version}, 어댑터 QdrantSearchCopy")
    for gap, failures in zip(gaps, found, strict=True):
        print(f"간격 {gap:.3f}초: 실패 {failures}/{rounds}")
    print(f"합계 실패 {sum(found)}/{rounds * len(gaps)}")


asyncio.run(main())
