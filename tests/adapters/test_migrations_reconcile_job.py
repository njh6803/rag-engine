"""마이그레이션 0009가 더하는 작업의 새 종류 `reconcile_knowledge_base`(group-kb 명세 "데이터
모델과 마이그레이션"). 제약은 위반하는 줄을 실제로 넣어 보는 것으로 확인한다.
"""

from typing import Literal
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql
from psycopg.types.json import Jsonb
from sqlalchemy.exc import IntegrityError
from tests.adapters.test_migrations import NOW

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

KIND = "reconcile_knowledge_base"
UNIQUE_INDEX = "uq_jobs_reconcile_knowledge_base_queued"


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


@pytest.fixture
def migrated_url(empty_database_url: str) -> str:
    _alembic(empty_database_url, "upgrade", "head")
    return empty_database_url


def _constraint_name(caught: pytest.ExceptionInfo[errors.IntegrityError]) -> str | None:
    return caught.value.diag.constraint_name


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


def _job_row(
    connection: psycopg.Connection,
    kind: str,
    status: str = "queued",
    *,
    document_id: UUID | None = None,
    source_id: UUID | None = None,
    options: Jsonb | None = None,
) -> UUID:
    values: dict[str, object] = {
        "kind": kind,
        "document_id": document_id,
        "source_id": source_id,
        "status": status,
        "run_after": NOW,
        "request_id": new_id(),
        "created_at": NOW,
    }
    if options is not None:
        values["options"] = options
    return _insert(connection, "jobs", **values)


def _reconcile(
    connection: psycopg.Connection, knowledge_base_id: UUID | None, status: str = "queued"
) -> None:
    options = {} if knowledge_base_id is None else {"knowledge_base_id": str(knowledge_base_id)}
    _job_row(connection, KIND, status, options=Jsonb(options))


def _count(connection: psycopg.Connection) -> tuple[int]:
    row = connection.execute("SELECT count(*) FROM jobs WHERE kind = %s", [KIND]).fetchone()
    assert row is not None
    (found,) = row
    return (found,)


def _index_definition(connection: psycopg.Connection, name: str) -> str:
    row = connection.execute(
        "SELECT indexdef FROM pg_indexes WHERE indexname = %s", [name]
    ).fetchone()
    assert row is not None, f"{name} 색인이 없다"
    definition: str = row[0]
    return definition


def test_작업의_종류_제약이_맞추기_작업을_받는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _reconcile(connection, new_id(), "succeeded")

        assert _count(connection) == (1,)


def test_맞추기_작업은_문서도_원천도_가리키지_않아야_한다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        source_id = _insert(connection, "sources", name="docs", kind="push")

        with pytest.raises(errors.CheckViolation) as with_source:
            _job_row(connection, KIND, source_id=source_id)
        with pytest.raises(errors.CheckViolation) as with_document:
            _job_row(connection, KIND, document_id=new_id())

    assert _constraint_name(with_source) == "ck_jobs_references_match_kind"
    assert _constraint_name(with_document) == "ck_jobs_references_match_kind"


def test_같은_지식베이스_UUID의_대기_작업_둘째는_제약에_걸린다(migrated_url: str) -> None:
    knowledge_base_id = new_id()
    with _connect(migrated_url) as connection:
        _reconcile(connection, knowledge_base_id)

        with pytest.raises(errors.UniqueViolation) as second:
            _reconcile(connection, knowledge_base_id)

    assert _constraint_name(second) == UNIQUE_INDEX


def test_UUID를_비운_대기_작업_둘째도_제약에_걸린다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _reconcile(connection, None)

        with pytest.raises(errors.UniqueViolation) as second:
            _reconcile(connection, None)

    assert _constraint_name(second) == UNIQUE_INDEX


def test_실행_중인_작업_옆에_대기_작업_하나는_들어간다(migrated_url: str) -> None:
    knowledge_base_id = new_id()
    with _connect(migrated_url) as connection:
        _reconcile(connection, knowledge_base_id, "running")
        _reconcile(connection, knowledge_base_id, "queued")
        _reconcile(connection, None, "running")
        _reconcile(connection, None, "queued")

        assert _count(connection) == (4,)


def test_다른_지식베이스_UUID의_대기_작업은_함께_둘_수_있다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _reconcile(connection, new_id())
        _reconcile(connection, new_id())
        _reconcile(connection, None)

        assert _count(connection) == (3,)


def test_끝난_작업은_같은_지식베이스의_새_대기_작업을_막지_않는다(migrated_url: str) -> None:
    knowledge_base_id = new_id()
    with _connect(migrated_url) as connection:
        _reconcile(connection, knowledge_base_id, "succeeded")
        _reconcile(connection, knowledge_base_id, "failed")
        _reconcile(connection, knowledge_base_id, "queued")

        assert _count(connection) == (3,)


def test_실행_중인_맞추기_작업_둘은_원천_단위_제약에_걸리지_않는다(migrated_url: str) -> None:
    # 원천 단위 작업의 "대기·실행 중인 것 하나" 제약에서 맞추기 작업을 뺐다. 빼지 않으면 원천이
    # 빈 값끼리 같은 값으로 보여 지식베이스가 달라도 둘째가 막힌다.
    with _connect(migrated_url) as connection:
        _reconcile(connection, new_id(), "running")
        _reconcile(connection, new_id(), "running")

        assert _count(connection) == (2,)


def test_정리_작업의_대기_작업_하나_제약은_그대로다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _job_row(connection, "cleanup", "queued")

        with pytest.raises(errors.UniqueViolation) as second:
            _job_row(connection, "cleanup", "running")

    assert _constraint_name(second) == "uq_jobs_source_id_kind_active"


def test_지식베이스_UUID를_빈_값끼리도_같은_값으로_보는_부분_유일_색인이다(
    migrated_url: str,
) -> None:
    with _connect(migrated_url) as connection:
        definition = _index_definition(connection, UNIQUE_INDEX)

    assert "UNIQUE" in definition
    assert "knowledge_base_id" in definition
    assert "NULLS NOT DISTINCT" in definition
    assert KIND in definition
    assert "queued" in definition and "running" not in definition


def test_맞추기_작업이_남아_있으면_0009를_내리다_멈추고_버전은_그대로다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        _reconcile(connection, new_id())

    # 멈춘 까닭은 옛 종류 제약을 다시 거는 자리에서 남은 맞추기 작업이 걸린 것이어야 한다.
    with pytest.raises(IntegrityError, match="ck_jobs_kind"):
        _alembic(empty_database_url, "downgrade", "0008")

    with _connect(empty_database_url) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        definition = _index_definition(connection, UNIQUE_INDEX)
    # 0010부터 0012까지 내린 것도 함께 되돌아간다.
    assert version == [("0012",)]
    assert "UNIQUE" in definition


def test_맞추기_작업이_없으면_0008로_내려가고_다시_오른다(empty_database_url: str) -> None:
    _alembic(empty_database_url, "upgrade", "head")

    _alembic(empty_database_url, "downgrade", "0008")
    with _connect(empty_database_url) as connection:
        with pytest.raises(errors.CheckViolation) as old_kind:
            _reconcile(connection, new_id())
        old_index = connection.execute(
            "SELECT 1 FROM pg_indexes WHERE indexname = %s", [UNIQUE_INDEX]
        ).fetchone()
        cleanup_definition = _index_definition(connection, "uq_jobs_source_id_kind_active")

    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        _reconcile(connection, new_id())

    assert _constraint_name(old_kind) == "ck_jobs_kind"
    assert old_index is None
    assert KIND not in cleanup_definition
