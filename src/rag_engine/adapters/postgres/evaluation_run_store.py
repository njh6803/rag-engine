"""`EvaluationRunStore` 어댑터. 평가 실행과 질의 사본과 조각의 줄의 표(`eval_runs`,
`eval_run_queries`, `eval_run_hits`)다(eval-screen 명세 "데이터 모델과 마이그레이션", 티켓 09, 11).


실행을 읽을 때 사본에 든 질의의 수와 결과가 적힌 수를 함께 센다. 지표와 채점 재료, 기대 근거는
JSON 칸에 도메인의 값 모양 그대로 둔다.

판정(티켓 23)의 상태는 실행 행에, 판정값과 판정에서 뺀 표시는 조각의 줄에 있다. 판정의 진행과 참고
숫자는 줄에서 읽을 때 센다. 판정하는 줄은 평가할 수 있는 질의의 마지막 단계(리랭크를 쟀으면 리랭크
뒤, 아니면 합친 뒤) 위쪽 10개다.
"""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from pydantic import TypeAdapter
from sqlalchemy.dialects.postgresql import ARRAY, distinct_on
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.errors import ErrorCode, JudgeFailureCategory
from rag_engine.domain.evaluation_judgments import (
    ACTIVE_JUDGMENT_STATUSES,
    JUDGED_RANKS,
    JudgeIdentity,
    JudgmentCandidate,
    JudgmentStatus,
    JudgmentTally,
    RunJudgment,
)
from rag_engine.domain.evaluation_queries import (
    EvidenceKind,
    ExpectedEvidence,
    QueryStyle,
    TagPresence,
)
from rag_engine.domain.evaluation_runs import (
    ACTIVE_RUN_STATUSES,
    DeletionImpact,
    EvaluationRun,
    EvidenceAddition,
    MissingCandidate,
    NotStartedReason,
    QueryResult,
    QueueCounts,
    RerankScope,
    RunFilter,
    RunHit,
    RunMetrics,
    RunOutcome,
    RunOwner,
    RunPair,
    RunQuery,
    RunQueryFilter,
    RunSettings,
    RunStatus,
    ScoredQuery,
    StagePlace,
    Starter,
    StarterKind,
    TrendRun,
    UnevaluableEvidence,
)
from rag_engine.domain.evaluation_scores import MissCause, QueryScore, StageMetrics
from rag_engine.domain.identifiers import new_id

_RUNS: Final = tables.eval_runs.c
_QUERIES: Final = tables.eval_run_queries.c
_HITS: Final = tables.eval_run_hits.c

# 조각의 줄에 자리와 점수의 칸이 있는 단계. 칸의 이름이 `<단계>_rank`, `<단계>_score`다. 뒤의
# 단계부터 적어, 줄을 늘어놓을 때 앞에 둔다.
_PLACED_STAGES: Final = ("rerank", "fused", "keyword", "vector")
_FINISHED: Final = (
    RunStatus.COMPLETED.value,
    RunStatus.FAILED.value,
    RunStatus.CANCELLED.value,
    RunStatus.NOT_STARTED.value,
)

_EVIDENCE: Final = TypeAdapter(tuple[ExpectedEvidence, ...])
_UNEVALUABLE: Final = TypeAdapter(tuple[UnevaluableEvidence, ...])
_SCORES: Final = TypeAdapter(dict[str, QueryScore])
_METRICS: Final = TypeAdapter(RunMetrics)
_STAGES: Final = TypeAdapter(dict[str, StageMetrics])

_ACTIVE: Final = tuple(sorted(status.value for status in ACTIVE_RUN_STATUSES))
_JUDGING: Final = tuple(sorted(status.value for status in ACTIVE_JUDGMENT_STATUSES))


def _busy() -> sa.ColumnElement[bool]:
    """평가나 판정이 아직 끝나지 않은 실행의 조건."""
    return sa.or_(_RUNS.status.in_(_ACTIVE), _RUNS.judgment_status.in_(_JUDGING))


def _last_rank() -> sa.ColumnElement[int]:
    """마지막 단계의 순위. 리랭크를 잰 실행은 리랭크 뒤, 아니면 합친 뒤다."""
    return sa.case((_RUNS.rerank, _HITS.rerank_rank), else_=_HITS.fused_rank)


def _among(hit_ids: Collection[UUID]) -> sa.ColumnElement[bool]:
    """그 ID의 조각 줄. 한 실행의 줄은 psycopg의 바인드 파라미터 한도(65535)를 넘을 수 있어 배열
    하나로 보낸다."""
    return _HITS.id == sa.any_(sa.cast(list(hit_ids), ARRAY(sa.Uuid)))


def _judged_rows() -> list[sa.ColumnElement[bool]]:
    """판정하는 줄의 조건. `eval_runs`, `eval_run_queries`, `eval_run_hits`를 이은 질의에 쓴다."""
    return [_QUERIES.outcome != RunOutcome.UNEVALUABLE.value, _last_rank() <= JUDGED_RANKS]


def _is_candidate() -> sa.ColumnElement[bool]:
    """판정하는 줄 가운데 빠진 정답 후보인 것: 판정에서 빼지 않았고 기대 근거에 닿지 않았는데 LLM이
    관련 있다고 본 줄이거나, 이미 기대 근거에 추가한 줄이다. 추가한 줄은 다시 판정한 값과 상관없이
    남아 누가 언제 추가했는지를 보인다."""
    missing = sa.and_(
        _HITS.judgment_excluded.is_(False),
        _HITS.relevant.is_(True),
        sa.func.cardinality(_HITS.matched_evidence) == 0,
    )
    return sa.or_(_HITS.evidence_added_at.is_not(None), missing)


def _joined_hits[*Columns](statement: sa.Select[*Columns]) -> sa.Select[*Columns]:
    """조각의 줄을 읽는 질의에 그 질의의 사본과 실행을 잇는다."""
    return (
        statement.select_from(tables.eval_run_hits)
        .join(tables.eval_run_queries, _QUERIES.id == _HITS.run_query_id)
        .join(tables.eval_runs, _RUNS.id == _QUERIES.run_id)
    )


def _query_count(*conditions: sa.ColumnElement[bool]) -> sa.ScalarSelect[int]:
    return (
        sa.select(sa.func.count())
        .where(_QUERIES.run_id == _RUNS.id, *conditions)
        .correlate(tables.eval_runs)
        .scalar_subquery()
    )


def _runs() -> sa.Select[tuple[object, ...]]:
    return sa.select(
        tables.eval_runs,
        _query_count().label("query_count"),
        _query_count(_QUERIES.outcome.is_not(None)).label("measured_queries"),
    )


def _settings(row: sa.RowMapping) -> RunSettings | None:
    if row["index_version_id"] is None:
        return None
    return RunSettings(
        index_version_id=row["index_version_id"],
        index_version_number=row["index_version_number"],
        chunking=row["chunking"],
        embedding_model=row["embedding_model"],
        reranker_enabled=row["reranker_enabled"],
        reranker_model=row["reranker_model"],
        min_score=row["min_score"],
        candidates=row["candidates"],
    )


def _run(row: sa.RowMapping) -> EvaluationRun:
    return EvaluationRun(
        id=row["id"],
        eval_set_id=row["eval_set_id"],
        knowledge_base_id=row["knowledge_base_id"],
        status=RunStatus(row["status"]),
        rerank=row["rerank"],
        started_by=Starter(StarterKind(row["started_by_kind"]), row["started_by_name"]),
        requested_at=row["requested_at"],
        eval_set_name=row["eval_set_name"],
        knowledge_base_name=row["knowledge_base_name"],
        eval_set_modified_at=row["eval_set_modified_at"],
        eval_set_fingerprint=row["eval_set_fingerprint"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        cancelled_at=row["cancelled_at"],
        cancelled_by=None
        if row["cancelled_by_kind"] is None
        else Starter(StarterKind(row["cancelled_by_kind"]), row["cancelled_by_name"]),
        settings=_settings(row),
        changed_index_version_number=row["changed_index_version_number"],
        failure_code=None if row["failure_code"] is None else ErrorCode(row["failure_code"]),
        metrics=None if row["metrics"] is None else _METRICS.validate_python(row["metrics"]),
        query_count=row["query_count"],
        measured_count=row["measured_queries"],
        is_baseline=row["is_baseline"],
        baseline_set_at=row["baseline_set_at"],
        schedule_id=row["schedule_id"],
        not_started_reason=None
        if row["not_started_reason"] is None
        else NotStartedReason(row["not_started_reason"]),
        judge=row["judge"],
        judgment=_judgment(row),
    )


def _judgment(row: sa.RowMapping) -> RunJudgment:
    skip_reason = row["judgment_skip_reason"]
    failure = row["judgment_failure_code"]
    category = row["judgment_failure_category"]
    return RunJudgment(
        status=JudgmentStatus(row["judgment_status"]),
        job_id=row["judge_job_id"],
        skip_reason=None if skip_reason is None else ErrorCode(skip_reason),
        model=row["judge_model"],
        prompt_version=row["judge_prompt_version"],
        finished_at=row["judgment_finished_at"],
        failure_code=None if failure is None else ErrorCode(failure),
        failure_category=None if category is None else JudgeFailureCategory(category),
    )


def _candidate(row: sa.RowMapping) -> JudgmentCandidate:
    section = row["section_path"]
    return JudgmentCandidate(
        hit_id=row["hit_id"],
        query=row["query"],
        section=None if section is None else tuple(section),
        text=row["content"],
        document_group=row["group_id"],
        document_deleted=row["deleted"],
        relevant=row["relevant"],
    )


def _candidates():
    """조각의 줄마다 글과, 그 줄이 가리키는 문서의 지금 모습. 문서 행이 없으면 그룹이 비어
    있다."""
    documents, sources = tables.documents, tables.sources
    deleted = sa.func.coalesce(
        sa.or_(sources.c.deleted_at.is_not(None), documents.c.deleted_at.is_not(None)), sa.false()
    )
    return (
        sa.select(
            _HITS.id.label("hit_id"),
            _QUERIES.query,
            _HITS.section_path,
            _HITS.content,
            _HITS.relevant,
            documents.c.group_id,
            deleted.label("deleted"),
        )
        .select_from(tables.eval_run_hits)
        .join(tables.eval_run_queries, _QUERIES.id == _HITS.run_query_id)
        .join(tables.eval_runs, _RUNS.id == _QUERIES.run_id)
        .outerjoin(documents, documents.c.id == _HITS.document_id)
        .outerjoin(sources, sources.c.id == documents.c.source_id)
    )


def _result(row: sa.RowMapping) -> QueryResult | None:
    if row["outcome"] is None:
        return None
    return QueryResult(
        outcome=RunOutcome(row["outcome"]),
        unevaluable=_UNEVALUABLE.validate_python(row["unevaluable_evidence"] or ()),
        miss_cause=None if row["miss_cause"] is None else MissCause(row["miss_cause"]),
        scores=_SCORES.validate_python(row["stage_scores"] or {}),
    )


def _scored_result(row: sa.RowMapping) -> QueryResult | None:
    """견줄 때 쓰는 결과. 평가할 수 없게 한 근거와 떨어진 곳은 싣지 않는다."""
    if row["outcome"] is None:
        return None
    return QueryResult(
        outcome=RunOutcome(row["outcome"]),
        scores=_SCORES.validate_python(row["stage_scores"] or {}),
    )


def _run_query(row: sa.RowMapping) -> RunQuery:
    return RunQuery(
        id=row["id"],
        run_id=row["run_id"],
        query_id=row["query_id"],
        position=row["position"],
        query=row["query"],
        style=QueryStyle(row["style"]),
        tags=tuple(row["tags"]),
        evidence=_EVIDENCE.validate_python(row["evidence"]),
        fingerprint=row["fingerprint"],
        result=_result(row),
    )


def _hit_values(run_query_id: UUID, hit: RunHit) -> dict[str, object]:
    values: dict[str, object] = {
        "id": new_id(),
        "run_query_id": run_query_id,
        "document_id": hit.document_id,
        "source_name": hit.source,
        "document_key": hit.key,
        "document_name": hit.document_name,
        "section_path": None if hit.section is None else list(hit.section),
        "content": hit.text,
        "matched_evidence": list(hit.matched_evidence),
    }
    for stage in _PLACED_STAGES:
        place = hit.places.get(stage)
        values[f"{stage}_rank"] = None if place is None else place.rank
        values[f"{stage}_score"] = None if place is None else place.score
    return values


def _hit(row: sa.RowMapping) -> RunHit:
    section = row.get("section_path")
    return RunHit(
        document_id=row["document_id"],
        source=row["source_name"],
        key=row["document_key"],
        document_name=row["document_name"],
        section=None if section is None else tuple(section),
        text=row.get("content"),
        places={
            stage: StagePlace(row[f"{stage}_rank"], row[f"{stage}_score"])
            for stage in _PLACED_STAGES
            if row[f"{stage}_rank"] is not None
        },
        matched_evidence=tuple(row["matched_evidence"]),
    )


def _filtered(query_filter: RunQueryFilter) -> list[sa.ColumnElement[bool]]:
    conditions: list[sa.ColumnElement[bool]] = []
    if query_filter.outcome is not None:
        conditions.append(_QUERIES.outcome == query_filter.outcome.value)
    if query_filter.style is not None:
        conditions.append(_QUERIES.style == query_filter.style.value)
    if query_filter.tag is not None:
        conditions.append(sa.literal(query_filter.tag) == sa.any_(_QUERIES.tags))
    if query_filter.presence is TagPresence.UNTAGGED:
        conditions.append(sa.func.cardinality(_QUERIES.tags) == 0)
    if query_filter.miss_cause is not None:
        conditions.append(_QUERIES.miss_cause == query_filter.miss_cause.value)
    return conditions


def _later_than(run_id: UUID, after: UUID) -> sa.ColumnElement[bool]:
    """`after`의 사본보다 세트 안의 차례가 뒤인 것. 그런 사본이 그 실행에 없으면 아무것도 없다."""
    anchor = (
        sa.select(_QUERIES.position)
        .where(_QUERIES.run_id == run_id, _QUERIES.id == after)
        .scalar_subquery()
    )
    return sa.or_(
        _QUERIES.position > anchor, sa.and_(_QUERIES.position == anchor, _QUERIES.id > after)
    )


def _latest_by_schedule(statuses: Collection[RunStatus]) -> sa.Select[tuple[UUID]]:
    """켜진 일정마다, 그 일정으로 돌아 마지막으로 켠 뒤에 끝난 실행 가운데 그 상태의 가장 최근
    것."""
    runs, schedules = tables.eval_runs.alias("basis"), tables.eval_schedules
    return (
        sa.select(runs.c.id)
        .join(schedules, schedules.c.id == runs.c.schedule_id)
        .where(
            schedules.c.enabled,
            runs.c.status.in_([status.value for status in statuses]),
            runs.c.finished_at > schedules.c.last_enabled_at,
        )
        .ext(distinct_on(runs.c.schedule_id))
        .order_by(runs.c.schedule_id, runs.c.finished_at.desc(), runs.c.id.desc())
    )


def _expired(finished_before: datetime) -> list[sa.ColumnElement[bool]]:
    """보관 날수가 지나 지울 실행의 조건. 기준 실행과 짝마다 가장 최근에 끝까지 돈 실행은 남긴다.
    켜진 일정이 있으면 그 일정의 표시가 근거로 삼는 실행 둘(끝까지 돈 가장 최근 것, 끝까지 돌았거나
    실패한 가장 최근 것)도 남긴다(ADR 0036 이력 2026-12-24). 표시는 마지막으로 켠 뒤에 끝난 회차만
    보므로 근거도 그 가운데서 고른다."""
    runs = tables.eval_runs.alias("latest")
    latest = (
        sa.select(runs.c.id)
        .where(runs.c.status == RunStatus.COMPLETED.value)
        .ext(distinct_on(runs.c.eval_set_id, runs.c.knowledge_base_id))
        .order_by(
            runs.c.eval_set_id,
            runs.c.knowledge_base_id,
            runs.c.finished_at.desc(),
            runs.c.id.desc(),
        )
    )
    return [
        _RUNS.status.in_(_FINISHED),
        _RUNS.judgment_status.not_in(_JUDGING),
        _RUNS.finished_at <= finished_before,
        _RUNS.is_baseline.is_(False),
        _RUNS.id.not_in(latest),
        _RUNS.id.not_in(_latest_by_schedule((RunStatus.COMPLETED,))),
        _RUNS.id.not_in(_latest_by_schedule((RunStatus.COMPLETED, RunStatus.FAILED))),
    ]


def _in_pairs(pairs: Collection[tuple[UUID, UUID]]) -> sa.ColumnElement[bool]:
    return sa.tuple_(_RUNS.eval_set_id, _RUNS.knowledge_base_id).in_(list(pairs))


def _owned_by(
    owner: RunOwner,
    eval_set_id: sa.Column[UUID],
    knowledge_base_id: sa.Column[UUID],
) -> sa.ColumnElement[bool]:
    if owner.eval_set_id is not None:
        return eval_set_id == owner.eval_set_id
    return knowledge_base_id == owner.knowledge_base_id


class PostgresEvaluationRunStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, run: EvaluationRun, queries: Sequence[RunQuery]) -> None:
        await self._connection.execute(
            sa.insert(tables.eval_runs).values(
                id=run.id,
                eval_set_id=run.eval_set_id,
                knowledge_base_id=run.knowledge_base_id,
                status=run.status.value,
                eval_set_name=run.eval_set_name,
                knowledge_base_name=run.knowledge_base_name,
                eval_set_modified_at=run.eval_set_modified_at,
                eval_set_fingerprint=run.eval_set_fingerprint,
                rerank=run.rerank,
                started_by_kind=run.started_by.kind.value,
                started_by_name=run.started_by.name,
                requested_at=run.requested_at,
                schedule_id=run.schedule_id,
                judge=run.judge,
                finished_at=run.finished_at,
                failure_code=None if run.failure_code is None else run.failure_code.value,
                not_started_reason=None
                if run.not_started_reason is None
                else run.not_started_reason.value,
            )
        )
        if queries:
            await self._connection.execute(
                sa.insert(tables.eval_run_queries),
                [
                    {
                        "id": query.id,
                        "run_id": query.run_id,
                        "query_id": query.query_id,
                        "position": query.position,
                        "query": query.query,
                        "style": query.style.value,
                        "tags": list(query.tags),
                        "evidence": _EVIDENCE.dump_python(query.evidence, mode="json"),
                        "fingerprint": query.fingerprint,
                    }
                    for query in queries
                ],
            )

    async def get(self, run_id: UUID) -> EvaluationRun | None:
        found = await self._read(_runs().where(_RUNS.id == run_id))
        return found[0] if found else None

    async def lock(self, run_id: UUID) -> EvaluationRun | None:
        locked = await self._connection.execute(
            sa.select(_RUNS.id).where(_RUNS.id == run_id).with_for_update()
        )
        if locked.first() is None:
            return None
        return await self.get(run_id)

    async def list_recent(
        self, run_filter: RunFilter, limit: int, after: UUID | None
    ) -> list[EvaluationRun]:
        conditions: list[sa.ColumnElement[bool]] = []
        if run_filter.eval_set_id is not None:
            conditions.append(_RUNS.eval_set_id == run_filter.eval_set_id)
        if run_filter.knowledge_base_id is not None:
            conditions.append(_RUNS.knowledge_base_id == run_filter.knowledge_base_id)
        if run_filter.status is not None:
            conditions.append(_RUNS.status == run_filter.status.value)
        if after is not None:
            conditions.append(_RUNS.id < after)
        # 식별자가 UUIDv7이라 ID의 차례가 요청한 차례다.
        return await self._read(_runs().where(*conditions).order_by(_RUNS.id.desc()).limit(limit))

    async def list_queries(self, run_id: UUID) -> list[RunQuery]:
        rows = await self._connection.execute(
            sa.select(tables.eval_run_queries)
            .where(_QUERIES.run_id == run_id)
            .order_by(_QUERIES.position, _QUERIES.id)
        )
        return [_run_query(row) for row in rows.mappings()]

    async def count_document_only_evidence(self, run_id: UUID) -> int:
        item = sa.func.jsonb_array_elements(_QUERIES.evidence).table_valued("value").lateral()
        statement = (
            sa.select(sa.func.count())
            .select_from(tables.eval_run_queries.join(item, sa.true()))
            .where(
                _QUERIES.run_id == run_id,
                _QUERIES.outcome.is_distinct_from(RunOutcome.UNEVALUABLE.value),
                item.c.value.op("->>")("kind") == EvidenceKind.DOCUMENT.value,
            )
        )
        return (await self._connection.execute(statement)).scalar_one()

    async def list_query_tags(self, run_id: UUID) -> Sequence[str]:
        statement = (
            sa.select(sa.func.unnest(_QUERIES.tags)).where(_QUERIES.run_id == run_id).distinct()
        )
        return sorted(row[0] for row in await self._connection.execute(statement))

    async def count_missed_by_cause(self, run_id: UUID) -> Mapping[MissCause, int]:
        statement = (
            sa.select(_QUERIES.miss_cause, sa.func.count())
            .where(_QUERIES.run_id == run_id, _QUERIES.miss_cause.is_not(None))
            .group_by(_QUERIES.miss_cause)
        )
        rows = await self._connection.execute(statement)
        return {MissCause(cause): count for cause, count in rows}

    async def record_start(
        self,
        run_id: UUID,
        settings: RunSettings,
        now: datetime,
        *,
        eval_set_name: str,
        knowledge_base_name: str,
    ) -> None:
        await self._update(
            run_id,
            {
                "status": RunStatus.RUNNING.value,
                "started_at": now,
                "eval_set_name": eval_set_name,
                "knowledge_base_name": knowledge_base_name,
                "index_version_id": settings.index_version_id,
                "index_version_number": settings.index_version_number,
                "chunking": dict(settings.chunking),
                "embedding_model": settings.embedding_model,
                "reranker_enabled": settings.reranker_enabled,
                "reranker_model": settings.reranker_model,
                "min_score": settings.min_score,
                "candidates": settings.candidates,
            },
        )

    async def save_results(self, results: Mapping[UUID, QueryResult]) -> None:
        for query_id, result in results.items():
            await self._connection.execute(
                sa.update(tables.eval_run_queries)
                .where(_QUERIES.id == query_id)
                .values(
                    outcome=result.outcome.value,
                    unevaluable_evidence=_UNEVALUABLE.dump_python(result.unevaluable, mode="json"),
                    miss_cause=None if result.miss_cause is None else result.miss_cause.value,
                    stage_scores=_SCORES.dump_python(dict(result.scores), mode="json"),
                )
            )

    async def add_hits(self, run_query_id: UUID, hits: Sequence[RunHit]) -> None:
        if hits:
            await self._connection.execute(
                sa.insert(tables.eval_run_hits), [_hit_values(run_query_id, hit) for hit in hits]
            )

    async def get_query(self, run_id: UUID, run_query_id: UUID) -> RunQuery | None:
        rows = await self._connection.execute(
            sa.select(tables.eval_run_queries).where(
                _QUERIES.run_id == run_id, _QUERIES.id == run_query_id
            )
        )
        row = rows.mappings().one_or_none()
        return None if row is None else _run_query(row)

    async def list_query_page(
        self, run_id: UUID, query_filter: RunQueryFilter, limit: int, after: UUID | None
    ) -> list[RunQuery]:
        conditions = [_QUERIES.run_id == run_id, *_filtered(query_filter)]
        if after is not None:
            conditions.append(_later_than(run_id, after))
        rows = await self._connection.execute(
            sa.select(tables.eval_run_queries)
            .where(*conditions)
            .order_by(_QUERIES.position, _QUERIES.id)
            .limit(limit)
        )
        return [_run_query(row) for row in rows.mappings()]

    async def list_hits(self, run_query_id: UUID) -> list[RunHit]:
        ranks = [tables.eval_run_hits.c[f"{stage}_rank"] for stage in _PLACED_STAGES]
        rows = await self._connection.execute(
            sa.select(tables.eval_run_hits)
            .where(_HITS.run_query_id == run_query_id)
            .order_by(*(rank.asc().nulls_last() for rank in ranks), _HITS.id)
        )
        return [_hit(row) for row in rows.mappings()]

    async def list_reranked_top(self, run_id: UUID, rank_limit: int) -> dict[UUID, list[RunHit]]:
        columns = [
            column
            for column in tables.eval_run_hits.c
            if column.name not in ("content", "section_path")
        ]
        rows = await self._connection.execute(
            sa.select(*columns)
            .join(tables.eval_run_queries, _QUERIES.id == _HITS.run_query_id)
            .where(_QUERIES.run_id == run_id, _HITS.rerank_rank <= rank_limit)
            .order_by(_HITS.run_query_id, _HITS.rerank_rank)
        )
        found: dict[UUID, list[RunHit]] = {}
        for row in rows.mappings():
            found.setdefault(row["run_query_id"], []).append(_hit(row))
        return found

    async def erase_hit_texts(self, document_ids: Sequence[UUID]) -> None:
        if not document_ids:
            return
        erasable = sa.and_(
            _HITS.document_id.in_(document_ids),
            sa.or_(_HITS.content.is_not(None), _HITS.section_path.is_not(None)),
        )
        held = (
            sa.select(_QUERIES.run_id)
            .join(tables.eval_run_hits, _HITS.run_query_id == _QUERIES.id)
            .where(erasable)
        )
        await self._connection.execute(
            sa.select(_RUNS.id).where(_RUNS.id.in_(held)).order_by(_RUNS.id).with_for_update()
        )
        await self._connection.execute(
            sa.update(tables.eval_run_hits).where(erasable).values(content=None, section_path=None)
        )

    async def delete_expired(self, finished_before: datetime, limit: int) -> int:
        conditions = _expired(finished_before)
        ids = list(
            await self._connection.scalars(
                sa.select(_RUNS.id)
                .where(*conditions)
                .order_by(_RUNS.id)
                .limit(limit)
                .with_for_update()
            )
        )
        if not ids:
            return 0
        deleted = await self._connection.scalars(
            sa.delete(tables.eval_runs).where(_RUNS.id.in_(ids), *conditions).returning(_RUNS.id)
        )
        return len(deleted.all())

    async def complete(self, run_id: UUID, metrics: RunMetrics, now: datetime) -> None:
        await self._update(
            run_id,
            {
                "status": RunStatus.COMPLETED.value,
                "metrics": _METRICS.dump_python(metrics, mode="json"),
                "finished_at": now,
                "measured_count": _measured_of(run_id),
            },
        )

    async def fail(
        self,
        run_id: UUID,
        code: ErrorCode,
        now: datetime,
        *,
        changed_index_version_number: int | None = None,
    ) -> None:
        await self._update(
            run_id,
            {
                "status": RunStatus.FAILED.value,
                "failure_code": code.value,
                "finished_at": now,
                "measured_count": _measured_of(run_id),
                "changed_index_version_number": changed_index_version_number,
            },
        )

    async def cancel(self, run_id: UUID, by: Starter, now: datetime) -> None:
        await self._update(
            run_id,
            {
                "status": RunStatus.CANCELLED.value,
                "cancelled_by_kind": by.kind.value,
                "cancelled_by_name": by.name,
                "cancelled_at": now,
                "finished_at": now,
                "measured_count": _measured_of(run_id),
            },
        )

    async def delete(self, run_id: UUID) -> None:
        await self._connection.execute(sa.delete(tables.eval_runs).where(_RUNS.id == run_id))

    async def lock_by_schedule(self, schedule_id: UUID) -> None:
        await self._connection.execute(
            sa.select(_RUNS.id)
            .where(_RUNS.schedule_id == schedule_id)
            .order_by(_RUNS.id)
            .with_for_update()
        )

    async def lock_pair(self, eval_set_id: UUID, knowledge_base_id: UUID) -> None:
        await self._connection.execute(
            sa.select(_RUNS.id)
            .where(_in_pairs([(eval_set_id, knowledge_base_id)]))
            .order_by(_RUNS.id)
            .with_for_update()
        )

    async def set_baseline(self, run: EvaluationRun, now: datetime) -> None:
        # 짝에 기준이 둘이 되는 순간을 막는 고유 인덱스가 있어, 앞의 표시를 먼저 지운다.
        await self._connection.execute(
            sa.update(tables.eval_runs)
            .where(_in_pairs([(run.eval_set_id, run.knowledge_base_id)]), _RUNS.is_baseline)
            .values(is_baseline=False, baseline_set_at=None)
        )
        await self._update(run.id, {"is_baseline": True, "baseline_set_at": now})

    async def list_pairs(self) -> list[RunPair]:
        schedules = tables.eval_schedules.c
        found = sa.union_all(
            sa.select(
                _RUNS.eval_set_id,
                _RUNS.knowledge_base_id,
                sa.cast(_RUNS.id, sa.Text).label("item"),
                sa.true().label("is_run"),
            ),
            sa.select(
                schedules.eval_set_id,
                schedules.knowledge_base_id,
                sa.cast(schedules.id, sa.Text),
                sa.false(),
            ),
        ).subquery()
        pairs = (
            sa.select(
                found.c.eval_set_id,
                found.c.knowledge_base_id,
                # 식별자가 UUIDv7이라 가장 큰 ID가 가장 최근 것이다. 실행이 있는 짝은 가장 최근에
                # 요청한 실행으로, 일정만 있는 짝은 일정을 만든 때로 가린다.
                sa.func.coalesce(
                    sa.func.max(found.c.item).filter(found.c.is_run), sa.func.max(found.c.item)
                ).label("latest"),
            )
            .group_by(found.c.eval_set_id, found.c.knowledge_base_id)
            .subquery()
        )
        sets, bases = tables.eval_sets, tables.knowledge_bases
        query_count = (
            sa.select(sa.func.count())
            .where(tables.eval_queries.c.eval_set_id == pairs.c.eval_set_id)
            .correlate(pairs)
            .scalar_subquery()
        )
        rows = await self._connection.execute(
            sa.select(
                pairs.c.eval_set_id,
                pairs.c.knowledge_base_id,
                sets.c.name.label("eval_set_name"),
                bases.c.name.label("knowledge_base_name"),
                query_count.label("query_count"),
            )
            .select_from(
                pairs.join(sets, sets.c.id == pairs.c.eval_set_id).join(
                    bases, bases.c.id == pairs.c.knowledge_base_id
                )
            )
            .order_by(pairs.c.latest.desc())
        )
        return [RunPair(**row) for row in rows.mappings()]

    async def list_baselines(self, pairs: Collection[tuple[UUID, UUID]]) -> list[EvaluationRun]:
        if not pairs:
            return []
        return await self._read(_runs().where(_in_pairs(pairs), _RUNS.is_baseline))

    async def list_latest_completed(
        self, pairs: Collection[tuple[UUID, UUID]], *, scope: RerankScope = RerankScope.ANY
    ) -> list[EvaluationRun]:
        if not pairs:
            return []
        conditions = [_in_pairs(pairs), _RUNS.status == RunStatus.COMPLETED.value]
        if scope is not RerankScope.ANY:
            conditions.append(_RUNS.rerank.is_(scope is RerankScope.WITH_RERANK))
        # `_runs()`는 실행마다 질의 수를 센다. 짝의 끝난 실행을 모두 세지 않게 ID를 먼저 고른다.
        latest = (
            sa.select(_RUNS.id)
            .where(*conditions)
            .ext(distinct_on(_RUNS.eval_set_id, _RUNS.knowledge_base_id))
            .order_by(
                _RUNS.eval_set_id,
                _RUNS.knowledge_base_id,
                _RUNS.finished_at.desc(),
                _RUNS.id.desc(),
            )
            .correlate(None)
        )
        return await self._read(_runs().where(_RUNS.id.in_(latest)))

    async def list_trend_runs(
        self, pairs: Collection[tuple[UUID, UUID]], limit: int
    ) -> list[TrendRun]:
        if not pairs:
            return []
        # 짝마다 끝난 실행은 날수가 지날 때까지 남는다. 지표 요약(JSON)을 다 읽지 않게 ID를 먼저
        # 고른다. 식별자가 UUIDv7이라 큰 ID가 뒤에 요청한 것이다.
        ranked = (
            sa.select(
                _RUNS.id,
                sa.func.row_number()
                .over(
                    partition_by=(_RUNS.eval_set_id, _RUNS.knowledge_base_id),
                    order_by=_RUNS.id.desc(),
                )
                .label("place"),
            )
            .where(_in_pairs(pairs), _RUNS.status.not_in(_ACTIVE))
            .subquery()
        )
        rows = await self._connection.execute(
            sa.select(
                _RUNS.id,
                _RUNS.eval_set_id,
                _RUNS.knowledge_base_id,
                _RUNS.status,
                _RUNS.rerank,
                _RUNS.requested_at,
                _RUNS.started_at,
                _RUNS.metrics["stages"].label("stages"),
            )
            .where(_RUNS.id.in_(sa.select(ranked.c.id).where(ranked.c.place <= limit)))
            .order_by(_RUNS.id)
        )
        return [
            TrendRun(
                id=row["id"],
                eval_set_id=row["eval_set_id"],
                knowledge_base_id=row["knowledge_base_id"],
                status=RunStatus(row["status"]),
                rerank=row["rerank"],
                requested_at=row["requested_at"],
                started_at=row["started_at"],
                stages={} if row["stages"] is None else _STAGES.validate_python(row["stages"]),
            )
            for row in rows.mappings()
        ]

    async def list_active(self, pairs: Collection[tuple[UUID, UUID]]) -> list[EvaluationRun]:
        if not pairs:
            return []
        return await self._read(
            _runs().where(_in_pairs(pairs), _RUNS.status.in_(_ACTIVE)).order_by(_RUNS.id)
        )

    async def list_latest_scheduled(self, statuses: Collection[RunStatus]) -> list[EvaluationRun]:
        latest = _latest_by_schedule(statuses).correlate(None)
        return await self._read(_runs().where(_RUNS.id.in_(latest)))

    async def list_scored_queries(self, run_ids: Collection[UUID]) -> dict[UUID, list[ScoredQuery]]:
        # 실행 스물이면 수만 행이다. 한 번에 받으면 행을 푸는 동안 이벤트 루프가 멈추므로
        # 실행마다 나눠 읽는다. 그 사이에 다른 요청이 처리된다.
        found: dict[UUID, list[ScoredQuery]] = {}
        for run_id in run_ids:
            rows = await self._connection.execute(
                sa.select(
                    _QUERIES.id,
                    _QUERIES.fingerprint,
                    _QUERIES.outcome,
                    _QUERIES.stage_scores,
                )
                .where(_QUERIES.run_id == run_id)
                .order_by(_QUERIES.position, _QUERIES.id)
            )
            scored = [
                ScoredQuery(row["id"], row["fingerprint"], _scored_result(row))
                for row in rows.mappings()
            ]
            if scored:
                found[run_id] = scored
        return found

    async def count_waiting_ahead(self, run: EvaluationRun) -> int:
        # 실행과 판정 작업의 식별자는 UUIDv7이라 서로 견주면 만든 차례다.
        evaluations = await self._count(_RUNS.status == RunStatus.QUEUED.value, _RUNS.id < run.id)
        judgments = await self._count(
            _RUNS.judgment_status == JudgmentStatus.QUEUED.value, _RUNS.judge_job_id < run.id
        )
        return evaluations + judgments

    async def list_running(self) -> list[EvaluationRun]:
        return await self._read(
            _runs()
            .where(
                sa.or_(
                    _RUNS.status == RunStatus.RUNNING.value,
                    _RUNS.judgment_status == JudgmentStatus.RUNNING.value,
                )
            )
            .order_by(_RUNS.id)
        )

    async def count_queue(self) -> QueueCounts:
        running = await self._count(_RUNS.status == RunStatus.RUNNING.value)
        running += await self._count(_RUNS.judgment_status == JudgmentStatus.RUNNING.value)
        waiting = await self._count(_RUNS.status == RunStatus.QUEUED.value)
        waiting += await self._count(_RUNS.judgment_status == JudgmentStatus.QUEUED.value)
        return QueueCounts(running=running, waiting=waiting)

    async def queue_judgment(self, run_id: UUID, job_id: UUID, identity: JudgeIdentity) -> None:
        await self._update(
            run_id,
            {
                "judgment_status": JudgmentStatus.QUEUED.value,
                "judge_job_id": job_id,
                "judge_model": identity.model,
                "judge_prompt_version": identity.prompt_version,
                "judgment_skip_reason": None,
                "judgment_failure_code": None,
                "judgment_failure_category": None,
                "judgment_finished_at": None,
            },
        )

    async def clear_verdicts(self, run_id: UUID) -> None:
        await self._connection.execute(
            sa.update(tables.eval_run_hits)
            .where(
                _HITS.run_query_id.in_(sa.select(_QUERIES.id).where(_QUERIES.run_id == run_id)),
                sa.or_(_HITS.relevant.is_not(None), _HITS.judgment_excluded),
            )
            .values(relevant=None, judgment_excluded=False)
        )

    async def skip_judgment(self, run_id: UUID, reason: ErrorCode) -> None:
        await self._update(
            run_id,
            {
                "judgment_status": JudgmentStatus.SKIPPED.value,
                "judgment_skip_reason": reason.value,
            },
        )

    async def start_judgment(self, run_id: UUID) -> None:
        await self._update(run_id, {"judgment_status": JudgmentStatus.RUNNING.value})

    async def finish_judgment(
        self,
        run_id: UUID,
        status: JudgmentStatus,
        now: datetime,
        *,
        code: ErrorCode | None = None,
        category: JudgeFailureCategory | None = None,
    ) -> None:
        await self._update(
            run_id,
            {
                "judgment_status": status.value,
                "judgment_finished_at": now,
                "judgment_failure_code": None if code is None else code.value,
                "judgment_failure_category": None if category is None else category.value,
            },
        )

    async def cancel_judgment(self, run_id: UUID, now: datetime) -> None:
        await self._update(
            run_id,
            {
                "judgment_status": JudgmentStatus.CANCELLED.value,
                "judge_job_id": None,
                "judgment_finished_at": now,
            },
        )

    async def list_judgment_candidates(self, run_id: UUID) -> list[JudgmentCandidate]:
        rows = await self._connection.execute(
            _candidates()
            .where(_QUERIES.run_id == run_id, *_judged_rows())
            .order_by(_QUERIES.position, _QUERIES.id, _last_rank())
        )
        return [_candidate(row) for row in rows.mappings()]

    async def read_judgment_candidates(self, hit_ids: Collection[UUID]) -> list[JudgmentCandidate]:
        if not hit_ids:
            return []
        rows = await self._connection.execute(_candidates().where(_among(hit_ids)))
        return [_candidate(row) for row in rows.mappings()]

    async def set_verdicts(self, verdicts: Mapping[UUID, bool]) -> None:
        for relevant in (True, False):
            # 줄의 ID 순으로 고쳐, 같은 줄들을 함께 고치는 작업 단위와 서로 기다리지 않게 한다.
            ids = sorted(hit_id for hit_id, value in verdicts.items() if value is relevant)
            if ids:
                await self._connection.execute(
                    sa.update(tables.eval_run_hits).where(_among(ids)).values(relevant=relevant)
                )

    async def mark_judgment_exclusions(
        self, excluded: Collection[UUID], included: Collection[UUID] = ()
    ) -> None:
        for flag, ids in ((True, excluded), (False, included)):
            if ids:
                await self._connection.execute(
                    sa.update(tables.eval_run_hits)
                    .where(_among(sorted(ids)), _HITS.judgment_excluded.is_not(flag))
                    .values(judgment_excluded=flag)
                )

    async def count_verdicts(self, run_id: UUID) -> int:
        statement = (
            sa.select(sa.func.count())
            .select_from(tables.eval_run_hits)
            .join(tables.eval_run_queries, _QUERIES.id == _HITS.run_query_id)
            .where(_QUERIES.run_id == run_id, _HITS.relevant.is_not(None))
        )
        return (await self._connection.execute(statement)).scalar_one()

    async def judgment_tallies(self, run_ids: Collection[UUID]) -> dict[UUID, JudgmentTally]:
        if not run_ids:
            return {}
        # 판정에서 뺀 조각은 진행과 참고 숫자에 세지 않는다. 후보의 수는 목록과 같은 조건이다.
        counted = _HITS.judgment_excluded.is_(False)
        judged = sa.and_(counted, _HITS.relevant.is_not(None))
        reached = sa.and_(judged, sa.func.cardinality(_HITS.matched_evidence) > 0)
        rows = await self._connection.execute(
            sa.select(
                _QUERIES.run_id,
                sa.func.count()
                .filter(counted, sa.or_(_HITS.content.is_not(None), judged))
                .label("total"),
                sa.func.count().filter(judged).label("judged"),
                sa.func.count().filter(counted, _HITS.relevant.is_(True)).label("relevant"),
                sa.func.count().filter(reached).label("reached"),
                sa.func.count()
                .filter(sa.and_(reached, _HITS.relevant.is_(True)))
                .label("reached_relevant"),
                sa.func.count().filter(_is_candidate()).label("candidates"),
            )
            .select_from(tables.eval_run_hits)
            .join(tables.eval_run_queries, _QUERIES.id == _HITS.run_query_id)
            .join(tables.eval_runs, _RUNS.id == _QUERIES.run_id)
            .where(
                _QUERIES.run_id.in_(run_ids),
                *_judged_rows(),
            )
            .group_by(_QUERIES.run_id)
        )
        return {
            row["run_id"]: JudgmentTally(
                total=row["total"],
                judged=row["judged"],
                relevant=row["relevant"],
                reached=row["reached"],
                reached_relevant=row["reached_relevant"],
                candidates=row["candidates"],
            )
            for row in rows.mappings()
        }

    async def list_candidates(
        self, run_id: UUID, query_filter: RunQueryFilter, limit: int, after: UUID | None
    ) -> list[MissingCandidate]:
        order = (_last_rank(), _QUERIES.position, _QUERIES.id)
        conditions = [_QUERIES.run_id == run_id, *_filtered(query_filter)]
        if after is not None:
            found = await self._connection.execute(
                _joined_hits(
                    sa.select(_last_rank().label("rank"), _QUERIES.position, _QUERIES.id)
                ).where(_QUERIES.run_id == run_id, _HITS.id == after)
            )
            anchor = found.mappings().one_or_none()
            if anchor is None or anchor["rank"] is None:
                return []
            values = (anchor["rank"], anchor["position"], anchor["id"])
            conditions.append(sa.tuple_(*order) > sa.tuple_(*(sa.literal(v) for v in values)))
        return await self._candidates(conditions, order, limit)

    async def get_candidate(self, run_id: UUID, hit_id: UUID) -> MissingCandidate | None:
        found = await self._candidates(
            [_QUERIES.run_id == run_id, _HITS.id == hit_id], (_HITS.id,), 1
        )
        return found[0] if found else None

    async def mark_evidence_added(self, hit_id: UUID, addition: EvidenceAddition) -> None:
        await self._connection.execute(
            sa.update(tables.eval_run_hits)
            .where(_HITS.id == hit_id)
            .values(
                evidence_added_at=addition.at,
                evidence_added_by_kind=addition.by.kind.value,
                evidence_added_by_name=addition.by.name,
            )
        )

    async def _candidates(
        self,
        conditions: Sequence[sa.ColumnElement[bool]],
        order: Sequence[sa.ColumnElement[int]],
        limit: int,
    ) -> list[MissingCandidate]:
        found = await self._connection.execute(
            _joined_hits(sa.select(tables.eval_run_hits, _RUNS.rerank))
            .where(
                *conditions,
                *_judged_rows(),
                _is_candidate(),
                # 부르는 쪽이 상태를 읽은 뒤에 다시 판정을 걸 수 있어 같은 조회가 상태를 본다.
                _RUNS.judgment_status == JudgmentStatus.COMPLETED.value,
            )
            .order_by(*order)
            .limit(limit)
        )
        hits = found.mappings().all()
        if not hits:
            return []
        rows = await self._connection.execute(
            sa.select(tables.eval_run_queries).where(
                _QUERIES.id.in_({row["run_query_id"] for row in hits})
            )
        )
        queries = {row["id"]: _run_query(row) for row in rows.mappings()}
        return [
            MissingCandidate(
                hit_id=row["id"],
                hit=_hit(row),
                query=queries[row["run_query_id"]],
                stage="rerank" if row["rerank"] else "fused",
                added=None
                if row["evidence_added_at"] is None
                else EvidenceAddition(
                    row["evidence_added_at"],
                    Starter(
                        StarterKind(row["evidence_added_by_kind"]), row["evidence_added_by_name"]
                    ),
                ),
            )
            # 두 조회 사이에 실행이 삭제되면 질의의 사본이 함께 없어진다. 그 줄은 내지 않는다.
            for row in hits
            if row["run_query_id"] in queries
        ]

    async def lock_for_deletion(self, owner: RunOwner) -> list[EvaluationRun]:
        schedules = tables.eval_schedules.c
        await self._connection.execute(
            sa.select(schedules.id)
            .where(_owned_by(owner, schedules.eval_set_id, schedules.knowledge_base_id))
            .order_by(schedules.id)
            .with_for_update()
        )
        await self._connection.execute(
            sa.select(_RUNS.id)
            .where(_owned_by(owner, _RUNS.eval_set_id, _RUNS.knowledge_base_id))
            .order_by(_RUNS.id)
            .with_for_update()
        )
        return await self._busy_runs(owner)

    async def deletion_impact(self, owner: RunOwner) -> DeletionImpact:
        baseline = _RUNS.is_baseline
        runs = (
            await self._connection.execute(
                sa.select(
                    sa.func.count(),
                    sa.func.count().filter(baseline),
                    sa.func.max(_RUNS.started_at).filter(baseline),
                ).where(_owned_by(owner, _RUNS.eval_set_id, _RUNS.knowledge_base_id))
            )
        ).one()
        schedules = tables.eval_schedules.c
        scheduled = (
            await self._connection.execute(
                sa.select(sa.func.count(), sa.func.max(schedules.schedule)).where(
                    _owned_by(owner, schedules.eval_set_id, schedules.knowledge_base_id)
                )
            )
        ).one()
        blocking = await self._busy_runs(owner)
        return DeletionImpact(
            run_count=runs[0],
            baseline_count=runs[1],
            baseline_started_at=runs[2] if runs[1] == 1 else None,
            schedule_count=scheduled[0],
            schedule_cron=scheduled[1] if scheduled[0] == 1 else None,
            blocking=tuple(blocking),
            judgment_tallies=await self.judgment_tallies(
                [run.id for run in blocking if run.judgment.active]
            ),
        )

    async def _busy_runs(self, owner: RunOwner) -> list[EvaluationRun]:
        return await self._read(
            _runs()
            .where(_owned_by(owner, _RUNS.eval_set_id, _RUNS.knowledge_base_id), _busy())
            .order_by(_RUNS.id)
        )

    async def _count(self, *conditions: sa.ColumnElement[bool]) -> int:
        statement = sa.select(sa.func.count()).select_from(tables.eval_runs).where(*conditions)
        return (await self._connection.execute(statement)).scalar_one()

    async def _read(self, statement: sa.Select[tuple[object, ...]]) -> list[EvaluationRun]:
        rows = await self._connection.execute(statement)
        return [_run(row) for row in rows.mappings()]

    async def _update(self, run_id: UUID, values: dict[str, object]) -> None:
        await self._connection.execute(
            sa.update(tables.eval_runs).where(_RUNS.id == run_id).values(values)
        )


def _measured_of(run_id: UUID) -> sa.ScalarSelect[int]:
    return (
        sa.select(sa.func.count())
        .where(_QUERIES.run_id == run_id, _QUERIES.outcome.is_not(None))
        .scalar_subquery()
    )
