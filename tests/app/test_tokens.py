"""토큰 유스케이스(명세 "인증과 권한"). 저장은 실제 테스트 PostgreSQL의 `TokenStore`다."""

import re
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import override
from uuid import UUID

import pytest

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.token_store import PostgresTokenStore
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.tokens import (
    TOKEN_PREFIX,
    IssuedToken,
    ReaderTokenExists,
    ReaderTokenRestricted,
    ScopedKnowledgeBase,
    authenticate,
    bootstrap_admin_token,
    create_reader_token,
    hash_token,
    issue_token,
    list_tokens,
    new_token_text,
    replace_reader_token,
    revoke_token,
)
from rag_engine.domain.entities import Token, TokenRole
from rag_engine.domain.errors import ErrorCode, InvalidInput, ReaderTokensChanged, RequestError
from rag_engine.domain.identifiers import new_id

NOW = datetime(2026, 11, 11, 9, 0, tzinfo=UTC)


@pytest.fixture
async def store_and_unit_of_work(
    seeded_database_url: str,
) -> AsyncIterator[tuple[PostgresTokenStore, PostgresUnitOfWork]]:
    engine = create_engine(seeded_database_url)
    try:
        yield PostgresTokenStore(engine), PostgresUnitOfWork(engine)
    finally:
        await engine.dispose()


async def _issue(
    pair: tuple[PostgresTokenStore, PostgresUnitOfWork],
    *,
    role: TokenRole = TokenRole.ADMIN,
    knowledge_bases: tuple[UUID, ...] = (),
    expires_at: datetime | None = None,
) -> IssuedToken:
    store, unit_of_work = pair
    return await issue_token(
        store,
        unit_of_work,
        name="시험 토큰",
        role=role,
        knowledge_base_ids=knowledge_bases,
        expires_at=expires_at,
        now=NOW,
    )


def test_토큰_원문은_rag_접두와_32바이트_난수의_URL_안전_base64다() -> None:
    text = new_token_text()

    assert TOKEN_PREFIX == "rag_"
    assert re.fullmatch(r"rag_[A-Za-z0-9_-]{43}", text)
    assert new_token_text() != text


def test_해시는_sha256_16진_64자이고_같은_원문은_같은_해시다() -> None:
    text = new_token_text()

    assert hash_token(text) == hash_token(text)
    assert re.fullmatch(r"[0-9a-f]{64}", hash_token(text))
    # 표준 시험 벡터(FIPS 180-2의 "abc")라, 해시 함수를 바꾸면 저장된 해시가 모두 어긋난다.
    assert hash_token("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


async def test_발급한_토큰은_원문과_해시로_저장되고_원문은_저장하지_않는다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work

    issued = await _issue(store_and_unit_of_work)

    stored = await store.get_by_hash(hash_token(issued.raw))
    assert stored == issued.token
    assert issued.raw not in repr(stored)


async def _default_id(pair: tuple[PostgresTokenStore, PostgresUnitOfWork]) -> UUID:
    _, unit_of_work = pair
    async with unit_of_work.begin() as transaction:
        default = await transaction.catalog.get_knowledge_base("default")
    assert default is not None
    return default.id


async def test_범위의_UUID는_중복을_빼고_그대로_저장되고_이름과_함께_발급_결과에_실린다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    default_id = await _default_id(store_and_unit_of_work)

    issued = await _issue(
        store_and_unit_of_work, role=TokenRole.READER, knowledge_bases=(default_id, default_id)
    )

    assert issued.token.knowledge_base_ids == (default_id,)
    assert issued.knowledge_bases == (ScopedKnowledgeBase(default_id, "default"),)


async def test_admin_토큰에_범위를_주면_거부한다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    default_id = await _default_id(store_and_unit_of_work)

    with pytest.raises(InvalidInput) as caught:
        await _issue(store_and_unit_of_work, knowledge_bases=(default_id,))

    assert caught.value.code is ErrorCode.VALIDATION_ERROR
    assert caught.value.loc == ("knowledge_bases",)


async def test_이미_지난_만료_시각은_거부한다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    with pytest.raises(InvalidInput) as caught:
        await _issue(store_and_unit_of_work, expires_at=NOW)

    assert caught.value.loc == ("expires_at",)


async def test_없는_지식베이스를_범위로_주면_지식베이스_없음이다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    with pytest.raises(RequestError) as caught:
        await _issue(store_and_unit_of_work, role=TokenRole.READER, knowledge_bases=(new_id(),))

    assert caught.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND


async def test_인증은_살아_있는_토큰의_레코드를_낸다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    issued = await _issue(store_and_unit_of_work)

    assert await authenticate(store, issued.raw, NOW) == issued.token


@pytest.mark.parametrize("raw", [None, "", "rag_모르는_토큰"])
async def test_토큰이_없거나_모르는_것이면_인증되지_않은_것이다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork], raw: str | None
) -> None:
    store, _ = store_and_unit_of_work

    with pytest.raises(RequestError) as caught:
        await authenticate(store, raw, NOW)

    assert caught.value.code is ErrorCode.UNAUTHENTICATED


async def test_회수된_토큰은_회수_사실을_드러내지_않고_인증되지_않은_것이다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    issued = await _issue(store_and_unit_of_work, expires_at=NOW + timedelta(days=1))
    await revoke_token(store, issued.token.id, NOW)

    with pytest.raises(RequestError) as caught:
        await authenticate(store, issued.raw, NOW)

    assert caught.value.code is ErrorCode.UNAUTHENTICATED


async def test_만료된_토큰은_만료로_거부하고_만료_시각_전에는_받는다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    issued = await _issue(store_and_unit_of_work, expires_at=NOW + timedelta(seconds=1))

    assert await authenticate(store, issued.raw, NOW) == issued.token
    with pytest.raises(RequestError) as caught:
        await authenticate(store, issued.raw, NOW + timedelta(seconds=1))

    assert caught.value.code is ErrorCode.TOKEN_EXPIRED


async def test_없는_토큰을_회수하면_토큰_없음이다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work

    with pytest.raises(RequestError) as caught:
        await revoke_token(store, new_id(), NOW)

    assert caught.value.code is ErrorCode.TOKEN_NOT_FOUND


async def test_목록의_범위는_지식베이스의_UUID와_이름으로_나온다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, unit_of_work = store_and_unit_of_work
    default_id = await _default_id(store_and_unit_of_work)
    await _issue(store_and_unit_of_work, role=TokenRole.READER, knowledge_bases=(default_id,))
    await _issue(store_and_unit_of_work)

    views = await list_tokens(store, unit_of_work)

    assert [(view.token.role, view.knowledge_bases) for view in views] == [
        (TokenRole.READER, (ScopedKnowledgeBase(default_id, "default"),)),
        (TokenRole.ADMIN, ()),
    ]


async def test_지운_지식베이스를_가리키는_범위는_UUID가_남고_이름이_null이다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, unit_of_work = store_and_unit_of_work
    gone = new_id()
    await store.add(
        Token(
            id=new_id(),
            name="지운 범위",
            token_hash=hash_token("rag_지운_범위"),
            role=TokenRole.READER,
            knowledge_base_ids=(gone,),
            expires_at=None,
            revoked_at=None,
            created_at=NOW,
        )
    )

    [view] = await list_tokens(store, unit_of_work)

    assert view.knowledge_bases == (ScopedKnowledgeBase(gone, None),)


async def test_첫_관리_토큰은_살아_있는_admin_토큰이_없을_때만_발급한다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work

    first = await bootstrap_admin_token(store, "bootstrap", NOW)
    second = await bootstrap_admin_token(store, "bootstrap", NOW)

    assert first is not None
    assert (first.token.role, first.token.name) == (TokenRole.ADMIN, "bootstrap")
    assert second is None


async def test_살아_있는_admin_토큰이_회수되면_다시_발급한다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    first = await bootstrap_admin_token(store, "bootstrap", NOW)
    assert first is not None
    await revoke_token(store, first.token.id, NOW)

    assert await bootstrap_admin_token(store, "bootstrap", NOW) is not None


def _named(
    name: str = "검색 앱",
    *,
    role: TokenRole = TokenRole.READER,
    knowledge_base_ids: tuple[UUID, ...] = (),
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> Token:
    return Token(
        id=new_id(),
        name=name,
        token_hash=hash_token(f"rag_{new_id()}"),
        role=role,
        knowledge_base_ids=knowledge_base_ids,
        expires_at=expires_at,
        revoked_at=revoked_at,
        created_at=NOW,
    )


async def test_읽기_토큰은_범위와_만료가_없는_reader로_만든다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work

    issued = await create_reader_token(store, "검색 앱", NOW)

    [stored] = await store.list_tokens()
    assert stored == issued.token
    assert stored.token_hash == hash_token(issued.raw)
    assert (stored.name, stored.role) == ("검색 앱", TokenRole.READER)
    assert (stored.knowledge_base_ids, stored.expires_at, stored.revoked_at) == ((), None, None)


async def test_같은_이름의_살아_있는_읽기_토큰이_있으면_만들지_않는다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    await store.add(_named())
    before = await store.list_tokens()

    with pytest.raises(ReaderTokenExists):
        await create_reader_token(store, "검색 앱", NOW)

    assert await store.list_tokens() == before


@pytest.mark.parametrize(
    "action", [create_reader_token, replace_reader_token], ids=["만들기", "바꾸기"]
)
@pytest.mark.parametrize("restriction", ["범위", "만료"])
async def test_범위나_만료를_정한_같은_이름의_읽기_토큰이_있으면_둘_다_거절한다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
    action: Callable[[PostgresTokenStore, str, datetime], Awaitable[object]],
    restriction: str,
) -> None:
    store, _ = store_and_unit_of_work
    await store.add(_named())
    await store.add(
        _named(
            knowledge_base_ids=(new_id(),) if restriction == "범위" else (),
            expires_at=NOW + timedelta(days=1) if restriction == "만료" else None,
        )
    )
    before = await store.list_tokens()

    with pytest.raises(ReaderTokenRestricted):
        await action(store, "검색 앱", NOW)

    assert await store.list_tokens() == before


async def test_회수되거나_만료된_것과_admin과_다른_이름의_토큰은_보지_않는다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    gone = new_id()
    for token in (
        _named(revoked_at=NOW, knowledge_base_ids=(gone,)),
        _named(expires_at=NOW),
        _named(role=TokenRole.ADMIN, expires_at=NOW + timedelta(days=1)),
        _named(" 검색 앱", knowledge_base_ids=(gone,)),
    ):
        await store.add(token)

    replaced = await replace_reader_token(store, "검색 앱", NOW)

    assert replaced.revoked_count == 0
    revocations = [token.revoked_at for token in await store.list_tokens()]
    assert revocations == [NOW, None, None, None, None]


async def test_바꾸면_같은_이름의_살아_있는_읽기_토큰을_모두_회수하고_그_수를_낸다(
    store_and_unit_of_work: tuple[PostgresTokenStore, PostgresUnitOfWork],
) -> None:
    store, _ = store_and_unit_of_work
    await store.add(_named())
    await store.add(_named())

    replaced = await replace_reader_token(store, "검색 앱", NOW)

    assert replaced.revoked_count == 2
    assert [token.revoked_at for token in await store.list_tokens()] == [NOW, NOW, None]
    assert await authenticate(store, replaced.issued.raw, NOW) == replaced.issued.token


class _ChangedMeanwhile(PostgresTokenStore):
    """목록을 낸 바로 뒤에 다른 곳이 토큰을 바꾼 것처럼 군다."""

    change: Callable[[], Awaitable[None]]

    @override
    async def list_tokens(self) -> list[Token]:
        listed = await super().list_tokens()
        await self.change()
        return listed


@pytest.mark.parametrize(
    "action", [create_reader_token, replace_reader_token], ids=["만들기", "바꾸기"]
)
async def test_확인과_저장_사이에_같은_이름의_읽기_토큰이_생기면_아무것도_바꾸지_않는다(
    seeded_database_url: str,
    action: Callable[[PostgresTokenStore, str, datetime], Awaitable[object]],
) -> None:
    engine = create_engine(seeded_database_url)
    try:
        store = _ChangedMeanwhile(engine)
        meanwhile = _named()

        async def add() -> None:
            await store.add(meanwhile)

        store.change = add

        with pytest.raises(ReaderTokensChanged):
            await action(store, "검색 앱", NOW)

        assert await PostgresTokenStore(engine).list_tokens() == [meanwhile]
    finally:
        await engine.dispose()


async def test_확인과_저장_사이에_회수되면_아무것도_바꾸지_않는다(
    seeded_database_url: str,
) -> None:
    engine = create_engine(seeded_database_url)
    try:
        store = _ChangedMeanwhile(engine)
        old = _named()
        await store.add(old)

        async def revoke() -> None:
            await store.revoke(old.id, NOW)

        store.change = revoke

        with pytest.raises(ReaderTokensChanged):
            await replace_reader_token(store, "검색 앱", NOW)

        [stored] = await PostgresTokenStore(engine).list_tokens()
        assert (stored.id, stored.revoked_at) == (old.id, NOW)
    finally:
        await engine.dispose()
