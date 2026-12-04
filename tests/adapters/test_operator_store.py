"""`OperatorStore`의 PostgreSQL 구현(admin 명세 "데이터 모델과 스키마", "층과 의존성"). 계정, 서명
키, 로그인 기록, 로그인을 모두 끊는 일을 실제 테스트 PostgreSQL로 본다. 표의 줄을 직접 읽는 것은 이
어댑터 시험과 로그인 기록을 보는 시험뿐이다(명세 Testing Decisions)."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import (
    LoginEvent,
    LoginEventKind,
    LoginSession,
    OperatorAccount,
    OperatorAccountConflict,
    OperatorTier,
    SigningKey,
)

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


def _account(
    name: str,
    tier: OperatorTier = OperatorTier.ADMIN,
    *,
    password_hash: str | None = "hash",
    failed_attempts: int = 0,
    locked_until: datetime | None = None,
) -> OperatorAccount:
    return OperatorAccount(
        name=name,
        tier=tier,
        password_hash=password_hash,
        disabled_at=None,
        failed_attempts=failed_attempts,
        locked_until=locked_until,
        created_at=NOW,
    )


async def _add(engine: AsyncEngine, *accounts: OperatorAccount) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        for account in accounts:
            await transaction.operators.add_account(account)


async def _get(engine: AsyncEngine, name: str) -> OperatorAccount | None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        return await transaction.operators.get_account(name)


async def _add_login(
    engine: AsyncEngine, account_name: str, *, revoked_at: datetime | None
) -> UUID:
    session_id = new_id()
    async with engine.begin() as connection:
        await connection.execute(
            sa.insert(tables.login_sessions).values(
                id=session_id,
                account_name=account_name,
                logged_in_at=NOW,
                last_refreshed_at=NOW,
                revoked_at=revoked_at,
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


async def test_더한_계정은_같은_값으로_읽힌다(engine: AsyncEngine) -> None:
    account = _account("kim", locked_until=NOW + timedelta(minutes=1), failed_attempts=5)

    await _add(engine, account)

    assert await _get(engine, "kim") == account


async def test_없는_이름은_빈_값으로_읽힌다(engine: AsyncEngine) -> None:
    assert await _get(engine, "nobody") is None


async def test_비밀번호가_없는_계정은_해시가_빈_채로_읽힌다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim", password_hash=None))

    stored = await _get(engine, "kim")

    assert stored is not None
    assert stored.password_hash is None


async def test_같은_이름의_계정을_더하면_충돌_예외가_난다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))

    with pytest.raises(OperatorAccountConflict):
        await _add(engine, _account("kim"))


async def test_시스템_관리자가_이미_있는데_시스템_관리자를_더하면_충돌_예외가_난다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("root", OperatorTier.SYSTEM_ADMIN))

    with pytest.raises(OperatorAccountConflict):
        await _add(engine, _account("root2", OperatorTier.SYSTEM_ADMIN))

    assert await _get(engine, "root2") is None


async def test_충돌_예외의_메시지에_이름이_없다(engine: AsyncEngine) -> None:
    await _add(engine, _account("secret-name"))

    with pytest.raises(OperatorAccountConflict) as caught:
        await _add(engine, _account("secret-name"))

    assert "secret-name" not in str(caught.value)


async def test_시스템_관리자의_줄을_잠가_읽고_없으면_빈_값이다(engine: AsyncEngine) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        assert await transaction.operators.lock_system_admin() is None
    await _add(engine, _account("kim"), _account("root", OperatorTier.SYSTEM_ADMIN))

    async with PostgresUnitOfWork(engine).begin() as transaction:
        locked = await transaction.operators.lock_system_admin()

    assert locked is not None
    assert locked.name == "root"


async def test_이름으로_계정의_줄을_잠가_읽는다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))

    async with PostgresUnitOfWork(engine).begin() as transaction:
        locked = await transaction.operators.lock_account("kim")
        missing = await transaction.operators.lock_account("nobody")

    assert locked is not None
    assert locked.name == "kim"
    assert missing is None


async def test_비밀번호를_다시_정하면_해시가_바뀌고_틀린_횟수와_잠금이_지워진다(
    engine: AsyncEngine,
) -> None:
    await _add(
        engine,
        _account("kim", failed_attempts=7, locked_until=NOW + timedelta(hours=1)),
        _account("lee", failed_attempts=2),
    )

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.reset_password("kim", "new-hash")

    kim = await _get(engine, "kim")
    lee = await _get(engine, "lee")
    assert kim is not None
    assert (kim.password_hash, kim.failed_attempts, kim.locked_until) == ("new-hash", 0, None)
    assert lee is not None
    assert (lee.password_hash, lee.failed_attempts) == ("hash", 2)


async def test_로그인을_모두_끊으면_그_계정의_끊기지_않은_로그인에_끊은_시각이_적힌다(
    engine: AsyncEngine,
) -> None:
    earlier = NOW - timedelta(hours=1)
    await _add(engine, _account("kim"), _account("lee"))
    live = await _add_login(engine, "kim", revoked_at=None)
    already = await _add_login(engine, "kim", revoked_at=earlier)
    other = await _add_login(engine, "lee", revoked_at=None)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.end_logins_of("kim", NOW)

    assert await _revoked_at(engine, live) == NOW
    assert await _revoked_at(engine, already) == earlier
    assert await _revoked_at(engine, other) is None


async def test_서명_키가_없으면_빈_값이다(engine: AsyncEngine) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        assert await transaction.operators.get_signing_key() is None


async def test_서명_키를_없을_때만_넣고_있으면_그대로_둔다(engine: AsyncEngine) -> None:
    first = SigningKey(key=b"a" * 32, created_at=NOW)
    second = SigningKey(key=b"b" * 32, created_at=NOW + timedelta(minutes=1))

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_signing_key_if_absent(first)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_signing_key_if_absent(second)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        assert await transaction.operators.get_signing_key() == first


async def test_서명_키를_바꾸면_새_키와_시각으로_읽힌다(engine: AsyncEngine) -> None:
    first = SigningKey(key=b"a" * 32, created_at=NOW)
    second = SigningKey(key=b"b" * 32, created_at=NOW + timedelta(minutes=1))
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_signing_key_if_absent(first)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.replace_signing_key(second)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        assert await transaction.operators.get_signing_key() == second


async def test_서명_키가_없어도_바꾸면_넣는다(engine: AsyncEngine) -> None:
    key = SigningKey(key=b"c" * 32, created_at=NOW)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.replace_signing_key(key)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        assert await transaction.operators.get_signing_key() == key


async def test_로그인_기록은_종류와_비운_칸까지_그대로_적힌다(engine: AsyncEngine) -> None:
    event = LoginEvent(
        occurred_at=NOW,
        kind=LoginEventKind.SYSTEM_ADMIN_SET,
        target_account="root",
        actor_account=None,
        remote_address=None,
    )

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_event(event)

    async with engine.connect() as connection:
        result = await connection.execute(
            sa.select(
                tables.login_events.c.occurred_at,
                tables.login_events.c.kind,
                tables.login_events.c.target_account,
                tables.login_events.c.actor_account,
                tables.login_events.c.remote_address,
            )
        )
        assert [tuple(row) for row in result] == [(NOW, "system_admin_set", "root", None, None)]


async def test_로그인_기록은_계정이_없는_이름도_받는다(engine: AsyncEngine) -> None:
    event = LoginEvent(
        occurred_at=NOW,
        kind=LoginEventKind.LOGIN_FAILED,
        target_account="nobody",
        actor_account=None,
        remote_address="10.0.0.1",
    )

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_event(event)


async def test_예외로_나가면_계정과_로그인_기록이_함께_되돌려진다(engine: AsyncEngine) -> None:
    with pytest.raises(RuntimeError):
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.operators.add_account(_account("kim"))
            await transaction.operators.add_login_event(
                LoginEvent(NOW, LoginEventKind.ACCOUNT_CREATED, "kim", None, None)
            )
            raise RuntimeError

    assert await _get(engine, "kim") is None
    async with engine.connect() as connection:
        count = await connection.execute(
            sa.select(sa.func.count()).select_from(tables.login_events)
        )
        assert count.scalar_one() == 0


async def test_계정의_수는_비활성_계정도_센다(engine: AsyncEngine) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        before = await transaction.operators.count_accounts()
    await _add(engine, _account("root", OperatorTier.SYSTEM_ADMIN), _account("kim"))
    async with PostgresUnitOfWork(engine).begin() as transaction:
        after = await transaction.operators.count_accounts()

    assert (before, after) == (0, 2)


async def test_틀린_횟수와_잠금을_적고_지운다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))
    locked_until = NOW + timedelta(minutes=1)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.set_failures("kim", 5, locked_until)
    written = await _get(engine, "kim")
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.clear_failures("kim")
    cleared = await _get(engine, "kim")

    assert written is not None
    assert (written.failed_attempts, written.locked_until) == (5, locked_until)
    assert cleared is not None
    assert (cleared.failed_attempts, cleared.locked_until, cleared.password_hash) == (
        0,
        None,
        "hash",
    )


async def test_틀린_횟수를_지우며_해시를_새_것으로_바꿀_수_있다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim", failed_attempts=3))

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.clear_failures("kim", new_password_hash="newer")

    account = await _get(engine, "kim")
    assert account is not None
    assert (account.password_hash, account.failed_attempts) == ("newer", 0)


async def test_로그인_한_건을_더하고_끊으면_끊은_시각이_적히고_다시_끊어도_그대로다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"))
    session = LoginSession(new_id(), "kim", NOW, NOW, None)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_session(session, "refresh-hash")
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.end_login(session.id, NOW + timedelta(minutes=1))
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.end_login(session.id, NOW + timedelta(minutes=9))

    assert await _revoked_at(engine, session.id) == NOW + timedelta(minutes=1)
    async with engine.connect() as connection:
        refresh = await connection.execute(
            sa.select(tables.refresh_tokens.c.token_hash, tables.refresh_tokens.c.used_at)
        )
        assert [tuple(row) for row in refresh] == [("refresh-hash", None)]


async def test_끝난_로그인만_지우고_끝나지_않은_로그인과_다른_계정은_남긴다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"), _account("lee"))
    idle = timedelta(minutes=30)
    total = timedelta(hours=8)
    now = NOW + timedelta(hours=9)
    sessions = {
        "끊김": LoginSession(new_id(), "kim", now, now, now),
        "쉬는시간": LoginSession(new_id(), "kim", now - timedelta(hours=2), now - idle, None),
        "총시간": LoginSession(new_id(), "kim", now - total, now - timedelta(minutes=1), None),
        "살아있음": LoginSession(new_id(), "kim", now - timedelta(hours=1), now, None),
        "남의것": LoginSession(new_id(), "lee", now - total, now - idle, now),
    }
    async with PostgresUnitOfWork(engine).begin() as transaction:
        for number, session in enumerate(sessions.values()):
            await transaction.operators.add_login_session(session, f"hash-{number}")

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.delete_ended_logins("kim", now=now, idle=idle, total=total)

    async with engine.connect() as connection:
        remaining = await connection.execute(sa.select(tables.login_sessions.c.id))
        kept = {row.id for row in remaining}
        tokens = await connection.execute(
            sa.select(sa.func.count()).select_from(tables.refresh_tokens)
        )
    assert kept == {sessions["살아있음"].id, sessions["남의것"].id}
    assert tokens.scalar_one() == 2


async def test_갱신용_번호의_로그인_한_건을_잠가_읽고_모르는_번호는_빈_값이다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"))
    session = LoginSession(new_id(), "kim", NOW, NOW + timedelta(minutes=1), None)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_session(session, "refresh-hash")

    async with PostgresUnitOfWork(engine).begin() as transaction:
        found = await transaction.operators.lock_refresh_target("refresh-hash")
        unknown = await transaction.operators.lock_refresh_target("other-hash")

    assert unknown is None
    assert found is not None
    assert found.session == session
    assert found.token_used_at is None


async def test_갱신용_번호를_쓴_것으로_적으면_처음_쓴_시각만_남는다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))
    session = LoginSession(new_id(), "kim", NOW, NOW, None)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_session(session, "refresh-hash")

    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.mark_refresh_token_used(
            "refresh-hash", NOW + timedelta(seconds=1)
        )
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.mark_refresh_token_used(
            "refresh-hash", NOW + timedelta(seconds=9)
        )
    async with PostgresUnitOfWork(engine).begin() as transaction:
        found = await transaction.operators.lock_refresh_target("refresh-hash")

    assert found is not None
    assert found.token_used_at == NOW + timedelta(seconds=1)


async def test_새_갱신용_번호를_더하고_마지막_갱신_시각을_적는다(engine: AsyncEngine) -> None:
    await _add(engine, _account("kim"))
    session = LoginSession(new_id(), "kim", NOW, NOW, None)
    refreshed_at = NOW + timedelta(minutes=5)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_session(session, "first-hash")
        await transaction.operators.add_refresh_token(session.id, "second-hash", refreshed_at)
        await transaction.operators.touch_login(session.id, refreshed_at)

    async with PostgresUnitOfWork(engine).begin() as transaction:
        second = await transaction.operators.lock_refresh_target("second-hash")
        first = await transaction.operators.lock_refresh_target("first-hash")

    assert second is not None
    assert first is not None
    assert second.session.last_refreshed_at == refreshed_at
    assert second.session.id == first.session.id == session.id
    assert second.token_used_at is None


async def test_같은_번호를_잠근_사이_다른_요청은_기다렸다가_앞이_적은_쓴_시각을_본다(
    engine: AsyncEngine,
) -> None:
    await _add(engine, _account("kim"))
    session = LoginSession(new_id(), "kim", NOW, NOW, None)
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_login_session(session, "refresh-hash")
    first_holds = asyncio.Event()
    release_first = asyncio.Event()
    seen_by_second: list[datetime | None] = []

    async def first() -> None:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.operators.lock_refresh_target("refresh-hash")
            first_holds.set()
            await release_first.wait()
            await transaction.operators.mark_refresh_token_used("refresh-hash", NOW)

    async def second() -> None:
        await first_holds.wait()
        async with PostgresUnitOfWork(engine).begin() as transaction:
            found = await transaction.operators.lock_refresh_target("refresh-hash")
            assert found is not None
            seen_by_second.append(found.token_used_at)

    first_task = asyncio.create_task(first())
    second_task = asyncio.create_task(second())
    holds_task = asyncio.create_task(first_holds.wait())
    try:
        # 첫 요청이 잠금을 잡기 전에 죽어도 이 시험이 영영 기다리지 않게 둘 중 먼저 끝나는 쪽을
        # 본다.
        await asyncio.wait({first_task, holds_task}, return_when=asyncio.FIRST_COMPLETED)
        assert first_holds.is_set(), "첫 요청이 잠금을 잡기 전에 끝났다"
        await asyncio.sleep(0.2)
        assert seen_by_second == []
    finally:
        # 단언이 깨져도 첫 요청을 풀어 트랜잭션과 연결이 매달리지 않게 한다.
        release_first.set()
        if not first_holds.is_set():
            # 잠금을 잡기 전에 죽었다. 둘째는 신호를 영영 못 받으므로 취소하고 첫 요청의 예외를
            # 올린다.
            second_task.cancel()
        holds_task.cancel()
        await asyncio.gather(first_task, second_task)

    assert seen_by_second == [NOW]
