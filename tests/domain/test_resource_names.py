"""그룹과 지식베이스가 함께 쓰는 이름 규칙을 한 표로 본다(group-kb 명세 "이름과 식별자").

저장하기 전에 유니코드 정규화(NFC), 앞뒤 공백 떼기, 이어진 공백 줄이기로 다듬고, 다듬은 이름은 1자
이상 50자 이하이며 제어 문자, 짝 없는 서로게이트, UUID로 읽히는 글자는 받지 않는다. 설명은 500자
이하이고 비어도 된다.
"""

import unicodedata

import pytest

from rag_engine.domain.resource_names import (
    DESCRIPTION_MAX_LENGTH,
    NAME_MAX_LENGTH,
    InvalidResourceName,
    check_description,
    normalize_name,
)

풀어_쓴_한글 = unicodedata.normalize("NFD", "인사 규정")
모아_쓴_한글 = unicodedata.normalize("NFC", "인사 규정")
NBSP = chr(0xA0)
IDEO = chr(0x3000)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("인사 규정", "인사 규정"),
        (풀어_쓴_한글, 모아_쓴_한글),
        ("  인사 규정  ", "인사 규정"),
        ("인사    규정", "인사 규정"),
        (f"인사{NBSP}{IDEO}규정", "인사 규정"),
        ("a", "a"),
        ("가" * NAME_MAX_LENGTH, "가" * NAME_MAX_LENGTH),
        ("Sales", "Sales"),
        ("sales", "sales"),
    ],
)
def test_이름은_다듬은_글자로_저장된다(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


def test_풀어_쓴_한글과_모아_쓴_한글은_한_이름이_된다() -> None:
    assert 풀어_쓴_한글 != 모아_쓴_한글
    assert normalize_name(풀어_쓴_한글) == normalize_name(모아_쓴_한글)


def test_대소문자만_다른_두_이름은_다른_이름이다() -> None:
    assert normalize_name("Sales") != normalize_name("sales")


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        NBSP,
        "가" * (NAME_MAX_LENGTH + 1),
        " " + "가" * (NAME_MAX_LENGTH + 1) + " ",
        "인사\n규정",
        "인사\t규정",
        "인사\r규정",
        "\x00",
        "인사\x7f규정",
    ],
)
def test_길이와_제어_문자가_규칙에_어긋난_이름은_받지_않는다(raw: str) -> None:
    with pytest.raises(InvalidResourceName):
        normalize_name(raw)


def test_50자_이름은_받고_51자_이름은_받지_않는다() -> None:
    assert normalize_name("가" * 50) == "가" * 50
    with pytest.raises(InvalidResourceName):
        normalize_name("가" * 51)


def test_앞뒤_공백은_길이에_세지_않는다() -> None:
    assert normalize_name("  " + "가" * 50 + "  ") == "가" * 50


@pytest.mark.parametrize(
    "raw",
    [
        "0190c4b0-7f3d-7c1a-8d2e-5a6b7c8d9e0f",
        "0190C4B0-7F3D-7C1A-8D2E-5A6B7C8D9E0F",
        "0190c4b07f3d7c1a8d2e5a6b7c8d9e0f",
        "{0190c4b0-7f3d-7c1a-8d2e-5a6b7c8d9e0f}",
        "urn:uuid:0190c4b0-7f3d-7c1a-8d2e-5a6b7c8d9e0f",
        "  0190c4b0-7f3d-7c1a-8d2e-5a6b7c8d9e0f  ",
        "e86a3a7b-c390-4f22-8a8c-1f387bfb4b80",
        "7d907898ec3e4e31afd3778be7200342",
    ],
)
def test_UUID로_읽히는_글자는_이름으로_받지_않는다(raw: str) -> None:
    with pytest.raises(InvalidResourceName):
        normalize_name(raw)


def test_UUID_모양에_가까워도_UUID로_읽히지_않으면_받는다() -> None:
    almost = "0190c4b0-7f3d-7c1a-8d2e-5a6b7c8d9e0"
    assert normalize_name(almost) == almost


def test_설명은_500자까지_받고_비어도_받는다() -> None:
    assert check_description("") == ""
    assert check_description("가" * DESCRIPTION_MAX_LENGTH) == "가" * DESCRIPTION_MAX_LENGTH


def test_설명이_501자면_받지_않는다() -> None:
    with pytest.raises(InvalidResourceName):
        check_description("가" * (DESCRIPTION_MAX_LENGTH + 1))


def test_설명에_NUL이_있으면_받지_않는다() -> None:
    # PostgreSQL의 text 칸은 NUL을 담지 못해 저장할 때 500이 난다. 저장 전에 422로 돌려보낸다.
    with pytest.raises(InvalidResourceName):
        check_description("앞\x00뒤")


@pytest.mark.parametrize("surrogate", [chr(0xD800), chr(0xDC00)], ids=["앞쪽", "뒤쪽"])
def test_짝_없는_서로게이트가_든_이름과_설명은_받지_않는다(surrogate: str) -> None:
    # JSON의 `\ud800`은 요청 검증을 지나오지만 UTF-8로 바꿀 수 없어 저장할 때 500이 난다.
    with pytest.raises(InvalidResourceName):
        normalize_name(f"앞{surrogate}뒤")
    with pytest.raises(InvalidResourceName):
        check_description(f"앞{surrogate}뒤")


def test_서로게이트_짝으로_적는_글자는_이름과_설명에_받는다() -> None:
    이모지 = chr(0x1F600)
    assert normalize_name(f"규정 {이모지}") == f"규정 {이모지}"
    assert check_description(이모지) == 이모지


def test_설명은_줄_바꿈을_품는다() -> None:
    assert check_description("첫 줄\n둘째 줄") == "첫 줄\n둘째 줄"
