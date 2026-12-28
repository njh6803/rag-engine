"""조회의 SQL 문에서 `:이름`을 찾는 규칙, 받는 값 다섯 종류를 드라이버의 값으로 넘기기, 요청자의
식별자를 글자로 넘겨 견주기, 돌아온 값을 JSON의 칸으로 바꾸기가 데이터베이스마다 되는지 잰다.

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python .scratch/query-server/probes/query_values.py \
        > .scratch/query-server/probes/query_values.out.txt

무엇을 재는지(데이터베이스마다)
- a. 따옴표, 주석, 형 변환처럼 콜론이 들었지만 받는 값이 아닌 것을 모두 넣은 SQL 문에서, `find`가
  받는 값의 이름만 찾는지와, 그 결과를 SQLAlchemy의 `text()`로 실행해 기대한 행이 오는지다.
- b. 받는 값 다섯 종류(글자, 정수, 소수, 날짜, 참·거짓)를 같은 뜻의 칼럼과 견줘 행 하나를 찾는지다.
  참·거짓은 파이썬의 `bool`로 넘길 때와 1로 넘길 때를 함께 보고, Oracle에서는 수로 적은 칼럼과
  BOOLEAN 칼럼을 모두 본다.
- c. 요청자의 식별자를 글자로 넘겨 글자 칼럼, 정수 칼럼, 고정 길이 글자 칼럼과 견줄 때 어느 행이
  오는지다. 표에는 `1001`과 `1002`가 있다. 칼럼 쪽을 글자로 바꾸거나 끝의 빈칸을 떼고 견주는 것도
  함께 본다.
- d. 여러 형의 값이 파이썬의 무엇으로 오고 `cell`이 JSON의 무엇으로 바꾸는지, 이름이 겹치거나 없는
  칼럼의 이름이 무엇으로 오는지다.
- e. SQL 문 끝의 세미콜론과 주석을 그대로 보낼 때와 떼고 보낼 때다.
- f. 받는 값의 이름으로 예약어, 밑줄로 시작하는 이름, 63글자 이름을 쓰면 되는지다.

표는 데이터베이스 `qs_probe`(Oracle은 계정 `qs_probe`)에 짓고 끝나면 지운다.
"""

import json
import re
import sys
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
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

type Cell = str | int | float | bool | None

NAME: Final = re.compile(r":([^\W\d]\w*)")
DOLLAR: Final = re.compile(r"\$(?:[^\W\d]\w*)?\$")
Q_CLOSE: Final = {"[": "]", "{": "}", "(": ")", "<": ">"}
SAFE_INT: Final = 2**53 - 1


@dataclass(frozen=True, slots=True)
class Found:
    """`text()`에 넘길 글과, 받는 값의 이름(처음 나온 차례, 겹치지 않게)."""

    sql: str
    names: tuple[str, ...]


def _until(sql: str, start: int, mark: str) -> int:
    end = sql.find(mark, start)
    return len(sql) if end < 0 else end + len(mark)


def _quoted(sql: str, start: int, close: str, *, backslash: bool) -> int:
    """따옴표가 닫히는 자리의 다음. 두 번 적은 따옴표와 역빗금 뒤의 글자는 건너뛴다."""
    at = start + 1
    while at < len(sql):
        if backslash and sql[at] == "\\":
            at += 2
        elif sql[at] != close:
            at += 1
        elif sql[at + 1 : at + 2] == close:
            at += 2
        else:
            return at + 1
    return len(sql)


def _block(sql: str, start: int, *, nested: bool) -> int:
    """`/* */`가 닫히는 자리의 다음. PostgreSQL과 SQL Server는 주석 속의 주석을 센다."""
    if not nested:
        return _until(sql, start + 2, "*/")
    depth, at = 1, start + 2
    while at < len(sql) and depth:
        two = sql[at : at + 2]
        depth += {"/*": 1, "*/": -1}.get(two, 0)
        at += 2 if two in ("/*", "*/") else 1
    return at


def _prefix(sql: str, at: int) -> str:
    """따옴표 바로 앞에 붙은 낱말. `E'…'`나 `nq'…'`의 앞글자를 가린다."""
    head = re.search(r"\w*$", sql[:at])
    return "" if head is None else head.group().lower()


def _skip(sql: str, at: int, kind: str) -> int:
    """`at`에서 따옴표나 주석이 시작하면 끝난 자리의 다음을, 아니면 `at`을 낸다."""
    family = kind in ("mariadb", "mysql")
    char, two = sql[at], sql[at : at + 2]
    if two == "--" and (not family or not sql[at + 2 : at + 3].strip()):
        return _until(sql, at, "\n")
    if char == "#" and family:
        return _until(sql, at, "\n")
    if two == "/*":
        return _block(sql, at, nested=kind in ("postgresql", "sqlserver"))
    if char == "'":
        prefix = _prefix(sql, at)
        if kind == "oracle" and prefix in ("q", "nq") and at + 1 < len(sql):
            return _until(sql, at + 2, Q_CLOSE.get(sql[at + 1], sql[at + 1]) + "'")
        escapes = family or (kind == "postgresql" and prefix == "e")
        return _quoted(sql, at, "'", backslash=escapes)
    if char == '"':
        return _quoted(sql, at, '"', backslash=family)
    if char == "`" and family:
        return _quoted(sql, at, "`", backslash=False)
    if char == "[" and kind == "sqlserver":
        return _quoted(sql, at, "]", backslash=False)
    if char == "$" and kind == "postgresql" and not _prefix(sql, at):
        opened = DOLLAR.match(sql, at)
        return at if opened is None else _until(sql, opened.end(), opened.group())
    return at


def find(sql: str, kind: str) -> Found:
    """받는 값의 `:이름`은 그대로 두고, 나머지 콜론은 `text()`가 읽지 않게 `\\:`로 바꾼다."""
    parts: list[str] = []
    names: dict[str, None] = {}
    at = 0
    while at < len(sql):
        end = _skip(sql, at, kind)
        if end > at:
            parts.append(sql[at:end].replace(":", "\\:"))
            at = end
            continue
        match = NAME.match(sql, at)
        before = sql[at - 1 : at]
        if match is not None and not re.match(r"[:\w\\]", before):
            names[match.group(1)] = None
            parts.append(match.group())
            at = match.end()
            continue
        parts.append("\\:" if sql[at] == ":" else sql[at])
        at += 1
    return Found("".join(parts), tuple(names))


def cell(value: object) -> Cell:
    """데이터베이스가 준 값 하나를 JSON의 글자, 수, 참·거짓, null 가운데 하나로 바꾼다."""
    if value is None or isinstance(value, bool | str):
        return value
    if isinstance(value, int):
        return value if abs(value) <= SAFE_INT else str(value)
    if isinstance(value, float):
        return value if value == value and abs(value) != float("inf") else str(value)
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, timedelta):
        return _clock(value)
    if isinstance(value, bytes | bytearray | memoryview):
        return f"(바이트 값 {len(value):,}개)"
    if isinstance(value, dict | list):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def written(value: object) -> str:
    """`cell`이 바꾼 값을 결과 글에 실리는 모양으로."""
    return json.dumps(cell(value), ensure_ascii=False)


def _clock(value: timedelta) -> str:
    """24시간이 넘어도 날로 바꾸지 않고 `시:분:초`로 적는다."""
    sign = "-" if value < timedelta(0) else ""
    size = abs(value)
    minutes, seconds = divmod(size.days * 86400 + size.seconds, 60)
    hours, minutes = divmod(minutes, 60)
    tail = f".{size.microseconds:06d}" if size.microseconds else ""
    return f"{sign}{hours:02d}:{minutes:02d}:{seconds:02d}{tail}"


FROM: Final = {"oracle": " FROM dual"}
# a. 받는 값은 `want`와 `day` 둘뿐이고, `trap`으로 시작하는 이름은 하나도 나오면 안 된다.
TRICKY: Final = {
    "postgresql": (
        "SELECT 'a:trap1 it''s :trap2' AS c1, E'q\\':trap3' AS c2, $x$ :trap4 ' $x$ AS c3,\n"
        " '12:30'::text AS c4, '{\"a\":true}'::json ->> 'a' AS c5, (ARRAY[1,2,3])[1:2] AS c6,\n"
        ' 1 AS "col:trap5" -- 주석 :trap6 \'\n'
        "/* 바깥 /* 안 :trap7 */ 아직 :trap8 */ WHERE 7 = :want AND DATE '2026-12-28' = :day::date"
    ),
    "mariadb": (
        "SELECT 'a:trap1 it''s :trap2' AS c1, 'q\\':trap3' AS c2, \"d\\\":trap4\" AS c3,\n"
        " '12:30' AS c4, 5--1 AS c5, 1 AS `col:trap5` -- 주석 :trap6 '\n"
        "# 주석 :trap7 '\n"
        "/* :trap8 */ FROM qs_typed WHERE id = 1 AND 7 = :want AND DATE '2026-12-28' = :day"
    ),
    "sqlserver": (
        "SELECT 'a:trap1 it''s :trap2' AS c1, N'한글 :trap3' AS c2, '12:30' AS c4,\n"
        " 1 AS [col:trap5 ]] :trap9] -- 주석 :trap6 '\n"
        "/* 바깥 /* 안 :trap7 */ 아직 :trap8 */ FROM qs_typed WHERE id = 1 AND 7 = :want"
        " AND CAST('2026-12-28' AS date) = :day"
    ),
    "oracle": (
        "SELECT 'a:trap1 it''s :trap2' AS c1, q'[it's :trap3]' AS c2, nq'!:trap4 '!' AS c3,\n"
        " '12:30' AS c4, 1 AS \"col:trap5\" -- 주석 :trap6 '\n"
        "/* :trap8 */ FROM dual WHERE 7 = :want AND DATE '2026-12-28' = :day"
    ),
}
TYPED: Final = {
    "postgresql": "id int, t text, n int, d numeric(12,2), day date, ok boolean",
    "mariadb": "id int, t varchar(50), n int, d decimal(12,2), day date, ok boolean",
    "mysql": "id int, t varchar(50), n int, d decimal(12,2), day date, ok boolean",
    "sqlserver": "id int, t nvarchar(50), n int, d decimal(12,2), day date, ok bit",
    "oracle": (
        "id number, t varchar2(50), n number(10), d number(12,2), day date, ok number(1),"
        " okb boolean"
    ),
}
STAFF: Final = {
    "postgresql": "id int, code text, num int, fixed char(8)",
    "mariadb": "id int, code varchar(20), num int, fixed char(8)",
    "mysql": "id int, code varchar(20), num int, fixed char(8)",
    "sqlserver": "id int, code nvarchar(20), num int, fixed char(8)",
    "oracle": "id number, code varchar2(20), num number(10), fixed char(8)",
}
DAY: Final = {"oracle": "DATE '2026-12-28'"}
VALUES: Final[tuple[tuple[str, str, object], ...]] = (
    ("글자", "t", "한글 100% :값"),
    ("정수", "n", 42),
    ("소수", "d", Decimal("1234.50")),
    ("날짜", "day", date(2026, 12, 28)),
    ("참·거짓(bool)", "ok", True),
    ("참·거짓(1)", "ok", 1),
)
ORACLE_ONLY: Final[tuple[tuple[str, str, object], ...]] = (
    ("참·거짓(bool), BOOLEAN 칼럼", "okb", True),
    ("참·거짓(1), BOOLEAN 칼럼", "okb", 1),
)
# 요청자의 식별자와 견주는 왼쪽. 정수 칼럼을 글자로 바꾸는 식은 데이터베이스마다 다르다.
AS_TEXT: Final = {
    "postgresql": "CAST(num AS text)",
    "mariadb": "CAST(num AS CHAR)",
    "mysql": "CAST(num AS CHAR)",
    "sqlserver": "CAST(num AS varchar(20))",
    "oracle": "TO_CHAR(num)",
}
REQUESTERS: Final = ("1001", "1001-A", "01001", " 1001", "1001 ", "abc")
SAMPLES: Final = {
    "postgresql": (
        "SELECT 42 AS v_i, 12345678901234567890::numeric AS v_big,"
        " 9007199254740993::bigint AS v_i64, 12345678.90::numeric(12,2) AS v_dec,"
        " 1.5::float8 AS v_f, 'NaN'::float8 AS v_nan,"
        " true AS v_b, DATE '2026-12-28' AS v_d, TIMESTAMP '2026-12-28 09:10:11.5' AS v_ts,"
        " TIMESTAMPTZ '2026-12-28 09:10:11+09' AS v_tz, TIME '09:10' AS v_tm,"
        " INTERVAL '26 hours 3 minutes' AS v_iv, 'a'::bytea AS v_raw,"
        ' \'{"a": [1, "한글"]}\'::jsonb AS v_j, ARRAY[1,2] AS v_arr,'
        " 'a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11'::uuid AS v_u,"
        " '10.0.0.1'::inet AS v_ip, int4range(1,5) AS v_r, NULL::int AS v_nothing, '' AS v_empty"
    ),
    "mariadb": (
        "SELECT 42 AS v_i, CAST(12345678901234567890 AS DECIMAL(20,0)) AS v_big,"
        " CAST(12345678.90 AS DECIMAL(12,2)) AS v_dec, 1.5e0 AS v_f, TRUE AS v_b,"
        " DATE '2026-12-28' AS v_d, TIMESTAMP '2026-12-28 09:10:11.5' AS v_ts,"
        " TIME '26:03:00' AS v_tm, TIME '-01:00:00' AS v_neg, X'61' AS v_raw, b'1' AS v_bits,"
        " JSON_OBJECT('a', '한글') AS v_j, NULL AS v_nothing, '' AS v_empty"
    ),
    "sqlserver": (
        "SELECT 42 AS v_i, CAST(12345678901234567890 AS DECIMAL(20,0)) AS v_big,"
        " CAST(12345678.90 AS DECIMAL(12,2)) AS v_dec, CAST(12.5 AS MONEY) AS v_m,"
        " CAST(1.5 AS FLOAT) AS v_f, CAST(1 AS BIT) AS v_b, CAST('2026-12-28' AS DATE) AS v_d,"
        " CAST('2026-12-28T09:10:11.5' AS DATETIME2) AS v_ts,"
        " CAST('2026-12-28T09:10:11+09:00' AS DATETIMEOFFSET) AS v_tz,"
        " CAST('09:10' AS TIME) AS v_tm, CAST('a' AS VARBINARY(4)) AS v_raw, N'한글' AS v_t,"
        " CAST('a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11' AS UNIQUEIDENTIFIER) AS v_u,"
        " CAST(NULL AS INT) AS v_nothing, '' AS v_empty"
    ),
    "oracle": (
        "SELECT 42 AS v_i, 12345678901234567890 AS v_big, 12345678.90 AS v_dec, 1/3 AS v_third,"
        " CAST(1.5 AS BINARY_DOUBLE) AS v_f, DATE '2026-12-28' AS v_d,"
        " TIMESTAMP '2026-12-28 09:10:11.5' AS v_ts,"
        " TIMESTAMP '2026-12-28 09:10:11 +09:00' AS v_tz, INTERVAL '26' HOUR AS v_iv,"
        " INTERVAL '2-3' YEAR TO MONTH AS v_ym, HEXTORAW('61') AS v_raw,"
        " TO_CLOB('한글') AS v_big_text, NULL AS v_nothing, '' AS v_empty FROM dual"
    ),
}
BIND_NAMES: Final = ("date", "level", "user", "order", "select", "number", "_x", "x" * 63)
COLUMNS: Final = "SELECT COUNT(*), 1 AS same, 2 AS same FROM qs_typed"


def variant(texts: Mapping[str, str], server: Server) -> str:
    return texts["mariadb" if server.key == "mysql" and "mysql" not in texts else server.key]


def account(server: Server) -> str:
    return WORK if server.key == "oracle" else server.admin


def clean(server: Server) -> None:
    admin = make_engine(server, server.admin, database=server.home)
    if server.key == "oracle":
        try_all(admin, [f"DROP USER {WORK} CASCADE"])
    else:
        try_all(admin, [f"DROP DATABASE IF EXISTS {WORK}"])


def prepare(server: Server) -> None:
    clean(server)
    admin = make_engine(server, server.admin, database=server.home)
    if server.key == "oracle":
        create = f'CREATE USER {WORK} IDENTIFIED BY "{password()}" QUOTA UNLIMITED ON users'
        run_all(admin, [create, f"GRANT CREATE SESSION, CREATE TABLE TO {WORK}"])
    else:
        run_all(admin, [f"CREATE DATABASE {WORK}"])
    day = DAY.get(server.key, "'2026-12-28'")
    ok = {"postgresql": "true", "oracle": "1, TRUE"}.get(server.key, "1")
    mark = "N" if server.key == "sqlserver" else ""
    run_all(
        make_engine(server, account(server)),
        [
            f"CREATE TABLE qs_typed ({TYPED[server.key]})",
            f"INSERT INTO qs_typed VALUES (1, {mark}'한글 100% :값', 42, 1234.50, {day}, {ok})",
            f"CREATE TABLE qs_staff ({STAFF[server.key]})",
            "INSERT INTO qs_staff VALUES (1, '1001', 1001, '1001')",
            "INSERT INTO qs_staff VALUES (2, '1002', 1002, '1002')",
        ],
    )
    if server.key == "oracle":
        reader = make_engine(server, WORK, read_only=True)
        wait_readable(reader, "SELECT COUNT(*) FROM qs_typed, qs_staff")


def ask(server: Server, sql: str, values: Mapping[str, object]) -> list[tuple[object, ...]] | str:
    """제품이 할 방법 그대로다. 읽기 전용, 제한 시간, 끊어 받기, 받은 뒤 접속 버리기."""
    engine = make_engine(server, account(server), seconds=10, read_only=True)
    connection = engine.connect().execution_options(stream_results=True)
    try:
        result = connection.execute(text(sql), dict(values))
        rows = [tuple(row) for row in result.fetchmany(11)]
        names = tuple(result.keys())
    except Exception as error:
        return f"오류 {brief(error, limit=170)}"
    finally:
        leave(connection)
    return [names, *rows]


def show(answer: list[tuple[object, ...]] | str) -> str:
    if isinstance(answer, str):
        return answer
    return f"{len(answer) - 1}행 {answer[1:]!r}"


def tricky(server: Server) -> list[str]:
    source = variant(TRICKY, server)
    found = find(source, server.key)
    values = {"want": 7, "day": date(2026, 12, 28)}
    answer = ask(server, found.sql, values)
    raw = ask(server, source, values)
    return [
        f"a. 찾은 이름: {list(found.names)}",
        f"a. 콜론을 가려 실행: {show(answer)}",
        f"a. 가리지 않고 실행(견줄 값): {show(raw)}",
    ]


def binding(server: Server) -> list[str]:
    lines: list[str] = []
    more = ORACLE_ONLY if server.key == "oracle" else ()
    for label, column, value in (*VALUES, *more):
        answer = ask(server, f"SELECT id FROM qs_typed WHERE {column} = :v", {"v": value})
        lines.append(f"b. {label} {value!r}: {show(answer)}")
    return lines


def requesters(server: Server) -> list[str]:
    lines: list[str] = []
    for column, label in (
        ("code", "글자 칼럼"),
        ("num", "정수 칼럼"),
        ("fixed", "CHAR(8) 칼럼"),
        (AS_TEXT[server.key], f"정수 칼럼을 {AS_TEXT[server.key]}로"),
        ("RTRIM(fixed)", "CHAR(8) 칼럼을 RTRIM(fixed)로"),
    ):
        seen: list[str] = []
        for value in REQUESTERS:
            sql = f"SELECT id FROM qs_staff WHERE {column} = :requester_id"
            answer = ask(server, sql, {"requester_id": value})
            rows = answer if isinstance(answer, str) else f"{[row[0] for row in answer[1:]]}"
            seen.append(f"{value!r} -> {rows if len(rows) < 60 else rows[:60] + '…'}")
        lines.append(f"c. {label}: " + ", ".join(seen))
    return lines


def samples(server: Server) -> list[str]:
    source = find(variant(SAMPLES, server), server.key)
    answer = ask(server, source.sql, {})
    if isinstance(answer, str):
        return [f"d. {answer}"]
    names, row = answer[0], answer[1]
    lines = [
        f"d. {name}: {type(value).__name__} {value!r:.60} -> {written(value)}"
        for name, value in zip(names, row, strict=True)
    ]
    columns = ask(server, COLUMNS, {})
    shown = columns if isinstance(columns, str) else repr(columns[0])
    return [*lines, f"d. 이름 없는 칼럼과 겹친 이름: {shown}"]


def endings(server: Server) -> list[str]:
    tail = FROM.get(server.key, "")
    lines: list[str] = []
    for label, sql in (
        ("세미콜론", f"SELECT 1 AS n{tail};"),
        ("세미콜론과 줄바꿈", f"SELECT 1 AS n{tail};\n"),
        ("세미콜론 뒤 주석", f"SELECT 1 AS n{tail}; -- 끝"),
        ("뗀 것", f"SELECT 1 AS n{tail}"),
        ("뗀 것 뒤 주석", f"SELECT 1 AS n{tail} -- 끝"),
    ):
        lines.append(f"e. {label}: {show(ask(server, sql, {}))}")
    return lines


def bind_names(server: Server) -> list[str]:
    lines: list[str] = []
    for name in BIND_NAMES:
        answer = ask(server, f"SELECT id FROM qs_typed WHERE n = :{name}", {name: 42})
        shown = name if len(name) < 20 else f"{name[:3]}…({len(name)}글자)"
        lines.append(f"f. :{shown} -> {show(answer)}")
    return lines


def measure(server: Server) -> list[str]:
    lines = ["", f"== {server.name}: {versions(server)}"]
    prepare(server)
    for part in (tricky, binding, requesters, samples, endings, bind_names):
        lines += [f"[{server.key}] {line}" for line in part(server)]
    clean(server)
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
