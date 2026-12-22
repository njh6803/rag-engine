"""마이그레이션 0007이 더하는 백업 예약의 표와 작업의 새 종류 `backup`(backup-upgrade 명세 "데이터
모델과 스키마"). 제약은 위반하는 줄을 실제로 넣어 보는 것으로 확인한다.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql
from sqlalchemy.exc import IntegrityError
from tests.adapters.test_migrations import CORE_TABLES, NOW
from tests.adapters.test_migrations_admin import ADMIN_TABLES

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

TABLES_AT_0006 = CORE_TABLES | {"sync_records"} | ADMIN_TABLES
LATER = datetime(2026, 12, 8, 2, 0, tzinfo=UTC)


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


def _table_names(connection: psycopg.Connection) -> set[str]:
    return {
        name
        for (name,) in connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    }


def _nullable_columns(connection: psycopg.Connection, table: str) -> Mapping[str, str]:
    """칸 이름에서 널 허용 여부(`YES`·`NO`)로 가는 표."""
    rows = connection.execute(
        "SELECT column_name, is_nullable FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = %s",
        [table],
    ).fetchall()
    return dict(rows)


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


def _schedule(connection: psycopg.Connection, name: str = "daily", **overrides: object) -> UUID:
    values: dict[str, object] = {
        "name": name,
        "schedule": "0 2 * * *",
        "retention": 7,
        "enabled": True,
        "next_run_at": LATER,
        "created_at": NOW,
        "updated_at": NOW,
    }
    values.update(overrides)
    return _insert(connection, "backup_schedules", **values)


def _job(
    connection: psycopg.Connection,
    kind: str,
    status: str = "queued",
    **overrides: object,
) -> UUID:
    values: dict[str, object] = {
        "kind": kind,
        "status": status,
        "run_after": NOW,
        "request_id": new_id(),
        "created_at": NOW,
    }
    values.update(overrides)
    return _insert(connection, "jobs", **values)


def test_백업_예약의_표는_여덟_칸을_가지고_다음_실행_시각만_비울_수_있다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        nullable = _nullable_columns(connection, "backup_schedules")

    assert nullable == {
        "id": "NO",
        "name": "NO",
        "schedule": "NO",
        "retention": "NO",
        "enabled": "NO",
        "next_run_at": "YES",
        "created_at": "NO",
        "updated_at": "NO",
    }


def test_꺼진_예약은_다음_실행_시각을_비운_채_넣을_수_있다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _schedule(connection, enabled=False, next_run_at=None)

        row = connection.execute("SELECT enabled, next_run_at FROM backup_schedules").fetchone()

    assert row == (False, None)


def test_백업_예약의_이름은_설치_안에서_하나뿐이다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _schedule(connection, "daily")

        with pytest.raises(errors.UniqueViolation) as second:
            _schedule(connection, "daily")

    assert _constraint_name(second) == "uq_backup_schedules_name"


def test_백업_작업은_원천도_문서도_가리키지_않고_넣을_수_있다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _job(connection, "backup")

        count = connection.execute("SELECT count(*) FROM jobs WHERE kind = 'backup'").fetchone()

    assert count == (1,)


def test_백업_작업이_원천이나_문서를_가리키면_거부한다(migrated_url: str) -> None:
    # 값 검사(CHECK)는 줄을 넣을 때 바로 걸려 외래 키보다 먼저 판정하므로 없는 ID로 충분하다.
    with _connect(migrated_url) as connection:
        with pytest.raises(errors.CheckViolation) as with_source:
            _job(connection, "backup", source_id=new_id())
        with pytest.raises(errors.CheckViolation) as with_document:
            _job(connection, "backup", document_id=new_id())

    assert _constraint_name(with_source) == "ck_jobs_references_match_kind"
    assert _constraint_name(with_document) == "ck_jobs_references_match_kind"


def test_백업_작업은_대기_중이거나_실행_중이면_하나뿐이다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _job(connection, "backup", status="succeeded")
        _job(connection, "backup", status="queued")

        with pytest.raises(errors.UniqueViolation) as second:
            _job(connection, "backup", status="running")
        # 다른 종류의 작업은 백업 작업과 함께 둘 수 있다.
        _job(connection, "cleanup", status="queued")

    assert _constraint_name(second) == "uq_jobs_source_id_kind_active"


def test_0007을_내리면_백업_예약의_표가_사라지고_백업_종류가_거부되며_다시_올라간다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    _alembic(empty_database_url, "downgrade", "0006")

    with _connect(empty_database_url) as connection:
        tables = _table_names(connection)
        version = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        with pytest.raises(errors.CheckViolation) as old_kind:
            _job(connection, "backup")

    assert tables == TABLES_AT_0006 | {"alembic_version"}
    assert version == [("0006",)]
    assert _constraint_name(old_kind) == "ck_jobs_kind"

    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        assert "backup_schedules" in _table_names(connection)
        _job(connection, "backup")


def test_백업_작업이_남아_있으면_0007을_내리다_멈추고_버전은_그대로다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        _job(connection, "backup")

    # 멈춘 까닭은 옛 종류 제약을 다시 거는 자리에서 남은 `backup` 행이 걸린 것이어야 한다.
    with pytest.raises(IntegrityError, match="ck_jobs_kind"):
        _alembic(empty_database_url, "downgrade", "0006")

    with _connect(empty_database_url) as connection:
        version = connection.execute("SELECT version_num FROM alembic_version").fetchall()
        tables = _table_names(connection)
    # 내리기는 한 트랜잭션이라 0008부터 0010까지 내린 것도 함께 되돌아가 버전은 머리(0010)로
    # 남는다.
    assert version == [("0010",)]
    assert "backup_schedules" in tables
