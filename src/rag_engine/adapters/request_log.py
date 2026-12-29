"""httpx가 요청마다 남기는 로그 줄을 정한 요청에 한해 버린다.

httpx는 응답을 받으면 요청 주소(경로와 질의 포함)를 INFO 로그 한 줄로 남긴다. 주소의 질의에 토큰을
둔 설치가 있거나, 남길 까닭이 없는 요청(검색 사본의 저장소로 가는 것)이 있다. 이 블록 안에서 보낸
요청의 줄만 버리고, 다른 httpx 호출의 줄은 그대로 남는다. 켜고 끄는 것은 작업(task)마다라, 동시에
도는 다른 호출과 섞이지 않는다.
"""

import logging
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

_quiet: ContextVar[bool] = ContextVar("httpx_request_log_quiet", default=False)


class _DropWhileQuiet(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not _quiet.get()


def _guard() -> None:
    """httpx 로거에 위 막을 한 번만 단다. 여러 번 불러도 하나만 남는다."""
    http_logger = logging.getLogger("httpx")
    if not any(isinstance(item, _DropWhileQuiet) for item in http_logger.filters):
        http_logger.addFilter(_DropWhileQuiet())


@contextmanager
def without_request_log() -> Generator[None]:
    """이 블록에서 보내는 요청의 httpx 로그 줄을 버린다."""
    _guard()
    marker = _quiet.set(True)
    try:
        yield
    finally:
        _quiet.reset(marker)
