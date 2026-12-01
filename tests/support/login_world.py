"""쿠키 로그인 시험이 함께 쓰는 부품(admin 04). 가짜 시계, 가짜 해셔, 계정 심기, 로그인 기록 읽기.

해셔는 Argon2를 흉내 낸 빠른 것이다. 해시 글은 `fake$<비밀번호>`이고 `old$<비밀번호>`는 "매개변수가
옛날인 해시"로 읽어 `needs_rehash`가 참이다. 호출을 기록해 시험이 견줌 횟수를 센다(응답 시간 대신
호출 횟수로 "계정이 없어도 견줌을 한 번 한다"를 확인한다).
"""

import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg
from tests.harness import RunningServer

from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.settings import Settings
from rag_engine.domain.operators import OperatorAccount, OperatorTier, normalize_password

STRONG_PASSWORD = "Abcdef12!x"


class FakeClock:
    """시험이 앞으로 돌리는 시계. 서버 스레드와 시험 스레드가 함께 읽는다."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime.now(UTC)
        self._lock = threading.Lock()

    def __call__(self) -> datetime:
        with self._lock:
            return self._now

    def advance(self, delta: timedelta) -> None:
        with self._lock:
            self._now += delta


class RecordingHasher:
    """빠른 가짜 해셔. 호출한 것을 기록한다."""

    def __init__(self) -> None:
        self.verify_calls: list[str] = []
        self.hash_calls: list[str] = []
        self.rehash_checks: list[str] = []
        self._lock = threading.Lock()
        # `hold()`로 닫으면 `verify`가 `release()`까지 멈춘다. 멈춘 호출이 들어왔음은 `entered`로
        # 안다.
        self._gate = threading.Event()
        self._gate.set()
        self.entered = threading.Event()

    def hold(self) -> None:
        self.entered.clear()
        self._gate.clear()

    def release(self) -> None:
        self._gate.set()

    def hash(self, password: str) -> str:
        with self._lock:
            self.hash_calls.append(password)
        return f"fake${password}"

    def verify(self, password_hash: str, password: str) -> bool:
        with self._lock:
            self.verify_calls.append(password_hash)
        self.entered.set()
        assert self._gate.wait(timeout=30), "해셔가 풀리지 않았다"
        return password_hash in {f"fake${password}", f"old${password}"}

    def needs_rehash(self, password_hash: str) -> bool:
        with self._lock:
            self.rehash_checks.append(password_hash)
        return not password_hash.startswith("fake$")

    def verify_count(self) -> int:
        with self._lock:
            return len(self.verify_calls)


def seed_account(
    settings: Settings,
    name: str,
    password: str | None = STRONG_PASSWORD,
    *,
    tier: OperatorTier = OperatorTier.ADMIN,
    stored_hash: str | None = None,
    disabled: bool = False,
) -> None:
    """계정을 하나 심는다. `password`가 `None`이면 비밀번호 미설정이다. `stored_hash`를 주면 그
    글을 해시 칸에 그대로 넣는다(옛 매개변수의 해시를 만들 때)."""
    now = datetime.now(UTC)
    if stored_hash is not None:
        password_hash: str | None = stored_hash
    elif password is None:
        password_hash = None
    else:
        password_hash = f"fake${normalize_password(password)}"

    async def run() -> None:
        engine = create_engine(settings.database_url)
        try:
            async with PostgresUnitOfWork(engine).begin() as transaction:
                await transaction.operators.add_account(
                    OperatorAccount(
                        name=name,
                        tier=tier,
                        password_hash=password_hash,
                        disabled_at=now if disabled else None,
                        failed_attempts=0,
                        locked_until=None,
                        created_at=now,
                    )
                )
        finally:
            await engine.dispose()

    run_in_selector_loop(run())


@dataclass(frozen=True, slots=True)
class EventRow:
    kind: str
    target: str | None
    actor: str | None
    remote_address: str | None


def login_events(settings: Settings) -> list[EventRow]:
    """로그인 기록을 쌓인 차례로 읽는다."""
    with psycopg.connect(settings.database_url) as connection:
        rows = connection.execute(
            "SELECT kind, target_account, actor_account, remote_address"
            " FROM login_events ORDER BY id"
        ).fetchall()
    return [EventRow(*row) for row in rows]


def account_row(settings: Settings, name: str) -> tuple[int, datetime | None, str | None]:
    """(연속 틀린 횟수, 잠겨 풀리는 시각, 비밀번호 해시)."""
    with psycopg.connect(settings.database_url) as connection:
        row = connection.execute(
            "SELECT failed_attempts, locked_until, password_hash"
            " FROM operator_accounts WHERE name = %s",
            (name,),
        ).fetchone()
    assert row is not None
    return row[0], row[1], row[2]


def live_login_count(settings: Settings, name: str) -> int:
    """그 계정의 끊기지 않은 로그인의 수."""
    with psycopg.connect(settings.database_url) as connection:
        row = connection.execute(
            "SELECT count(*) FROM login_sessions WHERE account_name = %s AND revoked_at IS NULL",
            (name,),
        ).fetchone()
    assert row is not None
    return int(row[0])


@dataclass(frozen=True, slots=True)
class World:
    """가짜 시계와 가짜 해셔를 끼운 서버 하나.
    심어 둔 계정은 `alice`(시스템 관리자)와 `bob`(관리자)이다."""

    server: RunningServer
    clock: FakeClock
    hasher: RecordingHasher
