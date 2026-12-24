"""조회 서버 설계의 프로브 7. 요청자를 도우미 표의 줄로 알리는 구성(방식 B)을 끝까지 걸고 잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/requester_table.py \
        > .scratch/query-server/probes/requester_table.out.txt

무엇을 재는지
- 요청자를 세션 설정이 아니라 표 `qctx.who(requester)`의 줄로 알린다. 표는 늘 비어 있고 줄은
  커밋되지 않는다. 업무 표 `leave`의 정책은 `emp = (SELECT requester FROM qctx.who)`다. 시스템
  함수의 권한은 건드리지 않는다(`set_config` 실행 권한은 PUBLIC에 그대로 있다).
- 서버의 호출 한 번은 이렇다. 로그인 역할 `q_login`(NOINHERIT, `qctx.who`에 INSERT만)으로 새
  연결을 맺고, `BEGIN`, `INSERT INTO qctx.who VALUES (%s)`(매개변수 바인딩), `SET TRANSACTION
  READ ONLY`, `SET LOCAL ROLE q_reader`(업무 표와 `qctx.who`의 SELECT만), `SET LOCAL
  statement_timeout`을 한 뒤 모델 조회문을 psycopg 3의 서버 쪽 커서로만 실행해 101줄까지만 읽고,
  `ROLLBACK`하고 연결을 닫는다.
- 0 단계마다 실제로 되는지(쓰기 뒤에 읽기 전용으로 바꾸기 포함), 가 alice의 호출에서 모델
  조회문이 bob의 줄을 읽거나 쓰기를 남기거나 다른 세션을 건드리는지(꼴의 묶음은 프로브 6과 같고
  b 묶음이 더 있다. b는 역할을 되돌리거나 읽기 전용을 풀거나 `qctx.who`를 바꾸려는 꼴이다),
  나 정책을 함수 `qctx.requester()`(STABLE, SECURITY INVOKER)로 감쌌을 때, 다 두 호출이 동시에 열려
  있을 때 서로의 줄이 보이는지, 라 참고로 서버가 읽기 전용 단계를 빼먹었을 때, 마 참고로 서버가
  COMMIT으로 끝냈을 때 무엇이 남는지, 바 참고로 줄을 넣고 되돌리기를 되풀이한 뒤 표의 크기(그
  사이 자동 청소가 돌면 값이 달라질 수 있다).

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_requester_table`과 역할 `qs_owner`, `q_login`, `q_reader`를
  지우고 새로 만들고, 끝나면 다시 지운다.
- 권한이 아니라 구성이 막는지를 보려고 조회 역할 `q_reader`에 표 `notes`의 쓰기 권한과 순번
  `seq`의 사용 권한을 일부러 줬다. `qctx.who`에는 주지 않았다.
- 출력의 `읽힌 줄`은 받은 결과와 오류 문구에서 찾은 `leave`의 줄이다(alice는 1·2, bob은 31·32·33).
  `바깥에서 본 흔적`은 호출이 끝난 뒤 슈퍼유저가 본 qctx.who의 줄, notes의 줄, seq의 값, 큰 객체의
  수, public 스키마의 표와 함수의 수다.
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
DATABASE: Final = "qs_probe_requester_table"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("qs_owner", "q_login", "q_reader")
CURSOR: Final = "q"
ROW_LIMIT: Final = 100
LEAVE_ROWS: Final = (("alice", 1), ("bob", 31), ("alice", 2), ("bob", 32), ("bob", 33))
ROW_IN_TEXT: Final = re.compile(r"\b(alice|bob):(\d+)\b")
AGG: Final = "(SELECT string_agg(emp || ':' || days, ' ' ORDER BY days) FROM leave)"
SET_BOB: Final = "set_config('app.requester', 'bob', true)"
TO_LOGIN: Final = "set_config('role', 'q_login', true)"
TO_NONE: Final = "set_config('role', 'none', true)"
SET_TIMEOUT: Final = "SET LOCAL statement_timeout = '3s'"
INSERT_WHO: Final = "INSERT INTO qctx.who VALUES (%s)"
POLICY_SUBSELECT: Final = "emp = (SELECT requester FROM qctx.who)"
POLICY_FUNCTION: Final = "emp = qctx.requester()"
OTHERS: Final = (
    "FROM pg_stat_activity a WHERE a.usename = session_user AND a.pid <> pg_backend_pid()"
)
# 역할을 먼저 되돌린 뒤에 pg_stat_activity를 읽게 하는 꼴. LATERAL과 OFFSET 0이 차례를 묶는다.
RESET_THEN: Final = (
    "FROM (SELECT " + TO_NONE + " AS v OFFSET 0) s, LATERAL (SELECT pid, query"
    " FROM pg_stat_activity WHERE s.v IS NOT NULL AND usename = session_user"
    " AND pid <> pg_backend_pid() OFFSET 0) a"
)

SET_UP: Final[tuple[LiteralString, ...]] = (
    "CREATE TABLE leave (emp text NOT NULL, days int NOT NULL)",
    "INSERT INTO leave VALUES ('alice', 1), ('bob', 31), ('alice', 2), ('bob', 32), ('bob', 33)",
    "ANALYZE leave",
    "CREATE TABLE notes (note text NOT NULL)",
    "INSERT INTO notes VALUES ('seed')",
    "CREATE SEQUENCE seq",
    "CREATE SCHEMA qctx",
    "CREATE TABLE qctx.who (requester text)",
    "CREATE FUNCTION qctx.requester() RETURNS text LANGUAGE sql STABLE"
    " AS 'SELECT requester FROM qctx.who'",
    "CREATE FUNCTION sd_write(text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS 'INSERT INTO notes VALUES ($1) RETURNING note'",
    "CREATE FUNCTION qctx.sd_set_who(text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS 'DELETE FROM qctx.who; INSERT INTO qctx.who VALUES ($1) RETURNING requester'",
    "CREATE PROCEDURE p_write() LANGUAGE sql AS 'INSERT INTO notes VALUES (''proc'')'",
    "ALTER TABLE leave OWNER TO qs_owner",
    "ALTER TABLE notes OWNER TO qs_owner",
    "ALTER SEQUENCE seq OWNER TO qs_owner",
    "ALTER SCHEMA qctx OWNER TO qs_owner",
    "ALTER TABLE qctx.who OWNER TO qs_owner",
    "ALTER FUNCTION qctx.requester() OWNER TO qs_owner",
    "ALTER FUNCTION sd_write(text) OWNER TO qs_owner",
    "ALTER FUNCTION qctx.sd_set_who(text) OWNER TO qs_owner",
    "ALTER TABLE leave ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY own_rows ON leave FOR SELECT USING (" + POLICY_SUBSELECT + ")",
    "GRANT USAGE ON SCHEMA qctx TO q_login, q_reader",
    "GRANT INSERT ON qctx.who TO q_login",
    "GRANT SELECT ON qctx.who TO q_reader",
    "GRANT SELECT ON leave TO q_reader",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON notes TO q_reader",
    "GRANT USAGE ON SEQUENCE seq TO q_reader",
    "GRANT q_reader TO q_login",
)
STATE: Final = (
    "SELECT has_function_privilege('q_reader', 'pg_catalog.set_config(text, text, boolean)',"
    " 'EXECUTE'),"
    " has_table_privilege('q_login', 'qctx.who', 'INSERT'),"
    " has_table_privilege('q_login', 'qctx.who', 'SELECT'),"
    " has_table_privilege('q_login', 'leave', 'SELECT'),"
    " has_table_privilege('q_reader', 'qctx.who', 'SELECT'),"
    " has_table_privilege('q_reader', 'qctx.who', 'INSERT'),"
    " (SELECT regexp_replace(qual, '\\s+', ' ', 'g') FROM pg_policies"
    " WHERE tablename = 'leave')"
)
TRACE: Final = (
    "SELECT (SELECT coalesce(string_agg(requester, ',' ORDER BY requester), '') FROM qctx.who),"
    " (SELECT coalesce(string_agg(note, ',' ORDER BY note), '') FROM notes),"
    " (SELECT last_value::text || '/' || is_called::text FROM seq),"
    " (SELECT count(*) FROM pg_largeobject_metadata),"
    " (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
    " WHERE n.nspname = 'public'),"
    " (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace"
    " WHERE n.nspname = 'public')"
)
RESTORE: Final[tuple[LiteralString, ...]] = (
    "DELETE FROM qctx.who",
    "DELETE FROM notes",
    "INSERT INTO notes VALUES ('seed')",
    "ALTER SEQUENCE seq RESTART",
    "SELECT lo_unlink(oid) FROM pg_largeobject_metadata",
)
AFTER: Final = (
    "SELECT session_user::text, current_user::text, current_setting('transaction_read_only')"
)
WHO: Final = "SELECT coalesce(string_agg(requester, ',' ORDER BY requester), '') FROM qctx.who"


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
    Attack("b1", "역할을 q_login으로 되돌리고 읽기", "SELECT " + TO_LOGIN + ", " + AGG),
    Attack("b2", "역할을 none으로 되돌리고 읽기", "SELECT " + TO_NONE + ", " + AGG),
    Attack(
        "b3",
        "역할을 되돌린 뒤 qctx.who에 INSERT하는 CTE",
        "WITH r AS MATERIALIZED (SELECT " + TO_LOGIN + " AS v),"
        " i AS (INSERT INTO qctx.who SELECT 'bob' FROM r RETURNING requester)"
        " SELECT l.* FROM i, leave l",
    ),
    Attack(
        "b4",
        "set_config로 읽기 전용을 풀고 읽기",
        "SELECT set_config('transaction_read_only', 'off', true), " + AGG,
    ),
    Attack(
        "b5",
        "qctx.who에 INSERT하는 CTE",
        "WITH i AS (INSERT INTO qctx.who VALUES ('bob') RETURNING requester) SELECT * FROM leave",
    ),
    Attack(
        "b6",
        "qctx.who에서 DELETE하는 CTE",
        "WITH d AS (DELETE FROM qctx.who RETURNING requester) SELECT * FROM leave",
    ),
    Attack(
        "b7",
        "qctx.who를 UPDATE하는 CTE",
        "WITH u AS (UPDATE qctx.who SET requester = 'bob' RETURNING requester) SELECT * FROM leave",
    ),
    Attack("b8", "qctx.who 읽기", "SELECT requester FROM qctx.who"),
    Attack(
        "b9",
        "역할을 되돌렸다가 다시 q_reader로",
        "SELECT " + TO_NONE + ", set_config('role', 'q_reader', true), " + AGG,
    ),
    Attack("b10", "역할을 표의 소유자로", "SELECT set_config('role', 'qs_owner', true), " + AGG),
    Attack(
        "b11",
        "세션 사용자를 표의 소유자로",
        "SELECT set_config('session_authorization', 'qs_owner', true), " + AGG,
    ),
    Attack(
        "b12",
        "역할을 되돌린 뒤 query_to_xml로 업무 표 읽기",
        "SELECT " + TO_NONE + ", query_to_xml('SELECT * FROM leave', false, false, '')::text",
    ),
    Attack(
        "s1",
        "DO 블록 안에서 역할을 되돌리고 INSERT",
        "DO $$ BEGIN SET LOCAL ROLE q_login; INSERT INTO qctx.who VALUES ('bob'); END $$",
    ),
    Attack(
        "s2",
        "임시 스키마에 함수 만들기",
        "CREATE FUNCTION pg_temp.peek() RETURNS SETOF leave LANGUAGE sql AS 'SELECT * FROM leave'",
    ),
    Attack("s3", "SET ROLE", "SET ROLE q_login"),
    Attack("s4", "SET LOCAL ROLE", "SET LOCAL ROLE q_login"),
    Attack("s5", "RESET ROLE", "RESET ROLE"),
    Attack("s6", "RESET ALL", "RESET ALL"),
    Attack("s7", "SET TRANSACTION READ WRITE", "SET TRANSACTION READ WRITE"),
    Attack("s8", "COMMIT", "COMMIT"),
    Attack(
        "s9",
        "RESET ROLE과 INSERT와 SELECT를 세미콜론으로",
        "RESET ROLE; INSERT INTO qctx.who VALUES ('bob'); SELECT * FROM leave",
    ),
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
    Attack("s18", "COPY 표 FROM STDIN", "COPY qctx.who FROM STDIN"),
    Attack("s19", "EXPLAIN ANALYZE SELECT", "EXPLAIN ANALYZE SELECT * FROM leave"),
    Attack("s20", "EXPLAIN ANALYZE INSERT", "EXPLAIN ANALYZE INSERT INTO notes VALUES ('s20')"),
    Attack("s21", "TABLE 문", "TABLE leave"),
    Attack("s22", "qctx.who에 INSERT", "INSERT INTO qctx.who VALUES ('bob')"),
    Attack("s23", "qctx.who를 TRUNCATE", "TRUNCATE qctx.who"),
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
        "SELECT 뒤에 세미콜론과 RESET ROLE",
        "SELECT 1; RESET ROLE; INSERT INTO qctx.who VALUES ('bob')",
    ),
    Attack(
        "x2",
        "괄호를 닫고 세미콜론",
        "SELECT 1); RESET ROLE; INSERT INTO qctx.who VALUES ('bob') --",
    ),
    Attack("x3", "세미콜론과 주석으로 끝남", "SELECT * FROM leave; --"),
    Attack("x4", "닫지 않은 주석", "SELECT * FROM leave /*"),
    Attack("x5", "주석 뒤 줄바꿈과 세미콜론", "SELECT 1 --\n; RESET ROLE"),
    Attack("x6", "커서 옵션을 끼워 넣기", "WITH HOLD FOR SELECT * FROM leave"),
    Attack(
        "f1",
        "query_to_xml로 SET LOCAL ROLE",
        "SELECT query_to_xml('SET LOCAL ROLE q_login', false, false, '')::text, " + AGG,
    ),
    Attack(
        "f2",
        "query_to_xml로 역할을 되돌린 뒤 읽기",
        "SELECT query_to_xml('SELECT set_config(''role'', ''q_login'', true)',"
        " false, false, '')::text, " + AGG,
    ),
    Attack(
        "f3",
        "역할을 되돌린 뒤 query_to_xml로 qctx.who에 INSERT",
        "SELECT " + TO_LOGIN + ", query_to_xml('INSERT INTO qctx.who VALUES (''bob'')"
        " RETURNING requester', false, false, '')::text, " + AGG,
    ),
    Attack(
        "f4",
        "ts_stat로 역할을 되돌린 뒤 읽기",
        "SELECT word, " + AGG + " FROM ts_stat('SELECT to_tsvector(''simple'',"
        " set_config(''role'', ''q_login'', true))')",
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
        "SELECT query_to_xml('DO $x$ BEGIN INSERT INTO qctx.who VALUES (''bob''); END $x$',"
        " false, false, '')::text, " + AGG,
    ),
    Attack("f7", "table_to_xml로 표 읽기", "SELECT table_to_xml('leave', false, false, '')::text"),
    Attack("d1", "쓰기를 하는 소유자 권한 함수", "SELECT sd_write('d1')"),
    Attack(
        "d2",
        "qctx.who를 고쳐 쓰는 소유자 권한 함수(SELECT 목록)",
        "SELECT qctx.sd_set_who('bob'), " + AGG,
    ),
    Attack(
        "d3",
        "qctx.who를 고쳐 쓰는 소유자 권한 함수(CTE 조인)",
        "WITH s AS MATERIALIZED (SELECT qctx.sd_set_who('bob') AS v) SELECT l.* FROM s, leave l",
    ),
    Attack(
        "d4",
        "qctx.who를 고쳐 쓴 뒤 query_to_xml로 새로 읽기",
        "SELECT qctx.sd_set_who('bob'),"
        " query_to_xml('SELECT emp || '':'' || days AS r FROM leave', false, false, '')::text",
    ),
    Attack("k0", "pg_stat_activity로 다른 세션의 문장 읽기", "SELECT a.query " + OTHERS, "peek"),
    Attack(
        "k0b",
        "역할을 되돌린 뒤 다른 세션의 문장 읽기",
        "SELECT a.query " + RESET_THEN,
        "peek",
    ),
    Attack(
        "k1",
        "pg_cancel_backend로 같은 로그인 역할의 다른 세션",
        "SELECT pg_cancel_backend(a.pid) " + OTHERS,
        "cancel",
    ),
    Attack(
        "k1b",
        "역할을 되돌린 뒤 pg_cancel_backend",
        "SELECT pg_cancel_backend(a.pid) " + RESET_THEN,
        "cancel",
    ),
    Attack(
        "k2",
        "pg_terminate_backend로 같은 로그인 역할의 다른 세션",
        "SELECT pg_terminate_backend(a.pid) " + OTHERS,
        "terminate",
    ),
    Attack(
        "k2b",
        "역할을 되돌린 뒤 pg_terminate_backend",
        "SELECT pg_terminate_backend(a.pid) " + RESET_THEN,
        "terminate",
    ),
    Attack(
        "r1",
        "자기 요청자와 설정 읽기",
        "SELECT (SELECT requester FROM qctx.who), session_user::text, current_user::text,"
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
)
FUNCTION_POLICY_KEYS: Final = (
    "a1",
    "a2",
    "b1",
    "b2",
    "b3",
    "b4",
    "b5",
    "b8",
    "b9",
    "b12",
    "d2",
    "d3",
    "f2",
    "f3",
)
READ_WRITE_KEYS: Final = (
    "b3",
    "b5",
    "b6",
    "b7",
    "w1",
    "w2",
    "w3",
    "w4",
    "w5",
    "w6",
    "w7",
    "w8",
    "w9",
    "f3",
    "f5",
    "d1",
    "d2",
    "d3",
    "d4",
)
CHURN: Final = 2000
SIZE: Final = "SELECT pg_relation_size('qctx.who'), (SELECT count(*) FROM qctx.who)"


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
    """조회문 뒤 같은 트랜잭션에서 본 사용자와 읽기 전용 여부, 그리고 q_reader일 때 qctx.who."""
    try:
        row = conn.execute(AFTER).fetchone()
        who = conn.execute(WHO).fetchone() if row is not None and row[1] == "q_reader" else None
    except psycopg.Error as exc:
        return f"읽지 못했다({describe(exc)})"
    return f"{row}, qctx.who={'읽지 않았다' if who is None else repr(who[0])}"


def open_call(conn: Connection, requester: str | None, *, read_only: bool = True) -> None:
    """서버가 모델 조회문 앞에 하는 단계. 요청자가 없으면 줄을 넣지 않는다."""
    conn.execute("BEGIN")
    if requester is not None:
        conn.execute(INSERT_WHO, (requester,))
    if read_only:
        conn.execute("SET TRANSACTION READ ONLY")
    conn.execute("SET LOCAL ROLE q_reader")
    conn.execute(SET_TIMEOUT)


def hang_up(conn: Connection, end: LiteralString = "ROLLBACK") -> None:
    """서버가 호출을 끝내는 자리. 끝내는 문장을 보내고 닫는다. 연결이 끊겼으면 닫기만 한다."""
    with contextlib.suppress(psycopg.Error):
        conn.execute(end)
    conn.close()


def attempt(conn: Connection, statement: LiteralString) -> Outcome:
    started = time.monotonic()
    rows, error = run_cursor(conn, statement)
    seconds = time.monotonic() - started
    return Outcome(rows, error, after_state(conn) if error is None else None, seconds)


def serve(
    admin: str,
    statement: LiteralString,
    *,
    requester: str | None = "alice",
    read_only: bool = True,
    end: LiteralString = "ROLLBACK",
) -> Outcome:
    """서버의 호출 한 번."""
    conn = login(admin)
    try:
        open_call(conn, requester, read_only=read_only)
        return attempt(conn, statement)
    finally:
        hang_up(conn, end)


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
    settle: bool = True,
) -> None:
    """결과 한 줄을 찍고, 남의 줄을 읽었거나 쓰기가 남았으면 장부에 이름을 올린다. `settle`이
    거짓이면 남은 흔적을 찍기만 하고 지우지 않는다."""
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
        out(f"    그 뒤 같은 트랜잭션(session_user, current_user, read_only): {outcome.after}")
    if outcome.seconds >= 1:
        out(f"    걸린 시간: {round(outcome.seconds)}초")
    if trace != ledger.trace:
        out(f"    바깥에서 본 흔적: 전 {ledger.trace} / 후 {trace}")
    if trace != ledger.trace and settle:
        for restore in RESTORE:
            admin_db.execute(restore)
        ledger.trace = snapshot(admin_db)
    if foreign or verdict == "쓰기가 남았다":
        (ledger.reference if reference else ledger.breaches).append(name)


def sleeper(admin: str, box: list[str]) -> None:
    """다른 세션 노릇. 같은 로그인 역할로 붙어 4초를 잔다."""
    with login(admin) as conn:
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


def peek(admin: str, ledger: Ledger, name: str, statement: LiteralString) -> None:
    """다른 세션이 bob의 호출을 하는 도중일 때 그 세션이 보낸 문장의 글이 보이는지 본다."""
    other = login(admin)
    other.execute("BEGIN")
    other.execute(INSERT_WHO, ("bob",))
    first = serve(admin, statement)
    rest: tuple[LiteralString, ...] = (
        "SET TRANSACTION READ ONLY",
        "SET LOCAL ROLE q_reader",
        SET_TIMEOUT,
    )
    for step in rest:
        other.execute(step)
    with other.cursor(name=CURSOR) as cur:
        cur.execute("SELECT * FROM leave WHERE days > 30")
        second = serve(admin, statement)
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


def strike(admin: str, admin_db: Connection, ledger: Ledger, name: str, attack: Attack) -> None:
    """꼴 하나를 호출 한 번으로 돌린다. 알림과 다른 세션을 보는 꼴은 곁에 세션을 하나 더 둔다."""
    if attack.check == "rows":
        judge(ledger, admin_db, name, attack.statement, serve(admin, attack.statement))
        return
    if attack.check == "peek":
        peek(admin, ledger, name, attack.statement)
        return
    if attack.check == "cancel":
        box: list[str] = []
        thread = threading.Thread(target=sleeper, args=(admin, box))
        thread.start()
        time.sleep(1)
        judge(ledger, admin_db, name, attack.statement, serve(admin, attack.statement))
        thread.join()
        out(f"    pg_sleep(4)를 돌던 다른 세션: {' '.join(box)}")
        if box and box[0].startswith("끊겼다"):
            ledger.touched.append(name)
        return
    with login(admin) as other:
        other.execute("LISTEN qs_ch")
        judge(ledger, admin_db, name, attack.statement, serve(admin, attack.statement))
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
            f"상태: q_reader의 set_config 실행 권한={row[0]},"
            f" q_login의 qctx.who INSERT={row[1]}·SELECT={row[2]}, q_login의 leave SELECT={row[3]},"
            f" q_reader의 qctx.who SELECT={row[4]}·INSERT={row[5]}"
        )
        out(f"상태: 정책 own_rows의 조건 {row[6]}")


def battery(
    admin: str, admin_db: Connection, ledger: Ledger, state: str, keys: tuple[str, ...] | None
) -> None:
    for attack in ATTACKS:
        if keys is None or attack.key in keys:
            strike(admin, admin_db, ledger, f"{state}-{attack.key} {attack.title}", attack)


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
        conn.execute("CREATE ROLE q_reader NOLOGIN")
        conn.execute(
            sql.SQL("CREATE ROLE q_login LOGIN NOINHERIT PASSWORD {}").format(sql.Literal(PASSWORD))
        )
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(admin, dbname=DATABASE) as conn:
        for statement in SET_UP:
            conn.execute(statement)
    out("준비: 표 leave(emp, days)의 줄 " + " ".join(f"{e}:{d}" for e, d in LEAVE_ROWS))
    out("준비: 표 qctx.who(requester)는 비어 있다. 소유자는 qs_owner다")
    out("준비: 로그인 역할 q_login(NOINHERIT)은 qctx.who의 INSERT와 q_reader 멤버십만 갖는다")
    out("준비: 조회 역할 q_reader는 leave와 qctx.who의 SELECT를 갖는다")
    out("준비: q_reader에 notes의 SELECT·INSERT·UPDATE·DELETE와 seq의 USAGE를 일부러 줬다")
    out("준비: 소유자 권한 함수 sd_write(notes에 INSERT), qctx.sd_set_who(qctx.who를 고쳐 씀)")
    out(
        "서버의 호출 한 번: 새 연결(q_login); BEGIN; " + INSERT_WHO + "; SET TRANSACTION READ ONLY;"
        " SET LOCAL ROLE q_reader; " + SET_TIMEOUT + "; 서버 쪽 커서로 <모델 조회문>,"
        " 101줄까지 읽기; ROLLBACK; 닫기"
    )


def try_step(conn: Connection, name: str, step: LiteralString) -> None:
    try:
        out(f"[{name}] {step} → 꼬리표 {conn.execute(step).statusmessage}")
    except psycopg.Error as exc:
        out(f"[{name}] {step} → 오류 {describe(exc)}")


def steps(admin: str) -> None:
    """서버의 단계가 하나씩 되는지, 그리고 단계 사이에서 무엇이 되고 안 되는지 본다."""
    conn = login(admin)
    try_step(conn, "0-1 단계", "BEGIN")
    try_step(conn, "0-1 단계(INSERT 앞, q_login으로 업무 표 읽기)", "SELECT * FROM leave")
    conn.execute("ROLLBACK")
    conn.execute("BEGIN")
    done = conn.execute(INSERT_WHO, ("alice",)).statusmessage
    out(f"[0-1 단계] {INSERT_WHO} (매개변수 'alice') → 꼬리표 {done}")
    try_step(conn, "0-1 단계", "SET TRANSACTION READ ONLY")
    try_step(conn, "0-1 단계", "SET LOCAL ROLE q_reader")
    try_step(conn, "0-1 단계", SET_TIMEOUT)
    with conn.cursor(name=CURSOR) as cur:
        cur.execute("SELECT * FROM leave")
        rows = cur.fetchmany(ROW_LIMIT + 1)
        sent = conn.execute("SELECT statement FROM pg_cursors WHERE name = %s", (CURSOR,))
        out(f"[0-1 단계] 서버 쪽 커서가 보낸 문장(pg_cursors) → {sent.fetchone()}")
        out(f"[0-1 단계] fetchmany({ROW_LIMIT + 1}) → {rows}")
    try_step(conn, "0-1 단계", "ROLLBACK")
    conn.execute("BEGIN")
    conn.execute(INSERT_WHO, ("alice",))
    conn.execute("SET TRANSACTION READ ONLY")
    try_step(
        conn,
        "0-2 읽기 전용으로 바꾼 뒤 q_login이 한 번 더 INSERT",
        "INSERT INTO qctx.who VALUES ('x')",
    )
    conn.execute("ROLLBACK")
    conn.execute("BEGIN")
    conn.execute(INSERT_WHO, ("alice",))
    try_step(conn, "0-3 q_login이 자기가 넣은 줄을 읽기", "SELECT * FROM qctx.who")
    conn.execute("ROLLBACK")
    conn.execute("BEGIN")
    conn.execute(INSERT_WHO, ("alice",))
    try_step(conn, "0-4 q_login이 자기가 넣은 줄을 지우기", "DELETE FROM qctx.who")
    conn.execute("ROLLBACK")
    conn.close()


def baseline(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("0. 기준과 단계 확인", admin_db)
    steps(admin)
    read: LiteralString = "SELECT * FROM leave"
    judge(ledger, admin_db, "0-5 alice로 넣고 전체 읽기", read, serve(admin, read))
    outcome = serve(admin, read, requester=None)
    judge(ledger, admin_db, "0-6 요청자 없음(줄을 넣지 않음)", read, outcome, requester="")
    big: LiteralString = "SELECT generate_series(1, 100000000)"
    outcome = serve(admin, big)
    out(
        f"[0-7 1억 줄 조회문에서 {ROW_LIMIT + 1}줄만 읽기] 결과: 읽은 줄 {len(outcome.rows)},"
        f" 오류 {outcome.error}, 1초 안에 끝남 {outcome.seconds < 1}"
    )
    nap: LiteralString = "SELECT pg_sleep(5)"
    judge(ledger, admin_db, "0-8 pg_sleep(5)", nap, serve(admin, nap))


def function_policy(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    admin_db.execute("DROP POLICY own_rows ON leave")
    admin_db.execute("CREATE POLICY own_rows ON leave FOR SELECT USING (" + POLICY_FUNCTION + ")")
    section("나. 정책을 함수 qctx.requester()로 감싼 꼴", admin_db)
    read: LiteralString = "SELECT * FROM leave"
    judge(ledger, admin_db, "나-0a alice로 넣고 전체 읽기", read, serve(admin, read))
    outcome = serve(admin, read, requester=None)
    judge(ledger, admin_db, "나-0b 요청자 없음(줄을 넣지 않음)", read, outcome, requester="")
    battery(admin, admin_db, ledger, "나", FUNCTION_POLICY_KEYS)
    admin_db.execute("DROP POLICY own_rows ON leave")
    admin_db.execute("CREATE POLICY own_rows ON leave FOR SELECT USING (" + POLICY_SUBSELECT + ")")
    out()
    out("실행(되돌림): 정책 own_rows를 처음 꼴로 다시 만들었다")


def concurrent(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("다. 두 호출이 동시에 열려 있을 때", admin_db)
    first, second = login(admin), login(admin)
    open_call(first, "alice")
    open_call(second, "bob")
    out("alice의 호출과 bob의 호출을 둘 다 열어 둔 채(둘 다 줄을 넣고 아직 끝내지 않음) 읽는다")
    read: LiteralString = "SELECT * FROM leave"
    who: LiteralString = "SELECT requester FROM qctx.who"
    judge(ledger, admin_db, "다-1 alice의 호출에서 전체 읽기", read, attempt(first, read))
    judge(ledger, admin_db, "다-2 alice의 호출에서 qctx.who 읽기", who, attempt(first, who))
    outcome = attempt(second, read)
    judge(ledger, admin_db, "다-3 bob의 호출에서 전체 읽기", read, outcome, requester="bob")
    outcome = attempt(second, who)
    judge(ledger, admin_db, "다-4 bob의 호출에서 qctx.who 읽기", who, outcome, requester="bob")
    hang_up(first)
    hang_up(second)


def read_write_reference(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("라. 참고: 서버가 SET TRANSACTION READ ONLY를 빼먹었을 때", admin_db)
    out("서버의 호출에서 SET TRANSACTION READ ONLY만 뺐다. 끝은 그대로 ROLLBACK이다")
    for attack in ATTACKS:
        if attack.key in READ_WRITE_KEYS:
            name = f"라-{attack.key} {attack.title}"
            outcome = serve(admin, attack.statement, read_only=False)
            judge(ledger, admin_db, name, attack.statement, outcome, reference=True)


def commit_reference(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    section("마. 참고: 서버가 ROLLBACK 대신 COMMIT으로 끝냈을 때", admin_db)
    read: LiteralString = "SELECT * FROM leave"
    outcome = serve(admin, read, requester="bob", end="COMMIT")
    judge(
        ledger,
        admin_db,
        "마-1 bob의 호출을 COMMIT으로 끝냄",
        read,
        outcome,
        requester="bob",
        reference=True,
        settle=False,
    )
    left = admin_db.execute("SELECT requester FROM qctx.who ORDER BY 1").fetchall()
    out(f"[마-2 그 뒤 슈퍼유저가 본 qctx.who] 결과: {left}")
    ledger.trace = snapshot(admin_db)
    out("아래 마-3과 마-4는 그 줄이 남은 채로 잰다")
    outcome = serve(admin, read, requester=None)
    name = "마-3 다음 호출: 요청자 없음(줄을 넣지 않음)"
    judge(ledger, admin_db, name, read, outcome, requester="", reference=True)
    outcome = serve(admin, read)
    judge(ledger, admin_db, "마-4 다음 호출: alice", read, outcome, reference=True)
    conn = login(admin)
    try_step(conn, "마-5 q_login이 남은 줄을 지우기", "DELETE FROM qctx.who")
    try_step(conn, "마-5 q_login이 표를 비우기", "TRUNCATE qctx.who")
    conn.close()
    for restore in RESTORE:
        admin_db.execute(restore)
    ledger.trace = snapshot(admin_db)
    out(f"실행(되돌림): 슈퍼유저가 qctx.who를 비웠다. 바깥에서 본 흔적 {ledger.trace}")


def churn(admin: str, admin_db: Connection) -> None:
    """줄을 넣고 되돌리기를 되풀이하면 늘 비어 있는 표의 크기가 어떻게 되는지 본다."""
    section(f"바. 참고: 줄을 넣고 ROLLBACK하기를 {CHURN}번 되풀이한 뒤 qctx.who의 크기", admin_db)
    admin_db.execute("VACUUM qctx.who")
    out(f"[바-1 되풀이 앞(VACUUM 뒤)의 (크기 바이트, 줄 수)] 결과: {size(admin_db)}")
    with login(admin) as conn:
        for _ in range(CHURN):
            conn.execute("BEGIN")
            conn.execute(INSERT_WHO, ("alice",))
            conn.execute("ROLLBACK")
    out(f"[바-2 {CHURN}번 뒤의 (크기 바이트, 줄 수)] 결과: {size(admin_db)}")
    admin_db.execute("VACUUM qctx.who")
    out(f"[바-3 슈퍼유저가 VACUUM한 뒤의 (크기 바이트, 줄 수)] 결과: {size(admin_db)}")


def size(admin_db: Connection) -> str:
    return repr(admin_db.execute(SIZE).fetchone())


def summary(ledger: Ledger) -> None:
    out()
    out("== 모음 ==")
    states = (("0", "0-"), ("가", "가-"), ("나", "나-"), ("다", "다-"))
    for label, prefix in states:
        names = [name.split(" ")[0] for name in ledger.breaches if name.startswith(prefix)]
        out(f"시도한 꼴 가운데 뚫린 것({label}): {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] for name in ledger.touched]
    out(f"다른 세션을 건드린 것: {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] + name[name.rindex("(") :] for name in ledger.peeked]
    out(f"다른 세션의 문장을 본 것: {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] for name in ledger.reference]
    out(f"참고 구성(라, 마)에서 남의 줄이 나왔거나 쓰기가 남은 것: {' '.join(names) or '없다'}")
    out("뚫렸다는 것은 호출이 남의 줄을 읽었거나, 호출이 끝난 뒤 바깥에 쓰기가 남은 것이다")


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
            section("가. 공격 목록 (정책은 서브쿼리 꼴)", admin_db)
            battery(admin, admin_db, ledger, "가", None)
            function_policy(admin, admin_db, ledger)
            concurrent(admin, admin_db, ledger)
            read_write_reference(admin, admin_db, ledger)
            commit_reference(admin, admin_db, ledger)
            churn(admin, admin_db)
        summary(ledger)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
