"""서버가 뜰 때 만들고 내릴 때 닫는 로그인의 부품(admin 명세 "층과 의존성").

해시 전용 스레드 넷, 가짜 해시, 서명 키의 첫 읽기를 앱의 수명 주기(lifespan)에서 만든다. 서명 키가
없으면 서버를 띄우지 않는다. 키는 `rag-engine migrate`가 넣고, 서버는 그 키를 메모리에 두고 10초마다
다시 읽는다(`SigningKeyCache`). 이 객체는 수명 주기가 `start`를
부를 때까지 비어 있고, 그 전에 `services`를 읽으면 오류다.
"""

import secrets
from collections.abc import Callable
from datetime import datetime

from rag_engine.adapters.threaded_password_hasher import ThreadedPasswordHasher
from rag_engine.app.login import LoginPolicy, LoginServices
from rag_engine.domain.ports import LoginTokenCodec, PasswordHasher, UnitOfWork
from rag_engine.server.signing_key_cache import SigningKeyCache

_FAKE_PASSWORD_BYTES = 24


class LoginRuntime:
    def __init__(
        self,
        *,
        unit_of_work: UnitOfWork,
        hasher: PasswordHasher,
        codec: LoginTokenCodec,
        clock: Callable[[], datetime],
        policy: LoginPolicy,
        signing_keys: SigningKeyCache,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._codec = codec
        self._clock = clock
        self._policy = policy
        self._signing_keys = signing_keys
        self._threaded: ThreadedPasswordHasher | None = None
        self._services: LoginServices | None = None

    def clock(self) -> datetime:
        """주입한 시계로 지금을 읽는다. 시작 전에도 부를 수 있다."""
        return self._clock()

    @property
    def services(self) -> LoginServices:
        if self._services is None:
            raise RuntimeError(
                "로그인 부품이 아직 뜨지 않았다. 앱의 수명 주기가 start를 불러야 한다"
            )
        return self._services

    async def start(self) -> None:
        """키를 읽고 가짜 해시를 만든다. 키가 없으면 `ConfigurationError`다."""
        await self._signing_keys.start()
        threaded = ThreadedPasswordHasher(self._hasher)
        self._threaded = threaded
        fake_hash = await threaded.hash(secrets.token_urlsafe(_FAKE_PASSWORD_BYTES))
        self._services = LoginServices(
            unit_of_work=self._unit_of_work,
            hasher=threaded,
            codec=self._codec,
            clock=self._clock,
            policy=self._policy,
            fake_hash=fake_hash,
            signing_keys=self._signing_keys,
        )

    def close(self) -> None:
        self._signing_keys.close()
        if self._threaded is not None:
            self._threaded.close()
