"""조회가 도는 중에 데이터베이스와의 망이 끊겨 답도 끊겼다는 알림도 오지 않을 때, 드라이버의 호출이
몇 초 뒤에 무엇으로 돌아오는지 잰다. 돌아오지 않는 호출이 남아 있는 동안 그 연결로 다시 붙지 않는
규칙을 쓰려면, 남은 호출이 언젠가 돌아와야 하기 때문이다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python -W ignore .scratch/query-server/probes/network_cut.py \
        > .scratch/query-server/probes/network_cut.out.txt

재는 방법
- 시간 제한 2초를 `lab.py`가 거는 그대로 걸고, 60초 넘게 걸리는 SELECT를 보낸다. 1초 뒤에 이
  기계의 방화벽(`iptables`)이 그 데이터베이스의 포트로 오가는 꾸러미를 모두 버리게 한다. 버리기만
  하고 거절을 알리지 않으므로 드라이버에게는 상대가 말없이 사라진 것으로 보인다.
- 호출이 돌아온 때와 오류, 그 뒤 접속을 버리는 데 걸린 시간을 찍는다. 90초가 지나도 돌아오지
  않으면 프로세스를 끝내고 그렇게 적는다.
- PostgreSQL은 둘로 잰다. 드라이버의 처음 설정 그대로일 때와, 답이 없는 상대를 찾는 확인 신호(TCP
  keepalive)를 10초 뒤부터 5초마다 세 번 보내게 할 때(`keepalives_idle=10`, `keepalives_interval=5`,
  `keepalives_count=3`)다. 나머지 넷은 제품이 거는 설정 하나로 잰다.

하나씩 차례로 재고, 항목마다 새 프로세스를 쓴다. 방화벽의 규칙은 항목마다 넣었다가 끝나면 지운다.
리눅스의 root와 `iptables`가 있어야 돈다. 표는 짓지 않는다.
"""

import json
import subprocess
import sys
import threading
import time
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Final

from lab import SERVERS, Server, brief, leave, make_engine, out, versions
from pydantic import BaseModel
from sqlalchemy import text

SECONDS: Final = 2
CUT_AFTER: Final = 1.0
GIVE_UP: Final = 90
ALIVE: Final[Mapping[str, object]] = {
    "keepalives_idle": 10,
    "keepalives_interval": 5,
    "keepalives_count": 3,
}
COUNTED: Final = "SELECT LEVEL AS n FROM dual CONNECT BY LEVEL <= 10000"
LONG: Final = {
    "postgresql": "SELECT pg_sleep(70)::text AS s",
    "mariadb": "SELECT SLEEP(70) AS s",
    "mysql": "SELECT SLEEP(70) AS s",
    "sqlserver": (
        "SELECT COUNT_BIG(*) AS s FROM sys.all_columns a CROSS JOIN sys.all_columns b"
        " CROSS JOIN sys.all_columns c WHERE a.column_id * b.column_id + c.column_id = -1"
        " OPTION (MAXDOP 1)"
    ),
    "oracle": (
        f"SELECT COUNT(*) AS s FROM ({COUNTED}) a CROSS JOIN ({COUNTED}) b"
        f" CROSS JOIN ({COUNTED}) c WHERE MOD(a.n * b.n + c.n, 7) = 9"
    ),
}
CASES: Final = (
    ("postgresql", "plain", "처음 설정 그대로"),
    ("postgresql", "alive", "확인 신호를 10초 뒤부터 5초마다 세 번"),
    ("mariadb", "plain", "read_timeout은 제한 + 30초"),
    ("mysql", "plain", "read_timeout은 제한 + 30초"),
    ("sqlserver", "plain", "timeout은 제한 그대로"),
    ("oracle", "plain", "call_timeout은 제한 그대로"),
)


class Report(BaseModel):
    """항목 하나의 결과. 자식 프로세스가 JSON 한 줄로 내고 부모가 읽는다."""

    seconds: float
    leave_seconds: float
    ended: str


def rules(port: int) -> list[list[str]]:
    lo = ["INPUT", "-i", "lo", "-p", "tcp"]
    return [[*lo, side, str(port), "-j", "DROP"] for side in ("--dport", "--sport")]


@contextmanager
def cutting(port: int) -> Generator[None]:
    """`CUT_AFTER`초 뒤에 포트를 막고, 끝나면 그 규칙만 지운다."""
    added: list[list[str]] = []

    def cut() -> None:
        for rule in rules(port):
            subprocess.run(["iptables", "-I", *rule], check=True)
            added.append(rule)

    timer = threading.Timer(CUT_AFTER, cut)
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        timer.join()
        for rule in added:
            subprocess.run(["iptables", "-D", *rule], check=True)


def child(server: Server, how: str) -> None:
    engine = make_engine(
        server,
        server.admin,
        database=server.home,
        seconds=SECONDS,
        read_only=True,
        extra=ALIVE if how == "alive" else None,
    )
    connection = engine.connect()
    print("붙었다", flush=True)
    started = time.perf_counter()
    try:
        connection.execute(text(LONG[server.key])).all()
        ended = "오류 없이 끝났다"
    except Exception as error:
        ended = f"오류 {brief(error)}"
    seconds = time.perf_counter() - started
    leaving = time.perf_counter()
    leave(connection)
    report = Report(seconds=seconds, leave_seconds=time.perf_counter() - leaving, ended=ended)
    print(report.model_dump_json(), flush=True)


def spawn(server: Server, how: str) -> Report | str:
    command = [sys.executable, "-W", "ignore", str(Path(__file__)), "child", server.key, how]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if process.stdout is None or process.stdout.readline().strip() != "붙었다":
        process.kill()
        return f"붙지 못했다: {process.communicate()[1].strip()[-300:]}"
    with cutting(server.port):
        try:
            printed, complaint = process.communicate(timeout=GIVE_UP)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            return f"{GIVE_UP}초가 지나도 돌아오지 않아 프로세스를 끝냈다"
    lines = printed.strip().splitlines()
    if process.returncode != 0 or not lines:
        return f"프로세스가 {process.returncode}로 끝났다: {complaint.strip()[-300:]}"
    return Report.model_validate(json.loads(lines[-1]))


def main() -> None:
    if sys.argv[1:2] == ["child"]:
        child(SERVERS[sys.argv[2]], sys.argv[3])
        return
    names = ("sqlalchemy", "psycopg", "PyMySQL", "pymssql", "oracledb")
    out("잰 판: " + ", ".join(f"{name} {version(name)}" for name in names))
    chosen = sys.argv[1:] or list(SERVERS)
    for key, how, label in CASES:
        if key not in chosen:
            continue
        server = SERVERS[key]
        report = spawn(server, how)
        head = f"[{key}] 제한 {SECONDS}초, 망은 {CUT_AFTER:g}초에 끊김, {label}"
        if isinstance(report, str):
            out(f"{head}: {report}")
            continue
        out(
            f"{head}: {report.seconds:.2f}초에 돌아왔다, 접속 버리기 {report.leave_seconds:.2f}초,"
            f" {report.ended}"
        )
    for key in chosen:
        out(f"== {SERVERS[key].name}: {versions(SERVERS[key])}")


if __name__ == "__main__":
    main()
