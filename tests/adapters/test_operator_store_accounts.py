"""`OperatorStore`의 계정 관리 메서드(admin 06, 명세 "계정 관리", "비밀번호 링크와 내 비밀번호
바꾸기")를 실제 테스트 PostgreSQL로 본다. 계정 목록, 비활성 표시, 다른 로그인만 끊기, 비밀번호
링크의 저장과 잠금과 못 쓰게 하기다."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorAccount, OperatorTier, PasswordLink

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


def _account(name: str, tier: OperatorTier = OperatorTier.ADMIN) -> OperatorAccount:
    return OperatorAccount(
        name=name,
        tier=tier,
        password_hash="hash",
        disabled_at=None,
        failed_attempts=0,
        locked_until=None,
        created_at=NOW,
    )


def _link(
    token_hash: str, account_name: str, *, revoked_at: datetime | None = None
) -> PasswordLink:
    return PasswordLink(
        token_hash=token_hash,
        account_name=account_name,
        created_at=NOW,
        expires_at=NOW + timedelta(hours=24),
        used_at=None,
        revoked_at=revoked_at,
    )


async def _add(engine: AsyncEngine, *accounts: OperatorAccount) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        for account in accounts:
            await transaction.operators.add_account(account)


async def _add_login(engine: AsyncEngine, account_name: str) -> UUID:
    session_id = new_id()
    async with engine.begin() as connection:
        await connection.execute(
            sa.insert(tables.login_sessions).values(
                id=session_id,
                account_name=account_name,
                logged_in_at=NOW,
                last_refreshed_at=NOW,
                revoked_at=None,
            )
        )
    return session_id


async def _revoked_at(engine: AsyncEngine, session_id: UUID) -> datetime | None:
    async with engine.connect() as connection:
        result = await connection.execute(
            sa.select(tables.login_sessions.c.revoked_at).where(
                tables.login_sessions.c.id == session_id
            )
        )
        return result.scalar_one()


async def test_계정_목록은_시스템_관리자를_먼저_내고_나머지는_이름순으로_낸다(
    engine: AsyncEngine,
) -> None:
    await _add(
        engine,
        _account("zed"),
        _account("a.b"),
        _account("root", OperatorTier.SYSTEM_ADMIN),
        _account("a-b"),
        _account("a_b"),
    )

    async with PostgresUnitOfWork(engine).begin() as transaction:
        listed = await transaction.operators.list_accounts()

    # 이름은 글자 코드 순서로 가른다(데이터베이스의 언어별 정렬이 구두점을 건너뛰지 않는다).
    assert [account.name for account in listed] == ["root", "a-b", "a.b", "a_b", "zed"]


async def test_계정_목록은_비활성_계정도_낸다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.set_disabled_at("kim", NOW)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        listed = await transaction.operators.list_accounts()

    assert [(account.name, account.disabled_at) for account in listed] == [("kim", NOW)]


async def test_비활성으로_바꾼_시각을_적고_지운다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"), _account("lee"))

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.set_disabled_at("kim", NOW)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        disabled = await transaction.operators.get_account("kim")
        untouched = await transaction.operators.get_account("lee")
        await transaction.operators.set_disabled_at("kim", None)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        enabled = await transaction.operators.get_account("kim")

    assert disabled is not None
    assert disabled.disabled_at == NOW
    assert untouched is not None
    assert untouched.disabled_at is None
    assert enabled is not None
    assert enabled.disabled_at is None


async def test_다른_로그인만_끊고_남길_로그인과_다른_계정의_로그인은_그대로_둔다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"), _account("lee"))
    kept = await _add_login(engine, "kim")
    other_of_kim = await _add_login(engine, "kim")
    of_lee = await _add_login(engine, "lee")

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.end_other_logins_of("kim", kept, NOW)

    assert await _revoked_at(engine, kept) is None
    assert await _revoked_at(engine, other_of_kim) == NOW
    assert await _revoked_at(engine, of_lee) is None


async def test_더한_비밀번호_링크는_같은_값으로_읽히고_모르는_해시는_빈_값이다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"))
    link = _link("hash-1", "kim")

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_password_link(link)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        found = await transaction.operators.get_password_link("hash-1")
        missing = await transaction.operators.get_password_link("hash-2")

    assert found == link
    assert missing is None


async def test_링크를_쓴_것으로_적으면_쓴_시각이_남는다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))
    used_at = NOW + timedelta(minutes=5)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_password_link(_link("hash-1", "kim"))
        await transaction.operators.mark_password_link_used("hash-1", used_at)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        found = await transaction.operators.get_password_link("hash-1")

    assert found is not None
    assert found.used_at == used_at


async def test_쓰지_않은_링크만_못_쓰게_하고_다른_계정의_링크와_쓴_링크는_그대로_둔다(
    engine: AsyncEngine,
) -> None:
    earlier = NOW - timedelta(hours=1)
    await _add(engine, _account("kim"), _account("lee"))
    async with PostgresUnitOfWork(engine).begin() as transaction:
        operators = transaction.operators
        await operators.add_password_link(_link("unused", "kim"))
        await operators.add_password_link(_link("used", "kim"))
        await operators.mark_password_link_used("used", earlier)
        await operators.add_password_link(_link("already", "kim", revoked_at=earlier))
        await operators.add_password_link(_link("of-lee", "lee"))

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.revoke_unused_links_of("kim", NOW)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        links = {
            name: await transaction.operators.get_password_link(name)
            for name in ("unused", "used", "already", "of-lee")
        }

    assert {name: link.revoked_at for name, link in links.items() if link is not None} == {
        "unused": NOW,
        "used": None,
        "already": earlier,
        "of-lee": None,
    }


async def test_링크의_줄을_잠그면_같은_링크를_잠그려는_요청은_앞이_끝나길_기다린다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"))
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_password_link(_link("hash-1", "kim"))
    first_holds = asyncio.Event()
    release_first = asyncio.Event()
    seen_by_second: list[datetime | None] = []

    async def first() -> None:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            locked = await transaction.operators.lock_password_link("hash-1")
            assert locked is not None
            first_holds.set()
            await release_first.wait()
            await transaction.operators.mark_password_link_used("hash-1", NOW)

    async def second() -> None:
        await first_holds.wait()
        async with PostgresUnitOfWork(engine).begin() as transaction:
            locked = await transaction.operators.lock_password_link("hash-1")
            assert locked is not None
            seen_by_second.append(locked.used_at)

    first_task = asyncio.create_task(first())
    second_task = asyncio.create_task(second())
    try:
        await first_holds.wait()
        await asyncio.sleep(0.2)
        assert seen_by_second == []
    finally:
        release_first.set()
        await asyncio.gather(first_task, second_task)

    # 뒤의 요청은 앞의 요청이 적은 쓴 시각을 본다.
    assert seen_by_second == [NOW]


async def test_모르는_링크는_잠가도_빈_값이다(engine: AsyncEngine) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        assert await transaction.operators.lock_password_link("nope") is None
