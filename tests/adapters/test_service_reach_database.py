"""다른 서비스에 닿아 보는 어댑터의 데이터베이스 쪽(diag-bundle 티켓 03, 명세 "닿지 못함의 갈래",
"점검의 한도", "어댑터 시험").

테스트 PostgreSQL에 붙는다. 틀린 비밀번호는 `rejected`, 맞는 주소는 정상이다. 셋째 단계의 접속이
첫 단계에서 푼 주소(`hostaddr`)로 붙는지도 본다. psycopg의 비동기 접속은 호스트 이름을 이벤트 루프의
이름 풀기로 다시 풀기 때문이다.
"""

import asyncio
import logging
import socket
from collections.abc import Sequence

import pytest
from sqlalchemy.engine import make_url
from tests.support.local_services import (
    accept_only,
    free_port,
    name_not_found,
    resolving_to,
    serve,
)

from rag_engine.adapters.service_reach import SocketServiceReach, database_connection_arguments
from rag_engine.domain.service_reach import ReachResult, UnreachableReason


def _with(
    database_url: str,
    *,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    database: str | None = None,
) -> str:
    """주소에서 값을 준 칸만 바꾼 주소."""
    url = make_url(database_url)
    url = url.set(host=host) if host is not None else url
    url = url.set(port=port) if port is not None else url
    url = url.set(username=username) if username is not None else url
    url = url.set(password=password) if password is not None else url
    url = url.set(database=database) if database is not None else url
    return url.render_as_string(hide_password=False)


def _address(database_url: str) -> tuple[str, int]:
    url = make_url(database_url)
    assert url.host is not None
    # 포트를 적지 않은 시험 주소는 기본 포트다. 적은 포트는 0이어도 그대로 둔다.
    return url.host, 5432 if url.port is None else url.port


SMALL_LIMIT = 0.4
GENEROUS_RETURN = 3.0


async def test_맞는_주소로_붙어_SELECT_1이_돌면_닿은_것이다(database_url: str) -> None:
    host, port = _address(database_url)

    result = await SocketServiceReach().reach_database(database_url)

    assert result == ReachResult(reason=None, host=host, port=port)


async def test_틀린_비밀번호는_rejected다(database_url: str) -> None:
    host, port = _address(database_url)

    result = await SocketServiceReach().reach_database(_with(database_url, password="틀린-값-1"))

    assert result == ReachResult(reason=UnreachableReason.REJECTED, host=host, port=port)


async def test_없는_데이터베이스_이름도_rejected다(database_url: str) -> None:
    result = await SocketServiceReach().reach_database(_with(database_url, database="없는_이름_1"))

    assert result.reason is UnreachableReason.REJECTED


async def test_듣지_않는_포트는_refused다(database_url: str) -> None:
    port = free_port()

    result = await SocketServiceReach().reach_database(_with(database_url, port=port))

    assert result.reason is UnreachableReason.REFUSED
    assert result.port == port


async def test_연결은_받고_답하지_않는_서버는_한도에서_timeout이다(database_url: str) -> None:
    async with serve(accept_only) as (port, seen):
        result = await SocketServiceReach().reach_database(
            _with(database_url, host="127.0.0.1", port=port), limit=SMALL_LIMIT
        )

    assert result.reason is UnreachableReason.TIMEOUT
    await asyncio.wait_for(seen.closed.wait(), timeout=GENEROUS_RETURN)


async def test_이름을_찾지_못하면_name_not_found이고_호스트와_포트를_싣는다(
    database_url: str,
) -> None:
    reach = SocketServiceReach(resolver=name_not_found)

    result = await reach.reach_database(_with(database_url, host="db.reach.test", port=5432))

    assert result == ReachResult(
        reason=UnreachableReason.NAME_NOT_FOUND, host="db.reach.test", port=5432
    )


async def test_첫_단계에서_푼_주소로_접속한다(database_url: str) -> None:
    """이름 `db.reach.test`는 어디서도 풀리지 않는다. 접속이 되려면 가짜가 푼 주소로 붙어야 한다.
    가짜가 푼 주소는 시험 데이터베이스의 실제 주소다(시험 주소가 루프백이 아니어도 같은 서버에
    붙는다)."""
    host, port = _address(database_url)
    reach = SocketServiceReach(resolver=resolving_to(socket.gethostbyname(host)))

    result = await reach.reach_database(_with(database_url, host="db.reach.test"))

    assert result == ReachResult(reason=None, host="db.reach.test", port=port)


async def test_주소에_적은_포트_0은_기본_포트로_바꾸지_않고_그대로_쓴다() -> None:
    asked: list[int] = []

    def resolve(host: str, port: int) -> Sequence[str]:
        asked.append(port)
        raise socket.gaierror(-2, "Name or service not known")

    result = await SocketServiceReach(resolver=resolve).reach_database(
        "postgresql://app:pw@db.reach.test:0/rag"
    )

    assert asked == [0]
    assert result.port == 0
    assert (
        database_connection_arguments(
            make_url("postgresql://app:pw@db.reach.test:0/rag"), "10.0.0.5"
        )["port"]
        == "0"
    )


def test_접속_인자는_푼_주소를_hostaddr로_주고_host는_설정의_이름_그대로_둔다() -> None:
    arguments = database_connection_arguments(
        make_url("postgresql://app:pw@db.reach.test:5433/rag?sslmode=verify-full"), "10.0.0.5"
    )

    assert arguments == {
        "host": "db.reach.test",
        "hostaddr": "10.0.0.5",
        "port": "5433",
        "user": "app",
        "password": "pw",
        "dbname": "rag",
        "sslmode": "verify-full",
    }


def test_주소의_질의_인자는_푼_주소와_이름과_포트를_바꾸지_못한다() -> None:
    arguments = database_connection_arguments(
        make_url(
            "postgresql://app:pw@db.reach.test:5433/rag"
            "?hostaddr=6.6.6.6&host=evil&host=evil2&port=1&connect_timeout=3"
        ),
        "10.0.0.5",
    )

    assert arguments["host"] == "db.reach.test"
    assert arguments["hostaddr"] == "10.0.0.5"
    assert arguments["port"] == "5433"
    assert arguments["connect_timeout"] == "3"


async def test_사용자_이름과_비밀번호와_psycopg의_글은_돌려주지도_로그에_남기지도_않는다(
    database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    leaked = ("표지-사용자-9", "표지-비밀번호-9", "표지-데이터베이스-9")

    result = await SocketServiceReach().reach_database(
        _with(database_url, username=leaked[0], password=leaked[1], database=leaked[2])
    )

    logged = "\n".join(
        f"{record.getMessage()} {vars(record)} {record.exc_text}" for record in caplog.records
    )
    assert result.reason is UnreachableReason.REJECTED
    for marker in leaked:
        assert marker not in repr(result)
        assert marker not in logged


@pytest.mark.parametrize("url", ["", "mysql://u:p@db.reach.test/x", "postgresql:///x"])
async def test_읽을_수_없는_주소는_other다(url: str) -> None:
    asked: list[str] = []

    def resolve(host: str, port: int) -> Sequence[str]:
        asked.append(host)
        return ("127.0.0.1",)

    result = await SocketServiceReach(resolver=resolve).reach_database(url)

    assert result.reason is UnreachableReason.OTHER
    assert asked == []
