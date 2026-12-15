"""진단 묶음 파일 이름의 꼴(diag-bundle 티켓 04, 명세 "묶음 파일").

이름의 꼴은 도메인 층의 상수 하나이고, 묶음 폴더의 어댑터와 관리 명령(그리고 관리 API의 경로 인자)이
함께 쓴다. 끝에 줄바꿈이 붙은 이름과 아라비아 숫자 밖의 유니코드 숫자를 거절한다.
"""

import re
from datetime import UTC, datetime

import pytest

from rag_engine.domain.diag_bundles import (
    DIAG_BUNDLE_NAME_PATTERN,
    DiagBundleName,
    DiagBundleVia,
    parse_diag_bundle_name,
)

CREATED = datetime(2026, 12, 13, 1, 20, 5, tzinfo=UTC)
SCREEN_NAME = "rag-engine-diag-20261213T012005Z-screen.json"
COMMAND_NAME = "rag-engine-diag-20261213T012005Z-command.json"


def test_이름은_시각과_만든_길에서_읽어_낸다() -> None:
    screen = parse_diag_bundle_name(SCREEN_NAME)
    command = parse_diag_bundle_name(COMMAND_NAME)

    assert screen == DiagBundleName(CREATED, DiagBundleVia.SCREEN)
    assert command == DiagBundleName(CREATED, DiagBundleVia.COMMAND)


def test_시각과_만든_길로_이름을_짓고_읽으면_같은_값이다() -> None:
    name = DiagBundleName(CREATED, DiagBundleVia.COMMAND)

    assert name.text == COMMAND_NAME
    assert name.partial_text == COMMAND_NAME + ".partial"
    assert parse_diag_bundle_name(name.text) == name


def test_시각을_초_단위_UTC로_맞춰_지어_나라와_밀리초가_이름에_들지_않는다() -> None:
    korea = datetime.fromisoformat("2026-12-13T10:20:05.987+09:00")

    assert DiagBundleName.at(korea, DiagBundleVia.SCREEN).text == SCREEN_NAME


def test_시각이_UTC가_아니거나_초_밑이_있으면_짓지_않는다() -> None:
    with pytest.raises(ValueError, match="UTC"):
        DiagBundleName(CREATED.replace(tzinfo=None), DiagBundleVia.SCREEN)
    with pytest.raises(ValueError, match="초 단위"):
        DiagBundleName(CREATED.replace(microsecond=1), DiagBundleVia.SCREEN)


def test_늦춘_이름은_시각만_초_단위로_뒤로_간다() -> None:
    delayed = DiagBundleName(CREATED, DiagBundleVia.SCREEN).delayed(2)

    assert delayed.text == "rag-engine-diag-20261213T012007Z-screen.json"


@pytest.mark.parametrize(
    "name",
    [
        SCREEN_NAME + "\n",  # 끝의 줄바꿈
        "\n" + SCREEN_NAME,
        "rag-engine-diag-２０２６１２１３T012005Z-screen.json",  # 전각 숫자
        "rag-engine-diag-٢٠٢٦١٢١٣T012005Z-screen.json",  # 아라비아 인도 숫자
        "rag-engine-diag-20261213T012005Z-other.json",  # 모르는 만든 길
        "rag-engine-diag-20261213T012005Z-screen.json.partial",
        "rag-engine-diag-20261213T012005-screen.json",  # Z가 없다
        "rag-engine-diag-2026121T012005Z-screen.json",  # 숫자가 모자란다
        "rag-engine-20261213T012005Z-screen.json",  # 진단이 아니다
        "rag-engine-20261213T012005Z-now.backup",  # 백업의 이름
        "notes.json",
        "../" + SCREEN_NAME,
        "sub/" + SCREEN_NAME,
        "sub\\" + SCREEN_NAME,
        "",
    ],
)
def test_꼴에_맞지_않는_이름은_거절한다(name: str) -> None:
    assert parse_diag_bundle_name(name) is None


def test_꼴은_맞아도_없는_시각이면_거절한다() -> None:
    assert parse_diag_bundle_name("rag-engine-diag-20261345T012005Z-screen.json") is None
    assert parse_diag_bundle_name("rag-engine-diag-20261213T256105Z-screen.json") is None


def test_천년_앞의_연도도_네_자리로_채워_읽은_이름과_같은_이름을_짓는다() -> None:
    # 폴더에 사람이 직접 넣은 파일의 이름이다. 일부 환경의 `strftime("%Y")`은 연도 1을 `1`로 적어,
    # 읽은 이름과 다른 이름이 지어지면 `read`와 `delete`가 그 파일을 못 찾는다.
    old = "rag-engine-diag-00010101T000000Z-screen.json"

    parsed = parse_diag_bundle_name(old)

    assert parsed is not None
    assert parsed.text == old


def test_꼴의_글은_명세의_정규식_그대로이고_이름_전체가_맞아야_한다() -> None:
    assert (
        DIAG_BUNDLE_NAME_PATTERN == r"^rag-engine-diag-[0-9]{8}T[0-9]{6}Z-(screen|command)\.json$"
    )
    # `re.match`는 끝에 줄바꿈이 붙은 이름을 받는다. 이 저장소는 `fullmatch`로 맞춘다.
    assert re.match(DIAG_BUNDLE_NAME_PATTERN, SCREEN_NAME + "\n") is not None
    assert re.fullmatch(DIAG_BUNDLE_NAME_PATTERN, SCREEN_NAME + "\n") is None
