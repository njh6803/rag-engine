"""평가의 채점 값(티켓 search-eval 04, eval-screen 09, 명세 "지표와 놓친 질의").

계산은 `app/eval_metrics.py`와 `app/eval_misses.py`가 하고, 여기에는 결과의 모양만 둔다. 평가 실행은
질의마다 단계별 채점 재료(`QueryScore`)를 저장하고 지표의 요약(`StageMetrics`)을 실행에 적으므로,
저장소 포트가 이 값을 주고받는다.
"""

from dataclasses import dataclass
from enum import StrEnum


class MissCause(StrEnum):
    """놓친 질의가 검색 흐름의 어디에서 떨어졌는지(탈락 지점)."""

    NO_MATCHING_CHUNK = "no_matching_chunk"
    NOT_IN_CANDIDATES = "not_in_candidates"
    LOST_IN_FUSION = "lost_in_fusion"
    LOST_IN_RERANK = "lost_in_rerank"


@dataclass(frozen=True, slots=True)
class QueryScore:
    """질의 하나의 단계 점수. `first_rank`는 상위 10개 안에서 처음 닿은 순위이고 없으면
    `None`이다. `reached`는 상위 10개가 닿은 서로 다른 기대 근거의 수다.
    `expected_document_chunks`는 상위 10개 가운데 기대 근거의 문서에서 나온 조각의 수다."""

    first_rank: int | None
    reached: int
    expected: int
    ndcg: float
    ndcg_truncated: bool
    expected_document_chunks: int


@dataclass(frozen=True, slots=True)
class StageMetrics:
    """질의 목록과 단계 하나의 지표. 질의 수가 0인 줄은 만들지 않는다."""

    queries: int
    hit_at_1: float
    hit_at_3: float
    hit_at_5: float
    hit_at_10: float
    mrr: float
    recall: float
    ndcg_at_10: float
    ndcg_truncated: int
    expected_document_ratio_at_10: float
