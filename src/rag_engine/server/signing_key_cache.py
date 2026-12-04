"""서명 키를 메모리에 두고 10초마다 데이터베이스에서 다시 읽는 부품(admin 명세 "서명 키와 로그인을
끊는 일", ADR 0025).

`rag-engine rotate-signing-key`가 키를 바꾸면 도는 서버가 키를 다시 읽는 대로 새 키를 쓴다. 규칙은
이렇다.

- 쿠키 요청을 판정할 때 마지막으로 읽은 지 10초가 지났으면 다시 읽는다. 10초는 주입한 시계로 세고,
  마지막으로 읽은 시각은 읽기를 시작한 시각이다(뜰 때의 첫 읽기도 같다). 실패해도 적으므로 다음
  다시 읽기는 10초 뒤에 선다.
- 다시 읽기는 한 번에 하나만 돈다. 시작한 요청과 도는 동안 온 요청은 모두 그 읽기를 기다려 그
  결과로 판정한다. 기다리지 않고 메모리의 키로 판정하면, 키를 바꾼 뒤 한동안 요청이 없다가 몰려온
  요청이 도는 읽기 동안 옛 키로 통해 옛 키가 통하는 기한이 없어진다.
- 읽기는 그것을 시작한 요청과 따로 돈다. 그 요청이 끊겨도 멈추지 않는다.
- 5초(시험이 바꿔 넣는다) 안에 끝나지 않으면 그 순간 실패로 끝난다. 읽기에 취소를 알리고 그 뒤
  돌아온 결과는 받지 않으며, 하나만 도는 자리를 그때 비운다. 돌아오지 않는 읽기가 기다리는 요청을
  모두 붙잡고 다음 읽기를 막는 일을 닫으려는 것이다.
- 실패하면(예외, 시간 초과, 저장된 키가 없음) 기다린 요청은 메모리의 키로 판정하고 경고 로그를
  한 줄 남긴다. 로그에는 키의 값도 예외의 글도 싣지 않는다(원칙 V).
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Final

from rag_engine.adapters.log_format import log_event
from rag_engine.app.signing_key import SIGNING_KEY_MISSING_MESSAGE, SigningKeyReader
from rag_engine.domain.errors import ConfigurationError
from rag_engine.domain.operators import SigningKey

logger = logging.getLogger(__name__)

DEFAULT_RELOAD_INTERVAL: Final = timedelta(seconds=10)
DEFAULT_RELOAD_TIMEOUT_SECONDS: Final = 5.0


def _discard_outcome(task: asyncio.Task[SigningKey | None]) -> None:
    """버린 읽기가 나중에 끝나며 낸 예외를 '받지 않은 예외' 경고로 남기지 않게 꺼내 둔다."""
    if not task.cancelled():
        task.exception()


class SigningKeyCache:
    def __init__(
        self,
        reader: SigningKeyReader,
        clock: Callable[[], datetime],
        *,
        interval: timedelta = DEFAULT_RELOAD_INTERVAL,
        reload_timeout: float = DEFAULT_RELOAD_TIMEOUT_SECONDS,
    ) -> None:
        self._reader = reader
        self._clock = clock
        self._interval = interval
        self._reload_timeout = reload_timeout
        self._key: bytes | None = None
        self._last_read_at: datetime | None = None
        self._reload: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """뜰 때의 첫 읽기. 키가 없으면 `ConfigurationError`다."""
        self._last_read_at = self._clock()
        stored = await self._reader()
        if stored is None:
            raise ConfigurationError(SIGNING_KEY_MISSING_MESSAGE)
        self._key = stored.key

    async def current(self) -> bytes:
        """지금 쓸 키. 마지막으로 읽은 지 10초가 지났으면 다시 읽고, 읽기가 도는 동안이면 그 읽기를
        기다린다."""
        if self._key is None:
            raise RuntimeError("서명 키 부품이 아직 뜨지 않았다. start를 먼저 불러야 한다")
        if self._reload is None and self._is_due():
            self._last_read_at = self._clock()
            self._reload = asyncio.create_task(self._run_reload())
        reload = self._reload
        if reload is not None:
            # 기다리는 요청이 끊겨도 읽기는 멈추지 않는다.
            await asyncio.shield(reload)
        return self._key

    def close(self) -> None:
        if self._reload is not None:
            self._reload.cancel()

    def _is_due(self) -> bool:
        return self._last_read_at is None or self._clock() - self._last_read_at >= self._interval

    async def _read(self) -> SigningKey | None:
        # `asyncio.create_task`가 코루틴을 요구하는데 `SigningKeyReader`는 어웨이터블이면 된다.
        return await self._reader()

    async def _run_reload(self) -> None:
        read = asyncio.create_task(self._read())
        try:
            done, _ = await asyncio.wait({read}, timeout=self._reload_timeout)
            if read not in done:
                # 늦게 돌아오는 결과는 받지 않는다. 읽기의 취소는 아래 finally가 알리되 끝나기를
                # 기다리지 않는다.
                log_event(logger, "signing_key_reload_timed_out", level=logging.WARNING)
                return
            try:
                stored = read.result()
            except Exception as error:
                log_event(
                    logger, "signing_key_reload_failed", level=logging.WARNING, exception=error
                )
                return
            if stored is None:
                log_event(logger, "signing_key_reload_failed", level=logging.WARNING)
                return
            self._key = stored.key
        finally:
            if not read.done():
                read.cancel()
                read.add_done_callback(_discard_outcome)
            self._reload = None
