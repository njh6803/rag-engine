"""진단 묶음의 임베딩 서버와 리랭커 점검(diag-bundle 티켓 08, 명세 "점검과 결과 코드", "원인 문장",
"점검의 한도", "단위 시험").

닿아 보는 포트와 주소를 읽는 포트에 가짜를 끼우고 작은 한도를 인자로 넣는다. 주소를 읽는 일이
한도를 넘기는 경우는 끝나지 않는 가짜로 만든다. 주소를 지식베이스와 살아 있는 색인 버전에서 모으는
일은 어댑터 시험(`tests/adapters/test_postgres_service_addresses.py`)이 본다.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

import pytest

from rag_engine.app.diag_service_checks import check_embedding, check_reranker
from rag_engine.domain.diag_checks import CheckName, CheckResult, CheckStatus, ResultCode
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

MARKER = "표지-ZXQ-비밀"
EMBEDDING_FOLDER_HINT = (
    "모델 폴더 models/embedding/이 비어 임베딩 서버가 다시 뜨기를 되풀이하는지 먼저 보세요."
)

type Outcome = Callable[[str], Awaitable[ReachResult]]


def _result_for(
    url: str, reason: UnreachableReason | None = None, status: int | None = 200
) -> ReachResult:
    parts = urlsplit(url)
    return ReachResult(
        reason=reason,
        host=parts.hostname or "",
        port=parts.port or 80,
        status=status if reason in (None, UnreachableReason.BAD_STATUS) else None,
    )


class FakeReach:
    """닿아 보는 포트의 가짜. 요청 주소와 한도를 적어 두고, 주소마다 정해 둔 결과를 낸다. 정해 두지
    않은 주소는 200으로 닿는다."""

    def __init__(self, outcomes: dict[str, ReachResult] | None = None) -> None:
        self.calls: list[tuple[str, float]] = []
        self._outcomes = outcomes or {}

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        self.calls.append((url, limit))
        return self._outcomes.get(url) or _result_for(url)

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        raise AssertionError("이 점검은 데이터베이스에 닿아 보지 않는다")


class FakeAddresses:
    """주소를 읽는 포트의 가짜. 읽은 횟수와 취소된 횟수를 세고, 정해 둔 동작을 한다."""

    def __init__(
        self,
        embedding: list[str] | None = None,
        reranker: list[str] | None = None,
        *,
        hang: bool = False,
        error: Exception | None = None,
    ) -> None:
        self.reads = 0
        self.cancelled = 0
        self._embedding = embedding or []
        self._reranker = reranker or []
        self._hang = hang
        self._error = error

    async def _read(self, addresses: list[str]) -> list[str]:
        self.reads += 1
        try:
            if self._hang:
                await asyncio.Event().wait()
            if self._error is not None:
                raise self._error
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        return list(addresses)

    async def read_embedding_addresses(self) -> list[str]:
        return await self._read(self._embedding)

    async def read_reranker_addresses(self) -> list[str]:
        return await self._read(self._reranker)


async def _embedding(
    addresses: FakeAddresses,
    reach: FakeReach | None = None,
    *,
    block: ResultCode | None = None,
    default_url: str | None = None,
    check_limit: float = REACH_LIMIT_SECONDS,
    read_limit: float = 5.0,
) -> CheckResult:
    return await check_embedding(
        block=block,
        addresses=addresses,
        reach=reach or FakeReach(),
        default_url=default_url,
        check_limit=check_limit,
        read_limit=read_limit,
    )


async def _reranker(
    addresses: FakeAddresses,
    reach: FakeReach | None = None,
    *,
    block: ResultCode | None = None,
    default_url: str | None = None,
    check_limit: float = REACH_LIMIT_SECONDS,
    read_limit: float = 5.0,
) -> CheckResult:
    return await check_reranker(
        block=block,
        addresses=addresses,
        reach=reach or FakeReach(),
        default_url=default_url,
        check_limit=check_limit,
        read_limit=read_limit,
    )


def _origins(result: CheckResult) -> list[JsonValue]:
    """점검이 닿아 본 주소마다 어디서 읽은 것인지(`address_from`)."""
    items = result.details["addresses"]
    assert isinstance(items, list)
    return [item["address_from"] for item in items if isinstance(item, dict)]


def _entry(
    host: str,
    port: int,
    *,
    stage: str | None = None,
    http_status: int | None = 200,
    address_from: str = "knowledge_base",
) -> dict[str, JsonValue]:
    return {
        "host": host,
        "port": port,
        "stage": stage,
        "http_status": http_status,
        "address_from": address_from,
    }


# ---------------------------------------------------------------- 주소를 모으고 닿아 본다


async def test_주소마다_건강_확인에_정해_둔_한도로_닿아_보고_같은_주소는_한_번만_본다() -> None:
    reach = FakeReach()
    addresses = FakeAddresses(
        embedding=["http://a:80", "http://b:81", "http://a:80", "http://b:81/"]
    )

    await _embedding(addresses, reach, check_limit=1.5)

    assert reach.calls == [("http://a:80/health", 1.5), ("http://b:81/health", 1.5)]


async def test_읽은_주소를_모두_닿아_보고_정상이면_주소마다_사실을_싣는다() -> None:
    result = await _embedding(FakeAddresses(embedding=["http://a:80", "http://b:81"]))

    assert result.name is CheckName.EMBEDDING
    assert result.status is CheckStatus.OK
    assert result.code is ResultCode.OK
    assert result.message == "정상입니다."
    assert result.details == {"addresses": [_entry("a", 80), _entry("b", 81)]}


async def test_주소의_끝에_빗금이_있어도_건강_확인_주소는_빗금이_겹치지_않는다() -> None:
    reach = FakeReach()

    await _embedding(FakeAddresses(), reach, default_url="http://tei:80/", block=ResultCode.OK)

    assert [url for url, _ in reach.calls] == ["http://tei:80/health"]


async def test_주소_하나라도_정상이_아니면_그_점검은_문제이고_정상인_주소도_사실에_든다() -> None:
    outcomes = {"http://b:81/health": _result_for("http://b:81", UnreachableReason.REFUSED)}

    result = await _embedding(
        FakeAddresses(embedding=["http://a:80", "http://b:81"]), FakeReach(outcomes)
    )

    assert result.status is CheckStatus.PROBLEM
    assert result.code is ResultCode.EMBEDDING_UNREACHABLE
    assert result.message == (
        f"임베딩 서버(b:81)에 닿지 못했습니다(연결 거부). {EMBEDDING_FOLDER_HINT}"
    )
    assert result.details == {
        "addresses": [_entry("a", 80), _entry("b", 81, stage="refused", http_status=None)]
    }


async def test_문제가_있는_주소가_여럿이면_첫_주소_하나를_들고_외_N곳을_붙인다() -> None:
    outcomes = {
        f"http://{name}:80/health": _result_for(f"http://{name}:80", UnreachableReason.REFUSED)
        for name in ("a", "c", "d")
    }

    result = await _embedding(
        FakeAddresses(embedding=["http://a:80", "http://b:80", "http://c:80", "http://d:80"]),
        FakeReach(outcomes),
    )

    prefix = "임베딩 서버(a:80 외 2곳)에 닿지 못했습니다(연결 거부)."
    assert result.message.startswith(prefix), f"문장: {result.message}"


async def test_정상인_주소는_문장에_들지_않는다() -> None:
    outcomes = {"http://b:80/health": _result_for("http://b:80", UnreachableReason.REFUSED)}

    result = await _embedding(
        FakeAddresses(embedding=["http://a:80", "http://b:80"]), FakeReach(outcomes)
    )

    assert result.message.startswith("임베딩 서버(b:80)에 닿지 못했습니다")
    assert "외" not in result.message.split("닿지")[0]


@pytest.mark.parametrize(
    ("reason", "status", "sentence_start"),
    [
        (UnreachableReason.NAME_NOT_FOUND, None, "임베딩 서버(a:80)에 닿지 못했습니다(이름을 찾지"),
        (UnreachableReason.REFUSED, None, "임베딩 서버(a:80)에 닿지 못했습니다(연결 거부)."),
        (UnreachableReason.TIMEOUT, None, "임베딩 서버(a:80)가 5초 안에 답하지 않았습니다"),
        (UnreachableReason.BAD_STATUS, 503, "임베딩 서버(a:80)가 건강 확인에 503로 답했습니다."),
        (UnreachableReason.OTHER, None, "임베딩 서버(a:80)에 닿지 못했습니다(그 밖의 오류)."),
    ],
)
async def test_닿지_못한_갈래마다_문장이_갈리고_사실에_갈래와_상태_코드를_싣는다(
    reason: UnreachableReason, status: int | None, sentence_start: str
) -> None:
    outcomes = {"http://a:80/health": _result_for("http://a:80", reason, status)}

    result = await _embedding(FakeAddresses(embedding=["http://a:80"]), FakeReach(outcomes))

    assert result.code is ResultCode.EMBEDDING_UNREACHABLE
    assert result.message.startswith(sentence_start)
    assert result.details == {
        "addresses": [_entry("a", 80, stage=reason.value, http_status=status)]
    }


async def test_주소들은_차례를_기다리지_않고_함께_닿아_본다() -> None:
    barrier = asyncio.Barrier(3)

    class Meeting(FakeReach):
        async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
            await asyncio.wait_for(barrier.wait(), timeout=5)  # 셋이 함께 서야 넘어간다
            return await super().reach_http(url, limit=limit)

    result = await _embedding(
        FakeAddresses(embedding=["http://a:80", "http://b:80", "http://c:80"]), Meeting()
    )

    assert result.code is ResultCode.OK


# ---------------------------------------------------------------- 리랭커


async def test_리랭커는_지식베이스에_적힌_주소를_건강_확인으로_본다() -> None:
    reach = FakeReach()
    addresses = FakeAddresses(reranker=["http://r:80"])

    result = await _reranker(addresses, reach)

    assert reach.calls == [("http://r:80/health", REACH_LIMIT_SECONDS)], (
        f"리랭커가 닿아 본 주소: {reach.calls}"
    )
    assert (result.name, result.status, result.code) == (
        CheckName.RERANKER,
        CheckStatus.OK,
        ResultCode.OK,
    )
    assert result.details == {"addresses": [_entry("r", 80)]}


async def test_리랭커에_닿지_못하면_리랭커_문장으로_문제다() -> None:
    outcomes = {"http://r:80/health": _result_for("http://r:80", UnreachableReason.NAME_NOT_FOUND)}

    result = await _reranker(FakeAddresses(reranker=["http://r:80"]), FakeReach(outcomes))

    assert result.status is CheckStatus.PROBLEM
    assert result.code is ResultCode.RERANKER_UNREACHABLE
    assert result.message == (
        "리랭커(r:80)에 닿지 못했습니다(이름을 찾지 못함)."
        " 모델 폴더 models/reranker/이 비어 리랭커가 다시 뜨기를 되풀이하는지 먼저 보세요."
    )


async def test_리랭커를_쓰는_지식베이스가_없으면_설정에_주소가_있어도_쓰지_않음이다() -> None:
    reach = FakeReach()

    result = await _reranker(FakeAddresses(reranker=[]), reach, default_url="http://r:80")

    assert reach.calls == []
    assert (result.status, result.code) == (CheckStatus.UNUSED, ResultCode.UNUSED)
    assert result.message == "리랭커는 쓰지 않습니다."
    assert result.details == {}


# ---------------------------------------------------------------- 설정의 주소로 물러남


@pytest.mark.parametrize("block", [ResultCode.BLOCKED_BY_DATABASE, ResultCode.BLOCKED_BY_MIGRATION])
async def test_데이터베이스_연결이나_마이그레이션이_정상이_아니면_읽지_않고_설정의_주소로_점검한다(
    block: ResultCode,
) -> None:
    reach = FakeReach()
    addresses = FakeAddresses(embedding=["http://kb:80"], reranker=["http://kbr:80"])

    embedding = await _embedding(addresses, reach, block=block, default_url="http://tei:80")
    reranker = await _reranker(addresses, reach, block=block, default_url="http://rer:80")

    assert addresses.reads == 0, f"막혔는데 주소를 읽은 횟수: {addresses.reads}"
    assert [url for url, _ in reach.calls] == ["http://tei:80/health", "http://rer:80/health"]
    assert embedding.code is ResultCode.OK
    where = _origins(embedding)
    assert where == ["settings"], f"주소를 읽은 곳: {where}"
    assert embedding.details == {"addresses": [_entry("tei", 80, address_from="settings")]}
    assert reranker.details == {"addresses": [_entry("rer", 80, address_from="settings")]}


async def test_막혔을_때도_설정의_주소에_닿지_못하면_문제다() -> None:
    outcomes = {"http://tei:80/health": _result_for("http://tei:80", UnreachableReason.REFUSED)}

    result = await _embedding(
        FakeAddresses(),
        FakeReach(outcomes),
        block=ResultCode.BLOCKED_BY_DATABASE,
        default_url="http://tei:80",
    )

    assert result.code is ResultCode.EMBEDDING_UNREACHABLE
    assert result.details == {
        "addresses": [_entry("tei", 80, stage="refused", http_status=None, address_from="settings")]
    }


async def test_주소를_읽는_일이_한도를_넘기면_timed_out이_아니라_설정의_주소로_점검한다() -> None:
    reach = FakeReach()
    addresses = FakeAddresses(hang=True)

    embedding = await _embedding(addresses, reach, default_url="http://tei:80", read_limit=0.05)
    reranker = await _reranker(addresses, reach, default_url="http://rer:80", read_limit=0.05)

    assert embedding.code is ResultCode.OK
    assert reranker.code is ResultCode.OK
    assert [url for url, _ in reach.calls] == ["http://tei:80/health", "http://rer:80/health"]
    assert embedding.details == {"addresses": [_entry("tei", 80, address_from="settings")]}
    assert addresses.cancelled == 2  # 한도를 넘긴 읽기는 취소해 쥐고 있던 것을 돌려주게 한다


async def test_설정에도_임베딩_주소가_없으면_확인_못_함이고_설정_이름을_든다() -> None:
    reach = FakeReach()

    for block in (ResultCode.BLOCKED_BY_DATABASE, None):
        result = await _embedding(
            FakeAddresses(hang=block is None), reach, block=block, read_limit=0.05
        )

        assert result.status is CheckStatus.UNCHECKED
        assert result.code is ResultCode.NOT_CONFIGURED
        assert result.message == (
            "데이터베이스에서 임베딩 서버의 주소를 읽지 못했고"
            " 설정(RAG_DEFAULT_EMBEDDING_URL)에도 없어 확인하지 못했습니다."
        )
        assert result.details == {}
    assert reach.calls == []


async def test_설정의_주소가_빈_글자이면_주소가_없는_것으로_본다() -> None:
    reach = FakeReach()

    embedding = await _embedding(
        FakeAddresses(), reach, block=ResultCode.BLOCKED_BY_DATABASE, default_url=""
    )
    reranker = await _reranker(
        FakeAddresses(), reach, block=ResultCode.BLOCKED_BY_DATABASE, default_url=" / "
    )

    assert embedding.code is ResultCode.NOT_CONFIGURED, f"임베딩 점검의 코드: {embedding.code}"
    assert reranker.code is ResultCode.UNUSED, f"리랭커 점검의 코드: {reranker.code}"
    assert reach.calls == []


async def test_지식베이스에_빈_글자_주소가_적혀_있어도_닿아_보지_않는다() -> None:
    reach = FakeReach()

    result = await _embedding(FakeAddresses(embedding=["", "http://a:80", " "]), reach)

    assert [url for url, _ in reach.calls] == ["http://a:80/health"]
    assert result.code is ResultCode.OK


async def test_지식베이스의_주소가_모두_빈_글자이면_설정의_주소로_점검한다() -> None:
    reach = FakeReach()

    embedding = await _embedding(
        FakeAddresses(embedding=["", " "]), reach, default_url="http://tei:80"
    )
    reranker = await _reranker(FakeAddresses(reranker=["", "/"]), reach, default_url="http://r:80")

    reached = [url for url, _ in reach.calls]
    assert reached == ["http://tei:80/health"], f"닿아 본 주소: {reached}"
    assert embedding.details == {"addresses": [_entry("tei", 80, address_from="settings")]}
    assert (reranker.status, reranker.code) == (CheckStatus.UNUSED, ResultCode.UNUSED)


async def test_설정에도_리랭커_주소가_없으면_쓰지_않음이다() -> None:
    reach = FakeReach()

    blocked = await _reranker(FakeAddresses(), reach, block=ResultCode.BLOCKED_BY_MIGRATION)
    hung = await _reranker(FakeAddresses(hang=True), reach, read_limit=0.05)

    assert (blocked.status, blocked.code) == (CheckStatus.UNUSED, ResultCode.UNUSED)
    assert (hung.status, hung.code) == (CheckStatus.UNUSED, ResultCode.UNUSED)
    assert reach.calls == []


async def test_지식베이스를_읽었는데_임베딩_주소가_하나도_없으면_설정의_주소로_점검한다() -> None:
    reach = FakeReach()

    result = await _embedding(FakeAddresses(embedding=[]), reach, default_url="http://tei:80")

    assert [url for url, _ in reach.calls] == ["http://tei:80/health"]
    assert result.details == {"addresses": [_entry("tei", 80, address_from="settings")]}


async def test_주소를_읽다_예상하지_못한_오류가_나면_물러나지_않고_그_오류를_올린다() -> None:
    reach = FakeReach()

    with pytest.raises(RuntimeError):
        await _embedding(
            FakeAddresses(error=RuntimeError(MARKER)), reach, default_url="http://tei:80"
        )

    assert reach.calls == []


# ---------------------------------------------------------------- 호스트와 포트만 싣는다


async def test_설정의_주소에_접속_정보와_경로가_들어도_호스트와_포트만_나온다() -> None:
    url = f"http://user:{MARKER}@tei:8080/base/path?token={MARKER}"
    reach = FakeReach({f"{url}/health": ReachResult(None, "tei", 8080, 200)})

    result = await _embedding(
        FakeAddresses(), reach, block=ResultCode.BLOCKED_BY_DATABASE, default_url=url
    )

    assert result.details == {"addresses": [_entry("tei", 8080, address_from="settings")]}
    assert MARKER not in json.dumps(result.details, ensure_ascii=False)
    assert MARKER not in result.message


async def test_닿지_못해도_문장에는_호스트와_포트만_든다() -> None:
    url = f"http://user:{MARKER}@tei:8080/base?token={MARKER}"
    outcomes = {f"{url}/health": ReachResult(UnreachableReason.REFUSED, "tei", 8080)}

    result = await _embedding(
        FakeAddresses(embedding=[url]), FakeReach(outcomes), default_url="http://x:80"
    )

    assert result.message.startswith("임베딩 서버(tei:8080)에 닿지 못했습니다(연결 거부).")
    assert MARKER not in result.message
    assert MARKER not in json.dumps(result.details, ensure_ascii=False)


async def test_주소를_읽는_쪽이_비밀번호_뒷부분을_호스트로_내도_싣지_않는다() -> None:
    url = f"http://rag:{MARKER}@ss@tei:80"
    outcomes = {f"{url}/health": ReachResult(UnreachableReason.REFUSED, "ss", 80)}

    result = await _embedding(FakeAddresses(embedding=[url]), FakeReach(outcomes))

    assert result.details == {"addresses": [_entry("", 0, stage="refused", http_status=None)]}
    assert result.message.startswith("임베딩 서버에 닿지 못했습니다(연결 거부).")
    assert "ss" not in result.message


@pytest.mark.parametrize(
    ("url", "host", "port"),
    [
        ("http://rag:123/abc@tei:80", "rag", 123),
        ("http://secret:99/x@tei", "secret", 99),
    ],
)
async def test_비밀번호에_슬래시가_있어_앞부분이_호스트와_포트로_읽혀도_싣지_않는다(
    url: str, host: str, port: int
) -> None:
    outcomes = {f"{url}/health": ReachResult(UnreachableReason.REFUSED, host, port)}

    result = await _embedding(FakeAddresses(embedding=[url]), FakeReach(outcomes))

    assert result.details == {"addresses": [_entry("", 0, stage="refused", http_status=None)]}, (
        f"실린 주소: {result.details}"
    )
    assert host not in result.message
    assert str(port) not in result.message
