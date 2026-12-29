"""PostgreSQL `TokenStore` 어댑터(명세 "포트 열셋과 그 값", "데이터 모델과 스키마").

토큰 표는 작업 단위 밖에서 다룬다. 한 호출이 연결 하나를 열어 커밋까지 끝낸다.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.reindex import start_until_blocked

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.token_store import READER_TOKEN_LOCK_KEY, PostgresTokenStore
from rag_engine.app.tokens import hash_token
from rag_engine.domain.entities import Token, TokenRole
from rag_engine.domain.errors import ReaderTokensChanged
from rag_engine.domain.identifiers import new_id

NOW = datetime(2026, 11, 11, 9, 0, tzinfo=UTC)


@pytest.fixture
async def database(seeded_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(seeded_database_url)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def store(database: AsyncEngine) -> PostgresTokenStore:
    return PostgresTokenStore(database)


def _token(
    name: str = "토큰",
    *,
    role: TokenRole = TokenRole.ADMIN,
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> Token:
    return Token(
        id=new_id(),
        name=name,
        token_hash=hash_token(f"rag_{name}-{new_id()}"),
        role=role,
        knowledge_base_ids=(),
        expires_at=expires_at,
        revoked_at=revoked_at,
        created_at=NOW,
    )


async def test_넣은_토큰을_해시로_찾으면_같은_값이_나온다(store: PostgresTokenStore) -> None:
    scoped = Token(
        id=new_id(),
        name="범위가 있는 토큰",
        token_hash=hash_token("rag_scoped"),
        role=TokenRole.READER,
        knowledge_base_ids=(new_id(), new_id()),
        expires_at=NOW + timedelta(days=1),
        revoked_at=None,
        created_at=NOW,
    )

    await store.add(scoped)

    assert await store.get_by_hash(scoped.token_hash) == scoped


async def test_모르는_해시는_None이다(store: PostgresTokenStore) -> None:
    assert await store.get_by_hash(hash_token("rag_없는_토큰")) is None


async def test_id로_토큰을_찾는다(store: PostgresTokenStore) -> None:
    token = _token()
    await store.add(token)

    assert await store.get(token.id) == token
    assert await store.get(new_id()) is None


async def test_목록은_만든_순서이고_회수된_토큰도_든다(store: PostgresTokenStore) -> None:
    first, second = _token("첫째"), _token("둘째")
    await store.add(first)
    await store.add(second)
    await store.revoke(first.id, NOW + timedelta(minutes=1))

    listed = await store.list_tokens()

    assert [(token.name, token.revoked_at) for token in listed] == [
        ("첫째", NOW + timedelta(minutes=1)),
        ("둘째", None),
    ]


async def test_회수는_처음_시각을_남기고_다시_회수해도_바뀌지_않는다(
    store: PostgresTokenStore,
) -> None:
    token = _token()
    await store.add(token)

    await store.revoke(token.id, NOW + timedelta(minutes=1))
    await store.revoke(token.id, NOW + timedelta(minutes=2))

    reloaded = await store.get(token.id)
    assert reloaded is not None
    assert reloaded.revoked_at == NOW + timedelta(minutes=1)


async def test_살아_있는_admin_토큰이_있는지_본다(store: PostgresTokenStore) -> None:
    assert await store.has_live_admin(NOW) is False

    await store.add(_token("읽기", role=TokenRole.READER))
    assert await store.has_live_admin(NOW) is False

    await store.add(_token("회수됨", revoked_at=NOW - timedelta(hours=1)))
    await store.add(_token("만료됨", expires_at=NOW - timedelta(seconds=1)))
    assert await store.has_live_admin(NOW) is False

    await store.add(_token("살아 있음", expires_at=NOW + timedelta(seconds=1)))
    assert await store.has_live_admin(NOW) is True


async def test_만료_시각이_없는_admin_토큰은_살아_있다(store: PostgresTokenStore) -> None:
    await store.add(_token())

    assert await store.has_live_admin(NOW) is True


def _reader(
    name: str = "검색 앱",
    *,
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> Token:
    return _token(name, role=TokenRole.READER, expires_at=expires_at, revoked_at=revoked_at)


async def _revocations(store: PostgresTokenStore) -> dict[str, datetime | None]:
    """토큰 해시마다 회수한 시각."""
    return {token.token_hash: token.revoked_at for token in await store.list_tokens()}


async def test_확인한_읽기_토큰이_그대로면_회수하고_새_토큰을_넣는다(
    store: PostgresTokenStore,
) -> None:
    earlier = NOW - timedelta(hours=1)
    first, second = _reader(), _reader()
    admin = _token("검색 앱")
    revoked = _reader(revoked_at=earlier)
    expired = _reader(expires_at=NOW)
    other = _reader("다른 앱")
    for token in (first, second, admin, revoked, expired, other):
        await store.add(token)
    new = _reader()

    await store.replace_live_readers(new, {first.id, second.id})

    assert await _revocations(store) == {
        first.token_hash: NOW,
        second.token_hash: NOW,
        admin.token_hash: None,
        revoked.token_hash: earlier,
        expired.token_hash: None,
        other.token_hash: None,
        new.token_hash: None,
    }


async def test_확인한_것이_없고_살아_있는_읽기_토큰도_없으면_새_토큰을_넣는다(
    store: PostgresTokenStore,
) -> None:
    new = _reader()

    await store.replace_live_readers(new, set())

    assert await store.list_tokens() == [new]


@pytest.mark.parametrize("seen", ["하나_모자람", "하나_남음"])
async def test_확인한_것과_살아_있는_읽기_토큰이_다르면_아무것도_쓰지_않는다(
    store: PostgresTokenStore, seen: str
) -> None:
    live = _reader()
    gone = _reader(revoked_at=NOW - timedelta(hours=1))
    await store.add(live)
    await store.add(gone)
    before = await store.list_tokens()
    confirmed: list[UUID] = [] if seen == "하나_모자람" else [live.id, gone.id]

    with pytest.raises(ReaderTokensChanged):
        await store.replace_live_readers(_reader(), confirmed)

    assert await store.list_tokens() == before


async def test_잠금을_얻은_뒤에_살아_있는_읽기_토큰을_다시_읽는다(
    database: AsyncEngine, store: PostgresTokenStore
) -> None:
    """잠금과 읽기가 한 문장이면 잠금을 기다리기 전의 모습을 읽어, 기다리는 동안 생긴 토큰을
    놓친다."""
    old, meanwhile = _reader(), _reader()
    await store.add(old)
    async with database.begin() as holder:
        await holder.execute(sa.select(sa.func.pg_advisory_xact_lock(READER_TOKEN_LOCK_KEY)))
        task = await start_until_blocked(database, store.replace_live_readers(_reader(), {old.id}))
        await store.add(meanwhile)

    with pytest.raises(ReaderTokensChanged):
        await task

    assert await _revocations(store) == {old.token_hash: None, meanwhile.token_hash: None}


async def test_그사이_회수된_토큰의_회수_시각은_덮어쓰지_않는다(
    database: AsyncEngine, store: PostgresTokenStore
) -> None:
    old, new = _reader(), _reader()
    await store.add(old)
    elsewhere = NOW - timedelta(minutes=5)
    async with database.begin() as holder:
        # 아직 커밋하지 않은 회수다. 저장은 옛 토큰을 살아 있다고 읽고 그 행을 고치려다 기다린다.
        await holder.execute(
            sa.text("UPDATE tokens SET revoked_at = :at WHERE id = :id"),
            {"at": elsewhere, "id": old.id},
        )
        task = await start_until_blocked(database, store.replace_live_readers(new, {old.id}))

    await task

    assert await _revocations(store) == {old.token_hash: elsewhere, new.token_hash: None}
