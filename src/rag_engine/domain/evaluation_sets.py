"""평가 세트(검색이 잘 찾는지 재려고 모아 둔 질의와 정답의 묶음)의 엔티티와 이름 규칙(eval-screen
명세 "평가 세트와 지식베이스").

이름은 그룹과 지식베이스의 이름처럼 저장하기 전에 다듬고(`resource_names.tidy_name`) 100자까지
받는다. 프로그램은 세트를 UUID로만 가리키므로 UUID 모양의 이름도 받는다. 설명의 규칙은 그룹과 같아
`resource_names.check_description`을 쓴다.

`modified_at`은 화면의 "수정한 때"이고 질의나 기대 근거가 바뀐 때만 바뀐다. 이름과 설명만 고친 것은
수정으로 세지 않는다.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.domain.resource_names import InvalidResourceName, tidy_name

EVALUATION_SET_NAME_MAX_LENGTH: Final = 100

_NAME_RULE_MESSAGE: Final = (
    f"평가 세트의 이름은 1자 이상 {EVALUATION_SET_NAME_MAX_LENGTH}자 이하로 적는다. "
    "줄 바꿈은 쓸 수 없다"
)


@dataclass(frozen=True, slots=True)
class EvaluationSet:
    id: UUID
    name: str
    description: str
    modified_at: datetime
    created_at: datetime


def normalize_evaluation_set_name(raw: str) -> str:
    """이름을 다듬어 낸다. 규칙에 어긋나면 `InvalidResourceName`을 올린다."""
    name = tidy_name(raw, EVALUATION_SET_NAME_MAX_LENGTH)
    if name is None or not 1 <= len(name) <= EVALUATION_SET_NAME_MAX_LENGTH:
        raise InvalidResourceName(_NAME_RULE_MESSAGE)
    return name
