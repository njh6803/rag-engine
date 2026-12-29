"""마이그레이션 0014: 색인 버전에 재색인 기록의 칸 일곱을 더한다(qdrant-search 티켓 03)."""

from typing import Literal

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

RECORD_COLUMNS = (
    "reindex_reasons",
    "changed_chunking",
    "finished_at",
    "outcome",
    "failed_searchable",
    "failed_missing",
    "top_failure_code",
)


def _alembic(url: str, action: Literal["upgrade", "downgrade"], revision: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.attributes["url"] = async_database_url(url)
    if action == "upgrade":
        command.upgrade(config, revision)
    else:
        command.downgrade(config, revision)


def _columns(url: str) -> set[str]:
    with psycopg.connect(url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'index_versions'"
        ).fetchall()
    return {name for (name,) in rows}


def _insert_version(url: str) -> None:
    """주인 없는 색인 버전 한 행. 지식베이스 없이 넣을 수 있어 표 하나만 본다."""
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO index_versions (id, schema_version, embedding_endpoint, embedding_model,"
            " embedding_dimensions, chunking_config, chunking_hash, tokenizer_version, status,"
            " created_at) VALUES (%s, 1, 'http://tei:80', 'BAAI/bge-m3', 1024, '{}', 'h', '1',"
            " 'retired', now())",
            [new_id()],
        )


def test_0014를_올리면_있던_색인_버전의_기록_칸은_비어_있고_내리면_칸이_사라진다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "0013")
    _insert_version(empty_database_url)

    _alembic(empty_database_url, "upgrade", "head")

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT reindex_reasons, changed_chunking, finished_at, outcome, failed_searchable,"
            " failed_missing, top_failure_code FROM index_versions"
        ).fetchone()
    assert row == (None,) * len(RECORD_COLUMNS)

    _alembic(empty_database_url, "downgrade", "0013")

    assert set(RECORD_COLUMNS).isdisjoint(_columns(empty_database_url))


def test_재색인_결과는_switched와_kept만_받는다(empty_database_url: str) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    _insert_version(empty_database_url)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        connection.execute("UPDATE index_versions SET outcome = 'switched'")
        connection.execute("UPDATE index_versions SET outcome = 'kept'")
        with pytest.raises(errors.CheckViolation) as refused:
            connection.execute("UPDATE index_versions SET outcome = 'other'")

    assert refused.value.diag.constraint_name == "ck_index_versions_outcome"
