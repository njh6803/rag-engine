"""진짜 도구로 테스트 데이터베이스를 뜨고 되돌린다(backup-upgrade 티켓 03).

도구는 테스트 데이터베이스 컨테이너 안에서 띄운다(`tests/support/pg_container_tools.py`). 개발 PC와
CI의 러너에는 PostgreSQL 18의 도구가 없을 수 있어서다. 같은 데이터베이스를 따로 두 번 뜬 덤프끼리
바이트가 달랐으므로 되돌린 데이터베이스의 내용으로 "같다"를 판정한다(`database_snapshot`).
"""

from collections.abc import Callable, Iterator
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from psycopg import sql
from tests.support.database_snapshot import (
    CONTAINER_PREFIX,
    schema_only_dump,
    snapshot,
    unpacked_sql,
)

from rag_engine.adapters.pg_tools import PgTools
from rag_engine.domain.errors import DatabaseToolError
from rag_engine.domain.ports import ToolStderr

# 끝 40바이트를 뗀 덤프를 목차만 읽는 `pg_restore --list`는 잡지 못했다(명세 "복원"의 확인 6).
TRUNCATED_BYTES = 40


def make_tools(url: str) -> PgTools:
    return PgTools(url, prefix=CONTAINER_PREFIX)


def fill_probe_table(url: str) -> None:
    """제품의 표 말고도 글자, 바이트, 줄바꿈이 든 표를 하나 둔다."""
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "CREATE TABLE probe_items (id serial PRIMARY KEY, body text, raw bytea, vec vector(3))"
        )
        connection.execute("CREATE INDEX probe_items_body ON probe_items (body)")
        connection.execute(
            "INSERT INTO probe_items (body, raw, vec) VALUES "
            "('한글과 줄바꿈\r\n과 탭\t', '\\x0d0a1a00ff', '[1,2,3]'), "
            "('둘째', '\\x', NULL)"
        )


@pytest.fixture
def source_url(seeded_database_url: str) -> str:
    fill_probe_table(seeded_database_url)
    return seeded_database_url


def dump_of(url: str) -> list[bytes]:
    return list(make_tools(url).dump())


def test_뜬_덤프로_빈_데이터베이스에_되돌리면_견준_항목이_처음과_같다(
    source_url: str, empty_database_url: str
) -> None:
    dump = dump_of(source_url)

    make_tools(empty_database_url).restore(dump)

    assert snapshot(empty_database_url) == snapshot(source_url)
    assert schema_only_dump(empty_database_url) == schema_only_dump(source_url)


def test_뜬_덤프로_바뀐_같은_데이터베이스에_되돌리면_처음과_같고_뒤에_만든_것은_사라진다(
    source_url: str,
) -> None:
    before = snapshot(source_url)
    before_schema = schema_only_dump(source_url)
    dump = dump_of(source_url)
    with psycopg.connect(source_url, autocommit=True) as connection:
        connection.execute("DELETE FROM probe_items")
        connection.execute("DROP INDEX probe_items_body")
        connection.execute("CREATE TABLE made_later (id integer)")

    make_tools(source_url).restore(dump)

    assert snapshot(source_url) == before
    assert schema_only_dump(source_url) == before_schema


def test_푼_SQL에는_주인과_권한을_정하는_줄이_없다(source_url: str) -> None:
    dump = b"".join(dump_of(source_url))

    unpacked = unpacked_sql(dump, source_url)

    lines = unpacked.splitlines()
    assert not [line for line in lines if " OWNER TO " in line]
    # 권한 줄이 있으면 역할이 다른 서버에 되돌릴 때 실패한다. 명세는 `--no-acl`을 더하지 않았다.
    assert not [line for line in lines if line.startswith(("GRANT ", "REVOKE "))]


def test_틀린_비밀번호로는_뜨지_못한다(source_url: str, capfd: pytest.CaptureFixture[str]) -> None:
    parts = urlsplit(source_url)
    wrong = urlunsplit(parts._replace(netloc=f"rag_test:wrong@{parts.hostname}:{parts.port}"))

    with pytest.raises(DatabaseToolError) as caught:
        list(make_tools(wrong).dump(stderr=ToolStderr.TERMINAL))

    assert (caught.value.tool, caught.value.exit_code) == ("pg_dump", 1)
    # 컨테이너를 못 찾아 실패한 것과 가리려고, 도구가 낸 까닭이 비밀번호 인증 실패인지 본다.
    assert "password authentication failed" in capfd.readouterr().err


def test_끝_40바이트를_뗀_덤프는_풀어_볼_때_실패로_가려진다(source_url: str) -> None:
    dump = b"".join(dump_of(source_url))
    tools = make_tools(source_url)

    tools.verify([dump])
    with pytest.raises(DatabaseToolError) as caught:
        tools.verify([dump[:-TRUNCATED_BYTES]])

    assert caught.value.tool == "pg_restore"


def test_끝이_잘린_덤프를_되돌리면_실패하고_데이터베이스는_그대로다(
    make_seeded_database: Callable[[], str], source_url: str
) -> None:
    dump = b"".join(dump_of(source_url))
    target = make_seeded_database()
    before = snapshot(target)

    with pytest.raises(DatabaseToolError) as caught:
        make_tools(target).restore([dump[:-TRUNCATED_BYTES]])

    assert caught.value.tool == "pg_restore"
    assert snapshot(target) == before


def test_되돌리는_도중_pg_restore가_죽으면_실패하고_데이터베이스는_그대로다(
    monkeypatch: pytest.MonkeyPatch, make_seeded_database: Callable[[], str], source_url: str
) -> None:
    dump = dump_of(source_url)
    target = make_seeded_database()
    before = snapshot(target)
    # 푼 SQL이 스키마를 다시 만드는 문장 몇 개를 낸 자리에서 죽는다.
    monkeypatch.setenv("PG_CONTAINER_TOOLS_DIE_AFTER_BYTES", "3000")

    with pytest.raises(DatabaseToolError) as caught:
        make_tools(target).restore(dump)

    assert (caught.value.tool, caught.value.exit_code) == ("pg_restore", 1)
    assert snapshot(target) == before


def test_덤프를_내는_쪽이_마지막_바이트_뒤에_실패해도_데이터베이스는_그대로다(
    make_seeded_database: Callable[[], str], source_url: str
) -> None:
    dump = dump_of(source_url)
    target = make_seeded_database()
    before = snapshot(target)

    def broken_after_last_byte() -> Iterator[bytes]:
        yield from dump
        raise RuntimeError("끝의 검사가 실패했다")

    with pytest.raises(RuntimeError, match="끝의 검사가 실패했다"):
        make_tools(target).restore(broken_after_last_byte())

    assert snapshot(target) == before


def test_부르는_쪽이_준_SQL은_덤프와_같은_트랜잭션으로_들어가고_표_이름에_스키마를_붙여_쓴다(
    make_seeded_database: Callable[[], str], source_url: str
) -> None:
    dump = dump_of(source_url)
    target = make_seeded_database()

    make_tools(target).restore(dump, after_dump_sql="UPDATE public.probe_items SET body = '바꿈'")

    with psycopg.connect(target) as connection:
        bodies = connection.execute("SELECT DISTINCT body FROM probe_items").fetchall()
    assert bodies == [("바꿈",)]


def test_부르는_쪽이_준_SQL이_실패하면_덤프도_들어가지_않는다(
    make_seeded_database: Callable[[], str], source_url: str
) -> None:
    dump = dump_of(source_url)
    target = make_seeded_database()
    before = snapshot(target)

    with pytest.raises(DatabaseToolError) as caught:
        make_tools(target).restore(dump, after_dump_sql="SELECT 1 / 0")

    assert caught.value.tool == "psql"
    assert snapshot(target) == before


COPY_TABLES = ("search_copies", "search_copy_marks")


def row_counts(url: str, tables: tuple[str, ...]) -> list[int]:
    with psycopg.connect(url) as connection:
        counts: list[int] = []
        for table in tables:
            query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            row = connection.execute(query).fetchone()
            assert row is not None
            counts.append(row[0])
    return counts


def test_검색_사본의_상태와_표시는_모양만_담아_되돌리면_빈_표다(
    source_url: str, empty_database_url: str
) -> None:
    # 백업은 Qdrant의 컬렉션을 담지 않는다. 두 표가 비어 있어야 복원한 서버가 사본을 새로 채운다.
    with psycopg.connect(source_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO search_copies (index_version_id, copy_id, format_version, fill_started_at,"
            " filled_at) SELECT id, gen_random_uuid(), 1, now(), now() FROM index_versions"
        )
        connection.execute(
            "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
            " left_by_chunk_change, first_marked_at)"
            " SELECT gen_random_uuid(), id, false, true, now() FROM index_versions"
        )
    assert all(row_counts(source_url, COPY_TABLES))

    make_tools(empty_database_url).restore(dump_of(source_url))

    assert row_counts(empty_database_url, COPY_TABLES) == [0, 0]
    assert schema_only_dump(empty_database_url) == schema_only_dump(source_url)
