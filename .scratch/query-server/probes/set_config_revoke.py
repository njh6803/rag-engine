"""조회 서버 설계의 프로브 9. `set_config`의 실행 권한을 누가 거둘 수 있는지와, 그 권한이 조회
역할에 남았는지 서버가 묻는 조회(`has_function_privilege`)를 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/set_config_revoke.py \
        > .scratch/query-server/probes/set_config_revoke.out.txt

무엇을 재는지
- a: 슈퍼유저가 아닌 데이터베이스 소유자 `qs_dbowner`가 자기 데이터베이스에서
  `REVOKE EXECUTE ON FUNCTION pg_catalog.set_config(text, text, boolean) FROM PUBLIC`을 쳤을 때
  데이터베이스가 내는 알림과 그 뒤 조회 역할에 권한이 남는지. 이어서 슈퍼유저가 같은 명령을 쳤을 때.
- b: 슈퍼유저가 거둔 뒤, 그 함수를 쓰는 다른 프로그램의 계정 `other_app`에 권한을 다시 주는 일을
  데이터베이스 소유자가 할 수 있는지와 슈퍼유저가 했을 때.
- c: 서버가 권한이 남았는지 묻는 조회. 접속 계정 `qs_login`이 읽기 전용 트랜잭션 안에서 조회 역할
  `qs_reader`의 권한을 물을 수 있는지, 그 답이 조회 역할로 내려가 그 함수를 실제로 불렀을 때와
  같은지, 조회 역할이 속한 역할에 준 권한이 답에 잡히는지, 소유자 권한 함수를 거쳐 남는 길이 답에
  잡히는지, 없는 역할 이름으로 물으면 무엇이 돌아오는지, 한 접속에서 1000번 물을 때 걸린 시간.

재지 않는 것
- 관리형 PostgreSQL 서비스가 주는 가장 높은 계정이 이 명령을 칠 수 있는지. 이 프로브의
  `qs_dbowner`는 맨 PostgreSQL에서 만든 보통 역할(CREATEDB, CREATEROLE)이다.

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_set_config_revoke`와 역할 `qs_dbowner`, `qs_owner`,
  `qs_login`, `qs_reader`, `qs_group`, `other_app`을 지우고 새로 만들고, 끝나면 다시 지운다.
"""

import os
import sys
import time
from typing import Final, LiteralString

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo
from psycopg.errors import Diagnostic

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
DATABASE: Final = "qs_probe_set_config_revoke"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_dbowner", "qs_owner", "qs_login", "qs_reader", "qs_group", "other_app")
ROUNDS: Final = 1000

SET_CONFIG_FN: Final = "pg_catalog.set_config(text, text, boolean)"
REVOKE_PUBLIC: Final = "REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM PUBLIC"
GRANT_OTHER: Final = "GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO other_app"
CHECK: Final = "SELECT has_function_privilege(%s, %s, 'EXECUTE')"
CALL: Final = "SELECT set_config('app.requester', 'bob', true)"
CALL_VIA_OWNER_FN: Final = "SELECT public.sd_set('bob'), current_setting('app.requester', true)"

GROUP_GRANT: Final[tuple[LiteralString, ...]] = (
    "GRANT qs_group TO qs_reader",
    "GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO qs_group",
)
GROUP_REVERT: Final[tuple[LiteralString, ...]] = (
    "REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM qs_group",
    "REVOKE qs_group FROM qs_reader",
)
OWNER_FN_SET_UP: Final[tuple[LiteralString, ...]] = (
    "GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO qs_owner",
    "CREATE FUNCTION public.sd_set(who text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS $$ SELECT set_config('app.requester', who, true) $$",
    "ALTER FUNCTION public.sd_set(text) OWNER TO qs_owner",
    "GRANT EXECUTE ON FUNCTION public.sd_set(text) TO qs_reader",
)
OWNER_FN_REVERT: Final[tuple[LiteralString, ...]] = (
    "DROP FUNCTION public.sd_set(text)",
    "REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM qs_owner",
)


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


def describe(exc: psycopg.Error) -> str:
    message = exc.diag.message_primary or str(exc)
    return f"SQLSTATE {exc.sqlstate} {type(exc).__name__}: {message}"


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
        password = sql.Literal(PASSWORD)
        conn.execute(
            sql.SQL("CREATE ROLE qs_dbowner LOGIN CREATEDB CREATEROLE PASSWORD {}").format(password)
        )
        conn.execute(sql.SQL("CREATE ROLE qs_login LOGIN NOINHERIT PASSWORD {}").format(password))
        conn.execute(sql.SQL("CREATE ROLE other_app LOGIN PASSWORD {}").format(password))
        conn.execute("CREATE ROLE qs_owner NOLOGIN")
        conn.execute("CREATE ROLE qs_reader NOLOGIN")
        conn.execute("CREATE ROLE qs_group NOLOGIN")
        conn.execute("GRANT qs_reader TO qs_login")
        conn.execute(
            sql.SQL("CREATE DATABASE {} OWNER qs_dbowner").format(sql.Identifier(DATABASE))
        )
        attributes = conn.execute(
            "SELECT rolname, rolsuper, rolcreatedb, rolcreaterole FROM pg_roles"
            " WHERE rolname = ANY(%s) ORDER BY rolname",
            (list(ROLES),),
        ).fetchall()
        owner = conn.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s", (DATABASE,)
        ).fetchone()
    out(f"준비: 역할(이름, 슈퍼유저, CREATEDB, CREATEROLE) {attributes}")
    out(f"준비: 데이터베이스 {DATABASE}의 소유자 {owner[0] if owner is not None else '?'}")
    out("준비: 접속 계정 qs_login(NOINHERIT, qs_reader의 멤버), 조회 역할 qs_reader(NOLOGIN)")
    out("묻는 조회: " + CHECK + " (역할 이름, '" + SET_CONFIG_FN + "')")
    out()


def run_with_notices(conn: Connection, statement: LiteralString) -> list[str]:
    notices: list[str] = []

    def collect(diag: Diagnostic) -> None:
        notices.append(f"{diag.severity_nonlocalized} {diag.sqlstate}: {diag.message_primary}")

    conn.add_notice_handler(collect)
    try:
        conn.execute(statement)
    finally:
        conn.remove_notice_handler(collect)
    return notices


def command(admin: str, name: str, statement: LiteralString, *, user: str | None) -> None:
    who = user if user is not None else "슈퍼유저"
    with connect(admin, dbname=DATABASE, user=user) as conn:
        try:
            notices = run_with_notices(conn, statement)
        except psycopg.Error as exc:
            out(f"[{name}] 결과: 오류로 끝났다")
            out(f"    친 역할: {who}")
            out(f"    명령: {statement}")
            out(f"    오류: {describe(exc)}")
            return
    verdict = "오류 없이 끝났고 알림이 있었다" if notices else "오류 없이 끝났고 알림이 없었다"
    out(f"[{name}] 결과: {verdict}")
    out(f"    친 역할: {who}")
    out(f"    명령: {statement}")
    for notice in notices:
        out(f"    알림: {notice}")


def apply(admin: str, statements: tuple[LiteralString, ...]) -> None:
    with connect(admin, dbname=DATABASE) as conn:
        for statement in statements:
            conn.execute(statement)
            out(f"    슈퍼유저가 실행: {statement}")


def ask(admin: str, role: str) -> str:
    """접속 계정이 읽기 전용 트랜잭션 안에서 그 역할의 권한을 묻는다."""
    with connect(admin, dbname=DATABASE, user="qs_login") as conn:
        conn.execute("BEGIN READ ONLY")
        try:
            row = conn.execute(CHECK, (role, SET_CONFIG_FN)).fetchone()
        except psycopg.Error as exc:
            return f"오류 {describe(exc)}"
        finally:
            conn.execute("ROLLBACK")
    return f"답 {row[0] if row is not None else '?'}"


def ask_as_reader(admin: str) -> str:
    """조회 역할로 내려간 뒤 역할 이름을 주지 않는 꼴로 묻는다."""
    with connect(admin, dbname=DATABASE, user="qs_login") as conn:
        conn.execute("BEGIN READ ONLY")
        conn.execute("SET LOCAL ROLE qs_reader")
        try:
            row = conn.execute(
                "SELECT current_user, has_function_privilege(%s, 'EXECUTE')", (SET_CONFIG_FN,)
            ).fetchone()
        except psycopg.Error as exc:
            return f"오류 {describe(exc)}"
        finally:
            conn.execute("ROLLBACK")
    return f"(current_user, 답) {row}"


def call_as_reader(admin: str, statement: LiteralString) -> str:
    """서버의 호출처럼 접속 계정으로 붙어 조회 역할로 내려간 뒤 서버 쪽 커서로 실행한다."""
    with connect(admin, dbname=DATABASE, user="qs_login") as conn:
        conn.execute("BEGIN READ ONLY")
        conn.execute("SET LOCAL ROLE qs_reader")
        try:
            with conn.cursor(name="qs_cap") as cur:
                cur.execute(statement)
                rows = cur.fetchmany(5)
        except psycopg.Error as exc:
            return f"막혔다. {describe(exc)}"
        finally:
            conn.execute("ROLLBACK")
    return f"실행됐다. 받은 것: {rows}"


def state(admin: str) -> None:
    out(f"    그 뒤 접속 계정이 물은 qs_reader의 권한: {ask(admin, 'qs_reader')}")
    out(f"    그 뒤 조회 역할로 내려가 부른 {CALL}: {call_as_reader(admin, CALL)}")


def timing(admin: str) -> None:
    with connect(admin, dbname=DATABASE, user="qs_login") as conn:
        conn.execute(CHECK, ("qs_reader", SET_CONFIG_FN)).fetchone()
        started = time.perf_counter()
        for _ in range(ROUNDS):
            conn.execute(CHECK, ("qs_reader", SET_CONFIG_FN)).fetchone()
        elapsed_ms = (time.perf_counter() - started) * 1000
    out(
        f"[c-5 한 접속에서 {ROUNDS}번 묻는다] 결과: 모두 {elapsed_ms:.0f} ms,"
        f" 한 번에 {elapsed_ms / ROUNDS:.3f} ms"
    )
    out("    이 컨테이너에서 같은 기계의 PostgreSQL에 물은 값이다")


def probe(admin: str) -> None:
    out("== 0. 아무것도 거두지 않은 상태 ==")
    out("[0-1 처음 상태]")
    state(admin)
    out()

    out("== a. 누가 거둘 수 있는가 ==")
    command(
        admin, "a-1 슈퍼유저가 아닌 데이터베이스 소유자가 거둔다", REVOKE_PUBLIC, user="qs_dbowner"
    )
    state(admin)
    command(admin, "a-2 슈퍼유저가 거둔다", REVOKE_PUBLIC, user=None)
    state(admin)
    out()

    out("== b. 거둔 뒤 다른 프로그램의 계정에 다시 주기 ==")
    command(admin, "b-1 데이터베이스 소유자가 other_app에 준다", GRANT_OTHER, user="qs_dbowner")
    out(f"    그 뒤 other_app의 권한: {ask(admin, 'other_app')}")
    command(admin, "b-2 슈퍼유저가 other_app에 준다", GRANT_OTHER, user=None)
    out(f"    그 뒤 other_app의 권한: {ask(admin, 'other_app')}")
    out(f"    그 뒤 qs_reader의 권한: {ask(admin, 'qs_reader')}")
    out()

    out("== c. 서버가 묻는 조회 (PUBLIC에서 거둔 상태) ==")
    out(f"[c-1 조회 역할로 내려간 뒤 역할 이름 없이 묻는다] 결과: {ask_as_reader(admin)}")
    out("[c-2 조회 역할이 속한 역할 qs_group에 권한을 준다]")
    apply(admin, GROUP_GRANT)
    state(admin)
    apply(admin, GROUP_REVERT)
    out("[c-3 소유자 권한 함수 public.sd_set이 안에서 set_config를 부른다]")
    apply(admin, OWNER_FN_SET_UP)
    out(f"    그 뒤 접속 계정이 물은 qs_reader의 권한: {ask(admin, 'qs_reader')}")
    out(
        f"    그 뒤 조회 역할로 내려가 부른 {CALL_VIA_OWNER_FN}:"
        f" {call_as_reader(admin, CALL_VIA_OWNER_FN)}"
    )
    apply(admin, OWNER_FN_REVERT)
    out(f"[c-4 없는 역할 이름 no_such_role로 묻는다] 결과: {ask(admin, 'no_such_role')}")
    timing(admin)


def main() -> int:
    admin = os.environ.get(ADMIN_ENV)
    if not admin:
        print(f"{ADMIN_ENV} 가 없다. 슈퍼유저 접속 주소를 준다.", file=sys.stderr)
        return 2
    drop_all(admin)
    set_up(admin)
    try:
        probe(admin)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
