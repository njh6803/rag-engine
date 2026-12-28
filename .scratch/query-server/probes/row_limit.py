"""조회의 상한이 데이터베이스마다 듣는지 잰다. 행 수의 상한보다 한 행을 더 읽고 그만두기, 행이
느리게 나오는 조회에 건 시간 제한, 칸이 아주 큰 결과를 받다가 글자 수의 상한에서 그만두기다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python .scratch/query-server/probes/row_limit.py \
        > .scratch/query-server/probes/row_limit.out.txt

무엇을 재는지(데이터베이스마다. 조회의 행 수 상한 100행과 시간 제한 2초로 잰다)
- a. 1억 행이 나오는 SELECT에서 101행만 받고 접속을 버린다. 끊어 받는 설정
  (`stream_results=True`)으로 받을 때의 시간과 프로세스의 최대 메모리다. 견줄 값으로 설정 없이
  300만 행이 나오는 SELECT에서 101행을 받는 것도 잰다(1억 행은 메모리를 몇 GB 쓴다).
- b. 행 하나에 0.1초쯤 걸리는 SELECT에서 101행을 받는다(끝까지 받으면 10초가 넘는다). 101행을 한
  번에 달라고 할 때와 10행씩 달라고 하며 사이마다 시계를 볼 때, 몇 초에 무엇으로 끝나는지다.
- c. 칸 하나가 100만 글자인 101행을 받는다. 한 번에 달라고 할 때와, 10행씩 받으며 글자 수가 10만을
  넘으면 그만둘 때의 시간과 최대 메모리다.
- d. 받다 만 결과 객체를 접속보다 먼저 놓으면 어떻게 되는지다. 300만 행에서 101행만 받고 결과
  객체를 먼저 놓은 뒤 접속을 버린다. a, b, c는 접속을 먼저 버리고 결과 객체를 나중에 놓는다.
- e. 앞의 25행은 0.06초쯤씩 걸리고 26번째 행부터 몇 초씩 걸리는 SELECT를 10행씩 받는다. 시간 제한을
  처음 한 번만 걸 때와, 묶음을 받기 전마다 남은 시간으로 다시 걸 때(PostgreSQL은 `SET LOCAL
  statement_timeout`, Oracle은 접속의 `call_timeout`) 몇 초에 끝나는지다. 행이 도착하는 대로 오게
  칸 하나를 길게 채운다. MariaDB, MySQL, SQL Server는 처음 한 번만 걸 때만 잰다.

데이터베이스는 둘씩 나란히 잰다. 최대 메모리가 섞이지 않게 항목마다 새 프로세스에서 잰다. 그
값은 `/proc/self/status`의 `VmHWM`(KB)이고, 붙어서 `SELECT 1`만 한 프로세스의 값을 뺀 것도 함께
찍는다. 표와 계정은 프로브가 데이터베이스 `qs_probe`(Oracle은 계정 `qs_probe`)에 짓고 끝나면 지운다.
"""

import gc
import json
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Final

from lab import (
    SERVERS,
    WORK,
    HasCallTimeout,
    Server,
    brief,
    leave,
    make_engine,
    out,
    password,
    run_all,
    try_all,
    versions,
    wait_readable,
)
from pydantic import BaseModel
from sqlalchemy import Connection, CursorResult, text

ROWS: Final = 100
ASK: Final = ROWS + 1
SECONDS: Final = 2
QUICK: Final = 25
CHUNK: Final = 10
CELL: Final = 1_000_000
CHARS: Final = 100_000

HUGE: Final = "SELECT a.n, b.n AS m FROM qs_nums a CROSS JOIN qs_nums b"
LARGE: Final = f"{HUGE} WHERE a.n <= 300"
SLOW: Final = {
    "postgresql": "SELECT n, pg_sleep(0.1)::text AS s FROM qs_nums",
    "mariadb": "SELECT n, SLEEP(0.1) AS s FROM qs_nums",
    "mysql": "SELECT n, SLEEP(0.1) AS s FROM qs_nums",
    "sqlserver": (
        "SELECT a.n, (SELECT COUNT_BIG(*) FROM qs_nums x CROSS JOIN qs_nums y"
        " WHERE x.n <= 150 AND (x.n * y.n + a.n) % 7 = 0) AS s FROM qs_nums a OPTION (MAXDOP 1)"
    ),
    "oracle": "SELECT n, qs_slow(n) AS s FROM qs_nums",
}
WIDE: Final = {
    "postgresql": f"SELECT n, repeat('x', {CELL}) AS body FROM qs_nums WHERE n <= {ASK}",
    "mariadb": f"SELECT n, REPEAT('x', {CELL}) AS body FROM qs_nums WHERE n <= {ASK}",
    "mysql": f"SELECT n, REPEAT('x', {CELL}) AS body FROM qs_nums WHERE n <= {ASK}",
    "sqlserver": (
        f"SELECT n, REPLICATE(CAST('x' AS VARCHAR(MAX)), {CELL}) AS body"
        f" FROM qs_nums WHERE n <= {ASK}"
    ),
    "oracle": f"SELECT a.n, b.body FROM qs_nums a CROSS JOIN qs_body b WHERE a.n <= {ASK}",
}
UNEVEN: Final = {
    "postgresql": (
        "SELECT n, repeat('x', 20000) AS pad,"
        f" pg_sleep(CASE WHEN n <= {QUICK} THEN 0.06 ELSE 8 END)::text AS s FROM qs_nums"
    ),
    "mariadb": (
        f"SELECT n, REPEAT('x', 20000) AS pad, SLEEP(IF(n <= {QUICK}, 0.06, 8)) AS s FROM qs_nums"
    ),
    "mysql": (
        f"SELECT n, REPEAT('x', 20000) AS pad, SLEEP(IF(n <= {QUICK}, 0.06, 8)) AS s FROM qs_nums"
    ),
    "sqlserver": (
        "SELECT a.n, REPLICATE(CAST('x' AS VARCHAR(MAX)), 20000) AS pad,"
        " (SELECT COUNT_BIG(*) FROM qs_nums x CROSS JOIN qs_nums y"
        f" WHERE x.n <= CASE WHEN a.n <= {QUICK} THEN 45 ELSE 10000 END"
        " AND (x.n * y.n + a.n) % 7 = 0) AS s FROM qs_nums a OPTION (MAXDOP 1)"
    ),
    "oracle": (
        "SELECT a.n, RPAD('x', 4000, 'x') AS pad,"
        " (SELECT /*+ NO_UNNEST */ COUNT(*) FROM qs_nums x CROSS JOIN qs_nums y"
        f" WHERE x.n <= CASE WHEN a.n <= {QUICK} THEN 35 ELSE 10000 END"
        " AND MOD(x.n * y.n + a.n, 7) = 0) AS s FROM qs_nums a"
    ),
}
REARMED: Final = ("postgresql", "oracle")
NUMS: Final = {
    "postgresql": "CREATE TABLE qs_nums AS SELECT generate_series(1, 10000) AS n",
    "mariadb": "CREATE TABLE qs_nums AS SELECT seq AS n FROM seq_1_to_10000",
    "mysql": (
        "CREATE TABLE qs_nums AS WITH RECURSIVE r AS (SELECT 1 AS n UNION ALL"
        " SELECT n + 1 FROM r WHERE n < 10000) SELECT n FROM r"
    ),
    "sqlserver": (
        "SELECT TOP 10000 CAST(ROW_NUMBER() OVER (ORDER BY (SELECT 1)) AS INT) AS n INTO qs_nums"
        " FROM sys.all_columns a CROSS JOIN sys.all_columns b"
    ),
    "oracle": "CREATE TABLE qs_nums AS SELECT LEVEL AS n FROM dual CONNECT BY LEVEL <= 10000",
}
CASES: Final = {
    "baseline": "붙어서 SELECT 1만",
    "huge": f"a. 1억 행, 끊어 받기, {ASK}행 받고 버리기",
    "large_default": f"a. 300만 행, 설정 없이, {ASK}행 받고 버리기",
    "slow_once": f"b. 느린 행, 제한 {SECONDS}초, {ASK}행을 한 번에",
    "slow_chunks": f"b. 느린 행, 제한 {SECONDS}초, {CHUNK}행씩 받으며 시계 보기",
    "wide_once": f"c. 큰 칸, {ASK}행을 한 번에",
    "wide_chunks": f"c. 큰 칸, {CHUNK}행씩 받으며 {CHARS:,}글자를 넘으면 그만두기",
    "result_first": f"d. 300만 행, 끊어 받기, {ASK}행 받고 결과 객체를 먼저 놓기",
    "uneven_once_chunks": (
        f"e. {QUICK + 1}번째 행부터 느린 조회, {CHUNK}행씩, 제한 {SECONDS}초를 처음 한 번만 걸기"
    ),
    "uneven_again_chunks": (
        f"e. {QUICK + 1}번째 행부터 느린 조회, {CHUNK}행씩, 묶음마다 남은 시간으로 다시 걸기"
    ),
}


TIMED: Final = ("slow_chunks", "uneven_once_chunks", "uneven_again_chunks")


@dataclass(slots=True)
class Got:
    """지금까지 받은 행 수. 받다가 오류로 끝나도 그때까지 받은 수가 남는다."""

    rows: int = 0


class Report(BaseModel):
    """항목 하나의 결과. 자식 프로세스가 JSON 한 줄로 내고 부모가 읽는다."""

    rows: int
    seconds: float
    leave_seconds: float
    max_kb: int
    ended: str


def one(server: Server) -> str:
    return "SELECT 1 AS n FROM dual" if server.key == "oracle" else "SELECT 1 AS n"


def clean(server: Server) -> None:
    admin = make_engine(server, server.admin, database=server.home)
    if server.key == "oracle":
        try_all(admin, [f"DROP USER {WORK} CASCADE"])
    else:
        try_all(admin, [f"DROP DATABASE IF EXISTS {WORK}"])


def prepare(server: Server) -> None:
    clean(server)
    admin = make_engine(server, server.admin, database=server.home)
    if server.key != "oracle":
        run_all(admin, [f"CREATE DATABASE {WORK}"])
        head = ["SET SESSION cte_max_recursion_depth = 20000"] if server.key == "mysql" else []
        run_all(make_engine(server, server.admin), [*head, NUMS[server.key]])
        return
    run_all(
        admin,
        [
            f'CREATE USER {WORK} IDENTIFIED BY "{password()}" QUOTA UNLIMITED ON users',
            f"GRANT CREATE SESSION, CREATE TABLE, CREATE PROCEDURE TO {WORK}",
        ],
    )
    run_all(
        make_engine(server, WORK),
        [
            NUMS[server.key],
            "CREATE FUNCTION qs_slow(p NUMBER) RETURN NUMBER IS BEGIN"
            " DBMS_SESSION.SLEEP(0.1); RETURN p; END;",
            "CREATE TABLE qs_body (body CLOB)",
            "DECLARE c CLOB; BEGIN DBMS_LOB.CREATETEMPORARY(c, TRUE);"
            f" FOR i IN 1..{CELL // 10000} LOOP DBMS_LOB.APPEND(c, RPAD('x', 10000, 'x'));"
            " END LOOP; INSERT INTO qs_body VALUES (c); COMMIT; END;",
        ],
    )
    wait_readable(
        make_engine(server, WORK, read_only=True), "SELECT COUNT(*) FROM qs_nums, qs_body"
    )


def peak_kb() -> int:
    """이 프로세스가 쓴 메모리의 최댓값(KB). `ru_maxrss`는 부모의 값을 물려받아 쓰지 않는다."""
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    raise LookupError("VmHWM이 없다")


def rearm(server: Server, connection: Connection, started: float) -> None:
    """묶음을 받기 전에 남은 시간을 제한으로 다시 건다."""
    left = max(1, round((SECONDS - (time.perf_counter() - started)) * 1000))
    if server.key == "postgresql":
        # 끊어 받는 설정이 걸린 접속이라, 그대로 보내면 이 문장까지 커서로 감싸 문법 오류가 난다.
        connection.exec_driver_sql(
            f"SET LOCAL statement_timeout = {left}", execution_options={"stream_results": False}
        )
        return
    raw = connection.connection.dbapi_connection
    if not isinstance(raw, HasCallTimeout):
        raise TypeError("call_timeout이 없는 접속이다")
    raw.call_timeout = left


def read(
    result: CursorResult[*tuple[object, ...]],
    case: str,
    started: float,
    before: Callable[[], None],
    got: Got,
) -> str:
    """항목마다의 방법으로 받고, 받은 행 수를 `got`에 적으며, 끝난 까닭을 낸다."""
    if not case.endswith("_chunks"):
        got.rows = len(result.fetchmany(ASK))
        return "달라고 한 만큼 받았다"
    chars = 0
    while got.rows < ASK:
        before()
        part = result.fetchmany(min(CHUNK, ASK - got.rows))
        got.rows += len(part)
        if not part:
            return "행이 끝났다"
        chars += sum(len(str(value)) for row in part for value in row)
        if case == "wide_chunks" and chars > CHARS:
            return f"글자 수의 상한에서 그만뒀다(그때까지 {chars:,}글자)"
        if case in TIMED and time.perf_counter() - started > SECONDS:
            return "시계를 보고 그만뒀다"
    return "달라고 한 만큼 받았다"


def child(server: Server, case: str) -> None:
    engine = make_engine(
        server,
        WORK if server.key == "oracle" else server.admin,
        seconds=SECONDS if case.startswith(("slow", "uneven")) else 30,
        read_only=True,
        arraysize=CHUNK if case.endswith("_chunks") else None,
    )
    statement = {
        "baseline": one(server),
        "huge": HUGE,
        "large_default": LARGE,
        "slow_once": SLOW[server.key],
        "slow_chunks": SLOW[server.key],
        "wide_once": WIDE[server.key],
        "wide_chunks": WIDE[server.key],
        "result_first": LARGE,
        "uneven_once_chunks": UNEVEN[server.key],
        "uneven_again_chunks": UNEVEN[server.key],
    }[case]
    connection = engine.connect()
    # 접속을 맺는 시간은 빼고, 실행부터 잰다.
    connection.execute(text(one(server))).all()
    connection = connection.execution_options(stream_results=case != "large_default")
    got = Got()
    result: CursorResult[*tuple[object, ...]] | None = None
    started = time.perf_counter()

    def before() -> None:
        if case == "uneven_again_chunks":
            rearm(server, connection, started)

    try:
        result = connection.execute(text(statement))
        ended = read(result, case, started, before, got)
    except Exception as error:
        ended = f"오류 {brief(error)}"
    seconds = time.perf_counter() - started
    leaving = time.perf_counter()
    if case == "result_first":
        result = None
        gc.collect()
    leave(connection)
    report = Report(
        rows=got.rows,
        seconds=seconds,
        leave_seconds=time.perf_counter() - leaving,
        max_kb=peak_kb(),
        ended=ended,
    )
    print(report.model_dump_json(), flush=True)
    # 접속을 버린 뒤에야 결과 객체를 놓는다. d만 이 차례를 거꾸로 했다.
    del result


def spawn(server: Server, case: str) -> Report | str:
    command = [sys.executable, "-W", "ignore", str(Path(__file__)), "child", server.key, case]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        return "60초 안에 돌아오지 않아 프로세스를 끝냈다"
    lines = done.stdout.strip().splitlines()
    if done.returncode != 0 or not lines:
        return f"프로세스가 {done.returncode}로 끝났다: {done.stderr.strip()[-300:]}"
    return Report.model_validate(json.loads(lines[-1]))


def measure(server: Server) -> list[str]:
    lines = ["", f"== {server.name}: {versions(server)}"]
    prepare(server)
    base = 0
    for case, label in CASES.items():
        if case == "uneven_again_chunks" and server.key not in REARMED:
            continue
        report = spawn(server, case)
        if isinstance(report, str):
            lines.append(f"[{server.key}] {label}: {report}")
            continue
        if case == "baseline":
            base = report.max_kb
        lines.append(
            f"[{server.key}] {label}: {report.rows}행, {report.seconds:.2f}초,"
            f" 그만두기 {report.leave_seconds:.3f}초, 최대 메모리 {report.max_kb:,} KB"
            f"(기준보다 {report.max_kb - base:+,} KB), 끝난 까닭: {report.ended}"
        )
    clean(server)
    return lines


def main() -> None:
    if sys.argv[1:2] == ["child"]:
        child(SERVERS[sys.argv[2]], sys.argv[3])
        return
    names = ("sqlalchemy", "psycopg", "PyMySQL", "pymssql", "oracledb")
    out("잰 판: " + ", ".join(f"{name} {version(name)}" for name in names))
    chosen = [SERVERS[key] for key in sys.argv[1:] or list(SERVERS)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for lines in pool.map(measure, chosen):
            out("\n".join(lines))


if __name__ == "__main__":
    main()
