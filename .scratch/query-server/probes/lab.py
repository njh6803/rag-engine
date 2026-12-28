"""조회용 연결이 붙는 데이터베이스 다섯(PostgreSQL, MariaDB, MySQL, SQL Server, Oracle)의 주소와
준비다. 명세의 프로브(`row_limit.py`, `network_cut.py`, `network_cut_between.py`,
`limits_that_miss.py`, `accounts.py`, `query_values.py`, `error_texts.py`,
`sqlserver_limit.py`)가 함께 불러 쓰고, 혼자서는 돌지 않는다.
컨테이너를 띄우는 명령은 같은 폴더의 README.md에 있다.

제한을 거는 방법은 db-source 명세가 정한 것을 그대로 쓴다. SQL 문의 제한은 PostgreSQL이
`statement_timeout`, MariaDB가 `max_statement_time`, MySQL이 `max_execution_time`, SQL Server가
pymssql의 `timeout`, Oracle이 `call_timeout`이다. PyMySQL에는 `read_timeout`(SQL 문의 제한 + 30초)도
준다. 읽기 전용은 PostgreSQL이 `default_transaction_read_only`, MariaDB와 MySQL이
`SET SESSION TRANSACTION READ ONLY`, Oracle이 `SET TRANSACTION READ ONLY`이고 SQL Server에는 없다.

환경 변수 `QS_LAB_PASSWORD`는 다섯 컨테이너의 관리 계정과 프로브가 만드는 계정이 함께 쓰는, 버릴
비밀번호다. 출력에는 찍지 않는다.
"""

import os
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol, runtime_checkable

from sqlalchemy import URL, Connection, Engine, create_engine, event, text
from sqlalchemy.engine.interfaces import CoreExecuteOptionsParameter, DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry, NullPool

PASSWORD_ENV: Final = "QS_LAB_PASSWORD"
WORK: Final = "qs_probe"
# PyMySQL의 `read_timeout`이 SQL 문의 제한보다 길어야 하는 만큼(db-source 명세의 값).
READ_MARGIN: Final = 30
# 지울 것이 아직 쓰이는 중이라는 오류와, 지울 것이 없다는 오류.
BUSY: Final = ("ORA-01940", "being accessed by other users", "currently in use")
# `%`가 든 문장을 드라이버가 자리표로 읽지 않게 값 없이 넘기고, 문장마다 바로 커밋한다.
OPTIONS: Final[CoreExecuteOptionsParameter] = {
    "isolation_level": "AUTOCOMMIT",
    "no_parameters": True,
}
ABSENT: Final = ("ORA-01918", "does not exist")


@runtime_checkable
class HasCallTimeout(Protocol):
    """oracledb의 접속. 한 번 오가는 데 걸리는 시간의 상한(밀리초)을 속성으로 받는다."""

    call_timeout: int


@dataclass(frozen=True, slots=True)
class Server:
    """데이터베이스 하나. `home`은 관리 계정이 처음 붙는 데이터베이스다(Oracle은 서비스 이름)."""

    key: str
    name: str
    driver: str
    port: int
    admin: str
    home: str
    work: str


SERVERS: Final = {
    server.key: server
    for server in (
        Server(
            "postgresql", "PostgreSQL", "postgresql+psycopg", 55418, "postgres", "postgres", WORK
        ),
        Server("mariadb", "MariaDB", "mysql+pymysql", 55406, "root", "mysql", WORK),
        Server("mysql", "MySQL", "mysql+pymysql", 55407, "root", "mysql", WORK),
        Server("sqlserver", "SQL Server", "mssql+pymssql", 55433, "sa", "master", WORK),
        Server("oracle", "Oracle", "oracle+oracledb", 55421, "system", "FREEPDB1", "FREEPDB1"),
    )
}
VERSION_SQL: Final = {
    "postgresql": "SELECT version()",
    "mariadb": "SELECT VERSION()",
    "mysql": "SELECT VERSION()",
    "sqlserver": "SELECT CAST(SERVERPROPERTY('ProductVersion') AS VARCHAR(40))",
    "oracle": "SELECT banner_full FROM v$version",
}


def out(line: str = "") -> None:
    print(line, flush=True)


def password() -> str:
    value = os.environ.get(PASSWORD_ENV)
    if not value:
        print(f"{PASSWORD_ENV}가 없다", file=sys.stderr)
        raise SystemExit(2)
    return value


def make_url(server: Server, user: str, database: str) -> URL:
    host = "127.0.0.1"
    if server.key == "oracle":
        query = {"service_name": database}
        return URL.create(server.driver, user, password(), host, server.port, query=query)
    return URL.create(server.driver, user, password(), host, server.port, database)


def _connect_args(server: Server, seconds: int | None, *, read_only: bool) -> dict[str, object]:
    if server.key == "postgresql":
        options = ["-c default_transaction_read_only=on"] if read_only else []
        if seconds is not None:
            options.append(f"-c statement_timeout={seconds * 1000}")
        return {"connect_timeout": 10, "options": " ".join(options)}
    if server.key in ("mariadb", "mysql"):
        arguments: dict[str, object] = {"connect_timeout": 10, "charset": "utf8mb4"}
        if seconds is not None:
            arguments["read_timeout"] = seconds + READ_MARGIN
        return arguments
    if server.key == "sqlserver":
        limited: dict[str, object] = {"login_timeout": 10, "charset": "UTF-8"}
        if seconds is not None:
            limited["timeout"] = seconds
        return limited
    return {"tcp_connect_timeout": 10}


def _session_sql(server: Server, seconds: int | None, *, read_only: bool) -> list[str]:
    statements: list[str] = []
    if server.key == "mariadb" and seconds is not None:
        statements.append(f"SET SESSION max_statement_time = {seconds}")
    if server.key == "mysql" and seconds is not None:
        statements.append(f"SET SESSION max_execution_time = {seconds * 1000}")
    if server.key in ("mariadb", "mysql") and read_only:
        statements.append("SET SESSION TRANSACTION READ ONLY")
    return statements


def make_engine(
    server: Server,
    user: str,
    *,
    database: str | None = None,
    seconds: int | None = None,
    read_only: bool = False,
    arraysize: int | None = None,
    extra: Mapping[str, object] | None = None,
) -> Engine:
    """`arraysize`는 oracledb가 한 번 오갈 때 받는 행 수다. 다른 데이터베이스에서는 쓰지 않는다.
    `extra`는 드라이버에 더 넘기는 접속 인자다."""
    url = make_url(server, user, database or server.work)
    arguments = {**_connect_args(server, seconds, read_only=read_only), **(extra or {})}
    if server.key == "oracle" and arraysize is not None:
        engine = create_engine(url, connect_args=arguments, poolclass=NullPool, arraysize=arraysize)
    else:
        engine = create_engine(url, connect_args=arguments, poolclass=NullPool)
    statements = _session_sql(server, seconds, read_only=read_only)

    def on_connect(connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
        if server.key == "oracle" and seconds is not None:
            if not isinstance(connection, HasCallTimeout):
                raise TypeError("call_timeout이 없는 접속이다")
            connection.call_timeout = seconds * 1000
        cursor = connection.cursor()
        for statement in statements:
            cursor.execute(statement)
        cursor.close()

    def on_begin(connection: Connection) -> None:
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")

    event.listen(engine, "connect", on_connect)
    if server.key == "oracle" and read_only:
        event.listen(engine, "begin", on_begin)
    return engine


def run_all(engine: Engine, statements: Sequence[str]) -> None:
    """문장마다 자동 커밋으로 실행한다. 데이터베이스를 만드는 문장은 트랜잭션 안에서 안 된다."""
    with engine.connect().execution_options(**OPTIONS) as connection:
        for statement in statements:
            connection.exec_driver_sql(statement)


def try_all(engine: Engine, statements: Sequence[str]) -> None:
    """만든 것을 지운다. 버린 접속이 서버에서 사라지기를 기다리느라, 쓰는 중이라는 오류면 다시 한다.
    끝내 실패해도 다음 문장으로 넘어간다."""
    with engine.connect().execution_options(**OPTIONS) as connection:
        for statement in statements:
            _drop(connection, statement)


def _drop(connection: Connection, statement: str) -> None:
    for _ in range(20):
        try:
            connection.exec_driver_sql(statement)
            return
        except Exception as error:
            message = brief(error)
        if not any(word in message for word in BUSY):
            if not any(word in message for word in ABSENT):
                print(f"(정리) {message}", file=sys.stderr)
            return
        time.sleep(0.5)


def wait_readable(engine: Engine, statement: str) -> None:
    """Oracle은 표를 만든 직후 몇 초 동안 읽기 전용 트랜잭션에서 그 표를 읽지 못한다(ORA-01466).
    `engine`은 읽기 전용으로 지은 것을 준다. 다른 데이터베이스에서는 부르지 않는다."""
    for _ in range(40):
        try:
            with engine.connect() as connection:
                connection.execute(text(statement)).all()
        except Exception as error:
            if "ORA-01466" not in str(error):
                raise
            time.sleep(1)
        else:
            return
    raise TimeoutError("40초가 지나도 ORA-01466이다")


def leave(connection: Connection) -> None:
    """받다 만 결과를 두고 그만둔다(db-source 명세가 정한 방법)."""
    connection.invalidate()
    connection.close()


def brief(error: BaseException, *, limit: int = 220) -> str:
    """드라이버가 낸 오류를 한 줄로. SQLAlchemy가 감싼 것은 속의 오류를 쓴다."""
    inner: object = getattr(error, "orig", None)
    source = inner if isinstance(inner, BaseException) else error
    message = " ".join(str(source).split())
    return f"{type(source).__module__}.{type(source).__name__}: {message[:limit]}"


def versions(server: Server) -> str:
    engine = make_engine(server, server.admin, database=server.home)
    with engine.connect() as connection:
        value: object = connection.execute(text(VERSION_SQL[server.key])).scalar_one()
    return " ".join(str(value).split())[:120]
