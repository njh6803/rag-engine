"""마이그레이션 0016: 검색 사본의 상태와 반영 대기 표시의 표를 더한다(qdrant-search 티켓 10)."""

from typing import Literal
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

TABLES = {"search_copies", "search_copy_marks"}


def _alembic(url: str, action: Literal["upgrade", "downgrade"], revision: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.attributes["url"] = async_database_url(url)
    if action == "upgrade":
        command.upgrade(config, revision)
    else:
        command.downgrade(config, revision)


def _tables(url: str) -> set[str]:
    with psycopg.connect(url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    return {name for (name,) in rows}


def _insert_version(url: str) -> UUID:
    """주인 없는 색인 버전 한 행. 지식베이스 없이 넣을 수 있어 표 하나만 본다."""
    version_id = new_id()
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO index_versions (id, schema_version, embedding_endpoint, embedding_model,"
            " embedding_dimensions, chunking_config, chunking_hash, tokenizer_version, status,"
            " created_at) VALUES (%s, 1, 'http://tei:80', 'BAAI/bge-m3', 1024, '{}', 'h', '1',"
            " 'retired', now())",
            [version_id],
        )
    return version_id


def _insert_copy(connection: psycopg.Connection, version_id: UUID) -> None:
    connection.execute(
        "INSERT INTO search_copies (index_version_id, copy_id, format_version, fill_started_at)"
        " VALUES (%s, %s, 1, now())",
        [version_id, new_id()],
    )


def _insert_mark(connection: psycopg.Connection, version_id: UUID) -> None:
    """문서 행이 없는 문서의 표시. 표시는 문서를 외래 키로 가리키지 않는다."""
    connection.execute(
        "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
        " left_by_chunk_change, first_marked_at) VALUES (%s, %s, false, true, now())",
        [new_id(), version_id],
    )


def _count(connection: psycopg.Connection, table: str) -> int:
    query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
    row = connection.execute(query).fetchone()
    assert row is not None
    return row[0]


def test_0016을_올리면_빈_표_둘이_생기고_내리면_사라진다(empty_database_url: str) -> None:
    _alembic(empty_database_url, "upgrade", "0015")
    _insert_version(empty_database_url)

    _alembic(empty_database_url, "upgrade", "0016")

    assert TABLES <= _tables(empty_database_url)
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        assert [_count(connection, table) for table in sorted(TABLES)] == [0, 0]

    _alembic(empty_database_url, "downgrade", "0015")

    assert TABLES.isdisjoint(_tables(empty_database_url))


def test_버전_행을_지우면_사본의_상태와_표시가_함께_지워진다(empty_database_url: str) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    version_id = _insert_version(empty_database_url)
    kept = _insert_version(empty_database_url)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        for each in (version_id, kept):
            _insert_copy(connection, each)
            _insert_mark(connection, each)

        connection.execute("DELETE FROM index_versions WHERE id = %s", [version_id])

        assert [_count(connection, table) for table in sorted(TABLES)] == [1, 1]


def test_표시의_번호는_데이터베이스가_매기고_없는_버전의_표시는_받지_않는다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    version_id = _insert_version(empty_database_url)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        _insert_mark(connection, version_id)
        _insert_mark(connection, version_id)
        numbers = [
            row[0]
            for row in connection.execute("SELECT number FROM search_copy_marks ORDER BY number")
        ]
        with pytest.raises(errors.ForeignKeyViolation):
            _insert_mark(connection, new_id())

    assert len(set(numbers)) == 2
