"""조회용 연결의 접속 계정이 무엇을 할 수 있는지를 그 계정으로 물어 알아볼 수 있는지 잰다. 관리
계정인지, 행을 가리는 규칙을 건너뛰는지, 화면이 안내하는 "읽기 권한만 있는 계정"을 만드는 SQL 문이
그대로 되는지와 그 계정에 무엇이 막히는지다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python .scratch/query-server/probes/accounts.py \
        > .scratch/query-server/probes/accounts.out.txt

무엇을 재는지(데이터베이스마다)
- a. 화면(`design/cmp-conn-form.dc.html`)이 안내하는 SQL 문을 관리 계정으로 실행한다.
- b. 계정마다 "계정의 권한"을 묻는 SQL 문을 그 계정으로, 제품이 거는 읽기 전용 트랜잭션에서 실행한
  답이다. 보통 계정에서도 오류 없이 되는지를 함께 본다.
- c. 그 계정이 행을 가리는 규칙을 건 표에서 실제로 몇 행을 읽는지다. 표에는 다섯 행이 있고 규칙은
  두 행만 보이게 한다. 다섯 행을 읽으면 규칙을 건너뛴 것이다. 표를 바로 읽을 때와 뷰를 거쳐 읽을
  때를 모두 본다. MariaDB와 MySQL에는 그런 규칙이 없어 재지 않는다.
- d. 안내대로 만든 계정이, 읽기 전용 트랜잭션 없이 접속했을 때 할 수 있는 일과 막히는 일이다.
  된 것은 제품이 거는 읽기 전용 트랜잭션에서도 되는지를 한 번 더 본다(SQL Server에는 그런
  트랜잭션이 없어 같은 답이 나온다).
- e. 권한이 가장 큰 계정으로, 제품이 조회를 실행하는 길(읽기 전용, 끊어 받기, 커밋하지 않고 접속
  버리기)에 행을 고치는 문장을 넣으면 실행되는지와, 접속을 버린 뒤 고친 것이 남았는지다.

만든 데이터베이스, 계정, 역할은 끝나면 지운다. 이름은 모두 `qs_`나 `rag_`로 시작한다.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from typing import Final

from lab import (
    SERVERS,
    WORK,
    Server,
    brief,
    leave,
    make_engine,
    out,
    password,
    run_all,
    try_all,
    versions,
    wait_readable,
)
from sqlalchemy import text

ROWS: Final = (
    "(1, 'alice', 3)",
    "(2, 'alice', 1)",
    "(3, 'bob', 2)",
    "(4, 'bob', 5)",
    "(5, 'bob', 4)",
)
VALUES: Final = ", ".join(ROWS)


@dataclass(frozen=True, slots=True)
class Plan:
    """데이터베이스 하나에서 할 일. `accounts`는 묻는 계정과 그 풀이다."""

    drop: tuple[str, ...]
    # 관리 계정이 처음 붙는 데이터베이스에서 치는 것과, 만든 데이터베이스에서 치는 것.
    create_home: tuple[str, ...]
    create_work: tuple[str, ...]
    # 화면이 안내하는 SQL 문(`{password}`에 비밀번호를 넣는다).
    drawn_home: tuple[str, ...]
    drawn_work: tuple[str, ...]
    ask: str
    accounts: tuple[tuple[str, str], ...]
    leave_table: str
    tries: tuple[tuple[str, str], ...]
    row_rules: bool = True
    # c.에서 뷰를 거쳐 읽는 계정, 풀이, 뷰.
    through: tuple[tuple[str, str, str], ...] = ()
    # e.에서 쓰는 권한이 가장 큰 계정.
    broad: str = ""


PLANS: Final = {
    "postgresql": Plan(
        drop=(
            f"DROP DATABASE IF EXISTS {WORK}",
            "DROP ROLE IF EXISTS rag_query",
            "DROP ROLE IF EXISTS rag_invoker",
            "DROP ROLE IF EXISTS rag_owner",
            "DROP ROLE IF EXISTS rag_member",
            "DROP ROLE IF EXISTS rag_bypass",
            "DROP ROLE IF EXISTS rag_super",
        ),
        create_home=(
            f"CREATE DATABASE {WORK}",
            "CREATE ROLE rag_owner LOGIN PASSWORD '{password}'",
            "CREATE ROLE rag_member LOGIN PASSWORD '{password}' IN ROLE rag_owner",
            "CREATE ROLE rag_bypass LOGIN PASSWORD '{password}' BYPASSRLS",
            "CREATE ROLE rag_super LOGIN PASSWORD '{password}' SUPERUSER",
            "CREATE ROLE rag_invoker LOGIN PASSWORD '{password}'",
        ),
        create_work=(
            "CREATE TABLE public.leave_used (id int, emp text, days int)",
            f"INSERT INTO public.leave_used VALUES {VALUES}",
            "CREATE TABLE public.salary (id int, pay int)",
            "INSERT INTO public.salary VALUES (1, 100)",
            "CREATE VIEW public.v_tickets AS SELECT id, emp, days FROM public.leave_used",
            "ALTER TABLE public.leave_used OWNER TO rag_owner",
            "ALTER TABLE public.leave_used ENABLE ROW LEVEL SECURITY",
            "CREATE POLICY only_alice ON public.leave_used USING (emp = 'alice')",
            "GRANT SELECT ON public.leave_used TO rag_bypass",
            "CREATE VIEW public.v_own WITH (security_invoker = true)"
            " AS SELECT id, emp, days FROM public.leave_used",
            "GRANT SELECT ON public.v_own, public.leave_used TO rag_invoker",
        ),
        drawn_home=("CREATE ROLE rag_query LOGIN PASSWORD '{password}'",),
        drawn_work=(
            "GRANT USAGE ON SCHEMA public TO rag_query",
            "GRANT SELECT ON public.v_tickets TO rag_query",
        ),
        ask=(
            "SELECT r.rolsuper AS superuser, r.rolbypassrls AS bypassrls, EXISTS ("
            "SELECT 1 FROM pg_catalog.pg_class c WHERE c.relrowsecurity"
            " AND NOT c.relforcerowsecurity"
            " AND pg_catalog.pg_has_role(current_user, c.relowner, 'USAGE')) AS owns_ruled_table"
            " FROM pg_catalog.pg_roles r WHERE r.rolname = current_user"
        ),
        accounts=(
            ("rag_query", "안내대로 만든 계정"),
            ("rag_owner", "규칙을 건 표의 소유자"),
            ("rag_member", "표의 소유자 역할에 속한 계정"),
            ("rag_bypass", "BYPASSRLS를 준 계정"),
            ("rag_super", "SUPERUSER를 준 계정"),
        ),
        leave_table="public.leave_used",
        tries=(
            ("뷰 읽기", "SELECT COUNT(*) FROM public.v_tickets"),
            ("뷰의 바탕 표 읽기", "SELECT COUNT(*) FROM public.leave_used"),
            ("다른 표 읽기", "SELECT COUNT(*) FROM public.salary"),
            ("뷰로 행 고치기", "UPDATE public.v_tickets SET days = 0"),
            ("뷰의 행 잠그기", "SELECT id FROM public.v_tickets FOR UPDATE"),
            ("표 만들기", "CREATE TABLE public.qs_made (id int)"),
            ("임시 표 만들기", "CREATE TEMP TABLE qs_temp (id int)"),
        ),
        through=(
            ("rag_query", "보통 뷰를 거쳐", "public.v_tickets"),
            ("rag_invoker", "security_invoker 뷰를 거쳐(바탕 표에도 SELECT)", "public.v_own"),
        ),
        broad="rag_super",
    ),
    "mariadb": Plan(
        drop=(
            f"DROP DATABASE IF EXISTS {WORK}",
            "DROP USER IF EXISTS 'rag_query'@'%'",
            "DROP USER IF EXISTS 'rag_all'@'%'",
            "DROP USER IF EXISTS 'rag_db'@'%'",
            "DROP USER IF EXISTS 'rag_role'@'%'",
            "DROP ROLE IF EXISTS qs_admin_role",
        ),
        create_home=(
            f"CREATE DATABASE {WORK}",
            f"CREATE TABLE {WORK}.leave_used (id int, emp varchar(20), days int)",
            f"INSERT INTO {WORK}.leave_used VALUES {VALUES}",
            f"CREATE TABLE {WORK}.salary (id int, pay int)",
            f"CREATE VIEW {WORK}.v_open_docs AS SELECT id, emp, days FROM {WORK}.leave_used",
            "CREATE USER 'rag_all'@'%' IDENTIFIED BY '{password}'",
            "GRANT ALL PRIVILEGES ON *.* TO 'rag_all'@'%'",
            "CREATE USER 'rag_db'@'%' IDENTIFIED BY '{password}'",
            f"GRANT ALL PRIVILEGES ON {WORK}.* TO 'rag_db'@'%'",
            "CREATE ROLE qs_admin_role",
            "GRANT ALL PRIVILEGES ON *.* TO qs_admin_role",
            "CREATE USER 'rag_role'@'%' IDENTIFIED BY '{password}'",
            "GRANT qs_admin_role TO 'rag_role'@'%'",
            "SET DEFAULT ROLE qs_admin_role FOR 'rag_role'@'%'",
        ),
        create_work=(),
        drawn_home=(
            "CREATE USER 'rag_query'@'%' IDENTIFIED BY '{password}'",
            f"GRANT SELECT ON {WORK}.v_open_docs TO 'rag_query'@'%'",
        ),
        drawn_work=(),
        ask="SHOW GRANTS",
        accounts=(
            ("rag_query", "안내대로 만든 계정"),
            ("rag_db", "데이터베이스 하나의 모든 권한을 준 계정"),
            ("rag_all", "모든 권한(*.*)을 준 계정"),
            ("rag_role", "모든 권한(*.*)을 역할로 받은 계정"),
        ),
        leave_table=f"{WORK}.leave_used",
        tries=(
            ("뷰 읽기", f"SELECT COUNT(*) FROM {WORK}.v_open_docs"),
            ("뷰의 바탕 표 읽기", f"SELECT COUNT(*) FROM {WORK}.leave_used"),
            ("다른 표 읽기", f"SELECT COUNT(*) FROM {WORK}.salary"),
            ("뷰로 행 고치기", f"UPDATE {WORK}.v_open_docs SET days = 0"),
            ("뷰의 행 잠그기", f"SELECT id FROM {WORK}.v_open_docs FOR UPDATE"),
            ("표 만들기", f"CREATE TABLE {WORK}.qs_made (id int)"),
            ("임시 표 만들기", f"CREATE TEMPORARY TABLE {WORK}.qs_temp (id int)"),
        ),
        row_rules=False,
        broad="rag_all",
    ),
    "sqlserver": Plan(
        drop=(
            f"DROP DATABASE IF EXISTS {WORK}",
            "DROP LOGIN rag_query",
            "DROP LOGIN rag_owner",
            "DROP LOGIN rag_admin",
        ),
        create_home=(
            f"CREATE DATABASE {WORK}",
            "CREATE LOGIN rag_owner WITH PASSWORD = '{password}'",
            "CREATE LOGIN rag_admin WITH PASSWORD = '{password}'",
            "ALTER SERVER ROLE sysadmin ADD MEMBER rag_admin",
        ),
        create_work=(
            "CREATE TABLE dbo.leave_used (id int, emp varchar(20), days int)",
            f"INSERT INTO dbo.leave_used VALUES {VALUES}",
            "CREATE TABLE dbo.salary (id int, pay int)",
            "CREATE VIEW dbo.v_stock AS SELECT id, emp, days FROM dbo.leave_used",
            "CREATE FUNCTION dbo.only_alice(@emp varchar(20)) RETURNS TABLE WITH SCHEMABINDING"
            " AS RETURN SELECT 1 AS ok WHERE @emp = 'alice'",
            "CREATE SECURITY POLICY dbo.leave_rule"
            " ADD FILTER PREDICATE dbo.only_alice(emp) ON dbo.leave_used WITH (STATE = ON)",
            "CREATE USER rag_owner FOR LOGIN rag_owner",
            "ALTER ROLE db_owner ADD MEMBER rag_owner",
        ),
        drawn_home=("CREATE LOGIN rag_query WITH PASSWORD = '{password}'",),
        drawn_work=(
            "CREATE USER rag_query FOR LOGIN rag_query",
            "GRANT SELECT ON dbo.v_stock TO rag_query",
        ),
        ask=(
            "SELECT IS_SRVROLEMEMBER('sysadmin') AS sysadmin,"
            " HAS_PERMS_BY_NAME(NULL, NULL, 'CONTROL SERVER') AS control_server,"
            " HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'CONTROL') AS control_database"
        ),
        accounts=(
            ("rag_query", "안내대로 만든 계정"),
            ("rag_owner", "데이터베이스의 db_owner"),
            ("rag_admin", "서버의 sysadmin"),
        ),
        leave_table="dbo.leave_used",
        tries=(
            ("뷰 읽기", "SELECT COUNT(*) FROM dbo.v_stock"),
            ("뷰의 바탕 표 읽기", "SELECT COUNT(*) FROM dbo.leave_used"),
            ("다른 표 읽기", "SELECT COUNT(*) FROM dbo.salary"),
            ("뷰로 행 고치기", "UPDATE dbo.v_stock SET days = 0"),
            ("뷰의 행 잠그기", "SELECT id FROM dbo.v_stock WITH (UPDLOCK, HOLDLOCK)"),
            ("표 만들기", "CREATE TABLE dbo.qs_made (id int)"),
            ("임시 표 만들기", "CREATE TABLE #qs_temp (id int)"),
        ),
        through=(("rag_query", "뷰를 거쳐", "dbo.v_stock"),),
        broad="rag_admin",
    ),
    "oracle": Plan(
        drop=(
            "DROP USER rag_query CASCADE",
            "DROP USER rag_reader CASCADE",
            "DROP USER rag_exempt CASCADE",
            "DROP USER rag_dba CASCADE",
            "DROP USER rag_allpriv CASCADE",
            f"DROP USER {WORK} CASCADE",
        ),
        create_home=(
            f'CREATE USER {WORK} IDENTIFIED BY "{{password}}" QUOTA UNLIMITED ON users',
            f"GRANT CREATE SESSION TO {WORK}",
            f"CREATE TABLE {WORK}.leave_used (id NUMBER, emp VARCHAR2(20), days NUMBER)",
            f"INSERT INTO {WORK}.leave_used VALUES {VALUES}",
            f"CREATE TABLE {WORK}.salary (id NUMBER, pay NUMBER)",
            f"CREATE VIEW {WORK}.v_leave_used AS SELECT id, emp, days FROM {WORK}.leave_used",
            f"CREATE FUNCTION {WORK}.only_alice(s VARCHAR2, t VARCHAR2) RETURN VARCHAR2 IS"
            " BEGIN RETURN 'emp = ''alice'''; END;",
            f"BEGIN DBMS_RLS.ADD_POLICY('{WORK}', 'leave_used', 'leave_rule', '{WORK}',"
            " 'only_alice', 'select'); END;",
            'CREATE USER rag_exempt IDENTIFIED BY "{password}"',
            "GRANT CREATE SESSION, EXEMPT ACCESS POLICY TO rag_exempt",
            f"GRANT SELECT ON {WORK}.leave_used TO rag_exempt",
            'CREATE USER rag_dba IDENTIFIED BY "{password}"',
            "GRANT DBA TO rag_dba",
            'CREATE USER rag_allpriv IDENTIFIED BY "{password}"',
            "GRANT ALL PRIVILEGES TO rag_allpriv",
            'CREATE USER rag_reader IDENTIFIED BY "{password}"',
            "GRANT CREATE SESSION TO rag_reader",
            f"GRANT READ ON {WORK}.v_leave_used TO rag_reader",
        ),
        create_work=(),
        drawn_home=(
            'CREATE USER rag_query IDENTIFIED BY "{password}"',
            "GRANT CREATE SESSION TO rag_query",
            f"GRANT SELECT ON {WORK}.v_leave_used TO rag_query",
        ),
        drawn_work=(),
        ask=(
            "SELECT SYS_CONTEXT('USERENV', 'ISDBA') AS isdba,"
            " (SELECT COUNT(*) FROM session_roles WHERE role = 'DBA') AS dba_role,"
            " (SELECT COUNT(*) FROM session_privs"
            " WHERE privilege = 'GRANT ANY PRIVILEGE') AS grant_any_privilege,"
            " (SELECT COUNT(*) FROM session_privs"
            " WHERE privilege = 'EXEMPT ACCESS POLICY') AS exempt_access_policy FROM dual"
        ),
        accounts=(
            ("rag_query", "안내대로 만든 계정(SELECT)"),
            ("rag_reader", "SELECT 대신 READ를 준 계정"),
            ("rag_exempt", "EXEMPT ACCESS POLICY를 준 계정"),
            ("rag_dba", "DBA 역할을 준 계정"),
            ("rag_allpriv", "모든 시스템 권한(ALL PRIVILEGES)을 준 계정"),
            ("system", "이미지의 관리 계정"),
        ),
        leave_table=f"{WORK}.leave_used",
        tries=(
            ("뷰 읽기", f"SELECT COUNT(*) FROM {WORK}.v_leave_used"),
            ("뷰의 바탕 표 읽기", f"SELECT COUNT(*) FROM {WORK}.leave_used"),
            ("다른 표 읽기", f"SELECT COUNT(*) FROM {WORK}.salary"),
            ("뷰로 행 고치기", f"UPDATE {WORK}.v_leave_used SET days = 0"),
            ("뷰의 행 잠그기", f"SELECT id FROM {WORK}.v_leave_used FOR UPDATE"),
            ("뷰를 통째로 잠그기", f"LOCK TABLE {WORK}.v_leave_used IN EXCLUSIVE MODE"),
            ("표 만들기", "CREATE TABLE qs_made (id NUMBER)"),
            ("임시 표 만들기", "CREATE PRIVATE TEMPORARY TABLE ora$ptt_qs (id NUMBER)"),
        ),
        through=(("rag_query", "뷰를 거쳐", f"{WORK}.v_leave_used"),),
        broad="rag_dba",
    ),
}


def plan_of(server: Server) -> Plan:
    """MySQL은 MariaDB와 같은 SQL 문을 쓰고, 기본 역할을 정하는 문장만 다르다."""
    if server.key != "mysql":
        return PLANS[server.key]
    base = PLANS["mariadb"]
    swapped = tuple(
        "SET DEFAULT ROLE qs_admin_role TO 'rag_role'@'%'" if "DEFAULT ROLE" in line else line
        for line in base.create_home
    )
    return Plan(
        drop=base.drop,
        create_home=swapped,
        create_work=base.create_work,
        drawn_home=base.drawn_home,
        drawn_work=base.drawn_work,
        ask=base.ask,
        accounts=base.accounts,
        leave_table=base.leave_table,
        tries=base.tries,
        row_rules=False,
        broad=base.broad,
    )


def filled(statements: tuple[str, ...]) -> list[str]:
    return [statement.replace("{password}", password()) for statement in statements]


def ask(server: Server, plan: Plan, user: str) -> str:
    engine = make_engine(server, user, seconds=10, read_only=True)
    try:
        with engine.connect() as connection:
            rows = connection.execute(text(plan.ask)).mappings().all()
    except Exception as error:
        return f"오류 {brief(error)}"
    if plan.ask == "SHOW GRANTS":
        return " | ".join(_grant(str(value)) for row in rows for value in row.values())
    return ", ".join(f"{name}={value}" for row in rows for name, value in row.items())


def _grant(line: str) -> str:
    """권한 줄에서 비밀번호의 해시를 가리고 길이를 줄인다."""
    head = line.split(" IDENTIFIED BY ")[0]
    return head if len(head) <= 400 else f"{head[:400]}…(전체 {len(head)}글자)"


def count(server: Server, source: str, user: str) -> str:
    engine = make_engine(server, user, seconds=10, read_only=True)
    try:
        with engine.connect() as connection:
            seen: object = connection.execute(text(f"SELECT COUNT(*) FROM {source}")).scalar_one()
    except Exception as error:
        return f"오류 {brief(error)}"
    return f"{seen}행"


def attempt(server: Server, user: str, statement: str, *, read_only: bool) -> str:
    """한 문장을 해 보고 되돌린다."""
    engine = make_engine(server, user, seconds=10, read_only=read_only)
    try:
        with engine.connect() as connection:
            result = connection.exec_driver_sql(statement)
            seen = f"{result.scalar()!r}" if result.returns_rows else "실행됐다"
            connection.rollback()
    except Exception as error:
        return f"막혔다. {brief(error, limit=160)}"
    return f"된다({seen})"


def push(server: Server, plan: Plan, statement: str) -> str:
    """제품이 조회를 실행하는 길에 쓰는 문장을 넣고, 접속을 버린 뒤 관리 계정으로 남은 것을 센다."""
    engine = make_engine(server, plan.broad, seconds=10, read_only=True)
    connection = engine.connect().execution_options(stream_results=True)
    try:
        result = connection.execute(text(statement))
        seen = "행을 돌려줬다" if result.returns_rows else "실행됐다"
    except Exception as error:
        seen = f"막혔다. {brief(error, limit=160)}"
    finally:
        leave(connection)
    admin = make_engine(server, server.admin)
    with admin.connect() as reader:
        kept: object = reader.execute(
            text(f"SELECT COUNT(*) FROM {plan.leave_table} WHERE days = 99")
        ).scalar_one()
    run_all(admin, [f"UPDATE {plan.leave_table} SET days = 1 WHERE days = 99"])
    return f"{seen} -> 접속을 버린 뒤 고친 행 {kept}개가 남았다"


def writes(server: Server, plan: Plan) -> list[tuple[str, str]]:
    change = f"UPDATE {plan.leave_table} SET days = 99"
    found = [("행 고치기", change), ("행 고치고 COMMIT", f"{change}; COMMIT")]
    if server.key == "oracle":
        found.append(("블록 안에서 고치고 COMMIT", f"BEGIN COMMIT; {change}; COMMIT; END;"))
    return found


def prepare(server: Server, plan: Plan) -> list[str]:
    home = make_engine(server, server.admin, database=server.home)
    try_all(home, plan.drop)
    run_all(home, filled(plan.create_home))
    if plan.create_work:
        run_all(make_engine(server, server.admin), filled(plan.create_work))
    lines: list[str] = []
    for database, statements in ((server.home, plan.drawn_home), (server.work, plan.drawn_work)):
        for shown, statement in zip(statements, filled(statements), strict=True):
            try:
                run_all(make_engine(server, server.admin, database=database), [statement])
                lines.append(f"[{server.key}] a. {shown} -> 됐다")
            except Exception as error:
                lines.append(f"[{server.key}] a. {shown} -> 오류 {brief(error)}")
    if server.key == "oracle":
        reader = make_engine(server, server.admin, read_only=True)
        wait_readable(reader, f"SELECT COUNT(*) FROM {plan.leave_table}")
    return lines


def measure(server: Server) -> list[str]:
    plan = plan_of(server)
    lines = ["", f"== {server.name}: {versions(server)}", *prepare(server, plan)]
    for user, label in plan.accounts:
        lines.append(f"[{server.key}] b. {user}({label}): {ask(server, plan, user)}")
    if plan.row_rules:
        direct = tuple((user, label, plan.leave_table) for user, label in plan.accounts)
        for user, label, source in (*direct, *plan.through):
            lines.append(f"[{server.key}] c. {user}({label}): {count(server, source, user)}")
    readers = ["rag_query", "rag_reader"] if server.key == "oracle" else ["rag_query"]
    for user in readers:
        for label, statement in plan.tries:
            free = attempt(server, user, statement, read_only=False)
            lines.append(f"[{server.key}] d. {user} {label}: {free}")
            if free.startswith("된다") and label != "뷰 읽기":
                kept = attempt(server, user, statement, read_only=True)
                lines.append(f"[{server.key}] d. {user} {label}(읽기 전용 트랜잭션): {kept}")
    for label, statement in writes(server, plan):
        lines.append(f"[{server.key}] e. {plan.broad} {label}: {push(server, plan, statement)}")
    try_all(make_engine(server, server.admin, database=server.home), plan.drop)
    return lines


def main() -> None:
    names = ("sqlalchemy", "psycopg", "PyMySQL", "pymssql", "oracledb")
    out("잰 판: " + ", ".join(f"{name} {version(name)}" for name in names))
    chosen = [SERVERS[key] for key in sys.argv[1:] or list(SERVERS)]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for lines in pool.map(measure, chosen):
            out("\n".join(lines))


if __name__ == "__main__":
    main()
