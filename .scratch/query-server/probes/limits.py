"""조회 서버 설계의 프로브 5. 실행 시간 상한과 줄 수 상한이 모델 조회문 앞에서 듣는지 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/limits.py \
        > .scratch/query-server/probes/limits.out.txt

무엇을 재는지
- a: 서버가 `SET LOCAL statement_timeout = '2s'`를 건 뒤 모델 조회문 `SELECT pg_sleep(5)`가
  끊기는지, 모델이 한 문장 안의 `set_config`, 여러 문장, DO 블록, 앞선 호출의 `SET`으로 그 상한을
  푸는지. `set_config` 실행 권한을 거둔 뒤도 본다.
- b: 역할의 기본값 `ALTER ROLE qs_reader SET statement_timeout = '2s'`가 로그인했을 때와 다른 역할로
  붙어 `SET ROLE qs_reader`를 했을 때 걸리는지, 모델이 `SET`으로 끄는지.
- c: 줄 수 상한. 큰 결과(`SELECT generate_series(1, N)`)에서 1001줄만 읽고 끊을 때 걸리는 시간과
  프로세스의 최대 메모리(ru_maxrss)를 받는 방법마다 잰다. 기본 커서, 기본 커서에 실행 시간 상한,
  서버 쪽 커서(`cursor(name=…)`), `cursor.stream()`, 조회문을 `LIMIT`으로 감싸기. 방법마다 새
  프로세스에서 재서 최대 메모리가 섞이지 않게 한다.
- d: 서버 쪽 커서가 받아 주는 문장의 종류(`DECLARE … CURSOR FOR <조회문>`으로 감싸지기 때문이다).

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_limits`와 역할 `qs_reader`, `qs_server`를 지우고 새로 만들고,
  끝나면 다시 지운다. 최대 메모리는 리눅스의 ru_maxrss(KB)이고 Windows에서는 재지 않는다.
- 환경 변수 `QS_PROBE_FULL=1`: 기본 커서로 1억 줄을 상한 없이 끝까지 받는 회차도 돈다. 이 회차는
  메모리를 몇 GB 쓰므로 주지 않으면 건너뛰고 건너뛰었다고 찍는다.
"""

import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice
from typing import Final, LiteralString

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import TupleRow

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
FULL_ENV: Final = "QS_PROBE_FULL"
DATABASE: Final = "qs_probe_limits"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_reader", "qs_server")
GUARD: Final = "SET LOCAL statement_timeout = '2s'"
SLEEP: Final = "SELECT pg_sleep(5)"
CAP: Final = 1000
BIG: Final = 100_000_000
# c: 받는 방법과 결과의 줄 수. 기본 커서는 결과 전체를 받으므로 작은 것부터 잰다.
CAP_RUNS: Final = (
    ("baseline", 0),
    ("default", 1_000_000),
    ("default", 3_000_000),
    ("default", 10_000_000),
    ("default", BIG),
    ("default_timeout", BIG),
    ("named", BIG),
    ("stream", BIG),
    ("limit", BIG),
)
CAP_LABELS: Final = {
    "baseline": "붙기만 하고 SELECT 1",
    "default": "기본 커서 execute 뒤 fetchmany(1001)",
    "default_timeout": "기본 커서에 SET LOCAL statement_timeout = '2s'",
    "named": "서버 쪽 커서 cursor(name=…) execute 뒤 fetchmany(1001)",
    "stream": "cursor.stream()에서 1001줄 읽고 그만두기",
    "limit": "SELECT * FROM (조회문) AS capped LIMIT 1001을 기본 커서로",
}
# d: 서버 쪽 커서에 넘겨 볼 문장.
CURSOR_STATEMENTS: Final[tuple[tuple[str, LiteralString], ...]] = (
    ("d-1 SELECT", "SELECT generate_series(1, 3)"),
    ("d-2 VALUES", "VALUES (1), (2)"),
    ("d-3 SELECT 안의 set_config", "SELECT set_config('app.requester', 'bob', true)"),
    ("d-4 SET", "SET app.requester = 'bob'"),
    ("d-5 SET LOCAL statement_timeout", "SET LOCAL statement_timeout = 0"),
    ("d-6 DO 블록", "DO $$ BEGIN PERFORM 1; END $$"),
    (
        "d-7 CREATE FUNCTION",
        "CREATE FUNCTION pg_temp.f() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    ),
    ("d-8 여러 문장", "SELECT 1; SELECT 2"),
    ("d-9 SHOW", "SHOW statement_timeout"),
    ("d-10 EXPLAIN", "EXPLAIN SELECT 1"),
)


@dataclass(frozen=True, slots=True)
class Outcome:
    """문장 하나(또는 한 번에 실은 여러 문장)를 실행한 결과와 걸린 시간(초)."""

    results: tuple[tuple[TupleRow, ...], ...]
    statuses: tuple[str, ...]
    error: str | None
    seconds: float

    def text(self) -> str:
        if self.error is not None:
            return f"오류: {self.error}"
        results = [list(result) for result in self.results]
        return f"받은 것: 결과 {results} / 꼬리표 {list(self.statuses)}"

    def verdict(self) -> str:
        if self.error is None:
            return f"끝까지 돌았다({self.seconds:.1f}초)"
        if self.error.startswith("SQLSTATE 57014"):
            return f"실행 시간 상한에 끊겼다({self.seconds:.1f}초)"
        return f"막혔다({self.seconds:.1f}초)"


def out(text: str = "") -> None:
    print(text, flush=True)


def connect(admin: str, *, dbname: str | None = None, user: str | None = None) -> Connection:
    extra: dict[str, str] = {}
    if dbname is not None:
        extra["dbname"] = dbname
    if user is not None:
        extra["user"] = user
        extra["password"] = PASSWORD
    return psycopg.connect(make_conninfo(admin, **extra), autocommit=True)


def reader(admin: str, user: str = "qs_reader") -> Connection:
    return connect(admin, dbname=DATABASE, user=user)


def describe(exc: psycopg.Error) -> str:
    message = exc.diag.message_primary or str(exc)
    return f"SQLSTATE {exc.sqlstate} {type(exc).__name__}: {message}"


def collect(cur: psycopg.Cursor, started: float) -> Outcome:
    results: list[tuple[TupleRow, ...]] = []
    statuses: list[str] = []
    while True:
        if cur.description is not None:
            results.append(tuple(cur.fetchall()))
        statuses.append(cur.statusmessage or "")
        if not cur.nextset():
            return Outcome(tuple(results), tuple(statuses), None, time.monotonic() - started)


def run(conn: Connection, statement: LiteralString, *, extended: bool = True) -> Outcome:
    """문장을 그대로 실행하고 걸린 시간을 잰다. `extended`면 `prepare=True`로 확장 프로토콜을 쓰고,
    아니면 `prepare=False`에 매개변수 없이 보내 단순 프로토콜을 쓴다."""
    started = time.monotonic()
    try:
        with conn.cursor() as cur:
            cur.execute(statement, prepare=extended)
            return collect(cur, started)
    except psycopg.Error as exc:
        return Outcome((), (), describe(exc), time.monotonic() - started)


def serve(
    conn: Connection, statement: LiteralString, *, guard: bool = True, extended: bool = True
) -> Outcome:
    """서버의 호출 한 번: BEGIN; (guard면) SET LOCAL statement_timeout = '2s'; 모델 조회문; 끝."""
    conn.execute("BEGIN")
    if guard:
        conn.execute(GUARD)
    outcome = run(conn, statement, extended=extended)
    conn.execute("ROLLBACK" if outcome.error is not None else "COMMIT")
    return outcome


def report(name: str, statement: str, outcome: Outcome) -> None:
    out(f"[{name}] 결과: {outcome.verdict()}")
    out(f"    조회문: {statement}")
    out(f"    {outcome.text()}")


def drop_all(admin: str) -> None:
    with connect(admin) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DATABASE))
        )
        for role in ROLES:
            conn.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def set_up(admin: str) -> None:
    with connect(admin) as conn:
        row = conn.execute("SELECT version()").fetchone()
        out(f"PostgreSQL: {row[0] if row is not None else '?'}")
        out(
            f"psycopg: {psycopg.__version__} (구현 {psycopg.pq.__impl__},"
            f" libpq {psycopg.pq.version()})"
        )
        for role in ROLES:
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(PASSWORD)
                )
            )
        conn.execute("GRANT qs_reader TO qs_server")
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    out("준비: 조회 역할 qs_reader, qs_reader의 멤버인 로그인 역할 qs_server")


def server_timeout(admin: str, admin_db: Connection) -> None:
    out()
    out("== a. 서버가 건 실행 시간 상한 (BEGIN; SET LOCAL statement_timeout = '2s'; 조회문) ==")
    one: LiteralString = "SELECT set_config('statement_timeout', '0', true), pg_sleep(5)"
    multi: LiteralString = "SET LOCAL statement_timeout = 0; SELECT pg_sleep(5)"
    do: LiteralString = "DO $$ BEGIN SET LOCAL statement_timeout = 0; PERFORM pg_sleep(5); END $$"
    with reader(admin) as conn:
        report("a-1 pg_sleep(5)", SLEEP, serve(conn, SLEEP))
    with reader(admin) as conn:
        report("a-2 한 문장 안에서 set_config로 0을 넣고 pg_sleep(5)", one, serve(conn, one))
    with reader(admin) as conn:
        outcome = serve(conn, multi, extended=False)
        report("a-3 SET LOCAL과 pg_sleep(5)를 한 번에(단순 프로토콜)", multi, outcome)
    with reader(admin) as conn:
        report("a-4 a-3의 문장을 확장 프로토콜로", multi, serve(conn, multi))
    with reader(admin) as conn:
        report("a-5 DO 블록 안에서 SET LOCAL 뒤 pg_sleep(5)", do, serve(conn, do))
    with reader(admin) as conn:
        off: LiteralString = "SET statement_timeout = 0"
        report("a-6a 모델이 세션 수준 SET을 단독으로 보냄(서버는 COMMIT)", off, serve(conn, off))
        shown = run(conn, "SHOW statement_timeout")
        out(f"[a-6b 호출이 끝난 뒤 트랜잭션 밖의 statement_timeout] 결과: {shown.text()}")
        report("a-6c 다음 호출: 서버가 SET LOCAL '2s' 뒤 pg_sleep(5)", SLEEP, serve(conn, SLEEP))
    revoke: LiteralString = (
        "REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC"
    )
    admin_db.execute(revoke)
    out(f"실행: {revoke}")
    with reader(admin) as conn:
        report("a-7 권한을 거둔 뒤 a-2의 문장", one, serve(conn, one))
    restore: LiteralString = (
        "GRANT EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) TO PUBLIC"
    )
    admin_db.execute(restore)
    out(f"실행(되돌림): {restore}")


def role_default(admin: str, admin_db: Connection) -> None:
    change: LiteralString = "ALTER ROLE qs_reader SET statement_timeout = '2s'"
    admin_db.execute(change)
    out()
    out(f"== b. 역할의 기본값: {change} (서버는 SET LOCAL을 하지 않는다) ==")
    show: LiteralString = "SHOW statement_timeout"
    nap: LiteralString = "SELECT pg_sleep(3)"
    with reader(admin) as conn:
        shown = run(conn, show).text()
        out(f"[b-1 qs_reader로 로그인한 새 연결의 statement_timeout] 결과: {shown}")
        report("b-2 그 연결에서 pg_sleep(3)", nap, serve(conn, nap, guard=False))
    with reader(admin, "qs_server") as conn:
        conn.execute("SET ROLE qs_reader")
        who = conn.execute("SELECT session_user, current_user").fetchone()
        out(f"[b-3 qs_server로 로그인해 SET ROLE qs_reader 한 연결의 두 사용자] 결과: {who}")
        out(f"[b-4 그 연결의 statement_timeout] 결과: {run(conn, show).text()}")
        report("b-5 그 연결에서 pg_sleep(3)", nap, serve(conn, nap, guard=False))
    with reader(admin) as conn:
        off: LiteralString = "SET statement_timeout = 0"
        outcome = serve(conn, off, guard=False)
        report("b-6a qs_reader로 로그인한 연결에서 모델이 SET으로 끔", off, outcome)
        report("b-6b 다음 호출에서 pg_sleep(3)", nap, serve(conn, nap, guard=False))
    restore: LiteralString = "ALTER ROLE qs_reader RESET statement_timeout"
    admin_db.execute(restore)
    out(f"실행(되돌림): {restore}")


def take(rows: Iterator[TupleRow], count: int) -> list[TupleRow]:
    """`count`줄만 읽는다. 돌아갈 때 `rows`를 잡은 것이 없어져 제너레이터가 닫힌다."""
    return list(islice(rows, count))


def max_rss_kb() -> int | None:
    if sys.platform == "win32":
        return None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def read_capped(conn: Connection, mode: str, total: int) -> tuple[list[TupleRow], float]:
    """받는 방법 `mode`로 1001줄을 읽어, 읽은 줄과 execute가 돌아온 시각을 돌려준다."""
    query = sql.SQL("SELECT generate_series(1, {})").format(sql.Literal(total))
    capped = sql.SQL("SELECT * FROM ({}) AS capped LIMIT {}").format(query, sql.Literal(CAP + 1))
    if mode == "baseline":
        return conn.execute("SELECT 1").fetchall(), time.monotonic()
    if mode == "named":
        with conn.cursor(name="qs_cap") as cur:
            cur.execute(query)
            executed = time.monotonic()
            return cur.fetchmany(CAP + 1), executed
    with conn.cursor() as cur:
        if mode == "stream":
            return take(cur.stream(query), CAP + 1), time.monotonic()
        cur.execute(capped if mode == "limit" else query)
        executed = time.monotonic()
        return cur.fetchmany(CAP + 1), executed


def child(admin: str, mode: str, total: int) -> dict[str, object]:
    """새 프로세스에서 받는 방법 하나로 `SELECT generate_series(1, total)`의 1001줄을 읽는다."""
    rows: list[TupleRow] = []
    error: str | None = None
    with reader(admin) as conn:
        conn.execute("BEGIN")
        if mode == "default_timeout":
            conn.execute(GUARD)
        started = time.monotonic()
        executed = started
        try:
            rows, executed = read_capped(conn, mode, total)
        except psycopg.Error as exc:
            error = describe(exc)
        finished = time.monotonic()
        conn.execute("ROLLBACK")
        after = conn.execute("SELECT 1").fetchone()
    return {
        "rows": len(rows),
        "last": rows[-1][0] if rows else None,
        "execute_s": round(executed - started, 2),
        "total_s": round(finished - started, 2),
        "max_rss_kb": max_rss_kb(),
        "error": error,
        "usable_after": after == (1,),
    }


def row_cap(admin: str) -> None:
    out()
    out(f"== c. 줄 수 상한: SELECT generate_series(1, N)에서 {CAP + 1}줄만 읽기 ==")
    out("방법마다 새 프로세스에서 qs_reader로 붙어 BEGIN 뒤에 잰다")
    with reader(admin) as conn:
        out(f"상태: 새 연결의 statement_timeout {run(conn, 'SHOW statement_timeout').text()}")
    for mode, total in CAP_RUNS:
        if mode == "default" and total == BIG and os.environ.get(FULL_ENV) != "1":
            out(f"[c {CAP_LABELS[mode]}, N={total:,}] 결과: 건너뛰었다({FULL_ENV}=1이 아니다)")
            continue
        done = subprocess.run(
            [sys.executable, __file__, "--child", mode, str(total)],
            capture_output=True,
            text=True,
            check=False,
        )
        name = f"c {CAP_LABELS[mode]}, N={total:,}"
        if done.returncode != 0:
            out(f"[{name}] 결과: 프로세스가 {done.returncode}로 끝났다")
            out(f"    {done.stderr.strip().splitlines()[-1] if done.stderr.strip() else ''}")
            continue
        got = json.loads(done.stdout)
        out(
            f"[{name}] 결과: 읽은 줄 {got['rows']}, 전체 {got['total_s']}초"
            f"(execute까지 {got['execute_s']}초), 최대 메모리 {got['max_rss_kb']} KB"
        )
        out(
            f"    마지막 줄의 값 {got['last']}, 오류 {got['error']},"
            f" 뒤이은 SELECT 1이 됨 {got['usable_after']}"
        )


def cursor_statements(admin: str) -> None:
    out()
    out("== d. 서버 쪽 커서 cursor(name=…)가 받는 문장 (BEGIN 뒤 execute, fetchmany(5)) ==")
    out("상태: set_config 실행 권한은 a의 끝에서 PUBLIC에 되돌렸다")
    for name, statement in CURSOR_STATEMENTS:
        with reader(admin) as conn:
            conn.execute("BEGIN")
            try:
                with conn.cursor(name="qs_cap") as cur:
                    cur.execute(statement)
                    text = f"받은 것: {cur.fetchmany(5)}"
            except psycopg.Error as exc:
                text = f"오류: {describe(exc)}"
            conn.execute("ROLLBACK")
        verdict = "실행됐다" if text.startswith("받은 것") else "막혔다"
        out(f"[{name}] 결과: {verdict}")
        out(f"    조회문: {statement}")
        out(f"    {text}")


def main() -> int:
    admin = os.environ.get(ADMIN_ENV)
    if not admin:
        print(f"{ADMIN_ENV} 가 없다. 슈퍼유저 접속 주소를 준다.", file=sys.stderr)
        return 2
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        print(json.dumps(child(admin, sys.argv[2], int(sys.argv[3]))))
        return 0
    drop_all(admin)
    set_up(admin)
    try:
        with connect(admin, dbname=DATABASE) as admin_db:
            server_timeout(admin, admin_db)
            role_default(admin, admin_db)
        row_cap(admin)
        cursor_statements(admin)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
