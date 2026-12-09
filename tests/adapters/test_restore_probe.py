"""복원이 덮어쓸 데이터베이스를 읽는 어댑터(backup-upgrade 티켓 07, 명세 "복원"의 확인 8과 덮어쓸
것 보이기).

이 서버의 모양과 다른 데이터베이스(표가 없는 빈 서버, 더 새 모양)에서도 부르므로 모양 번호를 먼저
읽고, 이 서버의 번호와 같을 때만 제품의 표를 센다. 다른 접속은 이름으로 가르지 않고 수로 센다.
"""

import time
from collections.abc import Iterator
from datetime import UTC, datetime

import psycopg
import pytest

from rag_engine.adapters.postgres.migrate import head_revision, upgrade_to_head
from rag_engine.adapters.postgres.restore_probe import PostgresRestoreProbe
from rag_engine.domain.backup_restore import DatabaseState
from rag_engine.domain.errors import DatabaseUnreachableError
from rag_engine.domain.identifiers import new_id

NOW = datetime(2026, 12, 6, 17, 0, tzinfo=UTC)


def _database_name(url: str) -> str:
    return url.rsplit("/", maxsplit=1)[-1].split("?")[0]


@pytest.fixture
def migrated_url(empty_database_url: str) -> str:
    upgrade_to_head(empty_database_url)
    return empty_database_url


def _insert_document(url: str, key: str, *, deleted: bool = False) -> None:
    group = new_id()
    source = new_id()
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("INSERT INTO groups (id, name) VALUES (%s, %s)", [group, key])
        connection.execute(
            "INSERT INTO sources (id, name, kind, created_at) VALUES (%s, %s, 'push', %s)",
            [source, key, NOW],
        )
        connection.execute(
            "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
            " content_hash, updated_at, status, generation, created_at, modified_at, deleted_at)"
            " VALUES (%s, %s, %s, %s, 't', 'text/plain', 1, 'h', %s, 'received', 1, %s, %s, %s)",
            [new_id(), source, key, group, NOW, NOW, NOW, NOW if deleted else None],
        )


async def test_이_서버의_모양이면_이름과_번호와_문서의_수를_읽는다(migrated_url: str) -> None:
    _insert_document(migrated_url, "a")
    _insert_document(migrated_url, "b")
    _insert_document(migrated_url, "c", deleted=True)

    state = await PostgresRestoreProbe(migrated_url).read_state(head_revision())

    assert state == DatabaseState(_database_name(migrated_url), head_revision(), 2)


async def test_표가_없는_빈_데이터베이스는_번호도_문서의_수도_비어_있다(
    empty_database_url: str,
) -> None:
    state = await PostgresRestoreProbe(empty_database_url).read_state(head_revision())

    assert state == DatabaseState(_database_name(empty_database_url), None, None)


async def test_번호가_다르면_제품의_표를_읽지_않고_문서의_수를_세지_않는다(
    migrated_url: str,
) -> None:
    with psycopg.connect(migrated_url, autocommit=True) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '9999'")
        connection.execute("DROP TABLE documents CASCADE")

    state = await PostgresRestoreProbe(migrated_url).read_state(head_revision())

    assert state == DatabaseState(_database_name(migrated_url), "9999", None)


async def _wait_for_connections(probe: PostgresRestoreProbe, expected: int) -> int:
    """다른 접속의 수가 `expected`가 될 때까지 잠깐 기다린다. 끊은 접속이 목록에서 사라지는 데
    시간이 걸리기 때문이다."""
    deadline = time.monotonic() + 10
    count = await probe.other_connections()
    while count != expected and time.monotonic() < deadline:
        time.sleep(0.1)
        count = await probe.other_connections()
    return count


async def test_다른_접속이_없으면_영이다(migrated_url: str) -> None:
    probe = PostgresRestoreProbe(migrated_url)

    assert await _wait_for_connections(probe, 0) == 0


def _open_connections(url: str, count: int) -> Iterator[psycopg.Connection]:
    for _ in range(count):
        yield psycopg.connect(url, autocommit=True)


async def test_다른_접속은_이름과_상관없이_수로_센다(migrated_url: str) -> None:
    probe = PostgresRestoreProbe(migrated_url)
    assert await _wait_for_connections(probe, 0) == 0
    opened = list(_open_connections(migrated_url, 2))
    try:
        assert await _wait_for_connections(probe, 2) == 2
    finally:
        for connection in opened:
            connection.close()
    assert await _wait_for_connections(probe, 0) == 0


async def test_읽기를_거듭해도_읽는_쪽의_접속은_다른_접속으로_세지_않는다(
    migrated_url: str,
) -> None:
    probe = PostgresRestoreProbe(migrated_url)

    await probe.read_state(head_revision())
    await probe.read_state(head_revision())

    assert await _wait_for_connections(probe, 0) == 0


async def test_데이터베이스에_닿지_못하면_닿지_못함을_올린다() -> None:
    probe = PostgresRestoreProbe("postgresql://nobody:nothing@127.0.0.1:1/none?connect_timeout=2")

    with pytest.raises(DatabaseUnreachableError):
        await probe.read_state(head_revision())
    with pytest.raises(DatabaseUnreachableError):
        await probe.other_connections()
