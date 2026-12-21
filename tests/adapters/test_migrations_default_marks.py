"""마이그레이션 0008이 더하는 그룹의 "기본" 표시와 지식베이스의 "리랭커 사용" 칸(group-kb 명세
"데이터 모델과 마이그레이션"). 지금 행의 값은 0007 버전에 행을 넣어 둔 뒤 올려서 본다.
"""

from typing import Literal
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql
from psycopg.types.json import Jsonb
from tests.adapters.test_migrations import NOW

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id


def _connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, autocommit=True)


def _alembic(url: str, action: Literal["upgrade", "downgrade"], revision: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.attributes["url"] = async_database_url(url)
    if action == "upgrade":
        command.upgrade(config, revision)
    else:
        command.downgrade(config, revision)


def _insert(connection: psycopg.Connection, table: str, **values: object) -> UUID:
    row = {"id": new_id(), **values}
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(column) for column in row),
        sql.SQL(", ").join(sql.Placeholder() for _ in row),
    )
    connection.execute(query, list(row.values()))
    identifier = row["id"]
    assert isinstance(identifier, UUID)
    return identifier


def _knowledge_base(connection: psycopg.Connection, name: str, **overrides: object) -> UUID:
    values: dict[str, object] = {
        "name": name,
        "embedding_endpoint": "http://tei:80",
        "embedding_model": "BAAI/bge-m3",
        "embedding_dimensions": 1024,
        "chunking_strategy": "structure_first",
        "chunk_tokens": 512,
        "chunk_overlap_tokens": 64,
    }
    values.update(overrides)
    return _insert(connection, "knowledge_bases", **values)


def _constraint_name(caught: pytest.ExceptionInfo[errors.UniqueViolation]) -> str | None:
    return caught.value.diag.constraint_name


def _column_names(connection: psycopg.Connection, table: str) -> set[str]:
    rows = connection.execute(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = %s",
        [table],
    ).fetchall()
    return {name for (name,) in rows}


@pytest.fixture
def at_0007(empty_database_url: str) -> str:
    _alembic(empty_database_url, "upgrade", "0007")
    return empty_database_url


def test_이름이_default인_그룹에만_기본_표시가_서고_다른_그룹에는_서지_않는다(at_0007: str) -> None:
    with _connect(at_0007) as connection:
        _insert(connection, "groups", name="default")
        _insert(connection, "groups", name="영업")
        _insert(connection, "groups", name="Default")

    _alembic(at_0007, "upgrade", "0008")

    with _connect(at_0007) as connection:
        rows = connection.execute("SELECT name, is_default FROM groups").fetchall()
    assert dict(rows) == {"Default": False, "default": True, "영업": False}


def test_그룹이_없는_데이터베이스도_올라가고_새_그룹의_표시는_꺼져_있다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")

    with _connect(empty_database_url) as connection:
        _insert(connection, "groups", name="영업")
        row = connection.execute("SELECT is_default FROM groups").fetchone()

    assert row == (False,)


def test_기본_표시가_선_그룹은_하나뿐이다(empty_database_url: str) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        _insert(connection, "groups", name="첫째", is_default=True)
        _insert(connection, "groups", name="둘째", is_default=False)
        _insert(connection, "groups", name="셋째", is_default=False)

        with pytest.raises(errors.UniqueViolation) as second:
            _insert(connection, "groups", name="넷째", is_default=True)

    assert _constraint_name(second) == "uq_groups_is_default"


def test_리랭커_사용은_리랭커_주소나_최소_점수_기본값이_있는_행에서_참으로_채워진다(
    at_0007: str,
) -> None:
    with _connect(at_0007) as connection:
        _knowledge_base(
            connection, "주소있음", reranker_endpoint="http://reranker:80", reranker_model="r"
        )
        _knowledge_base(connection, "점수만있음", min_score=0.3)
        _knowledge_base(connection, "둘다없음")
        _knowledge_base(
            connection,
            "둘다있음",
            reranker_endpoint="http://reranker:80",
            reranker_model="r",
            min_score=0.5,
        )

    _alembic(at_0007, "upgrade", "0008")

    with _connect(at_0007) as connection:
        rows = connection.execute("SELECT name, reranker_enabled FROM knowledge_bases").fetchall()
    assert dict(rows) == {"점수만있음": True, "주소있음": True, "둘다없음": False, "둘다있음": True}


def test_지식베이스를_새로_넣을_때_리랭커_사용을_적지_않으면_꺼져_있다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")

    with _connect(empty_database_url) as connection:
        _knowledge_base(connection, "새것")
        row = connection.execute("SELECT reranker_enabled FROM knowledge_bases").fetchone()

    assert row == (False,)


def test_올려도_색인_버전과_지식베이스의_다른_칸은_그대로다(at_0007: str) -> None:
    with _connect(at_0007) as connection:
        knowledge_base_id = _knowledge_base(connection, "default", is_default=True, min_score=0.2)
        _insert(
            connection,
            "index_versions",
            knowledge_base_id=knowledge_base_id,
            schema_version=1,
            embedding_endpoint="http://tei:80",
            embedding_model="BAAI/bge-m3",
            embedding_dimensions=1024,
            chunking_config=Jsonb({"strategy": "structure_first"}),
            chunking_hash="h",
            tokenizer_version="t",
            status="current",
            created_at=NOW,
        )
        before = _snapshot(connection)

    _alembic(at_0007, "upgrade", "0008")

    with _connect(at_0007) as connection:
        assert _snapshot(connection) == before


def _snapshot(connection: psycopg.Connection) -> tuple[list[tuple[object, ...]], ...]:
    return (
        connection.execute(
            "SELECT id, name, description, embedding_endpoint, embedding_model,"
            " embedding_dimensions, reranker_endpoint, reranker_model, chunking_strategy,"
            " chunk_tokens, chunk_overlap_tokens, current_index_version_id, is_default, min_score"
            " FROM knowledge_bases ORDER BY name"
        ).fetchall(),
        connection.execute("SELECT * FROM index_versions ORDER BY id").fetchall(),
    )


def test_0008을_내리면_두_칸이_사라지고_다시_올라간다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    _alembic(empty_database_url, "downgrade", "0007")

    with _connect(empty_database_url) as connection:
        group_columns = _column_names(connection, "groups")
        knowledge_base_columns = _column_names(connection, "knowledge_bases")
        version = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        indexes = connection.execute(
            "SELECT indexname FROM pg_indexes WHERE indexname = 'uq_groups_is_default'"
        ).fetchall()

    assert "is_default" not in group_columns
    assert "reranker_enabled" not in knowledge_base_columns
    assert version == [("0007",)]
    assert indexes == []

    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        assert "is_default" in _column_names(connection, "groups")
        assert "reranker_enabled" in _column_names(connection, "knowledge_bases")
