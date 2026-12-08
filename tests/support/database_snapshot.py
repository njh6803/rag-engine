"""데이터베이스가 "처음과 같다"를 판정하는 견줌 도우미(backup-upgrade 티켓 03).

같은 데이터베이스를 따로 두 번 뜬 덤프끼리 바이트가 달랐으므로(프로브 `pg-tools-docker-exec`) 덤프
파일의 해시가 아니라 되돌린 데이터베이스의 내용으로 "같다"를 판정한다. 견주는 것은 명세 "복원"의
여덟 항목이다. 여덟 가운데 일곱은 확장, 표, 시퀀스, 색인의 정의, `public` 스키마의 주인과
권한과 설명, 표마다의 행 수와 내용, 구조만 뜬 덤프의 글이고, 이 파일과 시험이 견준다. 여덟째인
`\\dn+ public`의 출력은 같은 정보(주인, 권한, 설명)를 `pg_namespace`에서 읽어 견준다. 글자 그대로의
`\\dn+` 출력은 견주지 않는다. 푼 SQL에 권한 줄이 없는지는 시험이 따로 본다.

도구는 테스트 데이터베이스 컨테이너 안에서 띄운다(`tests/support/pg_container_tools.py`).
"""

import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import psycopg
from psycopg import sql

CONTAINER_TOOLS = Path(__file__).with_name("pg_container_tools.py")
# 어댑터의 앞머리 낱말. 운영에서는 비고 시험은 이 도우미를 끼운다.
CONTAINER_PREFIX = [sys.executable, str(CONTAINER_TOOLS)]


def _strings(rows: list[tuple[object, ...]]) -> list[str]:
    return [str(row) for row in rows]


def snapshot(url: str) -> dict[str, list[str]]:
    """데이터베이스의 여덟 항목 가운데 접속해서 읽는 여섯. 표마다의 행 수와 내용은 정렬한 줄의
    해시다."""
    with psycopg.connect(url) as connection:
        tables = [
            str(name)
            for (name,) in connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1"
            ).fetchall()
        ]
        rows = [
            str(
                connection.execute(
                    sql.SQL(
                        "SELECT {}, count(*), md5(coalesce(string_agg(t::text, E'\\n' "
                        "ORDER BY t::text), '')) FROM public.{} t"
                    ).format(sql.Literal(table), sql.Identifier(table))
                ).fetchone()
            )
            for table in tables
        ]
        return {
            "extensions": _strings(
                connection.execute(
                    "SELECT extname, extversion FROM pg_extension ORDER BY 1"
                ).fetchall()
            ),
            "tables": _strings(
                connection.execute(
                    "SELECT tablename, tableowner FROM pg_tables "
                    "WHERE schemaname = 'public' ORDER BY 1"
                ).fetchall()
            ),
            "sequences": _strings(
                connection.execute(
                    "SELECT sequencename, last_value FROM pg_sequences "
                    "WHERE schemaname = 'public' ORDER BY 1"
                ).fetchall()
            ),
            "indexes": _strings(
                connection.execute(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE schemaname = 'public' ORDER BY 1"
                ).fetchall()
            ),
            "public_schema": _strings(
                connection.execute(
                    "SELECT pg_get_userbyid(nspowner), nspacl::text, "
                    "obj_description(oid, 'pg_namespace') FROM pg_namespace "
                    "WHERE nspname = 'public'"
                ).fetchall()
            ),
            "rows": rows,
        }


def _connection_arguments(url: str) -> list[str]:
    parts = urlsplit(url)
    assert parts.port is not None, "시험의 접속 주소에는 포트가 있다"
    return [
        "-w",
        "-h",
        parts.hostname or "",
        "-p",
        str(parts.port),
        "-U",
        unquote(parts.username or ""),
        "-d",
        parts.path.removeprefix("/"),
    ]


def _run(tool: str, arguments: list[str], url: str, stdin: bytes | None = None) -> str:
    password = unquote(urlsplit(url).password or "")
    done = subprocess.run(
        [*CONTAINER_PREFIX, tool, *arguments],
        input=stdin,
        capture_output=True,
        env={**os.environ, "PGPASSWORD": password},
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    return done.stdout.decode()


def _without_random_keys(text: str) -> str:
    """`pg_dump`와 `pg_restore`가 실행마다 다른 키로 내는 `\\restrict`와 `\\unrestrict` 줄을
    뺀다."""
    return "\n".join(
        line for line in text.splitlines() if not line.startswith(("\\restrict", "\\unrestrict"))
    )


def schema_only_dump(url: str) -> str:
    """구조만 뜬 덤프의 글(`pg_dump --schema-only`)."""
    return _without_random_keys(
        _run("pg_dump", ["--schema-only", *_connection_arguments(url)], url)
    )


def unpacked_sql(dump: bytes, url: str) -> str:
    """덤프를 되돌리기와 같은 꼴(`pg_restore --no-owner -f -`)로 푼 SQL."""
    return _run("pg_restore", ["--no-owner", "-f", "-"], url, dump)
