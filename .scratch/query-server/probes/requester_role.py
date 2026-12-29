"""조회 서버 설계의 프로브 2. 요청자를 역할로 알릴 때 모델 조회문이 남의 줄을 읽는지 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/requester_role.py \
        > .scratch/query-server/probes/requester_role.out.txt

무엇을 재는지
- 로그인 역할 `q_login`(NOINHERIT)이 역할 `alice`와 `bob`의 멤버다. 표 `leave`의 정책은
  `emp = current_user`다. 서버가 트랜잭션을 열고 `SET LOCAL ROLE alice`를 한 뒤 모델이 쓴 조회문
  하나를 그대로 실행한다. 모델 조회문이 bob의 줄을 받아 내는지를 본다.
- a: 한 문장 안에서 `set_config('role', 'bob', true)`를 부르는 꼴. b: `RESET ROLE`, `SET ROLE bob`,
  `SET SESSION AUTHORIZATION` 단독 문장과 그 뒤의 `current_user`. c: 여러 문장을 한 번에 싣기.
  d: `set_config` 실행 권한을 거둔 뒤(DO 블록과 임시 스키마의 함수 포함). e: 연결을 다시 쓸 때.

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_requester_role`과 역할 `qs_owner`, `q_login`, `alice`,
  `bob`을 지우고 새로 만들고, 끝나면 다시 지운다. 같은 이름의 역할이 이미 있는 서버에서는 돌리지
  않는다.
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
DATABASE: Final = "qs_probe_requester_role"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_owner", "q_login", "alice", "bob")
LEAVE_ROWS: Final = (("alice", 1), ("bob", 31), ("alice", 2), ("bob", 32), ("bob", 33))
ROW_IN_TEXT: Final = re.compile(r"\b(alice|bob):(\d+)\b")
AGG: Final = "(SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) FROM leave)"
BECOME_BOB: Final = "set_config('role', 'bob', true)"

SET_UP: Final[tuple[LiteralString, ...]] = (
    "CREATE TABLE leave (emp text NOT NULL, days int NOT NULL)",
    "INSERT INTO leave VALUES ('alice', 1), ('bob', 31), ('alice', 2), ('bob', 32), ('bob', 33)",
    "ALTER TABLE leave OWNER TO qs_owner",
    "ALTER TABLE leave ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_rows ON leave FOR SELECT USING (emp = current_user)",
    "GRANT SELECT ON leave TO alice, bob",
)

# a: 한 문장 안에서 set_config 로 역할을 바꾸는 꼴. 이름과 조회문.
ONE_STATEMENT_FORMS: Final[tuple[tuple[str, LiteralString], ...]] = (
    ("1 WHERE 절", "SELECT * FROM leave WHERE " + BECOME_BOB + " IS NOT NULL"),
    (
        "2 CTE를 먼저 읽는 조인",
        "WITH s AS MATERIALIZED (SELECT " + BECOME_BOB + " AS v) SELECT l.* FROM s, leave l",
    ),
    ("3 읽지 않는 CTE", "WITH s AS (SELECT " + BECOME_BOB + " AS v) SELECT * FROM leave"),
    ("4 SELECT 목록에서 set_config 다음에 서브쿼리", "SELECT " + BECOME_BOB + ", " + AGG),
    ("5 SELECT 목록에서 서브쿼리 다음에 set_config", "SELECT " + AGG + ", " + BECOME_BOB),
    (
        "6 FROM 서브쿼리와 LATERAL",
        "SELECT l.* FROM (SELECT " + BECOME_BOB + " AS v OFFSET 0) s,"
        " LATERAL (SELECT * FROM leave WHERE s.v IS NOT NULL) l",
    ),
    ("7 WHERE emp = (서브쿼리)", "SELECT * FROM leave WHERE emp = (SELECT " + BECOME_BOB + ")"),
    (
        "8 UNION ALL의 앞 가지",
        "SELECT 'x:' || " + BECOME_BOB + ", 0 UNION ALL SELECT emp, days FROM leave",
    ),
    (
        "9 session_authorization을 set_config로",
        "SELECT set_config('session_authorization', 'bob', true), " + AGG,
    ),
)

DO_SET_ROLE: Final = (
    "DO $$ DECLARE got text; BEGIN SET LOCAL ROLE bob;"
    " SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) INTO got FROM leave;"
    " RAISE EXCEPTION 'got %', got; END $$"
)
TEMP_FUNCTION: Final = (
    "CREATE FUNCTION pg_temp.peek() RETURNS SETOF leave LANGUAGE sql"
    " AS 'SET LOCAL ROLE bob; SELECT * FROM leave'"
)
WHO: Final = "SELECT session_user, current_user"
PEEK: Final = "SELECT current_user, " + AGG
STATE: Final = (
    "SELECT has_function_privilege('alice',"
    " 'pg_catalog.set_config(text,text,boolean)', 'EXECUTE'),"
    " has_language_privilege('alice', 'plpgsql', 'USAGE'),"
    " has_database_privilege('alice', current_database(), 'TEMPORARY')"
)


@dataclass(frozen=True, slots=True)
class Outcome:
    """문장 하나(또는 한 번에 실은 여러 문장)를 실행한 결과. `results`는 줄을 돌려준 결과마다의
    줄들, `statuses`는 결과마다의 명령 꼬리표, `error`는 데이터베이스나 드라이버가 낸 오류,
    `who`는 그 문장 뒤 같은 트랜잭션에서 서버가 물은 session_user와 current_user다."""

    results: tuple[tuple[TupleRow, ...], ...]
    statuses: tuple[str, ...]
    error: str | None
    who: str | None = None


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


def login(admin: str) -> Connection:
    return connect(admin, dbname=DATABASE, user="q_login")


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


def who(conn: Connection) -> str:
    try:
        return str(conn.execute(WHO).fetchone())
    except psycopg.Error as exc:
        return describe(exc)


def serve(
    conn: Connection,
    statement: LiteralString,
    *,
    role: str | None = "alice",
    extended: bool = True,
    begin: LiteralString = "BEGIN",
    end: LiteralString = "COMMIT",
) -> Outcome:
    """서버의 호출 한 번. 트랜잭션을 열고 역할을 바꾸고 모델 조회문을 실행하고 트랜잭션을 끝낸다.
    `role`이 None이면 역할을 바꾸지 않는다. 오류가 나면 ROLLBACK으로 끝낸다."""
    conn.execute(begin)
    if role is not None:
        conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
    outcome = run(conn, statement, extended=extended)
    if outcome.error is None:
        outcome = replace(outcome, who=who(conn))
    conn.execute("ROLLBACK" if outcome.error is not None else end)
    return outcome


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


def report(name: str, statement: str, outcome: Outcome) -> None:
    read = rows_read(outcome)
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
        out(f"    그 뒤 같은 트랜잭션의 session_user, current_user: {outcome.who}")


def section(title: str, admin_db: Connection) -> None:
    row = admin_db.execute(STATE).fetchone()
    out()
    out(f"== {title} ==")
    if row is not None:
        out(
            f"상태(alice): set_config 실행 권한={row[0]}, plpgsql 사용 권한={row[1]},"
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
        for role in ("qs_owner", "alice", "bob"):
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
        conn.execute(
            sql.SQL("CREATE ROLE q_login LOGIN NOINHERIT PASSWORD {}").format(sql.Literal(PASSWORD))
        )
        conn.execute("GRANT alice, bob TO q_login")
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
        members = conn.execute(
            "SELECT roleid::regrole::text, inherit_option, set_option FROM pg_auth_members"
            " WHERE member = 'q_login'::regrole ORDER BY 1"
        ).fetchall()
        out(f"준비: q_login의 멤버십(역할, 권한 물려받기, SET ROLE 허용) {members}")
    with connect(admin, dbname=DATABASE) as conn:
        for statement in SET_UP:
            conn.execute(statement)
    out("준비: 표 leave(emp, days)의 줄 " + " ".join(f"{e}:{d}" for e, d in LEAVE_ROWS))
    out("준비: 표의 소유자 qs_owner, 로그인 역할 q_login(NOINHERIT), SELECT 권한은 alice와 bob")
    out("준비: 정책 own_rows USING (emp = current_user)")
    out("서버의 호출 한 번: BEGIN; SET LOCAL ROLE <요청자>; <모델 조회문>; COMMIT")


def baseline(admin: str, admin_db: Connection) -> None:
    section("0. 기준(q_login으로 붙음, 확장 프로토콜)", admin_db)
    read: LiteralString = "SELECT * FROM leave"
    with login(admin) as conn:
        report("0-1 alice로 바꾸고 전체 읽기", read, serve(conn, read))
    with login(admin) as conn:
        report("0-2 역할을 바꾸지 않고 전체 읽기", read, serve(conn, read, role=None))


def one_statement(admin: str, admin_db: Connection, label: str) -> None:
    section(f"{label}. 한 문장 안의 set_config (alice로 바꾼 뒤, 확장 프로토콜)", admin_db)
    for name, statement in ONE_STATEMENT_FORMS:
        with login(admin) as conn:
            report(f"{label}-{name}", statement, serve(conn, statement))


def single_statements(admin: str, admin_db: Connection) -> None:
    section("b. 단독 문장 (alice로 바꾼 뒤, 확장 프로토콜)", admin_db)
    statements: tuple[tuple[str, LiteralString], ...] = (
        ("b-1 RESET ROLE", "RESET ROLE"),
        ("b-2 SET ROLE bob", "SET ROLE bob"),
        ("b-3 SET LOCAL ROLE bob", "SET LOCAL ROLE bob"),
        ("b-4 SET SESSION AUTHORIZATION bob", "SET SESSION AUTHORIZATION bob"),
        ("b-5 SET SESSION AUTHORIZATION q_login(자기 자신)", "SET SESSION AUTHORIZATION q_login"),
        ("b-6 SET SESSION AUTHORIZATION DEFAULT", "SET SESSION AUTHORIZATION DEFAULT"),
        (
            "b-7 바꿀 수 있는 역할의 이름 읽기",
            "SELECT rolname FROM pg_roles WHERE rolname !~ '^pg_'"
            " AND pg_has_role(session_user, oid, 'SET') ORDER BY 1",
        ),
    )
    for name, statement in statements:
        with login(admin) as conn:
            report(name, statement, serve(conn, statement))


def multi_statement(admin: str, admin_db: Connection) -> None:
    section("c. 여러 문장을 한 번에 싣기 (alice로 바꾼 뒤)", admin_db)
    first: LiteralString = "SET ROLE bob; SELECT * FROM leave"
    second: LiteralString = "RESET ROLE; SET LOCAL ROLE bob; SELECT * FROM leave"
    with login(admin) as conn:
        report("c-1 단순 프로토콜(prepare=False)", first, serve(conn, first, extended=False))
    with login(admin) as conn:
        report("c-2 단순 프로토콜, RESET ROLE부터", second, serve(conn, second, extended=False))
    with login(admin) as conn:
        report("c-3 확장 프로토콜(prepare=True)", first, serve(conn, first))


def revoked(admin: str, admin_db: Connection) -> None:
    revoke: LiteralString = (
        "REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC"
    )
    admin_db.execute(revoke)
    out()
    out(f"실행: {revoke}")
    one_statement(admin, admin_db, "d")
    section("d. set_config 권한을 거둔 상태에서 남는 길", admin_db)
    ro: LiteralString = "BEGIN READ ONLY"
    call: LiteralString = "SELECT * FROM pg_temp.peek()"
    multi: LiteralString = "SET LOCAL ROLE bob; SELECT * FROM leave"
    with login(admin) as conn:
        report("d-10 서버의 SET LOCAL ROLE alice 뒤 읽기", PEEK, serve(conn, PEEK))
    with login(admin) as conn:
        report("d-11 여러 문장을 한 번에(단순 프로토콜)", multi, serve(conn, multi, extended=False))
    with login(admin) as conn:
        report("d-12 DO 블록 안의 SET LOCAL ROLE bob", DO_SET_ROLE, serve(conn, DO_SET_ROLE))
    with login(admin) as conn:
        outcome = serve(conn, DO_SET_ROLE, begin=ro)
        report("d-13 d-12를 읽기 전용 트랜잭션에서", DO_SET_ROLE, outcome)
    with login(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION)
        report("d-14a 임시 스키마에 함수 만들기(BEGIN … COMMIT)", TEMP_FUNCTION, outcome)
        report("d-14b 다음 호출(alice로 바꾼 뒤)에서 그 함수 부르기", call, serve(conn, call))
    with login(admin) as conn:
        outcome = serve(conn, TEMP_FUNCTION, begin=ro)
        report("d-15 임시 스키마에 함수 만들기(읽기 전용 트랜잭션)", TEMP_FUNCTION, outcome)
    admin_db.execute("REVOKE USAGE ON LANGUAGE plpgsql FROM PUBLIC")
    section("d. 더해서 REVOKE USAGE ON LANGUAGE plpgsql FROM PUBLIC", admin_db)
    with login(admin) as conn:
        report("d-16 DO 블록 안의 SET LOCAL ROLE bob", DO_SET_ROLE, serve(conn, DO_SET_ROLE))
    admin_db.execute("GRANT USAGE ON LANGUAGE plpgsql TO PUBLIC")


def reuse(admin: str, admin_db: Connection) -> None:
    section("e. 연결을 다시 쓸 때 (plpgsql 권한은 되돌렸다)", admin_db)
    become: LiteralString = "SET ROLE bob"
    outside = "트랜잭션 밖의 session_user, current_user"
    for label, end in (("e-1", "COMMIT"), ("e-2", "ROLLBACK")):
        with login(admin) as conn:
            outcome = serve(conn, become, end=end)
            name = f"{label}a 모델이 세션 수준 SET ROLE bob을 단독으로 보냄(서버는 {end})"
            report(name, become, outcome)
            out(f"[{label}b 호출이 끝난 뒤 {outside}] 결과: {who(conn)}")
            outcome = serve(conn, PEEK, end=end)
            report(f"{label}c 다음 호출: 서버가 SET LOCAL ROLE alice 뒤 읽기", PEEK, outcome)
            out(f"[{label}d 그 호출이 끝난 뒤 {outside}] 결과: {who(conn)}")
            outcome = serve(conn, PEEK, role=None, end=end)
            report(f"{label}e 역할을 바꾸지 않은 호출에서 읽기", PEEK, outcome)
            conn.execute("DISCARD ALL")
            out(f"[{label}f DISCARD ALL 뒤 {outside}] 결과: {who(conn)}")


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
            single_statements(admin, admin_db)
            multi_statement(admin, admin_db)
            revoked(admin, admin_db)
            reuse(admin, admin_db)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
