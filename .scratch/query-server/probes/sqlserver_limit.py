"""SQL Server 드라이버(pymssql)의 시간 제한을 접속한 뒤에 바꿀 수 있는지, 행을 몇 개씩 받느냐에 따라
호출 전체가 제한을 얼마나 넘기는지 잰다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python .scratch/query-server/probes/sqlserver_limit.py \
        > .scratch/query-server/probes/sqlserver_limit.out.txt

드라이버의 제한은 pymssql의 접속 안에 있는 낮은 층 접속(`_conn`)의 `query_timeout`이다. 초로 적은
정수를 받는다. 드라이버의 문서는 2.4.8부터 이 값이 그 접속에만 듣는다고 적는다.

무엇을 재는지
- a. 20초로 연 접속의 제한을 3초로 바꾸면 그 접속의 느린 문장이 3초에 끊기는지와, 그 앞에 열어 둔
  접속과 그 뒤에 연 접속은 3초에 끊기지 않는지다.
- b. 행마다 1초 넘게 걸리고 한 행의 글이 20,000글자인 SELECT를 제한 3초로 실행해 네 방법으로 받는다.
  열 행을 한 번에, 열 행씩 받으며 묶음마다 남은 시간으로 다시 걸기, 한 행씩 받으며 행마다 시계만
  보기, 한 행씩 받으며 행마다 남은 시간으로 다시 걸기다.
- c. 앞의 25행은 빨리 오고 26번째 행부터 몇 초씩 걸리는 SELECT를, 한 행씩 받으며 시계만 볼 때와
  행마다 다시 걸 때다. `row_limit.py`의 e와 같은 모양의 SELECT다.

일이 걸리는 시간은 기계마다 달라서 먼저 작게 돌려 재고 크기를 맞춘다. 표는 데이터베이스 `qs_probe`에
짓고 끝나면 지운다. 모두 1분쯤 걸린다.
"""

import math
import time
from dataclasses import dataclass
from importlib.metadata import version
from typing import Final, Protocol, runtime_checkable

from lab import SERVERS, WORK, brief, leave, make_engine, out, run_all, try_all, versions
from sqlalchemy import Connection, text

SERVER: Final = SERVERS["sqlserver"]
OPEN: Final = 20
LIMIT: Final = 3
ASK: Final = 10
QUICK: Final = 25
NUMS: Final = (
    "SELECT TOP 10000 CAST(ROW_NUMBER() OVER (ORDER BY (SELECT 1)) AS INT) AS n INTO qs_nums"
    " FROM sys.all_columns a CROSS JOIN sys.all_columns b"
)


@runtime_checkable
class HasQueryTimeout(Protocol):
    """pymssql의 낮은 층 접속. 초로 적은 정수를 받고 0은 제한 없음이다."""

    query_timeout: int


@dataclass(frozen=True, slots=True)
class Way:
    """행을 받는 방법 하나. `size`는 한 번에 달라는 행 수다."""

    label: str
    size: int
    again: bool


@dataclass(slots=True)
class Got:
    """지금까지 받은 행 수와 가장 오래 걸린 받기. 받다가 오류로 끝나도 남는다."""

    rows: int = 0
    longest: float = 0.0


WIDE_WAYS: Final = (
    Way(f"{ASK}행을 한 번에", ASK, again=False),
    Way(f"{ASK}행씩, 묶음마다 남은 시간으로 다시 걸기", ASK, again=True),
    Way("한 행씩, 행마다 시계만 보기", 1, again=False),
    Way("한 행씩, 행마다 남은 시간으로 다시 걸기", 1, again=True),
)
UNEVEN_WAYS: Final = WIDE_WAYS[2:]


def work(outer: str) -> str:
    """`outer`개의 행에 10,000행을 맞대는 셈. 데이터베이스가 바빠서 걸리는 시간이다."""
    return (
        "(SELECT COUNT_BIG(*) FROM qs_nums x CROSS JOIN qs_nums y"
        f" WHERE x.n <= {outer} AND (x.n * y.n + a.n) % 7 = 0)"
    )


def rows(outer: str) -> str:
    return (
        "SELECT a.n, REPLICATE(CAST('x' AS VARCHAR(MAX)), 20000) AS pad,"
        f" {work(outer)} AS s FROM qs_nums a OPTION (MAXDOP 1)"
    )


def single(outer: int) -> str:
    return f"SELECT {work(str(outer))} AS s FROM qs_nums a WHERE a.n = 1 OPTION (MAXDOP 1)"


def rearm(connection: Connection, seconds: int) -> None:
    raw: object = connection.connection.dbapi_connection
    inner: object = getattr(raw, "_conn", None)
    if not isinstance(inner, HasQueryTimeout):
        raise TypeError("query_timeout이 없는 접속이다")
    inner.query_timeout = seconds


def opened(seconds: int) -> Connection:
    """접속을 맺고 `SELECT 1`까지 마친 것. 접속하는 시간은 아래의 어느 값에도 들지 않는다."""
    connection = make_engine(SERVER, SERVER.admin, seconds=seconds).connect()
    connection.execute(text("SELECT 1")).all()
    return connection.execution_options(stream_results=True)


def timed(connection: Connection, statement: str) -> tuple[float, str]:
    started = time.perf_counter()
    try:
        connection.execute(text(statement)).all()
        ended = "오류 없이 끝났다"
    except Exception as error:
        ended = f"오류 {brief(error, limit=90)}"
    seconds = time.perf_counter() - started
    leave(connection)
    return seconds, ended


def sized(goal: float) -> int:
    """`goal`초쯤 걸리는 셈의 크기. 둘을 재어 접속과 계획에 드는 시간을 뺀다."""
    small, _ = timed(opened(OPEN), single(100))
    large, _ = timed(opened(OPEN), single(600))
    return min(10000, max(1, round(500 * goal / max(large - small, 0.001))))


def changed(outer: int) -> list[str]:
    before = opened(OPEN)
    target = opened(OPEN)
    rearm(target, LIMIT)
    after = opened(OPEN)
    lines: list[str] = []
    for label, connection in (
        (f"{OPEN}초로 연 뒤 {LIMIT}초로 바꾼 접속", target),
        (f"그 앞에 {OPEN}초로 열어 둔 접속", before),
        (f"그 뒤에 {OPEN}초로 연 접속", after),
    ):
        seconds, ended = timed(connection, single(outer))
        lines.append(f"a. {label}: {seconds:.2f}초, {ended}")
    return lines


def pull(connection: Connection, statement: str, way: Way, ask: int, got: Got) -> str:
    """`way`대로 받으며 `got`에 적고, 끝난 까닭을 낸다."""
    started = time.perf_counter()
    result = connection.execute(text(statement))
    while got.rows < ask:
        left = LIMIT - (time.perf_counter() - started)
        if left <= 0:
            return "시계를 보고 그만뒀다"
        if way.again:
            rearm(connection, math.ceil(left))
        called = time.perf_counter()
        try:
            got.rows += len(result.fetchmany(min(way.size, ask - got.rows)))
        finally:
            got.longest = max(got.longest, time.perf_counter() - called)
    return "달라고 한 만큼 받았다"


def receive(statement: str, way: Way, ask: int) -> str:
    connection = opened(LIMIT)
    got = Got()
    started = time.perf_counter()
    try:
        ended = pull(connection, statement, way, ask, got)
    except Exception as error:
        ended = f"오류 {brief(error, limit=90)}"
    seconds = time.perf_counter() - started
    leave(connection)
    return (
        f"{way.label}: {got.rows}행, 모두 {seconds:.2f}초,"
        f" 가장 오래 걸린 받기 {got.longest:.2f}초, 끝난 까닭: {ended}"
    )


def clean() -> None:
    admin = make_engine(SERVER, SERVER.admin, database=SERVER.home)
    try_all(admin, [f"DROP DATABASE IF EXISTS {WORK}"])


def main() -> None:
    out(f"잰 판: sqlalchemy {version('sqlalchemy')}, pymssql {version('pymssql')}")
    out(f"== {SERVER.name}: {versions(SERVER)}")
    clean()
    run_all(make_engine(SERVER, SERVER.admin, database=SERVER.home), [f"CREATE DATABASE {WORK}"])
    run_all(make_engine(SERVER, SERVER.admin), [NUMS])
    heavy, row = sized(6), sized(1.2)
    for line in changed(heavy):
        out(line)
    for way in WIDE_WAYS:
        out(f"b. 제한 {LIMIT}초, {receive(rows(str(row)), way, ASK)}")
    uneven = rows(f"CASE WHEN a.n <= {QUICK} THEN {max(1, round(row / 20))} ELSE 10000 END")
    for way in UNEVEN_WAYS:
        out(f"c. 제한 {LIMIT}초, {QUICK + 1}번째 행부터 느리다, {receive(uneven, way, 101)}")
    clean()


if __name__ == "__main__":
    main()
