"""다른 서비스에 닿아 보는 일의 값(diag-bundle 티켓 03, 명세 "닿지 못함의 갈래")."""

import inspect
from dataclasses import FrozenInstanceError

import pytest

from rag_engine.domain.ports import ServiceReach
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason


def test_닿지_못한_까닭의_갈래는_닫힌_여섯이다() -> None:
    assert {reason.value for reason in UnreachableReason} == {
        "name_not_found",
        "refused",
        "timeout",
        "bad_status",
        "rejected",
        "other",
    }


def test_한도의_기본값은_5초다() -> None:
    assert REACH_LIMIT_SECONDS == 5.0


def test_포트의_두_메서드는_한도를_키워드_인자로_받고_기본값은_상수다() -> None:
    for name in ("reach_http", "reach_database"):
        limit = inspect.signature(getattr(ServiceReach, name)).parameters["limit"]
        assert limit.kind is inspect.Parameter.KEYWORD_ONLY
        assert limit.default == REACH_LIMIT_SECONDS


def test_닿은_결과는_갈래가_없고_닿지_못한_결과는_갈래를_든다() -> None:
    reached = ReachResult(reason=None, host="embedding", port=80, status=200)
    refused = ReachResult(reason=UnreachableReason.REFUSED, host="embedding", port=80)

    assert reached.reason is None
    assert refused.reason is UnreachableReason.REFUSED
    assert refused.status is None


def test_결과는_호스트와_포트와_상태_코드와_갈래만_든다() -> None:
    assert set(ReachResult.__slots__) == {"reason", "host", "port", "status"}


def test_결과는_바꿀_수_없다() -> None:
    result = ReachResult(reason=None, host="admin", port=3000, status=200)

    with pytest.raises(FrozenInstanceError):
        setattr(result, "port", 1)  # noqa: B010 - 칸 이름을 글자로 줘야 타입 우회 없이 대입을 시도한다
