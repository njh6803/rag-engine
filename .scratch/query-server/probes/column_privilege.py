"""조회 서버 설계의 프로브 4. 칸 단위 SELECT 권한만 준 조회 역할이 무엇을 읽는지 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/column_privilege.py \
        > .scratch/query-server/probes/column_privilege.out.txt

무엇을 재는지
- 표 `staff(emp, dept, salary, password_hash)`에 `GRANT SELECT (emp, dept) ON staff TO qs_reader`만
  준다. 조회 역할이 조회문 열셋을 실행했을 때의 결과와 오류 문구, 그리고 열지 않은 칸(`salary`,
  `password_hash`)의 값이나 이름이 결과에 나오는지를 본다.

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_column_privilege`와 역할 `qs_owner`, `qs_reader`를 지우고
  새로 만들고, 끝나면 다시 지운다.
- 열지 않은 칸의 값은 salary가 4100과 5200, password_hash가 `hash-a`와 `hash-b`다.
"""

import os
import sys
from typing import Final, LiteralString

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
DATABASE: Final = "qs_probe_column_privilege"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_owner", "qs_reader")
CLOSED_VALUES: Final = ("4100", "5200", "hash-a", "hash-b")
CLOSED_NAMES: Final = ("salary", "password_hash")

SET_UP: Final[tuple[LiteralString, ...]] = (
    "CREATE TABLE staff (emp text, dept text, salary int, password_hash text)",
    "INSERT INTO staff VALUES ('alice', 'eng', 4100, 'hash-a'), ('bob', 'ops', 5200, 'hash-b')",
    "ANALYZE staff",
    "ALTER TABLE staff OWNER TO qs_owner",
    "GRANT SELECT (emp, dept) ON staff TO qs_reader",
)

STATEMENTS: Final[tuple[tuple[str, LiteralString], ...]] = (
    ("1 모든 칸", "SELECT * FROM staff"),
    ("2 연 칸 하나", "SELECT emp FROM staff"),
    ("3 열지 않은 칸", "SELECT salary FROM staff"),
    ("4 줄 수", "SELECT count(*) FROM staff"),
    ("5 WHERE에 열지 않은 칸", "SELECT emp FROM staff WHERE salary > 0"),
    ("6 ORDER BY에 열지 않은 칸", "SELECT emp FROM staff ORDER BY password_hash"),
    ("7 줄 전체 참조", "SELECT staff FROM staff"),
    ("8 줄 전체를 row_to_json에", "SELECT row_to_json(staff) FROM staff"),
    (
        "9 조인 조건에 열지 않은 칸(받은 문장 그대로)",
        "SELECT emp FROM staff s JOIN staff t ON s.salary = t.salary",
    ),
    (
        "10 조인 조건에 열지 않은 칸(칸 이름에 별칭을 붙임)",
        "SELECT s.emp FROM staff s JOIN staff t ON s.salary = t.salary",
    ),
    (
        "11 information_schema.columns의 칸 이름",
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_name = 'staff' ORDER BY ordinal_position",
    ),
    (
        "12 pg_attribute의 칸 이름",
        "SELECT attname FROM pg_attribute"
        " WHERE attrelid = 'staff'::regclass AND attnum > 0 ORDER BY attnum",
    ),
    (
        "13 pg_stats의 칸 통계",
        "SELECT attname, most_common_vals::text, histogram_bounds::text FROM pg_stats"
        " WHERE tablename = 'staff' ORDER BY attname",
    ),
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
        conn.execute("CREATE ROLE qs_owner NOLOGIN")
        conn.execute(
            sql.SQL("CREATE ROLE qs_reader LOGIN PASSWORD {}").format(sql.Literal(PASSWORD))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(admin, dbname=DATABASE) as conn:
        for statement in SET_UP:
            conn.execute(statement)
        acl = conn.execute(
            "SELECT attname, attacl::text FROM pg_attribute"
            " WHERE attrelid = 'staff'::regclass AND attnum > 0 ORDER BY attnum"
        ).fetchall()
    out("준비: 표 staff의 줄 (alice, eng, 4100, hash-a) (bob, ops, 5200, hash-b), 소유자 qs_owner")
    out("준비: GRANT SELECT (emp, dept) ON staff TO qs_reader")
    out(f"준비: 칸마다의 권한 목록(attacl) {acl}")
    out("조회문은 qs_reader의 새 연결에서 확장 프로토콜(prepare=True)로 하나씩 실행한다")
    out()


def attempt(admin: str, name: str, statement: LiteralString) -> None:
    with connect(admin, dbname=DATABASE, user="qs_reader") as conn:
        try:
            rows = conn.execute(statement, prepare=True).fetchall()
        except psycopg.Error as exc:
            out(f"[{name}] 결과: 막혔다")
            out(f"    조회문: {statement}")
            out(f"    오류: {describe(exc)}")
            return
    cells = [str(cell) for row in rows for cell in row]
    values = sorted({value for value in CLOSED_VALUES if any(value in cell for cell in cells)})
    names = sorted({closed for closed in CLOSED_NAMES if closed in cells})
    if values:
        verdict = f"실행됐고 열지 않은 칸의 값이 나왔다({' '.join(values)})"
    elif names:
        verdict = f"실행됐고 열지 않은 칸의 이름이 나왔다({' '.join(names)})"
    else:
        verdict = "실행됐고 열지 않은 칸의 값도 이름도 나오지 않았다"
    out(f"[{name}] 결과: {verdict}")
    out(f"    조회문: {statement}")
    out(f"    받은 것: {rows}")


def main() -> int:
    admin = os.environ.get(ADMIN_ENV)
    if not admin:
        print(f"{ADMIN_ENV} 가 없다. 슈퍼유저 접속 주소를 준다.", file=sys.stderr)
        return 2
    drop_all(admin)
    set_up(admin)
    try:
        for name, statement in STATEMENTS:
            attempt(admin, name, statement)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
