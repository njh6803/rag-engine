"""작업자가 평가를 돌릴 때 쓰는 것. 작업자의 조립(`IndexDocumentDeps`)과 평가 유스케이스가 함께
쓴다.
"""

from dataclasses import dataclass

from rag_engine.domain.ports import RerankerFor


@dataclass(frozen=True, slots=True)
class EvaluationTools:
    """`reranker_url`은 설치의 리랭커 서버 주소이고 없으면 `None`이다. `reranker_model`은
    지식베이스에 리랭커 모델이 없을 때 쓰는 설치의 모델이다. `candidates`는 설치의 검색 후보
    수다."""

    candidates: int
    reranker_url: str | None
    reranker_model: str
    reranker_for: RerankerFor
