"""해시 전용 스레드 넷(admin 명세 "운영자 계정과 비밀번호"). 해시와 견줌은 이벤트 루프 밖의
전용 스레드에서 돌고, 기본 스레드 묶음에는 닿지 않는다."""

import asyncio
import threading

import pytest

from rag_engine.adapters.password_hasher import Argon2PasswordHasher
from rag_engine.adapters.threaded_password_hasher import (
    HASH_THREADS,
    THREAD_NAME_PREFIX,
    ThreadedPasswordHasher,
)


class _RecordingHasher:
    """어느 스레드에서 불렸는지 적는 가짜 해셔."""

    def __init__(self) -> None:
        self.threads: list[str] = []

    def hash(self, password: str) -> str:
        self.threads.append(threading.current_thread().name)
        return f"hash:{password}"

    def verify(self, password_hash: str, password: str) -> bool:
        self.threads.append(threading.current_thread().name)
        return password_hash == f"hash:{password}"

    def needs_rehash(self, password_hash: str) -> bool:
        self.threads.append(threading.current_thread().name)
        return password_hash.endswith("old")


async def test_해시와_견줌은_전용_스레드에서_돈다() -> None:
    recording = _RecordingHasher()
    hasher = ThreadedPasswordHasher(recording)
    try:
        hashed = await hasher.hash("Passw0rd!")
        matched = await hasher.verify(hashed, "Passw0rd!")
        mismatched = await hasher.verify(hashed, "Other1!")
    finally:
        hasher.close()

    assert (hashed, matched, mismatched) == ("hash:Passw0rd!", True, False)
    assert len(recording.threads) == 3
    assert all(name.startswith(THREAD_NAME_PREFIX) for name in recording.threads)


async def test_다시_해시가_필요한지는_가볍게_바로_답한다() -> None:
    recording = _RecordingHasher()
    hasher = ThreadedPasswordHasher(recording)
    try:
        assert await hasher.needs_rehash("x-old") is True
        assert await hasher.needs_rehash("x-new") is False
    finally:
        hasher.close()


async def test_동시에_넷까지만_견주고_다섯째는_기다린다() -> None:
    started = threading.Semaphore(0)
    release = threading.Event()
    running = 0
    peak = 0
    guard = threading.Lock()

    class Blocking(_RecordingHasher):
        def verify(self, password_hash: str, password: str) -> bool:
            nonlocal running, peak
            with guard:
                running += 1
                peak = max(peak, running)
            started.release()
            release.wait(timeout=10)
            with guard:
                running -= 1
            return True

    hasher = ThreadedPasswordHasher(Blocking())
    try:
        calls = [asyncio.create_task(hasher.verify("h", "p")) for _ in range(HASH_THREADS + 2)]
        loop = asyncio.get_running_loop()
        for _ in range(HASH_THREADS):
            assert await loop.run_in_executor(None, _acquire, started)
        await asyncio.sleep(0.1)
        assert peak == HASH_THREADS
        release.set()
        assert await asyncio.gather(*calls) == [True] * (HASH_THREADS + 2)
    finally:
        release.set()
        hasher.close()


def _acquire(semaphore: threading.Semaphore) -> bool:
    return semaphore.acquire(timeout=10)


async def test_실제_Argon2_해시도_전용_스레드를_거쳐_맞는다() -> None:
    hasher = ThreadedPasswordHasher(Argon2PasswordHasher())
    try:
        hashed = await hasher.hash("Passw0rd!")
        assert await hasher.verify(hashed, "Passw0rd!") is True
        assert await hasher.verify(hashed, "Wrong0rd!") is False
        assert await hasher.needs_rehash(hashed) is False
    finally:
        hasher.close()


async def test_닫은_뒤에는_일을_더_받지_않는다() -> None:
    hasher = ThreadedPasswordHasher(_RecordingHasher())
    await hasher.hash("Passw0rd!")
    hasher.close()

    with pytest.raises(RuntimeError):
        await hasher.hash("Passw0rd!")
