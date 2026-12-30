"""실행 목록과 짝 목록을 읽는 데 걸리는 시간(eval-screen 티켓 12, 명세 "재지 않은 것과 어림").

실행(저장소 루트에서, 테스트 PostgreSQL을 띄우고 `RAG_TEST_DATABASE_URL`을 준 뒤):
    uv run python -X utf8 .scratch/eval-screen/probes/pair-list-time/run.py
출력은 `out.txt`다.

질의 1,000건의 평가 세트 다섯을 만들고, 세트마다 리랭크 뒤까지 잰 끝난 실행 스물을 넣는다. 실행과
결과는 작업자를 돌리지 않고 시험 도우미(`tests/support/evaluation_seed.py`)로 저장소에 바로 넣으며,
순위와 글은 지어낸 값이다. 실행 행의 지표 요약에는 문체와 꼬리표의 묶음이 비어 있어 실제
요약보다 작다. 그 뒤 두 가지를 다섯 번씩 잰다.

- 짝 하나의 실행 목록(실행 20건)
- 짝 다섯의 짝 목록

기준 실행을 정하기 전과 뒤에 각각 잰다. 정하기 전에는 함께 든 질의를 다시 계산하지 않으므로, 그
값은 실행 행에 적힌 요약만 읽는 방식으로 바꿨을 때의 어림이 된다(요약끼리 빼는 계산은 작다).
유스케이스 함수를 바로 부르므로 HTTP, 로그인, 응답을 JSON으로 만드는 시간은 들지 않는다. 테스트
PostgreSQL은 디스크 동기화를 끄고(`fsync=off`) 메모리 위의 폴더(tmpfs)에 저장하므로 디스크를 쓰는
설치보다 빠를 수 있다.
"""

import asyncio
import os
import statistics
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from importlib.metadata import version
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
from psycopg import sql

_REPO_ROOT = Path(__file__).resolve().parents[4]
for _path in (_REPO_ROOT, _REPO_ROOT / "tests"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from tests.harness import replace_database  # noqa: E402
from tests.records import NOW  # noqa: E402
from tests.support.evaluation_seed import Seeded, seed_run  # noqa: E402
from tests.support.pipeline import Pipeline, build_pipeline  # noqa: E402

from rag_engine.adapters.postgres.engine import create_engine  # noqa: E402
from rag_engine.adapters.postgres.migrate import upgrade_to_head  # noqa: E402
from rag_engine.app.evaluation_pairs import list_evaluation_pairs  # noqa: E402
from rag_engine.app.evaluation_runs import (  # noqa: E402
    list_evaluation_runs,
    set_evaluation_baseline,
)
from rag_engine.app.evaluation_sets import create_evaluation_set  # noqa: E402
from rag_engine.domain.evaluation_runs import RunFilter  # noqa: E402

SETS = 5
RUNS = 20
QUERIES = 1000
REPEAT = 5


def _queries(run: int) -> list[Seeded]:
    """실행마다 순위가 조금씩 다른 질의 1,000건. 열에 하나는 못 찾는다."""
    return [
        Seeded(f"지어낸 질의 {number}", None if (number + run) % 10 == 0 else 1 + number % 7)
        for number in range(QUERIES)
    ]


async def _make_set(pipeline: Pipeline, number: int) -> UUID:
    created = await create_evaluation_set(pipeline.unit_of_work, f"세트 {number}", "", NOW)
    async with pipeline.engine.begin() as connection:
        await connection.exec_driver_sql(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
            " fingerprint)"
            f" SELECT uuidv7(), '{created.id}', n, '지어낸 질의 ' || n, 'sentence', false,"
            f" md5(n::text) FROM generate_series(1, {QUERIES}) AS n"
        )
    return created.id


async def _time(label: str, call: Callable[[], Awaitable[object]]) -> None:
    taken: list[float] = []
    for _ in range(REPEAT):
        started = time.perf_counter()
        await call()
        taken.append((time.perf_counter() - started) * 1000)
    listed = ", ".join(f"{value:.0f}" for value in taken)
    print(f"  {label}: 중앙값 {statistics.median(taken):.0f}ms (회차 {listed})")


async def _measure(url: str, data_dir: Path) -> None:
    engine = create_engine(url)
    try:
        pipeline = await build_pipeline(engine, data_dir)
        try:
            sets: list[UUID] = []
            oldest: list[UUID] = []
            for number in range(SETS):
                set_id = await _make_set(pipeline, number)
                sets.append(set_id)
                for run in range(RUNS):
                    run_id = await seed_run(pipeline, set_id, _queries(run), rerank=True)
                    if run == 0:
                        oldest.append(run_id)
            async with engine.begin() as connection:
                await connection.exec_driver_sql("ANALYZE")
            print(f"평가 세트 {SETS}개, 세트마다 질의 {QUERIES:,}건과 끝난 실행 {RUNS}건")

            run_filter = RunFilter(
                eval_set_id=sets[0], knowledge_base_id=pipeline.knowledge_base.id
            )

            def runs() -> Awaitable[object]:
                return list_evaluation_runs(pipeline.unit_of_work, run_filter, 50, None)

            def pairs() -> Awaitable[object]:
                return list_evaluation_pairs(pipeline.unit_of_work)

            print("\n기준 실행이 없을 때(다시 계산하지 않는다)")
            await _time("실행 20건의 목록", runs)
            await _time("짝 다섯의 목록", pairs)
            for run_id in oldest:
                await set_evaluation_baseline(pipeline.unit_of_work, run_id, now=NOW)
            print("\n기준 실행이 있을 때(함께 든 질의로 다시 계산한다)")
            await _time("실행 20건의 목록", runs)
            await _time("짝 다섯의 목록", pairs)
        finally:
            await pipeline.pool.aclose()
    finally:
        await engine.dispose()


def main() -> None:
    admin_url = os.environ["RAG_TEST_DATABASE_URL"]
    with psycopg.connect(admin_url) as connection:
        server = connection.info.server_version
    print(
        f"파이썬 {sys.version.split()[0]}, SQLAlchemy {version('sqlalchemy')},"
        f" psycopg {version('psycopg')}, PostgreSQL {server}, CPU {os.cpu_count()}개"
    )
    name = f"rag_probe_{uuid4().hex}"
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        url = replace_database(admin_url, name)
        upgrade_to_head(url)
        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(_measure(url, Path(folder)), loop_factory=asyncio.SelectorEventLoop)
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


if __name__ == "__main__":
    main()
