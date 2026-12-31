"""마이그레이션 0006이 더하는 운영자 계정과 로그인 쪽 표 여섯, `search_timings`, 동기화 기록의 칸
둘(admin 명세 "데이터 모델과 스키마"). 제약은 위반하는 줄을 실제로 넣어 보는 것으로 확인한다.

도우미는 `test_migrations.py`의 것을 쓴다.
"""

from collections.abc import Mapping
from typing import Literal
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql
from psycopg.types.json import Jsonb
from tests.adapters.test_migrations import CORE_TABLES, NOW

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

OPERATOR_TABLES = {
    "operator_accounts",
    "login_sessions",
    "refresh_tokens",
    "password_links",
    "signing_keys",
    "login_events",
}
ADMIN_TABLES = OPERATOR_TABLES | {"search_timings"}
TABLES_AT_0005 = CORE_TABLES | {"sync_records"}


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


def _constraint_name(caught: pytest.ExceptionInfo[errors.IntegrityError]) -> str | None:
    return caught.value.diag.constraint_name


def _columns(connection: psycopg.Connection, table: str) -> Mapping[str, tuple[str, str]]:
    """칸 이름에서 (널 허용, 기본값 식)으로 가는 표."""
    rows = connection.execute(
        "SELECT column_name, is_nullable, column_default FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = %s",
        [table],
    ).fetchall()
    return {name: (nullable, default) for name, nullable, default in rows}


def _index_definition(connection: psycopg.Connection, name: str) -> str:
    row = connection.execute(
        "SELECT indexdef FROM pg_indexes WHERE indexname = %s", [name]
    ).fetchone()
    assert row is not None, f"{name} 색인이 없다"
    definition: str = row[0]
    return definition


def _index_predicate(connection: psycopg.Connection, name: str) -> str:
    row = connection.execute(
        "SELECT pg_get_expr(indpred, indrelid) FROM pg_index WHERE indexrelid = to_regclass(%s)",
        [name],
    ).fetchone()
    assert row is not None, f"{name} 색인이 없다"
    predicate: str | None = row[0]
    assert predicate is not None, f"{name} 색인에 술어가 없다"
    return predicate


def _insert(connection: psycopg.Connection, table: str, **values: object) -> UUID:
    row = {"id": new_id(), **values}
    connection.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(column) for column in row),
            sql.SQL(", ").join(sql.Placeholder() for _ in row),
        ),
        list(row.values()),
    )
    identifier = row["id"]
    assert isinstance(identifier, UUID)
    return identifier


def _old_sync_record(connection: psycopg.Connection) -> UUID:
    """0005까지의 스키마에 넣는 동기화 기록 하나(가져오는 원천과 그룹 포함)."""
    group_id = _insert(connection, "groups", name="g")
    source_id = _insert(
        connection,
        "sources",
        name="docs",
        kind="pull",
        connector="server_path",
        config=Jsonb({"folder": "a"}),
        group_id=group_id,
    )
    return _insert(
        connection,
        "sync_records",
        source_id=source_id,
        trigger="manual",
        status="queued",
        created_at=NOW,
    )


@pytest.fixture
def migrated_url(empty_database_url: str) -> str:
    _alembic(empty_database_url, "upgrade", "head")
    return empty_database_url


def _table_names(connection: psycopg.Connection) -> set[str]:
    return {
        name
        for (name,) in connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    }


def _account(connection: psycopg.Connection, name: str = "kim", **overrides: object) -> str:
    values: dict[str, object] = {"name": name, "tier": "admin", "created_at": NOW}
    values.update(overrides)
    connection.execute(
        sql.SQL("INSERT INTO operator_accounts ({}) VALUES ({})").format(
            sql.SQL(", ").join(sql.Identifier(column) for column in values),
            sql.SQL(", ").join(sql.Placeholder() for _ in values),
        ),
        list(values.values()),
    )
    return name


def _login_session(connection: psycopg.Connection, account_name: str) -> UUID:
    return _insert(
        connection,
        "login_sessions",
        account_name=account_name,
        logged_in_at=NOW,
        last_refreshed_at=NOW,
    )


def test_이_기능의_표_일곱을_마이그레이션이_만든다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        tables = _table_names(connection)

    assert ADMIN_TABLES <= tables


def test_마이그레이션은_새_표에_줄을_넣지_않는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        counts = [
            connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            ).fetchone()
            for table in sorted(ADMIN_TABLES)
        ]

    assert counts == [(0,)] * len(ADMIN_TABLES)


def test_새_표의_칸은_시각의_기본값을_두지_않는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        defaults = connection.execute(
            "SELECT table_name, column_name, column_default FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = ANY(%s)"
            " AND column_default IS NOT NULL",
            [sorted(ADMIN_TABLES)],
        ).fetchall()

    assert [row for row in defaults if "now()" in row[2] or "CURRENT_TIMESTAMP" in row[2]] == []


def test_계정의_단계는_둘이고_그_밖의_값은_거부한다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _account(connection, "one", tier="system_admin")
        _account(connection, "two", tier="admin")

        with pytest.raises(errors.CheckViolation) as caught:
            _account(connection, "three", tier="owner")

    assert _constraint_name(caught) == "ck_operator_accounts_tier"


def test_시스템_관리자는_하나뿐이고_관리자는_여럿이다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _account(connection, "root", tier="system_admin")
        _account(connection, "a-one")
        _account(connection, "a-two")

        with pytest.raises(errors.UniqueViolation) as caught:
            _account(connection, "root2", tier="system_admin")

    assert _constraint_name(caught) == "uq_operator_accounts_system_admin"


def test_시스템_관리자인_줄에만_거는_부분_유일_색인이다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        definition = _index_definition(connection, "uq_operator_accounts_system_admin")
        predicate = _index_predicate(connection, "uq_operator_accounts_system_admin")

    assert "UNIQUE" in definition
    assert "(tier)" in definition
    assert "'system_admin'" in predicate
    assert "'admin'" not in predicate


def test_계정의_이름은_기본_키라_같은_이름은_둘_수_없다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _account(connection, "kim")

        with pytest.raises(errors.UniqueViolation) as caught:
            _account(connection, "kim")

    assert _constraint_name(caught) == "pk_operator_accounts"


def test_계정의_새_줄은_비밀번호_해시와_잠금이_비고_틀린_횟수가_영이다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _account(connection, "kim")
        row = connection.execute(
            "SELECT password_hash, disabled_at, failed_attempts, locked_until"
            " FROM operator_accounts"
        ).fetchone()
        columns = _columns(connection, "operator_accounts")

    assert row == (None, None, 0, None)
    assert columns["created_at"][0] == "NO"
    assert columns["password_hash"][0] == "YES"


def test_로그인_한_건은_실제_계정만_가리키고_끊은_시각이_비어_있다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _account(connection, "kim")
        session_id = _login_session(connection, "kim")
        row = connection.execute(
            "SELECT revoked_at FROM login_sessions WHERE id = %s", [session_id]
        ).fetchone()

        with pytest.raises(errors.ForeignKeyViolation) as caught:
            _login_session(connection, "nobody")

    assert row == (None,)
    assert _constraint_name(caught) == "fk_login_sessions_account_name_operator_accounts"


def test_갱신용_번호는_로그인_한_건을_지우면_함께_지워진다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        _account(connection, "kim")
        session_id = _login_session(connection, "kim")
        connection.execute(
            "INSERT INTO refresh_tokens (token_hash, session_id, created_at) VALUES (%s, %s, %s)",
            ["h" * 64, session_id, NOW],
        )

        connection.execute("DELETE FROM login_sessions WHERE id = %s", [session_id])
        remaining = connection.execute("SELECT count(*) FROM refresh_tokens").fetchone()

    assert remaining == (0,)


def test_갱신용_번호의_해시는_기본_키이고_쓴_시각이_비어_있다(migrated_url: str) -> None:
    insert = "INSERT INTO refresh_tokens (token_hash, session_id, created_at) VALUES (%s, %s, %s)"
    with _connect(migrated_url) as connection:
        _account(connection, "kim")
        session_id = _login_session(connection, "kim")
        connection.execute(insert, ["h" * 64, session_id, NOW])
        used_at = connection.execute("SELECT used_at FROM refresh_tokens").fetchone()

        with pytest.raises(errors.UniqueViolation) as caught:
            connection.execute(insert, ["h" * 64, session_id, NOW])

    assert used_at == (None,)
    assert _constraint_name(caught) == "pk_refresh_tokens"


def test_비밀번호_링크는_실제_계정만_가리키고_쓴_시각과_못_쓰게_한_시각이_비어_있다(
    migrated_url: str,
) -> None:
    insert = (
        "INSERT INTO password_links (token_hash, account_name, created_at, expires_at)"
        " VALUES (%s, %s, %s, %s)"
    )
    with _connect(migrated_url) as connection:
        _account(connection, "kim")
        connection.execute(insert, ["l" * 64, "kim", NOW, NOW])
        row = connection.execute("SELECT used_at, revoked_at FROM password_links").fetchone()

        with pytest.raises(errors.ForeignKeyViolation) as caught:
            connection.execute(insert, ["m" * 64, "nobody", NOW, NOW])

    assert row == (None, None)
    assert _constraint_name(caught) == "fk_password_links_account_name_operator_accounts"


def test_서명_키는_한_줄뿐이고_32바이트여야_한다(migrated_url: str) -> None:
    insert = "INSERT INTO signing_keys (id, key, created_at) VALUES (%s, %s, %s)"
    with _connect(migrated_url) as connection:
        connection.execute(insert, [1, b"k" * 32, NOW])

        with pytest.raises(errors.UniqueViolation) as second:
            connection.execute(insert, [1, b"k" * 32, NOW])
        with pytest.raises(errors.CheckViolation) as other_id:
            connection.execute(insert, [2, b"k" * 32, NOW])
        with pytest.raises(errors.CheckViolation) as short:
            connection.execute("UPDATE signing_keys SET key = %s", [b"k" * 31])

    assert _constraint_name(second) == "pk_signing_keys"
    assert _constraint_name(other_id) == "ck_signing_keys_single_row"
    assert _constraint_name(short) == "ck_signing_keys_key_length"


def test_서명_키의_번호는_시퀀스가_아니라_부르는_쪽이_넣는다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        row = connection.execute(
            "SELECT column_default FROM information_schema.columns"
            " WHERE table_name = 'signing_keys' AND column_name = 'id'"
        ).fetchone()

    assert row == (None,)


LOGIN_EVENT_KINDS = [
    "login_succeeded",
    "login_failed",
    "locked",
    "unlocked",
    "logged_out",
    "refresh_reused",
    "account_created",
    "account_disabled",
    "account_enabled",
    "link_created",
    "password_set_by_link",
    "password_changed",
    "system_admin_set",
    "signing_key_rotated",
]


def test_로그인_기록의_종류는_열넷이고_그_밖의_값은_거부한다(migrated_url: str) -> None:
    insert = "INSERT INTO login_events (occurred_at, kind) VALUES (%s, %s)"
    with _connect(migrated_url) as connection:
        for kind in LOGIN_EVENT_KINDS:
            connection.execute(insert, [NOW, kind])

        with pytest.raises(errors.CheckViolation) as caught:
            connection.execute(insert, [NOW, "login_blocked"])

    assert _constraint_name(caught) == "ck_login_events_kind"


def test_로그인_기록은_없는_계정의_이름도_글자로_들고_차례_번호가_늘어난다(
    migrated_url: str,
) -> None:
    with _connect(migrated_url) as connection:
        for name in ("nobody", None):
            connection.execute(
                "INSERT INTO login_events (occurred_at, kind, target_account, actor_account,"
                " remote_address) VALUES (%s, 'login_failed', %s, NULL, '10.0.0.1')",
                [NOW, name],
            )
        rows = connection.execute(
            "SELECT id, target_account, actor_account, remote_address FROM login_events ORDER BY id"
        ).fetchall()

    assert [row[1:] for row in rows] == [("nobody", None, "10.0.0.1"), (None, None, "10.0.0.1")]
    assert rows[0][0] < rows[1][0]


def test_로그인_기록에서_계정으로_가는_외래_키는_없다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        foreign_keys = connection.execute(
            "SELECT conname FROM pg_constraint WHERE contype = 'f'"
            " AND conrelid = 'login_events'::regclass"
        ).fetchall()

    assert foreign_keys == []


def test_검색에_걸린_시간의_표는_시각과_시간_다섯뿐이고_리랭커와_Qdrant_칸만_비울_수_있다(
    migrated_url: str,
) -> None:
    with _connect(migrated_url) as connection:
        columns = _columns(connection, "search_timings")
        connection.execute(
            "INSERT INTO search_timings (searched_at, total_ms, embedding_ms, sql_ms, rerank_ms)"
            " VALUES (%s, 120.5, 30.25, 40.5, NULL)",
            [NOW],
        )
        row = connection.execute(
            "SELECT total_ms, embedding_ms, sql_ms, rerank_ms FROM search_timings"
        ).fetchone()

    assert {name: nullable for name, (nullable, _) in columns.items()} == {
        "searched_at": "NO",
        "total_ms": "NO",
        "embedding_ms": "NO",
        "sql_ms": "NO",
        "rerank_ms": "YES",
        "qdrant_ms": "YES",
    }
    assert row == (120.5, 30.25, 40.5, None)


def test_검색에_걸린_시간의_표는_시각의_색인을_가진다(migrated_url: str) -> None:
    with _connect(migrated_url) as connection:
        definition = _index_definition(connection, "ix_search_timings_searched_at")

    assert "(searched_at)" in definition


def test_동기화_기록의_취소_표시와_처리한_수는_비울_수_있고_옛_기록은_비어_있다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "0005")
    with _connect(empty_database_url) as connection:
        record_id = _old_sync_record(connection)

    _alembic(empty_database_url, "upgrade", "head")

    with _connect(empty_database_url) as connection:
        row = connection.execute(
            "SELECT cancel_requested_at, processed FROM sync_records WHERE id = %s", [record_id]
        ).fetchone()
        columns = _columns(connection, "sync_records")
    assert row == (None, None)
    assert columns["cancel_requested_at"] == ("YES", None)
    assert columns["processed"] == ("YES", None)


def test_0006을_내리면_이_기능의_표와_칸이_사라지고_다시_올라간다(
    empty_database_url: str,
) -> None:
    _alembic(empty_database_url, "upgrade", "head")
    _alembic(empty_database_url, "downgrade", "0005")

    with _connect(empty_database_url) as connection:
        tables = _table_names(connection)
        sync_columns = _columns(connection, "sync_records")
        version = connection.execute("SELECT version_num FROM alembic_version").fetchall()

    assert tables == TABLES_AT_0005 | {"alembic_version"}
    assert {"cancel_requested_at", "processed"}.isdisjoint(sync_columns)
    assert version == [("0005",)]

    _alembic(empty_database_url, "upgrade", "head")
    with _connect(empty_database_url) as connection:
        assert ADMIN_TABLES <= _table_names(connection)
