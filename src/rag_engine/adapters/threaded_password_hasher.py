"""해시와 견줌을 전용 스레드 넷에서 돌린다(`AsyncPasswordHasher` 포트의 구현. admin 명세 "운영자
계정과 비밀번호").

파이썬의 기본 스레드 묶음에 넘기면 스레드마다 메모리가 남는다. agent-os가 쟀다(기본 묶음은 로그인
40개를 세 번 보낸 뒤 685~818MiB가 남았고 전용 넷은 76.7~76.9MiB였다. 이 저장소에서 다시 재지
않았다). 그래서 서버가 뜰 때 이 객체를 만들어 앱의 수명 주기에 묶고 내릴 때 `close`한다.
`needs_rehash`는 해시 글의 매개변수만 읽는 일이라 스레드로 넘기지 않는다.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Final

from rag_engine.domain.ports import PasswordHasher

HASH_THREADS: Final = 4
THREAD_NAME_PREFIX: Final = "rag-hash"


class ThreadedPasswordHasher:
    def __init__(self, hasher: PasswordHasher) -> None:
        self._hasher = hasher
        self._executor = ThreadPoolExecutor(
            max_workers=HASH_THREADS, thread_name_prefix=THREAD_NAME_PREFIX
        )

    async def hash(self, password: str) -> str:
        return await asyncio.get_running_loop().run_in_executor(
            self._executor, self._hasher.hash, password
        )

    async def verify(self, password_hash: str, password: str) -> bool:
        return await asyncio.get_running_loop().run_in_executor(
            self._executor, self._hasher.verify, password_hash, password
        )

    async def needs_rehash(self, password_hash: str) -> bool:
        return self._hasher.needs_rehash(password_hash)

    def close(self) -> None:
        """진행 중인 일이 끝나길 기다리지 않고 닫는다. 대기 중인 일은 버린다."""
        self._executor.shutdown(wait=False, cancel_futures=True)
