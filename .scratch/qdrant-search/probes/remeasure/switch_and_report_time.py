"""전환 검사가 표시 하나를 지울 때마다 드는 시간과, 진단 묶음이 사본의 현황을 읽는 시간을 잰다
(qdrant-search 24. 티켓 14의 PR 직전 리뷰와 티켓 23의 PR 직전 리뷰가 넘긴 것).

데이터베이스는 조각 하나짜리 문서를 두고(`fill/fill_time.py`의 `single` 모양), 같은 문서의 조각을
만드는 중인 버전에도 두고, 색인 상태를 모두 `indexed`로 적는다. Qdrant는 쓰지 않는다. 표시는 SQL로
넣는다.

전환 검사: 표시가 하나라도 남은 만드는 중인 버전에서 `check_version_switch`를 돌린다. 지식베이스
행을 잠그고 색인 상태를 모두 센 뒤 사본이 따라왔는지 본다. 그 가운데 색인 상태를 세는 것과 사본이
따라왔는지 보는 것을 따로도 잰다. 그리고 남은 표시가 모두 '값이 잘못됨'일 때 사본이 따라왔는지 보는
시간을 잰다(거절을 적을 때마다 도는 검사).

진단 묶음: `read_copy_report`를 현재 버전에서 표시가 없을 때, 문서 수만큼 있을 때 잰다.

쓰는 법: switch_and_report_time.py <문서 수>
환경 변수: PROBE_POSTGRES_URL(데이터베이스를 만들 수 있는 주소, 이름 없이 `.../postgres`)
"""

import asyncio
import statistics
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fill"))

import fill_time

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import IndexVersion, IndexVersionStatus
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION

RUNS = 20

_BUILDING_CHUNKS = """
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
  embedding, keywords, source_content_hash, group_id, updated_at)
SELECT gen_random_uuid(), document_id, %(building)s, ordinal, text, token_count, location,
  embedding, keywords, source_content_hash, group_id, updated_at
FROM chunks WHERE index_version_id = %(current)s
"""
_STATES = """
INSERT INTO document_index_states (document_id, index_version_id, status, chunk_count,
  built_content_hash, updated_at)
SELECT id, %(building)s, 'indexed', 1, content_hash, now() FROM documents
"""
_COPIES = """
INSERT INTO search_copies (index_version_id, copy_id, format_version, fill_started_at,
  collection_created_at, filled_at)
VALUES (%(version)s, gen_random_uuid(), %(format)s, now(), now(), now())
"""
_MARKS = """
INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,
  left_by_chunk_change, first_marked_at, failure_code, failed_at)
SELECT id, %(version)s, %(filling)s, true, now(), %(failure)s::text,
  CASE WHEN %(failure)s::text IS NULL THEN NULL ELSE now() END
FROM documents ORDER BY id LIMIT %(count)s
"""


async def timed(
    unit_of_work: PostgresUnitOfWork, work: Callable[[Transaction], Awaitable[object]]
) -> str:
    times: list[float] = []
    for _ in range(RUNS):
        began = time.perf_counter()
        async with unit_of_work.begin() as transaction:
            await work(transaction)
        times.append((time.perf_counter() - began) * 1000)
    return f"가운데값 {statistics.median(times):.1f}ms, 가장 긴 것 {max(times):.1f}ms"


def set_marks(url: str, version: object, count: int, *, failure: str | None, filling: bool) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "DELETE FROM search_copy_marks WHERE index_version_id = %(version)s",
            {"version": version},
        )
        connection.execute(
            _MARKS, {"version": version, "count": count, "failure": failure, "filling": filling}
        )
        connection.execute("VACUUM ANALYZE search_copy_marks")


async def measure(url: str, documents: int) -> None:
    engine = create_engine(url)
    unit_of_work = PostgresUnitOfWork(engine)
    async with unit_of_work.begin() as transaction:
        (target,) = await transaction.index.list_copy_targets()
        current = await transaction.catalog.get_index_version(target.index_version_id)
    assert current is not None
    building: IndexVersion = replace(
        current, id=new_id(), status=IndexVersionStatus.BUILDING, created_at=datetime.now(UTC)
    )
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(building)
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(_BUILDING_CHUNKS, {"building": building.id, "current": current.id})
        connection.execute(_STATES, {"building": building.id})
        for version in (current.id, building.id):
            connection.execute(_COPIES, {"version": version, "format": SEARCH_COPY_FORMAT_VERSION})
        connection.execute("VACUUM ANALYZE")

    async def switch_check(transaction: Transaction) -> None:
        await check_version_switch(transaction, building)

    async def count_states(transaction: Transaction) -> object:
        return await transaction.index.count_states(building.id)

    async def copy_ready(transaction: Transaction) -> object:
        return await transaction.index.is_copy_ready_to_switch(building.id)

    async def report(transaction: Transaction) -> object:
        return await transaction.index.read_copy_report(current.id)

    print(f"문서 {documents:,}건(조각도 {documents:,}개), {RUNS}번씩", flush=True)
    for label, count in (("표시 1건", 1), (f"표시 {documents:,}건", documents)):
        set_marks(url, building.id, count, failure=None, filling=False)
        print(f"전환 검사({label}): {await timed(unit_of_work, switch_check)}", flush=True)
        print(f"  색인 상태 세기: {await timed(unit_of_work, count_states)}", flush=True)
        print(f"  사본이 따라왔는지: {await timed(unit_of_work, copy_ready)}", flush=True)
    set_marks(url, building.id, documents, failure="invalid", filling=False)
    print(
        f"모두 '값이 잘못됨'일 때 사본이 따라왔는지: {await timed(unit_of_work, copy_ready)}",
        flush=True,
    )
    set_marks(url, building.id, 0, failure=None, filling=False)
    for label, count in (("표시 없음", 0), (f"채우기 표시 {documents:,}건", documents)):
        set_marks(url, current.id, count, failure=None, filling=True)
        with psycopg.connect(url, autocommit=True) as connection:
            connection.execute(
                "UPDATE search_copies SET filled_at = %(filled)s WHERE index_version_id = %(v)s",
                {"filled": None if count else datetime.now(UTC), "v": current.id},
            )
        print(f"진단 묶음의 사본 현황({label}): {await timed(unit_of_work, report)}", flush=True)
    await engine.dispose()


def main() -> None:
    documents = int(sys.argv[1])
    fill_time.CHUNKS = documents
    case = "single"
    # 준비는 마이그레이션을 돌려 이벤트 루프 밖에서 부른다.
    fill_time.prepare(case)
    asyncio.run(measure(fill_time.database_url(case), documents))


if __name__ == "__main__":
    main()
