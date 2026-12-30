"""실행의 질의 사본을 채점하는 계산(eval-screen 티켓 11, 12, 명세 "평가 실행"과 "비교").

작업자가 실행을 끝낼 때와 두 실행을 견줄 때 같은 계산을 쓴다. 견줄 때는 함께 든 질의만으로 지표를
다시 낸다. 최소 점수로 거른 뒤의 참고 단계는 질의마다의 채점 재료를 저장하지 않으므로, 저장한
조각의 줄에서 그때마다 다시 만든다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Final
from uuid import UUID

from rag_engine.app.eval_metrics import TOP_K, aggregate, is_from_expected_document, score_query
from rag_engine.app.eval_stages import Stage
from rag_engine.domain.eval_set import (
    DocumentEvidence,
    Expectation,
    PageEvidence,
    PassageEvidence,
)
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence
from rag_engine.domain.evaluation_runs import (
    MIN_SCORE_STAGE,
    QueryResult,
    RunHit,
    RunOutcome,
    RunQuery,
)
from rag_engine.domain.evaluation_scores import QueryScore, StageMetrics
from rag_engine.domain.ports import Transaction

# 단계의 차례. 뒤의 것일수록 검색의 뒤 단계다.
STAGE_ORDER: Final = (*(stage.value for stage in Stage), MIN_SCORE_STAGE)


def expectation(evidence: ExpectedEvidence) -> Expectation:
    if evidence.kind is EvidenceKind.PASSAGE and evidence.passage is not None:
        return PassageEvidence(evidence.source, evidence.key, evidence.passage)
    if evidence.kind is EvidenceKind.PAGE and evidence.page is not None:
        return PageEvidence(evidence.source, evidence.key, evidence.page)
    return DocumentEvidence(evidence.source, evidence.key)


async def min_score_scores(
    transaction: Transaction, run_id: UUID, min_score: float, queries: Sequence[RunQuery]
) -> dict[UUID, QueryScore]:
    """최소 점수로 거른 뒤의 참고 단계의 채점 재료를 질의 사본의 UUID마다 낸다. 리랭크 뒤 위쪽
    10개의 줄에서 점수가 실행에 적은 최소 점수 이상인 것만 남긴다. 평가할 수 없는 질의는 없다."""
    tops = await transaction.evaluation_runs.list_reranked_top(run_id, TOP_K)
    return {
        query.id: _filtered_score(query, tops.get(query.id, []), min_score)
        for query in queries
        if query.result is not None and query.result.outcome is not RunOutcome.UNEVALUABLE
    }


def _filtered_score(query: RunQuery, top: Sequence[RunHit], min_score: float) -> QueryScore:
    expected = [expectation(evidence) for evidence in query.evidence]
    kept = [hit for hit in top if hit.places[Stage.RERANK.value].score >= min_score]
    return score_query(
        [frozenset(hit.matched_evidence) for hit in kept],
        expected=len(expected),
        from_expected_document=[
            is_from_expected_document(expected, (hit.source, hit.key)) for hit in kept
        ],
    )


def with_filtered(result: QueryResult, filtered: QueryScore | None) -> QueryResult:
    """저장하지 않는 참고 단계의 채점 재료를 지표를 낼 때만 결과에 더한다."""
    if filtered is None:
        return result
    return replace(result, scores={**result.scores, MIN_SCORE_STAGE: filtered})


def stage_metrics(results: Sequence[QueryResult]) -> dict[str, StageMetrics]:
    """결과들의 단계별 지표. 그 단계의 점수가 있는 결과가 없는 단계는 들지 않는다."""
    scores: Mapping[str, list[QueryScore]] = {
        stage: [result.scores[stage] for result in results if stage in result.scores]
        for stage in STAGE_ORDER
    }
    return {
        stage: metrics
        for stage, found in scores.items()
        if (metrics := aggregate(found)) is not None
    }
