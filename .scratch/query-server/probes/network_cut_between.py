"""조회의 행을 나눠 받는 사이에 데이터베이스와의 망이 끊겨 답도 거절도 오지 않을 때, 다음 묶음을
달라는 호출이 몇 초 뒤에 무엇으로 돌아오는지 잰다. `network_cut.py`는 SQL 문의 답을 기다리기만 하는
때를 제한 2초로 쟀다. 여기서는 끊긴 뒤에 다음 묶음을 달라고 보내는 때를 재고, 돌아오는 시간이 제한을
따라 어떻게 달라지는지 보려고 답을 기다리기만 하는 때도 제한 10초로 다시 잰다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python -W ignore .scratch/query-server/probes/network_cut_between.py \
        > .scratch/query-server/probes/network_cut_between.out.txt

재는 방법
- "묶음 사이": 앞의 25행은 바로 오고 26번째 행이 60초 넘게 걸리는 SELECT를 10행씩 받는다. 두 묶음을
  받은 뒤 이 기계의 방화벽(`iptables`)이 그 데이터베이스의 포트로 오가는 꾸러미를 모두 버리게 하고,
  그다음에 셋째 묶음을 달라고 한다. 명세가 정한 대로 PostgreSQL은 `SET LOCAL statement_timeout`으로,
  Oracle은 접속의 `call_timeout`으로, 남은 시간을 먼저 다시 건다.
- "도는 중": 60초 넘게 걸리는 SELECT를 보내고 1초쯤 뒤에 끊는다(`network_cut.py`와 같은 문장이다).
- 끊긴 때부터와 부른 때부터의 시간, 오류를 찍는다. 끊긴 지 90초가 지나도 돌아오지 않으면 프로세스를
  끝내고 그렇게 적는다.
- PostgreSQL은 확인 신호(TCP keepalive. 10초 뒤부터 5초마다 세 번)만 켤 때와, 보낸 것을 받았다는
  답을 기다리는 시간(`tcp_user_timeout`)을 25초로 함께 걸 때를 견준다.

데이터베이스 다섯을 나란히 재고, 데이터베이스 하나 안에서는 항목을 모두 준비시킨 뒤 한 번에 끊는다.
항목마다 새 프로세스를 쓴다. 방화벽의 규칙은 끝나면 지운다. 리눅스의 root와 `iptables`가 있어야
돈다. 표는 짓지 않는다. 모두 1분 40초쯤 걸린다.
"""

import json
import subprocess
import sys
import time
from collections.abc import Generator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Final

from lab import SERVERS, HasCallTimeout, Server, brief, leave, make_engine, out, versions
from network_cut import ALIVE, COUNTED, GIVE_UP, LONG, rules
from pydantic import BaseModel
from sqlalchemy import Connection, CursorResult, text

SECONDS: Final = 10
CHUNK: Final = 10
CUT_AFTER: Final = 1.0
QUICK: Final = 25
READY: Final = "준비됐다"
GUARDED: Final[Mapping[str, object]] = {**ALIVE, "tcp_user_timeout": 25_000}
EXTRA: Final[Mapping[str, Mapping[str, object] | None]] = {
    "plain": None,
    "alive": ALIVE,
    "guarded": GUARDED,
}
PAD: Final = 20_000
UNEVEN: Final = {
    "postgresql": (
        f"SELECT n, repeat('x', {PAD}) AS pad,"
        f" pg_sleep(CASE WHEN n <= {QUICK} THEN 0 ELSE 70 END)::text AS s"
        " FROM generate_series(1, 40) AS n"
    ),
    "mariadb": (
        f"SELECT seq AS n, REPEAT('x', {PAD}) AS pad, SLEEP(IF(seq <= {QUICK}, 0, 70)) AS s"
        " FROM seq_1_to_40"
    ),
    "mysql": (
        "WITH RECURSIVE r AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM r WHERE n < 40)"
        f" SELECT n, REPEAT('x', {PAD}) AS pad, SLEEP(IF(n <= {QUICK}, 0, 70)) AS s FROM r"
    ),
    "sqlserver": (
        "SELECT a.n, REPLICATE(CAST('x' AS VARCHAR(MAX)), 20000) AS pad,"
        f" CASE WHEN a.n <= {QUICK} THEN 0 ELSE"
        " (SELECT COUNT_BIG(*) FROM sys.all_columns x CROSS JOIN sys.all_columns y"
        " CROSS JOIN sys.all_columns z WHERE x.column_id * y.column_id + z.column_id = -a.n)"
        " END AS s FROM (SELECT TOP 40 CAST(ROW_NUMBER() OVER (ORDER BY (SELECT 1)) AS INT) AS n"
        " FROM sys.all_columns) a OPTION (MAXDOP 1)"
    ),
    "oracle": (
        f"SELECT a.n, RPAD('x', 4000, 'x') AS pad, CASE WHEN a.n <= {QUICK} THEN 0 ELSE"
        f" (SELECT COUNT(*) FROM ({COUNTED}) x CROSS JOIN ({COUNTED}) y CROSS JOIN ({COUNTED}) z"
        " WHERE MOD(x.n * y.n + z.n, 7) = 9 + a.n) END AS s"
        " FROM (SELECT LEVEL AS n FROM dual CONNECT BY LEVEL <= 40) a"
    ),
}


@dataclass(frozen=True, slots=True)
class Case:
    """항목 하나. `when`은 끊는 때(`between` 또는 `running`), `how`는 접속에 거는 설정이다."""

    server: str
    when: str
    how: str
    label: str


CASES: Final = (
    Case("postgresql", "between", "alive", "확인 신호만"),
    Case("postgresql", "between", "guarded", "확인 신호와 tcp_user_timeout 25초"),
    Case("postgresql", "running", "guarded", "확인 신호와 tcp_user_timeout 25초"),
    Case("mariadb", "between", "plain", "read_timeout은 제한 + 30초"),
    Case("mariadb", "running", "plain", "read_timeout은 제한 + 30초"),
    Case("mysql", "between", "plain", "read_timeout은 제한 + 30초"),
    Case("mysql", "running", "plain", "read_timeout은 제한 + 30초"),
    Case("sqlserver", "between", "plain", "timeout은 제한 그대로"),
    Case("sqlserver", "running", "plain", "timeout은 제한 그대로"),
    Case("oracle", "between", "plain", "call_timeout은 남은 시간"),
    Case("oracle", "running", "plain", "call_timeout은 제한 그대로"),
)
WHEN: Final = {"between": "묶음 사이", "running": "도는 중"}


class Report(BaseModel):
    """항목 하나의 결과. 시각은 부모와 자식이 같은 시계를 보는 `time.monotonic()`이다."""

    called: float
    returned: float
    left: float
    ended: str


def rearm(server: Server, connection: Connection, left: float) -> None:
    """묶음을 받기 전에 남은 시간을 제한으로 다시 건다. 두 데이터베이스만 건다(명세)."""
    milliseconds = max(1, round(left * 1000))
    if server.key == "postgresql":
        connection.exec_driver_sql(
            f"SET LOCAL statement_timeout = {milliseconds}",
            execution_options={"stream_results": False},
        )
    if server.key == "oracle":
        raw = connection.connection.dbapi_connection
        if not isinstance(raw, HasCallTimeout):
            raise TypeError("call_timeout이 없는 접속이다")
        raw.call_timeout = milliseconds


def ask(
    server: Server,
    connection: Connection,
    result: CursorResult[*tuple[object, ...]] | None,
    left: float,
) -> None:
    """끊긴 망에서 돌아오기를 기다릴 호출이다. `result`가 있으면 다음 묶음을 달라고 한다."""
    if result is None:
        connection.execute(text(LONG[server.key])).all()
        return
    rearm(server, connection, left)
    result.fetchmany(CHUNK)


def child(server: Server, when: str, how: str) -> None:
    engine = make_engine(
        server,
        server.admin,
        database=server.home,
        seconds=SECONDS,
        read_only=True,
        arraysize=CHUNK,
        extra=EXTRA[how],
    )
    connection = engine.connect().execution_options(stream_results=when == "between")
    started = time.monotonic()
    result: CursorResult[*tuple[object, ...]] | None = None
    if when == "between":
        result = connection.execute(text(UNEVEN[server.key]))
        for _ in range(2):
            rearm(server, connection, SECONDS - (time.monotonic() - started))
            result.fetchmany(CHUNK)
    print(READY, flush=True)
    if result is not None:
        # 부모가 망을 끊은 뒤에 한 줄을 보낸다.
        sys.stdin.readline()
    called = time.monotonic()
    left = float(SECONDS) if result is None else SECONDS - (called - started)
    try:
        ask(server, connection, result, left)
        ended = "오류 없이 끝났다"
    except Exception as error:
        ended = f"오류 {brief(error)}"
    report = Report(called=called, returned=time.monotonic(), left=left, ended=ended)
    print(report.model_dump_json(), flush=True)
    leave(connection)


@contextmanager
def cut(port: int) -> Generator[float]:
    """포트로 오가는 꾸러미를 버리게 하고 그 시각을 낸다. 끝나면 넣은 규칙만 지운다."""
    added: list[list[str]] = []
    try:
        for rule in rules(port):
            subprocess.run(["iptables", "-w", "-I", *rule], check=True)
            added.append(rule)
        yield time.monotonic()
    finally:
        for rule in added:
            subprocess.run(["iptables", "-w", "-D", *rule], check=True)


def start(case: Case) -> subprocess.Popen[str]:
    script = str(Path(__file__))
    return subprocess.Popen(
        [sys.executable, "-W", "ignore", script, "child", case.server, case.when, case.how],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def is_ready(process: subprocess.Popen[str]) -> bool:
    return process.stdout is not None and process.stdout.readline().strip() == READY


def finish(process: subprocess.Popen[str], cut_at: float) -> str:
    patience = max(1.0, GIVE_UP - (time.monotonic() - cut_at))
    try:
        printed, complaint = process.communicate(timeout=patience)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        return f"끊긴 지 {GIVE_UP}초가 지나도 돌아오지 않아 프로세스를 끝냈다"
    lines = printed.strip().splitlines()
    if process.returncode != 0 or not lines:
        return f"프로세스가 {process.returncode}로 끝났다: {complaint.strip()[-300:]}"
    report = Report.model_validate(json.loads(lines[-1]))
    return (
        f"끊긴 뒤 {report.returned - cut_at:.2f}초에 돌아왔다(부른 때부터"
        f" {report.returned - report.called:.2f}초, 부를 때 남은 시간 {report.left:.2f}초),"
        f" {report.ended}"
    )


def measure(server: Server) -> list[str]:
    cases = [case for case in CASES if case.server == server.key]
    processes = [start(case) for case in cases]
    ready = [is_ready(process) for process in processes]
    if not all(ready):
        for process in processes:
            process.kill()
        complaints = [process.communicate()[1].strip()[-300:] for process in processes]
        return [f"[{server.key}] 준비하지 못했다: {complaints}"]
    time.sleep(CUT_AFTER)
    lines: list[str] = []
    with cut(server.port) as cut_at:
        for process in processes:
            if process.stdin is not None:
                process.stdin.write("\n")
                process.stdin.flush()
        for case, process in zip(cases, processes, strict=True):
            head = f"[{server.key}] {WHEN[case.when]}, 제한 {SECONDS}초, {case.label}"
            lines.append(f"{head}: {finish(process, cut_at)}")
    return lines


def main() -> None:
    if sys.argv[1:2] == ["child"]:
        child(SERVERS[sys.argv[2]], sys.argv[3], sys.argv[4])
        return
    names = ("sqlalchemy", "psycopg", "PyMySQL", "pymssql", "oracledb")
    out("잰 판: " + ", ".join(f"{name} {version(name)}" for name in names))
    chosen = [SERVERS[key] for key in sys.argv[1:] or list(SERVERS)]
    with ThreadPoolExecutor(max_workers=len(chosen)) as pool:
        for lines in pool.map(measure, chosen):
            out("\n".join(lines))
    for server in chosen:
        out(f"== {server.name}: {versions(server)}")


if __name__ == "__main__":
    main()
