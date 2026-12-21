"""지식베이스의 청킹, 최소 점수, 리랭커 규칙(group-kb 명세 "지식베이스의 생성과 수정", "리랭커와
최소 점수").

청킹의 전략은 지금 하나뿐인 구조 우선(`structure_first`)이다. 조각 최대 크기는 64 이상 8192 이하의
정수이고, 겹침은 0 이상이며 조각 최대 크기의 절반 이하인 정수다. 최소 점수 기본값은 0 이상 1
이하이거나 비어 있다. 범위를 벗어나면 `InvalidKnowledgeBaseSetting`이고 `loc`이 어긋난 칸을
가리킨다.

리랭커 규칙은 저장한 뒤의 상태와 요청이 바꾸는 값에 건다. 리랭커 서버가 없는 설치에서는 리랭커
사용을 새로 켜거나 최소 점수 기본값을 새로 두거나 다른 값으로 고치는 요청을
`reranker_not_installed`로 거부한다. 설치에 리랭커 서버가 있든 없든 그 검사를 지난 뒤에는 저장한
뒤의 상태가 "최소 점수 기본값은 있는데 리랭커 사용은 꺼짐"이고 요청이 두 값 가운데 하나를
건드렸으면 `min_score_requires_reranker`다. 이미 어긋난 지식베이스에서 이름만 고치는 요청처럼 두
값을 건드리지 않는 요청은 받는다.
"""

import math
from typing import Final

from rag_engine.domain.entities import ChunkingConfig, KnowledgeBase
from rag_engine.domain.errors import ErrorCode

STRUCTURE_FIRST: Final = "structure_first"
# 고를 수 있는 청킹 전략. 지금은 하나뿐이다.
CHUNKING_STRATEGIES: Final = (STRUCTURE_FIRST,)
# 생성 창이 처음 채울 제품의 기본값. 설정 파일의 청킹 값은 기본 지식베이스를 처음 만들 때만 쓰인다.
DEFAULT_CHUNKING: Final = ChunkingConfig(STRUCTURE_FIRST, 512, 64)
CHUNK_TOKENS_MIN: Final = 64
CHUNK_TOKENS_MAX: Final = 8192

MAX_TOKENS_RULE_MESSAGE: Final = f"{CHUNK_TOKENS_MIN} 이상 {CHUNK_TOKENS_MAX} 이하의 숫자로 적는다"
OVERLAP_RULE_MESSAGE: Final = "0 이상이고 조각 최대 크기의 절반 이하인 숫자로 적는다"
STRATEGY_RULE_MESSAGE: Final = "고를 수 있는 청킹 전략이 아니다"
MIN_SCORE_RULE_MESSAGE: Final = "0 이상 1 이하의 숫자로 적거나 비워 둔다"
MIN_SCORE_REQUIRES_RERANKER_MESSAGE: Final = (
    "최소 점수 기본값이 있으면 리랭커를 켜야 한다. 리랭커를 끄려면 최소 점수 기본값도 함께 비운다"
)
RERANKER_NOT_INSTALLED_MESSAGE: Final = "설치에 리랭커 서버가 없다"


class InvalidKnowledgeBaseSetting(ValueError):
    """청킹이나 최소 점수가 범위를 벗어났다. `loc`은 어긋난 칸이다. 글은 이 저장소가 쓴 것이고
    받은 값을 되울리지 않는다."""

    def __init__(self, loc: tuple[str, ...], message: str) -> None:
        super().__init__(message)
        self.loc = loc


class RerankerRuleViolation(ValueError):
    """리랭커 규칙을 어겼다. `code`는 `min_score_requires_reranker`나 `reranker_not_installed`다."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code


def check_chunking(strategy: str, max_tokens: int, overlap_tokens: int) -> ChunkingConfig:
    """청킹의 세 값이 허용 범위에 드는지 보고 설정으로 묶어 낸다."""
    if strategy not in CHUNKING_STRATEGIES:
        raise InvalidKnowledgeBaseSetting(("chunking", "strategy"), STRATEGY_RULE_MESSAGE)
    if not CHUNK_TOKENS_MIN <= max_tokens <= CHUNK_TOKENS_MAX:
        raise InvalidKnowledgeBaseSetting(("chunking", "max_tokens"), MAX_TOKENS_RULE_MESSAGE)
    if not 0 <= overlap_tokens <= max_tokens // 2:
        raise InvalidKnowledgeBaseSetting(("chunking", "overlap_tokens"), OVERLAP_RULE_MESSAGE)
    return ChunkingConfig(strategy, max_tokens, overlap_tokens)


def check_min_score(value: float | None) -> float | None:
    """최소 점수 기본값이 0 이상 1 이하이거나 비어 있는지 본다. `nan`과 무한대는 받지 않는다."""
    if value is None:
        return None
    if math.isnan(value) or not 0 <= value <= 1:
        raise InvalidKnowledgeBaseSetting(("min_score",), MIN_SCORE_RULE_MESSAGE)
    return value


def check_reranker_rules(
    *,
    installed: bool,
    stored_enabled: bool,
    stored_min_score: float | None,
    enabled: bool,
    min_score: float | None,
) -> None:
    """저장한 뒤의 상태(`enabled`, `min_score`)가 규칙에 맞는지 본다. `stored_*`는 저장된 값이고,
    새로 만드는 지식베이스는 `stored_enabled`를 거짓, `stored_min_score`를 `None`으로 준다. 어기면
    `RerankerRuleViolation`을 올린다."""
    if not installed:
        turned_on = enabled and not stored_enabled
        score_changed = min_score is not None and min_score != stored_min_score
        if turned_on or score_changed:
            raise RerankerRuleViolation(
                ErrorCode.RERANKER_NOT_INSTALLED, RERANKER_NOT_INSTALLED_MESSAGE
            )
    untouched = enabled == stored_enabled and min_score == stored_min_score
    if min_score is not None and not enabled and not untouched:
        raise RerankerRuleViolation(
            ErrorCode.MIN_SCORE_REQUIRES_RERANKER, MIN_SCORE_REQUIRES_RERANKER_MESSAGE
        )


def search_blocked(knowledge_base: KnowledgeBase) -> bool:
    """최소 점수 기본값이 있는데 쓸 리랭커가 없어 검색이 `search_unavailable`로 거부되는 상태인가.
    검색이 리랭커를 쓸 수 있는지는 리랭커 주소와 모델이 모두 적혀 있는지로 가른다."""
    no_reranker = knowledge_base.reranker_endpoint is None or knowledge_base.reranker_model is None
    return knowledge_base.min_score is not None and no_reranker
