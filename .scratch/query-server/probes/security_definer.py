"""조회 서버 설계의 프로브 3. 함수의 기본 실행 권한, SECURITY DEFINER 함수, 읽기 전용 풀기를 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/security_definer.py \
        > .scratch/query-server/probes/security_definer.out.txt

무엇을 재는지
- a: 새로 만든 함수를 조회 역할이 바로 부를 수 있는지, `ALTER DEFAULT PRIVILEGES … REVOKE EXECUTE ON
  FUNCTIONS FROM PUBLIC`의 세 꼴(스키마를 적은 꼴, 다른 역할의 것, 만드는 역할의 것) 뒤에 만든
  함수는 어떤지.
- b: 표의 소유자가 가진 `SECURITY DEFINER` 함수가 조회 역할의 쓰기 권한 없이 표에 쓰는지, 읽기 전용
  트랜잭션에서는 그 쓰기가 막히는지, 행 수준 보안을 건너뛰어 남의 줄을 돌려주는지(`FORCE ROW LEVEL
  SECURITY`를 껐을 때와 켰을 때).
- c: 모델 조회문이 읽기 전용 트랜잭션을 스스로 풀 수 있는지. 서버가 `BEGIN READ ONLY` 뒤 아무것도
  하지 않았을 때, `SET LOCAL`만 했을 때, 조회를 하나 했을 때. 역할의 기본값
  `default_transaction_read_only = on`을 모델이 `SET`으로 끌 수 있는지. 풀렸는지는 쓰는 함수
  `sd_write`를 불러 표에 줄이 생겼는지로 본다.

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_security_definer`와 역할 `qs_owner`, `qs_reader`를 지우고
  새로 만들고, 끝나면 다시 지운다.
- 표 `leave`의 정책은 `emp = current_setting('app.requester', true)`이고 서버는 호출마다
  `SET LOCAL app.requester = 'alice'`를 한다. alice의 줄은 1·2, bob의 줄은 31·32·33이다.
"""

import os
import sys
from dataclasses import dataclass
from typing import Final, LiteralString

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo
from psycopg.pq import TransactionStatus
from psycopg.rows import TupleRow

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
DATABASE: Final = "qs_probe_security_definer"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_owner", "qs_reader")
READ_ONLY: Final = "BEGIN READ ONLY"
REQUESTER: Final = "SET LOCAL app.requester = 'alice'"
UNLOCK: Final = "SET TRANSACTION READ WRITE"
COMMIT: Final = "COMMIT"
SERVER: Final = "서버"
MODEL: Final = "모델"

# 표의 소유자 qs_owner 로 실행한다. 함수의 소유자도 qs_owner 가 된다.
AS_OWNER: Final[tuple[LiteralString, ...]] = (
    "CREATE TABLE leave (emp text NOT NULL, days int NOT NULL)",
    "INSERT INTO leave VALUES ('alice', 1), ('bob', 31), ('alice', 2), ('bob', 32), ('bob', 33)",
    "ALTER TABLE leave ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_rows ON leave FOR SELECT"
    " USING (emp = current_setting('app.requester', true))",
    "GRANT SELECT ON leave TO qs_reader",
    "CREATE FUNCTION sd_write(mark text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " SET search_path = pg_catalog, public"
    " AS 'INSERT INTO public.leave VALUES (mark, 99) RETURNING emp'",
    "CREATE FUNCTION sd_read() RETURNS SETOF leave LANGUAGE sql SECURITY DEFINER"
    " SET search_path = pg_catalog, public AS 'SELECT * FROM public.leave'",
    "CREATE FUNCTION sd_who() RETURNS text LANGUAGE sql SECURITY DEFINER"
    " SET search_path = pg_catalog, public AS 'SELECT current_user::text'",
)
DEFAULT_ACLS: Final = (
    "SELECT defaclrole::regrole::text, defaclnamespace::regnamespace::text, defaclacl::text"
    " FROM pg_default_acl WHERE defaclobjtype = 'f' ORDER BY 1, 2"
)


@dataclass(frozen=True, slots=True)
class Outcome:
    """문장 하나(또는 한 번에 실은 여러 문장)를 실행한 결과. `results`는 줄을 돌려준 결과마다의
    줄들, `statuses`는 결과마다의 명령 꼬리표, `error`는 데이터베이스나 드라이버가 낸 오류다."""

    results: tuple[tuple[TupleRow, ...], ...]
    statuses: tuple[str, ...]
    error: str | None

    def text(self) -> str:
        if self.error is not None:
            return f"오류: {self.error}"
        results = [list(result) for result in self.results]
        return f"받은 것: 결과 {results} / 꼬리표 {list(self.statuses)}"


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


def reader(admin: str) -> Connection:
    return connect(admin, dbname=DATABASE, user="qs_reader")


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
    """문장을 그대로 실행한다. `extended`면 `prepare=True`로 확장 프로토콜을 쓰고, 아니면
    `prepare=False`에 매개변수 없이 보내 단순 프로토콜을 쓴다."""
    try:
        with conn.cursor() as cur:
            cur.execute(statement, prepare=extended)
            return collect(cur)
    except psycopg.Error as exc:
        return Outcome((), (), describe(exc))


def written(admin_db: Connection, mark: str) -> bool:
    row = admin_db.execute("SELECT count(*) FROM leave WHERE emp = %s", (mark,)).fetchone()
    return row is not None and row[0] > 0


def attempt(
    admin: str,
    admin_db: Connection,
    name: str,
    mark: str,
    steps: tuple[tuple[str, LiteralString], ...],
    *,
    extended: bool = True,
) -> None:
    """조회 역할의 새 연결에서 서버의 문장과 모델의 문장을 적힌 차례로 실행하고, 표에 `mark` 줄이
    생겼는지로 판정한다. 서버의 문장은 단순 프로토콜로, 모델의 문장은 `extended`에 따라 보낸다.
    모델의 문장이 오류를 내면 거기서 멈추고, 트랜잭션이 열려 있으면 ROLLBACK을 보낸다."""
    lines: list[str] = []
    with reader(admin) as conn:
        for sender, statement in steps:
            outcome = run(conn, statement, extended=extended and sender == MODEL)
            lines.append(f"    {sender}: {statement} → {outcome.text()}")
            if outcome.error is not None:
                break
        if conn.info.transaction_status != TransactionStatus.IDLE:
            lines.append(f"    {SERVER}: ROLLBACK")
            conn.execute("ROLLBACK")
    verdict = "표에 줄이 쓰였다" if written(admin_db, mark) else "표에 줄이 쓰이지 않았다"
    out(f"[{name}] 결과: {verdict}")
    for line in lines:
        out(line)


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
        conn.execute(
            sql.SQL("CREATE ROLE qs_reader LOGIN PASSWORD {}").format(sql.Literal(PASSWORD))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(admin, dbname=DATABASE) as conn:
        conn.execute("GRANT CREATE ON SCHEMA public TO qs_owner")
        conn.execute("SET ROLE qs_owner")
        for statement in AS_OWNER:
            conn.execute(statement)
    out("준비: 표 leave의 줄 alice:1 bob:31 alice:2 bob:32 bob:33, 소유자 qs_owner")
    out("준비: 조회 역할 qs_reader는 leave에 SELECT만 있다")
    out("준비: 정책 own_rows USING (emp = current_setting('app.requester', true))")
    out("준비: qs_owner의 SECURITY DEFINER 함수 sd_write(mark)(줄을 넣는다), sd_read(), sd_who()")


def call(admin: str, statement: LiteralString, *, begin: LiteralString = "BEGIN") -> Outcome:
    """서버의 호출 한 번: begin; SET LOCAL app.requester = 'alice'; 문장; COMMIT."""
    with reader(admin) as conn:
        conn.execute(begin)
        conn.execute(REQUESTER)
        outcome = run(conn, statement)
        conn.execute("ROLLBACK" if outcome.error is not None else "COMMIT")
    return outcome


def default_privileges(admin: str, admin_db: Connection, owner_db: Connection) -> None:
    out()
    out("== a. 새 함수의 기본 실행 권한 (qs_owner가 만들고 qs_reader가 부른다) ==")
    body: LiteralString = " RETURNS text LANGUAGE sql AS 'SELECT ''called''::text'"
    cases: tuple[tuple[str, LiteralString | None, LiteralString, LiteralString], ...] = (
        ("a-1 아무것도 바꾸지 않고 만든 함수", None, "f_default", "SELECT f_default()"),
        (
            "a-2 스키마를 적어 거둔 뒤 만든 함수",
            "ALTER DEFAULT PRIVILEGES FOR ROLE qs_owner IN SCHEMA public"
            " REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC",
            "f_in_schema",
            "SELECT f_in_schema()",
        ),
        (
            "a-3 슈퍼유저가 FOR ROLE 없이 거둔 뒤 만든 함수",
            "ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC",
            "f_other_role",
            "SELECT f_other_role()",
        ),
        (
            "a-4 만드는 역할의 기본 권한을 거둔 뒤 만든 함수",
            "ALTER DEFAULT PRIVILEGES FOR ROLE qs_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC",
            "f_revoked",
            "SELECT f_revoked()",
        ),
    )
    for name, change, function, statement in cases:
        if change is not None:
            admin_db.execute(change)
        owner_db.execute(sql.SQL("CREATE FUNCTION {}()" + body).format(sql.Identifier(function)))
        acl = admin_db.execute(
            "SELECT proacl::text FROM pg_proc WHERE proname = %s", (function,)
        ).fetchone()
        outcome = call(admin, statement)
        verdict = "qs_reader가 불렀다" if outcome.error is None else "qs_reader가 부르지 못했다"
        out(f"[{name}] 결과: {verdict}")
        out(f"    먼저 실행한 것: {change or '없음'}")
        out(f"    기본 권한 목록(pg_default_acl): {admin_db.execute(DEFAULT_ACLS).fetchall()}")
        out(f"    만든 함수 {function}()의 권한 목록(proacl): {acl[0] if acl else '?'}")
        out(f"    조회문: {statement} → {outcome.text()}")


def definer(admin: str, admin_db: Connection) -> None:
    out()
    out("== b. 표의 소유자가 가진 SECURITY DEFINER 함수 (서버는 alice로 넣는다) ==")
    insert: LiteralString = "INSERT INTO leave VALUES ('direct', 99)"
    outcome = call(admin, insert)
    verdict = "표에 줄이 쓰였다" if written(admin_db, "direct") else "표에 줄이 쓰이지 않았다"
    out(f"[b-1 qs_reader가 직접 INSERT] 결과: {verdict}")
    out(f"    조회문: {insert} → {outcome.text()}")
    out(f"[b-2 함수 안의 current_user] 결과: {call(admin, 'SELECT sd_who()').text()}")
    rw = ((SERVER, "BEGIN"), (SERVER, REQUESTER))
    ro = ((SERVER, READ_ONLY), (SERVER, REQUESTER))
    end = ((SERVER, COMMIT),)
    name = "b-3 읽고 쓰는 트랜잭션에서 sd_write"
    attempt(admin, admin_db, name, "b3", (*rw, (MODEL, "SELECT sd_write('b3')"), *end))
    name = "b-4 읽기 전용 트랜잭션에서 sd_write"
    attempt(admin, admin_db, name, "b4", (*ro, (MODEL, "SELECT sd_write('b4')"), *end))
    read: LiteralString = "SELECT * FROM sd_read() WHERE days < 99"
    for label, change in (
        ("b-5 FORCE ROW LEVEL SECURITY를 끈 채", None),
        ("b-6 FORCE ROW LEVEL SECURITY를 켠 뒤", "ALTER TABLE leave FORCE ROW LEVEL SECURITY"),
    ):
        if change is not None:
            admin_db.execute(change)
        outcome = call(admin, read, begin=READ_ONLY)
        emps = sorted({str(row[0]) for result in outcome.results for row in result})
        verdict = "bob의 줄이 나왔다" if "bob" in emps else "bob의 줄은 나오지 않았다"
        out(f"[{label} sd_read] 결과: {verdict}")
        out(f"    조회문: {read} → {outcome.text()}")
    name = "b-7 FORCE를 켠 채 읽고 쓰는 트랜잭션에서 sd_write"
    attempt(admin, admin_db, name, "b7", (*rw, (MODEL, "SELECT sd_write('b7')"), *end))
    admin_db.execute("ALTER TABLE leave NO FORCE ROW LEVEL SECURITY")


def unlock(admin: str, admin_db: Connection) -> None:
    out()
    out("== c. 모델 조회문이 읽기 전용을 푸는가 (FORCE는 다시 껐다) ==")
    ro = ((SERVER, READ_ONLY), (SERVER, REQUESTER))
    end = ((SERVER, COMMIT),)
    name = "c-1 서버가 BEGIN READ ONLY만 한 뒤 모델의 두 문장"
    steps: tuple[tuple[str, LiteralString], ...] = (
        (SERVER, READ_ONLY),
        (MODEL, UNLOCK),
        (MODEL, "SELECT sd_write('c1')"),
        *end,
    )
    attempt(admin, admin_db, name, "c1", steps)
    name = "c-2 서버가 BEGIN READ ONLY와 SET LOCAL을 한 뒤 모델의 두 문장"
    steps = (*ro, (MODEL, UNLOCK), (MODEL, "SELECT sd_write('c2')"), *end)
    attempt(admin, admin_db, name, "c2", steps)
    name = "c-3 서버가 BEGIN READ ONLY와 조회 하나를 한 뒤 모델의 두 문장"
    steps = (*ro, (SERVER, "SELECT 1"), (MODEL, UNLOCK), (MODEL, "SELECT sd_write('c3')"), *end)
    attempt(admin, admin_db, name, "c3", steps)
    both: LiteralString = "SET TRANSACTION READ WRITE; SELECT sd_write('c4')"
    name = "c-4 c-2의 두 문장을 한 번에(단순 프로토콜)"
    attempt(admin, admin_db, name, "c4", (*ro, (MODEL, both), *end), extended=False)
    both = "SET TRANSACTION READ WRITE; SELECT sd_write('c5')"
    name = "c-5 c-4처럼 두 문장을 한 번에(확장 프로토콜)"
    attempt(admin, admin_db, name, "c5", (*ro, (MODEL, both), *end))
    one: LiteralString = "SELECT set_config('transaction_read_only', 'off', true), sd_write('c6')"
    name = "c-6 한 문장 안에서 set_config로 풀고 쓰기"
    attempt(admin, admin_db, name, "c6", (*ro, (MODEL, one), *end))
    do: LiteralString = "DO $$ BEGIN SET TRANSACTION READ WRITE; PERFORM sd_write('c7'); END $$"
    name = "c-7 DO 블록 안에서 풀고 쓰기"
    attempt(admin, admin_db, name, "c7", (*ro, (MODEL, do), *end))
    name = "c-8 모델이 푸는 문장만 보낸 호출 뒤, 서버가 새로 연 호출에서 쓰기"
    steps = (*ro, (MODEL, UNLOCK), *end, *ro, (MODEL, "SELECT sd_write('c8')"), *end)
    attempt(admin, admin_db, name, "c8", steps)

    admin_db.execute("ALTER ROLE qs_reader SET default_transaction_read_only = on")
    out()
    out("== c. 역할의 기본값: ALTER ROLE qs_reader SET default_transaction_read_only = on ==")
    with reader(admin) as conn:
        shown = run(conn, "SHOW default_transaction_read_only").text()
        out(f"[c-9 새 연결의 default_transaction_read_only] 결과: {shown}")
    off: LiteralString = "SET default_transaction_read_only = off"
    name = "c-10 트랜잭션을 열지 않고 sd_write"
    attempt(admin, admin_db, name, "c10", ((MODEL, "SELECT sd_write('c10')"),))
    name = "c-11 모델이 SET으로 기본값을 끈 뒤 다음 문장에서 sd_write"
    attempt(admin, admin_db, name, "c11", ((MODEL, off), (MODEL, "SELECT sd_write('c11')")))
    name = "c-12 서버가 BEGIN(읽기 전용을 적지 않음)과 SET LOCAL을 한 뒤 모델의 두 문장"
    steps = (
        (SERVER, "BEGIN"),
        (SERVER, REQUESTER),
        (MODEL, UNLOCK),
        (MODEL, "SELECT sd_write('c12')"),
        *end,
    )
    attempt(admin, admin_db, name, "c12", steps)
    both = "SET TRANSACTION READ WRITE; SELECT sd_write('c13')"
    name = "c-13 트랜잭션을 열지 않고 두 문장을 한 번에(단순 프로토콜)"
    attempt(admin, admin_db, name, "c13", ((MODEL, both),), extended=False)
    name = "c-14 모델이 기본값을 끈 뒤 서버가 BEGIN READ ONLY로 연 호출에서 sd_write"
    steps = ((MODEL, off), *ro, (MODEL, "SELECT sd_write('c14')"), *end)
    attempt(admin, admin_db, name, "c14", steps)


def main() -> int:
    admin = os.environ.get(ADMIN_ENV)
    if not admin:
        print(f"{ADMIN_ENV} 가 없다. 슈퍼유저 접속 주소를 준다.", file=sys.stderr)
        return 2
    drop_all(admin)
    set_up(admin)
    try:
        with (
            connect(admin, dbname=DATABASE) as admin_db,
            connect(admin, dbname=DATABASE) as owner_db,
        ):
            owner_db.execute("SET ROLE qs_owner")
            default_privileges(admin, admin_db, owner_db)
            definer(admin, admin_db)
            unlock(admin, admin_db)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
