"""지식베이스를 만들고 고치는 요청이 함께 쓰는 입력 검사(group-kb 명세 "지식베이스의 생성과 수정").

생성(`create_knowledge_base`)과 수정(`update_knowledge_base`)이 이름, 설명, 청킹, 최소 점수를 같은
규칙으로 본다. 설명의 검사는 평가 세트의 생성과 수정도 쓴다. 어긋나면 `InvalidInput`을 올리고
`loc`이 어긋난 칸을 가리킨다.
"""

from rag_engine.domain.entities import ChunkingConfig
from rag_engine.domain.errors import InvalidInput
from rag_engine.domain.knowledge_base_rules import (
    InvalidKnowledgeBaseSetting,
    check_chunking,
    check_min_score,
)
from rag_engine.domain.resource_names import InvalidResourceName, check_description, normalize_name

_NAME_KIND = "invalid_name"
_DESCRIPTION_KIND = "invalid_description"
_SETTING_KIND = "invalid_setting"


def checked_name(name: str) -> str:
    try:
        return normalize_name(name)
    except InvalidResourceName as error:
        raise InvalidInput(("name",), _NAME_KIND, str(error)) from None


def checked_description(description: str) -> str:
    try:
        return check_description(description)
    except InvalidResourceName as error:
        raise InvalidInput(("description",), _DESCRIPTION_KIND, str(error)) from None


def checked_chunking(chunking: ChunkingConfig) -> ChunkingConfig:
    try:
        return check_chunking(chunking.strategy, chunking.max_tokens, chunking.overlap_tokens)
    except InvalidKnowledgeBaseSetting as error:
        raise InvalidInput(error.loc, _SETTING_KIND, str(error)) from None


def checked_min_score(min_score: float | None) -> float | None:
    try:
        return check_min_score(min_score)
    except InvalidKnowledgeBaseSetting as error:
        raise InvalidInput(error.loc, _SETTING_KIND, str(error)) from None
