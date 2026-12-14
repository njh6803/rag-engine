"""다른 서비스에 닿아 보는 어댑터(`ServiceReach`, diag-bundle 명세 "닿지 못함의 갈래", "점검의
한도").

세 단계를 차례로 한다. 첫째로 호스트 이름을 주소로 풀고(실패하면 `name_not_found`), 둘째로 그 주소와
포트에 TCP로 연결하고(거부되면 `refused`), 셋째로 그 위에서 요청을 보낸다. HTTP는 GET을 보내 200이면
닿은 것이고 200이 아니면 `bad_status`다. 3xx는 따라가지 않는다. 데이터베이스는 접속해 `SELECT 1`을
돌리고 TCP 연결 뒤의 접속이나 질의가 실패하면 `rejected`다. 어느 단계든 한도가 지나면 `timeout`이고,
여기에 없는 실패는 `other`다. 갈래는 어느 단계에서 막혔는지로 정하고 예외의 글은 읽지 않는다. 같은
연결 거부가 라이브러리마다 다른 글로 났다(프로브 `unreachable-services`).

**한도는 이름 풀기까지 넣어 바깥에서 건다.** 라이브러리의 `timeout` 인자는 이름 풀기를 막지 못했다.
이름 풀기는 이벤트 루프의 기본 스레드 풀이 아니라 호출마다 새로 띄운 daemon 스레드에서 돈다. 관리
명령은 이벤트 루프를 `asyncio.Runner`로 돌리는데 그 Runner는 닫을 때 기본 스레드 풀의 일을 기다려서,
거기서 이름을 풀면 DNS가 답하지 않는 동안 명령이 끝나지 않는다. 한도가 지난 뒤 늦게 끝난 이름 풀기의
결과는 받을 쪽이 없어 버려진다. 이벤트 루프를 막는 일도 한도를 무너뜨린다. `httpx.AsyncClient`는
만들 때 인증서 묶음을 읽어 SSL 컨텍스트를 동기로 짓는데 이 기계에서 한 번에 0.3~1.1초 걸려(티켓 03의
`## Comments`), 루프가 그동안 `asyncio.timeout`도 못 돌렸다. 그래서 `http`에는
인증서를 읽지 않는 빈 컨텍스트를 넘기고 `https`의 컨텍스트는 이름 풀기처럼 따로 띄운 스레드에서
만든다.

**셋째 단계도 첫 단계에서 푼 주소로 잇는다.** 비동기 HTTP 클라이언트(httpx)는 호스트 이름을 이벤트
루프의 기본 스레드 풀에서 다시 풀고, psycopg의 비동기 접속도 이름을 이벤트 루프의 이름 풀기로 다시
푼다. 그래서 HTTP는 요청 주소의 호스트를 푼 주소로 바꾸고 `Host` 머리와 TLS 서버 이름(SNI와 인증서
검증)은 원래 이름으로 둔다. 데이터베이스는 푼 주소를 접속 인자 `hostaddr`로 넘기고 `host`는 설정의
이름 그대로 둔다(`sslmode=verify-full`이 그 이름으로 인증서를 검증한다). 주소의 질의 인자는
`host`, `hostaddr`, `port`를 바꾸지 못한다. 둘째 단계가 이어 본 곳과 다른 곳에 붙으면 안 된다.

HTTP 클라이언트는 환경 변수의 프록시를 읽지 않는다(`trust_env=False`). 프록시를 거치면 위 세 단계가
뜻을 잃는다. `https`의 인증서 묶음은 제품의 다른 httpx 호출과 같게 환경 변수 `SSL_CERT_FILE`과
`SSL_CERT_DIR`을 읽는다. 예외의 글은 돌려주지도 로그에 남기지도 않는다. 로그에는 예외의 클래스
이름만 남긴다(원칙 V). psycopg의 글에는 접속하려던 주소가 들었고, 틀린 비밀번호의 경우에는 사용자
이름도 들었다. httpx가 응답을 받으면 남기는 요청 로그 줄(경로와 질의 포함)은 점검이 보낸 요청에
한해 버린다. 설정 주소의 질의에 토큰이 있어도 로그에 실리지 않게 하려는 것이다.
"""

import asyncio
import contextlib
import logging
import socket
import ssl
import threading
from collections.abc import Awaitable, Callable, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Final

import httpx
import psycopg
from psycopg.conninfo import make_conninfo
from sqlalchemy.engine import URL, make_url

from rag_engine.adapters.log_format import log_event
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

logger = logging.getLogger(__name__)

# 호스트 이름과 포트를 받아 주소의 글(IPv4, IPv6)을 차례로 낸다. 막힐 수 있는 보통 함수다.
type Resolver = Callable[[str, int], Sequence[str]]

_DEFAULT_PORTS: Final = {"http": 80, "https": 443}
_DEFAULT_DATABASE_PORT: Final = 5432


@dataclass(frozen=True, slots=True)
class _Target:
    """닿아 볼 대상. `resolve_name`은 이름 풀기에 넘기는 이름(국제화 도메인이면 punycode)이고,
    `host`는 결과에 싣는 호스트다. 둘 다 주소를 읽지 못하면 빈 글자이고 포트는 0이다."""

    resolve_name: str
    host: str
    port: int

    def result(self, reason: UnreachableReason | None, status: int | None = None) -> ReachResult:
        return ReachResult(reason, self.host, self.port, status)


_UNREADABLE: Final = _Target("", "", 0)


def _port_or(port: int | None, default: int) -> int:
    """주소에 포트가 없을 때(`None`)만 기본값을 쓴다. 포트 0은 0 그대로 둔다."""
    return default if port is None else port


def resolve_addresses(host: str, port: int) -> Sequence[str]:
    """운영체제의 이름 풀기로 호스트의 주소를 낸다(같은 주소는 한 번만, 받은 차례대로)."""
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(str(info[4][0]) for info in found))


def request_parts(url: httpx.URL, address: str) -> tuple[httpx.URL, dict[str, str], dict[str, str]]:
    """푼 주소로 이을 요청의 주소와 머리와 확장을 낸다. 호스트만 푼 주소로 바꾸고 `Host` 머리는 원래
    이름으로 둔다. `https`면 TLS 서버 이름(SNI와 인증서 검증)도 원래 이름으로 둔다."""
    headers = {"Host": url.netloc.decode("ascii")}
    extensions = {"sni_hostname": url.raw_host.decode("ascii")} if url.scheme == "https" else {}
    # httpx는 요청마다 주소 전체를 INFO 로그 한 줄로 남기므로 주소의 사용자 이름과 비밀번호는 요청에
    # 싣지 않는다. 점검 주소는 사용자 정보를 쓰지 않는다. 경로와 질의는 요청에 필요해서 싣고, 그
    # 로그 줄은 아래 막이 점검이 보낸 요청에 한해 버린다.
    return url.copy_with(host=address, userinfo=b""), headers, extensions


# 점검이 요청을 보내는 동안에만 참이다. 같은 작업(task) 안에서 켜고 끄므로 동시에 도는 다른 호출과
# 섞이지 않는다.
_sending_probe_request: ContextVar[bool] = ContextVar("service_reach_sending_probe", default=False)


class _DropLogWhileProbing(logging.Filter):
    """점검이 요청을 보내는 동안 같은 작업에서 나온 httpx의 로그 줄을 버린다. httpx는 응답을 받으면
    요청 주소(경로와 질의 포함)를 INFO 한 줄로 남기는데, 설정 주소의 질의에 토큰을 둔 설치가 있으면
    그 값이 로그에 실린다(원칙 V). 점검 밖의 httpx 호출은 이 조건이 거짓이라 그대로 남는다."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not _sending_probe_request.get()


def _guard_request_log() -> None:
    """httpx 로거에 위 막을 한 번만 단다. 여러 번 불러도 하나만 남는다."""
    http_logger = logging.getLogger("httpx")
    if not any(isinstance(item, _DropLogWhileProbing) for item in http_logger.filters):
        http_logger.addFilter(_DropLogWhileProbing())


async def _status_of_get(
    url: httpx.URL,
    headers: dict[str, str],
    extensions: dict[str, str],
    context: ssl.SSLContext,
    limit: float,
) -> int:
    """GET을 보내 응답 머리가 오면 상태 코드를 낸다. 본문은 읽지 않는다. 요청이 오가는 동안 httpx가
    남기는 요청 로그 줄을 버린다."""
    _guard_request_log()
    marker = _sending_probe_request.set(True)
    try:
        async with (
            httpx.AsyncClient(
                follow_redirects=False, timeout=limit, trust_env=False, verify=context
            ) as client,
            client.stream("GET", url, headers=headers, extensions=extensions) as response,
        ):
            return response.status_code
    finally:
        _sending_probe_request.reset(marker)


def database_connection_arguments(url: URL, address: str) -> dict[str, str]:
    """psycopg 접속 인자. 푼 주소를 `hostaddr`로 주고 `host`는 설정의 이름 그대로 둔다. psycopg는
    `hostaddr`가 있으면 이름을 다시 풀지 않는다. 주소의 질의 인자를 먼저 넣고 `host`, `hostaddr`,
    `port`는 그 위에 덮는다."""
    arguments = {
        key: value if isinstance(value, str) else value[-1] for key, value in url.query.items()
    }
    arguments["host"] = url.host or ""
    arguments["hostaddr"] = address
    arguments["port"] = str(_port_or(url.port, _DEFAULT_DATABASE_PORT))
    if url.username is not None:
        arguments["user"] = url.username
    if url.password is not None:
        arguments["password"] = url.password
    if url.database is not None:
        arguments["dbname"] = url.database
    return arguments


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="service-reach-resolver").start()


def _post_to_loop(loop: asyncio.AbstractEventLoop, callback: Callable[[], None]) -> None:
    """스레드에서 이벤트 루프로 일을 넘긴다. 루프가 이미 닫혔으면 버린다. 늦게 돌아온 결과를 받을
    쪽이 없다."""
    with contextlib.suppress(RuntimeError):
        loop.call_soon_threadsafe(callback)


async def _call_in_thread[T](work: Callable[[], T]) -> T:
    """`work`를 새로 띄운 daemon 스레드 하나에서 돌리고 결과를 기다린다. 이벤트 루프의 기본 스레드
    풀을 쓰지 않는다. 기다리는 쪽이 취소돼도 스레드는 끝날 때까지 돌고(밖에서 끝낼 길이 없다), 그
    결과는 쓰지 않는다."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future[T] = loop.create_future()

    def set_result(value: T) -> None:
        if not future.done():
            future.set_result(value)

    def set_failure(failure: Exception) -> None:
        if not future.done():
            future.set_exception(failure)

    def run() -> None:
        try:
            value = work()
        except Exception as error:
            # 람다는 `except`가 끝난 뒤에 돌아 `error`가 지워진다. 이름을 따로 잡는다.
            failure = error
            _post_to_loop(loop, lambda: set_failure(failure))
        else:
            _post_to_loop(loop, lambda: set_result(value))

    _start_thread(run)
    return await future


async def tls_context(scheme: str) -> ssl.SSLContext:
    """요청에 쓸 SSL 컨텍스트. `https`는 인증서 묶음(환경 변수 `SSL_CERT_FILE`, `SSL_CERT_DIR`을
    읽는다)을 읽어 짓는데 시간이 걸려(0.3~1.1초), 이름 풀기처럼 따로 띄운 스레드에서 짓는다.
    `http`는 TLS를 쓰지 않으므로 인증서를 읽지 않는 빈 컨텍스트를 낸다."""
    if scheme == "https":
        return await _call_in_thread(httpx.create_ssl_context)
    return ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


async def _connect_to_any(
    addresses: Sequence[str], port: int
) -> tuple[str | None, UnreachableReason | None]:
    """주소를 차례로 TCP로 이어 보고 처음 이어진 주소를 낸다. 모두 실패하면 첫 실패의 갈래를
    낸다."""
    failure: UnreachableReason | None = None
    for address in addresses:
        try:
            _, writer = await asyncio.open_connection(address, port)
        except ConnectionRefusedError:
            failure = failure or UnreachableReason.REFUSED
        except TimeoutError:
            failure = failure or UnreachableReason.TIMEOUT
        except OSError:
            failure = failure or UnreachableReason.OTHER
        else:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
            return address, None
    return None, failure or UnreachableReason.OTHER


class SocketServiceReach:
    """`ServiceReach`의 구현. 이름을 푸는 함수는 시험이 가짜로 바꾼다."""

    def __init__(self, resolver: Resolver = resolve_addresses) -> None:
        self._resolver = resolver

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        try:
            parsed = httpx.URL(url)
        except Exception as error:  # noqa: BLE001 - 주소를 읽지 못하는 모든 경우가 `other`다
            return self._other(error, _UNREADABLE)
        port = _port_or(parsed.port, _DEFAULT_PORTS.get(parsed.scheme, 0))
        target = _Target(parsed.raw_host.decode("ascii"), parsed.host, port)
        if parsed.scheme not in _DEFAULT_PORTS or not target.host:
            return target.result(UnreachableReason.OTHER)

        async def request(address: str) -> ReachResult:
            return await self._request(parsed, address, target, limit)

        return await self._reach(target, limit, request)

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        try:
            parsed = make_url(database_url)
        except Exception as error:  # noqa: BLE001 - 주소를 읽지 못하는 모든 경우가 `other`다
            return self._other(error, _UNREADABLE)
        host = parsed.host or ""
        target = _Target(host, host, _port_or(parsed.port, _DEFAULT_DATABASE_PORT))
        if parsed.get_backend_name() != "postgresql" or not host:
            return target.result(UnreachableReason.OTHER)

        async def session(address: str) -> ReachResult:
            return await self._session(parsed, address, target)

        return await self._reach(target, limit, session)

    async def _reach(
        self, target: _Target, limit: float, finish: Callable[[str], Awaitable[ReachResult]]
    ) -> ReachResult:
        """세 단계를 `limit` 안에서 한다. 한도는 이름 풀기까지 덮는다. 이 안에서 예외의 글은 읽지
        않는다."""
        try:
            async with asyncio.timeout(limit):
                return await self._stages(target, finish)
        except TimeoutError:
            return target.result(UnreachableReason.TIMEOUT)
        except Exception as error:  # noqa: BLE001 - 위 갈래에 없는 실패는 모두 `other`다
            return self._other(error, target)

    async def _stages(
        self, target: _Target, finish: Callable[[str], Awaitable[ReachResult]]
    ) -> ReachResult:
        """이름 풀기와 TCP 연결을 하고, 이어진 주소로 셋째 단계(`finish`)를 한다."""
        try:
            addresses = await _call_in_thread(
                lambda: self._resolver(target.resolve_name, target.port)
            )
        except socket.gaierror:
            return target.result(UnreachableReason.NAME_NOT_FOUND)
        address, failure = await _connect_to_any(addresses, target.port)
        if address is None:
            return target.result(failure or UnreachableReason.OTHER)
        return await finish(address)

    async def _request(
        self, parsed: httpx.URL, address: str, target: _Target, limit: float
    ) -> ReachResult:
        url, headers, extensions = request_parts(parsed, address)
        context = await tls_context(parsed.scheme)
        try:
            status = await _status_of_get(url, headers, extensions, context, limit)
        except httpx.TimeoutException:
            return target.result(UnreachableReason.TIMEOUT)
        except httpx.HTTPError as error:
            return self._other(error, target)
        if status == 200:
            return target.result(None, status)
        return target.result(UnreachableReason.BAD_STATUS, status)

    async def _session(self, parsed: URL, address: str, target: _Target) -> ReachResult:
        conninfo = make_conninfo(**database_connection_arguments(parsed, address))
        try:
            async with await psycopg.AsyncConnection.connect(conninfo) as connection:
                await connection.execute("SELECT 1")
        except psycopg.Error:
            # 글에 접속하려던 주소와 사용자 이름이 들어, 읽지도 싣지도 않는다.
            return target.result(UnreachableReason.REJECTED)
        return target.result(None)

    def _other(self, error: Exception, target: _Target) -> ReachResult:
        log_event(
            logger,
            "service_reach_failed",
            level=logging.WARNING,
            error_type=type(error).__name__,
        )
        return target.result(UnreachableReason.OTHER)
