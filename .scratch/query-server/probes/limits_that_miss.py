"""조회에 건 시간 제한이 듣지 않을 수 있는 때 셋을 데이터베이스 다섯에서 잰다. 제한을 0으로 건 때,
SQL 문이 도는 동안 데이터베이스 프로그램이 멈춘 때, 이미 멈춘 데이터베이스에 접속하는 때다.
`network_cut.py`와 `network_cut_between.py`는 망이 끊겨 꾸러미가 오가지 않는 때를 쟀다. 여기서는
기계와 망은 살아 있어서 꾸러미를 받았다는 답은 오는데 데이터베이스만 아무 말도 하지 않는다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python -W ignore .scratch/query-server/probes/limits_that_miss.py \
        > .scratch/query-server/probes/limits_that_miss.out.txt

재는 방법
- "제한 0": SQL 문의 제한을 0으로 걸고 3초쯤 걸리는 문장을 실행해, 바로 끊기는지 끝까지 도는지 본다.
- "도는 중에 멈춤": 70초 걸리는 SELECT를 제한 5초로 보내고 1초쯤 뒤에 `docker pause`로 그 컨테이너의
  프로그램을 모두 멈춘다. PostgreSQL에는 명세가 정한 확인 신호(TCP keepalive. 10초 뒤부터 5초마다 세
  번)와 `tcp_user_timeout` 25초를 함께 건다.
- "멈춘 데에 접속": 멈춘 컨테이너에 접속한다. 접속의 제한은 10초다. MariaDB와 MySQL에는
  `read_timeout`(SQL 문의 제한 + 30초)도 걸려 있다.
- 부른 때부터 돌아올 때까지의 시간과 오류를 찍는다. 멈춘 지 90초가 지나도 돌아오지 않으면
  컨테이너를 다시 돌리고, 그 뒤 30초 안에 돌아오는지를 더 본다.

데이터베이스 다섯을 나란히 재고, 항목마다 새 프로세스를 쓴다.
컨테이너의 이름은 README.md의 명령이 붙인 것이다. 표는 짓지 않는다. 모두 1분 40초쯤 걸린다.
"""

import json
import subprocess
import sys
import time
from collections.abc import Generator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from typing import Final

from lab import SERVERS, Server, brief, leave, make_engine, out, versions
from network_cut import GIVE_UP, LONG
from network_cut_between import GUARDED, READY
from pydantic import BaseModel
from sqlalchemy import Connection, Engine, text

SECONDS: Final = 5
FREEZE_AFTER: Final = 1.0
AFTER_THAW: Final = 30
CONTAINERS: Final = {
    "postgresql": "qs-pg",
    "mariadb": "qs-maria",
    "mysql": "qs-mysql",
    "sqlserver": "qs-mssql",
    "oracle": "qs-oracle",
}
# 3초쯤 걸리는 문장. MySQL은 제한에 걸려도 오류 없이 1을 내므로 나온 값도 찍는다. SQL Server의
# WAITFOR는 이 컨테이너에서 적은 시간보다 1~2초 일찍 끝나(손으로 봤다) 5초로 적는다.
NAP: Final = {
    "postgresql": "SELECT pg_sleep(3)::text",
    "mariadb": "SELECT SLEEP(3)",
    "mysql": "SELECT SLEEP(3)",
    "sqlserver": "WAITFOR DELAY '00:00:05' SELECT 0 AS s",
    "oracle": "BEGIN DBMS_SESSION.SLEEP(3); END;",
}
WHEN: Final = {"running": "도는 중에 멈춤", "connecting": "멈춘 데에 접속"}


class Report(BaseModel):
    """항목 하나의 결과. 자식 프로세스가 JSON 한 줄로 내고 부모가 읽는다."""

    seconds: float
    ended: str


def extra(server: Server) -> Mapping[str, object] | None:
    return GUARDED if server.key == "postgresql" else None


def without_limit(server: Server) -> str:
    engine = make_engine(server, server.admin, database=server.home, seconds=0)
    with engine.connect() as connection:
        started = time.monotonic()
        try:
            result = connection.exec_driver_sql(NAP[server.key])
            value: object = result.scalar_one() if result.returns_rows else "없다"
            ended = f"오류 없이 끝났다(나온 값 {value!r})"
        except Exception as error:
            ended = f"오류 {brief(error)}"
        seconds = time.monotonic() - started
    return f"[{server.key}] 제한 0, 3초쯤 걸리는 문장: {seconds:.2f}초에 {ended}"


def ask(server: Server, engine: Engine, connection: Connection | None) -> Connection:
    """접속이 있으면 오래 걸리는 문장을 보내고, 없으면 접속한다. 돌아오기를 기다릴 호출이다."""
    if connection is None:
        return engine.connect()
    connection.execute(text(LONG[server.key])).all()
    return connection


def child(server: Server, when: str) -> None:
    engine = make_engine(
        server,
        server.admin,
        database=server.home,
        seconds=SECONDS,
        read_only=True,
        extra=extra(server),
    )
    connection = engine.connect() if when == "running" else None
    print(READY, flush=True)
    called = time.monotonic()
    try:
        connection = ask(server, engine, connection)
        ended = "오류 없이 끝났다"
    except Exception as error:
        ended = f"오류 {brief(error)}"
    report = Report(seconds=time.monotonic() - called, ended=ended)
    print(report.model_dump_json(), flush=True)
    if connection is not None:
        leave(connection)


def docker(action: str, container: str) -> None:
    subprocess.run(["docker", action, container], check=True, stdout=subprocess.DEVNULL)


@contextmanager
def frozen(container: str) -> Generator[float]:
    """컨테이너의 프로그램을 모두 멈추고 그 시각을 낸다. 끝나면 다시 돌린다."""
    docker("pause", container)
    try:
        yield time.monotonic()
    finally:
        docker("unpause", container)


def start(server: Server, when: str) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-W", "ignore", str(Path(__file__)), "child", server.key, when],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def is_ready(process: subprocess.Popen[str]) -> bool:
    return process.stdout is not None and process.stdout.readline().strip() == READY


def finish(process: subprocess.Popen[str], patience: float) -> str | None:
    """돌아온 호출의 결과를 낸다. 기다리는 동안 돌아오지 않으면 그대로 두고 None을 낸다."""
    try:
        printed, complaint = process.communicate(timeout=patience)
    except subprocess.TimeoutExpired:
        return None
    lines = printed.strip().splitlines()
    if process.returncode != 0 or not lines:
        return f"프로세스가 {process.returncode}로 끝났다: {complaint.strip()[-300:]}"
    report = Report.model_validate(json.loads(lines[-1]))
    return f"부른 때부터 {report.seconds:.2f}초에 돌아왔다, {report.ended}"


def finish_after_thaw(process: subprocess.Popen[str]) -> str:
    thawed_at = time.monotonic()
    ended = finish(process, AFTER_THAW)
    if ended is None:
        process.kill()
        process.communicate()
        return f"다시 돌린 지 {AFTER_THAW}초가 지나도 돌아오지 않아 프로세스를 끝냈다"
    return f"다시 돌리자 {time.monotonic() - thawed_at:.1f}초 안에 돌아왔다({ended})"


def measure(server: Server) -> list[str]:
    lines = [without_limit(server)]
    running = start(server, "running")
    if not is_ready(running):
        running.kill()
        return [
            *lines,
            f"[{server.key}] 준비하지 못했다: {running.communicate()[1].strip()[-300:]}",
        ]
    time.sleep(FREEZE_AFTER)
    with frozen(CONTAINERS[server.key]) as frozen_at:
        waiting = {"running": running, "connecting": start(server, "connecting")}
        ended = {
            when: finish(process, max(1.0, GIVE_UP - (time.monotonic() - frozen_at)))
            for when, process in waiting.items()
        }
    for when, process in waiting.items():
        limit = f"제한 {SECONDS}초" if when == "running" else "접속의 제한 10초"
        said = ended[when]
        if said is None:
            said = f"멈춘 지 {GIVE_UP}초가 지나도 돌아오지 않았다. {finish_after_thaw(process)}"
        lines.append(f"[{server.key}] {WHEN[when]}, {limit}: {said}")
    return lines


def main() -> None:
    if sys.argv[1:2] == ["child"]:
        child(SERVERS[sys.argv[2]], sys.argv[3])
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
