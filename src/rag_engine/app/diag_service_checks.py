"""진단 묶음의 임베딩 서버와 리랭커 점검(diag-bundle 명세 "점검과 결과 코드", "원인 문장").

닿아 볼 주소는 데이터베이스에서 읽는다. 임베딩 서버는 지식베이스와 살아 있는 색인 버전(현재 버전과
만드는 중인 버전)에 적힌 주소들이다. 검색이 색인 버전에 적힌 주소를 쓰기 때문이다. 리랭커는
지식베이스에 적힌 리랭커 주소들이다. 같은 주소는 한 번만 본다. 주소마다 `<주소>/health`에 GET을 보내
200이면 정상이고, 하나라도 정상이 아니면 그 점검은 문제다.

주소를 데이터베이스에서 읽지 못하면 설정의 주소(`RAG_DEFAULT_EMBEDDING_URL`,
`RAG_DEFAULT_RERANKER_URL`)로 물러나 점검한다. 읽지 못하는 경우는 데이터베이스 연결이나
마이그레이션이 정상이 아닐 때(`block`)와, 주소를 읽는 일이 읽기 하나의 한도 안에 끝나지 않았을
때다. 다른 점검과 달리 이때 `timed_out`으로 끝내지 않는다. 설정에도 임베딩 주소가 없으면
`not_configured`이고, 리랭커는 쓰지 않는 것(`unused`)이다. 데이터베이스를 읽었는데 지식베이스가
하나도 없을 때의 임베딩 서버도 설정의 주소로 점검한다. 닿아 볼 곳이 없는 점검으로 두지 않으려는
것이다.

묶음과 문장에는 주소의 호스트와 포트만 싣는다. 사용자 이름, 비밀번호, 경로, 질의 인자는 싣지
않는다(원칙 V). 모델 폴더는 서버 컨테이너에서 보이지 않으므로 점검은 "닿지 못했다"까지만 알고, 원인
문장이 모델 폴더를 첫 후보로 든다.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from rag_engine.app.diag_database_read import DatabaseReadTimedOutError, read_within_limit
from rag_engine.domain.diag_checks import (
    CheckName,
    CheckResult,
    ResultCode,
    cause_sentence,
    reportable_host,
    status_of,
)
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.ports import ServiceAddressReader, ServiceReach
from rag_engine.domain.service_reach import ReachResult


class AddressFrom(StrEnum):
    """닿아 본 주소를 어디서 읽었는지. 묶음의 `address_from` 값이다."""

    KNOWLEDGE_BASE = "knowledge_base"
    SETTINGS = "settings"


type CollectAddresses = Callable[[ServiceAddressReader], Awaitable[list[str]]]


class _WhenNoAddress(StrEnum):
    """닿아 볼 주소가 없을 때 점검이 하는 일."""

    # 지식베이스를 읽었는데 주소가 하나도 없으면 설정의 주소로 물러나고, 설정에도 없으면
    # `not_configured`다(임베딩 서버).
    USE_SETTINGS = "use_settings"
    # 지식베이스를 읽었는데 주소가 하나도 없으면 쓰는 지식베이스가 없는 것이라 `unused`다(리랭커).
    # 지식베이스를 읽지 못했을 때만 설정의 주소로 물러난다.
    UNUSED = "unused"


@dataclass(frozen=True, slots=True)
class _Service:
    """점검 하나의 몫. 어느 주소를 모으고 어떤 코드로 적는지."""

    name: CheckName
    unreachable: ResultCode
    collect: CollectAddresses
    when_no_address: _WhenNoAddress


async def _embedding_addresses(reader: ServiceAddressReader) -> list[str]:
    return await reader.read_embedding_addresses()


async def _reranker_addresses(reader: ServiceAddressReader) -> list[str]:
    return await reader.read_reranker_addresses()


_EMBEDDING = _Service(
    CheckName.EMBEDDING,
    ResultCode.EMBEDDING_UNREACHABLE,
    _embedding_addresses,
    _WhenNoAddress.USE_SETTINGS,
)
_RERANKER = _Service(
    CheckName.RERANKER,
    ResultCode.RERANKER_UNREACHABLE,
    _reranker_addresses,
    _WhenNoAddress.UNUSED,
)


async def check_embedding(
    *,
    block: ResultCode | None,
    addresses: ServiceAddressReader,
    reach: ServiceReach,
    default_url: str | None,
    check_limit: float,
    read_limit: float,
) -> CheckResult:
    """임베딩 서버 점검. `block`은 제품의 표를 읽어도 되는지의 판정(`table_read_block`)이고
    `default_url`은 설정의 임베딩 주소다."""
    return await _check(_EMBEDDING, block, addresses, reach, default_url, check_limit, read_limit)


async def check_reranker(
    *,
    block: ResultCode | None,
    addresses: ServiceAddressReader,
    reach: ServiceReach,
    default_url: str | None,
    check_limit: float,
    read_limit: float,
) -> CheckResult:
    """리랭커 점검. 인자는 `check_embedding`과 같고 `default_url`은 설정의 리랭커 주소다."""
    return await _check(_RERANKER, block, addresses, reach, default_url, check_limit, read_limit)


async def _check(
    service: _Service,
    block: ResultCode | None,
    addresses: ServiceAddressReader,
    reach: ServiceReach,
    default_url: str | None,
    check_limit: float,
    read_limit: float,
) -> CheckResult:
    from_database = None if block is not None else await _read(service, addresses, read_limit)
    if from_database is not None and (
        from_database or service.when_no_address is _WhenNoAddress.UNUSED
    ):
        urls, address_from = from_database, AddressFrom.KNOWLEDGE_BASE
    else:
        urls = [] if default_url is None else [default_url]
        address_from = AddressFrom.SETTINGS
    distinct = _distinct(urls)
    if not distinct:
        return _nothing_to_reach(service)
    results = await asyncio.gather(
        *(reach.reach_http(f"{url}/health", limit=check_limit) for url in distinct)
    )
    seen = [
        _Seen.of(url, address_from, result) for url, result in zip(distinct, results, strict=True)
    ]
    return _judge(service, seen)


async def _read(
    service: _Service, addresses: ServiceAddressReader, read_limit: float
) -> list[str] | None:
    """데이터베이스에 적힌 주소들(빈 글자를 뺀 것). 한도 안에 읽지 못하면 `None`이다."""
    try:
        return _distinct(await read_within_limit(lambda: service.collect(addresses), read_limit))
    except DatabaseReadTimedOutError:
        return None


def _distinct(urls: Sequence[str]) -> list[str]:
    """같은 주소는 한 번만 둔다. 끝의 `/`만 다른 주소는 같은 주소로 본다. 받은 차례를 지킨다. 빈
    글자(설정에 `""`가 적힌 경우)는 주소가 아니라서 뺀다."""
    trimmed = (url.strip().rstrip("/") for url in urls)
    return list(dict.fromkeys(url for url in trimmed if url))


def _nothing_to_reach(service: _Service) -> CheckResult:
    """닿아 볼 주소가 없는 점검의 결과. 임베딩 서버는 확인 못 함, 리랭커는 쓰지 않음이다."""
    unused = service.when_no_address is _WhenNoAddress.UNUSED
    code = ResultCode.UNUSED if unused else ResultCode.NOT_CONFIGURED
    return CheckResult(
        name=service.name,
        status=status_of(code),
        code=code,
        message=cause_sentence(code, check=service.name),
        details={},
    )


@dataclass(frozen=True, slots=True)
class _Seen:
    """닿아 본 주소 하나. `host`와 `port`는 묶음과 문장에 실어도 되는 값이다. 호스트를 싣지 못하는
    주소는 빈 글자와 0이다(비밀번호의 일부가 호스트와 포트로 읽혔을 수 있다)."""

    address_from: AddressFrom
    result: ReachResult
    host: str
    port: int

    @classmethod
    def of(cls, url: str, address_from: AddressFrom, result: ReachResult) -> "_Seen":
        host = reportable_host(result.host, url=url)
        return cls(address_from, result, host, result.port if host else 0)

    def document(self) -> dict[str, JsonValue]:
        reason = self.result.reason
        return {
            "host": self.host,
            "port": self.port,
            "stage": None if reason is None else reason.value,
            "http_status": self.result.status,
            "address_from": self.address_from.value,
        }


def _judge(service: _Service, seen: Sequence[_Seen]) -> CheckResult:
    """주소마다의 결과를 점검 하나의 결과로 묶는다. 하나라도 닿지 못했으면 문제이고 문장은 닿지
    못한 첫 주소의 갈래로 짓는다."""
    details: dict[str, JsonValue] = {"addresses": [item.document() for item in seen]}
    problems = [item for item in seen if item.result.reason is not None]
    if not problems:
        code = ResultCode.OK
        message = cause_sentence(code)
    else:
        code = service.unreachable
        message = cause_sentence(
            code,
            reason=problems[0].result.reason,
            addresses=[(item.host, item.port) for item in problems],
            http_status=problems[0].result.status,
        )
    return CheckResult(
        name=service.name, status=status_of(code), code=code, message=message, details=details
    )
