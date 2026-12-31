"""평가의 "확인 필요" 목록을 한 번 읽는 데 걸리는 시간(eval-screen 티켓 19, 명세 "재지 않은 것과
어림").

실행(저장소 루트에서, 테스트 PostgreSQL을 띄우고 `RAG_TEST_DATABASE_URL`을 준 뒤):
    uv run python -X utf8 .scratch/eval-screen/probes/attention-read/run.py
출력은 `out.txt`다.

질의 1,000건의 평가 세트 열을 만들고, 세트마다 기본 지식베이스의 일정을 하나 건다(일정 10개). 짝마다
리랭크 뒤까지 잰 기준 실행 하나와 일정으로 돈 가장 최근 회차 하나를 시험 도우미
(`tests/support/evaluation_seed.py`)로 저장소에 바로 넣는다. 그 앞의 날마다의 회차 90개는 가장 최근
회차를 SQL로 복사해 넣는다(보관 90일 동안 매일 도는 일정의 표 크기). 순위와 글은 지어낸 값이고
조각의 줄은 넣지 않는다(목록이 읽지 않는다). 실행 행의 지표 요약에는 문체와 꼬리표의 묶음이 비어
있다.

두 가지를 다섯 번씩 잰다.

- 기준 실행을 정하기 전: 함께 든 질의를 다시 계산하지 않는다. 떨어짐을 실행 행의 요약으로 가리는
  방식으로 바꿨을 때의 어림이 된다(요약끼리 빼는 계산은 작다).
- 기준 실행을 정한 뒤: 일정 10개 모두 함께 든 질의로 다시 계산한다(열 항목이 모두 떨어짐이다).

읽는 동안 이벤트 루프가 멈춘 가장 긴 시간도 잰다(같은 프로세스가 검색 요청을 받는다). 유스케이스
함수를 바로 부르므로 HTTP, 로그인, 응답을 JSON으로 만드는 시간은 들지 않는다. 테스트 PostgreSQL은
디스크 동기화를 끄고(`fsync=off`) 메모리 위의 폴더(tmpfs)에 저장하므로 디스크를 쓰는 설치보다 빠를
수 있다.
"""

import asyncio
import os
import statistics
import sys
import tempfile
import time
from datetime import timedelta
from decimal import Decimal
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
from tests.support.schedule_sources import SEOUL_CALCULATOR  # noqa: E402

from rag_engine.adapters.postgres.engine import create_engine  # noqa: E402
from rag_engine.adapters.postgres.migrate import upgrade_to_head  # noqa: E402
from rag_engine.app.evaluation_attention import (  # noqa: E402
    Drop,
    list_evaluation_attention,
)
from rag_engine.app.evaluation_runs import Rerank, set_evaluation_baseline  # noqa: E402
from rag_engine.app.evaluation_schedules import EvaluationSchedules  # noqa: E402
from rag_engine.app.evaluation_sets import create_evaluation_set  # noqa: E402

SCHEDULES = 10
QUERIES = 1000
HISTORY = 90
REPEAT = 5


def _queries(missed_every: int) -> list[Seeded]:
    """질의 1,000건. `missed_every`건마다 하나는 못 찾고 나머지는 첫째에서 일곱째 순위다."""
    return [
        Seeded(f"지어낸 질의 {number}", None if number % missed_every == 0 else 1 + number % 7)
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


async def _copy_history(pipeline: Pipeline, round_id: UUID) -> None:
    """가장 최근 회차를 하루씩 앞선 때의 회차 `HISTORY`개로 복사한다(질의의 결과까지)."""
    async with pipeline.engine.begin() as connection:
        await connection.exec_driver_sql(
            "WITH copies AS MATERIALIZED ("
            f"  SELECT uuidv7() AS id, n FROM generate_series(1, {HISTORY}) AS n"
            "), runs AS ("
            "  INSERT INTO eval_runs SELECT (jsonb_populate_record(r, jsonb_build_object("
            "    'id', c.id,"
            "    'requested_at', r.requested_at - c.n * interval '1 day',"
            "    'started_at', r.started_at - c.n * interval '1 day',"
            "    'finished_at', r.finished_at - c.n * interval '1 day'))).*"
            f"  FROM copies c CROSS JOIN eval_runs r WHERE r.id = '{round_id}'"
            ") "
            "INSERT INTO eval_run_queries SELECT (jsonb_populate_record(q, jsonb_build_object("
            "  'id', uuidv7(), 'run_id', c.id))).*"
            f" FROM copies c CROSS JOIN eval_run_queries q WHERE q.run_id = '{round_id}'"
        )


async def _longest_stall(stop: asyncio.Event) -> float:
    longest, last = 0.0, time.perf_counter()
    while not stop.is_set():
        await asyncio.sleep(0.001)
        now = time.perf_counter()
        longest, last = max(longest, now - last), now
    return longest * 1000


async def _time(pipeline: Pipeline, label: str, drops: int) -> None:
    taken: list[float] = []
    stalls: list[float] = []
    for _ in range(REPEAT):
        stop = asyncio.Event()
        ticker = asyncio.create_task(_longest_stall(stop))
        await asyncio.sleep(0.01)
        started = time.perf_counter()
        items = await list_evaluation_attention(pipeline.unit_of_work)
        taken.append((time.perf_counter() - started) * 1000)
        stop.set()
        stalls.append(await ticker)
        assert sum(isinstance(item.finding, Drop) for item in items) == drops, items
    listed = ", ".join(f"{value:.0f}" for value in taken)
    print(f"  {label}: 중앙값 {statistics.median(taken):.0f}ms (회차 {listed})")
    print(f"    이벤트 루프가 멈춘 가장 긴 시간(다섯 회차 가운데): {max(stalls):.0f}ms")


async def _measure(url: str, data_dir: Path) -> None:
    engine = create_engine(url)
    try:
        pipeline = await build_pipeline(engine, data_dir)
        try:
            schedules = EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR)
            baselines: list[UUID] = []
            for number in range(SCHEDULES):
                set_id = await _make_set(pipeline, number)
                schedule = await schedules.create(
                    set_id,
                    pipeline.knowledge_base.id,
                    schedule="0 4 * * *",
                    rerank=Rerank.ON,
                    drop_threshold=Decimal("0.02"),
                    now=NOW - timedelta(days=120),
                )
                baselines.append(
                    await seed_run(
                        pipeline,
                        set_id,
                        _queries(10),
                        rerank=True,
                        at=NOW - timedelta(days=100),
                    )
                )
                latest = await seed_run(
                    pipeline,
                    set_id,
                    _queries(5),
                    rerank=True,
                    at=NOW,
                    schedule_id=schedule.id,
                )
                await _copy_history(pipeline, latest)
            async with engine.begin() as connection:
                await connection.exec_driver_sql("ANALYZE")
                runs = (await connection.exec_driver_sql("SELECT count(*) FROM eval_runs")).scalar()
                rows = (
                    await connection.exec_driver_sql("SELECT count(*) FROM eval_run_queries")
                ).scalar()
            print(
                f"일정 {SCHEDULES}개, 세트마다 질의 {QUERIES:,}건. 실행 {runs:,}건, 실행의 질의 줄"
                f" {rows:,}개"
            )

            print("\n기준 실행이 없을 때(다시 계산하지 않는다, 항목 0개)")
            await _time(pipeline, "목록 한 번", drops=0)
            for run_id in baselines:
                await set_evaluation_baseline(
                    pipeline.unit_of_work, run_id, now=NOW - timedelta(days=99)
                )
            print(f"\n기준 실행이 있을 때(함께 든 질의로 다시 계산한다, 떨어짐 {SCHEDULES}개)")
            await _time(pipeline, "목록 한 번", drops=SCHEDULES)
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
