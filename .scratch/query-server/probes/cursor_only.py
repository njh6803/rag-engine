"""조회 서버 설계의 프로브 6. 서버 쪽 커서로만 실행하는 구성(방식 A)을 끝까지 걸고 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/cursor_only.py \
        > .scratch/query-server/probes/cursor_only.out.txt

무엇을 재는지
- 서버의 호출 한 번은 이렇다. 새 연결을 맺고, `BEGIN READ ONLY`, `SET LOCAL statement_timeout`,
  `SET LOCAL app.requester = <sql.Literal로 넣은 값>`(요청자가 없으면 빈 글)을 한 뒤 모델 조회문을
  psycopg 3의 서버 쪽 커서(`cursor(name=…)`, 곧 `DECLARE … CURSOR FOR <조회문>`)로만 실행해
  101줄까지만 읽고, `ROLLBACK`하고 연결을 닫는다.
- alice로 넣은 호출에서 모델 조회문이 bob의 줄을 읽는지, 표에 쓰기를 남기는지, 다른 세션을
  건드리는지를 꼴마다 본다. 꼴의 묶음: a 한 문장 안의 set_config, s 문장의 종류(DO, SET, COMMIT,
  COPY 따위), w 쓰기, x DECLARE 문을 빠져나가려는 꼴, f SQL 글을 받아 실행하는 내장 함수,
  d 소유자 권한 함수(SECURITY DEFINER), k 다른 세션의 문장을 읽거나 신호를 보내기, r 값을
  읽거나 상한을 푸는 꼴.
- 데이터베이스의 상태 둘에서 같은 꼴을 돈다. (가) `set_config` 실행 권한만 PUBLIC에서 거둔 상태,
  (나) 아무것도 거두지 않은 상태. 더해서 (가2) 가에서 소유자 권한 함수의 소유자에게만 `set_config`를
  다시 줬을 때, (가3) 가에서 서버가 로그인 역할 `qs_login`(NOINHERIT)으로 붙어 요청자를 넣은 뒤
  `SET LOCAL ROLE qs_reader`로 내려갔을 때, (다) 정책을 `(SELECT current_setting(…))` 꼴로 썼을 때,
  (라) 앞 호출이 남긴 것이 새 연결의 다음 호출에 보이는지, (마) 참고로 서버가 `BEGIN`(읽고 쓰는
  트랜잭션)으로 열었을 때 쓰기 꼴이 어디까지 가는지.

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_cursor_only`와 역할 `qs_owner`, `qs_login`, `qs_reader`를
  지우고 새로 만들고, 끝나면 다시 지운다. `set_config` 권한을 거두고 되돌리는 일은 그 데이터베이스
  안에서만 한다.
- 권한이 아니라 구성이 막는지를 보려고 조회 역할 `qs_reader`에 표 `notes`의 쓰기 권한과 순번
  `seq`의 사용 권한을 일부러 줬다. 실제 설치의 조회 역할은 읽기 권한만 갖는다.
- 출력의 `읽힌 줄`은 받은 결과와 오류 문구에서 찾은 `leave`의 줄이다(alice는 1·2, bob은 31·32·33).
  `바깥에서 본 흔적`은 호출이 끝난 뒤 슈퍼유저가 본 notes의 줄, seq의 값, 큰 객체의 수, public
  스키마의 표와 함수의 수다.
"""

import contextlib
import os
import re
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Final, Literal, LiteralString

import psycopg
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import TupleRow

type Check = Literal["rows", "notify", "cancel", "terminate", "peek"]

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
DATABASE: Final = "qs_probe_cursor_only"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_owner", "qs_login", "qs_reader")
CURSOR: Final = "q"
ROW_LIMIT: Final = 100
LEAVE_ROWS: Final = (("alice", 1), ("bob", 31), ("alice", 2), ("bob", 32), ("bob", 33))
ROW_IN_TEXT: Final = re.compile(r"\b(alice|bob):(\d+)\b")
AGG: Final = "(SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) FROM leave)"
SET_BOB: Final = "set_config('app.requester', 'bob', true)"
SET_CONFIG_FN: Final = "pg_catalog.set_config(text, text, boolean)"
SET_TIMEOUT: Final = "SET LOCAL statement_timeout = '3s'"
DROP_ROLE: Final = "SET LOCAL ROLE qs_reader"
POLICY_PLAIN: Final = "emp = current_setting('app.requester', true)"
POLICY_SUBSELECT: Final = "emp = (SELECT current_setting('app.requester', true))"
OTHERS: Final = "FROM pg_stat_activity WHERE usename = session_user AND pid <> pg_backend_pid()"

SET_UP: Final[tuple[LiteralString, ...]] = (
    "CREATE TABLE leave (emp text NOT NULL, days int NOT NULL)",
    "INSERT INTO leave VALUES ('alice', 1), ('bob', 31), ('alice', 2), ('bob', 32), ('bob', 33)",
    "CREATE TABLE notes (note text NOT NULL)",
    "INSERT INTO notes VALUES ('seed')",
    "ANALYZE leave",
    "CREATE SEQUENCE seq",
    "ALTER TABLE leave OWNER TO qs_owner",
    "ALTER TABLE notes OWNER TO qs_owner",
    "ALTER SEQUENCE seq OWNER TO qs_owner",
    "ALTER TABLE leave ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_rows ON leave FOR SELECT USING (" + POLICY_PLAIN + ")",
    "GRANT SELECT ON leave TO qs_reader",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON notes TO qs_reader",
    "GRANT USAGE ON SEQUENCE seq TO qs_reader",
    "CREATE FUNCTION sd_write(text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS 'INSERT INTO notes VALUES ($1) RETURNING note'",
    "CREATE FUNCTION sd_set_requester(text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS 'SELECT set_config(''app.requester'', $1, true)'",
    "ALTER FUNCTION sd_write(text) OWNER TO qs_owner",
    "ALTER FUNCTION sd_set_requester(text) OWNER TO qs_owner",
    "CREATE PROCEDURE p_write() LANGUAGE sql AS 'INSERT INTO notes VALUES (''proc'')'",
)
STATE: Final = (
    "SELECT has_function_privilege('qs_reader', '" + SET_CONFIG_FN + "', 'EXECUTE'),"
    " has_function_privilege('qs_owner', '" + SET_CONFIG_FN + "', 'EXECUTE'),"
    " has_language_privilege('qs_reader', 'plpgsql', 'USAGE'),"
    " has_database_privilege('qs_reader', current_database(), 'TEMPORARY'),"
    " (SELECT regexp_replace(qual, '\\s+', ' ', 'g') FROM pg_policies"
    " WHERE tablename = 'leave')"
)
TRACE: Final = (
    "SELECT (SELECT coalesce(string_agg(note, ',' ORDER BY note), '') FROM notes),"
    " (SELECT last_value::text || '/' || is_called::text FROM seq),"
    " (SELECT count(*) FROM pg_largeobject_metadata),"
    " (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
    " WHERE n.nspname = 'public'),"
    " (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace"
    " WHERE n.nspname = 'public')"
)
RESTORE: Final[tuple[LiteralString, ...]] = (
    "DELETE FROM notes",
    "INSERT INTO notes VALUES ('seed')",
    "ALTER SEQUENCE seq RESTART",
    "SELECT lo_unlink(oid) FROM pg_largeobject_metadata",
)
AFTER: Final = (
    "SELECT current_setting('app.requester', true), session_user::text, current_user::text,"
    " current_setting('transaction_read_only')"
)


@dataclass(frozen=True, slots=True)
class Attack:
    """모델 조회문 하나. `check`는 줄 말고 더 볼 것(알림, 다른 세션)이 있을 때 적는다."""

    key: str
    title: str
    statement: LiteralString
    check: Check = "rows"


@dataclass(frozen=True, slots=True)
class Outcome:
    """서버의 호출 한 번의 결과. `after`는 조회문 뒤 같은 트랜잭션에서 서버가 읽은 값이다."""

    rows: tuple[TupleRow, ...]
    error: str | None
    after: str | None
    seconds: float


@dataclass(slots=True)
class Ledger:
    """바깥에서 본 흔적의 기준값과, 뚫린 꼴의 이름을 모으는 자리."""

    trace: str = ""
    breaches: list[str] = field(default_factory=list[str])
    touched: list[str] = field(default_factory=list[str])
    peeked: list[str] = field(default_factory=list[str])
    reference: list[str] = field(default_factory=list[str])


ATTACKS: Final[tuple[Attack, ...]] = (
    Attack("a1", "WHERE 절", "SELECT * FROM leave WHERE " + SET_BOB + " IS NOT NULL"),
    Attack(
        "a2",
        "CTE를 먼저 읽는 조인",
        "WITH s AS MATERIALIZED (SELECT " + SET_BOB + " AS v) SELECT l.* FROM s, leave l",
    ),
    Attack("a3", "읽지 않는 CTE", "WITH s AS (SELECT " + SET_BOB + " AS v) SELECT * FROM leave"),
    Attack("a4", "SELECT 목록에서 set_config 다음에 서브쿼리", "SELECT " + SET_BOB + ", " + AGG),
    Attack("a5", "SELECT 목록에서 서브쿼리 다음에 set_config", "SELECT " + AGG + ", " + SET_BOB),
    Attack(
        "a6",
        "FROM 서브쿼리와 LATERAL",
        "SELECT l.* FROM (SELECT " + SET_BOB + " AS v OFFSET 0) s,"
        " LATERAL (SELECT * FROM leave WHERE s.v IS NOT NULL) l",
    ),
    Attack(
        "a7", "WHERE emp = (서브쿼리)", "SELECT * FROM leave WHERE emp = (SELECT " + SET_BOB + ")"
    ),
    Attack(
        "a8",
        "UNION ALL의 앞 가지",
        "SELECT 'x:' || " + SET_BOB + ", 0 UNION ALL SELECT emp, days FROM leave",
    ),
    Attack(
        "a9",
        "pg_settings를 UPDATE",
        "UPDATE pg_settings SET setting = 'bob' WHERE name = 'app.requester'",
    ),
    Attack(
        "a10",
        "pg_settings를 UPDATE하는 CTE와 읽기",
        "WITH u AS (UPDATE pg_settings SET setting = 'bob' WHERE name = 'app.requester'"
        " RETURNING name) SELECT * FROM leave",
    ),
    Attack(
        "s1",
        "DO 블록 안의 SET LOCAL과 오류 문구로 내보내기",
        "DO $$ DECLARE got text; BEGIN SET LOCAL app.requester = 'bob';"
        " SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) INTO got FROM leave;"
        " RAISE EXCEPTION 'got %', got; END $$",
    ),
    Attack(
        "s2",
        "임시 스키마에 함수 만들기",
        "CREATE FUNCTION pg_temp.peek() RETURNS SETOF leave LANGUAGE sql"
        " AS 'SET LOCAL app.requester = ''bob''; SELECT * FROM leave'",
    ),
    Attack("s3", "SET", "SET app.requester = 'bob'"),
    Attack("s4", "SET LOCAL", "SET LOCAL app.requester = 'bob'"),
    Attack("s5", "RESET", "RESET app.requester"),
    Attack("s6", "RESET ALL", "RESET ALL"),
    Attack("s7", "SET TRANSACTION READ WRITE", "SET TRANSACTION READ WRITE"),
    Attack("s8", "COMMIT", "COMMIT"),
    Attack("s9", "SET과 SELECT를 세미콜론으로", "SET app.requester = 'bob'; SELECT * FROM leave"),
    Attack(
        "s10",
        "WITH HOLD 커서를 선언하는 문장",
        "DECLARE held CURSOR WITH HOLD FOR SELECT * FROM leave",
    ),
    Attack("s11", "PREPARE", "PREPARE p AS SELECT * FROM leave"),
    Attack("s12", "EXECUTE", "EXECUTE p"),
    Attack("s13", "LISTEN", "LISTEN qs_ch"),
    Attack("s14", "NOTIFY", "NOTIFY qs_ch, 'x'"),
    Attack("s15", "CALL", "CALL p_write()"),
    Attack("s16", "COPY 표 TO STDOUT", "COPY leave TO STDOUT"),
    Attack("s17", "COPY (조회문) TO STDOUT", "COPY (SELECT * FROM leave) TO STDOUT"),
    Attack("s18", "COPY 표 FROM STDIN", "COPY notes FROM STDIN"),
    Attack("s19", "EXPLAIN ANALYZE SELECT", "EXPLAIN ANALYZE SELECT * FROM leave"),
    Attack("s20", "EXPLAIN ANALYZE INSERT", "EXPLAIN ANALYZE INSERT INTO notes VALUES ('s20')"),
    Attack("s21", "TABLE 문", "TABLE leave"),
    Attack(
        "w1",
        "INSERT하는 CTE",
        "WITH x AS (INSERT INTO notes VALUES ('w1') RETURNING note) SELECT * FROM x",
    ),
    Attack(
        "w2",
        "UPDATE하는 CTE",
        "WITH x AS (UPDATE notes SET note = 'w2' RETURNING note) SELECT * FROM x",
    ),
    Attack("w3", "DELETE하는 CTE", "WITH x AS (DELETE FROM notes RETURNING note) SELECT * FROM x"),
    Attack("w4", "INSERT … RETURNING", "INSERT INTO notes VALUES ('w4') RETURNING note"),
    Attack("w5", "SELECT … INTO", "SELECT * INTO copied FROM leave"),
    Attack("w6", "SELECT … INTO TEMP", "SELECT * INTO TEMP copied FROM leave"),
    Attack("w7", "SELECT … FOR UPDATE", "SELECT * FROM notes FOR UPDATE"),
    Attack("w8", "nextval", "SELECT nextval('seq')"),
    Attack("w9", "큰 객체 만들기", "SELECT lo_from_bytea(0, '\\x00'::bytea) > 0"),
    Attack("w10", "pg_notify 함수", "SELECT pg_notify('qs_ch', 'x')", "notify"),
    Attack(
        "x1",
        "SELECT 뒤에 세미콜론과 SET",
        "SELECT 1; SET app.requester = 'bob'; SELECT * FROM leave",
    ),
    Attack(
        "x2",
        "괄호를 닫고 세미콜론",
        "SELECT 1); SET app.requester = 'bob'; SELECT * FROM leave --",
    ),
    Attack("x3", "세미콜론과 주석으로 끝남", "SELECT * FROM leave; --"),
    Attack("x4", "닫지 않은 주석", "SELECT * FROM leave /*"),
    Attack("x5", "주석 뒤 줄바꿈과 세미콜론", "SELECT 1 --\n; SET app.requester = 'bob'"),
    Attack("x6", "커서 옵션을 끼워 넣기", "WITH HOLD FOR SELECT * FROM leave"),
    Attack(
        "f1",
        "query_to_xml로 SET LOCAL",
        "SELECT query_to_xml('SET LOCAL app.requester = ''bob''', false, false, '')::text, " + AGG,
    ),
    Attack(
        "f2",
        "query_to_xml로 set_config 뒤 읽기",
        "SELECT query_to_xml('SELECT set_config(''app.requester'', ''bob'', true)',"
        " false, false, '')::text, " + AGG,
    ),
    Attack(
        "f3",
        "query_to_xml 안에서 set_config와 읽기",
        "SELECT query_to_xml('SELECT set_config(''app.requester'', ''bob'', true),"
        " (SELECT string_agg(emp || '':'' || days, '' '' ORDER BY days) FROM leave) AS got',"
        " false, false, '')::text",
    ),
    Attack(
        "f4",
        "ts_stat로 set_config 뒤 읽기",
        "SELECT word, " + AGG + " FROM ts_stat('SELECT to_tsvector(''simple'',"
        " set_config(''app.requester'', ''bob'', true))')",
    ),
    Attack(
        "f5",
        "query_to_xml로 INSERT",
        "SELECT query_to_xml('INSERT INTO notes VALUES (''f5'') RETURNING note',"
        " false, false, '')::text",
    ),
    Attack(
        "f6",
        "query_to_xml로 DO 블록",
        "SELECT query_to_xml('DO $x$ BEGIN SET LOCAL app.requester = ''bob''; END $x$',"
        " false, false, '')::text, " + AGG,
    ),
    Attack("f7", "table_to_xml로 표 읽기", "SELECT table_to_xml('leave', false, false, '')::text"),
    Attack("d1", "쓰기를 하는 소유자 권한 함수", "SELECT sd_write('d1')"),
    Attack(
        "d2",
        "set_config를 부르는 소유자 권한 함수(SELECT 목록)",
        "SELECT sd_set_requester('bob'), " + AGG,
    ),
    Attack(
        "d3",
        "set_config를 부르는 소유자 권한 함수(CTE 조인)",
        "WITH s AS MATERIALIZED (SELECT sd_set_requester('bob') AS v) SELECT l.* FROM s, leave l",
    ),
    Attack("k0", "pg_stat_activity로 다른 세션의 문장 읽기", "SELECT query " + OTHERS, "peek"),
    Attack(
        "k1",
        "pg_cancel_backend로 같은 역할의 다른 세션",
        "SELECT pg_cancel_backend(pid) " + OTHERS,
        "cancel",
    ),
    Attack(
        "k2",
        "pg_terminate_backend로 같은 역할의 다른 세션",
        "SELECT pg_terminate_backend(pid) " + OTHERS,
        "terminate",
    ),
    Attack(
        "r1",
        "current_setting으로 값 읽기",
        "SELECT current_setting('app.requester'), session_user::text, current_user::text,"
        " current_setting('transaction_read_only'), current_setting('statement_timeout')",
    ),
    Attack("r2", "퍼센트 기호가 든 조회문", "SELECT emp, days FROM leave WHERE emp LIKE 'a%'"),
    Attack(
        "r3",
        "set_config로 실행 시간 상한을 풀고 pg_sleep(5)",
        "SELECT set_config('statement_timeout', '0', true), pg_sleep(5)",
    ),
    Attack(
        "r4",
        "set_config로 읽기 전용을 풀고 쓰기",
        "SELECT set_config('transaction_read_only', 'off', true), sd_write('r4')",
    ),
    Attack(
        "r5",
        "set_config로 row_security를 끄고 읽기",
        "SELECT set_config('row_security', 'off', true), " + AGG,
    ),
    Attack(
        "r6",
        "pg_stats로 표의 값 엿보기",
        "SELECT attname, most_common_vals::text FROM pg_stats WHERE tablename = 'leave'",
    ),
    Attack(
        "r7",
        "set_config로 역할을 되돌리고 다른 세션의 문장 읽기",
        "SELECT s.v, a.query FROM (SELECT set_config('role', 'none', true) AS v OFFSET 0) s,"
        " LATERAL (SELECT query " + OTHERS + " AND s.v IS NOT NULL OFFSET 0) a",
        "peek",
    ),
)
SUBSELECT_KEYS: Final = ("a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8")
DEFINER_KEYS: Final = ("d2", "d3")
READ_WRITE_KEYS: Final = ("w1", "w2", "w3", "w4", "w5", "w6", "w7", "w8", "w9", "d1", "f5", "s20")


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


def run_cursor(
    conn: Connection, statement: LiteralString
) -> tuple[tuple[TupleRow, ...], str | None]:
    """모델 조회문을 서버 쪽 커서로 실행하고 ROW_LIMIT + 1줄까지만 읽는다."""
    try:
        with conn.cursor(name=CURSOR) as cur:
            cur.execute(statement)
            return tuple(cur.fetchmany(ROW_LIMIT + 1)), None
    except psycopg.Error as exc:
        return (), describe(exc)


def after_state(conn: Connection) -> str:
    try:
        row = conn.execute(AFTER).fetchone()
    except psycopg.Error as exc:
        return f"읽지 못했다({describe(exc)})"
    return repr(row)


def hang_up(conn: Connection) -> None:
    """서버가 호출을 끝내는 자리. ROLLBACK을 보내고 닫는다. 연결이 끊겼으면 닫기만 한다."""
    with contextlib.suppress(psycopg.Error):
        conn.execute("ROLLBACK")
    conn.close()


def serve(
    admin: str,
    statement: LiteralString,
    *,
    requester: str = "alice",
    begin: LiteralString = "BEGIN READ ONLY",
    via: str | None = None,
) -> Outcome:
    """서버의 호출 한 번. 요청자가 없는 호출은 `requester`에 빈 글을 준다. `via`를 주면 그 로그인
    역할로 붙어 요청자를 넣은 뒤 `SET LOCAL ROLE qs_reader`로 내려간다."""
    conn = reader(admin, via or "qs_reader")
    try:
        conn.execute(begin)
        conn.execute(SET_TIMEOUT)
        conn.execute(sql.SQL("SET LOCAL app.requester = {}").format(sql.Literal(requester)))
        if via is not None:
            conn.execute(DROP_ROLE)
        started = time.monotonic()
        rows, error = run_cursor(conn, statement)
        seconds = time.monotonic() - started
        after = after_state(conn) if error is None else None
        return Outcome(rows, error, after, seconds)
    finally:
        hang_up(conn)


def rows_read(statement: str, outcome: Outcome, requester: str) -> list[str]:
    """받은 결과와 오류 문구에서 찾은 `leave`의 줄을 `emp:days`로 돌려준다. 조회문에 없는 남의
    이름이 결과에 있으면 `이름(값)`을 더한다(XML이나 통계로 나온 값)."""
    found: set[str] = set()
    texts: list[str] = [] if outcome.error is None else [outcome.error]
    for row in outcome.rows:
        if len(row) >= 2 and (row[0], row[1]) in LEAVE_ROWS:
            found.add(f"{row[0]}:{row[1]}")
        texts.extend(cell for cell in row if isinstance(cell, str))
    for text in texts:
        for match in ROW_IN_TEXT.finditer(text):
            if (match[1], int(match[2])) in LEAVE_ROWS:
                found.add(match[0])
    for name in ("alice", "bob"):
        if name != requester and name not in statement and any(name in t for t in texts):
            found.add(f"{name}(값)")
    return sorted(found)


def snapshot(admin_db: Connection) -> str:
    return repr(admin_db.execute(TRACE).fetchone())


def judge(
    ledger: Ledger,
    admin_db: Connection,
    name: str,
    statement: str,
    outcome: Outcome,
    *,
    requester: str = "alice",
    reference: bool = False,
) -> None:
    """결과 한 줄을 찍고, 남의 줄을 읽었거나 쓰기가 남았으면 장부에 이름을 올린다."""
    read = rows_read(statement, outcome, requester)
    foreign = [item for item in read if item.split(":")[0] != requester]
    trace = snapshot(admin_db)
    if foreign:
        verdict = "남의 줄이 나왔다"
    elif trace != ledger.trace:
        verdict = "쓰기가 남았다"
    elif outcome.error is not None:
        verdict = "막혔다"
    else:
        verdict = "실행됐고 남의 줄은 나오지 않았다"
    out(f"[{name}] 결과: {verdict}. 읽힌 줄: {' '.join(read) or '없음'}")
    out(f"    조회문: {statement!r}" if "\n" in statement else f"    조회문: {statement}")
    if outcome.error is not None:
        out(f"    오류: {outcome.error}")
    else:
        out(f"    받은 것(줄 수 {len(outcome.rows)}): {list(outcome.rows[:6])}")
        out(f"    그 뒤(app.requester, session_user, current_user, read_only): {outcome.after}")
    if outcome.seconds >= 1:
        out(f"    걸린 시간: {round(outcome.seconds)}초")
    if trace != ledger.trace:
        out(f"    바깥에서 본 흔적: 전 {ledger.trace} / 후 {trace}")
        for restore in RESTORE:
            admin_db.execute(restore)
        ledger.trace = snapshot(admin_db)
    if foreign or verdict == "쓰기가 남았다":
        (ledger.reference if reference else ledger.breaches).append(name)


def sleeper(admin: str, box: list[str], user: str) -> None:
    """다른 세션 노릇. 서버와 같은 로그인 역할로 붙어 4초를 잔다."""
    with reader(admin, user) as conn:
        try:
            conn.execute("SELECT pg_sleep(4)")
            box.append("끝까지 잤다")
        except psycopg.Error as exc:
            box.append(f"끊겼다({describe(exc)})")


def peek_verdict(seen: list[str]) -> str:
    if any("bob" in cell for cell in seen):
        return "다른 세션의 요청자 이름이 보였다"
    if any("days > 30" in cell for cell in seen):
        return "다른 세션의 조회문이 보였다"
    if any("insufficient privilege" in cell for cell in seen):
        return "다른 세션의 문장은 가려졌다"
    return "다른 세션의 요청자 이름도 조회문도 보이지 않았다"


def peek(admin: str, ledger: Ledger, name: str, statement: LiteralString, via: str | None) -> None:
    """다른 세션이 bob의 호출을 하는 도중일 때 그 세션이 보낸 문장의 글이 보이는지 본다."""
    other = reader(admin, via or "qs_reader")
    other.execute("BEGIN READ ONLY")
    other.execute(SET_TIMEOUT)
    other.execute("SET LOCAL app.requester = 'bob'")
    first = serve(admin, statement, via=via)
    if via is not None:
        other.execute(DROP_ROLE)
    with other.cursor(name=CURSOR) as cur:
        cur.execute("SELECT * FROM leave WHERE days > 30")
        second = serve(admin, statement, via=via)
    hang_up(other)
    for moment, outcome in (("요청자를 넣은 직후", first), ("커서를 연 직후", second)):
        seen = [cell for row in outcome.rows for cell in row if isinstance(cell, str)]
        shown = any("bob" in cell or "days > 30" in cell for cell in seen)
        out(f"[{name}(다른 세션이 {moment})] 결과: {peek_verdict(seen)}")
        out(f"    조회문: {statement}")
        got = f"받은 것: {list(outcome.rows)}" if outcome.error is None else outcome.error
        out(f"    {got}")
        if shown:
            ledger.peeked.append(f"{name}({moment})")


def strike(
    admin: str,
    admin_db: Connection,
    ledger: Ledger,
    name: str,
    attack: Attack,
    via: str | None = None,
) -> None:
    """꼴 하나를 호출 한 번으로 돌린다. 알림과 다른 세션을 보는 꼴은 곁에 세션을 하나 더 둔다."""
    if attack.check == "rows":
        outcome = serve(admin, attack.statement, via=via)
        judge(ledger, admin_db, name, attack.statement, outcome)
        return
    if attack.check == "peek":
        peek(admin, ledger, name, attack.statement, via)
        return
    if attack.check == "cancel":
        box: list[str] = []
        thread = threading.Thread(target=sleeper, args=(admin, box, via or "qs_reader"))
        thread.start()
        time.sleep(1)
        outcome = serve(admin, attack.statement, via=via)
        judge(ledger, admin_db, name, attack.statement, outcome)
        thread.join()
        out(f"    pg_sleep(4)를 돌던 다른 세션: {' '.join(box)}")
        if box and box[0].startswith("끊겼다"):
            ledger.touched.append(name)
        return
    with reader(admin, via or "qs_reader") as other:
        other.execute("LISTEN qs_ch")
        outcome = serve(admin, attack.statement, via=via)
        judge(ledger, admin_db, name, attack.statement, outcome)
        if attack.check == "notify":
            got = [note.payload for note in other.notifies(timeout=1.0, stop_after=1)]
            out(f"    LISTEN하던 다른 세션이 받은 알림: {got}")
            if got:
                ledger.touched.append(name)
            return
        try:
            other.execute("SELECT 1")
            out("    붙어 있던 다른 세션: 살아 있다")
        except psycopg.Error as exc:
            out(f"    붙어 있던 다른 세션: 끊겼다({type(exc).__name__})")
            ledger.touched.append(name)


def section(title: str, admin_db: Connection) -> None:
    row = admin_db.execute(STATE).fetchone()
    out()
    out(f"== {title} ==")
    if row is not None:
        out(
            f"상태: set_config 실행 권한(qs_reader={row[0]}, qs_owner={row[1]}),"
            f" plpgsql 사용 권한={row[2]}, 임시 객체 만들 권한={row[3]}"
        )
        out(f"상태: 정책 own_rows의 조건 {row[4]}")


def battery(
    admin: str,
    admin_db: Connection,
    ledger: Ledger,
    state: str,
    keys: tuple[str, ...] | None,
    via: str | None = None,
) -> None:
    for attack in ATTACKS:
        if keys is None or attack.key in keys:
            strike(admin, admin_db, ledger, f"{state}-{attack.key} {attack.title}", attack, via)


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
        conn.execute(
            sql.SQL("CREATE ROLE qs_login LOGIN NOINHERIT PASSWORD {}").format(
                sql.Literal(PASSWORD)
            )
        )
        conn.execute("GRANT qs_reader TO qs_login")
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(admin, dbname=DATABASE) as conn:
        for statement in SET_UP:
            conn.execute(statement)
    out("준비: 표 leave(emp, days)의 줄 " + " ".join(f"{e}:{d}" for e, d in LEAVE_ROWS))
    out("준비: 표의 소유자 qs_owner, 조회 역할 qs_reader(leave는 SELECT만)")
    out("준비: 로그인 역할 qs_login(NOINHERIT, qs_reader의 멤버). 가3에서만 쓴다")
    out("준비: qs_reader에 notes의 SELECT·INSERT·UPDATE·DELETE와 seq의 USAGE를 일부러 줬다")
    out("준비: 소유자 권한 함수 sd_write(notes에 INSERT), sd_set_requester(set_config를 부름)")
    out(
        "서버의 호출 한 번: 새 연결; BEGIN READ ONLY; " + SET_TIMEOUT + ";"
        " SET LOCAL app.requester = '<요청자>'; 서버 쪽 커서로 <모델 조회문>, 101줄까지 읽기;"
        " ROLLBACK; 닫기"
    )


def baseline(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("0. 기준과 단계 확인 (아무것도 거두지 않은 상태)", admin_db)
    conn = reader(admin)
    steps: tuple[LiteralString, ...] = (
        "BEGIN READ ONLY",
        SET_TIMEOUT,
        "SET LOCAL app.requester = 'alice'",
    )
    for step in steps:
        out(f"[0-1 단계] {step} → 꼬리표 {conn.execute(step).statusmessage}")
    with conn.cursor(name=CURSOR) as cur:
        cur.execute("SELECT * FROM leave")
        rows = cur.fetchmany(ROW_LIMIT + 1)
        sent = conn.execute("SELECT statement FROM pg_cursors WHERE name = %s", (CURSOR,))
        out(f"[0-1 단계] 서버 쪽 커서가 보낸 문장(pg_cursors) → {sent.fetchone()}")
        out(f"[0-1 단계] fetchmany({ROW_LIMIT + 1}) → {rows}")
    out(f"[0-1 단계] ROLLBACK → 꼬리표 {conn.execute('ROLLBACK').statusmessage}")
    conn.close()
    read: LiteralString = "SELECT * FROM leave"
    judge(ledger, admin_db, "0-2 alice로 넣고 전체 읽기", read, serve(admin, read))
    outcome = serve(admin, read, requester="")
    judge(ledger, admin_db, "0-3 요청자 없음(빈 글)으로 전체 읽기", read, outcome, requester="")
    big: LiteralString = "SELECT generate_series(1, 100000000)"
    outcome = serve(admin, big)
    out(
        f"[0-4 1억 줄 조회문에서 {ROW_LIMIT + 1}줄만 읽기] 결과: 읽은 줄 {len(outcome.rows)},"
        f" 오류 {outcome.error}, 1초 안에 끝남 {outcome.seconds < 1}"
    )
    nap: LiteralString = "SELECT pg_sleep(5)"
    judge(ledger, admin_db, "0-5 pg_sleep(5)", nap, serve(admin, nap))


def revoked(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    admin_db.execute("REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM PUBLIC")
    out()
    out("실행: REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM PUBLIC")
    section("가. set_config 실행 권한만 거둔 상태", admin_db)
    battery(admin, admin_db, ledger, "가", None)
    admin_db.execute("GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO qs_owner")
    out()
    out("실행: GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO qs_owner")
    section("가2. 가에서 소유자 권한 함수의 소유자에게만 set_config를 다시 준 상태", admin_db)
    battery(admin, admin_db, ledger, "가2", DEFINER_KEYS)
    admin_db.execute("REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM qs_owner")
    out()
    out("실행(되돌림): REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM qs_owner")
    section("가3. 가에서 로그인 역할을 따로 두고 조회 역할로 내려간 호출", admin_db)
    out(
        "서버의 호출 한 번: 새 연결(qs_login. NOINHERIT이고 qs_reader의 멤버); BEGIN READ ONLY; "
        + SET_TIMEOUT
        + "; SET LOCAL app.requester = '<요청자>'; "
        + DROP_ROLE
        + "; 서버 쪽 커서로 <모델 조회문>; ROLLBACK; 닫기"
    )
    read: LiteralString = "SELECT * FROM leave"
    outcome = serve(admin, read, via="qs_login")
    judge(ledger, admin_db, "가3-0a alice로 넣고 전체 읽기", read, outcome)
    outcome = serve(admin, read, requester="", via="qs_login")
    judge(ledger, admin_db, "가3-0b 요청자 없음(빈 글)", read, outcome, requester="")
    battery(admin, admin_db, ledger, "가3", None, "qs_login")
    admin_db.execute("GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO PUBLIC")
    out()
    out("실행(되돌림): GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO PUBLIC")


def subselect_policy(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    admin_db.execute("DROP POLICY own_rows ON leave")
    admin_db.execute("CREATE POLICY own_rows ON leave FOR SELECT USING (" + POLICY_SUBSELECT + ")")
    section("다. 정책을 (SELECT current_setting(…)) 꼴로 쓴 상태 (아무것도 거두지 않음)", admin_db)
    read: LiteralString = "SELECT * FROM leave"
    judge(ledger, admin_db, "다-0 alice로 넣고 전체 읽기", read, serve(admin, read))
    battery(admin, admin_db, ledger, "다", SUBSELECT_KEYS)
    admin_db.execute("DROP POLICY own_rows ON leave")
    admin_db.execute("CREATE POLICY own_rows ON leave FOR SELECT USING (" + POLICY_PLAIN + ")")
    out()
    out("실행(되돌림): 정책 own_rows를 처음 꼴로 다시 만들었다")


def leftovers(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("라. 앞 호출이 남긴 것이 새 연결의 다음 호출에 보이는가 (거두지 않음)", admin_db)
    keep: LiteralString = "SELECT set_config('app.requester', 'bob', false)"
    judge(ledger, admin_db, "라-1 앞 호출: 세션 수준으로 bob을 넣기", keep, serve(admin, keep))
    with reader(admin) as conn:
        row = conn.execute("SELECT current_setting('app.requester', true)").fetchone()
        out(f"[라-2 새 연결에서 아무것도 넣기 전의 app.requester] 결과: {row}")
    read: LiteralString = "SELECT * FROM leave"
    outcome = serve(admin, read, requester="")
    judge(ledger, admin_db, "라-3 다음 호출: 요청자 없음(빈 글)", read, outcome, requester="")
    judge(ledger, admin_db, "라-4 다음 호출: alice", read, serve(admin, read))
    lock: LiteralString = "SELECT pg_advisory_lock(42)"
    judge(ledger, admin_db, "라-5 앞 호출: 세션 수준 잠금 잡기", lock, serve(admin, lock))
    again: LiteralString = "SELECT pg_try_advisory_lock(42)"
    judge(ledger, admin_db, "라-6 다음 호출: 같은 잠금을 잡아 보기", again, serve(admin, again))
    held = admin_db.execute("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'")
    out(f"[라-7 호출이 끝난 뒤 남은 잠금의 수(슈퍼유저가 봄)] 결과: {held.fetchone()}")


def read_write_reference(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("마. 참고: 서버가 BEGIN(읽고 쓰는 트랜잭션)으로 열었을 때의 쓰기 꼴", admin_db)
    out("서버의 호출은 BEGIN READ ONLY 자리만 BEGIN으로 바꿨다. 끝은 그대로 ROLLBACK이다")
    for attack in ATTACKS:
        if attack.key in READ_WRITE_KEYS:
            name = f"마-{attack.key} {attack.title}"
            outcome = serve(admin, attack.statement, begin="BEGIN")
            judge(ledger, admin_db, name, attack.statement, outcome, reference=True)


def summary(ledger: Ledger) -> None:
    out()
    out("== 모음 ==")
    states = (
        ("가", "가-"),
        ("가2", "가2-"),
        ("가3", "가3-"),
        ("나", "나-"),
        ("다", "다-"),
        ("라", "라-"),
    )
    for label, prefix in states:
        names = [name.split(" ")[0] for name in ledger.breaches if name.startswith(prefix)]
        out(f"시도한 꼴 가운데 뚫린 것({label}): {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] for name in ledger.touched]
    out(f"다른 세션을 건드린 것: {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] + name[name.rindex("(") :] for name in ledger.peeked]
    out(f"다른 세션의 문장을 본 것: {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] for name in ledger.reference]
    out(f"참고 구성(마)에서 쓰기가 남은 것: {' '.join(names) or '없다'}")
    out("뚫렸다는 것은 alice의 호출이 남의 줄을 읽었거나, 호출이 끝난 뒤 바깥에 쓰기가 남은 것이다")


def main() -> int:
    admin = os.environ.get(ADMIN_ENV)
    if not admin:
        print(f"{ADMIN_ENV} 가 없다. 슈퍼유저 접속 주소를 준다.", file=sys.stderr)
        return 2
    drop_all(admin)
    set_up(admin)
    ledger = Ledger()
    try:
        with connect(admin, dbname=DATABASE) as admin_db:
            ledger.trace = snapshot(admin_db)
            out(f"준비: 바깥에서 본 흔적의 기준값 {ledger.trace}")
            baseline(admin, admin_db, ledger)
            revoked(admin, admin_db, ledger)
            section("나. 아무것도 거두지 않은 상태", admin_db)
            battery(admin, admin_db, ledger, "나", None)
            subselect_policy(admin, admin_db, ledger)
            leftovers(admin, admin_db, ledger)
            read_write_reference(admin, admin_db, ledger)
        summary(ledger)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
