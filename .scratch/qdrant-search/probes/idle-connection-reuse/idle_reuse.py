"""쉬었던 연결을 다시 쓸 때 Qdrant 요청이 실패하는지 본다.

평가용 Qdrant(127.0.0.1:56334)가 떠 있어야 한다. `compose.eval.yml`이나
`.scratch/search-eval/probes/tei-gpu/compose-gpu.yml`이 띄운다. 앞 요청과 일정한 간격(4.980~5.020초,
2밀리초씩)을 두고 `GET /collections`를 다시 보낸다. 간격마다 클라이언트를 따로 두어 한꺼번에 돈다.

    uv run python .scratch/qdrant-search/probes/idle-connection-reuse/idle_reuse.py <회차> [<초>]

<초>는 httpx가 쉬는 연결을 간직하는 시간(`keepalive_expiry`)이다. 적지 않으면 httpx의 기본값 5초다.
"""

import asyncio
import sys
from collections import Counter

import httpx

URL = "http://127.0.0.1:56334"
KEY = "rag-eval-qdrant-key"


async def probe(gap: float, rounds: int, limits: httpx.Limits) -> Counter[str]:
    """간격 하나에서 난 실패를 예외의 글마다 센다."""
    failures: Counter[str] = Counter()
    async with httpx.AsyncClient(
        base_url=URL,
        headers={"api-key": KEY, "accept-encoding": "identity"},
        trust_env=False,
        limits=limits,
    ) as client:
        (await client.get("/collections")).raise_for_status()
        for _ in range(rounds):
            await asyncio.sleep(gap)
            try:
                (await client.get("/collections")).raise_for_status()
            except httpx.TransportError as error:
                failures[f"{type(error).__name__}: {error}"] += 1
    return failures


async def main() -> None:
    rounds = int(sys.argv[1])
    expiry = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
    limits = httpx.Limits(
        max_connections=100, max_keepalive_connections=20, keepalive_expiry=expiry
    )
    async with httpx.AsyncClient(trust_env=False) as client:
        version = (await client.get(f"{URL}/", headers={"api-key": KEY})).json()["version"]
    gaps = [4.980 + step * 0.002 for step in range(21)]
    found = await asyncio.gather(*(probe(gap, rounds, limits) for gap in gaps))
    print(f"httpx {httpx.__version__}, Qdrant {version}, keepalive_expiry={expiry}")
    for gap, failures in zip(gaps, found, strict=True):
        print(f"간격 {gap:.3f}초: 실패 {failures.total()}/{rounds}")
    total: Counter[str] = sum(found, Counter())
    print(f"합계 실패 {total.total()}/{rounds * len(gaps)}")
    for name, count in total.items():
        print(f"  {count}번 {name}")


asyncio.run(main())
