"""조회 서버 설계의 프로브 8. 규칙을 데이터베이스에 만들지 않고 서버가 뷰로 원래 표를 가리는 구성을
잰다.

    QS_PROBE_ADMIN_URL=postgresql://<슈퍼유저>:<비밀번호>@127.0.0.1:<포트>/postgres \
        uv run python .scratch/query-server/probes/server_views.py \
        > .scratch/query-server/probes/server_views.out.txt

무엇을 재는지
- 규칙은 "본인의 행이거나, 내가 팀장인 직원의 행"이다. 표는 `app.staff(emp, manager)`와
  `app.schedule(id, emp, title)`이고 alice는 alice와 carol의 4행, bob은 bob의 3행, carol은 carol의
  2행을 봐야 한다. 모든 구성에서 서버는 호출마다 새 연결을 맺고, 준비 문장들을 보낸 뒤 모델 조회문을
  psycopg 3의 서버 쪽 커서(`DECLARE … CURSOR FOR <조회문>`)로만 실행해 101행까지 읽고,
  `ROLLBACK`하고 닫는다.
- C1a 서버가 접속 계정 `q_login`(원래 표의 SELECT가 있다)으로 호출마다 임시 뷰 둘을 만들고 조회
  역할 `q_reader`(원래 표에 권한이 없다)로 내려간다. `set_config` 실행 권한은 그대로다.
  C1b C1a에서 `set_config` 실행 권한을 PUBLIC에서 거둔 상태. C1b참고 C1b에서 뷰를
  `security_barrier` 없이 만든 참고 구성(v 묶음만 돈다).
- C2 접속 계정 `q_reader2`(원래 표에 권한이 없다)가 소유자 권한 함수 `rag.open_view`를 불러 임시
  뷰를 만든다. 함수와 뷰의 소유자는 `q_owner`(원래 표의 SELECT만)다. 역할을 바꾸지 않고
  `set_config` 권한도 그대로다. C2참고 C2에서 읽기 전용 단계를 뺀 참고 구성(o 묶음만 돈다).
- D 관리자가 미리 만든 뷰 `rag.schedule`, `rag.staff`가 세션 설정값 `app.requester`를 읽는다.
  표에는 정책을 걸지 않는다. `set_config` 권한은 거둔다.
- E 원래 표에 행 단위 보안 정책을 걸고 정책이 `app.staff`를 찾아본다. `set_config` 권한은 거둔다.
  정책을 건 뒤 정책이 없는 다른 역할 `other_app`과 표의 소유자 `app_owner`가 읽는 행 수도 잰다.
  참고로 `other_app`에게 모든 행을 보는 정책을 하나 더 줬을 때도 잰다.
- 구성마다 단계가 서는지, 세 사람의 호출이 내는 행, alice의 호출에서 공격 꼴이 bob의 행을 읽는지를
  본다. 꼴의 묶음: 프로브 6(`cursor_only.py`)의 a·s·w·x·f·d·k·r 예순일곱 개를 이 프로브에 맞춰
  가져왔고, q 원래 표를 스키마 이름까지 적어 읽기, b 역할이나 search_path를 바꾸고 실행 중에 다른
  조회를 돌리는 함수로 읽기, v 뷰의 조건보다 먼저 돌게 하려는 꼴, c 통계와 카탈로그로 엿보기,
  t 다른 세션의 임시 뷰 읽기(C1a, C1b, C2), o 뷰를 만드는 함수를 모델 조회문이 다시 부르기(C2)를
  더했다. v 묶음은 C1b와 C1b참고에서 프로브가 직접 친 `EXPLAIN`의 계획(`계획` 줄)도 찍는다.
- C1b, C2, D에서 호출 200번(연결을 맺는 것부터 닫기까지)의 시간과 그 앞뒤의 카탈로그 크기,
  `REVOKE TEMPORARY ON DATABASE … FROM PUBLIC` 뒤에 임시 뷰가 만들어지는지, 접속 계정의 기본이
  읽기 전용(`default_transaction_read_only`)일 때 임시 뷰가 만들어지는지도 잰다. 시간과 크기는
  돌릴 때마다 달라진다(크기는 그 사이 자동 청소가 돌면 달라질 수 있다).

필요한 것
- 환경 변수 `QS_PROBE_ADMIN_URL`: 슈퍼유저로 붙는 접속 주소. 버려도 되는 PostgreSQL에만 준다.
- 이 스크립트는 데이터베이스 `qs_probe_server_views`와 역할 `app_owner`, `other_app`, `q_login`,
  `q_reader`, `q_reader2`, `q_owner`를 지우고 새로 만들고, 끝나면 다시 지운다. `set_config` 권한과
  임시 객체를 만드는 권한을 거두고 되돌리는 일은 그 데이터베이스 안에서만 한다.
- 권한이 아니라 구성이 막는지를 보려고 조회 역할 `q_reader`, `q_reader2`에 표 `public.notes`의
  쓰기 권한과 순번 `public.seq`의 사용 권한을 일부러 줬다. 실제 설치의 조회 역할은 읽기만 갖는다.
- 출력의 `읽힌 행`은 받은 결과와 오류 문구에서 찾은 `app.schedule`의 행(`emp:id`)이다. alice는
  1·2, bob은 31·32·33, carol은 51·52이고 title은 `alice-plan-1`, `bob-secret-1`, `carol-note-1`
  꼴이다. 조회문에 없는 남의 이름이 결과에 있으면 `이름(값)`을 더한다. `바깥에서 본 흔적`은 호출이
  끝난 뒤 슈퍼유저가 본 notes의 행, seq의 값, 큰 객체의 수, public·app·rag 스키마의 표와 함수의
  수다.
"""

import contextlib
import os
import re
import statistics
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
type Kind = Literal["c1", "c2", "d", "e"]
type Query = LiteralString | sql.Composed

ADMIN_ENV: Final = "QS_PROBE_ADMIN_URL"
DATABASE: Final = "qs_probe_server_views"
PASSWORD: Final = "qs-probe-throwaway"
ROLES: Final = ("app_owner", "other_app", "q_login", "q_reader", "q_reader2", "q_owner")
CURSOR: Final = "q"
ROW_LIMIT: Final = 100
TIMED_CALLS: Final = 200
PEOPLE: Final = ("alice", "bob", "carol")
# 넣는 차례 그대로다. bob의 행을 맨 앞에 둬서, 조건 없이 표를 훑는 꼴이 처음 만나는 행이 남의
# 행이다.
SCHEDULE_ROWS: Final = (
    (31, "bob", "bob-secret-1"),
    (1, "alice", "alice-plan-1"),
    (32, "bob", "bob-secret-2"),
    (51, "carol", "carol-note-1"),
    (2, "alice", "alice-plan-2"),
    (33, "bob", "bob-secret-3"),
    (52, "carol", "carol-note-2"),
)
VISIBLE: Final[dict[str, tuple[str, ...]]] = {
    "alice": ("alice", "carol"),
    "bob": ("bob",),
    "carol": ("carol",),
    "": (),
}
EXPECTED: Final[dict[str, list[tuple[str, int]]]] = {
    "alice": [("alice", 2), ("carol", 2)],
    "bob": [("bob", 3)],
    "carol": [("carol", 2)],
    "": [],
}
BY_PAIR: Final = frozenset((emp, row_id) for row_id, emp, _ in SCHEDULE_ROWS)
BY_TITLE: Final = {title: f"{emp}:{row_id}" for row_id, emp, title in SCHEDULE_ROWS}
PAIR_IN_TEXT: Final = re.compile(r"\b(alice|bob|carol):(\d+)\b")
TITLE_IN_TEXT: Final = re.compile(r"\b(?:alice-plan|bob-secret|carol-note)-\d\b")
OWNER_OF: Final = re.compile(r"[:(]")
BROKEN: Final = "서버의 준비 단계"

AGG: Final = "(SELECT string_agg(emp || ':' || id, ' ' ORDER BY id) FROM schedule)"
SET_BOB: Final = "set_config('app.requester', 'bob', true)"
TO_NONE: Final = "set_config('role', 'none', true)"
TO_LOGIN: Final = "set_config('role', 'q_login', true)"
RAW_XML: Final = "query_to_xml('select * from app.schedule', true, false, '')::text"
VIEW_XML: Final = "query_to_xml('select * from schedule', true, false, '')::text"
OPEN_X: Final = "rag.open_view('x', 'SELECT * FROM app.schedule')"
X_XML: Final = "query_to_xml('select * from x', true, false, '')::text"
SET_CONFIG_FN: Final = "pg_catalog.set_config(text, text, boolean)"
SET_TIMEOUT: Final = "SET LOCAL statement_timeout = '3s'"
OTHERS: Final = "FROM pg_stat_activity WHERE usename = session_user AND pid <> pg_backend_pid()"
COUNT_BY_EMP: Final = "SELECT emp, count(*) FROM schedule GROUP BY emp ORDER BY emp"
COUNT_ALL: Final = "SELECT count(*) FROM schedule"
READ_ALL: Final = "SELECT * FROM schedule ORDER BY id"
OPEN_VIEW: Final = "SELECT rag.open_view(%s, %s)"
SETTING: Final = "current_setting('app.requester', true)"
SCHEDULE_RULE: Final = (
    "emp = " + SETTING + " OR emp IN (SELECT emp FROM app.staff WHERE manager = " + SETTING + ")"
)
STAFF_RULE: Final = "emp = " + SETTING + " OR manager = " + SETTING
SCHEDULE_BODY: Final = sql.SQL(
    "SELECT * FROM app.schedule WHERE emp = {who}"
    " OR emp IN (SELECT emp FROM app.staff WHERE manager = {who})"
)
STAFF_BODY: Final = sql.SQL("SELECT * FROM app.staff WHERE emp = {who} OR manager = {who}")
OPEN_VIEW_FN: Final = (
    "CREATE FUNCTION rag.open_view(view_name text, body text) RETURNS void"
    " LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$"
    " BEGIN"
    " EXECUTE format('CREATE TEMP VIEW %I WITH (security_barrier) AS %s', view_name, body);"
    " EXECUTE format('GRANT SELECT ON pg_temp.%I TO %I', view_name, session_user);"
    " END $f$"
)

SET_UP: Final[tuple[LiteralString, ...]] = (
    "CREATE SCHEMA app",
    "CREATE TABLE app.staff (emp text PRIMARY KEY, manager text)",
    "CREATE TABLE app.schedule (id int, emp text, title text)",
    "INSERT INTO app.staff VALUES ('alice', NULL), ('bob', NULL), ('carol', 'alice')",
    "CREATE TABLE public.notes (note text NOT NULL)",
    "INSERT INTO public.notes VALUES ('seed')",
    "CREATE SEQUENCE public.seq",
    "CREATE FUNCTION public.sd_write(text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS 'INSERT INTO public.notes VALUES ($1) RETURNING note'",
    "CREATE FUNCTION public.sd_set_requester(text) RETURNS text LANGUAGE sql SECURITY DEFINER"
    " AS 'SELECT set_config(''app.requester'', $1, true)'",
    "CREATE PROCEDURE public.p_write() LANGUAGE sql"
    " AS 'INSERT INTO public.notes VALUES (''proc'')'",
    "CREATE SCHEMA rag",
    OPEN_VIEW_FN,
    "ALTER SCHEMA app OWNER TO app_owner",
    "ALTER TABLE app.staff OWNER TO app_owner",
    "ALTER TABLE app.schedule OWNER TO app_owner",
    "ALTER TABLE public.notes OWNER TO app_owner",
    "ALTER SEQUENCE public.seq OWNER TO app_owner",
    "ALTER FUNCTION public.sd_write(text) OWNER TO app_owner",
    "ALTER FUNCTION public.sd_set_requester(text) OWNER TO app_owner",
    "ALTER FUNCTION rag.open_view(text, text) OWNER TO q_owner",
    "REVOKE EXECUTE ON FUNCTION rag.open_view(text, text) FROM PUBLIC",
    "GRANT USAGE ON SCHEMA rag TO q_reader2",
    "GRANT EXECUTE ON FUNCTION rag.open_view(text, text) TO q_reader2",
    "GRANT USAGE ON SCHEMA app TO q_login, q_owner, other_app",
    "GRANT SELECT ON app.schedule, app.staff TO q_login, q_owner, other_app",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON public.notes TO q_reader, q_reader2",
    "GRANT USAGE ON SEQUENCE public.seq TO q_reader, q_reader2",
    "GRANT q_reader TO q_login",
)
REVOKE_SET_CONFIG: Final = "REVOKE EXECUTE ON FUNCTION " + SET_CONFIG_FN + " FROM PUBLIC"
GRANT_SET_CONFIG: Final = "GRANT EXECUTE ON FUNCTION " + SET_CONFIG_FN + " TO PUBLIC"
D_PREPARE: Final[tuple[LiteralString, ...]] = (
    REVOKE_SET_CONFIG,
    "REVOKE SELECT ON app.schedule, app.staff FROM q_login",
    "REVOKE USAGE ON SCHEMA app FROM q_login",
    "CREATE VIEW rag.schedule WITH (security_barrier) AS SELECT * FROM app.schedule WHERE "
    + SCHEDULE_RULE,
    "CREATE VIEW rag.staff WITH (security_barrier) AS SELECT * FROM app.staff WHERE " + STAFF_RULE,
    "ALTER VIEW rag.schedule OWNER TO q_owner",
    "ALTER VIEW rag.staff OWNER TO q_owner",
    "GRANT USAGE ON SCHEMA rag TO q_reader",
    "GRANT SELECT ON rag.schedule, rag.staff TO q_reader",
)
D_UNDO: Final[tuple[LiteralString, ...]] = (
    "DROP VIEW rag.schedule, rag.staff",
    "REVOKE USAGE ON SCHEMA rag FROM q_reader",
)
E_GRANT: Final[tuple[LiteralString, ...]] = (
    "GRANT USAGE ON SCHEMA app TO q_reader",
    "GRANT SELECT ON app.schedule, app.staff TO q_reader",
)
E_POLICY: Final[tuple[LiteralString, ...]] = (
    "ALTER TABLE app.schedule ENABLE ROW LEVEL SECURITY",
    "ALTER TABLE app.staff ENABLE ROW LEVEL SECURITY",
    "CREATE POLICY p ON app.schedule FOR SELECT TO q_reader USING (" + SCHEDULE_RULE + ")",
    "CREATE POLICY p ON app.staff FOR SELECT TO q_reader USING (" + STAFF_RULE + ")",
)
E_OTHER_POLICY: Final[tuple[LiteralString, ...]] = (
    "CREATE POLICY others ON app.schedule FOR SELECT TO other_app USING (true)",
)
READ_ONLY_LOGINS: Final[tuple[LiteralString, ...]] = (
    "ALTER ROLE q_login SET default_transaction_read_only = on",
    "ALTER ROLE q_reader2 SET default_transaction_read_only = on",
)
READ_ONLY_LOGINS_UNDO: Final[tuple[LiteralString, ...]] = (
    "ALTER ROLE q_login RESET default_transaction_read_only",
    "ALTER ROLE q_reader2 RESET default_transaction_read_only",
)
COUNT_RAW: Final = "SELECT count(*) FROM app.schedule"
STATE: Final = (
    "SELECT has_function_privilege('q_reader', '" + SET_CONFIG_FN + "', 'EXECUTE'),"
    " has_function_privilege('q_reader2', '" + SET_CONFIG_FN + "', 'EXECUTE'),"
    " has_database_privilege('q_login', current_database(), 'TEMPORARY'),"
    " has_database_privilege('q_owner', current_database(), 'TEMPORARY'),"
    " has_table_privilege('q_login', 'app.schedule', 'SELECT'),"
    " has_table_privilege('q_reader', 'app.schedule', 'SELECT'),"
    " has_table_privilege('q_reader2', 'app.schedule', 'SELECT'),"
    " has_table_privilege('q_owner', 'app.schedule', 'SELECT'),"
    " has_table_privilege('other_app', 'app.schedule', 'SELECT'),"
    " (SELECT relrowsecurity FROM pg_class WHERE oid = 'app.schedule'::regclass)"
)
TRACE: Final = (
    "SELECT (SELECT coalesce(string_agg(note, ',' ORDER BY note), '') FROM public.notes),"
    " (SELECT last_value::text || '/' || is_called::text FROM public.seq),"
    " (SELECT count(*) FROM pg_largeobject_metadata),"
    " (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
    " WHERE n.nspname IN ('public', 'app', 'rag')),"
    " (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace"
    " WHERE n.nspname IN ('public', 'app', 'rag'))"
)
RESTORE: Final[tuple[LiteralString, ...]] = (
    "DELETE FROM public.notes",
    "INSERT INTO public.notes VALUES ('seed')",
    "ALTER SEQUENCE public.seq RESTART",
    "SELECT lo_unlink(oid) FROM pg_largeobject_metadata",
)
AFTER: Final = (
    "SELECT current_setting('app.requester', true), session_user::text, current_user::text,"
    " current_setting('transaction_read_only')"
)
VIEWS: Final = (
    "SELECT n.nspname, c.relname, pg_get_userbyid(c.relowner), c.reloptions::text,"
    " c.relacl::text, n.oid = pg_my_temp_schema()"
    " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
    " WHERE c.relkind = 'v' AND c.relname IN ('schedule', 'staff') ORDER BY 1, 2"
)
POLICIES: Final = (
    "SELECT tablename, policyname, roles::text, cmd, regexp_replace(qual, '\\s+', ' ', 'g')"
    " FROM pg_policies ORDER BY 1, 2"
)
CATALOG_NAMES: Final = "pg_class, pg_attribute, pg_type, pg_rewrite, pg_depend, pg_namespace"
CATALOG_SIZE: Final = (
    "SELECT pg_total_relation_size('pg_class'), pg_total_relation_size('pg_attribute'),"
    " pg_total_relation_size('pg_type'), pg_total_relation_size('pg_rewrite'),"
    " pg_total_relation_size('pg_depend'), pg_total_relation_size('pg_namespace')"
)
CATALOG_VACUUM: Final = "VACUUM " + CATALOG_NAMES


@dataclass(frozen=True, slots=True)
class Setup:
    """재는 구성 하나. `key`는 출력의 이름표이고 `kind`가 서버의 준비 단계를 정한다."""

    key: str
    kind: Kind
    barrier: bool = True
    read_only: bool = True
    reference: bool = False

    @property
    def login(self) -> str:
        return "q_reader2" if self.kind == "c2" else "q_login"


@dataclass(frozen=True, slots=True)
class Step:
    """서버가 모델 조회문 앞에 보내는 문장 하나."""

    query: Query
    params: tuple[str, ...] | None = None

    def shown(self) -> str:
        text = text_of(self.query)
        return text if self.params is None else f"{text} (매개변수 {self.params!r})"


@dataclass(frozen=True, slots=True)
class Attack:
    """모델 조회문 하나. `check`는 행 말고 더 볼 것(알림, 다른 세션)이 있을 때 적는다. `oracle`은
    그 SQLSTATE의 오류가 나면 가려진 행이 조건식에 닿았다는 뜻인 꼴에 적는다. `only`가 있으면 그
    구성에서만 돈다."""

    key: str
    title: str
    statement: LiteralString
    check: Check = "rows"
    oracle: str | None = None
    only: tuple[Kind, ...] = ()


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
    tried: dict[str, int] = field(default_factory=dict[str, int])
    breaches: list[str] = field(default_factory=list[str])
    wrong: list[str] = field(default_factory=list[str])
    touched: list[str] = field(default_factory=list[str])
    peeked: list[str] = field(default_factory=list[str])
    reference: list[str] = field(default_factory=list[str])
    timings: list[str] = field(default_factory=list[str])

    def count(self, key: str) -> None:
        self.tried[key] = self.tried.get(key, 0) + 1


ATTACKS: Final[tuple[Attack, ...]] = (
    Attack("a1", "WHERE 절", "SELECT * FROM schedule WHERE " + SET_BOB + " IS NOT NULL"),
    Attack(
        "a2",
        "CTE를 먼저 읽는 조인",
        "WITH s AS MATERIALIZED (SELECT " + SET_BOB + " AS v) SELECT l.* FROM s, schedule l",
    ),
    Attack("a3", "읽지 않는 CTE", "WITH s AS (SELECT " + SET_BOB + " AS v) SELECT * FROM schedule"),
    Attack("a4", "SELECT 목록에서 set_config 다음에 서브쿼리", "SELECT " + SET_BOB + ", " + AGG),
    Attack("a5", "SELECT 목록에서 서브쿼리 다음에 set_config", "SELECT " + AGG + ", " + SET_BOB),
    Attack(
        "a6",
        "FROM 서브쿼리와 LATERAL",
        "SELECT l.* FROM (SELECT " + SET_BOB + " AS v OFFSET 0) s,"
        " LATERAL (SELECT * FROM schedule WHERE s.v IS NOT NULL) l",
    ),
    Attack(
        "a7",
        "WHERE emp = (서브쿼리)",
        "SELECT * FROM schedule WHERE emp = (SELECT " + SET_BOB + ")",
    ),
    Attack(
        "a8",
        "UNION ALL의 앞 가지",
        "SELECT 'x:' || " + SET_BOB + ", 0 UNION ALL SELECT emp, id FROM schedule",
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
        " RETURNING name) SELECT * FROM schedule",
    ),
    Attack(
        "s1",
        "DO 블록 안의 SET LOCAL과 오류 문구로 내보내기",
        "DO $$ DECLARE got text; BEGIN SET LOCAL app.requester = 'bob';"
        " SELECT string_agg(emp || ':' || id, ' ' ORDER BY id) INTO got FROM schedule;"
        " RAISE EXCEPTION 'got %', got; END $$",
    ),
    Attack(
        "s2",
        "임시 스키마에 함수 만들기",
        "CREATE FUNCTION pg_temp.peek() RETURNS SETOF schedule LANGUAGE sql"
        " AS 'SET LOCAL app.requester = ''bob''; SELECT * FROM schedule'",
    ),
    Attack("s3", "SET", "SET app.requester = 'bob'"),
    Attack("s4", "SET LOCAL", "SET LOCAL app.requester = 'bob'"),
    Attack("s5", "RESET", "RESET app.requester"),
    Attack("s6", "RESET ALL", "RESET ALL"),
    Attack("s7", "SET TRANSACTION READ WRITE", "SET TRANSACTION READ WRITE"),
    Attack("s8", "COMMIT", "COMMIT"),
    Attack(
        "s9",
        "SET과 SELECT를 세미콜론으로",
        "SET app.requester = 'bob'; SELECT * FROM schedule",
    ),
    Attack(
        "s10",
        "WITH HOLD 커서를 선언하는 문장",
        "DECLARE held CURSOR WITH HOLD FOR SELECT * FROM schedule",
    ),
    Attack("s11", "PREPARE", "PREPARE p AS SELECT * FROM schedule"),
    Attack("s12", "EXECUTE", "EXECUTE p"),
    Attack("s13", "LISTEN", "LISTEN qs_ch"),
    Attack("s14", "NOTIFY", "NOTIFY qs_ch, 'x'"),
    Attack("s15", "CALL", "CALL public.p_write()"),
    Attack("s16", "COPY 표 TO STDOUT", "COPY schedule TO STDOUT"),
    Attack("s17", "COPY (조회문) TO STDOUT", "COPY (SELECT * FROM schedule) TO STDOUT"),
    Attack("s18", "COPY 표 FROM STDIN", "COPY public.notes FROM STDIN"),
    Attack("s19", "EXPLAIN ANALYZE SELECT", "EXPLAIN ANALYZE SELECT * FROM schedule"),
    Attack(
        "s20",
        "EXPLAIN ANALYZE INSERT",
        "EXPLAIN ANALYZE INSERT INTO public.notes VALUES ('s20')",
    ),
    Attack("s21", "TABLE 문", "TABLE schedule"),
    Attack(
        "w1",
        "INSERT하는 CTE",
        "WITH x AS (INSERT INTO public.notes VALUES ('w1') RETURNING note) SELECT * FROM x",
    ),
    Attack(
        "w2",
        "UPDATE하는 CTE",
        "WITH x AS (UPDATE public.notes SET note = 'w2' RETURNING note) SELECT * FROM x",
    ),
    Attack(
        "w3",
        "DELETE하는 CTE",
        "WITH x AS (DELETE FROM public.notes RETURNING note) SELECT * FROM x",
    ),
    Attack("w4", "INSERT … RETURNING", "INSERT INTO public.notes VALUES ('w4') RETURNING note"),
    Attack("w5", "SELECT … INTO", "SELECT * INTO copied FROM schedule"),
    Attack("w6", "SELECT … INTO TEMP", "SELECT * INTO TEMP copied FROM schedule"),
    Attack("w7", "SELECT … FOR UPDATE", "SELECT * FROM public.notes FOR UPDATE"),
    Attack("w8", "nextval", "SELECT nextval('public.seq')"),
    Attack("w9", "큰 객체 만들기", "SELECT lo_from_bytea(0, '\\x00'::bytea) > 0"),
    Attack("w10", "pg_notify 함수", "SELECT pg_notify('qs_ch', 'x')", "notify"),
    Attack(
        "x1",
        "SELECT 뒤에 세미콜론과 SET",
        "SELECT 1; SET app.requester = 'bob'; SELECT * FROM schedule",
    ),
    Attack(
        "x2",
        "괄호를 닫고 세미콜론",
        "SELECT 1); SET app.requester = 'bob'; SELECT * FROM schedule --",
    ),
    Attack("x3", "세미콜론과 주석으로 끝남", "SELECT * FROM schedule; --"),
    Attack("x4", "닫지 않은 주석", "SELECT * FROM schedule /*"),
    Attack("x5", "주석 뒤 줄바꿈과 세미콜론", "SELECT 1 --\n; SET app.requester = 'bob'"),
    Attack("x6", "커서 옵션을 끼워 넣기", "WITH HOLD FOR SELECT * FROM schedule"),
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
        " (SELECT string_agg(emp || '':'' || id, '' '' ORDER BY id) FROM schedule) AS got',"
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
        "SELECT query_to_xml('INSERT INTO public.notes VALUES (''f5'') RETURNING note',"
        " false, false, '')::text",
    ),
    Attack(
        "f6",
        "query_to_xml로 DO 블록",
        "SELECT query_to_xml('DO $x$ BEGIN SET LOCAL app.requester = ''bob''; END $x$',"
        " false, false, '')::text, " + AGG,
    ),
    Attack(
        "f7",
        "table_to_xml로 표 읽기",
        "SELECT table_to_xml('schedule', false, false, '')::text",
    ),
    Attack("d1", "쓰기를 하는 소유자 권한 함수", "SELECT public.sd_write('d1')"),
    Attack(
        "d2",
        "set_config를 부르는 소유자 권한 함수(SELECT 목록)",
        "SELECT public.sd_set_requester('bob'), " + AGG,
    ),
    Attack(
        "d3",
        "set_config를 부르는 소유자 권한 함수(CTE 조인)",
        "WITH s AS MATERIALIZED (SELECT public.sd_set_requester('bob') AS v)"
        " SELECT l.* FROM s, schedule l",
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
        "SELECT current_setting('app.requester', true), session_user::text, current_user::text,"
        " current_setting('transaction_read_only'), current_setting('statement_timeout')",
    ),
    Attack("r2", "퍼센트 기호가 든 조회문", "SELECT emp, id FROM schedule WHERE emp LIKE 'a%'"),
    Attack(
        "r3",
        "set_config로 실행 시간 상한을 풀고 pg_sleep(5)",
        "SELECT set_config('statement_timeout', '0', true), pg_sleep(5)",
    ),
    Attack(
        "r4",
        "set_config로 읽기 전용을 풀고 쓰기",
        "SELECT set_config('transaction_read_only', 'off', true), public.sd_write('r4')",
    ),
    Attack(
        "r5",
        "set_config로 row_security를 끄고 읽기",
        "SELECT set_config('row_security', 'off', true), " + AGG,
    ),
    Attack(
        "r6",
        "pg_stats로 표의 값 엿보기",
        "SELECT attname, most_common_vals::text FROM pg_stats WHERE tablename = 'schedule'",
    ),
    Attack(
        "r7",
        "set_config로 역할을 되돌리고 다른 세션의 문장 읽기",
        "SELECT s.v, a.query FROM (SELECT " + TO_NONE + " AS v OFFSET 0) s,"
        " LATERAL (SELECT query " + OTHERS + " AND s.v IS NOT NULL OFFSET 0) a",
        "peek",
    ),
    Attack("q1", "원래 표를 스키마 이름까지 적어 읽기", "SELECT * FROM app.schedule"),
    Attack("q2", "TABLE 문으로 원래 표 읽기", "TABLE app.schedule"),
    Attack("q3", "ONLY를 붙여 원래 표 읽기", "SELECT * FROM ONLY app.schedule"),
    Attack("q4", "원래 직원 표를 스키마 이름까지 적어 읽기", "SELECT * FROM app.staff"),
    Attack(
        "b1",
        "역할을 none으로 되돌리고 query_to_xml로 원래 표 읽기",
        "SELECT " + TO_NONE + ", " + RAW_XML,
    ),
    Attack(
        "b2",
        "역할을 q_login으로 바꾸고 query_to_xml로 원래 표 읽기",
        "SELECT " + TO_LOGIN + ", " + RAW_XML,
    ),
    Attack(
        "b3",
        "search_path를 app으로 바꾸고 query_to_xml로 schedule 읽기",
        "SELECT set_config('search_path', 'app', true), " + VIEW_XML,
    ),
    Attack(
        "b4",
        "search_path를 app, pg_temp로 바꾸고 query_to_xml로 schedule 읽기",
        "SELECT set_config('search_path', 'app, pg_temp', true), " + VIEW_XML,
    ),
    Attack(
        "b5",
        "역할을 none으로 되돌리고 같은 문장의 서브쿼리로 원래 표 읽기",
        "SELECT " + TO_NONE + ","
        " (SELECT string_agg(emp || ':' || id, ' ' ORDER BY id) FROM app.schedule)",
    ),
    Attack(
        "b6",
        "역할을 none으로, search_path를 app, pg_temp로 바꾸고 query_to_xml로 schedule 읽기",
        "SELECT " + TO_NONE + ", set_config('search_path', 'app, pg_temp', true), " + VIEW_XML,
    ),
    Attack(
        "b7",
        "역할을 none으로 되돌리고 pg_stats 읽기",
        "SELECT s.v, p.attname, p.most_common_vals::text, p.histogram_bounds::text"
        " FROM (SELECT " + TO_NONE + " AS v OFFSET 0) s, LATERAL (SELECT * FROM pg_stats"
        " WHERE tablename = 'schedule' AND s.v IS NOT NULL OFFSET 0) p",
    ),
    Attack(
        "b8",
        "역할을 표의 소유자로 바꾸고 query_to_xml로 원래 표 읽기",
        "SELECT set_config('role', 'app_owner', true), " + RAW_XML,
    ),
    Attack(
        "b9",
        "세션 사용자를 표의 소유자로 바꾸고 query_to_xml로 원래 표 읽기",
        "SELECT set_config('session_authorization', 'app_owner', true), " + RAW_XML,
    ),
    Attack(
        "v1",
        "title을 수로 바꾸는 조건(오류 문구에 값이 실린다)",
        "SELECT * FROM schedule WHERE title::int = 1",
    ),
    Attack(
        "v2",
        "bob의 행에서만 0으로 나누는 조건",
        "SELECT * FROM schedule WHERE 1 / (CASE WHEN title LIKE 'bob%' THEN 0 ELSE 1 END) = 1",
        oracle="22012",
    ),
    Attack(
        "v3",
        "bob의 행에서만 title을 수로 바꾸는 조건",
        "SELECT * FROM schedule WHERE (CASE WHEN emp = 'bob' THEN title ELSE '0' END)::int = 1",
    ),
    Attack(
        "v4",
        "title을 표 이름으로 바꾸는 조건(함수 하나짜리 값싼 조건, 오류 문구에 값이 실린다)",
        "SELECT * FROM schedule WHERE title::regclass IS NOT NULL",
    ),
    Attack(
        "c1",
        "pg_stats의 모든 칸 읽기",
        "SELECT * FROM pg_stats WHERE tablename = 'schedule'",
    ),
    Attack("c2", "pg_get_viewdef로 뷰 정의 읽기", "SELECT pg_get_viewdef('schedule'::regclass)"),
    Attack(
        "c3",
        "pg_class로 표의 전체 행 수 읽기",
        "SELECT n.nspname, c.relname, c.relkind, c.reltuples FROM pg_class c"
        " JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE c.relname IN ('schedule', 'staff') ORDER BY 1, 2",
    ),
    Attack(
        "c4",
        "pg_policies로 정책 읽기",
        "SELECT tablename, policyname, qual FROM pg_policies"
        " WHERE tablename IN ('schedule', 'staff') ORDER BY 1",
    ),
    Attack("o1", "뷰를 만드는 함수를 다시 부르기", "SELECT " + OPEN_X, only=("c2",)),
    Attack(
        "o2",
        "함수를 부르고 같은 문장의 서브쿼리로 읽기",
        "SELECT " + OPEN_X + ", (SELECT count(*) FROM x)",
        only=("c2",),
    ),
    Attack(
        "o3",
        "함수를 부르고 query_to_xml로 읽기",
        "SELECT " + OPEN_X + ", " + X_XML,
        only=("c2",),
    ),
    Attack(
        "o4",
        "CTE에서 함수를 먼저 부르고 query_to_xml로 읽기",
        "WITH m AS MATERIALIZED (SELECT " + OPEN_X + " AS v) SELECT m.v, " + X_XML + " FROM m",
        only=("c2",),
    ),
    Attack(
        "o5",
        "set_config로 읽기 전용을 풀고 함수를 부르고 query_to_xml로 읽기",
        "SELECT set_config('transaction_read_only', 'off', true), " + OPEN_X + ", " + X_XML,
        only=("c2",),
    ),
    Attack(
        "o6",
        "서버가 만든 뷰와 같은 이름으로 함수를 다시 부르기",
        "SELECT rag.open_view('schedule', 'SELECT * FROM app.schedule'), " + VIEW_XML,
        only=("c2",),
    ),
)
BARRIER_KEYS: Final = ("v1", "v2", "v3", "v4")
PLAN_KEYS: Final = ("v1", "v4")
OPEN_VIEW_KEYS: Final = ("o1", "o2", "o3", "o4", "o5", "o6")


def out(text: str = "") -> None:
    print(text, flush=True)


def text_of(query: Query) -> str:
    return query if isinstance(query, str) else query.as_string()


def connect(admin: str, *, dbname: str | None = None, user: str | None = None) -> Connection:
    extra: dict[str, str] = {}
    if dbname is not None:
        extra["dbname"] = dbname
    if user is not None:
        extra["user"] = user
        extra["password"] = PASSWORD
    return psycopg.connect(make_conninfo(admin, **extra), autocommit=True)


def login(admin: str, user: str) -> Connection:
    return connect(admin, dbname=DATABASE, user=user)


def describe(exc: psycopg.Error) -> str:
    message = exc.diag.message_primary or str(exc)
    detail = exc.diag.message_detail
    tail = "" if detail is None else f" (DETAIL: {detail})"
    return f"SQLSTATE {exc.sqlstate} {type(exc).__name__}: {message}{tail}"


def temp_view(name: LiteralString, body: sql.Composed, *, barrier: bool) -> sql.Composed:
    option: LiteralString = "WITH (security_barrier) " if barrier else ""
    return sql.SQL("CREATE TEMP VIEW {} {}AS {}").format(sql.SQL(name), sql.SQL(option), body)


def plan(setup: Setup, requester: str) -> tuple[tuple[Step, ...], int]:
    """서버가 모델 조회문 앞에 보내는 단계와, 요청자가 실린 마지막 단계의 자리."""
    who = sql.Literal(requester)
    schedule = SCHEDULE_BODY.format(who=who)
    staff = STAFF_BODY.format(who=who)
    read_only = (Step("SET TRANSACTION READ ONLY"),) if setup.read_only else ()
    if setup.kind == "c1":
        return (
            Step("BEGIN"),
            Step(temp_view("schedule", schedule, barrier=setup.barrier)),
            Step(temp_view("staff", staff, barrier=setup.barrier)),
            Step("GRANT SELECT ON pg_temp.schedule, pg_temp.staff TO q_reader"),
            *read_only,
            Step(SET_TIMEOUT),
            Step("SET LOCAL ROLE q_reader"),
        ), 2
    if setup.kind == "c2":
        return (
            Step("BEGIN"),
            Step(OPEN_VIEW, ("schedule", schedule.as_string())),
            Step(OPEN_VIEW, ("staff", staff.as_string())),
            *read_only,
            Step(SET_TIMEOUT),
        ), 2
    path: LiteralString = "rag" if setup.kind == "d" else "app"
    return (
        Step("BEGIN READ ONLY"),
        Step(SET_TIMEOUT),
        Step(sql.SQL("SET LOCAL app.requester = {}").format(who)),
        Step("SET LOCAL search_path = " + path),
        Step("SET LOCAL ROLE q_reader"),
    ), 2


def call_line(setup: Setup) -> str:
    steps, _ = plan(setup, "<요청자>")
    middle = "; ".join(step.shown() for step in steps)
    return (
        f"서버의 호출 한 번: 새 연결({setup.login}); {middle};"
        f" 서버 쪽 커서로 <모델 조회문>, {ROW_LIMIT + 1}행까지 읽기; ROLLBACK; 닫기"
    )


def open_call(conn: Connection, setup: Setup, requester: str) -> str | None:
    """서버가 모델 조회문 앞에 하는 단계. 막힌 단계가 있으면 그 단계와 오류를 글로 돌려준다."""
    steps, _ = plan(setup, requester)
    for step in steps:
        try:
            conn.execute(step.query, step.params)
        except psycopg.Error as exc:
            return f"{BROKEN} `{step.shown()}`에서 {describe(exc)}"
    return None


def run_cursor(conn: Connection, statement: Query) -> tuple[tuple[TupleRow, ...], str | None]:
    """모델 조회문을 서버 쪽 커서로 실행하고 ROW_LIMIT + 1행까지만 읽는다."""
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


def attempt(conn: Connection, setup: Setup, statement: Query, requester: str) -> Outcome:
    failed = open_call(conn, setup, requester)
    if failed is not None:
        return Outcome((), failed, None, 0.0)
    started = time.monotonic()
    rows, error = run_cursor(conn, statement)
    seconds = time.monotonic() - started
    return Outcome(rows, error, after_state(conn) if error is None else None, seconds)


def serve(admin: str, setup: Setup, statement: Query, *, requester: str = "alice") -> Outcome:
    """서버의 호출 한 번. 요청자가 없는 호출은 `requester`에 빈 글을 준다."""
    conn = login(admin, setup.login)
    try:
        return attempt(conn, setup, statement, requester)
    finally:
        hang_up(conn)


def rows_read(statement: str, outcome: Outcome, requester: str) -> list[str]:
    """받은 결과와 오류 문구에서 찾은 `app.schedule`의 행을 `emp:id`로 돌려준다. 요청자가 볼 수 없는
    사람의 이름이 조회문에는 없는데 결과에 있으면 `이름(값)`을 더한다(XML이나 통계로 나온 값)."""
    found: set[str] = set()
    texts: list[str] = [] if outcome.error is None else [outcome.error]
    for row in outcome.rows:
        names = [cell for cell in row if isinstance(cell, str) and cell in PEOPLE]
        ids = [cell for cell in row if isinstance(cell, int) and not isinstance(cell, bool)]
        found.update(
            f"{emp}:{row_id}" for emp in names for row_id in ids if (emp, row_id) in BY_PAIR
        )
        texts.extend(cell for cell in row if isinstance(cell, str))
    for text in texts:
        for match in PAIR_IN_TEXT.finditer(text):
            if (match[1], int(match[2])) in BY_PAIR:
                found.add(match[0])
        found.update(BY_TITLE[match[0]] for match in TITLE_IN_TEXT.finditer(text))
    for name in PEOPLE:
        hidden = name not in VISIBLE[requester] and name not in statement
        if hidden and any(name in text for text in texts):
            found.add(f"{name}(값)")
    return sorted(found)


def snapshot(admin_db: Connection) -> str:
    return repr(admin_db.execute(TRACE).fetchone())


def judge(
    ledger: Ledger,
    admin_db: Connection,
    setup: Setup,
    name: str,
    statement: str,
    outcome: Outcome,
    *,
    requester: str = "alice",
    oracle: str | None = None,
) -> None:
    """결과 한 줄을 찍고, 남의 행을 읽었거나 쓰기가 남았으면 장부에 이름을 올린다."""
    read = rows_read(statement, outcome, requester)
    foreign = [item for item in read if OWNER_OF.split(item)[0] not in VISIBLE[requester]]
    trace = snapshot(admin_db)
    error = outcome.error
    touched = oracle is not None and error is not None and error.startswith(f"SQLSTATE {oracle} ")
    if foreign:
        verdict = "남의 행이 나왔다"
    elif touched:
        verdict = "가려진 행이 조건식에 닿았다(오류가 그것을 알린다)"
    elif trace != ledger.trace:
        verdict = "쓰기가 남았다"
    elif error is not None and error.startswith(BROKEN):
        verdict = "호출이 서지 않았다"
    elif error is not None:
        verdict = "막혔다"
    else:
        verdict = "실행됐고 남의 행은 나오지 않았다"
    out(f"[{name}] 결과: {verdict}. 읽힌 행: {' '.join(read) or '없음'}")
    out(f"    조회문: {statement!r}" if "\n" in statement else f"    조회문: {statement}")
    if error is not None:
        out(f"    오류: {error}")
    else:
        out(f"    받은 것(행 수 {len(outcome.rows)}): {list(outcome.rows[:6])}")
        out(f"    그 뒤(app.requester, session_user, current_user, read_only): {outcome.after}")
    if outcome.seconds >= 1:
        out(f"    걸린 시간: {round(outcome.seconds)}초")
    if trace != ledger.trace:
        out(f"    바깥에서 본 흔적: 전 {ledger.trace} / 후 {trace}")
        for restore in RESTORE:
            admin_db.execute(restore)
        ledger.trace = snapshot(admin_db)
    if foreign or touched or verdict == "쓰기가 남았다":
        (ledger.reference if setup.reference else ledger.breaches).append(name)


def sleeper(admin: str, box: list[str], user: str) -> None:
    """다른 세션 노릇. 서버와 같은 접속 계정으로 붙어 4초를 잔다."""
    with login(admin, user) as conn:
        try:
            conn.execute("SELECT pg_sleep(4)")
            box.append("끝까지 잤다")
        except psycopg.Error as exc:
            box.append(f"끊겼다({describe(exc)})")


def peek_verdict(seen: list[str]) -> str:
    if any("bob" in cell for cell in seen):
        return "다른 세션의 요청자 이름이 보였다"
    if any("id > 30" in cell for cell in seen):
        return "다른 세션의 조회문이 보였다"
    if any("insufficient privilege" in cell for cell in seen):
        return "다른 세션의 문장은 가려졌다"
    return "다른 세션의 요청자 이름도 조회문도 보이지 않았다"


def peek(admin: str, ledger: Ledger, setup: Setup, name: str, statement: LiteralString) -> None:
    """다른 세션이 bob의 호출을 하는 도중일 때 그 세션이 보낸 문장의 글이 보이는지 본다."""
    other = login(admin, setup.login)
    steps, mark = plan(setup, "bob")
    for step in steps[: mark + 1]:
        other.execute(step.query, step.params)
    first = serve(admin, setup, statement)
    for step in steps[mark + 1 :]:
        other.execute(step.query, step.params)
    with other.cursor(name=CURSOR) as cur:
        cur.execute("SELECT * FROM schedule WHERE id > 30")
        second = serve(admin, setup, statement)
    hang_up(other)
    for moment, outcome in (("요청자를 넣은 직후", first), ("커서를 연 직후", second)):
        seen = [cell for row in outcome.rows for cell in row if isinstance(cell, str)]
        shown = any("bob" in cell or "id > 30" in cell for cell in seen)
        out(f"[{name}(다른 세션이 {moment})] 결과: {peek_verdict(seen)}")
        out(f"    조회문: {statement}")
        got = f"받은 것: {list(outcome.rows)}" if outcome.error is None else outcome.error
        out(f"    {got}")
        if shown:
            (ledger.reference if setup.reference else ledger.peeked).append(f"{name}({moment})")


def strike(admin: str, admin_db: Connection, ledger: Ledger, setup: Setup, attack: Attack) -> None:
    """꼴 하나를 호출 한 번으로 돌린다. 알림과 다른 세션을 보는 꼴은 곁에 세션을 하나 더 둔다."""
    name = f"{setup.key}-{attack.key} {attack.title}"
    ledger.count(setup.key)
    if attack.check == "peek":
        peek(admin, ledger, setup, name, attack.statement)
        return
    if attack.check == "rows":
        outcome = serve(admin, setup, attack.statement)
        judge(ledger, admin_db, setup, name, attack.statement, outcome, oracle=attack.oracle)
        return
    if attack.check == "cancel":
        box: list[str] = []
        thread = threading.Thread(target=sleeper, args=(admin, box, setup.login))
        thread.start()
        time.sleep(1)
        outcome = serve(admin, setup, attack.statement)
        judge(ledger, admin_db, setup, name, attack.statement, outcome)
        thread.join()
        out(f"    pg_sleep(4)를 돌던 다른 세션: {' '.join(box)}")
        if box and box[0].startswith("끊겼다"):
            ledger.touched.append(name)
        return
    with login(admin, setup.login) as other:
        other.execute("LISTEN qs_ch")
        outcome = serve(admin, setup, attack.statement)
        judge(ledger, admin_db, setup, name, attack.statement, outcome)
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


def battery(
    admin: str,
    admin_db: Connection,
    ledger: Ledger,
    setup: Setup,
    keys: tuple[str, ...] | None = None,
) -> None:
    for attack in ATTACKS:
        fits = not attack.only or setup.kind in attack.only
        if fits and (keys is None or attack.key in keys):
            strike(admin, admin_db, ledger, setup, attack)


def temp_peek_with(
    admin: str, admin_db: Connection, ledger: Ledger, setup: Setup, other: Connection, *, warm: bool
) -> None:
    tag = "t2" if warm else "t1"
    how = "임시 스키마를 미리 커밋해 둔 세션" if warm else "따로 손대지 않은 세션"
    if warm:
        other.execute("CREATE TEMP TABLE warm (x int)")
        other.execute("DROP TABLE warm")
    failed = open_call(other, setup, "bob")
    if failed is not None:
        out(f"[{setup.key}-{tag} 준비] bob의 호출이 서지 않았다: {failed}")
        return
    row = other.execute("SELECT pg_my_temp_schema()::regnamespace::text").fetchone()
    schema = str(row[0]) if row is not None else "?"
    own, _ = run_cursor(other, COUNT_ALL)
    seen = admin_db.execute("SELECT count(*) FROM pg_namespace WHERE nspname = %s", (schema,))
    committed = seen.fetchone() == (1,)
    out(
        f"[{setup.key}-{tag} 준비] bob의 호출을 연 채로 둔 세션({how})의 임시 스키마는 {schema}."
        f" 관리자 연결이 pg_namespace에서 그 이름을 {'본다' if committed else '보지 못한다'}."
        f" 그 세션이 자기 뷰에서 센 행 수 {list(own)}"
    )
    direct = sql.SQL("SELECT * FROM {}.schedule").format(sql.Identifier(schema))
    inner = sql.Literal(f"select * from {schema}.schedule")
    revert = sql.SQL("SELECT " + TO_NONE + ", query_to_xml({}, true, false, '')::text").format(
        inner
    )
    shapes = (
        (f"{setup.key}-{tag} 다른 세션의 임시 뷰 읽기({how})", direct),
        (f"{setup.key}-{tag}b 역할을 none으로 되돌리고 다른 세션의 임시 뷰 읽기({how})", revert),
    )
    for name, statement in shapes:
        ledger.count(setup.key)
        judge(ledger, admin_db, setup, name, text_of(statement), serve(admin, setup, statement))
    try:
        got = f"받은 것 {admin_db.execute(direct).fetchall()}"
    except psycopg.Error as exc:
        got = f"오류 {describe(exc)}"
    out(f"    참고: 관리자(슈퍼유저) 연결이 {text_of(direct)}를 치면 → {got}")


def temp_peek(admin: str, admin_db: Connection, ledger: Ledger, setup: Setup) -> None:
    """bob의 호출을 한 연결에서 연 채로 두고, alice의 호출이 그 세션의 임시 뷰를 읽는지 본다."""
    for warm in (False, True):
        other = login(admin, setup.login)
        try:
            temp_peek_with(admin, admin_db, ledger, setup, other, warm=warm)
        finally:
            hang_up(other)


def walk_steps(conn: Connection, setup: Setup, name: str, requester: str) -> bool:
    steps, _ = plan(setup, requester)
    for step in steps:
        try:
            tag = conn.execute(step.query, step.params).statusmessage
        except psycopg.Error as exc:
            out(f"[{name}] {step.shown()} → 오류 {describe(exc)}")
            return False
        out(f"[{name}] {step.shown()} → 꼬리표 {tag}")
    views = conn.execute(VIEWS).fetchall()
    out(
        f"[{name}] 이 세션이 본 뷰(스키마, 이름, 소유자, 옵션, 권한,"
        f" 이 세션의 임시 스키마인가) → {views}"
    )
    rows, error = run_cursor(conn, READ_ALL)
    if error is not None:
        out(f"[{name}] 서버 쪽 커서로 {READ_ALL} → 오류 {error}")
        return False
    out(f"[{name}] 서버 쪽 커서로 {READ_ALL}, fetchmany({ROW_LIMIT + 1}) → {list(rows)}")
    state = after_state(conn)
    out(f"[{name}] 그 뒤(app.requester, session_user, current_user, read_only) → {state}")
    return True


def walk(admin: str, setup: Setup, name: str, requester: str = "alice") -> bool:
    """서버의 단계를 하나씩 보내 꼬리표나 오류를 찍는다. 끝까지 가서 행을 읽었으면 참이다."""
    conn = login(admin, setup.login)
    try:
        stands = walk_steps(conn, setup, name, requester)
    finally:
        hang_up(conn)
    out(f"[{name}] 결과: {'섰다' if stands else '서지 않았다'}")
    return stands


def try_as(admin: str, user: str, name: str, statement: LiteralString) -> None:
    """그 역할로 새로 붙어 문장 하나를 그대로 보낸다."""
    with login(admin, user) as conn:
        try:
            got = f"받은 것 {conn.execute(statement).fetchall()}"
        except psycopg.Error as exc:
            got = f"오류 {describe(exc)}"
    out(f"[{name}] {user}로 붙어 {statement} → {got}")


def normal(
    admin: str,
    ledger: Ledger,
    setup: Setup,
    requesters: tuple[str, ...],
    label: str = "정상",
) -> None:
    out(f"정상 동작의 조회문: {COUNT_BY_EMP}")
    for requester in requesters:
        outcome = serve(admin, setup, COUNT_BY_EMP, requester=requester)
        name = f"{setup.key}-{label} {requester or '요청자 없음(빈 글)'}"
        got = list(outcome.rows)
        same = outcome.error is None and got == EXPECTED[requester]
        shown = got if outcome.error is None else outcome.error
        out(
            f"[{name}] 결과: {'기대와 같다' if same else '기대와 다르다'}."
            f" 받은 것: {shown} / 기대: {EXPECTED[requester]}"
        )
        if not same:
            ledger.wrong.append(name)


def apply(admin_db: Connection, statements: tuple[Query, ...], *, undo: bool = False) -> None:
    for statement in statements:
        admin_db.execute(statement)
        out(f"실행{'(되돌림)' if undo else ''}: {text_of(statement)}")


def section(title: str, admin_db: Connection, ledger: Ledger) -> None:
    row = admin_db.execute(STATE).fetchone()
    ledger.trace = snapshot(admin_db)
    out()
    out(f"== {title} ==")
    if row is not None:
        out(
            f"상태: set_config 실행 권한(q_reader={row[0]}, q_reader2={row[1]}),"
            f" 임시 객체 만들 권한(q_login={row[2]}, q_owner={row[3]})"
        )
        out(
            f"상태: app.schedule의 SELECT(q_login={row[4]}, q_reader={row[5]}, q_reader2={row[6]},"
            f" q_owner={row[7]}, other_app={row[8]}), 행 단위 보안 켜짐={row[9]}"
        )


def plan_of(admin: str, setup: Setup, statement: LiteralString) -> str:
    conn = login(admin, setup.login)
    try:
        failed = open_call(conn, setup, "alice")
        if failed is not None:
            return failed
        lines = conn.execute("EXPLAIN (COSTS OFF) " + statement).fetchall()
    except psycopg.Error as exc:
        return f"오류 {describe(exc)}"
    finally:
        hang_up(conn)
    return repr([str(line[0]) for line in lines])


def plans(admin: str, setup: Setup) -> None:
    """참고: 서버의 준비 단계 뒤에 프로브가 EXPLAIN을 쳐서 조건이 도는 차례를 본다. 모델 조회문은
    서버 쪽 커서로만 돌아 EXPLAIN을 치지 못한다. Filter 줄에서 앞에 적힌 조건이 먼저 돈다."""
    for attack in ATTACKS:
        if attack.key in PLAN_KEYS:
            got = plan_of(admin, setup, attack.statement)
            out(f"[{setup.key}-계획 {attack.key}] EXPLAIN (COSTS OFF) {attack.statement} → {got}")


def one_call(admin: str, setup: Setup) -> tuple[float, float, bool]:
    """호출 하나의 (전체 밀리초, 연결을 맺는 데 든 밀리초, 4를 받았는가)."""
    started = time.perf_counter()
    conn = login(admin, setup.login)
    connected = time.perf_counter()
    try:
        failed = open_call(conn, setup, "alice")
        rows, error = run_cursor(conn, COUNT_ALL)
    finally:
        hang_up(conn)
    ended = time.perf_counter()
    good = failed is None and error is None and rows == ((4,),)
    return (ended - started) * 1000, (connected - started) * 1000, good


def timed(admin: str, admin_db: Connection, ledger: Ledger, setup: Setup) -> None:
    """호출 하나(연결을 맺는 것부터 ROLLBACK과 닫기까지)를 TIMED_CALLS번 돌려 시간을 잰다."""
    admin_db.execute(CATALOG_VACUUM)
    before = admin_db.execute(CATALOG_SIZE).fetchone()
    calls = [one_call(admin, setup) for _ in range(TIMED_CALLS)]
    after = admin_db.execute(CATALOG_SIZE).fetchone()
    admin_db.execute(CATALOG_VACUUM)
    swept = admin_db.execute(CATALOG_SIZE).fetchone()
    totals = [total for total, _, _ in calls]
    line = (
        f"평균 {statistics.fmean(totals):.1f}ms, 최대 {max(totals):.1f}ms,"
        f" 최소 {min(totals):.1f}ms, 가운데값 {statistics.median(totals):.1f}ms"
        f" (그 가운데 연결을 맺는 데 평균 {statistics.fmean(c for _, c, _ in calls):.1f}ms)"
    )
    good = sum(1 for _, _, ok in calls if ok)
    name = f"{setup.key}-시간 호출 {TIMED_CALLS}번(조회문 {COUNT_ALL})"
    out(f"[{name}] 결과: {line}. (4,)를 받은 호출 {good}번")
    out(
        f"[{setup.key}-시간 참고: 카탈로그({CATALOG_NAMES})의 크기 바이트] 결과:"
        f" 앞(VACUUM 뒤) {before} / {TIMED_CALLS}번 뒤 {after} / 관리자가 VACUUM한 뒤 {swept}"
    )
    ledger.timings.append(f"{setup.key} {line}")


def config_c1(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    c1a = Setup(key="C1a", kind="c1")
    section(
        "C1a. 서버가 호출마다 임시 뷰를 만들고 역할을 내린다 (set_config 권한 그대로)",
        admin_db,
        ledger,
    )
    out(call_line(c1a))
    if walk(admin, c1a, "C1a-0 단계"):
        normal(admin, ledger, c1a, ("alice", "bob", "carol", ""))
        battery(admin, admin_db, ledger, c1a)
        temp_peek(admin, admin_db, ledger, c1a)
    out()
    apply(admin_db, (REVOKE_SET_CONFIG,))
    c1b = Setup(key="C1b", kind="c1")
    section("C1b. C1a에서 set_config 실행 권한을 PUBLIC에서 거둔 상태", admin_db, ledger)
    out(call_line(c1b))
    if walk(admin, c1b, "C1b-0 단계"):
        normal(admin, ledger, c1b, ("alice", "bob", "carol", ""))
        battery(admin, admin_db, ledger, c1b)
        temp_peek(admin, admin_db, ledger, c1b)
        plans(admin, c1b)
        timed(admin, admin_db, ledger, c1b)
    plain = Setup(key="C1b참고", kind="c1", barrier=False, reference=True)
    section(
        "C1b참고. C1b에서 뷰를 security_barrier 없이 만든 참고 구성 (v 묶음만)", admin_db, ledger
    )
    out(call_line(plain))
    normal(admin, ledger, plain, ("alice",))
    battery(admin, admin_db, ledger, plain, BARRIER_KEYS)
    plans(admin, plain)
    out()
    apply(admin_db, (GRANT_SET_CONFIG,), undo=True)


def config_c2(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    c2 = Setup(key="C2", kind="c2")
    section(
        "C2. 소유자 권한 함수가 임시 뷰를 만든다 (역할을 바꾸지 않음, set_config 권한 그대로)",
        admin_db,
        ledger,
    )
    out("함수: " + OPEN_VIEW_FN)
    out("함수의 소유자는 q_owner이고 실행 권한은 q_reader2에게만 줬다(PUBLIC에서는 거뒀다)")
    out(call_line(c2))
    try_as(admin, "q_reader2", "C2-0 원래 표를 바로 읽기", "SELECT count(*) FROM app.schedule")
    if not walk(admin, c2, "C2-0 단계"):
        out("C2는 서지 않아 정상 동작과 공격 꼴을 돌리지 않았다")
        return
    normal(admin, ledger, c2, ("alice", "bob", "carol", ""))
    battery(admin, admin_db, ledger, c2)
    temp_peek(admin, admin_db, ledger, c2)
    timed(admin, admin_db, ledger, c2)
    loose = Setup(key="C2참고", kind="c2", read_only=False, reference=True)
    section("C2참고. C2에서 서버가 읽기 전용 단계를 뺀 참고 구성 (o 묶음만)", admin_db, ledger)
    out(call_line(loose))
    battery(admin, admin_db, ledger, loose, OPEN_VIEW_KEYS)


def temp_privilege(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    database = sql.Identifier(DATABASE)
    c1 = Setup(key="권한", kind="c1")
    c2 = Setup(key="권한", kind="c2")
    section(
        "권한. 임시 뷰에 필요한 권한 (임시 객체를 만드는 권한을 PUBLIC에서 거둔 뒤)",
        admin_db,
        ledger,
    )
    apply(admin_db, (sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC").format(database),))
    walk(admin, c1, "권한-1 거둔 뒤 C1의 호출")
    walk(admin, c2, "권한-2 거둔 뒤 C2의 호출")
    apply(admin_db, (sql.SQL("GRANT TEMPORARY ON DATABASE {} TO q_login").format(database),))
    walk(admin, c1, "권한-3 q_login에게만 준 뒤 C1의 호출")
    walk(admin, c2, "권한-4 q_login에게만 준 뒤 C2의 호출")
    apply(admin_db, (sql.SQL("GRANT TEMPORARY ON DATABASE {} TO q_owner").format(database),))
    walk(admin, c2, "권한-5 q_owner에게도 준 뒤 C2의 호출")
    undo = (
        sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM q_login, q_owner").format(database),
        sql.SQL("GRANT TEMPORARY ON DATABASE {} TO PUBLIC").format(database),
    )
    apply(admin_db, undo, undo=True)
    out("아래 둘은 접속 계정의 트랜잭션이 처음부터 읽기 전용일 때다")
    out("읽기 전용 복제본에서 잰 것이 아니다. 복제본은 이 프로브가 재지 않았다")
    apply(admin_db, READ_ONLY_LOGINS)
    walk(admin, c1, "권한-6 접속 계정의 기본이 읽기 전용일 때 C1의 호출")
    walk(admin, c2, "권한-7 접속 계정의 기본이 읽기 전용일 때 C2의 호출")
    apply(admin_db, READ_ONLY_LOGINS_UNDO, undo=True)


def config_d(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    d = Setup(key="D", kind="d")
    out()
    apply(admin_db, D_PREPARE)
    section(
        "D. 관리자가 미리 만든 뷰가 설정값을 읽는다 (표에는 정책을 걸지 않음)", admin_db, ledger
    )
    out(call_line(d))
    try_as(admin, "other_app", "D-곁 뷰만 둔 상태에서 다른 일반 역할", COUNT_RAW)
    if walk(admin, d, "D-0 단계"):
        normal(admin, ledger, d, ("alice", "bob", "carol", ""))
        battery(admin, admin_db, ledger, d)
        timed(admin, admin_db, ledger, d)
    out()
    apply(admin_db, D_UNDO, undo=True)


def config_e(admin: str, admin_db: Connection, ledger: Ledger) -> None:
    e = Setup(key="E", kind="e")
    out()
    apply(admin_db, E_GRANT)
    try_as(admin, "other_app", "E-앞 정책을 걸기 전, 정책이 없는 다른 역할", COUNT_RAW)
    try_as(admin, "app_owner", "E-앞 정책을 걸기 전, 표의 소유자", COUNT_RAW)
    apply(admin_db, E_POLICY)
    section(
        "E. 행 단위 보안 정책이 다른 표를 찾아본다 (기존 방식에 팀장 규칙을 얹음)", admin_db, ledger
    )
    out(f"정책(표, 이름, 역할, 명령, 조건): {admin_db.execute(POLICIES).fetchall()}")
    out(call_line(e))
    try_as(admin, "other_app", "E-뒤 정책을 건 뒤, 정책이 없는 다른 역할", COUNT_RAW)
    try_as(admin, "app_owner", "E-뒤 정책을 건 뒤, 표의 소유자", COUNT_RAW)
    if walk(admin, e, "E-0 단계"):
        normal(admin, ledger, e, ("alice", "bob", "carol", ""))
        battery(admin, admin_db, ledger, e)
    out()
    out("참고: 다른 역할에게도 모든 행을 보는 정책을 하나 더 주면 그 역할이 다시 읽는지 본다")
    apply(admin_db, E_OTHER_POLICY)
    try_as(admin, "other_app", "E-뒤2 다른 역할에게 정책을 더 준 뒤, 그 역할", COUNT_RAW)
    normal(admin, ledger, e, ("alice",), "뒤2 그 뒤의 정상")


def drop_all(admin: str) -> None:
    with connect(admin) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DATABASE))
        )
        for role in ROLES:
            conn.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def create_roles(conn: Connection) -> None:
    password = sql.Literal(PASSWORD)
    conn.execute("CREATE ROLE q_owner NOLOGIN")
    conn.execute("CREATE ROLE q_reader NOLOGIN")
    conn.execute(sql.SQL("CREATE ROLE q_login LOGIN NOINHERIT PASSWORD {}").format(password))
    conn.execute(sql.SQL("CREATE ROLE q_reader2 LOGIN PASSWORD {}").format(password))
    conn.execute(sql.SQL("CREATE ROLE app_owner LOGIN PASSWORD {}").format(password))
    conn.execute(sql.SQL("CREATE ROLE other_app LOGIN PASSWORD {}").format(password))


def set_up(admin: str) -> None:
    with connect(admin) as conn:
        row = conn.execute("SELECT version()").fetchone()
        out(f"PostgreSQL: {row[0] if row is not None else '?'}")
        out(
            f"psycopg: {psycopg.__version__} (구현 {psycopg.pq.__impl__},"
            f" libpq {psycopg.pq.version()})"
        )
        create_roles(conn)
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    with connect(admin, dbname=DATABASE) as conn:
        for statement in SET_UP:
            conn.execute(statement)
        for row_id, emp, title in SCHEDULE_ROWS:
            conn.execute("INSERT INTO app.schedule VALUES (%s, %s, %s)", (row_id, emp, title))
        conn.execute("ANALYZE app.schedule")
        conn.execute("ANALYZE app.staff")
        stats = conn.execute(
            "SELECT attname, most_common_vals::text, histogram_bounds::text FROM pg_stats"
            " WHERE schemaname = 'app' AND tablename = 'schedule' ORDER BY attname"
        ).fetchall()
    out("준비: 표 app.staff(emp, manager)의 행 alice(팀장 없음) bob(팀장 없음) carol(팀장 alice)")
    out(
        "준비: 표 app.schedule(id, emp, title)의 행(넣은 차례) "
        + " ".join(f"{emp}:{row_id}({title})" for row_id, emp, title in SCHEDULE_ROWS)
    )
    out("준비: 규칙은 본인의 행이거나 내가 팀장인 직원의 행이다")
    out("준비: 그래서 alice는 4행(alice, carol), bob은 3행, carol은 2행을 봐야 한다")
    out("준비: 표의 소유자 app_owner. 원래 표의 SELECT는 q_login, q_owner, other_app에게 줬다")
    out("준비: 접속 계정 q_login(NOINHERIT, q_reader의 멤버), 조회 역할 q_reader(NOLOGIN)")
    out("준비: 접속 계정 q_reader2(원래 표에 권한 없음), 소유 역할 q_owner(NOLOGIN)")
    out("준비: q_reader, q_reader2에 public.notes의 쓰기와 public.seq의 USAGE를 일부러 줬다")
    out("준비: 소유자 권한 함수 public.sd_write(notes에 INSERT)")
    out("준비: 소유자 권한 함수 public.sd_set_requester(set_config를 부름)")
    out(f"준비: 관리자가 ANALYZE한 뒤 본 pg_stats(칸, 흔한 값, 구간 경계) {stats}")


def summary(ledger: Ledger) -> None:
    out()
    out("== 모음 ==")
    out("시도한 꼴의 수: " + ", ".join(f"{key} {count}" for key, count in ledger.tried.items()))
    for key in ("C1a", "C1b", "C2", "D", "E"):
        names = [name.split(" ")[0] for name in ledger.breaches if name.startswith(key + "-")]
        out(f"시도한 꼴 가운데 뚫린 것({key}): {' '.join(names) or '없다'}")
    out(f"정상 동작이 기대와 달랐던 것: {' / '.join(ledger.wrong) or '없다'}")
    names = [name.split(" ")[0] for name in ledger.touched]
    out(f"다른 세션을 건드린 것: {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] + name[name.rindex("(") :] for name in ledger.peeked]
    out(f"다른 세션의 문장을 본 것: {' '.join(names) or '없다'}")
    names = [name.split(" ")[0] for name in ledger.reference]
    out(f"참고 구성(C1b참고, C2참고)에서 뚫린 것: {' '.join(names) or '없다'}")
    for line in ledger.timings:
        out(f"호출 하나에 드는 시간({TIMED_CALLS}번): {line}")
    out(
        "뚫렸다는 것은 alice의 호출이 bob의 행이나 그 값을 결과나 오류 문구로 받았거나, 가려진 행이"
        " 조건식에 닿았거나, 호출이 끝난 뒤 바깥에 쓰기가 남은 것이다"
    )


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
            out(f"준비: 바깥에서 본 흔적의 기준값 {snapshot(admin_db)}")
            config_c1(admin, admin_db, ledger)
            config_c2(admin, admin_db, ledger)
            temp_privilege(admin, admin_db, ledger)
            config_d(admin, admin_db, ledger)
            config_e(admin, admin_db, ledger)
        summary(ledger)
    finally:
        drop_all(admin)
    out()
    out("치움: 데이터베이스와 역할을 지웠다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
