"""순위를 정해 둔 끝난 평가 실행을 만드는 시험 도우미(eval-screen 티켓 12). 작업자를 돌리지 않고
저장소 포트로 실행과 질의 사본과 결과와 지표를 넣는다. 순위를 시험이 정해야 오르내림과 순위의
갈래를 확인할 수 있다. 세트와 지식베이스의 행은 진짜가 있어야 한다.
"""

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

from tests.records import NOW
from tests.support.evaluation_run_world import STARTER
from tests.support.pipeline import Pipeline

from rag_engine.app.eval_metrics import aggregate
from rag_engine.domain.entities import KnowledgeBase
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_queries import QueryStyle
from rag_engine.domain.evaluation_runs import (
    EvaluationRun,
    NotStartedReason,
    QueryResult,
    RunMetrics,
    RunOutcome,
    RunQuery,
    RunSettings,
    RunStatus,
    Starter,
    StarterKind,
    set_fingerprint,
)
from rag_engine.domain.evaluation_scores import MissCause, QueryScore
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork

INDEX_VERSION_ID = UUID("01900000-0000-7000-8000-000000000001")


@dataclass(frozen=True, slots=True)
class Seeded:
    """실행에 넣을 질의 하나. `key`가 같으면 같은 질의(같은 지문)다. `rank`는 모든 단계에서 기대
    근거에 처음 닿은 순위이고 `None`이면 못 찾은 것이다. `ranks`에 적은 단계만 다르게 한다."""

    key: str
    rank: int | None = 1
    ranks: Mapping[str, int | None] = field(default_factory=dict[str, int | None])
    unevaluable: bool = False
    miss_cause: MissCause | None = None
    style: QueryStyle = QueryStyle.SENTENCE
    tags: tuple[str, ...] = ()


def fingerprint_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def settings(
    *,
    index_version_id: UUID = INDEX_VERSION_ID,
    index_version_number: int = 1,
    chunking: Mapping[str, str | int] | None = None,
    embedding_model: str = "test-embedding",
    reranker_enabled: bool = False,
    reranker_model: str | None = None,
    min_score: float | None = None,
    candidates: int = 50,
) -> RunSettings:
    return RunSettings(
        index_version_id=index_version_id,
        index_version_number=index_version_number,
        chunking=chunking or {"strategy": "recursive", "max_tokens": 400, "overlap_tokens": 40},
        embedding_model=embedding_model,
        reranker_enabled=reranker_enabled,
        reranker_model=reranker_model,
        min_score=min_score,
        candidates=candidates,
    )


def _score(rank: int | None) -> QueryScore:
    found = rank is not None
    return QueryScore(
        first_rank=rank,
        reached=1 if found else 0,
        expected=1,
        ndcg=0.0 if rank is None else 1 / math.log2(rank + 1),
        ndcg_truncated=False,
        expected_document_chunks=1 if found else 0,
    )


def _result(query: Seeded, stages: Sequence[str]) -> QueryResult:
    if query.unevaluable:
        return QueryResult(RunOutcome.UNEVALUABLE)
    scores = {stage: _score(query.ranks.get(stage, query.rank)) for stage in stages}
    found = scores[stages[-1]].first_rank is not None
    return QueryResult(
        RunOutcome.FOUND if found else RunOutcome.MISSED,
        miss_cause=None if found else query.miss_cause,
        scores=scores,
    )


def _metrics(results: Sequence[QueryResult], stages: Sequence[str]) -> RunMetrics:
    measured = {
        stage: aggregate([result.scores[stage] for result in results if stage in result.scores])
        for stage in stages
    }
    return RunMetrics(
        stages={stage: found for stage, found in measured.items() if found is not None},
        styles={},
        tags={},
    )


async def seed_run(
    pipeline: Pipeline,
    set_id: UUID,
    queries: Sequence[Seeded],
    *,
    knowledge_base: KnowledgeBase | None = None,
    rerank: bool = False,
    run_settings: RunSettings | None = None,
    status: RunStatus = RunStatus.COMPLETED,
    at: datetime = NOW,
    took: timedelta = timedelta(seconds=60),
    set_modified_at: datetime = NOW,
    schedule_id: UUID | None = None,
) -> UUID:
    """`pipeline`의 지식베이스(따로 주면 그것)에 `insert_run`으로 실행 하나를 넣는다."""
    base = knowledge_base or pipeline.knowledge_base
    return await insert_run(
        pipeline.unit_of_work,
        set_id,
        (base.id, base.name),
        queries,
        rerank=rerank,
        run_settings=run_settings,
        status=status,
        at=at,
        took=took,
        set_modified_at=set_modified_at,
        schedule_id=schedule_id,
    )


async def insert_run(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    knowledge_base: tuple[UUID, str],
    queries: Sequence[Seeded],
    *,
    rerank: bool = False,
    run_settings: RunSettings | None = None,
    status: RunStatus = RunStatus.COMPLETED,
    at: datetime = NOW,
    took: timedelta = timedelta(seconds=60),
    set_modified_at: datetime = NOW,
    schedule_id: UUID | None = None,
) -> UUID:
    """`at`에 요청하고 시작해 `took` 뒤에 끝난 실행 하나를 넣고 실행의 UUID를 낸다. `status`가
    대기 중이면 요청만, 도는 중이면 시작까지만 적는다. 실패와 취소됨은 시작한 뒤에 끝낸 것이고,
    시작하지 않음은 시작하지 못한 회차라 질의의 사본이 없다."""
    knowledge_base_id, knowledge_base_name = knowledge_base
    run_id = new_id()
    copies = [
        RunQuery(
            id=new_id(),
            run_id=run_id,
            query_id=new_id(),
            position=position,
            query=query.key,
            style=query.style,
            tags=query.tags,
            evidence=(),
            fingerprint=fingerprint_of(query.key),
        )
        for position, query in enumerate(queries, start=1)
    ]
    stages = ["vector", "keyword", "fused", *(["rerank"] if rerank else [])]
    async with unit_of_work.begin() as transaction:
        evaluation_set = await transaction.evaluation_sets.get(set_id)
        assert evaluation_set is not None
        store = transaction.evaluation_runs
        await store.add(
            EvaluationRun(
                id=run_id,
                eval_set_id=set_id,
                knowledge_base_id=knowledge_base_id,
                rerank=rerank,
                started_by=STARTER
                if schedule_id is None
                else Starter(StarterKind.SCHEDULE, "0 3 * * 1"),
                schedule_id=schedule_id,
                requested_at=at,
                eval_set_name=evaluation_set.name,
                knowledge_base_name=knowledge_base_name,
                eval_set_modified_at=set_modified_at,
                eval_set_fingerprint=set_fingerprint(copy.fingerprint for copy in copies),
                status=RunStatus.NOT_STARTED
                if status is RunStatus.NOT_STARTED
                else RunStatus.QUEUED,
                not_started_reason=NotStartedReason.QUEUED
                if status is RunStatus.NOT_STARTED
                else None,
                finished_at=at if status is RunStatus.NOT_STARTED else None,
            ),
            [] if status is RunStatus.NOT_STARTED else copies,
        )
        if status in (RunStatus.QUEUED, RunStatus.NOT_STARTED):
            return run_id
        await store.record_start(
            run_id,
            run_settings or settings(),
            at,
            eval_set_name=evaluation_set.name,
            knowledge_base_name=knowledge_base_name,
        )
        if status is RunStatus.RUNNING:
            return run_id
        if status is RunStatus.FAILED:
            await store.fail(run_id, ErrorCode.WORKER_LOST, at + took)
            return run_id
        if status is RunStatus.CANCELLED:
            await store.cancel(run_id, STARTER, at + took)
            return run_id
        assert status is RunStatus.COMPLETED
        results = [_result(query, stages) for query in queries]
        await store.save_results(
            {copy.id: result for copy, result in zip(copies, results, strict=True)}
        )
        await store.complete(run_id, _metrics(results, stages), at + took)
    return run_id
