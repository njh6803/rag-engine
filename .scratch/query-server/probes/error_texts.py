"""조회의 SQL 문이 실패할 때 데이터베이스가 주는 오류 글에 무엇이 섞여 오는지 본다. 명세가 이 글을
부른 쪽에 돌려주기로 했기 때문이다(ADR 0047).

    export QS_LAB_PASSWORD=<버릴 비밀번호>
    uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
        python .scratch/query-server/probes/error_texts.py \
        > .scratch/query-server/probes/error_texts.out.txt

표 `qs_people`에는 두 사람의 행이 있다. 1번의 번호는 `1001`, 2번의 번호는 `K-2002`다. 묻는 사람은
언제나 1번이고 `K-2002`는 남의 값이다. 출력은 지어낸 값뿐이라 오류 글을 그대로 찍는다.

무엇을 재는지(데이터베이스마다)
- a. 글자로 적힌 번호 칼럼을 수로 바꿔 견주는 SQL 문이다. 1번만 찾는데 오류 글에 남의 값 `K-2002`가
  들어 있는지 본다. 바꾸는 함수를 적은 것과, 칼럼을 수와 바로 견준 것을 함께 본다.
- b. 정수 칼럼을 글자로 넘긴 요청자의 식별자 `1001-A`와 견주는 SQL 문이다. 오류 글에 넘긴 값이 들어
  있는지 본다.
- c. 낱말 하나를 틀리게 적은 SQL 문이다. 오류 글에 SQL 문에 적은 표의 이름이 들어 있는지 본다.

SQLAlchemy가 덧붙이는 SQL 문과 넘긴 값의 줄은 빼고, 드라이버가 준 오류의 글만 본다. 표는
데이터베이스 `qs_probe`(Oracle은 계정 `qs_probe`)에 짓고 끝나면 지운다. 다섯을 모두 돌아도 10초가
걸리지 않는다.
"""

import sys
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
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

OTHER: Final = "K-2002"
SENT: Final = "1001-A"
PEOPLE: Final = "qs_people"
TABLE: Final = {
    "postgresql": "id int, code varchar(50)",
    "mariadb": "id int, code varchar(50)",
    "mysql": "id int, code varchar(50)",
    "sqlserver": "id int, code nvarchar(50)",
    "oracle": "id number(10), code varchar2(50)",
}
AS_NUMBER: Final = {
    "postgresql": "CAST(code AS integer)",
    "mariadb": "CAST(code AS SIGNED)",
    "mysql": "CAST(code AS SIGNED)",
    "sqlserver": "CAST(code AS int)",
    "oracle": "TO_NUMBER(code)",
}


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
    run_all(
        make_engine(server, account(server)),
        [
            f"CREATE TABLE qs_people ({TABLE[server.key]})",
            "INSERT INTO qs_people VALUES (1, '1001')",
            f"INSERT INTO qs_people VALUES (2, '{OTHER}')",
        ],
    )
    if server.key == "oracle":
        wait_readable(make_engine(server, WORK, read_only=True), "SELECT COUNT(*) FROM qs_people")


def ask(server: Server, sql: str, values: Mapping[str, object]) -> tuple[bool, str]:
    """제품이 할 방법대로 실행한다. 오류가 났는지와, 오류의 글이나 받은 행을 낸다."""
    engine = make_engine(server, account(server), seconds=10, read_only=True)
    connection = engine.connect().execution_options(stream_results=True)
    try:
        rows = [tuple(row) for row in connection.execute(text(sql), dict(values)).fetchmany(11)]
    except Exception as error:
        return True, brief(error, limit=400)
    finally:
        leave(connection)
    return False, f"{len(rows)}행 {rows!r}"


def measure(server: Server) -> list[str]:
    lines = ["", f"== {server.name}: {versions(server)}"]
    prepare(server)
    cases: tuple[tuple[str, str, dict[str, object], str, str], ...] = (
        (
            "a. 칼럼을 수로 바꾸는 함수",
            f"SELECT code FROM qs_people WHERE {AS_NUMBER[server.key]} = 1001",
            {},
            OTHER,
            "남의 값이",
        ),
        (
            "a. 칼럼을 수와 바로 견줌",
            "SELECT code FROM qs_people WHERE code = 1001",
            {},
            OTHER,
            "남의 값이",
        ),
        (
            "b. 정수 칼럼과 견준 식별자",
            "SELECT code FROM qs_people WHERE id = :requester_id",
            {"requester_id": SENT},
            SENT,
            "넘긴 식별자가",
        ),
        ("c. 틀린 낱말", f"SELECT code FRM {PEOPLE} WHERE id = 1", {}, PEOPLE, "표 이름이"),
    )
    for label, sql, values, wanted, name in cases:
        failed, message = ask(server, sql, values)
        if failed:
            found = "있다" if wanted in message else "없다"
            lines.append(f"[{server.key}] {label}: 오류 글에 {name} {found}. {message}")
        else:
            lines.append(f"[{server.key}] {label}: 오류가 나지 않았다. {message}")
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
