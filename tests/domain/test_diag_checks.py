"""진단 묶음 점검의 결과 코드와 원인 문장의 표(diag-bundle 티켓 05, 명세 "점검과 결과 코드",
"원인 문장", "단위 시험").

표는 한 자리(`domain/diag_checks.py`)에 있고 점검을 짓는 티켓이 자기 줄을 채운다. 모든 코드와 갈래와
한도의 조합에 문장이 비지 않는지 보는 시험이 뒤의 티켓이 코드를 더하고 문장을 빠뜨리면 떨어지게
한다.
"""

import itertools

import pytest

from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import (
    CHECK_SCREEN_NAMES,
    STATUS_WORDS,
    CheckName,
    CheckStatus,
    ResultCode,
    cause_sentence,
    reportable_host,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.service_reach import UnreachableReason


def test_점검의_상태는_닫힌_넷이고_화면의_말이_있다() -> None:
    assert {status.value for status in CheckStatus} == {"ok", "problem", "unchecked", "unused"}
    assert STATUS_WORDS == {
        CheckStatus.OK: "정상",
        CheckStatus.PROBLEM: "문제",
        CheckStatus.UNCHECKED: "확인 못 함",
        CheckStatus.UNUSED: "쓰지 않음",
    }


def test_점검마다_화면_이름이_있다() -> None:
    assert set(CHECK_SCREEN_NAMES) == set(CheckName)
    assert CHECK_SCREEN_NAMES[CheckName.DATABASE] == "데이터베이스 연결"
    assert CheckName.DATABASE.value == "database"


def test_같은_뜻의_코드는_이미_있는_코드와_글자가_같다() -> None:
    assert ResultCode.DATABASE_UNREACHABLE.value == ErrorCode.DATABASE_UNREACHABLE.value
    assert ResultCode.INTERNAL_ERROR.value == ErrorCode.INTERNAL_ERROR.value
    assert ResultCode.OK.value == "ok"
    assert ResultCode.TIMED_OUT.value == "timed_out"


def test_정상이면_정상입니다라고_쓴다() -> None:
    assert cause_sentence(ResultCode.OK) == "정상입니다."


def test_예상하지_못한_오류의_문장은_서버_로그를_가리킨다() -> None:
    assert cause_sentence(ResultCode.INTERNAL_ERROR) == (
        "점검하다 예상하지 못한 오류가 나 확인하지 못했습니다."
        " `docker compose logs --tail 200 server`를 보세요."
    )


def test_화면에서_생성_전체의_한도가_차면_20초와_명령_안내를_든다() -> None:
    assert cause_sentence(ResultCode.TIMED_OUT, via=DiagBundleVia.SCREEN) == (
        "정해 둔 시간(20초) 안에 끝나지 않아 확인하지 못했습니다."
        " 서버에서 명령으로 생성하면 더 오래 기다립니다."
    )


def test_명령에서_생성_전체의_한도가_차면_300초를_든다() -> None:
    assert cause_sentence(ResultCode.TIMED_OUT, via=DiagBundleVia.COMMAND) == (
        "정해 둔 시간(300초) 안에 끝나지 않아 확인하지 못했습니다."
    )


@pytest.mark.parametrize(
    ("reason", "word"),
    [
        (UnreachableReason.NAME_NOT_FOUND, "이름을 찾지 못함"),
        (UnreachableReason.REFUSED, "연결 거부"),
        (UnreachableReason.TIMEOUT, "시간 초과"),
        (UnreachableReason.OTHER, "그 밖의 오류"),
    ],
)
def test_데이터베이스에_닿지_못한_문장은_호스트와_포트와_갈래의_말을_든다(
    reason: UnreachableReason, word: str
) -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE, host="postgres", port=5432, reason=reason
    )

    assert sentence == (
        f"데이터베이스(postgres:5432)에 연결하지 못했습니다({word})."
        " `docker compose ps`로 postgres 컨테이너가 떠 있는지 보세요."
    )


def test_접속을_거절당한_문장은_다른_글이다() -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE,
        host="postgres",
        port=5432,
        reason=UnreachableReason.REJECTED,
    )

    assert sentence == (
        "데이터베이스(postgres:5432)가 접속을 받지 않았습니다(접속 거절)."
        " 비밀번호가 다르거나 데이터베이스가 아직 뜨는 중일 수 있습니다."
        " `docker compose logs --tail 200 postgres`를 보세요."
    )


def test_호스트를_읽지_못했으면_괄호_없이_적는다() -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE, host="", port=0, reason=UnreachableReason.OTHER
    )

    assert sentence.startswith("데이터베이스에 연결하지 못했습니다(그 밖의 오류).")


def test_필요한_사실이_없으면_문장을_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="만든 길"):
        cause_sentence(ResultCode.TIMED_OUT)
    with pytest.raises(ValueError, match="갈래"):
        cause_sentence(ResultCode.DATABASE_UNREACHABLE, host="postgres", port=5432)


def test_모든_코드와_갈래와_만든_길의_조합이_빈_문장이나_채우지_않은_자리를_내지_않는다() -> None:
    # 뒤의 티켓이 닫힌 목록에 코드를 더하고 문장을 빠뜨리면 이 시험이 떨어진다.
    for code, via, reason in itertools.product(
        ResultCode, DiagBundleVia, [None, *UnreachableReason]
    ):
        try:
            sentence = cause_sentence(code, via=via, host="postgres", port=5432, reason=reason)
        except ValueError:
            # 갈래가 꼭 필요한 코드를 갈래 없이 불렀다. 갈래가 있는 조합이 같은 코드를 덮는다.
            assert reason is None
            assert code is ResultCode.DATABASE_UNREACHABLE
            continue
        assert sentence.strip(), (code, via, reason)
        assert "<" not in sentence, (code, via, reason)
        assert "{" not in sentence, (code, via, reason)
        assert "None" not in sentence, (code, via, reason)


@pytest.mark.parametrize(
    "host",
    ["postgres", "db.example.com", "10.0.0.5", "::1", "fe80::1%eth0", "db_1", "데이터베이스"],
)
def test_호스트_이름과_주소로_읽히는_글은_그대로_싣는다(host: str) -> None:
    assert reportable_host(host, url=f"postgresql://rag:pw@{host}/rag") == host


@pytest.mark.parametrize(
    "host", ["ss@db", "user:pw@db", "db/rag", "db?x=1", "db#frag", "a b", "db\n", " "]
)
def test_사용자_이름이나_비밀번호가_섞였을_수_있는_호스트는_빈_글자로_닫는다(host: str) -> None:
    assert reportable_host(host, url="postgresql://rag:pw@db/rag") == ""


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://rag:pa@ss/x@db/rag",
        "postgresql://rag:pa@ss@db/rag",
        "postgresql://rag:p@a@s@db/rag",
        "postgresql://rag:p@ss?x@db/rag",
        "postgresql://rag:p@ss#x@db/rag",
        "postgresql+psycopg://rag:pa?ss@SECRET/x@db/rag",
        "postgresql://rag:pw@db/rag?options=-c%20x@y",
    ],
)
def test_주소_어디든_인코딩하지_않은_골뱅이가_둘_이상이면_멀쩡해_보여도_비운다(url: str) -> None:
    assert reportable_host("ss", url=url) == ""


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://rag:pa%40ss@db/rag",
        "postgresql://rag:pw@db/rag?options=-c%20x",
        "postgresql://db/rag",
    ],
)
def test_골뱅이가_하나이거나_인코딩했으면_호스트를_싣는다(url: str) -> None:
    assert reportable_host("db", url=url) == "db"


def test_호스트가_비면_문장에서_주소_괄호를_뺀다() -> None:
    sentence = cause_sentence(
        ResultCode.DATABASE_UNREACHABLE,
        host=reportable_host("ss@db", url="postgresql://rag:pa@ss@db/rag"),
        port=5432,
        reason=UnreachableReason.NAME_NOT_FOUND,
    )

    assert "ss" not in sentence
    assert "@" not in sentence
    assert sentence.startswith("데이터베이스에 연결하지 못했습니다(이름을 찾지 못함).")
