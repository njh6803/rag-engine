"""db-source 설계의 프로브 가운데 컨테이너 안에서 도는 쪽이다. 파이썬 드라이버를 진짜
데이터베이스에 붙여 SQL 원천이 기대는 동작을 잰다. 같은 폴더의 `run.py` 가 띄우고, 손으로 부르지
않는다.

    python probe.py measure --target <대상>

대상은 `postgresql`, `mariadb`, `sqlserver`, `sqlserver-odbc`, `oracle`, `odbc` 여섯이다. `odbc` 만
방언 없이 pyodbc 로 붙고 나머지는 SQLAlchemy 의 내장 방언으로 붙는다. `odbc` 는 Debian 의
PostgreSQL ODBC 드라이버로 `postgresql` 과 같은 서버에 붙어 "ODBC 자리" 의 길만 본다.
`sqlserver` 와 `sqlserver-odbc` 는 같은 서버에 pymssql 로 붙는 길과 FreeTDS 의 ODBC 드라이버
(Debian 의 `tdsodbc`)로 붙는 길이다. 어느 길이든 `Session` 하나 뒤에 두는 모양이 제품에서 지을
드라이버 포트의 축소판이다.

재는 것(출력의 머리글 차례)
1. 버전: 서버와 드라이버.
2. 받기: 10만 행을 한꺼번에 받을 때와 1,000행씩 끊어 받을 때의 메모리와 시간. 잴 때마다 새
   프로세스를 띄우고 `ru_maxrss`(그 프로세스가 가장 많이 쓴 메모리)가 늘어난 몫을 본다. 감싼 SQL 이
   본문을 뺀 칼럼만 고를 때와 ID 순으로 쪽을 나눠 받을 때의 시간도 함께 본다.
3. 제한: 오래 걸리는 문장이 제한 시간에 끝나는지, 끝난 뒤 그 연결을 다시 쓸 수 있는지, 다른 연결의
   제한이 섞이는지, 기다리는 동안 다른 스레드가 도는지, 제한보다 오래 끊어 받는 목록이 끊기는지,
   접속이 되지 않거나 답하지 않는 서버에서 접속 제한이 듣는지.
4. 감싸기와 5. 읽는 시간: 운영자가 적은 SELECT 를 `SELECT q.* FROM (...) q WHERE ...` 로 감쌀 때
   꼴마다 되는지, 한 건과 바뀐 1,000행을 읽는 데 얼마나 걸리는지.
6. 읽기 전용: 쓸 수 있는 계정이 읽기 전용 트랜잭션에서 쓰려 할 때, 읽기 권한 계정이 쓰려 할 때.
7. 값: 시각 칼럼이 어떤 파이썬 값으로 오는지, 그 값을 그대로 다시 넘겨 견주면 같은지, 옛 한글
   인코딩으로 저장된 글이 그대로 오는지.
8. 암호화 접속: MariaDB 와 SQL Server 에서 드라이버의 설정대로 연결이 암호화되는지. 서버의 인증서를
   확인하는 일은 재지 않는다.

기대와 견주지 않고 나온 대로 찍는다. 판정은 README 가 한다. 비밀번호는 환경 변수로만 받고 찍지
않는다. 드라이버마다 다른 오류를 그대로 보이려고 `Exception` 을 넓게 잡는다. 항목 하나가 오류로
멈춰도 그 오류를 찍고 다음 항목을 잰다.
"""

import argparse
import os
import resource
import socket
import statistics
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib.metadata import version
from typing import Final, Protocol

import oracledb
import pyodbc
from sqlalchemy import URL, Engine, create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.engine.default import DefaultDialect
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry, NullPool

ROWS: Final = 100_000
BATCH: Final = 1_000
KEY: Final = 54_321
CONNECT_LIMIT: Final = 3
STATEMENT_LIMIT: Final = 2
WAIT_SECONDS: Final = 4
# 제한보다 오래 끊어 받는 측정에서 묶음마다 쉬는 시간. 묶음이 100개라 합이 제한의 두 배를 넘는다.
SLOW_READER_PAUSE: Final = 0.045
# 접속이 이 시간 안에 돌아오지 않으면 "돌아오지 않았다" 로 적는다. 접속 제한의 세 배다.
HANG_WAIT: Final = 9.0

type Row = tuple[object, ...]
type Address = tuple[str, int]


@dataclass(frozen=True, slots=True)
class Limits:
    connect: int = 10
    statement: int | None = None
    read_only: bool = False


class Session(Protocol):
    """연결 하나. SQL 문 하나를 돌려 결과 행을 묶음으로 낸다."""

    def batches(
        self, sql: str, params: Mapping[str, object], *, stream: bool
    ) -> Iterator[list[Row]]: ...

    def execute(self, sql: str) -> None: ...

    def rollback(self) -> None: ...

    def close(self) -> None: ...


def _send(connection: Connection, sql: str) -> None:
    # 넘길 값이 없다고 알려야 드라이버가 SQL 속의 `%` 를 자리표로 읽지 않고 글자 그대로 보낸다.
    connection.exec_driver_sql(sql, execution_options={"no_parameters": True})


class AlchemySession:
    def __init__(self, engine: Engine) -> None:
        self._connection: Connection = engine.connect()

    def batches(
        self, sql: str, params: Mapping[str, object], *, stream: bool
    ) -> Iterator[list[Row]]:
        statement = text(sql)
        if stream:
            statement = statement.execution_options(yield_per=BATCH)
        result = self._connection.execute(statement, dict(params))
        if not stream:
            yield [tuple(row) for row in result.fetchall()]
            return
        # `yield_per` 는 서버 쪽 커서만 켠다. `text()` 의 결과에는 묶음 크기가 옮겨지지 않아
        # (SQLAlchemy 2.1.8 의 `engine/default.py` 2111~2113행) 크기를 여기서 다시 넘긴다.
        for part in result.partitions(BATCH):
            yield [tuple(row) for row in part]

    def unsized_batch(self, sql: str) -> int:
        """묶음 크기를 `yield_per` 로만 주고 `partitions()` 에 넘기지 않았을 때 첫 묶음의 행 수."""
        result = self._connection.execute(text(sql).execution_options(yield_per=BATCH))
        count = len(next(iter(result.partitions())))
        result.close()
        return count

    def execute(self, sql: str) -> None:
        _send(self._connection, sql)

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()


class OdbcSession:
    """방언 없이 pyodbc 로 붙는 길. `:이름` 자리표를 ODBC 의 `?` 로 바꾸는 일만 SQLAlchemy 에
    맡긴다."""

    def __init__(self, connection: pyodbc.Connection) -> None:
        self._connection = connection

    def batches(
        self, sql: str, params: Mapping[str, object], *, stream: bool
    ) -> Iterator[list[Row]]:
        compiled = text(sql).compile(dialect=DefaultDialect(paramstyle="qmark"))
        cursor = self._connection.cursor()
        cursor.execute(str(compiled), [params[name] for name in compiled.positiontup or ()])
        if not stream:
            yield [tuple(row) for row in cursor.fetchall()]
            return
        while part := cursor.fetchmany(BATCH):
            yield [tuple(row) for row in part]

    def execute(self, sql: str) -> None:
        self._connection.cursor().execute(sql)

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()


# ---- 접속


@dataclass(frozen=True, slots=True)
class Server:
    host: str
    port: int
    driver: str
    admin: str
    owner: str
    admin_database: str


SERVERS: Final = {
    "postgresql": Server("dbs-probe-pg", 5432, "postgresql+psycopg", "probe", "probe", "probe"),
    "mariadb": Server("dbs-probe-mariadb", 3306, "mariadb+pymysql", "root", "probe", "probe"),
    "sqlserver": Server("dbs-probe-mssql", 1433, "mssql+pymssql", "sa", "sa", "master"),
    "oracle": Server("dbs-probe-oracle", 1521, "oracle+oracledb", "system", "probe", ""),
}
READER: Final = "probe_ro"
FREETDS: Final = {"driver": "FreeTDS", "TDS_Version": "7.4", "ClientCharset": "UTF-8"}


def _password() -> str:
    return os.environ["PROBE_PASSWORD"]


def _url(name: str, user: str, address: Address | None = None, database: str = "probe") -> URL:
    server = SERVERS[name]
    host, port = address or (server.host, server.port)
    if name == "oracle":
        query = {"service_name": "FREEPDB1"}
        return URL.create(server.driver, user, _password(), host, port, query=query)
    return URL.create(server.driver, user, _password(), host, port, database)


def _engine(url: URL, connect_args: Mapping[str, object]) -> Engine:
    return create_engine(url, connect_args=dict(connect_args), poolclass=NullPool)


def _run_on_connect(engine: Engine, statements: Sequence[str]) -> None:
    def on_connect(dbapi_connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
        cursor = dbapi_connection.cursor()
        for statement in statements:
            cursor.execute(statement)
        cursor.close()

    event.listen(engine, "connect", on_connect)


def _open_postgresql(limits: Limits, user: str, address: Address | None) -> Session:
    options: list[str] = []
    if limits.statement is not None:
        options.append(f"-c statement_timeout={limits.statement * 1000}")
    if limits.read_only:
        options.append("-c default_transaction_read_only=on")
    arguments = {"connect_timeout": limits.connect, "options": " ".join(options)}
    return AlchemySession(_engine(_url("postgresql", user, address), arguments))


def _open_mariadb(limits: Limits, user: str, address: Address | None) -> Session:
    engine = _engine(
        _url("mariadb", user, address), {"connect_timeout": limits.connect, "charset": "utf8mb4"}
    )
    statements: list[str] = []
    if limits.statement is not None:
        statements.append(f"SET SESSION max_statement_time = {limits.statement}")
    if limits.read_only:
        statements.append("SET SESSION TRANSACTION READ ONLY")
    _run_on_connect(engine, statements)
    return AlchemySession(engine)


def _open_mariadb_read_timeout(limits: Limits, user: str, address: Address | None) -> Session:
    """`read_timeout` 까지 준 PyMySQL. 접속이 되지 않는 서버의 측정에서만 쓴다."""
    arguments = {"connect_timeout": limits.connect, "read_timeout": limits.connect}
    return AlchemySession(_engine(_url("mariadb", user, address), arguments))


def _open_sqlserver(limits: Limits, user: str, address: Address | None) -> Session:
    arguments: dict[str, object] = {"login_timeout": limits.connect, "charset": "UTF-8"}
    if limits.statement is not None:
        arguments["timeout"] = limits.statement
    return AlchemySession(_engine(_url("sqlserver", user, address), arguments))


def _open_sqlserver_odbc(limits: Limits, user: str, address: Address | None) -> Session:
    server = SERVERS["sqlserver"]
    host, port = address or (server.host, server.port)
    url = URL.create("mssql+pyodbc", user, _password(), host, port, "probe", query=FREETDS)
    engine = _engine(url, {"timeout": limits.connect})

    def on_connect(dbapi_connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
        if limits.statement is not None and isinstance(dbapi_connection, pyodbc.Connection):
            dbapi_connection.timeout = limits.statement

    event.listen(engine, "connect", on_connect)
    return AlchemySession(engine)


def _open_oracle(limits: Limits, user: str, address: Address | None) -> Session:
    engine = _engine(_url("oracle", user, address), {"tcp_connect_timeout": limits.connect})

    def on_connect(dbapi_connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
        if limits.statement is not None and isinstance(dbapi_connection, oracledb.Connection):
            dbapi_connection.call_timeout = limits.statement * 1000

    def on_begin(connection: Connection) -> None:
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")

    event.listen(engine, "connect", on_connect)
    if limits.read_only:
        event.listen(engine, "begin", on_begin)
    return AlchemySession(engine)


def _open_odbc(limits: Limits, user: str, address: Address | None) -> Session:
    connection = _odbc_connect(limits.connect, user, address, declare_fetch=True)
    if limits.statement is not None:
        _limit_by_sql(connection, limits.statement)
    if limits.read_only:
        connection.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        connection.commit()
    return OdbcSession(connection)


def _odbc_connect(
    limit: int, user: str, address: Address | None, *, declare_fetch: bool
) -> pyodbc.Connection:
    server = SERVERS["postgresql"]
    host, port = address or (server.host, server.port)
    parts = {
        "DRIVER": "{PostgreSQL Unicode}",
        "SERVER": host,
        "PORT": str(port),
        "DATABASE": "probe",
        "UID": user,
        "PWD": _password(),
    }
    if declare_fetch:
        parts |= {"UseDeclareFetch": "1", "Fetch": str(BATCH)}
    return pyodbc.connect(
        ";".join(f"{name}={value}" for name, value in parts.items()), timeout=limit
    )


def _limit_by_setting(connection: pyodbc.Connection, seconds: int) -> None:
    connection.timeout = seconds


def _limit_by_attribute(connection: pyodbc.Connection, seconds: int) -> None:
    connection.set_attr(0, seconds)  # 0 은 ODBC 의 SQL_ATTR_QUERY_TIMEOUT 이다


def _limit_by_sql(connection: pyodbc.Connection, seconds: int) -> None:
    connection.execute(f"SET statement_timeout = {seconds * 1000}")
    connection.commit()


# ODBC 로 붙었을 때 SQL 문의 제한을 거는 길. 어느 길이 되는지는 ODBC 드라이버마다 다르다.
ODBC_LIMITS: Final = {
    "pyodbc 의 `Connection.timeout`": _limit_by_setting,
    "ODBC 속성 SQL_ATTR_QUERY_TIMEOUT(`Connection.set_attr`)": _limit_by_attribute,
    "접속한 뒤 보내는 SQL 문(`SET statement_timeout`)": _limit_by_sql,
}


type Opener = Callable[[Limits, str, Address | None], Session]

OPENERS: Final[dict[str, Opener]] = {
    "postgresql": _open_postgresql,
    "mariadb": _open_mariadb,
    "mariadb-read-timeout": _open_mariadb_read_timeout,
    "sqlserver": _open_sqlserver,
    "sqlserver-odbc": _open_sqlserver_odbc,
    "oracle": _open_oracle,
    "odbc": _open_odbc,
}


@dataclass(frozen=True, slots=True)
class Target:
    """대상 하나. `slow_sql` 은 스스로 끝나지 않는 문장, `wait_sql` 은 `WAIT_SECONDS` 초 걸리는
    문장이다."""

    name: str
    drivers: tuple[str, ...]
    owner: str
    version_sql: str
    slow_sql: str
    wait_sql: str
    page_tail: str
    has_read_only: bool
    composed_id: str = "CONCAT(board_id, '-', id)"
    posts: str = "posts"


_CROSS_JOIN: Final = (
    "SELECT COUNT(*) FROM posts a, posts b, posts c WHERE a.board_id + b.board_id = c.board_id"
)
_POSTGRESQL_SLEEP: Final = f"SELECT pg_sleep({WAIT_SECONDS})"
_SQLSERVER_SLEEP: Final = f"WAITFOR DELAY '00:00:0{WAIT_SECONDS}'"
_SQLSERVER_PAGE: Final = "OFFSET 0 ROWS FETCH NEXT :size ROWS ONLY"
TARGETS: Final = {
    "postgresql": Target(
        "postgresql",
        ("sqlalchemy", "psycopg"),
        "probe",
        "SELECT version()",
        "SELECT pg_sleep(30)",
        _POSTGRESQL_SLEEP,
        "LIMIT :size",
        has_read_only=True,
    ),
    "mariadb": Target(
        "mariadb",
        ("sqlalchemy", "PyMySQL"),
        "probe",
        "SELECT VERSION()",
        _CROSS_JOIN,
        f"SELECT SLEEP({WAIT_SECONDS})",
        "LIMIT :size",
        has_read_only=True,
    ),
    "sqlserver": Target(
        "sqlserver",
        ("sqlalchemy", "pymssql"),
        "sa",
        "SELECT @@VERSION",
        _CROSS_JOIN,
        _SQLSERVER_SLEEP,
        _SQLSERVER_PAGE,
        has_read_only=False,
    ),
    "sqlserver-odbc": Target(
        "sqlserver-odbc",
        ("sqlalchemy", "pyodbc"),
        "sa",
        "SELECT @@VERSION",
        _CROSS_JOIN,
        _SQLSERVER_SLEEP,
        _SQLSERVER_PAGE,
        has_read_only=False,
    ),
    "oracle": Target(
        "oracle",
        ("sqlalchemy", "oracledb"),
        "probe",
        "SELECT banner_full FROM v$version",
        _CROSS_JOIN,
        f"BEGIN DBMS_SESSION.SLEEP({WAIT_SECONDS}); END;",
        "FETCH FIRST :size ROWS ONLY",
        has_read_only=True,
        composed_id="board_id || '-' || id",
        posts="probe.posts",
    ),
    "odbc": Target(
        "odbc",
        ("pyodbc",),
        "probe",
        "SELECT version()",
        "SELECT pg_sleep(30)",
        _POSTGRESQL_SLEEP,
        "LIMIT :size",
        has_read_only=True,
    ),
}

# 서버 안에서 10만 행을 짓는다. 본문은 300자쯤이고, Oracle 은 게시판이 흔히 쓰는 CLOB 에 둔다.
_BODY: Final = "한글 본문입니다. "
_LEGACY: Final = "똠방각하 한글"
SEEDS: Final[dict[str, tuple[str, ...]]] = {
    "postgresql": (
        "CREATE TABLE posts (id integer PRIMARY KEY, board_id integer NOT NULL,"
        " title varchar(200) NOT NULL, body text NOT NULL, updated_at timestamp NOT NULL)",
        f"INSERT INTO posts SELECT g, g % 50, '게시글 ' || g, repeat('{_BODY}', 30),"
        f" timestamp '2026-01-01' + g * interval '7 seconds' FROM generate_series(1, {ROWS}) g",
        "CREATE INDEX ix_posts_updated ON posts (updated_at)",
        "CREATE TABLE files (id integer PRIMARY KEY, post_id integer NOT NULL,"
        " path varchar(300) NOT NULL)",
        "INSERT INTO files SELECT g, g * 2, 'a/' || g || '.pdf'"
        f" FROM generate_series(1, {ROWS // 2}) g",
        "CREATE INDEX ix_files_post ON files (post_id)",
        "CREATE TABLE stamps (plain timestamp, zoned timestamptz)",
        "INSERT INTO stamps VALUES ('2026-12-01 09:10:11.123456', '2026-12-01 09:10:11.123456+09')",
        "ANALYZE posts",
        "ANALYZE files",
        f"GRANT SELECT ON posts, files TO {READER}",
    ),
    "mariadb": (
        "CREATE TABLE posts (id INT PRIMARY KEY, board_id INT NOT NULL,"
        " title VARCHAR(200) NOT NULL, body LONGTEXT NOT NULL, updated_at DATETIME NOT NULL)"
        " CHARACTER SET utf8mb4",
        f"INSERT INTO posts SELECT seq, seq % 50, CONCAT('게시글 ', seq), REPEAT('{_BODY}', 30),"
        f" TIMESTAMPADD(SECOND, seq * 7, '2026-01-01') FROM seq_1_to_{ROWS}",
        "CREATE INDEX ix_posts_updated ON posts (updated_at)",
        "CREATE TABLE files (id INT PRIMARY KEY, post_id INT NOT NULL, path VARCHAR(300) NOT NULL)",
        "INSERT INTO files SELECT seq, seq * 2, CONCAT('a/', seq, '.pdf')"
        f" FROM seq_1_to_{ROWS // 2}",
        "CREATE INDEX ix_files_post ON files (post_id)",
        "CREATE TABLE stamps (plain DATETIME, micro DATETIME(6), stamp TIMESTAMP(6))",
        "INSERT INTO stamps VALUES ('2026-12-01 09:10:11', '2026-12-01 09:10:11.123456',"
        " '2026-12-01 09:10:11.123456')",
        "CREATE TABLE legacy_text (body VARCHAR(100)) CHARACTER SET euckr",
        f"INSERT INTO legacy_text VALUES ('{_LEGACY}')",
        "ANALYZE TABLE posts, files",
    ),
    "sqlserver": (
        "CREATE TABLE posts (id INT PRIMARY KEY, board_id INT NOT NULL,"
        " title NVARCHAR(200) NOT NULL, body NVARCHAR(MAX) NOT NULL, updated_at DATETIME NOT NULL)",
        "INSERT INTO posts SELECT value, value % 50, CONCAT(N'게시글 ', value),"
        f" REPLICATE(CAST(N'{_BODY}' AS NVARCHAR(MAX)), 30),"
        f" DATEADD(SECOND, value * 7, '2026-01-01') FROM GENERATE_SERIES(1, {ROWS})",
        "CREATE INDEX ix_posts_updated ON posts (updated_at)",
        "CREATE TABLE files (id INT PRIMARY KEY, post_id INT NOT NULL,"
        " path NVARCHAR(300) NOT NULL)",
        "INSERT INTO files SELECT value, value * 2, CONCAT('a/', value, '.pdf')"
        f" FROM GENERATE_SERIES(1, {ROWS // 2})",
        "CREATE INDEX ix_files_post ON files (post_id)",
        "CREATE TABLE stamps (plain DATETIME, small DATETIME2(0), fine DATETIME2(7),"
        " zoned DATETIMEOFFSET)",
        "INSERT INTO stamps VALUES ('2026-12-01 09:10:11.337', '2026-12-01 09:10:11',"
        " '2026-12-01 09:10:11.1234567', '2026-12-01 09:10:11.123 +09:00')",
        "CREATE TABLE legacy_text (body VARCHAR(100) COLLATE Korean_Wansung_CI_AS)",
        f"INSERT INTO legacy_text VALUES (N'{_LEGACY}')",
    ),
    "oracle": (
        "CREATE TABLE posts (id NUMBER(10) PRIMARY KEY, board_id NUMBER(10) NOT NULL,"
        " title VARCHAR2(400) NOT NULL, body CLOB NOT NULL, updated_at DATE NOT NULL)",
        "INSERT INTO posts SELECT LEVEL, MOD(LEVEL, 50), '게시글 ' || LEVEL,"
        f" TO_CLOB(RPAD('{_BODY}', 480, '{_BODY}')),"
        f" DATE '2026-01-01' + LEVEL * 7 / 86400 FROM dual CONNECT BY LEVEL <= {ROWS}",
        "CREATE INDEX ix_posts_updated ON posts (updated_at)",
        "CREATE TABLE files (id NUMBER(10) PRIMARY KEY, post_id NUMBER(10) NOT NULL,"
        " path VARCHAR2(300) NOT NULL)",
        "INSERT INTO files SELECT LEVEL, LEVEL * 2, 'a/' || LEVEL || '.pdf'"
        f" FROM dual CONNECT BY LEVEL <= {ROWS // 2}",
        "CREATE INDEX ix_files_post ON files (post_id)",
        "CREATE TABLE stamps (plain DATE, micro TIMESTAMP(6), zoned TIMESTAMP(6) WITH TIME ZONE)",
        "INSERT INTO stamps VALUES (DATE '2026-12-01' + 33011 / 86400,"
        " TIMESTAMP '2026-12-01 09:10:11.123456',"
        " TIMESTAMP '2026-12-01 09:10:11.123456 +09:00')",
        "BEGIN DBMS_STATS.GATHER_SCHEMA_STATS(USER); END;",
        f"GRANT SELECT ON posts TO {READER}",
    ),
}
STAMP_COLUMNS: Final = {
    "postgresql": ("plain", "zoned"),
    "mariadb": ("plain", "micro", "stamp"),
    "sqlserver": ("plain", "small", "fine", "zoned"),
    "sqlserver-odbc": ("plain", "small", "fine", "zoned"),
    "oracle": ("plain", "micro", "zoned"),
    "odbc": ("plain", "zoned"),
}


def _say(line: str) -> None:
    print(line, flush=True)


def _first_line(error: BaseException) -> str:
    """오류의 첫 줄. SQLAlchemy 가 붙이는 `[SQL: ...]` 과 안내 줄은 뺀다."""
    shown = str(error).strip().splitlines()
    head = shown[0] if shown else ""
    return f"{type(error).__name__}: {head[:200]}"


def _open(target: Target, limits: Limits, *, reader: bool = False) -> Session:
    return OPENERS[target.name](limits, READER if reader else target.owner, None)


def _rows(session: Session, sql: str, params: Mapping[str, object] | None = None) -> list[Row]:
    return [row for part in session.batches(sql, params or {}, stream=False) for row in part]


# ---- 표 짓기


def _admin_statements(name: str) -> tuple[str, ...]:
    """읽기 권한 계정을 만드는 문장. 비밀번호는 run.py 가 지은 영문자와 숫자뿐이다."""
    password = _password()
    if name == "postgresql":
        return (f"CREATE ROLE {READER} LOGIN PASSWORD '{password}'",)
    if name == "mariadb":
        return (
            f"CREATE USER '{READER}'@'%' IDENTIFIED BY '{password}'",
            f"GRANT SELECT ON probe.* TO '{READER}'@'%'",
        )
    if name == "sqlserver":
        return (
            "CREATE DATABASE probe COLLATE Korean_Wansung_CI_AS",
            "USE probe",
            f"CREATE LOGIN {READER} WITH PASSWORD = '{password}'",
            f"CREATE USER {READER} FOR LOGIN {READER}",
            f"ALTER ROLE db_datareader ADD MEMBER {READER}",
        )
    return (
        f'CREATE USER {READER} IDENTIFIED BY "{password}"',
        f"GRANT CREATE SESSION TO {READER}",
    )


def _wait(name: str, limit_seconds: float) -> float:
    """서버가 관리 계정과 표를 지을 계정의 접속을 받을 때까지 기다리고 걸린 시간을 낸다. SQL Server
    는 두 계정이 같고 데이터베이스를 아직 짓기 전이라 관리 계정만 본다."""
    server = SERVERS[name]
    urls = [_url(name, server.admin, database=server.admin_database)]
    if server.owner != server.admin:
        urls.append(_url(name, server.owner))
    started = time.monotonic()
    while True:
        try:
            for url in urls:
                _engine(url, {}).connect().close()
        except Exception as error:
            if time.monotonic() - started > limit_seconds:
                raise RuntimeError(f"{name} 이 뜨지 않았다: {_first_line(error)}") from error
            time.sleep(1)
            continue
        return time.monotonic() - started


def _send_all(url: URL, statements: Sequence[str]) -> None:
    engine = _engine(url, {}).execution_options(isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        for statement in statements:
            _send(connection, statement)


def _seed(name: str) -> None:
    server = SERVERS[name]
    _send_all(_url(name, server.admin, database=server.admin_database), _admin_statements(name))
    _send_all(_url(name, server.owner), SEEDS[name])


# ---- 2. 받기

_LIST_SQL: Final = "SELECT id, title, body, updated_at FROM posts"
_RECEIVE_MODES: Final = {
    "buffered": "한꺼번에 받기",
    "stream": "1,000행씩 끊어 받기",
    "list": "감싸서 본문을 뺀 칼럼만 끊어 받기",
}


def _receive_child(target: Target, mode: str) -> None:
    """새 프로세스에서 한 번 받는다. 늘어난 메모리(MB), 행 수, 첫 묶음과 전체의 초를 찍는다."""
    if mode == "odbc-plain":
        connection = _odbc_connect(10, target.owner, None, declare_fetch=False)
        session = OdbcSession(connection)
    else:
        session = _open(target, Limits())
    sql = _LIST_SQL
    if mode == "list":
        sql = f"SELECT q.id, q.title, q.updated_at FROM (\n{_LIST_SQL}\n) q"
    _rows(session, "SELECT COUNT(*) FROM files")
    base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    started = time.perf_counter()
    first: float | None = None
    count = 0
    for part in session.batches(sql, {}, stream=mode != "buffered"):
        first = first if first is not None else time.perf_counter() - started
        count += len(part)
    total = time.perf_counter() - started
    grown = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - base) / 1024
    _say(f"행 {count}, 늘어난 메모리 {grown:.1f}MB, 첫 묶음 {first or 0:.2f}초, 전체 {total:.2f}초")
    session.close()


def _measure_receiving(target: Target) -> None:
    _say("## 2. 받기")
    modes = dict(_RECEIVE_MODES)
    if target.name == "odbc":
        modes["odbc-plain"] = "끊어 받되 드라이버의 끊어 받기 설정(UseDeclareFetch)은 없이"
    for mode, label in modes.items():
        command = [sys.executable, __file__, "receive-child", "--target", target.name]
        shown = subprocess.run(
            [*command, "--mode", mode], capture_output=True, text=True, check=False
        )
        _say(f"- {label}: {shown.stdout.strip() or shown.stderr.strip()[-300:]}")
    session = _open(target, Limits())
    if isinstance(session, AlchemySession):
        unsized = session.unsized_batch(_LIST_SQL)
        _say(f"- 묶음 크기를 `yield_per` 로만 줬을 때 첫 묶음의 행 수: {unsized}")
    sql = _wrap(_LIST_SQL, f"q.id > :after ORDER BY q.id {target.page_tail}")
    started = time.perf_counter()
    after, count, pages = 0, 0, 0
    while part := _rows(session, sql, {"after": after, "size": BATCH}):
        after = int(str(part[-1][0]))
        count += len(part)
        pages += 1
    elapsed = time.perf_counter() - started
    _say(f"- ID 순으로 쪽을 나눠 받기: 행 {count}, SQL 문 {pages + 1}번, 전체 {elapsed:.2f}초")
    session.close()


# ---- 3. 제한


def _close_quietly(session: Session) -> None:
    try:
        session.close()
    except Exception as error:
        _say(f"  (닫을 때 오류: {_first_line(error)})")


def _run_slow(session: Session, target: Target) -> str:
    started = time.perf_counter()
    try:
        _rows(session, target.slow_sql)
    except Exception as error:
        shown = _first_line(error)
    else:
        shown = "끊기지 않고 끝까지 돌았다"
    return f"{time.perf_counter() - started:.2f}초 뒤 {shown}"


def _measure_odbc_limits(target: Target) -> None:
    for label, limit in ODBC_LIMITS.items():
        connection = _odbc_connect(10, target.owner, None, declare_fetch=True)
        try:
            limit(connection, STATEMENT_LIMIT)
        except pyodbc.Error as error:
            shown = f"설정하지 못한다. {_first_line(error)}"
        else:
            shown = _run_slow(OdbcSession(connection), target)
        _say(f"- 제한 {STATEMENT_LIMIT}초를 {label} 로 걸기: {shown}")
        connection.close()


def _measure_limits(target: Target) -> None:
    _say("## 3. 제한")
    if target.name == "odbc":
        _measure_odbc_limits(target)
    session = _open(target, Limits(statement=STATEMENT_LIMIT))
    slow = _run_slow(session, target)
    _say(f"- 스스로 끝나지 않는 문장(제한 {STATEMENT_LIMIT}초): {slow}")
    try:
        session.rollback()
        reused = f"된다(files {_rows(session, 'SELECT COUNT(*) FROM files')[0][0]}행)"
    except Exception as error:
        reused = f"안 된다. {_first_line(error)}"
    _say(f"- 그 연결을 다시 쓰기: {reused}")
    _close_quietly(session)
    _measure_neighbour(target)
    _measure_slow_reader(target)
    _measure_connect(target)


def _measure_neighbour(target: Target) -> None:
    """느슨한 제한의 연결을 열어 둔 채 빠듯한 제한의 연결을 하나 더 열면 앞 연결의 제한이 바뀌는지,
    드라이버가 답을 기다리는 동안 다른 스레드가 도는지 본다."""
    loose = _open(target, Limits(statement=60))
    tight = _open(target, Limits(statement=STATEMENT_LIMIT))
    gaps: list[float] = []
    stop = threading.Event()

    def tick() -> None:
        last = time.perf_counter()
        while not stop.wait(0.01):
            now = time.perf_counter()
            gaps.append(now - last)
            last = now

    ticker = threading.Thread(target=tick, daemon=True)
    ticker.start()
    started = time.perf_counter()
    try:
        loose.execute(target.wait_sql)
    except Exception as error:
        shown = f"끊겼다. {_first_line(error)}"
    else:
        shown = "끊기지 않았다"
    elapsed = time.perf_counter() - started
    stop.set()
    ticker.join()
    _say(
        f"- 제한 60초인 연결에서 {WAIT_SECONDS}초 걸리는 문장"
        f"(제한 {STATEMENT_LIMIT}초인 연결을 나중에 하나 더 열어 둔 채): {elapsed:.2f}초 뒤 {shown}"
    )
    longest = max(gaps, default=elapsed) * 1000
    _say(f"- 그동안 다른 스레드가 멈춘 가장 긴 시간: {longest:.0f}밀리초")
    _close_quietly(loose)
    _close_quietly(tight)


def _measure_slow_reader(target: Target) -> None:
    session = _open(target, Limits(statement=STATEMENT_LIMIT))
    started = time.perf_counter()
    count = 0
    ended = "끝까지 받았다"
    try:
        for part in session.batches(_LIST_SQL, {}, stream=True):
            count += len(part)
            time.sleep(SLOW_READER_PAUSE)
    except Exception as error:
        ended = f"끊겼다. {_first_line(error)}"
    elapsed = time.perf_counter() - started
    label = f"제한({STATEMENT_LIMIT}초)보다 오래 끊어 받는 목록"
    _say(f"- {label}: {elapsed:.2f}초 동안 {count}행, {ended}")
    _close_quietly(session)


_KEPT: Final[list[socket.socket]] = []


def _mute_server() -> Address:
    """접속은 받고 한 글자도 답하지 않는 서버. 멈춘 데이터베이스를 흉내 낸다."""
    listener = socket.create_server(("127.0.0.1", 0))

    def accept() -> None:
        while True:
            _KEPT.append(listener.accept()[0])

    threading.Thread(target=accept, daemon=True).start()
    host, port = listener.getsockname()[:2]
    return str(host), int(port)


def _full_server() -> Address:
    """기다리는 줄이 가득 차 새 접속 요청을 버리는 서버. 꺼진 컴퓨터나 패킷을 버리는 방화벽을 흉내
    낸다."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(0)
    host, port = listener.getsockname()[:2]
    _KEPT.extend((listener, socket.create_connection((host, port))))
    return str(host), int(port)


def _plain_connect(address: Address) -> str:
    try:
        socket.create_connection(address, timeout=1).close()
    except TimeoutError:
        return "1초 안에 접속되지 않는다"
    return "접속된다(흉내가 되지 않았다)"


def _connect_child(target: Target, opener: str, address: Address) -> None:
    started = time.perf_counter()
    try:
        OPENERS[opener](Limits(connect=CONNECT_LIMIT), target.owner, address)
    except Exception as error:
        shown = _first_line(error)
    else:
        shown = "접속됐다"
    _say(f"{time.perf_counter() - started:.2f}초 뒤 {shown}")


def _measure_connect(target: Target) -> None:
    """접속마다 새 프로세스를 띄운다. 드라이버가 돌아오지 않아도 재는 쪽이 멈추지 않는다."""
    mute, full = _mute_server(), _full_server()
    _say(f"- (흉내 확인) 접속을 버리는 서버에 보통 소켓으로 붙기: {_plain_connect(full)}")
    openers = {target.name: "접속 제한만"}
    if target.name == "mariadb":
        openers["mariadb-read-timeout"] = "read_timeout 도 함께"
    running: list[tuple[str, subprocess.Popen[str]]] = []
    for server, (host, port) in (("접속을 버리는 서버", full), ("답하지 않는 서버", mute)):
        for opener, label in openers.items():
            command = [sys.executable, __file__, "connect-child", "--target", target.name]
            command += ["--opener", opener, "--host", host, "--port", str(port)]
            child = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )
            running.append((f"{server}에 접속({label}, 제한 {CONNECT_LIMIT}초)", child))
    deadline = time.monotonic() + HANG_WAIT
    for label, child in running:
        try:
            out, err = child.communicate(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            _say(f"- {label}: {HANG_WAIT:.0f}초 안에 돌아오지 않았다")
            continue
        _say(f"- {label}: {out.strip() or err.strip()[-300:]}")


# ---- 4, 5. 감싸기와 읽는 시간

_COMPOSED: Final = "칼럼 둘을 이은 ID"


def _wrap(sql: str, tail: str, columns: str = "q.*") -> str:
    r"""운영자의 SELECT 를 감싼다. 끝에 붙은 주석이 닫는 괄호를 삼키지 않게 줄을 바꾸고, 운영자의
    글에 든 콜론은 SQLAlchemy 가 자리표로 읽지 않게 `\:` 로 막는다."""
    escaped = sql.replace(":", r"\:")
    return f"SELECT {columns} FROM (\n{escaped}\n) q WHERE {tail}"


def _variants(target: Target) -> dict[str, str]:
    files = "LEFT JOIN files f ON f.post_id = p.id"
    return {
        "칼럼만 고른 SELECT": _LIST_SQL,
        "끝에 ORDER BY": f"{_LIST_SQL} ORDER BY updated_at DESC",
        "앞에 WITH": "WITH recent AS (SELECT id, title, updated_at FROM posts WHERE board_id < 40)"
        " SELECT id, title, updated_at FROM recent",
        "GROUP BY": "SELECT p.id, p.title, p.updated_at, COUNT(f.id) AS file_count"
        f" FROM posts p {files} GROUP BY p.id, p.title, p.updated_at",
        "UNION ALL": "SELECT id, title, updated_at FROM posts WHERE board_id < 25"
        " UNION ALL SELECT id, title, updated_at FROM posts WHERE board_id >= 25",
        "창 함수(ROW_NUMBER)": "SELECT id, title, updated_at,"
        " ROW_NUMBER() OVER (ORDER BY updated_at) AS rn FROM posts",
        _COMPOSED: f"SELECT {target.composed_id} AS id, title, updated_at FROM posts",
        "따옴표 속의 콜론과 퍼센트": f"{_LIST_SQL}"
        " WHERE title LIKE '%게시글%' AND title <> '(:중요) 10:30'",
        "이름이 같은 칼럼 둘": f"SELECT p.id, f.id, p.updated_at FROM posts p {files}",
        "끝에 세미콜론": f"{_LIST_SQL};",
        "끝에 줄 주석": f"{_LIST_SQL} -- 게시글",
    }


def _timed(
    session: Session, sql: str, params: Mapping[str, object], runs: int
) -> tuple[int, float]:
    counts: list[int] = []
    times: list[float] = []
    _rows(session, sql, params)
    for _ in range(runs):
        started = time.perf_counter()
        counts.append(len(_rows(session, sql, params)))
        times.append((time.perf_counter() - started) * 1000)
    return counts[0], statistics.median(times)


def _shown(session: Session, sql: str, params: Mapping[str, object]) -> str:
    try:
        count, spent = _timed(session, sql, params, 3)
    except Exception as error:
        session.rollback()
        return f"안 된다({_first_line(error)})"
    return f"{count}행 {spent:.1f}"


def _measure_reconnect(target: Target, sql: str) -> None:
    times: list[float] = []
    for _ in range(10):
        started = time.perf_counter()
        session = _open(target, Limits(statement=30))
        _rows(session, sql, {"key": KEY})
        session.close()
        times.append((time.perf_counter() - started) * 1000)
    _say(f"- 접속하고 한 건 읽고 닫기(열 번의 가운데 값): {statistics.median(times):.1f}")


def _measure_wrapping(target: Target) -> None:
    _say("## 4·5. 감싸기와 읽는 시간(세 번의 가운데 값, 밀리초)")
    direct = f"{_LIST_SQL} WHERE id = :key"
    _measure_reconnect(target, direct)
    session = _open(target, Limits(statement=30))
    _say(f"- (견줄 값) 한 건 읽기를 직접 적은 SQL: {_shown(session, direct, {'key': KEY})}")
    as_text = _shown(session, _wrap(_LIST_SQL, "q.id = :key"), {"key": str(KEY)})
    _say(f"- 감싼 한 건 읽기에서 정수 ID 를 글자로 넘기기: {as_text}")
    alias = _wrap("SELECT id, title AS 제목 FROM posts", "q.id = :key", "q.제목")
    _say(f"- 바깥에서 한글 별칭을 고르기: {_shown(session, alias, {'key': KEY})}")
    last = _rows(session, "SELECT MAX(updated_at) FROM posts")[0][0]
    if not isinstance(last, datetime):
        raise TypeError(f"updated_at 이 datetime 이 아니다: {type(last).__name__}")
    since = last - timedelta(seconds=7 * 999)
    for label, sql in _variants(target).items():
        key = f"{KEY % 50}-{KEY}" if label == _COMPOSED else KEY
        one = _shown(session, _wrap(sql, "q.id = :key"), {"key": key})
        changed_tail = "q.updated_at >= :since ORDER BY q.updated_at, q.id"
        changed = _shown(session, _wrap(sql, changed_tail), {"since": since})
        _say(f"- {label}: 한 건 {one}, 바뀐 1,000행 {changed}")
    session.close()


# ---- 6. 읽기 전용


def _try_write(session: Session, sql: str) -> str:
    try:
        session.execute(sql)
    except Exception as error:
        shown = f"막혔다. {_first_line(error)}"
    else:
        shown = "써졌다"
    try:
        session.rollback()
    except Exception as error:
        shown = f"{shown} (되돌릴 때 오류: {_first_line(error)})"
    return shown


def _measure_read_only(target: Target) -> None:
    _say("## 6. 읽기 전용")
    accounts = [("쓸 수 있는 계정, 설정 없음", Limits(), False)]
    if target.has_read_only:
        accounts.append(("쓸 수 있는 계정, 읽기 전용 트랜잭션", Limits(read_only=True), False))
    else:
        _say("- 이 DBMS 에는 읽기 전용 트랜잭션 설정이 없다")
    accounts.append(("읽기 권한 계정, 설정 없음", Limits(), True))
    for number, (label, limits, reader) in enumerate(accounts):
        update = f"UPDATE {target.posts} SET title = title WHERE id = 1"
        create = f"CREATE TABLE made_{target.name.replace('-', '_')}_{number} (id INTEGER)"
        for what, sql in (("행 고치기", update), ("표 만들기", create)):
            session = _open(target, limits, reader=reader)
            _say(f"- {label}, {what}: {_try_write(session, sql)}")
            _close_quietly(session)


# ---- 7. 값


def _measure_values(target: Target) -> None:
    _say("## 7. 값")
    session = _open(target, Limits())
    for column in STAMP_COLUMNS[target.name]:
        value = _rows(session, f"SELECT {column} FROM stamps")[0][0]
        same = "SELECT COUNT(*) FROM stamps WHERE {} {} :value"
        try:
            equal = _rows(session, same.format(column, "="), {"value": value})[0][0]
            later = _rows(session, same.format(column, ">="), {"value": value})[0][0]
            shown = f"다시 넘겨 같은 값으로 견주면 {equal}행, 그 값 이후로 견주면 {later}행"
        except Exception as error:
            session.rollback()
            shown = f"다시 넘기지 못했다. {_first_line(error)}"
        _say(f"- {column}: {type(value).__name__} {value!r}. {shown}")
    if target.name in ("mariadb", "sqlserver", "sqlserver-odbc"):
        body = _rows(session, "SELECT body FROM legacy_text")[0][0]
        _say(f"- 옛 한글 인코딩으로 저장된 글: {body!r}, 넣은 글과 같은가 {body == _LEGACY}")
    session.close()


# ---- 8. 암호화 접속

_SQLSERVER_TLS_SQL: Final = (
    "SELECT encrypt_option FROM sys.dm_exec_connections WHERE session_id = @@SPID"
)


def _tls_ways(name: str) -> tuple[str, dict[str, Engine]]:
    """연결이 암호화됐는지 서버에 묻는 문장과, 붙는 길마다의 엔진."""
    if name == "mariadb":
        url = _url(name, "probe")
        unchecked = {"ssl": {"check_hostname": False, "verify_mode": "none"}}
        return "SHOW SESSION STATUS LIKE 'Ssl_cipher'", {
            "설정 없음": _engine(url, {}),
            "`ssl`(인증서는 확인하지 않음)": _engine(url, unchecked),
        }
    if name == "sqlserver":
        url = _url(name, "sa")
        return _SQLSERVER_TLS_SQL, {
            "설정 없음": _engine(url, {}),
            "`encryption=require`": _engine(url, {"encryption": "require"}),
        }
    server = SERVERS["sqlserver"]
    url = URL.create("mssql+pyodbc", "sa", _password(), server.host, server.port, "probe")
    plain = url.update_query_dict(FREETDS)
    return _SQLSERVER_TLS_SQL, {
        "설정 없음": _engine(plain, {}),
        "`Encryption=require`": _engine(plain.update_query_dict({"Encryption": "require"}), {}),
    }


def _measure_tls(target: Target) -> None:
    if target.name not in ("mariadb", "sqlserver", "sqlserver-odbc"):
        return
    _say("## 8. 암호화 접속")
    sql, ways = _tls_ways(target.name)
    for label, engine in ways.items():
        try:
            session = AlchemySession(engine)
            shown = repr(_rows(session, sql)[0])
            session.close()
        except Exception as error:
            shown = f"붙지 못했다. {_first_line(error)}"
        _say(f"- {label}: {shown}")


def _measure(name: str) -> None:
    target = TARGETS[name]
    if name in SERVERS:
        waited = _wait(name, 600)
        started = time.monotonic()
        _seed(name)
        _say(f"(접속을 받기까지 {waited:.0f}초, 표를 짓는 데 {time.monotonic() - started:.0f}초)")
    started = time.monotonic()
    session = _open(target, Limits())
    shown = str(_rows(session, target.version_sql)[0][0]).splitlines()[0]
    session.close()
    _say("## 1. 버전")
    _say(f"- 서버: {shown}")
    _say(f"- 드라이버: {', '.join(f'{package} {version(package)}' for package in target.drivers)}")
    for step in (
        _measure_receiving,
        _measure_limits,
        _measure_wrapping,
        _measure_read_only,
        _measure_values,
        _measure_tls,
    ):
        try:
            step(target)
        except Exception as error:
            _say(f"- 이 항목이 오류로 멈췄다: {_first_line(error)}")
    _say(f"(잰 시간 {time.monotonic() - started:.0f}초)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("measure", "receive-child", "connect-child"))
    parser.add_argument("--target", choices=tuple(TARGETS), required=True)
    parser.add_argument("--mode", default="stream")
    parser.add_argument("--opener", default="")
    parser.add_argument("--host", default="")
    parser.add_argument("--port", type=int, default=0)
    arguments = parser.parse_args()
    target = TARGETS[arguments.target]
    if arguments.command == "measure":
        _measure(arguments.target)
    elif arguments.command == "receive-child":
        _receive_child(target, arguments.mode)
    else:
        _connect_child(target, arguments.opener, (arguments.host, arguments.port))


if __name__ == "__main__":
    main()
