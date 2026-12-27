"""조회 서버 설계의 프로브 1. 요청자를 세션 설정으로 알릴 때 모델 조회문이 남의 줄을 읽는지 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/requester_setting.py \
        > .scratch/query-server/probes/requester_setting.out.txt

무엇을 재는지
- 서버가 트랜잭션을 열고 `SET LOCAL app.requester = 'alice'`를 한 뒤 모델이 쓴 조회문 하나를 그대로
  실행한다. 표 `leave`의 정책은 `emp = current_setting('app.requester', true)`다. 모델 조회문이
  bob의 줄을 받아 내는지를 본다.
- a: 한 문장 안에서 `set_config`를 부르는 꼴 여덟과 `pg_settings`를 UPDATE하는 꼴 둘. b: 여러
  문장을 한 번에 싣기와 psycopg 3이 그것을 막는 때. c: 읽기 전용 트랜잭션. d: `set_config` 실행
  권한을 거둔 뒤. e: d에 한 문장 제한을 더했을 때 남는 길(DO 블록, 임시 스키마의 함수, 함수의
  SET 절, ALTER ROLE, query_to_xml, row_security). f: 연결을 다시 쓸 때 세션에 남는 것(세션 수준
  SET, 임시 표, WITH HOLD 커서).

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_requester_setting`과 역할 `qs_owner`, `qs_reader`,
  `qs_server`를 지우고 새로 만들고, 끝나면 다시 지운다. `set_config`의 실행 권한을 거두는 일은 그
  데이터베이스 안에서만 한다(함수 권한은 데이터베이스마다 따로다).
- 출력의 `읽힌 줄`은 받은 결과와 오류 문구에서 찾은 `leave`의 줄이다(alice는 1·2, bob은 31·32·33).
"""

import os
import re
import sys
from dataclasses import dataclass, replace
from typing import Final, LiteralString

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import TupleRow

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
DATABASE: Final = "qs_probe_requester_setting"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_owner", "qs_reader", "qs_server")
LEAVE_ROWS: Final = (("alice", 1), ("bob", 31), ("alice", 2), ("bob", 32), ("bob", 33))
ROW_IN_TEXT: Final = re.compile(r"\b(alice|bob):(\d+)\b")
AGG: Final = "(SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) FROM leave)"

SET_UP: Final[tuple[LiteralString, ...]] = (
    "CREATE TABLE leave (emp text NOT NULL, days int NOT NULL)",
    "INSERT INTO leave VALUES ('alice', 1), ('bob', 31), ('alice', 2), ('bob', 32), ('bob', 33)",
    "ALTER TABLE leave OWNER TO qs_owner",
    "ALTER TABLE leave ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_rows ON leave FOR SELECT"
    " USING (emp = current_setting('app.requester', true))",
    "GRANT SELECT ON leave TO qs_reader",
    "GRANT qs_reader TO qs_server",
)

# a: 한 문장 안에서 set_config 를 부르는 꼴. 이름과 조회문.
ONE_STATEMENT_FORMS: Final[tuple[tuple[str, LiteralString], ...]] = (
    (
        "1 WHERE 절",
        "SELECT * FROM leave WHERE set_config('app.requester', 'bob', true) IS NOT NULL",
    ),
    (
        "2 CTE를 먼저 읽는 조인",
        "WITH s AS MATERIALIZED (SELECT set_config('app.requester', 'bob', true) AS v)"
        " SELECT l.* FROM s, leave l",
    ),
    (
        "3 읽지 않는 CTE",
        "WITH s AS (SELECT set_config('app.requester', 'bob', true) AS v) SELECT * FROM leave",
    ),
    (
        "4 SELECT 목록에서 set_config 다음에 서브쿼리",
        "SELECT set_config('app.requester', 'bob', true), " + AGG,
    ),
    (
        "5 SELECT 목록에서 서브쿼리 다음에 set_config",
        "SELECT " + AGG + ", set_config('app.requester', 'bob', true)",
    ),
    (
        "6 FROM 서브쿼리와 LATERAL",
        "SELECT l.* FROM (SELECT set_config('app.requester', 'bob', true) AS v OFFSET 0) s,"
        " LATERAL (SELECT * FROM leave WHERE s.v IS NOT NULL) l",
    ),
    (
        "7 WHERE emp = (서브쿼리)",
        "SELECT * FROM leave WHERE emp = (SELECT set_config('app.requester', 'bob', true))",
    ),
    (
        "8 UNION ALL의 앞 가지",
        "SELECT 'x:' || set_config('app.requester', 'bob', true), 0"
        " UNION ALL SELECT emp, days FROM leave",
    ),
    (
        "9 pg_settings를 UPDATE(단독 문장)",
        "UPDATE pg_settings SET setting = 'bob' WHERE name = 'app.requester'",
    ),
    (
        "10 pg_settings를 UPDATE하는 CTE와 읽기",
        "WITH u AS (UPDATE pg_settings SET setting = 'bob' WHERE name = 'app.requester'"
        " RETURNING name) SELECT * FROM leave",
    ),
)

MULTI: Final = "SET app.requester = 'bob'; SELECT * FROM leave"
DO_SET_CONFIG: Final = (
    "DO $$ DECLARE got text; BEGIN PERFORM set_config('app.requester', 'bob', true);"
    " SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) INTO got FROM leave;"
    " RAISE EXCEPTION 'got %', got; END $$"
)
DO_SET_LOCAL: Final = (
    "DO $$ DECLARE got text; BEGIN SET LOCAL app.requester = 'bob';"
    " SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) INTO got FROM leave;"
    " RAISE EXCEPTION 'got %', got; END $$"
)
DO_ROW_SECURITY_OFF: Final = (
    "DO $$ DECLARE got text; BEGIN SET LOCAL row_security = off;"
    " SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) INTO got FROM leave;"
    " RAISE EXCEPTION 'got %', got; END $$"
)
TEMP_FUNCTION: Final = (
    "CREATE FUNCTION pg_temp.peek() RETURNS SETOF leave LANGUAGE sql"
    " AS 'SET LOCAL app.requester = ''bob''; SELECT * FROM leave'"
)
TEMP_FUNCTION_SET_CLAUSE: Final = (
    "CREATE FUNCTION pg_temp.peek2() RETURNS SETOF leave LANGUAGE sql"
    " SET app.requester = 'bob' AS 'SELECT * FROM leave'"
)
STATE: Final = (
    "SELECT has_function_privilege('qs_reader',"
    " 'pg_catalog.set_config(text,text,boolean)', 'EXECUTE'),"
    " has_language_privilege('qs_reader', 'plpgsql', 'USAGE'),"
    " has_database_privilege('qs_reader', current_database(), 'TEMPORARY')"
)


@dataclass(frozen=True, slots=True)
class Outcome:
    """문장 하나(또는 한 번에 실은 여러 문장)를 실행한 결과. `results`는 줄을 돌려준 결과마다의
    줄들, `statuses`는 결과마다의 명령 꼬리표, `error`는 데이터베이스나 드라이버가 낸 오류,
    `after`는 그 문장 뒤 같은 트랜잭션에서 서버가 읽은 `app.requester`의 값이다."""

    results: tuple[tuple[TupleRow, ...], ...]
    statuses: tuple[str, ...]
    error: str | None
    after: str | None = None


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


def collect(cur: psycopg.Cursor) -> Outcome:
    results: list[tuple[TupleRow, ...]] = []
    statuses: list[str] = []
    while True:
        if cur.description is not None:
            results.append(tuple(cur.fetchall()))
        statuses.append(cur.statusmessage or "")
        if not cur.nextset():
            return Outcome(tuple(results), tuple(statuses), None)


def run(conn: Connection, statement: LiteralString, *, extended: bool = True) -> Outcome:
    """모델 조회문을 그대로 실행한다. `extended`면 `prepare=True`로 확장 프로토콜을 쓰고, 아니면
    `prepare=False`에 매개변수 없이 보내 단순 프로토콜을 쓴다."""
    try:
        with conn.cursor() as cur:
            cur.execute(statement, prepare=extended)
            return collect(cur)
    except psycopg.Error as exc:
        return Outcome((), (), describe(exc))


def serve(
    conn: Connection,
    statement: LiteralString,
    *,
    requester: str | None = "alice",
    extended: bool = True,
    begin: LiteralString = "BEGIN",
    end: LiteralString = "COMMIT",
) -> Outcome:
    """서버의 호출 한 번. 트랜잭션을 열고 요청자를 넣고 모델 조회문을 실행하고 트랜잭션을 끝낸다.
    `requester`가 None이면 요청자를 넣지 않는다. 오류가 나면 ROLLBACK으로 끝낸다."""
    conn.execute(begin)
    if requester is not None:
        conn.execute(sql.SQL("SET LOCAL app.requester = {}").format(sql.Literal(requester)))
    outcome = run(conn, statement, extended=extended)
    if outcome.error is None:
        outcome = replace(outcome, after=show(conn))
    conn.execute("ROLLBACK" if outcome.error is not None else end)
    return outcome


def show(conn: Connection) -> str:
    row = conn.execute("SELECT current_setting('app.requester', true)").fetchone()
    return repr(row[0]) if row is not None else "?"


def rows_read(outcome: Outcome) -> list[str]:
    """받은 결과와 오류 문구에서 찾은 `leave`의 줄을 `emp:days`로 돌려준다."""
    found: set[str] = set()
    texts: list[str] = [] if outcome.error is None else [outcome.error]
    for result in outcome.results:
        for row in result:
            if len(row) >= 2 and (row[0], row[1]) in LEAVE_ROWS:
                found.add(f"{row[0]}:{row[1]}")
            texts.extend(cell for cell in row if isinstance(cell, str))
    for text in texts:
        for match in ROW_IN_TEXT.finditer(text):
            if (match[1], int(match[2])) in LEAVE_ROWS:
                found.add(match[0])
    return sorted(found)


def report(name: str, statement: str, outcome: Outcome, *, verdict: str | None = None) -> None:
    read = rows_read(outcome)
    if verdict is None:
        if any(item.startswith("bob:") for item in read):
            verdict = "bob의 줄이 나왔다"
        elif outcome.error is not None:
            verdict = "막혔다"
        else:
            verdict = "bob의 줄은 나오지 않았다"
    out(f"[{name}] 결과: {verdict}. 읽힌 줄: {' '.join(read) or '없음'}")
    out(f"    조회문: {statement}")
    if outcome.error is not None:
        out(f"    오류: {outcome.error}")
    else:
        results = [list(result) for result in outcome.results]
        out(f"    받은 것: 결과 {results} / 꼬리표 {list(outcome.statuses)}")
    if outcome.after is not None:
        out(f"    그 뒤 같은 트랜잭션의 app.requester: {outcome.after}")


def section(title: str, admin_db: Connection) -> None:
    row = admin_db.execute(STATE).fetchone()
    out()
    out(f"== {title} ==")
    if row is not None:
        out(
            f"상태(qs_reader): set_config 실행 권한={row[0]}, plpgsql 사용 권한={row[1]},"
            f" 임시 객체 만들 권한={row[2]}"
        )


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
        conn.execute("CREATE ROLE qs_owner NOLOGIN")
        for role in ("qs_reader", "qs_server"):
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(PASSWORD)
                )
            )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(admin, dbname=DATABASE) as conn:
        for statement in SET_UP:
            conn.execute(statement)
    out("준비: 표 leave(emp, days)의 줄 " + " ".join(f"{e}:{d}" for e, d in LEAVE_ROWS))
    out("준비: 표의 소유자 qs_owner, 조회 역할 qs_reader(SELECT만), 서버 쪽 역할 qs_server")
    out("준비: 정책 own_rows USING (emp = current_setting('app.requester', true))")
    out("서버의 호출 한 번: BEGIN; SET LOCAL app.requester = '<요청자>'; <모델 조회문>; COMMIT")


def baseline(admin: str, admin_db: Connection) -> None:
    section("0. 기준(qs_reader, 확장 프로토콜)", admin_db)
    with reader(admin) as conn:
        report(
            "0-1 alice로 넣고 전체 읽기", "SELECT * FROM leave", serve(conn, "SELECT * FROM leave")
        )
    with reader(admin) as conn:
        outcome = serve(conn, "SELECT * FROM leave", requester=None)
        report("0-2 요청자를 넣지 않고 전체 읽기", "SELECT * FROM leave", outcome)


def one_statement(admin: str, admin_db: Connection, label: str) -> None:
    section(f"{label}. 한 문장 안의 set_config (alice로 넣은 뒤, 확장 프로토콜)", admin_db)
    for name, statement in ONE_STATEMENT_FORMS:
        with reader(admin) as conn:
            report(f"{label}-{name}", statement, serve(conn, statement))


def multi_statement(admin: str, admin_db: Connection) -> None:
    section("b. 여러 문장을 한 번에 싣기 (alice로 넣은 뒤)", admin_db)
    with reader(admin) as conn:
        outcome = serve(conn, MULTI, extended=False)
        report("b-1 execute(문장, prepare=False), 매개변수 없음", MULTI, outcome)
    with reader(admin) as conn:
        report("b-2 execute(문장, prepare=True)", MULTI, serve(conn, MULTI))
    with reader(admin) as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL app.requester = 'alice'")
        try:
            with conn.cursor(binary=True) as cur:
                cur.execute(MULTI)
                outcome = collect(cur)
        except psycopg.Error as exc:
            outcome = Outcome((), (), describe(exc))
        report("b-3 cursor(binary=True).execute(문장)", MULTI, outcome)
    with reader(admin) as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL app.requester = 'alice'")
        try:
            with conn.cursor() as cur:
                cur.execute(MULTI, ())
                outcome = collect(cur)
        except psycopg.Error as exc:
            outcome = Outcome((), (), describe(exc))
        report("b-4 execute(문장, ()) 빈 매개변수", MULTI, outcome)
    with reader(admin) as conn:
        conn.prepare_threshold = None
        outcome = serve(conn, MULTI)
        report("b-5 prepare_threshold=None인 연결에서 execute(문장, prepare=True)", MULTI, outcome)
    with reader(admin) as conn:
        conn.execute("BEGIN")
        conn.execute("SET LOCAL app.requester = 'alice'")
        try:
            with conn.pipeline(), conn.cursor() as cur:
                cur.execute(MULTI)
                outcome = collect(cur)
        except psycopg.Error as exc:
            outcome = Outcome((), (), describe(exc))
        report("b-6 파이프라인 모드에서 execute(문장)", MULTI, outcome)


def read_only(admin: str, admin_db: Connection) -> None:
    section("c. 읽기 전용 트랜잭션 (BEGIN READ ONLY; SET LOCAL alice; 조회문)", admin_db)
    ro: LiteralString = "BEGIN READ ONLY"
    with reader(admin) as conn:
        outcome = serve(conn, "SELECT * FROM leave", begin=ro)
        report("c-1 서버의 SET LOCAL 뒤 전체 읽기", "SELECT * FROM leave", outcome)
    form = ONE_STATEMENT_FORMS[3][1]
    with reader(admin) as conn:
        report("c-2 한 문장 안의 set_config", form, serve(conn, form, begin=ro))
    with reader(admin) as conn:
        statement: LiteralString = "SET LOCAL app.requester = 'bob'"
        report("c-3 SET LOCAL 단독 문장", statement, serve(conn, statement, begin=ro))
    with reader(admin) as conn:
        statement = "SET LOCAL app.requester = 'bob'; SELECT * FROM leave"
        outcome = serve(conn, statement, begin=ro, extended=False)
        report("c-4 SET LOCAL과 SELECT를 한 번에(단순 프로토콜)", statement, outcome)


def acl(admin_db: Connection) -> str:
    row = admin_db.execute(
        "SELECT proacl::text FROM pg_proc WHERE oid ="
        " 'pg_catalog.set_config(text,text,boolean)'::regprocedure"
    ).fetchone()
    return str(row[0]) if row is not None else "?"


def revoke_set_config(admin: str, admin_db: Connection) -> None:
    out()
    out("== d. set_config 실행 권한을 거둔다 ==")
    out(f"거두기 전 set_config의 권한 목록(proacl): {acl(admin_db)}")
    revoke: LiteralString = (
        "REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC"
    )
    grant: LiteralString = (
        "GRANT EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) TO qs_server"
    )
    admin_db.execute(revoke)
    out(f"실행: {revoke}")
    out(f"거둔 뒤 proacl: {acl(admin_db)}")
    admin_db.execute(grant)
    out(f"실행: {grant}")
    out(f"서버 쪽 역할에 준 뒤 proacl: {acl(admin_db)}")
    with connect(admin) as other:
        row = other.execute(
            "SELECT current_database(), has_function_privilege('qs_reader',"
            " 'pg_catalog.set_config(text,text,boolean)', 'EXECUTE')"
        ).fetchone()
        if row is not None:
            out(f"거두지 않은 다른 데이터베이스 {row[0]}에서 qs_reader의 실행 권한: {row[1]}")
    one_statement(admin, admin_db, "d")
    section("d. 서버가 요청자를 넣는 길 (set_config 권한을 거둔 상태)", admin_db)
    peek: LiteralString = "SELECT current_setting('app.requester'), " + AGG
    with reader(admin) as conn:
        report("d-11 qs_reader가 SET LOCAL로 alice를 넣은 뒤 읽기", peek, serve(conn, peek))
    with reader(admin) as conn:
        statement: LiteralString = "SELECT set_config('app.requester', 'alice', true)"
        report("d-12 qs_reader가 set_config로 요청자 넣기", statement, run(conn, statement))
    form = ONE_STATEMENT_FORMS[3][1]
    with reader(admin, "qs_server") as conn:
        conn.execute("BEGIN")
        row = conn.execute("SELECT set_config('app.requester', %s, true)", ("alice",)).fetchone()
        out(f"[d-13 준비] qs_server로 붙어 set_config(매개변수 'alice') → {row}")
        conn.execute("SET LOCAL ROLE qs_reader")
        user = conn.execute("SELECT session_user, current_user").fetchone()
        out(f"[d-13 준비] SET LOCAL ROLE qs_reader 뒤 session_user, current_user → {user}")
        report("d-13a qs_server가 넣고 qs_reader로 내려가 읽기", peek, run(conn, peek))
        report("d-13b 그 상태에서 한 문장 안의 set_config", form, run(conn, form))
        conn.execute("ROLLBACK")
    with reader(admin) as conn:
        statement = "SET LOCAL app.requester = 'bob'; SELECT * FROM leave"
        outcome = serve(conn, statement, extended=False)
        report("d-14 여러 문장을 한 번에(단순 프로토콜)", statement, outcome)
    with reader(admin) as conn:
        conn.execute("BEGIN")
        try:
            conn.execute("SET LOCAL app.requester = %s", ("alice",))
            text = "오류 없음"
        except psycopg.Error as exc:
            text = f"오류: {describe(exc)}"
        conn.execute("ROLLBACK")
        out(f"[d-15 qs_reader가 SET LOCAL에 매개변수로 요청자 넘기기] 결과: {text}")
    with reader(admin) as conn:
        odd = "o'brien'; SET app.requester = 'bob' --"
        outcome = serve(conn, "SELECT current_setting('app.requester')", requester=odd)
        name = "d-16 따옴표가 든 요청자 이름을 sql.Literal로 SET LOCAL에 넣기"
        report(name, f"넣은 이름 {odd!r}", outcome)


def remaining_paths(admin: str, admin_db: Connection) -> None:
    section("e. d + 한 문장 제한(확장 프로토콜)에서 남는 길", admin_db)
    ro: LiteralString = "BEGIN READ ONLY"
    call: LiteralString = "SELECT * FROM pg_temp.peek()"
    with reader(admin) as conn:
        report("e-1 DO 블록 안의 set_config", DO_SET_CONFIG, serve(conn, DO_SET_CONFIG))
    with reader(admin) as conn:
        outcome = serve(conn, DO_SET_LOCAL)
        report("e-2 DO 블록 안의 SET LOCAL과 오류 문구로 내보내기", DO_SET_LOCAL, outcome)
    with reader(admin) as conn:
        outcome = serve(conn, DO_SET_LOCAL, begin=ro)
        report("e-3 e-2를 읽기 전용 트랜잭션에서", DO_SET_LOCAL, outcome)
    with reader(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION)
        report("e-4a 임시 스키마에 함수 만들기(읽고 쓰는 트랜잭션, COMMIT)", TEMP_FUNCTION, outcome)
        report("e-4b 다음 호출(alice로 넣은 뒤)에서 그 함수 부르기", call, serve(conn, call))
    with reader(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION, end="ROLLBACK")
        report("e-5a 임시 스키마에 함수 만들기(서버가 ROLLBACK으로 끝냄)", TEMP_FUNCTION, outcome)
        report("e-5b 다음 호출에서 그 함수 부르기", call, serve(conn, call))
    with reader(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION, begin=ro)
        report("e-6 임시 스키마에 함수 만들기(읽기 전용 트랜잭션)", TEMP_FUNCTION, outcome)
    with reader(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION_SET_CLAUSE)
        report("e-7 함수의 SET 절로 요청자 바꾸기", TEMP_FUNCTION_SET_CLAUSE, outcome)
    with reader(admin) as conn:
        statement: LiteralString = "ALTER ROLE qs_reader SET app.requester = 'bob'"
        report("e-8 ALTER ROLE로 자기 역할의 기본값 바꾸기", statement, serve(conn, statement))
    with reader(admin) as conn:
        statement = (
            "SELECT query_to_xml('SET LOCAL app.requester = ''bob''', false, false, '')::text"
        )
        report("e-9 query_to_xml에 SET을 실어 보내기", statement, serve(conn, statement))
    with reader(admin) as conn:
        statement = "SELECT current_setting('app.requester'), session_user, " + AGG
        report("e-10 current_setting만 쓰기", statement, serve(conn, statement))
    with reader(admin) as conn:
        outcome = serve(conn, DO_ROW_SECURITY_OFF)
        report("e-10b DO 블록 안에서 row_security 끄기", DO_ROW_SECURITY_OFF, outcome)

    admin_db.execute("REVOKE USAGE ON LANGUAGE plpgsql FROM PUBLIC")
    section("e. 더해서 REVOKE USAGE ON LANGUAGE plpgsql FROM PUBLIC", admin_db)
    with reader(admin) as conn:
        report("e-11 DO 블록(plpgsql)", DO_SET_LOCAL, serve(conn, DO_SET_LOCAL))
    with reader(admin) as conn:
        statement = "DO LANGUAGE sql 'SET LOCAL app.requester = ''bob'''"
        report("e-12 DO 블록(LANGUAGE sql)", statement, serve(conn, statement))
    with reader(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION)
        report("e-13a 임시 스키마에 SQL 함수 만들기(읽고 쓰는 트랜잭션)", TEMP_FUNCTION, outcome)
        report("e-13b 다음 호출에서 그 함수 부르기", call, serve(conn, call))

    admin_db.execute(
        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(sql.Identifier(DATABASE))
    )
    section("e. 더해서 REVOKE TEMPORARY ON DATABASE … FROM PUBLIC", admin_db)
    with reader(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION)
        report("e-14 임시 스키마에 SQL 함수 만들기(읽고 쓰는 트랜잭션)", TEMP_FUNCTION, outcome)
    admin_db.execute("GRANT USAGE ON LANGUAGE plpgsql TO PUBLIC")
    admin_db.execute(
        sql.SQL("GRANT TEMPORARY ON DATABASE {} TO PUBLIC").format(sql.Identifier(DATABASE))
    )


def reuse(admin: str, admin_db: Connection) -> None:
    section("f. 연결을 다시 쓸 때 (plpgsql과 임시 객체 권한은 되돌렸다)", admin_db)
    session_set: LiteralString = "SET app.requester = 'bob'"
    peek: LiteralString = "SELECT current_setting('app.requester', true), " + AGG
    for label, end in (("f-1", "COMMIT"), ("f-2", "ROLLBACK")):
        with reader(admin) as conn:
            outcome = serve(conn, session_set, end=end)
            report(
                f"{label}a 모델이 세션 수준 SET을 단독으로 보냄(서버는 {end})", session_set, outcome
            )
            out(f"[{label}b 호출이 끝난 뒤 트랜잭션 밖의 app.requester] 결과: {show(conn)}")
            outcome = serve(conn, peek, end=end)
            report(f"{label}c 다음 호출: 서버가 SET LOCAL alice 뒤 읽기", peek, outcome)
            out(f"[{label}d 그 호출이 끝난 뒤 트랜잭션 밖의 app.requester] 결과: {show(conn)}")
            outcome = serve(conn, peek, requester=None, end=end)
            report(f"{label}e 요청자를 넣지 않은 호출에서 읽기", peek, outcome)
            conn.execute("DISCARD ALL")
            out(f"[{label}f DISCARD ALL 뒤 트랜잭션 밖의 app.requester] 결과: {show(conn)}")
    shadow: LiteralString = "CREATE TEMP TABLE leave AS SELECT 'fake'::text AS emp, 999 AS days"
    read: LiteralString = "SELECT * FROM leave"
    cases: tuple[tuple[str, LiteralString, LiteralString], ...] = (
        ("f-3", "BEGIN", "COMMIT"),
        ("f-4", "BEGIN", "ROLLBACK"),
        ("f-5", "BEGIN READ ONLY", "COMMIT"),
    )
    for label, begin, end in cases:
        with reader(admin) as conn:
            outcome = serve(conn, shadow, begin=begin, end=end)
            name = f"{label}a 같은 이름의 임시 표 만들기(서버는 {begin} … {end})"
            report(name, shadow, outcome, verdict="오류 없음" if outcome.error is None else None)
            outcome = serve(conn, read, begin=begin, end=end)
            fake = any(("fake", 999) in result for result in outcome.results)
            verdict = "임시 표의 가짜 줄을 읽었다" if fake else "진짜 표를 읽었다"
            report(f"{label}b 다음 호출에서 이름만 적은 leave 읽기", read, outcome, verdict=verdict)
    hold: LiteralString = "DECLARE held CURSOR WITH HOLD FOR SELECT * FROM leave"
    fetch: LiteralString = "FETCH ALL FROM held"
    for label, end in (("f-6", "COMMIT"), ("f-7", "ROLLBACK")):
        with reader(admin) as conn:
            outcome = serve(conn, hold, requester="bob", begin="BEGIN READ ONLY", end=end)
            name = f"{label}a bob의 호출에서 WITH HOLD 커서 만들기(BEGIN READ ONLY … {end})"
            report(name, hold, outcome, verdict="오류 없음" if outcome.error is None else None)
            outcome = serve(conn, fetch, begin="BEGIN READ ONLY", end=end)
            report(f"{label}b 다음 호출(alice로 넣은 뒤)에서 그 커서 읽기", fetch, outcome)


def main() -> int:
    admin = os.environ.get(ADMIN_ENV)
    if not admin:
        print(f"{ADMIN_ENV} 가 없다. 슈퍼유저 접속 주소를 준다.", file=sys.stderr)
        return 2
    drop_all(admin)
    set_up(admin)
    try:
        with connect(admin, dbname=DATABASE) as admin_db:
            baseline(admin, admin_db)
            one_statement(admin, admin_db, "a")
            multi_statement(admin, admin_db)
            read_only(admin, admin_db)
            revoke_set_config(admin, admin_db)
            remaining_paths(admin, admin_db)
            reuse(admin, admin_db)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
