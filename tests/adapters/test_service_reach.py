"""다른 서비스에 닿아 보는 어댑터의 HTTP 쪽(diag-bundle 티켓 03, 명세 "닿지 못함의 갈래", "점검의
한도", "어댑터 시험").

시험은 로컬 소켓으로 본다. 이름을 찾지 못한 경우와 이름 풀기가 오래 걸리는 경우는 이름을 푸는
함수를 가짜로 바꿔 본다. 시험이 바깥 DNS에 묻지 않게 하려는 것이다. 한도는 작은 값을 인자로 넣어
실제로 5초를 기다리지 않는다.
"""

import asyncio
import logging
import threading
import time
from collections.abc import Iterator, Sequence

import httpx
import pytest
from tests.support.local_services import (
    BlockedResolver,
    answering,
    free_port,
    name_not_found,
    resolving_to,
    serve,
    silent,
    temporary_failure,
)

from rag_engine.adapters.service_reach import SocketServiceReach, request_parts
from rag_engine.domain.service_reach import ReachResult, UnreachableReason

SMALL_LIMIT = 0.4
# 한도에 조금 더한 시간의 상한이다. 다른 시험과 겹쳐 느려져도 닿는 넉넉한 값이다.
GENEROUS_RETURN = 3.0


@pytest.fixture
def blocked_resolver() -> Iterator[BlockedResolver]:
    resolver = BlockedResolver()
    try:
        yield resolver
    finally:
        # 시험이 어디서 실패해도 막힌 스레드를 풀어 준다.
        resolver.release.set()


async def test_200이면_닿은_것이고_갈래가_없다() -> None:
    async with serve(answering("200 OK")) as (port, seen):
        result = await SocketServiceReach().reach_http(f"http://127.0.0.1:{port}/health")

    assert result == ReachResult(reason=None, host="127.0.0.1", port=port, status=200)
    assert len(seen.requests) == 1
    assert seen.requests[0].startswith(b"GET /health HTTP/1.1")


async def test_듣지_않는_포트는_연결_거부다() -> None:
    port = free_port()

    result = await SocketServiceReach().reach_http(f"http://127.0.0.1:{port}/health")

    assert result == ReachResult(reason=UnreachableReason.REFUSED, host="127.0.0.1", port=port)


@pytest.mark.parametrize("status", [404, 500, 503])
async def test_200이_아닌_답은_bad_status이고_상태_코드를_싣는다(status: int) -> None:
    async with serve(answering(f"{status} Whatever")) as (port, _):
        result = await SocketServiceReach().reach_http(f"http://127.0.0.1:{port}/health")

    assert result == ReachResult(
        reason=UnreachableReason.BAD_STATUS, host="127.0.0.1", port=port, status=status
    )


async def test_다른_주소로_넘기는_답은_따라가지_않고_bad_status다() -> None:
    async with serve(answering("302 Found", "Location: /elsewhere\r\n")) as (port, seen):
        result = await SocketServiceReach().reach_http(f"http://127.0.0.1:{port}/login")

    assert result.reason is UnreachableReason.BAD_STATUS
    assert result.status == 302
    assert len(seen.requests) == 1


async def test_연결은_받고_답하지_않으면_한도에서_timeout이고_소켓을_닫는다() -> None:
    async with serve(silent) as (port, seen):
        started = time.monotonic()
        result = await SocketServiceReach().reach_http(
            f"http://127.0.0.1:{port}/health", limit=SMALL_LIMIT
        )
        elapsed = time.monotonic() - started
        await asyncio.wait_for(seen.closed.wait(), timeout=GENEROUS_RETURN)

    assert result.reason is UnreachableReason.TIMEOUT
    assert SMALL_LIMIT <= elapsed < GENEROUS_RETURN


async def test_이름을_찾지_못하면_name_not_found다() -> None:
    reach = SocketServiceReach(resolver=name_not_found)

    result = await reach.reach_http("http://embedding.reach.test:80/health")

    assert result == ReachResult(
        reason=UnreachableReason.NAME_NOT_FOUND, host="embedding.reach.test", port=80
    )


async def test_이름_풀기_실패의_번호가_달라도_같은_갈래다() -> None:
    results = [
        await SocketServiceReach(resolver=resolver).reach_http("http://embedding.reach.test/x")
        for resolver in (name_not_found, temporary_failure)
    ]

    assert [result.reason for result in results] == [UnreachableReason.NAME_NOT_FOUND] * 2


async def test_이름을_푼_주소로_잇고_요청_머리의_Host는_원래_이름으로_둔다() -> None:
    async with serve(answering("200 OK")) as (port, seen):
        reach = SocketServiceReach(resolver=resolving_to("127.0.0.1"))
        result = await reach.reach_http(f"http://embedding.reach.test:{port}/health?x=1")

    assert result.reason is None
    assert result.host == "embedding.reach.test"
    head = seen.requests[0].decode("ascii")
    assert head.startswith("GET /health?x=1 HTTP/1.1")
    assert f"host: embedding.reach.test:{port}" in head.lower()


async def test_기본_포트는_스킴에서_읽고_Host에_포트를_붙이지_않는다() -> None:
    async with serve(answering("200 OK")) as (port, _):
        reach = SocketServiceReach(resolver=name_not_found)
        http = await reach.reach_http("http://embedding.reach.test/health")
        https = await reach.reach_http("https://embedding.reach.test/health")

    assert (http.port, https.port) == (80, 443)
    assert port not in (80, 443)


async def test_이름_풀기가_한도보다_오래_걸리면_바깥에서_건_한도가_끊는다(
    blocked_resolver: BlockedResolver,
) -> None:
    reach = SocketServiceReach(resolver=blocked_resolver)
    started = time.monotonic()

    result = await reach.reach_http("http://embedding.reach.test:80/health", limit=SMALL_LIMIT)
    elapsed = time.monotonic() - started
    blocked_resolver.release.set()

    assert result == ReachResult(
        reason=UnreachableReason.TIMEOUT, host="embedding.reach.test", port=80
    )
    assert SMALL_LIMIT <= elapsed < GENEROUS_RETURN


def test_이름_풀기가_끝나지_않아도_이벤트_루프_돌리기는_한도에_조금_더한_시간_안에_돌아온다(
    blocked_resolver: BlockedResolver,
) -> None:
    """관리 명령은 이벤트 루프를 `asyncio.Runner`로 돌리고, 그 Runner는 닫을 때 기본 스레드 풀의
    일을 기다린다. 이름 풀기가 거기서 돌면 DNS가 답하지 않는 동안 닫히지 않는다."""
    reach = SocketServiceReach(resolver=blocked_resolver)
    started = time.monotonic()

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        result = runner.run(
            reach.reach_http("http://embedding.reach.test:80/health", limit=SMALL_LIMIT)
        )
    elapsed = time.monotonic() - started
    started_resolving = blocked_resolver.started.is_set()
    blocked_resolver.release.set()

    assert started_resolving
    assert result.reason is UnreachableReason.TIMEOUT
    assert elapsed < GENEROUS_RETURN


async def test_한도가_지난_뒤_늦게_끝난_이름_풀기의_결과는_쓰지_않는다(
    blocked_resolver: BlockedResolver,
) -> None:
    problems: list[dict[str, object]] = []
    asyncio.get_running_loop().set_exception_handler(
        lambda _loop, context: problems.append(context)
    )
    async with serve(answering("200 OK")) as (port, seen):
        reach = SocketServiceReach(resolver=blocked_resolver)
        result = await reach.reach_http(
            f"http://embedding.reach.test:{port}/health", limit=SMALL_LIMIT
        )
        blocked_resolver.release.set()
        await asyncio.to_thread(blocked_resolver.finished.wait, GENEROUS_RETURN)
        await asyncio.sleep(0.2)

    assert result.reason is UnreachableReason.TIMEOUT
    assert seen.requests == []
    assert problems == []


async def test_이름_풀기는_따로_띄운_daemon_스레드에서_돈다() -> None:
    threads: list[threading.Thread] = []

    def resolve(host: str, port: int) -> Sequence[str]:
        threads.append(threading.current_thread())
        return ("127.0.0.1",)

    async with serve(answering("200 OK")) as (port, _):
        await SocketServiceReach(resolver=resolve).reach_http(
            f"http://embedding.reach.test:{port}/health"
        )

    assert len(threads) == 1
    assert threads[0].daemon
    assert not threads[0].name.startswith("asyncio_")


def _logged(caplog: pytest.LogCaptureFixture) -> str:
    return "\n".join(
        f"{record.getMessage()} {vars(record)} {record.exc_text}" for record in caplog.records
    )


@pytest.mark.parametrize("error", [RuntimeError, OSError])
async def test_그_밖의_실패는_other이고_예외의_글은_돌려주지도_로그에_남기지도_않는다(
    error: type[Exception], caplog: pytest.LogCaptureFixture
) -> None:
    marker = "SECRET-MARKER-7f3a"

    def explode(host: str, port: int) -> Sequence[str]:
        raise error(marker)

    caplog.set_level(logging.DEBUG)

    result = await SocketServiceReach(resolver=explode).reach_http("http://embedding.reach.test/x")

    assert result == ReachResult(
        reason=UnreachableReason.OTHER, host="embedding.reach.test", port=80
    )
    assert marker not in repr(result)
    assert marker not in _logged(caplog)


async def test_결과에_주소의_사용자_이름과_비밀번호와_경로와_질의_인자가_없다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    async with serve(answering("503 Service Unavailable")) as (port, seen):
        result = await SocketServiceReach().reach_http(
            f"http://svc-user-1:svc-pass-1@127.0.0.1:{port}/secret-path-1?token-1=value-1"
        )

    assert result.host == "127.0.0.1"
    for leaked in ("svc-user-1", "svc-pass-1", "secret-path-1", "token-1", "value-1"):
        assert leaked not in repr(result)
    # 로그에는 httpx가 요청 줄을 남기므로 경로와 질의는 있을 수 있고, 사용자 이름과 비밀번호는 없다.
    for leaked in ("svc-user-1", "svc-pass-1"):
        assert leaked not in _logged(caplog)
    assert b"authorization" not in seen.requests[0].lower()


@pytest.mark.parametrize("url", ["", "not a url", "ftp://embedding.reach.test/x", "http:///x"])
async def test_요청을_보낼_수_없는_주소는_other다(url: str) -> None:
    result = await SocketServiceReach(resolver=name_not_found).reach_http(url)

    assert result.reason is UnreachableReason.OTHER
    assert result.status is None


def test_https_주소는_TLS_서버_이름과_Host를_원래_이름으로_두고_푼_주소로_잇는다() -> None:
    url, headers, extensions = request_parts(
        httpx.URL("https://admin.reach.test:8443/login"), "10.0.0.7"
    )

    assert str(url) == "https://10.0.0.7:8443/login"
    assert headers == {"Host": "admin.reach.test:8443"}
    assert extensions == {"sni_hostname": "admin.reach.test"}


def test_http_주소는_TLS_서버_이름을_주지_않는다() -> None:
    url, headers, extensions = request_parts(httpx.URL("http://admin.reach.test/login"), "10.0.0.7")

    assert str(url) == "http://10.0.0.7/login"
    assert headers == {"Host": "admin.reach.test"}
    assert extensions == {}


def test_IPv6_주소는_대괄호로_감싸_잇는다() -> None:
    url, _, _ = request_parts(httpx.URL("http://admin.reach.test:3000/login"), "::1")

    assert str(url) == "http://[::1]:3000/login"
