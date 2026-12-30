"""제품 코드로 다 채운 검색 사본을 조각 표와 견주는 시간을 잰다(qdrant-search 12).

`fill/fill_time.py`가 만든 데이터베이스와 컬렉션을 그대로 쓴다. 조각 100,000개의 세 모양(`per20`,
`single`, `per2000`)마다 `prepare`와 `fill`을 먼저 돌린다. 여기서는 그 사본을 작업자가 뜰 때와 정리
작업이 부르는 `check_copies`로 견준다. 어긋난 것이 없는 때를 세 번 잰 뒤, 문서의 1%(적어도 1건)를
조각 표에서만 갱신일을 바꿔 놓고 견줘 표시를 남기는 시간을 한 번 잰다. 바꾼 갱신일은 끝에 되돌리고
표시도 지운다.

쓰는 법: compare_time.py <per20|single|per2000>
환경 변수는 `fill/fill_time.py`와 같다(PROBE_POSTGRES_URL, PROBE_QDRANT_URL, PROBE_QDRANT_API_KEY).
"""

import asyncio
import os
import sys
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fill"))

from fill_time import database_url

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app.check_copies import check_copies

_CLEAN_RUNS = 3
_CHANGE = """
UPDATE chunks SET updated_at = updated_at + %(by)s * interval '1 second'
WHERE document_id IN (SELECT id FROM documents ORDER BY id LIMIT %(documents)s)
"""


async def compare(
    case: str, unit_of_work: PostgresUnitOfWork, search_copy: QdrantSearchCopy
) -> str:
    began, cpu = time.perf_counter(), time.process_time()
    check = await check_copies(unit_of_work, search_copy, stopping=lambda: False)
    seconds, spent = time.perf_counter() - began, time.process_time() - cpu
    assert not check.failures, check.failures
    (compared,) = check.compared
    return (
        f"{case} 조각 {compared.chunks:,}개, 표시를 남긴 문서 {compared.documents:,}건:"
        f" {seconds:.1f}초, 이 프로세스의 CPU {spent:.1f}초"
    )


async def run(case: str) -> None:
    url = database_url(case)
    engine = create_engine(url)
    search_copy = QdrantSearchCopy(
        os.environ["PROBE_QDRANT_URL"], os.environ["PROBE_QDRANT_API_KEY"], f"fill_{case}"
    )
    unit_of_work = PostgresUnitOfWork(engine)
    try:
        for _ in range(_CLEAN_RUNS):
            print(await compare(case, unit_of_work, search_copy), flush=True)
        with psycopg.connect(url, autocommit=True) as connection:
            row = connection.execute("SELECT count(*) FROM documents").fetchone()
            assert row is not None
            changed = max(1, row[0] // 100)
            connection.execute(_CHANGE, {"by": 1, "documents": changed})
            try:
                print(await compare(case, unit_of_work, search_copy), flush=True)
            finally:
                connection.execute(_CHANGE, {"by": -1, "documents": changed})
                connection.execute("DELETE FROM search_copy_marks")
    finally:
        await search_copy.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1]))
