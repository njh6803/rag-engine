"""데이터베이스를 읽던 호출을 한도에서 취소하면 쥐고 있던 연결이 돌아오는지 잰다.

티켓 06(`.scratch/diag-bundle/issues/06-migration-check-and-database-read-limit.md`)의 다섯째
체크박스(한도로 끊은 읽기가 쥔 연결을 취소로 돌려받는지, 아니면 데이터베이스 쪽의 한도
`statement_timeout`을 걸어야 하는지)의 판정을 받친다.
제품의 엔진 생성 함수(`rag_engine.adapters.postgres.engine.create_engine`)로 연 SQLAlchemy 비동기
엔진에서 `select pg_sleep(<초>)`를 태스크로 돌리고 1초 뒤에 취소하기(회차 취소)와, 취소하지 않고
버려두기(회차 버림)를 세 번씩 되풀이한다. 회차마다 취소 호출이 돌아온 시간, 엔진 풀이 빌려 준 연결의
수, 같은 데이터베이스에서 그 질의를 돌리는 접속의 수를 찍는다.

테스트 PostgreSQL이 필요하다. 주소는 환경 변수 RAG_TEST_DATABASE_URL이다.
"""

import asyncio
import os
import sys
import time

import psycopg
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.engine import create_engine

SLEEP_SECONDS = 8
CANCEL_AFTER = 1.0
ROUNDS = 3
MARK = "probe_database_read_cancel"


def sleepers(admin_url: str) -> int:
    """같은 데이터베이스에서 이 프로브의 질의를 돌리는 접속의 수."""
    with psycopg.connect(admin_url) as admin:
        row = admin.execute(
            "SELECT count(*) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
            " AND query LIKE %s AND state = 'active'",
            (f"%{MARK}%",),
        ).fetchone()
    assert row is not None
    return int(row[0])


def borrowed(engine: AsyncEngine) -> int:
    """엔진 풀이 지금 빌려 준 연결의 수."""
    pool = engine.pool
    checkedout = getattr(pool, "checkedout", None)
    assert callable(checkedout)
    count = checkedout()
    assert isinstance(count, int)
    return count


async def read(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(sa.text(f"SELECT pg_sleep({SLEEP_SECONDS}) /* {MARK} */"))


async def round_cancel(engine: AsyncEngine, admin_url: str, number: int) -> None:
    task = asyncio.ensure_future(read(engine))
    await asyncio.sleep(CANCEL_AFTER)
    started = time.monotonic()
    task.cancel()
    await asyncio.wait({task})
    took = time.monotonic() - started
    await asyncio.sleep(0.3)
    print(
        f"회차 취소 {number}: 취소 뒤 돌아오기까지 {took:.2f}초,"
        f" 빌려 간 연결 {borrowed(engine)}, 질의를 돌리는 접속 {sleepers(admin_url)}"
    )


async def round_abandon(
    engine: AsyncEngine, admin_url: str, number: int, kept: list[asyncio.Future[None]]
) -> None:
    kept.append(asyncio.ensure_future(read(engine)))
    await asyncio.sleep(CANCEL_AFTER)
    print(
        f"회차 버림 {number}: 빌려 간 연결 {borrowed(engine)},"
        f" 질의를 돌리는 접속 {sleepers(admin_url)}"
    )


async def main(admin_url: str) -> None:
    print(
        f"파이썬 {sys.version.split()[0]}, SQLAlchemy {sa.__version__},"
        f" psycopg {psycopg.__version__}"
    )
    engine = create_engine(admin_url)
    try:
        for number in range(1, ROUNDS + 1):
            await round_cancel(engine, admin_url, number)
        kept: list[asyncio.Future[None]] = []
        for number in range(1, ROUNDS + 1):
            await round_abandon(engine, admin_url, number, kept)
        await asyncio.wait(kept)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    url = os.environ["RAG_TEST_DATABASE_URL"]
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(main(url))
