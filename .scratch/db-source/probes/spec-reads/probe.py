"""db-source 명세의 프로브 가운데 컨테이너 안에서 도는 쪽이다. 명세가 정해야 할 것 가운데 진짜
데이터베이스에 붙여야 알 수 있는 것을 잰다. 같은 폴더의 `run.py` 가 띄우고, 손으로 부르지 않는다.

    python probe.py measure --target <대상> [--part main|tls]

대상은 여덟이다. `postgresql`, `mariadb`, `mysql`, `sqlserver`, `oracle` 은 SQLAlchemy 의 내장
방언으로 붙는다. `odbc` 는 방언 없이 pyodbc 로 PostgreSQL 의 ODBC 드라이버에 바로 붙고
(`postgresql` 과 같은 서버다), `odbc-folder` 는 그 드라이버 파일을 폴더 하나에 넣어 등록한 것으로
붙는다. `sockets` 는 데이터베이스 없이 소켓으로 흉내 낸 서버에 pymssql 로 붙는다. 제품은 운영자가
적은 SELECT 를 SQLAlchemy 의 `text()` 로 실행하므로 여기서도 그렇게 한다. 설계 때의 프로브
(`../sql-drivers/probe.py`)에서 소켓으로 서버를 흉내 내는 함수 둘과 ODBC 길의 자리표 바꾸기를
옮겨 왔다.

재는 것(출력의 머리글)
- A. 실행 결과의 칼럼 이름과 형, 값. 형이 여러 가지인 표본 표를 읽어 `CursorResult.keys()`,
  DB-API 의 `cursor.description`, 첫 행의 값마다 파이썬 형과 `repr`, NULL 과 빈 글, 별칭의 모양,
  세션의 시간대를 바꿨을 때의 시각 값을 찍는다.
- B. A 가 낸 칼럼 이름을 인용해 `SELECT q.<이름> FROM (<운영자의 SELECT>) q` 로 고를 수 있는지.
- C. 문서의 키(글자)를 값으로 되돌려 한 건을 읽을 때, 글자로 넘기는 방법과 처음 받은 파이썬 값
  그대로 넘기는 방법. ID 칼럼의 형마다 10만 행에서 한 건을 읽는 시간을 본다.
- D. ID 칼럼이 둘인 표. 한 건 읽기, 키 여럿을 한 SQL 문으로 묻기, 쪽을 나눠 받는 조건의 꼴,
  행 수를 자르는 문법, 쪽의 경계에 걸린 겹친 ID.
- E. 문장 여럿을 한 번에 보냈을 때 드라이버와 프로토콜이 막는지.
- F. pymssql 의 접속 제한(`login_timeout`)이 접속마다 따로 걸리는지(`sockets`), SQL 문의 제한
  (`timeout`)이 접속마다 따로 걸리는지(`sqlserver`).
- G. 암호화만 하고 서버의 인증서는 확인하지 않는 설정으로 붙는지와 실제로 암호화됐는지.
  PostgreSQL 은 run.py 가 자체 서명 인증서를 만들어 TLS 를 켠 뒤 `--part tls` 로 한 번 더 부른다.
- H. ODBC 드라이버 파일을 폴더 하나에 넣고 그 폴더의 `odbcinst.ini` 로 등록했을 때
  (`ODBCSYSINI`) 그 이름으로 붙는지, 파일 경로를 바로 적어도 붙는지, 접속 문자열에 같은 이름을 두 번
  적으면 어느 값이 쓰이는지. 폴더를 채우는 일은 `fill-drivers` 명령이 한다. `--part load` 는 붙는
  것까지만 본다.
- I. MySQL 과 MariaDB 를 가르는 것. 버전 글자, SQL 문의 제한을 거는 설정의 이름과 걸리는 범위,
  읽기 전용 트랜잭션, MySQL 의 기본 인증 방식으로 붙는 데 필요한 것.
- J. 운영자의 SELECT 에 드라이버가 자리표로 읽을 만한 글자(`%`, `:`, `?`, PostgreSQL 의 `::`)가
  있을 때, 그 SELECT 를 고치지 않고 값을 함께 넘길 수 있는 방법. 값 없이 그대로 실행하는 것과,
  감싸서 "이 ID 인 행만" 을 붙여 값 하나를 넘기는 것을 드라이버에 바로 넘기는 길과 `text()` 로
  넘기는 길로 본다.
- K. 쪽을 나눠 받을 때 행 수를 자르는 문법을 붙이지 않고 1,000행만 받은 뒤 커서를 닫는 방법.
  실행, 받기, 닫기, 다음 SQL 문에 걸린 시간과 그때까지 컨테이너가 네트워크로 받은 바이트를 끊어
  받기 설정마다 찍는다.
- L. 끊어 받던 결과를 10행만 받고 그만둘 때, 커서를 닫지 않고 접속을 닫는 방법. 방법마다 그만두는
  데 걸린 시간과 그때까지 받은 바이트를 찍고, 1초 뒤 다른 접속으로 그 접속이 서버에 남았는지를
  묻는다. MariaDB 와 MySQL 은 더 큰 결과(본문 4,000자)에서도 잰다. ODBC 길은 pyodbc 의 접속을 닫은
  뒤 서버에 접속이 남는 조건을 새 프로세스에서 하나씩 바꿔 본다.
- M. 데이터베이스가 같다고 견주는, 글자가 다른 ID(대소문자, 끝의 빈칸, 같은 글자 둘). `q.id = :v`
  가 어느 행을 내는지, `q.id > :last` 로 쪽을 나눠 받으면 빠지는 행이 있는지, 쪽마다 마지막 ID 로
  되물으면 그 행이 보이는지.

J 만 기대하는 행 수와 첫 행을 적어 두고 같은지를 찍는다. 나머지는 기대와 견주지 않고 나온 대로
찍는다. 판정은 README 가 한다. 줄 하나가 사실 하나이고 머리의 글자(A~M)가 절이다. 비밀번호는
환경 변수로만 받고 찍지 않는다. 드라이버마다 다른 오류를 그대로 보이려고 `Exception` 을 넓게
잡는다. 항목 하나가 오류로 멈춰도 그 오류를 찍고 다음 항목을 잰다. 상태를 바꾸는 측정(세션의
시간대, 문장 여럿으로 만든 표)은 그 측정만의 접속을 쓰고 닫거나 만든 표를 지운다.
"""

from __future__ import annotations

import argparse
import configparser
import gc
import importlib
import importlib.abc
import inspect
import logging
import os
import shutil
import socket
import ssl
import statistics
import subprocess
import sys
import threading
import time
import warnings
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from importlib.metadata import version
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Final, Protocol

from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.engine.default import DefaultDialect
from sqlalchemy.pool import NullPool

if TYPE_CHECKING:
    import pyodbc
    from sqlalchemy.engine import Connection

ROWS: Final = 100_000
KEY: Final = 54_321
PAGE: Final = 1_000
# 게시판 하나의 글 수. ID 가 둘인 표는 게시판 50개에 글이 2,000개씩이다.
BOARD: Final = 2_000
BATCHES: Final = (100, 500, 1_000, 2_000)
# 소켓으로 흉내 낸 서버에 pymssql 로 붙을 때 재는 쪽이 기다리는 시간. 답하지 않는 서버에서는 접속
# 제한보다 늦게 돌아와서(제한 3초에 11초) 가장 긴 제한(8초)의 다섯 배를 기다린다.
LOGIN_WAIT: Final = 40.0

type Row = tuple[object, ...]
type Params = Mapping[str, object]
# 드라이버의 커서에 그대로 넘기는 값 묶음. 자리표 꼴에 따라 차례로 적거나 이름으로 적는다.
type RawValues = Sequence[object] | Mapping[str, object]
type Address = tuple[str, int]


@dataclass(frozen=True, slots=True)
class Answer:
    """SQL 문 하나의 답. `keys` 는 SQLAlchemy 의 `CursorResult.keys()`(ODBC 길에서는 description 의
    이름)이고 `described` 는 DB-API 의 `cursor.description` 그대로다."""

    keys: tuple[str, ...]
    described: tuple[tuple[object, ...], ...]
    rows: list[Row]


@dataclass(frozen=True, slots=True)
class Reading:
    """실행해 두고 아직 다 받지 않은 SQL 문 하나. `note` 는 어떤 커서로 받는지, `take` 는 행을 그
    수까지 받아 받은 수를 내는 함수, `close` 는 커서를 닫는 함수다."""

    note: str
    take: Callable[[int], int]
    close: Callable[[], None]


class Session(Protocol):
    """접속 하나. `ask` 는 `text()` 로 SQL 문 하나를 실행해 답을 다 받고, `send` 는 값 없이
    드라이버에 그대로 보낸다(표 짓기와 세션 설정에 쓴다). `raw` 는 SQL 과 값을 드라이버의 커서에
    그대로 넘겨 답을 다 받고(`bare` 는 넘길 값이 없다고 알린다), `style` 은 그 드라이버의 자리표 꼴,
    `begin` 은 `text()` 로 실행만 해 두고 행은 부르는 쪽이 받게 한다. `leave` 는 `begin` 으로 받다
    만 결과를 그 이름의 방법으로 그만둔다(이름과 호출은 L 의 `_ALCHEMY_LEAVES`, `_ODBC_LEAVES`)."""

    def ask(
        self,
        sql: str,
        params: Params | None = None,
        *,
        stream: bool = False,
        driver_names: bool = False,
    ) -> Answer: ...

    def raw(
        self, sql: str, values: RawValues | None = None, *, bare: bool = False
    ) -> list[Row]: ...

    def style(self) -> str: ...

    def begin(self, sql: str, params: Params, *, stream: bool = False) -> Reading: ...

    def leave(self, how: str, reading: Reading) -> None: ...

    def send(self, sql: str) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def close(self) -> None: ...


class AlchemySession:
    def __init__(self, engine: Engine) -> None:
        self.engine: Final = engine
        self._connection: Connection = engine.connect()

    def ask(
        self,
        sql: str,
        params: Params | None = None,
        *,
        stream: bool = False,
        driver_names: bool = False,
    ) -> Answer:
        statement = text(sql)
        if stream:
            statement = statement.execution_options(stream_results=True)
        if driver_names:
            statement = statement.execution_options(driver_column_names=True)
        result = self._connection.execute(statement, dict(params or {}))
        if not result.returns_rows:
            return Answer((), (), [])
        # 행을 다 받으면 SQLAlchemy 가 커서를 놓으므로 description 을 먼저 읽는다.
        cursor = result.cursor
        described = tuple(tuple(column) for column in (cursor.description if cursor else ()))
        keys = tuple(result.keys())
        return Answer(keys, described, [tuple(row) for row in result.fetchall()])

    def read_slowly(self, sql: str, pause: float) -> tuple[int, str]:
        """1,000행씩 끊어 받으며 묶음마다 쉰다. 받은 행 수와 어떻게 끝났는지를 낸다."""
        count = 0
        try:
            result = self._connection.execute(text(sql).execution_options(stream_results=True))
            for part in result.partitions(PAGE):
                count += len(part)
                time.sleep(pause)
        except Exception as error:
            return count, f"끊겼다({_first_line(error)})"
        return count, "끝까지 받았다"

    def raw(self, sql: str, values: RawValues | None = None, *, bare: bool = False) -> list[Row]:
        """SQLAlchemy 의 `exec_driver_sql` 로 넘긴다. SQL 을 고치지 않고 커서의 `execute` 를
        부른다."""
        options = {"no_parameters": True} if bare else None
        result = self._connection.exec_driver_sql(sql, values, execution_options=options)
        return [tuple(row) for row in result.fetchall()]

    def style(self) -> str:
        return self.engine.dialect.paramstyle

    def begin(self, sql: str, params: Params, *, stream: bool = False) -> Reading:
        statement = text(sql)
        if stream:
            statement = statement.execution_options(stream_results=True)
        result = self._connection.execute(statement, dict(params))
        cursor = result.cursor
        held = f"{_kind(cursor)}(arraysize {cursor.arraysize})" if cursor else "없음"
        strategy = type(result.cursor_strategy).__name__
        note = f"드라이버의 커서 {held}, SQLAlchemy 가 행을 받는 방법 {strategy}"
        return Reading(note, lambda size: len(result.fetchmany(size)), result.close)

    def leave(self, how: str, reading: Reading) -> None:
        if how == "cursor":
            reading.close()
        elif how == "discard":
            self._connection.invalidate()
            self._connection.close()
        elif how == "driver":
            driver = self._connection.connection.driver_connection
            if driver is not None:
                driver.close()
        else:
            self._connection.close()

    def send(self, sql: str) -> None:
        # 넘길 값이 없다고 알려야 드라이버가 SQL 속의 `%` 와 `:` 을 자리표로 읽지 않는다.
        self._connection.exec_driver_sql(sql, execution_options={"no_parameters": True})

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        self._connection.close()


class OdbcSession:
    """방언 없이 pyodbc 로 붙는 길. `:이름` 자리표를 ODBC 의 `?` 로 바꾸는 일만 SQLAlchemy 에
    맡긴다. 끊어 받기는 접속 문자열의 `UseDeclareFetch` 가 정하므로 `stream` 은 보지 않고, 방언이
    없으므로 `driver_names` 도 보지 않는다."""

    def __init__(self, connection: pyodbc.Connection) -> None:
        self._connection = connection
        self._left = False

    def ask(
        self,
        sql: str,
        params: Params | None = None,
        *,
        stream: bool = False,
        driver_names: bool = False,
    ) -> Answer:
        del stream, driver_names
        cursor = self._run(sql, params or {})
        if not cursor.description:
            return Answer((), (), [])
        described = tuple(tuple(column) for column in cursor.description)
        keys = tuple(str(column[0]) for column in cursor.description)
        return Answer(keys, described, [tuple(row) for row in cursor.fetchall()])

    def _run(self, sql: str, params: Params) -> pyodbc.Cursor:
        """`text()` 의 `:이름` 자리표를 `?` 로 바꿔 실행한 커서를 낸다."""
        compiled = text(sql).compile(dialect=DefaultDialect(paramstyle="qmark"))
        names = compiled.positiontup or ()
        missing = [name for name in names if name not in params]
        if missing:
            # SQLAlchemy 의 방언으로 실행할 때 나는 오류("A value is required for bind parameter")와
            # 같은 경우다. 이 길은 방언을 거치지 않아 프로브가 알린다.
            raise LookupError(f"text() 가 자리표로 읽은 이름 {missing} 에 넘긴 값이 없다")
        values = [params[name] for name in names]
        cursor = self._connection.cursor()
        if values:
            cursor.execute(str(compiled), values)
        else:
            cursor.execute(str(compiled))
        return cursor

    def raw(self, sql: str, values: RawValues | None = None, *, bare: bool = False) -> list[Row]:
        """pyodbc 의 커서에 그대로 넘긴다. 값이 없으면 SQL 만 넘기므로 `bare` 는 보지 않는다."""
        del bare
        cursor = self._connection.cursor()
        if values is None:
            cursor.execute(sql)
        else:
            cursor.execute(sql, list(values))
        return [tuple(row) for row in cursor.fetchall()]

    def style(self) -> str:
        return "qmark"

    def begin(self, sql: str, params: Params, *, stream: bool = False) -> Reading:
        del stream
        cursor = self._run(sql, params)
        note = f"pyodbc 의 커서(arraysize {cursor.arraysize})"
        return Reading(note, lambda size: len(cursor.fetchmany(size)), cursor.close)

    def leave(self, how: str, reading: Reading) -> None:
        if how == "cursor":
            reading.close()
            return
        self._connection.close()
        # pyodbc 는 닫은 접속을 다시 닫으면 오류를 내므로 `close` 가 다시 닫지 않게 적어 둔다.
        self._left = True

    def info(self, what: int) -> str:
        return str(self._connection.getinfo(what))

    def send(self, sql: str) -> None:
        self._connection.cursor().execute(sql)

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def close(self) -> None:
        if not self._left:
            self._connection.close()


# ---- 접속


@dataclass(frozen=True, slots=True)
class Server:
    host: str
    port: int
    driver: str
    user: str
    database: str
    # 서버가 뜨기를 기다릴 때 붙는 데이터베이스. SQL Server 는 `probe` 를 프로브가 짓는다.
    first_database: str


SERVERS: Final = {
    "postgresql": Server("dbs-spec-pg", 5432, "postgresql+psycopg", "probe", "probe", "probe"),
    "mariadb": Server("dbs-spec-mariadb", 3306, "mariadb+pymysql", "probe", "probe", "probe"),
    "mysql": Server("dbs-spec-mysql", 3306, "mysql+pymysql", "probe", "probe", "probe"),
    "sqlserver": Server("dbs-spec-mssql", 1433, "mssql+pymssql", "sa", "probe", "master"),
    "oracle": Server("dbs-spec-oracle", 1521, "oracle+oracledb", "probe", "", ""),
}
# 글자 인코딩처럼 어느 측정에서나 주는 접속 인자.
ARGUMENTS: Final[dict[str, dict[str, object]]] = {
    "mariadb": {"charset": "utf8mb4"},
    "mysql": {"charset": "utf8mb4"},
    "sqlserver": {"charset": "UTF-8"},
}


def _password() -> str:
    return os.environ["PROBE_PASSWORD"]


def _url(server: Server, database: str | None = None) -> URL:
    if server.driver.startswith("oracle"):
        query = {"service_name": "FREEPDB1"}
        return URL.create(
            server.driver, server.user, _password(), server.host, server.port, query=query
        )
    name = server.database if database is None else database
    return URL.create(server.driver, server.user, _password(), server.host, server.port, name)


def _engine(
    name: str,
    extra: Params | None = None,
    *,
    database: str | None = None,
    autocommit: bool = False,
    user: str | None = None,
    driver: str | None = None,
) -> Engine:
    """`user` 와 `driver` 는 그 서버에 다른 계정이나 다른 SQLAlchemy 방언으로 붙을 때만 준다."""
    arguments = ARGUMENTS.get(name, {}) | dict(extra or {})
    url = _url(SERVERS[name], database)
    if user is not None:
        url = url.set(username=user)
    if driver is not None:
        url = url.set(drivername=driver)
    engine = create_engine(url, connect_args=arguments, poolclass=NullPool)
    return engine.execution_options(isolation_level="AUTOCOMMIT") if autocommit else engine


def _odbc_connect(extra: Params) -> pyodbc.Connection:
    import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

    server = SERVERS["postgresql"]
    parts: dict[str, object] = {
        "DRIVER": "{PostgreSQL Unicode}",
        "SERVER": server.host,
        "PORT": server.port,
        "DATABASE": server.database,
        "UID": server.user,
        "PWD": _password(),
    }
    parts |= extra
    return pyodbc.connect(";".join(f"{key}={value}" for key, value in parts.items()), timeout=10)


@dataclass(frozen=True, slots=True)
class Target:
    """대상 하나. `quotes` 는 이 데이터베이스가 이름을 인용할 때 쓰는 여는 글자와 닫는 글자,
    `alias_sql` 은 별칭의 모양을 보는 SELECT, `odd_alias_sql` 은 인용 글자 자체가 든 별칭을 붙인
    SELECT, `one` 은 한 행을 내는 가장 짧은 SELECT, `page_tail` 은 감싼 SELECT 의 행 수를 자르는
    꼬리, `exists_sql` 은 표가 있는지 세는 SQL, `ids` 는 C 가 재는 ID 칼럼(라벨과 칼럼 이름),
    `zones` 는 세션의 시간대를 바꾸는 문장이다."""

    name: str
    server: str
    drivers: tuple[str, ...]
    version_sql: str
    quotes: tuple[tuple[str, str], ...]
    alias_sql: str
    odd_alias_sql: str
    one: str
    page_tail: str
    exists_sql: str
    ids: tuple[tuple[str, str], ...]
    zones: tuple[str, ...] = ()


_ANSI_ALIASES: Final = (
    'SELECT c_int AS lower_alias, c_big AS UPPER_ALIAS, c_vc AS "deptName", c_vc AS 제목,'
    ' c_int AS "글 번호" FROM samples WHERE n = 1'
)
_ANSI_ODD: Final = 'SELECT c_int AS "a""b" FROM samples WHERE n = 1'
_TABLES: Final = "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = '{name}'"
_POSTGRESQL_IDS: Final = (
    ("정수(integer)", "id_int"),
    ("큰 정수(bigint)", "id_big"),
    ("numeric(20,0)", "id_num"),
    ("varchar(20)", "id_vc"),
    ("char(8)", "id_char"),
    ("uuid", "id_uuid"),
)
_POSTGRESQL_ZONES: Final = ("SET TIME ZONE 'UTC'", "SET TIME ZONE 'Asia/Seoul'")
TARGETS: Final = {
    "postgresql": Target(
        "postgresql",
        "postgresql",
        ("sqlalchemy", "psycopg"),
        "SELECT version()",
        (('"', '"'),),
        _ANSI_ALIASES,
        _ANSI_ODD,
        "SELECT 1 AS id",
        "LIMIT :size",
        _TABLES,
        _POSTGRESQL_IDS,
        _POSTGRESQL_ZONES,
    ),
    "odbc": Target(
        "odbc",
        "postgresql",
        ("sqlalchemy", "pyodbc"),
        "SELECT version()",
        (('"', '"'),),
        _ANSI_ALIASES,
        _ANSI_ODD,
        "SELECT 1 AS id",
        "LIMIT :size",
        _TABLES,
        _POSTGRESQL_IDS,
        _POSTGRESQL_ZONES,
    ),
    "mariadb": Target(
        "mariadb",
        "mariadb",
        ("sqlalchemy", "PyMySQL"),
        "SELECT VERSION()",
        (("`", "`"),),
        "SELECT c_int AS lower_alias, c_big AS UPPER_ALIAS, c_vc AS `deptName`, c_vc AS 제목,"
        " c_int AS `글 번호` FROM samples WHERE n = 1",
        "SELECT c_int AS `a``b` FROM samples WHERE n = 1",
        "SELECT 1 AS id",
        "LIMIT :size",
        _TABLES + " AND TABLE_SCHEMA = DATABASE()",
        (
            ("정수(INT)", "id_int"),
            ("큰 정수(BIGINT)", "id_big"),
            ("DECIMAL(20,0)", "id_num"),
            ("VARCHAR(20)", "id_vc"),
            ("CHAR(8)", "id_char"),
            ("UUID", "id_uuid"),
        ),
        ("SET time_zone = '+00:00'", "SET time_zone = '+09:00'"),
    ),
    "sqlserver": Target(
        "sqlserver",
        "sqlserver",
        ("sqlalchemy", "pymssql"),
        "SELECT @@VERSION",
        (("[", "]"), ('"', '"')),
        "SELECT c_int AS lower_alias, c_big AS UPPER_ALIAS, c_vc AS [deptName], c_vc AS 제목,"
        " c_int AS [글 번호] FROM samples WHERE n = 1",
        'SELECT c_int AS [a"b], c_big AS [a]]b] FROM samples WHERE n = 1',
        "SELECT 1 AS id",
        "OFFSET 0 ROWS FETCH NEXT :size ROWS ONLY",
        _TABLES,
        (
            ("정수(INT)", "id_int"),
            ("큰 정수(BIGINT)", "id_big"),
            ("NUMERIC(20,0)", "id_num"),
            ("VARCHAR(20)", "id_vc"),
            ("NVARCHAR(20)", "id_nvc"),
            ("CHAR(8)", "id_char"),
            ("UNIQUEIDENTIFIER", "id_uuid"),
        ),
    ),
    "oracle": Target(
        "oracle",
        "oracle",
        ("sqlalchemy", "oracledb"),
        "SELECT banner_full FROM v$version",
        (('"', '"'),),
        _ANSI_ALIASES,
        _ANSI_ODD,
        "SELECT 1 AS id FROM dual",
        "FETCH FIRST :size ROWS ONLY",
        "SELECT COUNT(*) FROM user_tables WHERE table_name = UPPER('{name}')",
        (
            ("정수(NUMBER(10))", "id_int"),
            ("큰 정수(NUMBER(19))", "id_big"),
            ("NUMBER(20,0)", "id_num"),
            ("자릿수를 적지 않은 NUMBER", "id_number"),
            ("VARCHAR2(20)", "id_vc"),
            ("CHAR(8)", "id_char"),
        ),
        ("ALTER SESSION SET TIME_ZONE = '+00:00'", "ALTER SESSION SET TIME_ZONE = '+09:00'"),
    ),
}
# MySQL 은 MariaDB 와 같은 드라이버와 같은 SQL 로 잰다. UUID 형이 없어 그 ID 칼럼만 뺀다.
TARGETS["mysql"] = replace(
    TARGETS["mariadb"], name="mysql", server="mysql", ids=TARGETS["mariadb"].ids[:-1]
)


def _open(target: Target, extra: Params | None = None) -> Session:
    """`extra` 는 SQLAlchemy 길에서는 드라이버에 넘기는 접속 인자(`connect_args`), ODBC 길에서는
    접속 문자열에 덧붙이는 이름과 값이다."""
    if target.name == "odbc":
        return OdbcSession(_odbc_connect(extra or {}))
    return AlchemySession(_engine(target.server, extra))


# ---- 표 짓기

_DUPLICATES: Final = (
    "CREATE TABLE dup_posts (id integer PRIMARY KEY, title varchar(60) NOT NULL)",
    "CREATE TABLE dup_tags (post_id integer NOT NULL, tag varchar(10) NOT NULL)",
    "INSERT INTO dup_posts SELECT id_int, body FROM keyed WHERE id_int <= 10",
    "INSERT INTO dup_tags SELECT id_int, 'x' FROM keyed WHERE id_int <= 10",
    "INSERT INTO dup_tags VALUES (5, 'y')",
)
# J 의 표본 표. 드라이버가 자리표로 읽을 만한 글자(콜론 뒤 숫자, 물음표)가 든 값을 넣는다.
_MARKS: Final = (
    "CREATE TABLE marks (id integer PRIMARY KEY, title varchar(40) NOT NULL,"
    " hhmm varchar(10) NOT NULL, doc varchar(40) NOT NULL, ask varchar(40) NOT NULL)",
    "INSERT INTO marks VALUES (1, '공지 하나', '12:30', '{\"a\":1}', '무엇?')",
    "INSERT INTO marks VALUES (2, '공지 둘', '12:30', '{\"a\":1}', '무엇?')",
    "INSERT INTO marks VALUES (3, '안내', '09:00', '{\"b\":2}', '그래')",
)
# M 의 표본 표. 기본 키도 유일 제약도 없고 조합(collation)은 데이터베이스의 기본값을 따른다.
# id 는 대소문자만 다른 것, 끝의 빈칸만 다른 것, 글자가 같은 것이 둘씩이고 title 이 행을 가른다.
M_ROWS: Final = (
    ("abc", "r1"),
    ("ABC", "r2"),
    ("b1", "r3"),
    ("b1 ", "r4"),
    ("c1", "r5"),
    ("c1", "r6"),
)
_M_IDS: Final = (
    "CREATE TABLE m_ids (id VARCHAR(20), title VARCHAR(20))",
    *(f"INSERT INTO m_ids VALUES ('{key}', '{title}')" for key, title in M_ROWS),
)
_JSON: Final = '{"a": 1, "b": ["x", "y"]}'
_UUID: Final = "0190b6a0-7b1c-7def-8a2b-0123456789ab"
_MYSQL_NUMBERS: Final = (
    f"WITH RECURSIVE s (seq) AS (SELECT 1 UNION ALL SELECT seq + 1 FROM s WHERE seq < {ROWS})"
)
SEEDS: Final[dict[str, tuple[str, ...]]] = {
    "postgresql": (
        "CREATE TABLE samples (n integer PRIMARY KEY, c_int integer, c_big bigint,"
        " c_num20 numeric(20,0), c_num102 numeric(10,2), c_float double precision,"
        " c_vc varchar(50), c_char char(8), c_text text, c_date date, c_ts timestamp,"
        " c_tstz timestamptz, c_bool boolean, c_uuid uuid, c_bytes bytea, c_json jsonb,"
        " c_empty varchar(10))",
        "INSERT INTO samples VALUES (1, 2147483647, 9223372036854775807, 12345678901234567890,"
        " 12345678.90, 1.5, '한글 abc', 'ab',"
        " repeat('가', 1000) || repeat('나', 1000) || repeat('다', 1000), DATE '2026-12-01',"
        " TIMESTAMP '2026-12-01 09:10:11.123456',"
        f" TIMESTAMPTZ '2026-12-01 09:10:11.123456+09', true, '{_UUID}',"
        f" decode('00ff10', 'hex'), '{_JSON}', '')",
        "INSERT INTO samples (n) VALUES (2)",
        "CREATE TABLE keyed (id_int integer PRIMARY KEY, id_big bigint NOT NULL UNIQUE,"
        " id_num numeric(20,0) NOT NULL UNIQUE, id_vc varchar(20) NOT NULL UNIQUE,"
        " id_char char(8) NOT NULL UNIQUE, id_uuid uuid NOT NULL UNIQUE,"
        " body varchar(60) NOT NULL)",
        "INSERT INTO keyed SELECT g, 9000000000000 + g, 10000000000000000000 + g,"
        " 'DOC-' || lpad(g::text, 8, '0'), 'A' || g, md5(g::text)::uuid, '본문 ' || g"
        f" FROM generate_series(1, {ROWS}) g",
        "CREATE TABLE pairs (a integer NOT NULL, b integer NOT NULL,"
        " title varchar(60) NOT NULL, PRIMARY KEY (a, b))",
        f"INSERT INTO pairs SELECT (g - 1) / {BOARD} + 1, mod(g - 1, {BOARD}) + 1, '글 ' || g"
        f" FROM generate_series(1, {ROWS}) g",
        *_DUPLICATES,
        *_MARKS,
        *_M_IDS,
        "ANALYZE keyed",
        "ANALYZE pairs",
    ),
    "mariadb": (
        "CREATE TABLE samples (n INT PRIMARY KEY, c_int INT, c_big BIGINT,"
        " c_num20 DECIMAL(20,0), c_num102 DECIMAL(10,2), c_float DOUBLE, c_vc VARCHAR(50),"
        " c_char CHAR(8), c_text LONGTEXT, c_date DATE, c_ts DATETIME(6),"
        " c_tstz TIMESTAMP(6) NULL, c_bool BOOLEAN, c_uuid UUID, c_bytes BLOB, c_json JSON,"
        " c_empty VARCHAR(10)) CHARACTER SET utf8mb4",
        "INSERT INTO samples VALUES (1, 2147483647, 9223372036854775807, 12345678901234567890,"
        " 12345678.90, 1.5, '한글 abc', 'ab',"
        " CONCAT(REPEAT('가', 1000), REPEAT('나', 1000), REPEAT('다', 1000)), '2026-12-01',"
        " '2026-12-01 09:10:11.123456', '2026-12-01 09:10:11.123456', TRUE,"
        f" '{_UUID}', x'00ff10', '{_JSON}', '')",
        "INSERT INTO samples (n) VALUES (2)",
        "CREATE TABLE keyed (id_int INT PRIMARY KEY, id_big BIGINT NOT NULL UNIQUE,"
        " id_num DECIMAL(20,0) NOT NULL UNIQUE, id_vc VARCHAR(20) NOT NULL UNIQUE,"
        " id_char CHAR(8) NOT NULL UNIQUE, id_uuid UUID NOT NULL UNIQUE,"
        " body VARCHAR(60) NOT NULL) CHARACTER SET utf8mb4",
        "INSERT INTO keyed SELECT seq, 9000000000000 + seq,"
        " CAST('10000000000000000000' AS DECIMAL(20,0)) + seq,"
        " CONCAT('DOC-', LPAD(seq, 8, '0')), CONCAT('A', seq),"
        " CAST(CONCAT('00000000-0000-4000-8000-', LPAD(HEX(seq), 12, '0')) AS UUID),"
        f" CONCAT('본문 ', seq) FROM seq_1_to_{ROWS}",
        "CREATE TABLE pairs (a INT NOT NULL, b INT NOT NULL, title VARCHAR(60) NOT NULL,"
        " PRIMARY KEY (a, b)) CHARACTER SET utf8mb4",
        f"INSERT INTO pairs SELECT (seq - 1) DIV {BOARD} + 1, MOD(seq - 1, {BOARD}) + 1,"
        f" CONCAT('글 ', seq) FROM seq_1_to_{ROWS}",
        *_DUPLICATES,
        *_MARKS,
        *_M_IDS,
        "ANALYZE TABLE keyed, pairs",
    ),
    # MySQL 에는 UUID 형과 수를 내는 표(`seq_1_to_N`)가 없다. 수는 되부르는 WITH 로 낸다.
    "mysql": (
        "CREATE TABLE samples (n INT PRIMARY KEY, c_int INT, c_big BIGINT,"
        " c_num20 DECIMAL(20,0), c_num102 DECIMAL(10,2), c_float DOUBLE, c_vc VARCHAR(50),"
        " c_char CHAR(8), c_text LONGTEXT, c_date DATE, c_ts DATETIME(6),"
        " c_tstz TIMESTAMP(6) NULL, c_bool BOOLEAN, c_bytes BLOB, c_json JSON,"
        " c_empty VARCHAR(10)) CHARACTER SET utf8mb4",
        "INSERT INTO samples VALUES (1, 2147483647, 9223372036854775807, 12345678901234567890,"
        " 12345678.90, 1.5, '한글 abc', 'ab',"
        " CONCAT(REPEAT('가', 1000), REPEAT('나', 1000), REPEAT('다', 1000)), '2026-12-01',"
        " '2026-12-01 09:10:11.123456', '2026-12-01 09:10:11.123456', TRUE,"
        f" x'00ff10', '{_JSON}', '')",
        "INSERT INTO samples (n) VALUES (2)",
        "CREATE TABLE keyed (id_int INT PRIMARY KEY, id_big BIGINT NOT NULL UNIQUE,"
        " id_num DECIMAL(20,0) NOT NULL UNIQUE, id_vc VARCHAR(20) NOT NULL UNIQUE,"
        " id_char CHAR(8) NOT NULL UNIQUE, body VARCHAR(60) NOT NULL) CHARACTER SET utf8mb4",
        f"SET SESSION cte_max_recursion_depth = {ROWS * 2}",
        f"INSERT INTO keyed {_MYSQL_NUMBERS} SELECT seq, 9000000000000 + seq,"
        " CAST('10000000000000000000' AS DECIMAL(20,0)) + seq,"
        " CONCAT('DOC-', LPAD(seq, 8, '0')), CONCAT('A', seq), CONCAT('본문 ', seq) FROM s",
        "CREATE TABLE pairs (a INT NOT NULL, b INT NOT NULL, title VARCHAR(60) NOT NULL,"
        " PRIMARY KEY (a, b)) CHARACTER SET utf8mb4",
        f"INSERT INTO pairs {_MYSQL_NUMBERS} SELECT (seq - 1) DIV {BOARD} + 1,"
        f" MOD(seq - 1, {BOARD}) + 1, CONCAT('글 ', seq) FROM s",
        *_DUPLICATES,
        *_MARKS,
        *_M_IDS,
        "ANALYZE TABLE keyed, pairs",
    ),
    "sqlserver": (
        "CREATE TABLE samples (n INT PRIMARY KEY, c_int INT, c_big BIGINT,"
        " c_num20 NUMERIC(20,0), c_num102 NUMERIC(10,2), c_float FLOAT, c_vc NVARCHAR(50),"
        " c_char CHAR(8), c_text NVARCHAR(MAX), c_date DATE, c_ts DATETIME2(6),"
        " c_tstz DATETIMEOFFSET(6), c_bool BIT, c_uuid UNIQUEIDENTIFIER,"
        " c_bytes VARBINARY(100), c_empty VARCHAR(10))",
        "INSERT INTO samples VALUES (1, 2147483647, 9223372036854775807, 12345678901234567890,"
        " 12345678.90, 1.5, N'한글 abc', 'ab',"
        " REPLICATE(CAST(N'가' AS NVARCHAR(MAX)), 1000)"
        " + REPLICATE(CAST(N'나' AS NVARCHAR(MAX)), 1000)"
        " + REPLICATE(CAST(N'다' AS NVARCHAR(MAX)), 1000), '2026-12-01',"
        " '2026-12-01 09:10:11.123456', '2026-12-01 09:10:11.123456 +09:00', 1,"
        f" '{_UUID}', 0x00FF10, '')",
        "INSERT INTO samples (n) VALUES (2)",
        "CREATE TABLE keyed (id_int INT PRIMARY KEY, id_big BIGINT NOT NULL UNIQUE,"
        " id_num NUMERIC(20,0) NOT NULL UNIQUE, id_vc VARCHAR(20) NOT NULL UNIQUE,"
        " id_nvc NVARCHAR(20) NOT NULL UNIQUE, id_char CHAR(8) NOT NULL UNIQUE,"
        " id_uuid UNIQUEIDENTIFIER NOT NULL UNIQUE, body NVARCHAR(60) NOT NULL)",
        "INSERT INTO keyed SELECT value, 9000000000000 + value, 10000000000000000000 + value,"
        " CONCAT('DOC-', RIGHT(CONCAT('00000000', value), 8)),"
        " CONCAT(N'DOC-', RIGHT(CONCAT('00000000', value), 8)), CONCAT('A', value),"
        " CAST(HASHBYTES('MD5', CAST(value AS VARCHAR(12))) AS UNIQUEIDENTIFIER),"
        f" CONCAT(N'본문 ', value) FROM GENERATE_SERIES(1, {ROWS})",
        "CREATE TABLE pairs (a INT NOT NULL, b INT NOT NULL, title NVARCHAR(60) NOT NULL,"
        " PRIMARY KEY (a, b))",
        f"INSERT INTO pairs SELECT (value - 1) / {BOARD} + 1, (value - 1) % {BOARD} + 1,"
        f" CONCAT(N'글 ', value) FROM GENERATE_SERIES(1, {ROWS})",
        *_DUPLICATES,
        *_MARKS,
        *_M_IDS,
    ),
    "oracle": (
        "CREATE TABLE samples (n NUMBER(10) PRIMARY KEY, c_int NUMBER(10), c_big NUMBER(19),"
        " c_num20 NUMBER(20,0), c_num102 NUMBER(10,2), c_number NUMBER, c_float BINARY_DOUBLE,"
        " c_vc VARCHAR2(50), c_char CHAR(8), c_text CLOB, c_date DATE, c_ts TIMESTAMP(6),"
        " c_tstz TIMESTAMP(6) WITH TIME ZONE, c_bool NUMBER(1), c_bytes BLOB,"
        " c_empty VARCHAR2(10))",
        "INSERT INTO samples VALUES (1, 2147483647, 9223372036854775807, 12345678901234567890,"
        " 12345678.90, 54321, 1.5, '한글 abc', 'ab',"
        # RPAD 의 길이는 화면 너비라 한글 한 자를 둘로 센다. 2000 이 1,000자다.
        " TO_CLOB(RPAD('가', 2000, '가')) || TO_CLOB(RPAD('나', 2000, '나'))"
        " || TO_CLOB(RPAD('다', 2000, '다')), DATE '2026-12-01',"
        " TIMESTAMP '2026-12-01 09:10:11.123456',"
        " TIMESTAMP '2026-12-01 09:10:11.123456 +09:00', 1, HEXTORAW('00FF10'), '')",
        "INSERT INTO samples (n) VALUES (2)",
        "CREATE TABLE keyed (id_int NUMBER(10) PRIMARY KEY, id_big NUMBER(19) NOT NULL UNIQUE,"
        " id_num NUMBER(20,0) NOT NULL UNIQUE, id_number NUMBER NOT NULL UNIQUE,"
        " id_vc VARCHAR2(20) NOT NULL UNIQUE, id_char CHAR(8) NOT NULL UNIQUE,"
        " body VARCHAR2(60) NOT NULL)",
        "INSERT INTO keyed SELECT LEVEL, 9000000000000 + LEVEL, 10000000000000000000 + LEVEL,"
        " LEVEL, 'DOC-' || LPAD(LEVEL, 8, '0'), 'A' || LEVEL, '본문 ' || LEVEL"
        f" FROM dual CONNECT BY LEVEL <= {ROWS}",
        "CREATE TABLE pairs (a NUMBER(10) NOT NULL, b NUMBER(10) NOT NULL,"
        " title VARCHAR2(60) NOT NULL, PRIMARY KEY (a, b))",
        f"INSERT INTO pairs SELECT TRUNC((LEVEL - 1) / {BOARD}) + 1, MOD(LEVEL - 1, {BOARD}) + 1,"
        f" '글 ' || LEVEL FROM dual CONNECT BY LEVEL <= {ROWS}",
        *_DUPLICATES,
        *_MARKS,
        *_M_IDS,
        "BEGIN DBMS_STATS.GATHER_SCHEMA_STATS(USER); END;",
    ),
}
# 그 판에서 될지 모르는 형의 칼럼. 문장 묶음마다 되는지를 찍고, 안 되면 표본 표에 그 칼럼이 없다.
OPTIONAL_SEEDS: Final[dict[str, tuple[tuple[str, tuple[str, ...]], ...]]] = {
    "oracle": (
        (
            "BOOLEAN 칼럼(c_boolean) 더하기",
            (
                "ALTER TABLE samples ADD (c_boolean BOOLEAN)",
                "UPDATE samples SET c_boolean = TRUE WHERE n = 1",
            ),
        ),
        (
            "JSON 칼럼(c_json) 더하기",
            (
                "ALTER TABLE samples ADD (c_json JSON)",
                f"UPDATE samples SET c_json = JSON('{_JSON}') WHERE n = 1",
            ),
        ),
    ),
}


def _say(line: str) -> None:
    print(line, flush=True)


def _first_line(error: BaseException) -> str:
    """오류의 종류와 글의 첫 줄. SQLAlchemy 가 붙이는 `[SQL: ...]` 과 안내 줄은 뺀다."""
    shown = str(error).strip().splitlines()
    head = shown[0] if shown else ""
    return f"{type(error).__name__}: {head[:220]}"


def _kind(value: object) -> str:
    return f"{type(value).__module__}.{type(value).__qualname__}"


def _short(value: object) -> str:
    shown = repr(value)
    if len(shown) <= 110:
        return shown
    size = f", 값의 길이 {len(value)}" if isinstance(value, (str, bytes)) else ""
    return f"{shown[:60]}…(repr {len(shown)}자{size})"


def _close_quietly(session: Session) -> None:
    try:
        session.close()
    except Exception as error:
        _say(f"  (닫을 때 오류: {_first_line(error)})")


def _rollback_quietly(session: Session) -> None:
    try:
        session.rollback()
    except Exception as error:
        _say(f"  (되돌릴 때 오류: {_first_line(error)})")


def _wait(name: str, limit_seconds: float) -> float:
    """서버가 접속을 받을 때까지 기다리고 걸린 시간을 낸다."""
    started = time.monotonic()
    while True:
        try:
            _engine(name, database=SERVERS[name].first_database).connect().close()
        except Exception as error:
            if time.monotonic() - started > limit_seconds:
                raise RuntimeError(f"{name} 이 뜨지 않았다: {_first_line(error)}") from error
            time.sleep(1)
            continue
        return time.monotonic() - started


def _send_all(engine: Engine, statements: Sequence[str]) -> None:
    session = AlchemySession(engine)
    for statement in statements:
        session.send(statement)
    session.close()


def _seed(name: str) -> None:
    if name == "sqlserver":
        first = _engine(name, database=SERVERS[name].first_database, autocommit=True)
        _send_all(first, ("CREATE DATABASE probe COLLATE Korean_Wansung_CI_AS",))
    _send_all(_engine(name, autocommit=True), SEEDS[name])
    for label, statements in OPTIONAL_SEEDS.get(name, ()):
        try:
            _send_all(_engine(name, autocommit=True), statements)
        except Exception as error:
            _say(f"- (표 짓기) {label}: 안 된다({_first_line(error)})")
        else:
            _say(f"- (표 짓기) {label}: 됐다")


# ---- A. 칼럼 이름과 형, 값


def _measure_values(target: Target) -> None:
    _say("## A. 실행 결과의 칼럼 이름과 형, 값")
    session = _open(target)
    answer = session.ask("SELECT * FROM samples ORDER BY n")
    _say(f"- A.keys: {list(answer.keys)}")
    for index, column in enumerate(answer.described):
        rest = f"type_code={column[1]!r}, 나머지 칸={column[2:]!r}"
        _say(f"- A.description[{index}] 이름 {column[0]!r}: {rest}")
    first, second = answer.rows[0], answer.rows[1]
    for key, value in zip(answer.keys, first, strict=True):
        _say(f"- A.값 {key}: {_kind(value)} {_short(value)}")
    filled = [
        f"{key}={value!r}"
        for key, value in zip(answer.keys[1:], second[1:], strict=True)
        if value is not None
    ]
    _say(f"- A.NULL 만 넣은 행: 칼럼 {len(second) - 1}개 가운데 None 이 아닌 것 {filled}")
    empty = [
        repr(value)
        for key, value in zip(answer.keys, first, strict=True)
        if key.lower() == "c_empty"
    ]
    _say(f"- A.빈 글('')을 넣은 칼럼 c_empty 의 값: {', '.join(empty)}")
    aliased = session.ask(target.alias_sql)
    _say(f"- A.별칭을 붙인 SELECT: {target.alias_sql}")
    _say(f"- A.별칭 keys: {list(aliased.keys)}")
    _say(f"- A.별칭 description 의 이름: {[column[0] for column in aliased.described]}")
    if isinstance(session, AlchemySession):
        raw = session.ask(target.alias_sql, driver_names=True)
        _say(f"- A.별칭 keys(실행 옵션 driver_column_names=True): {list(raw.keys)}")
    session.close()
    for statement in target.zones:
        _measure_zone(target, statement)


def _measure_zone(target: Target, statement: str) -> None:
    session = _open(target)
    try:
        session.send(statement)
        row = session.ask("SELECT c_ts, c_tstz FROM samples WHERE n = 1").rows[0]
        shown = f"c_ts={row[0]!r}, c_tstz={row[1]!r}"
    except Exception as error:
        shown = f"안 된다({_first_line(error)})"
    _say(f"- A.세션의 시간대를 바꾼 뒤({statement}): {shown}")
    _close_quietly(session)


# ---- B. 고른 칼럼만 인용해 읽기


def _quoted(name: str, pair: tuple[str, str]) -> str:
    """이름을 인용한다. 이름에 닫는 글자가 들어 있으면 두 번 적는다."""
    opening, closing = pair
    return opening + name.replace(closing, closing * 2) + closing


def _names(answer: Answer) -> list[str]:
    names = list(answer.keys)
    names += [str(column[0]) for column in answer.described if str(column[0]) not in names]
    return names


def _pick(session: Session, sql: str, columns: str) -> str:
    try:
        got = session.ask(f"SELECT {columns} FROM (\n{sql}\n) q")
    except Exception as error:
        _rollback_quietly(session)
        return f"안 된다({_first_line(error)})"
    return f"된다({len(got.rows)}행, 받은 이름 {list(got.keys)})"


def _try_names(session: Session, label: str, sql: str, picks: Sequence[tuple[str, str]]) -> None:
    """`picks` 는 (이름, 그 이름을 인용한 꼴)이다."""
    for name, quoted in picks:
        shown = _pick(session, sql, f"q.{quoted}")
        _say(f"- B.{label}: 이름 {name!r} 을 q.{quoted} 로 고르기: {shown}")


def _try_tool_quote(session: Session, sql: str, names: Sequence[str]) -> None:
    """손으로 고른 인용 글자가 아니라 라이브러리나 드라이버가 알려 주는 것으로 인용해 본다."""
    if isinstance(session, AlchemySession):
        quote = session.engine.dialect.identifier_preparer.quote
        label = "SQLAlchemy 방언의 identifier_preparer.quote()"
        _try_names(session, label, sql, [(name, quote(name)) for name in names])
    elif isinstance(session, OdbcSession):
        import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

        char = session.info(pyodbc.SQL_IDENTIFIER_QUOTE_CHAR)
        label = f"ODBC 드라이버가 알려 준 인용 글자(SQL_IDENTIFIER_QUOTE_CHAR={char!r})"
        _try_names(session, label, sql, [(name, _quoted(name, (char, char))) for name in names])


def _measure_quoting(target: Target) -> None:
    _say("## B. 고른 칼럼만 인용해 읽기")
    session = _open(target)
    plain = session.ask(target.alias_sql)
    names = _names(plain)
    _say(f"- B.고를 이름(A 의 별칭 keys 에 description 의 이름 가운데 다른 것을 더했다): {names}")
    for pair in target.quotes:
        label = f"인용 글자 {pair[0]} {pair[1]}"
        _try_names(session, label, target.alias_sql, [(n, _quoted(n, pair)) for n in names])
        every = ", ".join(f"q.{_quoted(str(column[0]), pair)}" for column in plain.described)
        shown = _pick(session, target.alias_sql, every)
        _say(f"- B.{label}: description 의 이름을 모두 인용해 한 번에 고르기({every}): {shown}")
    _try_tool_quote(session, target.alias_sql, names)
    try:
        odd = session.ask(target.odd_alias_sql)
    except Exception as error:
        _rollback_quietly(session)
        shown = f"안 된다({_first_line(error)})"
        _say(f"- B.인용 글자가 든 별칭을 붙인 SELECT({target.odd_alias_sql}): {shown}")
    else:
        described = [column[0] for column in odd.described]
        shown = f"된다, keys {list(odd.keys)}, description 의 이름 {described}"
        _say(f"- B.인용 글자가 든 별칭을 붙인 SELECT({target.odd_alias_sql}): {shown}")
        for pair in target.quotes:
            label = f"인용 글자 {pair[0]} {pair[1]}(이름 속의 닫는 글자는 두 번 적는다)"
            picks = [(name, _quoted(name, pair)) for name in _names(odd)]
            _try_names(session, label, target.odd_alias_sql, picks)
        _try_tool_quote(session, target.odd_alias_sql, _names(odd))
    session.close()


# ---- C. 키를 글자로 되돌려 한 건 읽기


def _wrap(sql: str, tail: str, columns: str = "q.*") -> str:
    """운영자의 SELECT 를 감싼다. 설계 때의 프로브와 같은 꼴이다."""
    return f"SELECT {columns} FROM (\n{sql}\n) q WHERE {tail}"


def _timed(session: Session, sql: str, params: Params) -> tuple[int, float, float]:
    """행 수, 첫 실행의 밀리초, 그 뒤 세 번의 가운데 밀리초."""
    started = time.perf_counter()
    count = len(session.ask(sql, params).rows)
    first = (time.perf_counter() - started) * 1000
    times: list[float] = []
    for _ in range(3):
        started = time.perf_counter()
        session.ask(sql, params)
        times.append((time.perf_counter() - started) * 1000)
    return count, first, statistics.median(times)


def _shown(session: Session, sql: str, params: Params, *, with_first: bool = False) -> str:
    try:
        count, first, middle = _timed(session, sql, params)
    except Exception as error:
        _rollback_quietly(session)
        return f"안 된다({_first_line(error)})"
    if with_first:
        return f"{count}행, 첫 실행 {first:.1f}밀리초, 그 뒤 세 번의 가운데 {middle:.1f}밀리초"
    return f"{count}행 {middle:.1f}밀리초"


def _key_ways(column: str, value: object) -> dict[str, object]:
    """받은 값 하나를 다시 넘기는 방법들. 라벨과 넘길 값이다."""
    if not isinstance(value, str):
        return {f"(가) 글자 {str(value)!r} 로": str(value), "(나) 받은 값 그대로": value}
    ways: dict[str, object] = {f"(가)=(나) 받은 글자 {value!r} 그대로": value}
    if value != value.rstrip():
        ways[f"(다) 끝 공백을 뗀 글자 {value.rstrip()!r} 로"] = value.rstrip()
    elif column == "id_char":
        ways[f"(다) 공백으로 8자를 채운 글자 {value.ljust(8)!r} 로"] = value.ljust(8)
    return ways


def _measure_keys(target: Target) -> None:
    _say("## C. 키를 글자로 되돌려 한 건 읽기(10만 행, 시간은 세 번의 가운데 값)")
    session = _open(target)
    scan = _wrap("SELECT id_int AS id, body FROM keyed", "q.body = :v")
    shown = _shown(session, scan, {"v": f"본문 {KEY}"})
    _say(f"- C.(견줄 값) 색인이 없는 칼럼(body)으로 한 건 찾기: {shown}")
    for label, column in target.ids:
        sql = f"SELECT {column} AS id, id_int AS n, body FROM keyed"
        try:
            value = session.ask(_wrap(sql, "q.n = :n", "q.id"), {"n": KEY}).rows[0][0]
        except Exception as error:
            _rollback_quietly(session)
            _say(f"- C.{label} 처음 받은 값: 받지 못했다({_first_line(error)})")
            continue
        _say(f"- C.{label} 처음 받은 값: {_kind(value)} {value!r}")
        for way, given in _key_ways(column, value).items():
            found = _shown(session, _wrap(sql, "q.id = :v"), {"v": given})
            _say(f"- C.{label} {way} 넘겨 q.id = :v: {found}")
    session.close()


# ---- D. ID 칼럼이 둘인 표

_SINGLE: Final = "SELECT id_int AS id, body FROM keyed"
_PAIRS: Final = "SELECT a, b, title FROM pairs"
_JOINED: Final = "SELECT p.id, p.title, t.tag FROM dup_posts p JOIN dup_tags t ON t.post_id = p.id"
# 감싼 바깥 SELECT 의 행 수를 자르는 문법. 이름, SELECT 바로 뒤에 붙는 글, 끝에 붙는 글이다.
_CUTS: Final = (
    ("LIMIT n", "", "LIMIT :size"),
    ("FETCH FIRST n ROWS ONLY", "", "FETCH FIRST :size ROWS ONLY"),
    ("OFFSET 0 ROWS FETCH NEXT n ROWS ONLY", "", "OFFSET 0 ROWS FETCH NEXT :size ROWS ONLY"),
    ("TOP (n)", "TOP (:size) ", ""),
)


def _pair_of(number: int) -> tuple[int, int]:
    return (number - 1) // BOARD + 1, (number - 1) % BOARD + 1


def _measure_batches(session: Session) -> None:
    """키 여럿을 한 SQL 문으로 묻는다. 열째마다 없는 키를 섞어 "아직 있는 키" 만 돌아오는지 본다."""
    for size in BATCHES:
        numbers = [KEY + index * 7 for index in range(size)]
        gone = [index % 10 == 9 for index in range(size)]
        there = size - sum(gone)
        marked = list(zip(numbers, gone, strict=True))
        ids = [number + 1_000_000 if lost else number for number, lost in marked]
        places = ", ".join(f":v{index}" for index in range(size))
        many = f"SELECT q.id FROM (\n{_SINGLE}\n) q WHERE q.id IN ({places})"
        found = [(_pair_of(number), lost) for number, lost in marked]
        pairs = [(a, b + 5_000) if lost else (a, b) for (a, b), lost in found]
        terms = " OR ".join(f"(q.a = :a{index} AND q.b = :b{index})" for index in range(size))
        both = f"SELECT q.a, q.b FROM (\n{_PAIRS}\n) q WHERE {terms}"
        for kind, convert in (("받은 값 그대로", int), ("글자로", str)):
            one: dict[str, object] = {f"v{i}": convert(value) for i, value in enumerate(ids)}
            two: dict[str, object] = {}
            for index, (a, b) in enumerate(pairs):
                two |= {f"a{index}": convert(a), f"b{index}": convert(b)}
            head = f"키 {size}개(그 가운데 있는 키 {there}개)를 {kind} 넘겨"
            shown = _shown(session, many, one, with_first=True)
            _say(f"- D2.ID 하나, {head} q.id IN (…): {shown}")
            shown = _shown(session, both, two, with_first=True)
            _say(f"- D2.ID 둘, {head} (q.a = … AND q.b = …) OR …: {shown}")


def _walk(session: Session, first: str, following: str, names: Sequence[str]) -> tuple[int, int]:
    """쪽을 끝까지 넘긴다. 받은 행 수와 보낸 SQL 문의 수를 낸다."""
    count, statements = 0, 1
    part = session.ask(first, {"size": PAGE}).rows
    while part:
        count += len(part)
        last = dict(zip(names, part[-1], strict=False)) | {"size": PAGE}
        part = session.ask(following, last).rows
        statements += 1
    return count, statements


def _page_through(session: Session, first: str, following: str, names: Sequence[str]) -> str:
    started = time.perf_counter()
    try:
        count, statements = _walk(session, first, following, names)
    except Exception as error:
        _rollback_quietly(session)
        return f"안 된다({_first_line(error)})"
    return f"{count}행, SQL 문 {statements}번, 전체 {time.perf_counter() - started:.2f}초"


def _measure_pages(target: Target, session: Session) -> None:
    for label, head, tail in _CUTS:
        sql = f"SELECT {head}q.id FROM (\n{_SINGLE}\n) q ORDER BY q.id {tail}"
        shown = _shown(session, sql, {"size": PAGE})
        _say(f"- D3.감싼 바깥 SELECT 의 행 수를 {label} 로 자르기: {shown}")
    tail = target.page_tail
    single = f"SELECT q.id FROM (\n{_SINGLE}\n) q"
    shown = _page_through(
        session,
        f"{single} ORDER BY q.id {tail}",
        f"{single} WHERE q.id > :id ORDER BY q.id {tail}",
        ("id",),
    )
    _say(f"- D3.(견줄 값) ID 하나인 표를 q.id > :id 로 {PAGE}행씩: {shown}")
    pairs = f"SELECT q.a, q.b FROM (\n{_PAIRS}\n) q"
    order = f"ORDER BY q.a, q.b {tail}"
    forms = {
        "행값 비교 (q.a, q.b) > (:a, :b)": "(q.a, q.b) > (:a, :b)",
        "풀어 쓴 q.a > :a OR (q.a = :a AND q.b > :b)": "q.a > :a OR (q.a = :a AND q.b > :b)",
        "풀어 쓰고 앞에 q.a >= :a 를 둔 q.a >= :a AND (q.a > :a OR q.b > :b)": (
            "q.a >= :a AND (q.a > :a OR q.b > :b)"
        ),
    }
    for label, condition in forms.items():
        following = f"{pairs} WHERE {condition} {order}"
        shown = _page_through(session, f"{pairs} {order}", following, ("a", "b"))
        _say(f"- D3.ID 둘인 표를 {label} 로 {PAGE}행씩: {shown}")


def _ids(session: Session, sql: str, params: Params) -> list[int]:
    return [int(str(row[0])) for row in session.ask(sql, params).rows]


def _measure_boundary(target: Target, session: Session) -> None:
    """같은 ID 의 행이 둘인 SELECT 를, 그 두 행이 쪽의 경계에 걸리는 쪽 크기(5)로 나눠 받는다."""
    head = f"SELECT q.id FROM (\n{_JOINED}\n) q"
    tail = f"ORDER BY q.id {target.page_tail}"
    _say(f"- D4.같은 ID 가 둘 나오는 SELECT 가 내는 ID 전부: {_ids(session, head, {})}")
    ways = (("마지막 ID 다음부터(q.id > :id)", ">"), ("마지막 ID 부터(q.id >= :id)", ">="))
    for label, operator in ways:
        pages: list[list[int]] = []
        part = _ids(session, f"{head} {tail}", {"size": 5})
        while part and len(pages) < 6:
            pages.append(part)
            if set(part) == {part[-1]}:
                break
            following = f"{head} WHERE q.id {operator} :id {tail}"
            part = _ids(session, following, {"id": part[-1], "size": 5})
        counts = [page.count(5) for page in pages]
        shown = f"쪽마다 받은 ID {pages}, 쪽마다 ID 5 가 나온 횟수 {counts}"
        _say(f"- D4.{label} 쪽 크기 5 로 받기: {shown}")


def _measure_pairs(target: Target) -> None:
    _say("## D. ID 칼럼이 둘인 표(10만 행, 기본 키가 (a, b))")
    session = _open(target)
    a, b = _pair_of(KEY)
    one = _wrap(_PAIRS, "q.a = :a AND q.b = :b")
    shown = _shown(session, one, {"a": a, "b": b})
    _say(f"- D1.한 건 읽기 q.a = :a AND q.b = :b(받은 값 그대로, a={a}, b={b}): {shown}")
    shown = _shown(session, one, {"a": str(a), "b": str(b)})
    _say(f"- D1.한 건 읽기 q.a = :a AND q.b = :b(글자로): {shown}")
    _measure_batches(session)
    _measure_pages(target, session)
    _measure_boundary(target, session)
    session.close()


# ---- E. 문장 여럿을 한 번에 보내기


@dataclass(frozen=True, slots=True)
class Way:
    """문장 여럿을 보내 볼 접속 방법 하나. `extra` 는 `_open` 에 넘기는 인자다."""

    label: str
    extra: tuple[tuple[str, object], ...] = ()
    stream: bool = False


_DEFAULT_WAY: Final = Way("기본 설정")
WAYS: Final[dict[str, tuple[Way, ...]]] = {
    "postgresql": (
        _DEFAULT_WAY,
        Way("접속 인자 prepare_threshold=0", (("prepare_threshold", 0),)),
        Way("끊어 받기(실행 옵션 stream_results=True)", stream=True),
    ),
    "odbc": (
        _DEFAULT_WAY,
        Way(
            f"끊어 받기(접속 문자열 UseDeclareFetch=1;Fetch={PAGE})",
            (("UseDeclareFetch", 1), ("Fetch", PAGE)),
        ),
        Way("접속 문자열 UseServerSidePrepare=1", (("UseServerSidePrepare", 1),)),
        Way("접속 문자열 UseServerSidePrepare=0", (("UseServerSidePrepare", 0),)),
    ),
}


def _multi_texts(target: Target, table: str) -> list[tuple[str, str, str, Params]]:
    """보낼 글. 라벨, 만들려는 표의 이름, SQL, 넘길 값이다. 표 이름은 글마다 다르다."""
    one = target.one
    texts: list[tuple[str, str, str, Params]] = [
        (
            "(1) SELECT 뒤에 CREATE TABLE",
            f"{table}_1",
            f"{one}; CREATE TABLE {table}_1 (i INT)",
            {},
        ),
        (
            "(1') (1)의 끝에 COMMIT",
            f"{table}_1c",
            f"{one}; CREATE TABLE {table}_1c (i INT); COMMIT",
            {},
        ),
    ]
    for case, tail, params in (("2", "", {}), ("3", " WHERE q.id = :v", {"v": 1})):
        name = f"{table}_{case}"
        written = f"{one}) q; CREATE TABLE {name} (i INT); SELECT * FROM ({one}"
        label = "(2) 감싸기를 빠져나가는 글" if case == "2" else "(3) (2)에 WHERE q.id = :v 와 값"
        texts.append((label, name, f"SELECT q.* FROM ({written}\n) q{tail}", params))
    if target.name == "oracle":
        block = f"BEGIN EXECUTE IMMEDIATE 'CREATE TABLE {table}_4 (i INT)'; END;"
        texts.append(("(4) PL/SQL 블록", f"{table}_4", block, {}))
    return texts


def _exists(target: Target, session: Session, table: str) -> bool:
    return int(str(session.ask(target.exists_sql.format(name=table)).rows[0][0])) > 0


def _drop_if_left(target: Target, table: str) -> bool:
    """새 접속에서 그 표가 있는지 보고, 있으면 지운다. 있었는지를 낸다."""
    checker = _open(target)
    left = _exists(target, checker, table)
    if left:
        checker.send(f"DROP TABLE {table}")
        checker.commit()
    checker.close()
    return left


def _try_multi(target: Target, way: Way, text_of: tuple[str, str, str, Params]) -> None:
    label, table, sql, params = text_of
    session = _open(target, dict(way.extra))
    try:
        session.ask(sql, params, stream=way.stream)
    except Exception as error:
        ran = f"오류({_first_line(error)})"
        _rollback_quietly(session)
    else:
        ran = "오류 없이 돌았다"
    try:
        seen = "보인다" if _exists(target, session, table) else "보이지 않는다"
    except Exception as error:
        seen = f"보이는지 확인하지 못했다({_first_line(error)})"
    _close_quietly(session)
    after = "남았다" if _drop_if_left(target, table) else "없다"
    _say(
        f"- E.{way.label}, {label}: {ran}. 같은 접속에서 그 표가 {seen}."
        f" 커밋하지 않고 접속을 닫은 뒤 다른 접속에서 보면 {after}"
    )


def _measure_multi(target: Target) -> None:
    _say("## E. 문장 여럿을 한 번에 보내기(쓰기 권한이 있는 계정, 읽기 전용 트랜잭션 없음)")
    for number, way in enumerate(WAYS.get(target.name, (_DEFAULT_WAY,))):
        for text_of in _multi_texts(target, f"e_{target.name}_{number}"):
            _say(f"- E.보낸 글 {text_of[0]}: {text_of[2]!r}")
            _try_multi(target, way, text_of)


# ---- F. pymssql 의 제한이 접속마다 따로 걸리는지

_KEPT: Final[list[socket.socket]] = []
# 접속 둘을 어떤 차례로 부를지. 라벨과, 접속마다의 (접속 제한 초, 시작을 늦추는 초)다.
_SHORT_FIRST: Final = ((3, 0), (8, 0))
_LONG_FIRST: Final = ((8, 0), (3, 0))
# 둘을 함께 시작하는 경우는 스레드가 맞물리는 차례에 따라 달라질 수 있어 여섯 번 본다. 앞의 셋은
# 제한 3초인 접속의 스레드를, 뒤의 셋은 제한 8초인 접속의 스레드를 먼저 띄운다.
LOGIN_PLANS: Final = (
    ("제한 3초인 접속 하나만", ((3, 0),)),
    ("제한 8초인 접속 하나만", ((8, 0),)),
    *((f"제한 3초와 8초인 접속 둘을 함께 시작({n}번째)", _SHORT_FIRST) for n in (1, 2, 3)),
    *((f"제한 8초와 3초인 접속 둘을 함께 시작({n}번째)", _LONG_FIRST) for n in (4, 5, 6)),
    ("제한 8초인 접속을 먼저, 1초 뒤에 제한 3초인 접속", ((8, 0), (3, 1))),
    ("제한 3초인 접속을 먼저, 1초 뒤에 제한 8초인 접속", ((3, 0), (8, 1))),
)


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
    return "접속된다"


def _login_attempt(address: Address, index: int, limit: int, delay: int) -> None:
    import pymssql  # `odbc` 대상의 이미지에는 pymssql 이 없다.

    time.sleep(delay)
    started = time.perf_counter()
    try:
        pymssql.connect(
            server=address[0], port=str(address[1]), user="sa", password="-", login_timeout=limit
        )
    except Exception as error:
        shown = _first_line(error)
    else:
        shown = "접속됐다"
    _say(f"{index}\t{time.perf_counter() - started:.2f}\t{shown}")


def _login_child(address: Address, plan: str) -> None:
    """새 프로세스에서 스레드마다 접속 하나를 부른다. `plan` 은 `제한:늦춤,제한:늦춤` 꼴이다. 돌아온
    접속마다 차례 번호, 부른 뒤 돌아오기까지의 초, 결과를 탭으로 갈라 한 줄씩 찍는다."""
    threads: list[threading.Thread] = []
    for index, item in enumerate(plan.split(",")):
        limit, delay = item.split(":")
        arguments = (address, index, int(limit), int(delay))
        threads.append(threading.Thread(target=_login_attempt, args=arguments))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def _measure_logins() -> None:
    import pymssql  # `odbc` 대상의 이미지에는 pymssql 이 없다.

    _say(
        "## F. pymssql 의 접속 제한(login_timeout)이 접속마다 따로 걸리는지(소켓으로 흉내 낸 서버)"
    )
    _say(f"- F.드라이버: pymssql {version('pymssql')}, 그 안의 FreeTDS: {pymssql.get_dbversion()}")
    try:
        signature = str(inspect.signature(pymssql.connect))
    except (TypeError, ValueError) as error:
        signature = f"읽지 못했다({_first_line(error)})"
    _say(f"- F.inspect.signature(pymssql.connect): {signature}")
    mute, full = _mute_server(), _full_server()
    _say(f"- F.(흉내 확인) 접속 요청을 버리는 서버에 보통 소켓으로 붙기: {_plain_connect(full)}")
    _say(
        f"- F.(흉내 확인) 접속은 받고 답하지 않는 서버에 보통 소켓으로 붙기: {_plain_connect(mute)}"
    )
    running: list[tuple[str, tuple[tuple[int, int], ...], subprocess.Popen[str]]] = []
    servers = (("접속 요청을 버리는 서버", full), ("접속은 받고 답하지 않는 서버", mute))
    for kind, (host, port) in servers:
        for label, plan in LOGIN_PLANS:
            command = [sys.executable, __file__, "login-child", "--host", host, "--port", str(port)]
            command += ["--plan", ",".join(f"{limit}:{delay}" for limit, delay in plan)]
            child = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )
            running.append((f"{kind}, {label}", plan, child))
    deadline = time.monotonic() + LOGIN_WAIT
    for label, plan, child in running:
        try:
            out, err = child.communicate(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            child.kill()
            out, err = child.communicate()
        returned = dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)
        for index, (limit, delay) in enumerate(plan):
            if str(index) in returned:
                spent, _, result = returned[str(index)].partition("\t")
                shown = f"부른 뒤 {spent}초에 돌아왔다({result})"
            else:
                shown = f"재기 시작한 지 {LOGIN_WAIT:.0f}초까지 돌아오지 않았다"
            _say(f"- F.{label}: 제한 {limit}초인 접속(재기 시작한 지 {delay}초에 불렀다)은 {shown}")
        if err.strip():
            _say(f"  (자식 프로세스의 오류 출력: {err.strip()[-300:]})")


def _timed_call(call: Callable[[], object], results: dict[int, str], index: int) -> None:
    started = time.perf_counter()
    try:
        call()
    except Exception as error:
        shown = f"끊겼다({_first_line(error)})"
    else:
        shown = "끝까지 돌았다"
    results[index] = f"{time.perf_counter() - started:.2f}초 뒤 {shown}"


def _measure_statement_limits(target: Target) -> None:
    """접속 둘에 SQL 문의 제한을 다르게 주고 4초 걸리는 문장을 함께 돌린다."""
    import pymssql  # `odbc` 대상의 이미지에는 pymssql 이 없다.

    _say("## F2. pymssql 의 SQL 문 제한(timeout)이 접속마다 따로 걸리는지(진짜 SQL Server)")
    server = SERVERS[target.server]
    orders = (
        ("제한 6초인 접속을 먼저 열고 제한 2초인 접속을 나중에 열어", (6, 2)),
        ("제한 2초인 접속을 먼저 열고 제한 6초인 접속을 나중에 열어", (2, 6)),
    )
    for label, limits in orders:
        results: dict[int, str] = {}
        threads: list[threading.Thread] = []
        for index, limit in enumerate(limits):
            connection = pymssql.connect(
                server=server.host,
                port=str(server.port),
                user=server.user,
                password=_password(),
                database=server.database,
                timeout=limit,
                login_timeout=10,
            )
            call = partial(connection.cursor().execute, "WAITFOR DELAY '00:00:04'")
            threads.append(threading.Thread(target=_timed_call, args=(call, results, index)))
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        for index, limit in enumerate(limits):
            shown = f"제한 {limit}초인 접속은 {results[index]}"
            _say(f"- F2.{label} 4초 걸리는 문장을 두 접속에서 함께 돌리기: {shown}")


# ---- G. 암호화만 하는 접속

_POSTGRESQL_TLS: Final = "SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
_MYSQL_TLS: Final = (
    "SHOW SESSION STATUS WHERE Variable_name IN ('Ssl_cipher', 'Ssl_version')",
    "SHOW GLOBAL VARIABLES WHERE Variable_name IN"
    " ('have_ssl', 'ssl_cert', 'ssl_key', 'ssl_ca', 'require_secure_transport')",
)
# 접속이 암호화됐는지 서버에 묻는 SQL 과, 서버의 TLS 설정을 보이는 SQL.
TLS_CHECKS: Final = {
    "postgresql": (_POSTGRESQL_TLS, "SELECT name, setting FROM pg_settings WHERE name = 'ssl'"),
    "odbc": (_POSTGRESQL_TLS, "SELECT name, setting FROM pg_settings WHERE name = 'ssl'"),
    "mariadb": _MYSQL_TLS,
    "mysql": _MYSQL_TLS,
    "sqlserver": (
        "SELECT encrypt_option FROM sys.dm_exec_connections WHERE session_id = @@SPID",
        "EXEC sp_readerrorlog 0, 1, N'certificate'",
    ),
}


def _tls_ways(name: str) -> list[tuple[str, dict[str, object]]]:
    """붙는 방법마다의 라벨(쓴 인자의 이름과 값)과 `_open` 에 넘길 인자."""
    if name == "postgresql":
        return [
            ("접속 인자 없음(libpq 의 기본값은 sslmode=prefer)", {}),
            ("접속 인자 sslmode='require'", {"sslmode": "require"}),
            ("접속 인자 sslmode='disable'", {"sslmode": "disable"}),
        ]
    if name == "odbc":
        return [
            ("접속 문자열에 더한 것 없음", {}),
            ("접속 문자열 SSLmode=require", {"SSLmode": "require"}),
            ("접속 문자열 SSLmode=disable", {"SSLmode": "disable"}),
        ]
    if name in ("mariadb", "mysql"):
        unchecked = ssl.create_default_context()
        unchecked.check_hostname = False
        unchecked.verify_mode = ssl.CERT_NONE
        label = (
            "접속 인자 ssl=<ssl.create_default_context() 가 낸 SSLContext 에"
            " check_hostname=False, verify_mode=ssl.CERT_NONE 을 준 것>"
        )
        return [
            ("접속 인자 없음", {}),
            (label, {"ssl": unchecked}),
            ("접속 인자 ssl={'verify_mode': 'none'}", {"ssl": {"verify_mode": "none"}}),
            ("접속 인자 ssl_disabled=True", {"ssl_disabled": True}),
        ]
    return [
        ("접속 인자 없음", {}),
        ("접속 인자 encryption='require'", {"encryption": "require"}),
        ("접속 인자 encryption='off'", {"encryption": "off"}),
    ]


def _measure_tls(target: Target) -> None:
    _say("## G. 암호화만 하는 접속(서버의 인증서는 확인하지 않는다)")
    check, setting = TLS_CHECKS[target.name]
    session = _open(target)
    try:
        _say(f"- G.서버의 설정({setting}): {session.ask(setting).rows}")
    except Exception as error:
        _say(f"- G.서버의 설정({setting}): 읽지 못했다({_first_line(error)})")
    _close_quietly(session)
    for label, extra in _tls_ways(target.name):
        try:
            session = _open(target, extra)
            shown = f"붙었다. {check} 의 답 {session.ask(check).rows}"
            session.close()
        except Exception as error:
            shown = f"붙지 못했다({_first_line(error)})"
        _say(f"- G.{label}: {shown}")


# ---- H. 폴더로 등록한 ODBC 드라이버

DRIVER_NAME: Final = "pg-test"
# 드라이버가 기대는 라이브러리 가운데 폴더에 복사하지 않는 것. C 라이브러리와 unixODBC 의 것이다.
_KEPT_LIBRARIES: Final = (
    *("libc.", "libm.", "libdl.", "libpthread.", "librt.", "libresolv."),
    *("libodbc", "libltdl"),
)


def _fill_drivers(folder: Path) -> None:
    """apt 로 깐 PostgreSQL 의 ODBC 드라이버를 빈 폴더에 복사하고 그 폴더에 `odbcinst.ini` 를 쓴다.
    드라이버가 기대는 라이브러리는 그 폴더의 `lib/` 에 따로 복사한다."""
    _say("## H0. 드라이버 파일을 폴더에 넣기")
    driver = sorted(Path("/usr/lib").glob("*/odbc/psqlodbcw.so"))[0]
    _say(f"- H0.apt 가 깐 드라이버 파일: {driver}({driver.stat().st_size}바이트)")
    listed = subprocess.run(["ldd", str(driver)], capture_output=True, text=True, check=True)
    needs = [line.split() for line in listed.stdout.splitlines() if "=>" in line]
    names = [need[0] for need in needs]
    _say(f"- H0.그 파일이 기대는 공유 라이브러리(ldd 가 낸 것) {len(names)}개: {names}")
    shutil.copy(driver, folder / driver.name)
    (folder / "lib").mkdir(exist_ok=True)
    copied = [need for need in needs if not need[0].startswith(_KEPT_LIBRARIES)]
    for need in copied:
        shutil.copy(need[2], folder / "lib" / need[0])
    shown = [need[0] for need in copied]
    _say(f"- H0.그 가운데 폴더의 lib/ 에 복사한 것 {len(shown)}개: {shown}")
    kept = [name for name in names if name not in shown]
    _say(f"- H0.복사하지 않은 것(C 라이브러리와 unixODBC 의 것) {len(kept)}개: {kept}")
    written = f"[{DRIVER_NAME}]\nDescription=dbs-spec\nDriver={folder / driver.name}\n"
    (folder / "odbcinst.ini").write_text(written, encoding="utf-8")
    _say(f"- H0.손으로 쓴 {folder / 'odbcinst.ini'} 의 글: {written!r}")


type Parts = Sequence[tuple[str, object]]


def _odbc_text(parts: Parts, *, masked: bool = False) -> str:
    """접속 문자열. `masked` 면 진짜 비밀번호를 가리고, 출력에는 그 꼴만 찍는다."""
    hidden = _password()
    shown = [(key, "(비밀번호)" if masked and value == hidden else value) for key, value in parts]
    return ";".join(f"{key}={value}" for key, value in shown)


def _odbc_try(parts: Parts) -> str:
    import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

    try:
        connection = pyodbc.connect(_odbc_text(parts), timeout=5)
    except Exception as error:
        return f"붙지 못했다({_first_line(error)})"
    row = connection.cursor().execute("SELECT current_database(), current_user").fetchone()
    connection.close()
    return f"붙었다(current_database 와 current_user 는 {tuple(row) if row else None})"


def _folder_parts(driver: str) -> list[tuple[str, object]]:
    server = SERVERS["postgresql"]
    return [
        ("DRIVER", driver),
        ("SERVER", server.host),
        ("PORT", server.port),
        ("DATABASE", server.database),
        ("UID", server.user),
        ("PWD", _password()),
    ]


def _measure_twice(base: Parts) -> None:
    """접속 문자열에 같은 이름(또는 같은 뜻의 다른 이름)을 두 번 적어 어느 값이 쓰이는지 본다.
    맞는 값과 틀린 값을 앞뒤로 바꿔 가며 적는다."""
    host = SERVERS["postgresql"].host
    pairs = (
        ("DATABASE", "DATABASE", "probe", "postgres"),
        ("SERVER", "SERVER", host, "127.0.0.1"),
        ("PWD", "PWD", _password(), "wrong-password"),
        ("UID", "UID", "probe", "nobody"),
        ("DRIVER", "DRIVER", f"{{{DRIVER_NAME}}}", "{no-such-driver}"),
        ("DATABASE", "database", "probe", "postgres"),
        ("SERVER", "Servername", host, "127.0.0.1"),
        ("UID", "Username", "probe", "nobody"),
        ("PWD", "Password", _password(), "wrong-password"),
    )
    for key, other_key, good, other in pairs:
        rest = [(name, value) for name, value in base if name != key]
        for parts in (
            [(key, good), *rest, (other_key, other)],
            [(other_key, other), *rest, (key, good)],
        ):
            shown = _odbc_text(parts, masked=True)
            _say(f"- H3.{key} 와 {other_key} 를 함께 적기({shown}): {_odbc_try(parts)}")


def _measure_driver_folder(part: str) -> None:
    import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

    _say("## H. 폴더로 등록한 ODBC 드라이버")
    folder = Path(os.environ.get("ODBCSYSINI", ""))
    paths = os.environ.get("LD_LIBRARY_PATH")
    _say(f"- H1.환경 변수: ODBCSYSINI={str(folder)!r}, LD_LIBRARY_PATH={paths!r}")
    try:
        (folder / "write-test").write_text("x", encoding="utf-8")
        (folder / "write-test").unlink()
    except OSError as error:
        writable = f"쓸 수 없다({_first_line(error)})"
    else:
        writable = "쓸 수 있다"
    inside = sorted(path.name for path in folder.iterdir())
    _say(f"- H1.폴더 {folder} 에 든 것: {inside}. 그 폴더에 {writable}")
    system = configparser.ConfigParser()
    found = system.read("/etc/odbcinst.ini", encoding="utf-8")
    names = system.sections() if found else "파일이 없다"
    _say(f"- H1.시스템의 /etc/odbcinst.ini 에 적힌 드라이버 이름: {names}")
    _say(f"- H1.pyodbc.drivers(): {pyodbc.drivers()}")
    file = folder / "psqlodbcw.so"
    ways = (
        ("H1", "DRIVER 에 폴더의 odbcinst.ini 에 적은 이름을 적어", f"{{{DRIVER_NAME}}}"),
        ("H1", "DRIVER 에 시스템의 odbcinst.ini 에 있던 이름을 적어", "{PostgreSQL Unicode}"),
        ("H2", "DRIVER 에 드라이버 파일의 절대 경로를 적어", str(file)),
        ("H2", "DRIVER 에 중괄호로 감싼 절대 경로를 적어", f"{{{file}}}"),
    )
    for section, label, driver in ways:
        parts = _folder_parts(driver)
        shown = _odbc_text(parts, masked=True)
        _say(f"- {section}.{label} 붙기({shown}): {_odbc_try(parts)}")
    if part == "main":
        _measure_twice(_folder_parts(f"{{{DRIVER_NAME}}}"))


# ---- I. MySQL 과 MariaDB 를 가르는 것

# 제한(2초)보다 훨씬 오래 도는 SELECT. 3,000행과 10만 행을 곱해 3억 쌍을 센다.
_HEAVY_SQL: Final = (
    "SELECT COUNT(*) FROM keyed a JOIN keyed b ON MOD(a.id_int + b.id_int, 7) = 3"
    " WHERE a.id_int <= 3000"
)
# 끊어 받는 목록. 본문 300자를 붙여 행을 키운다. 행이 작으면 서버가 목록 거의 전부를 네트워크의
# 버퍼에 써 두고 끝나서, 받는 쪽이 오래 걸려도 제한에 걸리는 것이 늦게 보인다.
_LIST_SQL: Final = "SELECT id_int, REPEAT('x', 300) AS body FROM keyed ORDER BY id_int"
# SQL 문의 제한 2초를 세션에 거는 문장. MySQL 은 밀리초, MariaDB 는 초다.
_LIMIT_SETTINGS: Final = {
    "mysql": "SET SESSION max_execution_time = 2000",
    "mariadb": "SET SESSION max_statement_time = 2",
}
_READ_ONLY: Final = "SET SESSION TRANSACTION READ ONLY"


class _NoCryptography(importlib.abc.MetaPathFinder):
    """`cryptography` 꾸러미가 깔리지 않은 것처럼 import 를 막는다. 이 이미지에는 oracledb 가
    기대는 것으로 깔려 있어서, 없을 때의 오류를 보려면 막아야 한다."""

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> None:
        del path, target
        if fullname.partition(".")[0] == "cryptography":
            raise ModuleNotFoundError(f"No module named {fullname!r}", name=fullname)


def _run_timed(session: Session, sql: str) -> str:
    started = time.perf_counter()
    try:
        rows = session.ask(sql).rows
    except Exception as error:
        shown = f"끊겼다({_first_line(error)})"
        _rollback_quietly(session)
    else:
        shown = f"오류 없이 끝났다(받은 값 {rows[:1]})"
    return f"{time.perf_counter() - started:.2f}초 뒤 {shown}"


def _measure_family_names(target: Target) -> None:
    session = _open(target)
    for sql in ("SELECT VERSION()", "SELECT @@version_comment"):
        _say(f"- I1.{sql}: {session.ask(sql).rows[0][0]!r}")
    session.close()
    for driver in ("mysql+pymysql", "mariadb+pymysql"):
        engine = _engine(target.server, driver=driver)
        try:
            with engine.connect():
                dialect = engine.dialect
                mariadb = getattr(dialect, "is_mariadb", None)
                shown = (
                    f"붙었다(dialect.name={dialect.name!r}, is_mariadb={mariadb!r},"
                    f" server_version_info={dialect.server_version_info!r})"
                )
        except Exception as error:
            shown = f"붙지 못했다({_first_line(error)})"
        _say(f"- I1.SQLAlchemy 의 방언 {driver} 로 이 서버에 붙기: {shown}")


def _measure_family_limits(target: Target) -> None:
    own = _LIMIT_SETTINGS[target.name]
    for name, setting in _LIMIT_SETTINGS.items():
        session = _open(target)
        try:
            session.send(setting)
        except Exception as error:
            shown = f"안 된다({_first_line(error)})"
        else:
            shown = "된다"
        _say(f"- I2.SQL 문의 제한을 거는 문장({name} 의 이름) {setting}: {shown}")
        _close_quietly(session)
    session = _open(target)
    session.send(own)
    shown = _run_timed(session, "SELECT SLEEP(10)")
    _say(f"- I2.제한 2초를 건 접속({own})에서 SELECT SLEEP(10): {shown}")
    _say(f"- I2.같은 접속에서 무거운 SELECT({_HEAVY_SQL}): {_run_timed(session, _HEAVY_SQL)}")
    shown = _run_timed(session, "SELECT COUNT(*) FROM samples")
    _say(f"- I2.그 뒤 같은 접속으로 다음 SQL 문(SELECT COUNT(*) FROM samples): {shown}")
    _close_quietly(session)
    reader = AlchemySession(_engine(target.server))
    reader.send(own)
    started = time.perf_counter()
    count, ended = reader.read_slowly(_LIST_SQL, 0.06)
    spent = time.perf_counter() - started
    label = "제한(2초)보다 오래 끊어 받는 목록(1,000행을 받을 때마다 0.06초를 쉰다)"
    _say(f"- I2.{label}: {spent:.2f}초 동안 {count}행, {ended}")
    _close_quietly(reader)
    if target.name == "mysql":
        hinted = f"SELECT /*+ MAX_EXECUTION_TIME(2000) */ q.* FROM (\n{_HEAVY_SQL}\n) q"
        session = _open(target)
        shown = _run_timed(session, hinted)
        _say(f"- I2.세션 설정 없이 감싼 바깥 SELECT 에 힌트를 적기({hinted!r}): {shown}")
        _close_quietly(session)


def _measure_family_read_only(target: Target) -> None:
    for number, setting in enumerate((None, _READ_ONLY)):
        table = f"made_{target.name}_{number}"
        writes = (
            ("행 고치기", "UPDATE dup_posts SET title = title WHERE id = 1"),
            ("표 만들기", f"CREATE TABLE {table} (id INTEGER)"),
        )
        for what, sql in writes:
            session = _open(target)
            if setting is not None:
                session.send(setting)
            try:
                session.send(sql)
            except Exception as error:
                shown = f"막혔다({_first_line(error)})"
            else:
                shown = "써졌다"
            _rollback_quietly(session)
            _close_quietly(session)
            if what == "표 만들기":
                left = "남았다" if _drop_if_left(target, table) else "없다"
                shown += f". 다른 접속에서 보면 그 표가 {left}"
            label = "설정 없음" if setting is None else f"{setting} 뒤"
            _say(f"- I3.쓸 수 있는 계정, {label}, {what}({sql}): {shown}")


def _auth_child(user: str, mode: str, *, block: bool) -> None:
    """새 프로세스에서 MySQL 에 한 번 붙어 본다. 결과를 한 줄로 찍는다."""
    if block:
        sys.meta_path.insert(0, _NoCryptography())
    try:
        importlib.import_module("cryptography")
    except ImportError:
        package = "없다(import 를 막았다)"
    else:
        package = "있다"
    extra: dict[str, object] = {"ssl_disabled": True} if mode == "plain" else {}
    try:
        session = AlchemySession(_engine("mysql", extra, user=user, database=""))
        rows = session.ask("SHOW SESSION STATUS LIKE 'Ssl_cipher'").rows
        session.close()
    except Exception as error:
        shown = f"붙지 못했다({_first_line(error)})"
    else:
        shown = f"붙었다(Ssl_cipher 는 {rows[0][1]!r})"
    _say(f"cryptography 꾸러미가 {package}. {shown}")


def _auth_attempt(user: str, mode: str, *, block: bool) -> str:
    command = [sys.executable, __file__, "auth-child", "--user", user, "--mode", mode]
    if block:
        command.append("--block-cryptography")
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    return done.stdout.strip() or f"자식 프로세스가 답 없이 끝났다({done.stderr.strip()[-300:]})"


def _measure_mysql_logins() -> None:
    """MySQL 의 기본 인증 방식으로 붙는 데 암호화 접속이나 `cryptography` 꾸러미가 필요한지 본다.
    한 번도 붙은 적 없는 계정이어야 하므로 root 로 계정을 새로 만든다."""
    root = AlchemySession(_engine("mysql", user="root", database="mysql", autocommit=True))
    policy = root.ask("SELECT @@authentication_policy").rows[0][0]
    _say(f"- I5.SELECT @@authentication_policy: {policy!r}")
    for user in ("dbs_a", "dbs_b"):
        root.send(f"CREATE USER '{user}'@'%' IDENTIFIED BY '{_password()}'")
    listed = "SELECT user, host, plugin FROM mysql.user WHERE user IN ('probe', 'dbs_a', 'dbs_b')"
    _say(f"- I5.계정마다의 인증 방식({listed}): {root.ask(listed + ' ORDER BY user').rows}")
    plain = "암호화를 끈 접속(접속 인자 ssl_disabled=True)"
    attempts = (
        (f"한 번도 붙은 적 없는 계정 dbs_a, {plain}", "dbs_a", "plain", False),
        (f"한 번도 붙은 적 없는 계정 dbs_b, {plain}", "dbs_b", "plain", True),
        ("같은 계정 dbs_b, 접속 인자 없음", "dbs_b", "default", True),
        (f"그 뒤 같은 계정 dbs_b, {plain}", "dbs_b", "plain", True),
    )
    for label, user, mode, block in attempts:
        _say(f"- I5.{label}: {_auth_attempt(user, mode, block=block)}")
    root.send("FLUSH PRIVILEGES")
    shown = _auth_attempt("dbs_b", "plain", block=True)
    _say(f"- I5.root 가 FLUSH PRIVILEGES 를 한 뒤 같은 계정 dbs_b, {plain}: {shown}")
    root.close()


def _measure_family(target: Target) -> None:
    _say("## I. MySQL 과 MariaDB 를 가르는 것")
    _measure_family_names(target)
    _measure_family_limits(target)
    _measure_family_read_only(target)
    if target.name == "mysql":
        _measure_mysql_logins()


# ---- J. 운영자의 SELECT 에 드라이버가 자리표로 읽을 만한 글자가 있을 때

# 라벨, 운영자의 SELECT, 그 SELECT 가 내는 행 수, ID 차례로 첫 행의 값을 글자로 적은 것이다. 감싸서
# ID 1 인 행만 고르면 어느 것이나 그 첫 행 하나가 나와야 한다.
_MARK_CASES: Final = (
    ("퍼센트", "SELECT id, title FROM marks WHERE title LIKE '공%'", 2, ("1", "공지 하나")),
    (
        "콜론 뒤 숫자(콜론 앞이 숫자)",
        "SELECT id, title FROM marks WHERE hhmm = '12:30'",
        2,
        ("1", "공지 하나"),
    ),
    (
        "콜론 뒤 숫자(콜론 앞이 따옴표)",
        "SELECT id, title FROM marks WHERE doc = '{\"a\":1}'",
        2,
        ("1", "공지 하나"),
    ),
    (
        "콜론 뒤 글자",
        "SELECT id, title FROM marks WHERE doc <> '{\"a\":true}'",
        3,
        ("1", "공지 하나"),
    ),
    ("물음표", "SELECT id, title FROM marks WHERE ask = '무엇?'", 2, ("1", "공지 하나")),
    (
        "칼럼에 넷을 모두",
        "SELECT id, '100%' AS c1, '12:30' AS c2, '{\"a\":1}' AS c3, '무엇?' AS c4 FROM marks",
        3,
        ("1", "100%", "12:30", '{"a":1}', "무엇?"),
    ),
)
_CAST_CASE: Final = (
    "PostgreSQL 의 캐스트(::text)",
    "SELECT id, id::text AS id_text FROM marks WHERE id::text <> '9'",
    3,
    ("1", "1"),
)
# 드라이버의 자리표 꼴마다 값 하나를 넘길 때 SQL 에 적는 자리표.
_PLACES: Final = {
    "pyformat": "%(id)s",
    "format": "%s",
    "named": ":id",
    "numeric": ":1",
    "qmark": "?",
}


def _native(style: str, value: object) -> tuple[str, RawValues]:
    """드라이버의 자리표 꼴에 맞춰, 값 하나를 넘길 자리표와 값 묶음을 낸다."""
    values: RawValues = {"id": value} if style in ("pyformat", "named") else (value,)
    return _PLACES[style], values


def _ask_rows(session: Session, sql: str, params: Params | None = None) -> list[Row]:
    return session.ask(sql, params).rows


def _mark_try(
    session: Session, run: Callable[[], list[Row]], count: int, first: Sequence[str]
) -> str:
    try:
        rows = sorted(run(), key=lambda row: str(row[0]))
    except Exception as error:
        _rollback_quietly(session)
        return f"오류({_first_line(error)})"
    got = [str(value) for value in rows[0]] if rows else []
    if len(rows) == count and got == list(first):
        return f"된다, {len(rows)}행, 첫 행 {got}. 기대와 같다"
    return f"된다, {len(rows)}행, 첫 행 {got}. 기대와 다르다(기대는 {count}행, 첫 행 {list(first)})"


def _mark_ways(
    session: Session, sql: str, count: int
) -> list[tuple[str, int, Callable[[], list[Row]]]]:
    """운영자의 SELECT 하나를 실행해 볼 방법들. 라벨, 기대하는 행 수, 실행하는 함수다."""
    place, values = _native(session.style(), 1)
    doubled = _wrap(sql.replace("%", "%%"), f"q.id = {place}")
    escaped = _wrap(sql.replace(":", "\\:"), "q.id = :id")
    one = {"id": 1}
    ways: list[tuple[str, int, Callable[[], list[Row]]]] = [
        ("(1) 값 없이 그대로, text() 로", count, partial(_ask_rows, session, sql)),
        ("(1) 값 없이 그대로, 드라이버에 바로", count, partial(session.raw, sql)),
    ]
    if isinstance(session, AlchemySession):
        bare = partial(session.raw, sql, bare=True)
        ways.append(("(1) 값 없이 그대로, 드라이버에 바로(실행 옵션 no_parameters)", count, bare))
    as_is = partial(session.raw, _wrap(sql, f"q.id = {place}"), values)
    ways.append((f"(2) 감싸고 값 하나, 드라이버에 바로({place}), 운영자의 글자 그대로", 1, as_is))
    twice = partial(session.raw, doubled, values)
    ways.append((f"(2) 감싸고 값 하나, 드라이버에 바로({place}), % 를 %% 로 바꿔", 1, twice))
    named = partial(_ask_rows, session, _wrap(sql, "q.id = :id"), one)
    ways.append(("(2) 감싸고 값 하나, text() 의 :id, 운영자의 글자 그대로", 1, named))
    safe = partial(_ask_rows, session, escaped, one)
    ways.append(("(2) 감싸고 값 하나, text() 의 :id, : 을 \\: 로 바꿔", 1, safe))
    return ways


def _measure_marks(target: Target) -> None:
    _say("## J. 운영자의 SELECT 에 드라이버가 자리표로 읽을 만한 글자(%, :, ?)가 있을 때")
    session = _open(target)
    style = session.style()
    if isinstance(session, AlchemySession):
        direct = "SQLAlchemy 의 exec_driver_sql(SQL 을 고치지 않고 커서의 execute 에 넘긴다)"
    else:
        direct = "pyodbc 커서의 execute"
    _say(f"- J.'드라이버에 바로'는 {direct}. 드라이버의 자리표 꼴(paramstyle)은 {style!r}")
    seeded = _ask_rows(session, "SELECT id, title, hhmm, doc, ask FROM marks ORDER BY id")
    _say(f"- J.표본 표 marks 의 행(값 없이 드라이버에 바로 보내 넣었다): {seeded}")
    cases = [*_MARK_CASES, *((_CAST_CASE,) if target.server == "postgresql" else ())]
    for label, sql, count, first in cases:
        _say(f"- J.{label}, 운영자의 SELECT: {sql}")
        for way, expected, run in _mark_ways(session, sql, count):
            _say(f"- J.{label}, {way}: {_mark_try(session, run, expected, first)}")
    _close_quietly(session)


# ---- K. 행 수를 자르지 않고 한 쪽만 받은 뒤 커서를 닫기

# 이어 받기 시작하는 자리. 10만 행 가운데 이 ID 뒤의 8만 행이 조건에 맞는다.
READ_AFTER: Final = 20_000
# 본문의 길이(글자 수). K 와 L 이 쓴다.
BODY: Final = 400
# 행을 키우는 식. 행이 작으면 남은 행이 네트워크의 버퍼에 다 들어가서, 드라이버가 나머지를
# 읽었는지를 받은 바이트로 가를 수 없다. `{seed}` 자리에 ID 칼럼을 넣어 행마다 값이 다르게 하고
# `{size}` 자리에 본문의 길이를 넣는다. 모든 행의 값이 같을 때(`{seed}` 에 같은 글자) 받는 바이트는
# 견줄 값으로 따로 찍는다.
_PADDED: Final = {
    "postgresql": "rpad(CAST({seed} AS text), {size}, 'x')",
    "mariadb": "RPAD({seed}, {size}, 'x')",
    "mysql": "RPAD({seed}, {size}, 'x')",
    "sqlserver": "LEFT(CONCAT({seed}, REPLICATE('x', {size})), {size})",
    "oracle": "RPAD({seed}, {size}, 'x')",
}
_READ_TAIL: Final = "q WHERE q.id > :last ORDER BY q.id"
_STREAMED: Final = Way("끊어 받기(실행 옵션 stream_results=True)", stream=True)
READ_WAYS: Final[dict[str, tuple[Way, ...]]] = {
    "odbc": (
        _DEFAULT_WAY,
        Way("끊어 받기(접속 문자열 UseDeclareFetch=1)", (("UseDeclareFetch", 1),)),
        Way(
            f"끊어 받기(접속 문자열 UseDeclareFetch=1;Fetch={PAGE})",
            (("UseDeclareFetch", 1), ("Fetch", PAGE)),
        ),
    ),
}


def _received() -> int:
    """이 컨테이너가 네트워크로 받은 바이트(자기 자신과 통하는 lo 를 뺀 인터페이스의 합). 헤더와
    받았다는 답까지 센 값이다."""
    total = 0
    for line in Path("/proc/net/dev").read_text(encoding="ascii").splitlines()[2:]:
        name, _, counters = line.partition(":")
        if name.strip() != "lo":
            total += int(counters.split()[0])
    return total


def _megabytes(count: int) -> str:
    return f"{count / 1_000_000:.2f}MB"


def _read_to_end(session: Session, target: Target, sql: str, *, stream: bool = False) -> str:
    del target
    before = _received()
    started = time.perf_counter()
    reading = session.begin(sql, {"last": READ_AFTER}, stream=stream)
    count = 0
    while got := reading.take(PAGE):
        count += got
    reading.close()
    seconds = time.perf_counter() - started
    return f"{count}행, {seconds:.2f}초, 받은 것 {_megabytes(_received() - before)}"


def _read_one_page(session: Session, target: Target, sql: str, *, stream: bool) -> str:
    """실행하고, 1,000행을 받고, 1초 쉬고, 커서를 닫고, 같은 접속으로 다음 SQL 문을 돌린다. 단계마다
    걸린 시간과 그때까지 이 컨테이너가 받은 바이트를 적는다."""
    base = _received()
    started = time.perf_counter()
    reading = session.begin(sql, {"last": READ_AFTER}, stream=stream)
    parts = [f"실행 {time.perf_counter() - started:.3f}초({_megabytes(_received() - base)})"]
    started = time.perf_counter()
    count = reading.take(PAGE)
    seconds = time.perf_counter() - started
    parts.append(f"{count}행 받기 {seconds:.3f}초({_megabytes(_received() - base)})")
    time.sleep(1)
    parts.append(f"받지 않고 1초 쉰 뒤({_megabytes(_received() - base)})")
    started = time.perf_counter()
    reading.close()
    seconds = time.perf_counter() - started
    parts.append(f"커서 닫기 {seconds:.3f}초({_megabytes(_received() - base)})")
    started = time.perf_counter()
    try:
        session.ask(target.one)
    except Exception as error:
        parts.append(f"같은 접속의 다음 SQL 문은 오류({_first_line(error)})")
    else:
        seconds = time.perf_counter() - started
        parts.append(f"같은 접속의 다음 SQL 문 {seconds:.3f}초({_megabytes(_received() - base)})")
    return f"{reading.note}. {', '.join(parts)}"


def _read_cut(session: Session, sql: str) -> str:
    params = {"last": READ_AFTER, "size": PAGE}
    before = _received()
    try:
        count, first, middle = _timed(session, sql, params)
    except Exception as error:
        _rollback_quietly(session)
        return f"안 된다({_first_line(error)})"
    took = f"첫 실행 {first:.1f}밀리초, 그 뒤 세 번의 가운데 {middle:.1f}밀리초"
    return f"{count}행, {took}, 네 번 실행에 받은 것 {_megabytes(_received() - before)}"


def _measure_page_close(target: Target) -> None:
    _say(
        "## K. 행 수를 자르지 않고 1,000행만 받은 뒤 커서를 닫기(10만 행 표, 조건에 맞는 행이 8만,"
        " 괄호 안은 재기 시작한 뒤 그때까지 이 컨테이너가 네트워크로 받은 바이트)"
    )
    padded = _PADDED[target.server]
    inner = f"SELECT id_int AS id, {padded.format(seed='id_int', size=BODY)} AS body FROM keyed"
    sql = f"SELECT q.* FROM (\n{inner}\n) {_READ_TAIL}"
    _say(f"- K.실행한 SQL(last={READ_AFTER}): {sql!r}")
    flat = f"SELECT id_int AS id, {padded.format(seed="'x'", size=BODY)} AS body FROM keyed"
    session = _open(target)
    try:
        shown = _read_to_end(session, target, f"SELECT q.* FROM (\n{flat}\n) {_READ_TAIL}")
    except Exception as error:
        shown = f"오류({_first_line(error)})"
    _close_quietly(session)
    _say(f"- K.(견줄 값) 기본 설정, 모든 행의 본문이 같은 SQL({flat})을 끝까지 받기: {shown}")
    steps = (
        ("(견줄 값) 같은 SQL 을 끝까지 받기", _read_to_end),
        ("1,000행만 받고 커서를 닫기", _read_one_page),
        ("1,000행만 받고 커서를 닫기(새 접속으로 한 번 더)", _read_one_page),
    )
    for way in READ_WAYS.get(target.name, (_DEFAULT_WAY, _STREAMED)):
        for label, step in steps:
            session = _open(target, dict(way.extra))
            try:
                shown = step(session, target, sql, stream=way.stream)
            except Exception as error:
                shown = f"오류({_first_line(error)})"
            _close_quietly(session)
            _say(f"- K.{way.label}, {label}: {shown}")
    session = _open(target)
    for label, head, tail in _CUTS:
        cut = f"SELECT {head}q.* FROM (\n{inner}\n) {_READ_TAIL} {tail}"
        _say(f"- K.(견줄 값) 기본 설정, 행 수를 {label} 로 잘라 받기: {_read_cut(session, cut)}")
    _close_quietly(session)


# ---- L. 받다 만 결과를 두고 그만두기

LEAVE_ROWS: Final = 10
# MariaDB 와 MySQL 에서만 견줄 값으로 재는 큰 결과의 본문 길이. 조건에 맞는 8만 행이 320MB 쯤이다.
BIG_BODY: Final = 4_000
_LEAVE_WAYS: Final = {"odbc": READ_WAYS["odbc"][1]}
# 받다 만 결과를 그만두는 방법. 앞은 `Session.leave` 에 넘기는 이름, 뒤는 출력에 적는 호출이다.
_ALCHEMY_LEAVES: Final = (
    ("cursor", "(견줄 값) 커서를 닫기(CursorResult.close())"),
    ("discard", "커서를 닫지 않고 접속을 버리기(Connection.invalidate() 뒤 Connection.close())"),
    (
        "driver",
        "커서를 닫지 않고 드라이버의 접속을 바로 닫기"
        "(Connection.connection.driver_connection.close())",
    ),
    ("close", "(견줄 값) 커서를 닫지 않고 SQLAlchemy 의 접속을 닫기(Connection.close())"),
)
_ODBC_LEAVES: Final = (
    ("cursor", "(견줄 값) 커서를 닫기(pyodbc 의 Cursor.close())"),
    ("driver", "커서를 닫지 않고 접속을 닫기(pyodbc 의 Connection.close())"),
)
# 재는 접속이 제 번호를 묻는 SQL 과, 다른 접속이 그 번호의 접속을 서버에 묻는 SQL.
_OWN_IDS: Final = {
    "postgresql": "SELECT pg_backend_pid()",
    "mariadb": "SELECT CONNECTION_ID()",
    "mysql": "SELECT CONNECTION_ID()",
    "sqlserver": "SELECT @@SPID",
    "oracle": "SELECT SYS_CONTEXT('USERENV', 'SESSIONID') FROM dual",
}
_MYSQL_WATCH: Final = (
    "SELECT COMMAND, STATE, LEFT(INFO, 30) FROM information_schema.processlist WHERE ID = :id"
)
_WATCHES: Final = {
    "postgresql": (
        "SELECT state, wait_event, left(query, 30) FROM pg_stat_activity WHERE pid = :id"
    ),
    "mariadb": _MYSQL_WATCH,
    "mysql": _MYSQL_WATCH,
    "sqlserver": (
        "SELECT s.status, r.status, r.command, r.wait_type FROM sys.dm_exec_sessions s"
        " LEFT JOIN sys.dm_exec_requests r ON r.session_id = s.session_id"
        " WHERE s.session_id = :id AND s.is_user_process = 1"
    ),
    "oracle": "SELECT status, state, event FROM v$session WHERE audsid = :id",
}
# 서버에 묻는 접속의 계정. 적지 않은 서버는 재는 계정이 관리 계정이다(PostgreSQL 의 probe 는
# 이미지가 만든 슈퍼유저, SQL Server 는 sa).
_WATCHERS: Final = {"mariadb": "root", "mysql": "root", "oracle": "system"}


class _Notes(logging.Handler):
    """재는 동안 출력 밖으로 새는 것(SQLAlchemy 풀의 로그, 파이썬이 객체를 치우다 무시한 오류)을
    줄로 모은다."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def add(self, line: str) -> None:
        self.lines.append(line.replace(_password(), "***")[:260])

    def emit(self, record: logging.LogRecord) -> None:
        error = record.exc_info[1] if record.exc_info else None
        tail = f" ({_first_line(error)})" if error else ""
        self.add(f"로그 {record.name} {record.levelname}: {record.getMessage()}{tail}")

    def unraisable(self, found: sys.UnraisableHookArgs) -> None:
        error = _first_line(found.exc_value) if found.exc_value else found.exc_type.__name__
        self.add(f"객체를 치우다 무시한 오류 {found.object!r}: {error}")


@contextmanager
def _noting() -> Generator[list[str]]:
    """이 블록에서 난 경고와 풀의 로그, 무시된 오류를 블록이 끝날 때 목록에 채운다."""
    notes = _Notes()
    logger = logging.getLogger("sqlalchemy.pool")
    logger.addHandler(notes)
    previous = sys.unraisablehook
    sys.unraisablehook = notes.unraisable
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            yield notes.lines
        finally:
            sys.unraisablehook = previous
            logger.removeHandler(notes)
            for warning in caught:
                notes.add(f"경고 {warning.category.__name__}: {warning.message}")


def _open_watcher(target: Target) -> Session:
    """그 서버에서 다른 접속이 무엇을 하는지 물을 접속."""
    if target.name == "odbc":
        return OdbcSession(_odbc_connect({}))
    return AlchemySession(_engine(target.server, user=_WATCHERS.get(target.server)))


def _watch(target: Target, watcher: Session, ident: int) -> str:
    try:
        rows = watcher.ask(_WATCHES[target.server], {"id": ident}).rows
    except Exception as error:
        _rollback_quietly(watcher)
        return f"볼 수 없다({_first_line(error)})"
    # PostgreSQL 은 한 트랜잭션 안에서 pg_stat_activity 를 다시 물어도 처음 본 것을 내므로 끝낸다.
    _rollback_quietly(watcher)
    return repr(rows)[:300] if rows else "[](그 접속이 서버에 없다)"


def _leave(target: Target, watcher: Session, way: Way, sql: str, how: str) -> tuple[str, str]:
    """실행해 10행을 받고 `how` 로 그만둔다. 그만둘 때까지를 적은 글과 그 뒤를 적은 글을 낸다."""
    session = _open(target, dict(way.extra))
    ident = int(str(session.ask(_OWN_IDS[target.server]).rows[0][0]))
    base = _received()
    started = time.perf_counter()
    reading = session.begin(sql, {"last": READ_AFTER}, stream=way.stream)
    count = reading.take(LEAVE_ROWS)
    seconds = time.perf_counter() - started
    note = reading.note
    parts = [f"실행하고 {count}행 받기 {seconds:.3f}초({_megabytes(_received() - base)})"]
    parts.append(f"그때 서버가 본 그 접속 {_watch(target, watcher, ident)}")
    with _noting() as notes:
        started = time.perf_counter()
        try:
            session.leave(how, reading)
        except Exception as error:
            parts.append(f"그만두는 호출이 오류({_first_line(error)})")
        seconds = time.perf_counter() - started
        parts.append(f"그만두는 데 {seconds:.3f}초({_megabytes(_received() - base)})")
        time.sleep(1)
        after = [f"1초 뒤까지 받은 것 {_megabytes(_received() - base)}"]
        after.append(f"서버가 본 그 접속 {_watch(target, watcher, ident)}")
        try:
            session.close()
        except Exception as error:
            after.append(f"이어서 부른 접속의 close() 는 오류({_first_line(error)})")
        del reading
        gc.collect()
    time.sleep(0.2)
    seen = _watch(target, watcher, ident)
    after.append(f"접속을 닫고 결과 객체까지 치운 뒤 서버가 본 그 접속 {seen}")
    after.append(f"그만둘 때부터 난 경고와 로그 {notes or '없음'}")
    return f"{note}. {', '.join(parts)}", ", ".join(after)


def _leave_all(target: Target, way: Way, heads: tuple[str, str], sql: str) -> None:
    leaves = _ODBC_LEAVES if target.name == "odbc" else _ALCHEMY_LEAVES
    watcher = _open_watcher(target)
    for how, label in leaves:
        try:
            first, second = _leave(target, watcher, way, sql, how)
        except Exception as error:
            first = second = f"오류({_first_line(error)})"
        _say(f"- {heads[0]}{label}: {first}")
        _say(f"- {heads[1]}{label}: {second}")
    _close_quietly(watcher)


# pyodbc 의 접속을 닫은 뒤 서버에 접속이 남는 까닭을 가르는 조건. 이름을 쉼표로 이어 자식 프로세스에
# 넘긴다.
_STAY_PARTS: Final = {
    "declare": "접속 문자열에 UseDeclareFetch=1",
    "watch": "서버에 묻는 접속을 먼저 열어 둠",
    "part": f"K 의 SQL 을 실행해 {LEAVE_ROWS}행만 받고 커서를 닫음",
    "long": "닫고 1초가 아니라 10초 뒤에 물음",
    "next": "묻기 전에 같은 프로세스가 새 접속을 하나 더 맺음",
    "nopool": "첫 접속 전에 pyodbc.pooling = False",
}
_STAY_PLANS: Final = (
    "",
    "declare,part",
    "watch",
    "declare,part,watch",
    "watch,long",
    "watch,next",
    "watch,nopool",
    "declare,part,watch,nopool",
)


def _read_sql(target: Target, size: int) -> str:
    """K 와 L 이 실행하는 SQL. 본문이 `size` 자다."""
    padded = _PADDED[target.server].format(seed="id_int", size=size)
    return f"SELECT q.* FROM (\nSELECT id_int AS id, {padded} AS body FROM keyed\n) {_READ_TAIL}"


def _stay_child(plan: str) -> None:
    """새 프로세스에서 `plan` 의 조건대로 pyodbc 로 붙었다 닫고, 조금 뒤 그 접속이 서버에 남았는지를
    한 줄로 찍는다. 묻는 접속을 먼저 열어 두지 않았으면 닫은 뒤에 새로 맺어 묻는다."""
    import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

    parts = {part for part in plan.split(",") if part}
    if "nopool" in parts:
        pyodbc.pooling = False
    target = TARGETS["odbc"]
    watcher = OdbcSession(_odbc_connect({})) if "watch" in parts else None
    first = OdbcSession(_odbc_connect({"UseDeclareFetch": 1} if "declare" in parts else {}))
    ident = int(str(first.ask(_OWN_IDS["postgresql"]).rows[0][0]))
    if "part" in parts:
        reading = first.begin(_read_sql(target, BODY), {"last": READ_AFTER})
        reading.take(LEAVE_ROWS)
        reading.close()
    first.close()
    wait = 10 if "long" in parts else 1
    time.sleep(wait)
    more = OdbcSession(_odbc_connect({})) if "next" in parts else None
    asker = watcher or OdbcSession(_odbc_connect({}))
    _say(f"접속을 닫고 {wait}초 뒤 서버가 본 그 접속 {_watch(target, asker, ident)}")
    asker.close()
    if more is not None:
        more.close()


def _stay_attempt(plan: str) -> str:
    command = [sys.executable, __file__, "stay-child", "--plan", plan]
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    return done.stdout.strip() or f"자식 프로세스가 답 없이 끝났다({done.stderr.strip()[-300:]})"


def _measure_odbc_stay() -> None:
    """L2 에서 pyodbc 의 접속을 닫은 뒤에도 서버에 접속이 남은 까닭을 조건을 바꿔 가며 본다."""
    import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

    path = Path("/etc/odbcinst.ini")
    shown = repr(path.read_text(encoding="utf-8")) if path.exists() else "파일이 없다"
    _say(f"- L4.이 프로세스의 pyodbc.pooling: {pyodbc.pooling!r}. /etc/odbcinst.ini 의 글: {shown}")
    for plan in _STAY_PLANS:
        named = ", ".join(_STAY_PARTS[part] for part in plan.split(",") if part)
        shown = _stay_attempt(plan)
        _say(f"- L4.새 프로세스에서 pyodbc 로 붙었다가 닫기({named or '더한 조건 없음'}): {shown}")


def _measure_leaving(target: Target) -> None:
    way = _LEAVE_WAYS.get(target.name, _STREAMED)
    _say(
        f"## L. 받다 만 결과를 두고 그만두기({LEAVE_ROWS}행만 받는다. K 와 같은 표와 SQL,"
        f" {way.label}. 괄호 안은 재기 시작한 뒤 그때까지 이 컨테이너가 네트워크로 받은 바이트이고,"
        " 서버에 묻는 접속이 받은 것도 든다. SQLAlchemy 의 엔진은 풀 없이 NullPool 로 지었다)"
    )
    account = _WATCHERS.get(target.server, SERVERS[target.server].user)
    _say(
        f"- L.그 접속이 서버에 있는지 다른 접속(계정 {account})으로 묻는 SQL:"
        f" {_WATCHES[target.server]}"
    )
    _leave_all(target, way, ("L1.", "L2."), _read_sql(target, BODY))
    if target.name == "odbc":
        _measure_odbc_stay()
    if target.server not in _LIMIT_SETTINGS:
        return
    sql = _read_sql(target, BIG_BODY)
    _say(f"- L3.(견줄 값) 더 큰 결과를 내는 SQL(본문 {BIG_BODY}자, last={READ_AFTER}): {sql!r}")
    session = _open(target, dict(way.extra))
    try:
        shown = _read_to_end(session, target, sql, stream=way.stream)
    except Exception as error:
        shown = f"오류({_first_line(error)})"
    _close_quietly(session)
    _say(f"- L3.(견줄 값) 더 큰 결과, 끝까지 받기: {shown}")
    _leave_all(target, way, ("L3.더 큰 결과, ", "L3.더 큰 결과, 그 뒤, "), sql)


# ---- M. 데이터베이스가 같다고 견주는, 글자가 다른 ID

_M_INNER: Final = "SELECT id, title FROM m_ids"
_M_HEAD: Final = f"SELECT q.id, q.title FROM (\n{_M_INNER}\n) q"
# 칼럼 id 의 조합(collation)을 묻는 SQL.
_M_COLLATIONS: Final = {
    "postgresql": (
        "SELECT c.collname, d.datlocprovider, d.datcollate, d.datctype"
        " FROM pg_attribute a JOIN pg_collation c ON c.oid = a.attcollation, pg_database d"
        " WHERE a.attrelid = to_regclass('m_ids') AND a.attname = 'id'"
        " AND d.datname = current_database()"
    ),
    "mariadb": (
        "SELECT COLLATION_NAME FROM information_schema.columns"
        " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'm_ids' AND COLUMN_NAME = 'id'"
    ),
    "sqlserver": (
        "SELECT collation_name FROM sys.columns"
        " WHERE object_id = OBJECT_ID('m_ids') AND name = 'id'"
    ),
    "oracle": (
        "SELECT c.collation,"
        " (SELECT value FROM nls_session_parameters WHERE parameter = 'NLS_COMP'),"
        " (SELECT value FROM nls_session_parameters WHERE parameter = 'NLS_SORT')"
        " FROM user_tab_columns c WHERE c.table_name = 'M_IDS' AND c.column_name = 'ID'"
    ),
}
_M_COLLATIONS["mysql"] = _M_COLLATIONS["mariadb"]

type Marked = tuple[str, str]


def _m_rows(session: Session, sql: str, params: Params) -> list[Marked]:
    """M 의 표에서 받은 행을 (id, title) 로 낸다. title 이 행을 가른다."""
    return [(str(row[0]), str(row[1])) for row in session.ask(sql, params).rows]


def _m_walk(session: Session, target: Target) -> list[tuple[list[Marked], list[Marked]]]:
    """ORDER BY q.id 와 q.id > :last 로 쪽 크기 1씩 끝까지 받는다. 쪽마다 받은 행과, 그 쪽의 마지막
    id 로 q.id = :last 를 되물어 받은 행을 낸다."""
    tail = f"ORDER BY q.id {target.page_tail}"
    again = f"{_M_HEAD} WHERE q.id = :last ORDER BY q.title"
    pages: list[tuple[list[Marked], list[Marked]]] = []
    part = _m_rows(session, f"{_M_HEAD} {tail}", {"size": 1})
    while part and len(pages) < 2 * len(M_ROWS):
        last = part[-1][0]
        pages.append((part, _m_rows(session, again, {"last": last})))
        part = _m_rows(session, f"{_M_HEAD} WHERE q.id > :last {tail}", {"last": last, "size": 1})
    return pages


def _m_missing(seen: Sequence[Marked]) -> list[Marked]:
    titles = {title for _, title in seen}
    return [row for row in M_ROWS if row[1] not in titles]


def _measure_same_pages(session: Session, target: Target) -> None:
    pages = _m_walk(session, target)
    firsts = [part for part, _ in pages]
    _say(
        "- M2.ORDER BY q.id 와 q.id > :last 로 쪽 크기 1씩 끝까지 받았을 때 쪽마다 받은 행:"
        f" {firsts}"
    )
    missing = _m_missing([row for part in firsts for row in part])
    _say(f"- M2.여섯 행 가운데 한 번도 나오지 않은 행: {missing or '없다'}")
    _say(
        "- M3.쪽마다 그 쪽의 마지막 id 로 q.id = :last 를 되물어 받은 행(쪽의 차례대로):"
        f" {[again for _, again in pages]}"
    )
    missing = _m_missing([row for part, again in pages for row in (*part, *again)])
    both = any({"r5", "r6"} <= {title for _, title in again} for _, again in pages)
    _say(
        "- M3.쪽에서 받은 행과 되물어 받은 행을 합치면 여섯 행을 모두 한 번 이상"
        f" {'봤다' if not missing else f'보지 못했다(못 본 행 {missing})'}."
        f" id 가 'c1' 인 행이 둘이라는 것이 되묻기에서 {'보였다' if both else '보이지 않았다'}"
    )


def _measure_same_boundary(session: Session, target: Target) -> None:
    """D4 의 SELECT 를 쪽 크기 5 로 받되, 쪽이 가득 찰 때마다 마지막 ID 로 되묻는다."""
    head = f"SELECT q.id FROM (\n{_JOINED}\n) q"
    tail = f"ORDER BY q.id {target.page_tail}"
    shown: list[tuple[list[int], int | None]] = []
    part = _ids(session, f"{head} {tail}", {"size": 5})
    while part and len(shown) < 6:
        full = len(part) == 5
        count = len(_ids(session, f"{head} WHERE q.id = :id", {"id": part[-1]})) if full else None
        shown.append((part, count))
        part = _ids(session, f"{head} WHERE q.id > :id {tail}", {"id": part[-1], "size": 5})
    _say(
        "- M4.D4 의 SELECT 를 q.id > :id 와 쪽 크기 5 로 받고 쪽이 가득 찰 때마다 마지막 ID 로"
        f" q.id = :id 를 되물었을 때 쪽마다 (받은 ID, 되물은 결과의 행 수): {shown}"
    )


def _measure_same_ids(target: Target) -> None:
    _say(
        "## M. 데이터베이스가 같다고 견주는, 글자가 다른 ID(기본 키와 유일 제약이 없는 표 m_ids."
        " 행은 (id, title) 로 적고 title 이 행을 가른다. 값은 모두 드라이버에 값으로 넘긴다)"
    )
    session = _open(target)
    _say(f"- M.표 m_ids 에 넣은 행: {list(M_ROWS)}")
    sql = _M_COLLATIONS[target.server]
    try:
        shown = repr(session.ask(sql).rows)
    except Exception as error:
        _rollback_quietly(session)
        shown = f"알 수 없다({_first_line(error)})"
    _say(f"- M.칼럼 id 의 조합을 묻는 SQL({sql})의 답: {shown}")
    one = f"{_M_HEAD} WHERE q.id = :v ORDER BY q.title"
    for value in ("abc", "b1", "b1 "):
        try:
            shown = repr(_m_rows(session, one, {"v": value}))
        except Exception as error:
            _rollback_quietly(session)
            shown = f"오류({_first_line(error)})"
        _say(f"- M1.감싼 SELECT 에 q.id = :v 로 {value!r} 을 넘겼을 때 돌아온 행: {shown}")
    for step in (_measure_same_pages, _measure_same_boundary):
        try:
            step(session, target)
        except Exception as error:
            _rollback_quietly(session)
            _say(f"- M.이 항목이 오류로 멈췄다: {_first_line(error)}")
    _close_quietly(session)


# ---- 차례


def _show_versions(target: Target) -> None:
    session = _open(target)
    shown = str(session.ask(target.version_sql).rows[0][0]).splitlines()[0]
    _say("## 버전")
    _say(f"- 서버: {shown}")
    _say(f"- 드라이버: {', '.join(f'{package} {version(package)}' for package in target.drivers)}")
    if isinstance(session, OdbcSession):
        import pyodbc  # `odbc` 대상의 이미지에만 ODBC 부품이 있다.

        driver = f"{session.info(pyodbc.SQL_DRIVER_NAME)} {session.info(pyodbc.SQL_DRIVER_VER)}"
        manager = session.info(pyodbc.SQL_DM_VER)
        _say(f"- ODBC 드라이버: {driver}, 드라이버 관리자(unixODBC)의 판: {manager}")
    session.close()


def _measure(name: str, part: str, sections: str) -> None:
    started = time.monotonic()
    if name in ("sockets", "odbc-folder"):
        if name == "sockets":
            _measure_logins()
        else:
            _measure_driver_folder(part)
        _say(f"(잰 시간 {time.monotonic() - started:.0f}초)")
        return
    target = TARGETS[name]
    steps: list[tuple[str, Callable[[Target], None]]] = [("G", _measure_tls)]
    if part == "main":
        if name == target.server:
            waited = _wait(name, 600)
            began = time.monotonic()
            _seed(name)
            _say(f"(접속을 받기까지 {waited:.0f}초, 표를 짓는 데 {time.monotonic() - began:.0f}초)")
            started = time.monotonic()
        _show_versions(target)
        steps = [
            ("A", _measure_values),
            ("B", _measure_quoting),
            ("C", _measure_keys),
            ("D", _measure_pairs),
            ("E", _measure_multi),
        ]
        if name == "sqlserver":
            steps.append(("F", _measure_statement_limits))
        if name in TLS_CHECKS:
            steps.append(("G", _measure_tls))
        if name in _LIMIT_SETTINGS:
            steps.append(("I", _measure_family))
        steps += [("J", _measure_marks), ("K", _measure_page_close), ("L", _measure_leaving)]
        steps.append(("M", _measure_same_ids))
    for section, step in steps:
        if section not in sections:
            continue
        try:
            step(target)
        except Exception as error:
            _say(f"- 이 항목이 오류로 멈췄다: {_first_line(error)}")
    _say(f"(잰 시간 {time.monotonic() - started:.0f}초)")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = ("measure", "login-child", "auth-child", "stay-child", "fill-drivers")
    parser.add_argument("command", choices=commands)
    parser.add_argument("--target", choices=(*TARGETS, "sockets", "odbc-folder"), default="sockets")
    parser.add_argument("--part", choices=("main", "tls", "load"), default="main")
    parser.add_argument("--sections", default="ABCDEFGHIJKLM")
    parser.add_argument("--host", default="")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--plan", default="")
    parser.add_argument("--user", default="")
    parser.add_argument("--mode", choices=("plain", "default"), default="default")
    parser.add_argument("--block-cryptography", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path("/opt/odbc-drivers"))
    arguments = parser.parse_args()
    if arguments.command == "measure":
        _measure(arguments.target, arguments.part, arguments.sections)
    elif arguments.command == "login-child":
        _login_child((arguments.host, arguments.port), arguments.plan)
    elif arguments.command == "auth-child":
        _auth_child(arguments.user, arguments.mode, block=arguments.block_cryptography)
    elif arguments.command == "stay-child":
        _stay_child(arguments.plan)
    else:
        _fill_drivers(arguments.folder)


if __name__ == "__main__":
    main()
