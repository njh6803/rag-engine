"""같은 이름의 읽기 토큰을 만드는 명령이 겹칠 때 무엇이 남는지 잰다.

묻는 것은 넷이다.
- 지금 있는 저장 메서드(`list_tokens`, `revoke`, `add`)를 차례로 부르기만 하면 어떻게 되는가(N).
- 확인한 토큰의 번호를 받아 한 트랜잭션에서 다시 읽고 회수하고 더하는 메서드 하나에, 명령끼리 차례를
  세우는 어드바이저리 잠금을 두면 어떻게 되는가(A).
- 같은 메서드가 토큰 표를 통째로 잠그면 무엇이 다른가(T).
- 어드바이저리 잠금과 다시 읽기를 한 문장에 쓰면 어떻게 되는가(S).

관리 API의 발급과 회수는 지금 있는 `add`와 `revoke`를 그대로 부른 것이다. 저장소의 진짜 스키마와
어댑터를 쓰고, 후보 메서드만 이 파일에 있다. 회차마다 토큰 표를 비우고 시작한다. 재려는 겹침이
실제로 났는지를 함께 찍는다.

실행(저장소 루트, 테스트 PostgreSQL이 떠 있어야 한다. `compose.test.yml` 머리 주석):
    RAG_TEST_DATABASE_URL=postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test \
        uv run python .scratch/api-port-and-reader-token/probes/token_concurrency/run.py \
        > .scratch/api-port-and-reader-token/probes/token_concurrency/run_out.txt
"""

import asyncio
import os
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Final
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import psycopg
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.migrate import upgrade_to_head
from rag_engine.adapters.postgres.token_store import PostgresTokenStore
from rag_engine.app.tokens import hash_token, new_token_text
from rag_engine.domain.entities import Token, TokenRole
from rag_engine.domain.identifiers import new_id

PROBE_DATABASE: Final = "probe_reader_token"
LOCK_KEY: Final = 0x52414703
NAME: Final = "agent-os"
RUNS_AT_ONCE: Final = 10
REPEATS: Final = 20
BLOCKED_AFTER_SECONDS: Final = 2.0

type Hook = Callable[[], Awaitable[None]]


async def _no_pause() -> None:
    return None


class Lock(Enum):
    ADVISORY = "명령끼리 차례를 세우는 어드바이저리 잠금"
    TABLE = "토큰 표 전체를 SHARE ROW EXCLUSIVE로 잠금"


class NameTaken(Exception):
    """같은 이름의 살아 있는 읽기 토큰이 이미 있다."""


class NotReplaceable(Exception):
    """바꿀 토큰 가운데 지식베이스 범위나 만료를 정한 것이 있다."""


class Changed(Exception):
    """확인한 뒤에 같은 이름의 토큰이 달라졌다. 아무것도 쓰지 않았다."""


class CandidateStore(PostgresTokenStore):
    """후보 메서드 하나를 더한 저장소. 나머지는 저장소의 어댑터 그대로다."""

    def __init__(self, engine: AsyncEngine, lock: Lock) -> None:
        super().__init__(engine)
        self._probe_engine = engine
        self._lock = lock

    async def _take_lock(self, connection: AsyncConnection) -> None:
        match self._lock:
            case Lock.ADVISORY:
                await connection.execute(sa.select(sa.func.pg_advisory_xact_lock(LOCK_KEY)))
            case Lock.TABLE:
                await connection.execute(sa.text("LOCK TABLE tokens IN SHARE ROW EXCLUSIVE MODE"))

    async def issue_reader(
        self, token: Token, replaced: Sequence[UUID], after_reread: Hook = _no_pause
    ) -> None:
        """`replaced`가 지금 살아 있는 같은 이름의 읽기 토큰 전부일 때만 그것들을 회수하고 `token`을
        더한다. 다르면 아무것도 쓰지 않고 `Changed`를 올린다."""
        columns = tables.tokens.c
        async with self._probe_engine.begin() as connection:
            await self._take_lock(connection)
            found = await connection.scalars(
                sa.select(columns.id).where(
                    columns.name == token.name,
                    columns.role == TokenRole.READER.value,
                    columns.revoked_at.is_(None),
                    sa.or_(columns.expires_at.is_(None), columns.expires_at > token.created_at),
                )
            )
            if set(found) != set(replaced):
                raise Changed
            await after_reread()
            await connection.execute(
                sa.update(tables.tokens)
                .where(columns.id.in_(replaced), columns.revoked_at.is_(None))
                .values(revoked_at=token.created_at)
            )
            await connection.execute(
                sa.insert(tables.tokens).values(
                    id=token.id,
                    name=token.name,
                    token_hash=token.token_hash,
                    role=token.role.value,
                    knowledge_base_ids=list(token.knowledge_base_ids),
                    expires_at=token.expires_at,
                    revoked_at=None,
                    created_at=token.created_at,
                )
            )


def reader(
    name: str = NAME,
    *,
    scope: tuple[UUID, ...] = (),
    expires_at: datetime | None = None,
) -> Token:
    return Token(
        id=new_id(),
        name=name,
        token_hash=hash_token(new_token_text()),
        role=TokenRole.READER,
        knowledge_base_ids=scope,
        expires_at=expires_at,
        revoked_at=None,
        created_at=datetime.now(UTC),
    )


def is_live(token: Token, now: datetime) -> bool:
    return token.revoked_at is None and (token.expires_at is None or token.expires_at > now)


async def live_readers(store: PostgresTokenStore) -> list[Token]:
    now = datetime.now(UTC)
    return [
        token
        for token in await store.list_tokens()
        if token.role is TokenRole.READER and token.name == NAME and is_live(token, now)
    ]


async def create(store: CandidateStore, after_check: Hook = _no_pause) -> Token:
    """후보: 옵션 없이 친 명령."""
    if await live_readers(store):
        raise NameTaken
    await after_check()
    token = reader()
    await store.issue_reader(token, ())
    return token


async def replace(
    store: CandidateStore, after_check: Hook = _no_pause, after_reread: Hook = _no_pause
) -> Token:
    """후보: `--replace`를 붙여 친 명령."""
    current = await live_readers(store)
    if any(token.knowledge_base_ids or token.expires_at is not None for token in current):
        raise NotReplaceable
    await after_check()
    token = reader()
    await store.issue_reader(token, [token.id for token in current], after_reread)
    return token


async def create_with_today_parts(
    store: PostgresTokenStore, after_check: Hook = _no_pause
) -> Token:
    """지금 있는 메서드만으로 지은, 옵션 없이 친 명령."""
    if await live_readers(store):
        raise NameTaken
    await after_check()
    token = reader()
    await store.add(token)
    return token


async def replace_with_today_parts(
    store: PostgresTokenStore, after_check: Hook = _no_pause, after_revoke: Hook = _no_pause
) -> Token:
    """지금 있는 메서드만으로 지은, `--replace`를 붙여 친 명령."""
    current = await live_readers(store)
    await after_check()
    token = reader()
    for old in current:
        await store.revoke(old.id, token.created_at)
    await after_revoke()
    await store.add(token)
    return token


async def outcome(work: Awaitable[Token]) -> str:
    try:
        await work
    except (NameTaken, NotReplaceable, Changed) as error:
        return type(error).__name__
    return "만들었다"


async def timed(work: Awaitable[object]) -> str:
    """막히는지 본다. 정한 시간 안에 끝나지 않으면 막힌 것으로 적고 그 일을 거둔다."""
    started = time.perf_counter()
    try:
        await asyncio.wait_for(work, BLOCKED_AFTER_SECONDS)
    except TimeoutError:
        return f"{BLOCKED_AFTER_SECONDS:.0f}초를 기다려도 끝나지 않았다"
    return f"끝났다({(time.perf_counter() - started) * 1000:.0f}ms)"


def told(results: Sequence[str]) -> str:
    return ", ".join(f"{name} {count}" for name, count in sorted(Counter(results).items()))


class Probe:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self.today = PostgresTokenStore(engine)
        self.advisory = CandidateStore(engine, Lock.ADVISORY)
        self.table = CandidateStore(engine, Lock.TABLE)

    async def empty(self) -> None:
        async with self._engine.begin() as connection:
            await connection.execute(sa.delete(tables.tokens))

    async def settings(self) -> None:
        async with self._engine.connect() as connection:
            version = await connection.scalar(sa.text("SHOW server_version"))
            isolation = await connection.scalar(sa.text("SHOW transaction_isolation"))
        print(
            f"PostgreSQL {version}, 격리 수준 {isolation}. "
            f"한꺼번에 {RUNS_AT_ONCE}번씩 {REPEATS}회 되풀이한다"
        )

    async def after(self, label: str) -> None:
        live = await live_readers(self.today)
        everything = await self.today.list_tokens()
        print(f"  {label}: 살아 있는 토큰 {len(live)}, 그 밖의 토큰 {len(everything) - len(live)}")

    # ---- N: 지금 있는 메서드만으로

    async def n1(self) -> None:
        print("\n[N1] 지금 있는 메서드만으로. 옵션 없이 둘을 치고 둘 다 확인을 마친 뒤 저장한다")
        await self.empty()
        both = asyncio.Barrier(2)

        async def meet() -> None:
            await both.wait()

        results = await asyncio.gather(
            *(outcome(create_with_today_parts(self.today, meet)) for _ in range(2))
        )
        print(f"  명령의 결과: {told(results)}")
        await self.after("끝난 뒤")

    async def n2(self) -> None:
        print(
            f"\n[N2] 지금 있는 메서드만으로. 옵션 없이 {RUNS_AT_ONCE}번을 맞추지 않고 한꺼번에 친다"
        )
        live_counts: list[int] = []
        for _ in range(REPEATS):
            await self.empty()
            await asyncio.gather(
                *(outcome(create_with_today_parts(self.today)) for _ in range(RUNS_AT_ONCE))
            )
            live_counts.append(len(await live_readers(self.today)))
        print(f"  회차마다 살아 있는 토큰의 수: {live_counts}")

    async def n3(self) -> None:
        print("\n[N3] 지금 있는 메서드만으로. --replace가 회수하고 더하기 전에 끊긴다")
        await self.empty()
        await self.today.add(reader())
        await self.after("시작")

        class Cut(Exception):
            pass

        async def cut() -> None:
            raise Cut

        try:
            await replace_with_today_parts(self.today, after_revoke=cut)
        except Cut:
            print("  명령의 결과: 끊겼다")
        await self.after("끝난 뒤")

    async def n4(self) -> None:
        print("\n[N4] 지금 있는 메서드만으로. --replace 둘이 같은 옛 토큰을 확인한 뒤 저장한다")
        await self.empty()
        await self.today.add(reader())
        both = asyncio.Barrier(2)

        async def meet() -> None:
            await both.wait()

        results = await asyncio.gather(
            *(outcome(replace_with_today_parts(self.today, meet)) for _ in range(2))
        )
        print(f"  명령의 결과: {told(results)}")
        await self.after("끝난 뒤")

    # ---- A, T: 후보 메서드

    async def many(self, code: str, store: CandidateStore, lock: Lock) -> None:
        print(
            f"\n[{code}1] {lock.value}. 옵션 없이 {RUNS_AT_ONCE}번이 모두 확인을 마친 뒤 저장한다"
        )
        results: list[str] = []
        live_counts: list[int] = []
        for _ in range(REPEATS):
            await self.empty()
            barrier = asyncio.Barrier(RUNS_AT_ONCE)

            async def meet(at: asyncio.Barrier = barrier) -> None:
                await at.wait()

            results += await asyncio.gather(
                *(outcome(create(store, meet)) for _ in range(RUNS_AT_ONCE))
            )
            live_counts.append(len(await live_readers(self.today)))
        print(f"  명령의 결과를 모두 더하면: {told(results)}")
        print(f"  회차마다 살아 있는 토큰의 수: {live_counts}")

        print(
            f"\n[{code}2] {lock.value}. --replace {RUNS_AT_ONCE}번이 모두 확인을 마친 뒤 저장한다"
        )
        results = []
        live_counts = []
        for _ in range(REPEATS):
            await self.empty()
            await self.today.add(reader())
            barrier = asyncio.Barrier(RUNS_AT_ONCE)

            async def meet_again(at: asyncio.Barrier = barrier) -> None:
                await at.wait()

            results += await asyncio.gather(
                *(outcome(replace(store, meet_again)) for _ in range(RUNS_AT_ONCE))
            )
            live_counts.append(len(await live_readers(self.today)))
        print(f"  명령의 결과를 모두 더하면: {told(results)}")
        print(f"  회차마다 살아 있는 토큰의 수: {live_counts}")

    async def a3(self) -> None:
        print(
            "\n[A3] 확인을 마치고 저장하기 전에, 관리 API가 범위를 정한 같은 이름의 토큰을 발급한다"
        )
        await self.empty()
        old = reader()
        await self.today.add(old)
        scoped = reader(scope=(new_id(),))

        async def issue_scoped() -> None:
            await self.today.add(scoped)

        print(f"  --replace의 결과: {await outcome(replace(self.advisory, issue_scoped))}")
        live = {token.id for token in await live_readers(self.today)}
        print(f"  옛 토큰이 살아 있다: {old.id in live}")
        print(f"  범위를 정한 토큰이 살아 있다: {scoped.id in live}")
        print(f"  다시 친 --replace의 결과: {await outcome(replace(self.advisory))}")
        await self.after("끝난 뒤")

    async def a4(self) -> None:
        print(
            "\n[A4] 다시 읽고 나서 커밋하기 전에, "
            "관리 API가 범위를 정한 같은 이름의 토큰을 발급한다"
        )
        await self.empty()
        old = reader()
        await self.today.add(old)
        scoped = reader(scope=(new_id(),))
        waited: list[str] = []

        async def issue_scoped() -> None:
            waited.append(await timed(self.today.add(scoped)))

        result = await outcome(replace(self.advisory, after_reread=issue_scoped))
        print(f"  --replace의 결과: {result}")
        print(f"  그사이 관리 API의 발급: {waited[0]}")
        live = {token.id for token in await live_readers(self.today)}
        print(f"  옛 토큰이 살아 있다: {old.id in live}")
        print(f"  범위를 정한 토큰이 살아 있다: {scoped.id in live}")
        await self.after("끝난 뒤")

    async def a5(self) -> None:
        print("\n[A5] 확인을 마치고 저장하기 전에, 관리 API가 그 옛 토큰을 회수한다")
        await self.empty()
        old = reader()
        await self.today.add(old)

        async def revoke_old() -> None:
            await self.today.revoke(old.id, datetime.now(UTC))

        print(f"  --replace의 결과: {await outcome(replace(self.advisory, revoke_old))}")
        await self.after("끝난 뒤")
        print(f"  다시 친 --replace의 결과: {await outcome(replace(self.advisory))}")
        await self.after("다시 친 뒤")

    async def a6(self) -> None:
        print("\n[A6] 다시 읽고 나서 커밋하기 전에, 관리 API가 그 옛 토큰을 회수한다")
        await self.empty()
        old = reader()
        await self.today.add(old)
        first_revoked_at = datetime.now(UTC) - timedelta(seconds=30)
        waited: list[str] = []

        async def revoke_old() -> None:
            waited.append(await timed(self.today.revoke(old.id, first_revoked_at)))

        print(
            f"  --replace의 결과: {await outcome(replace(self.advisory, after_reread=revoke_old))}"
        )
        print(f"  그사이 관리 API의 회수: {waited[0]}")
        stored = await self.today.get(old.id)
        kept = stored is not None and stored.revoked_at == first_revoked_at
        print(f"  옛 토큰의 회수 시각이 관리 API가 적은 그대로다: {kept}")
        await self.after("끝난 뒤")

    async def a7(self) -> None:
        print(
            "\n[A7] 만료를 정한 토큰이 섞여 있을 때 --replace, 지난 만료의 토큰만 있을 때 옵션 없이"
        )
        await self.empty()
        await self.today.add(reader())
        await self.today.add(reader(expires_at=datetime.now(UTC) + timedelta(days=1)))
        await self.after("시작")
        print(f"  --replace의 결과: {await outcome(replace(self.advisory))}")
        await self.after("끝난 뒤")
        await self.empty()
        await self.today.add(reader(expires_at=datetime.now(UTC) - timedelta(days=1)))
        result = await outcome(create(self.advisory))
        print(f"  지난 만료의 토큰만 있을 때 옵션 없이 친 결과: {result}")
        await self.after("끝난 뒤")

    async def others_while_holding(self, code: str, store: CandidateStore, lock: Lock) -> None:
        print(f"\n[{code}8] {lock.value}. 명령이 다시 읽고 나서 멈춰 있는 동안 다른 일이 막히는가")
        await self.empty()
        old = reader()
        other = reader("다른 프로그램")
        await self.today.add(old)
        await self.today.add(other)
        lines: list[str] = []

        async def try_others() -> None:
            found = await timed(self.today.get_by_hash(old.token_hash))
            lines.append(f"토큰을 확인하는 조회: {found}")
            lines.append(f"관리 API의 목록: {await timed(self.today.list_tokens())}")
            issued = await timed(self.today.add(reader("또 다른 프로그램")))
            lines.append(f"관리 API의 발급: {issued}")
            revoked = await timed(self.today.revoke(other.id, datetime.now(UTC)))
            lines.append(f"관리 API의 회수: {revoked}")

        result = await outcome(replace(store, after_reread=try_others))
        for line in lines:
            print(f"  {line}")
        print(f"  --replace의 결과: {result}")

    # ---- S: 잠금과 다시 읽기를 한 문장에

    async def s1(self) -> None:
        print("\n[S1] 어드바이저리 잠금을 기다린 쪽이 앞 명령이 더한 토큰을 보는가")
        count = "SELECT count(*) FROM tokens WHERE revoked_at IS NULL"
        lock = f"SELECT pg_advisory_xact_lock({LOCK_KEY})"
        ways = {
            "잠금 다음의 새 문장에서 읽으면": (lock, count),
            "한 문장에서 읽으면": (
                f"WITH held AS MATERIALIZED ({lock}) SELECT ({count}) FROM held",
            ),
        }
        for label, statements in ways.items():
            await self.empty()
            async with self._engine.connect() as first, self._engine.connect() as second:
                await first.execute(sa.select(sa.func.pg_advisory_xact_lock(LOCK_KEY)))

                waiting = asyncio.create_task(self._last_number(second, statements))
                held = await self._someone_waits()
                await first.execute(
                    sa.insert(tables.tokens).values(
                        id=new_id(),
                        name=NAME,
                        token_hash=hash_token(new_token_text()),
                        role=TokenRole.READER.value,
                        knowledge_base_ids=[],
                        created_at=datetime.now(UTC),
                    )
                )
                await first.commit()
                seen = await waiting
                await second.rollback()
            print(f"  {label}: 토큰 {seen}개를 봤다(잠금을 기다리는 것을 확인했다: {held})")

    async def _last_number(self, connection: AsyncConnection, statements: Sequence[str]) -> int:
        """문장을 차례로 돌리고 마지막 문장이 낸 수를 낸다."""
        for statement in statements[:-1]:
            await connection.execute(sa.text(statement))
        return int((await connection.execute(sa.text(statements[-1]))).scalar_one())

    async def _someone_waits(self) -> bool:
        """둘째 연결이 잠금을 기다리기 시작할 때까지 본다."""
        waiting = sa.text(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
        )
        for _ in range(200):
            async with self._engine.connect() as connection:
                if int((await connection.execute(waiting)).scalar_one()) > 0:
                    return True
            await asyncio.sleep(0.01)
        return False


async def measure(database_url: str) -> None:
    engine = create_engine(database_url, at_least_connections=RUNS_AT_ONCE * 2)
    try:
        probe = Probe(engine)
        await probe.settings()
        await probe.n1()
        await probe.n2()
        await probe.n3()
        await probe.n4()
        await probe.many("A", probe.advisory, Lock.ADVISORY)
        await probe.a3()
        await probe.a4()
        await probe.a5()
        await probe.a6()
        await probe.a7()
        await probe.others_while_holding("A", probe.advisory, Lock.ADVISORY)
        await probe.many("T", probe.table, Lock.TABLE)
        await probe.others_while_holding("T", probe.table, Lock.TABLE)
        await probe.s1()
    finally:
        await engine.dispose()


def main() -> None:
    server_url = os.environ["RAG_TEST_DATABASE_URL"]
    probe_url = urlunsplit(urlsplit(server_url)._replace(path=f"/{PROBE_DATABASE}"))
    drop = f"DROP DATABASE IF EXISTS {PROBE_DATABASE} WITH (FORCE)"
    with psycopg.connect(server_url, autocommit=True) as server:
        server.execute(drop)
        server.execute(f"CREATE DATABASE {PROBE_DATABASE}")
    try:
        upgrade_to_head(probe_url)
        run_in_selector_loop(measure(probe_url))
    finally:
        with psycopg.connect(server_url, autocommit=True) as server:
            server.execute(drop)


if __name__ == "__main__":
    main()
