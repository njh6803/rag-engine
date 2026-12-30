"""그룹과 지식베이스가 함께 쓰는 이름 규칙(group-kb 명세 "이름과 식별자"). 평가 세트는 다듬는
것(`tidy_name`)과 설명의 규칙을 같이 쓴다(`evaluation_sets`).

이름은 사람이 읽는 글자라서 한글과 공백을 쓴다. 저장하기 전에 앞뒤 공백을 떼고, 이어진 공백을
하나로 줄이고, 유니코드 정규화(NFC)로 같은 글자의 여러 표현을 하나로 맞춘다. 정리해도 상한 안에
들 수 없게 긴 이름은 정규화를 하지 않고 거절한다(`nfc`). 다듬은 이름은 1자 이상 50자 이하이고, 줄
바꿈과 탭 같은 제어 문자나 짝 없는 서로게이트가 든 이름과 UUID로 읽히는 글자는 받지 않는다(UUID를
막는 것은 사람과 클라이언트가 이름과 UUID를 헷갈리지 않게 하려는 것이다). 대소문자는 가리므로
`Sales`와 `sales`는 다른 이름이다. 설명은 500자 이하이고 비어도 된다. 규칙은 만들 때와 이름을 고칠
때만 걸고 이미 저장된 이름은 그대로 둔다.
"""

import re
import unicodedata
from typing import Final
from uuid import UUID

from rag_engine.domain.nfc import compose_within

NAME_MAX_LENGTH: Final = 50
DESCRIPTION_MAX_LENGTH: Final = 500

_WHITESPACE_RUN: Final = re.compile(r"\s+")
_CONTROL_CATEGORY: Final = "Cc"
# 짝 없는 서로게이트(`\ud800` 등). JSON으로는 들어오지만 UTF-8로 바꿀 수 없어 저장할 때 500이 난다.
_SURROGATE_CATEGORY: Final = "Cs"

NAME_RULE_MESSAGE: Final = (
    f"이름은 1자 이상 {NAME_MAX_LENGTH}자 이하로 적는다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없다"
)
DESCRIPTION_RULE_MESSAGE: Final = (
    f"설명은 {DESCRIPTION_MAX_LENGTH}자 이하로 적는다. 널 문자(NUL)와 깨진 글자는 쓸 수 없다"
)


class InvalidResourceName(ValueError):
    """이름이나 설명이 규칙에 어긋난다. 글은 이 저장소가 쓴 것이고 받은 값을 되울리지 않는다."""


def tidy_name(raw: str, max_length: int) -> str | None:
    """앞뒤 공백을 자르고 이어진 공백을 하나로 줄이고 NFC로 맞춘다. 줄 바꿈 같은 제어 문자나 짝 없는
    서로게이트가 있으면 `None`이다. `max_length`는 다듬은 이름의 상한이다. 길이의 판정은 부른 쪽이
    하고, 상한 안에 들 수 없게 긴 글은 NFC를 하지 않은 채 돌려준다(`compose_within`)."""
    refused = (_CONTROL_CATEGORY, _SURROGATE_CATEGORY)
    # 줄 바꿈과 탭도 공백이라, 공백을 줄이기 전에 거절한다.
    if any(unicodedata.category(char) in refused for char in raw):
        return None
    # NFC는 공백을 만들거나 없애지 않아, 공백을 먼저 줄여도 결과가 같다. 긴 공백이 든 이름은 줄인
    # 뒤의 길이로 본다.
    return compose_within(_WHITESPACE_RUN.sub(" ", raw.strip()), max_length)


def normalize_name(raw: str) -> str:
    """이름을 규칙대로 다듬어 낸다. 규칙에 어긋나면 `InvalidResourceName`을 올린다."""
    trimmed = tidy_name(raw, NAME_MAX_LENGTH)
    if trimmed is None or not 1 <= len(trimmed) <= NAME_MAX_LENGTH or _reads_as_uuid(trimmed):
        raise InvalidResourceName(NAME_RULE_MESSAGE)
    return trimmed


def check_description(raw: str) -> str:
    """설명이 500자 이하이고 NUL과 짝 없는 서로게이트가 없는지 본다. 비어도 되고 줄 바꿈을 품어도
    된다.

    PostgreSQL의 text 칸은 NUL을 담지 못하고 짝 없는 서로게이트는 UTF-8로 바꿀 수 없으므로, 저장
    전에 막아 500 대신 422가 나게 한다.
    """
    broken = any(unicodedata.category(char) == _SURROGATE_CATEGORY for char in raw)
    if len(raw) > DESCRIPTION_MAX_LENGTH or "\x00" in raw or broken:
        raise InvalidResourceName(DESCRIPTION_RULE_MESSAGE)
    return raw


def _reads_as_uuid(text: str) -> bool:
    try:
        UUID(text)
    except ValueError:
        return False
    return True
