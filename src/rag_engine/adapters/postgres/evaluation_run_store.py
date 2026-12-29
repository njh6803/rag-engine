"""`EvaluationRunStore` 어댑터. 평가 실행과 질의 사본의 표(`eval_runs`, `eval_run_queries`)다
(eval-screen 명세 "데이터 모델과 마이그레이션", 티켓 09).

실행을 읽을 때 사본에 든 질의의 수와 결과가 적힌 수를 함께 센다. 지표와 채점 재료, 기대 근거는
JSON 칸에 도메인의 값 모양 그대로 둔다.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence, QueryStyle
from rag_engine.domain.evaluation_runs import (
    ACTIVE_RUN_STATUSES,
    DeletionImpact,
    EvaluationRun,
    QueryResult,
    QueueCounts,
    RunFilter,
    RunMetrics,
    RunOutcome,
    RunOwner,
    RunQuery,
    RunSettings,
    RunStatus,
    Starter,
    StarterKind,
    UnevaluableEvidence,
)
from rag_engine.domain.evaluation_scores import MissCause, QueryScore

_RUNS: Final = tables.eval_runs.c
_QUERIES: Final = tables.eval_run_queries.c

_EVIDENCE: Final = TypeAdapter(tuple[ExpectedEvidence, ...])
_UNEVALUABLE: Final = TypeAdapter(tuple[UnevaluableEvidence, ...])
_SCORES: Final = TypeAdapter(dict[str, QueryScore])
_METRICS: Final = TypeAdapter(RunMetrics)

_ACTIVE: Final = tuple(sorted(status.value for status in ACTIVE_RUN_STATUSES))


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

    async def has_document_only_evidence(self, run_id: UUID) -> bool:
        document_only = [{"kind": EvidenceKind.DOCUMENT.value}]
        statement = sa.select(
            sa.exists().where(_QUERIES.run_id == run_id, _QUERIES.evidence.contains(document_only))
        )
        return bool((await self._connection.execute(statement)).scalar_one())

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

    async def count_waiting_ahead(self, run: EvaluationRun) -> int:
        return await self._count(_RUNS.status == RunStatus.QUEUED.value, _RUNS.id < run.id)

    async def list_running(self) -> list[EvaluationRun]:
        return await self._read(
            _runs().where(_RUNS.status == RunStatus.RUNNING.value).order_by(_RUNS.id)
        )

    async def count_queue(self) -> QueueCounts:
        return QueueCounts(
            running=await self._count(_RUNS.status == RunStatus.RUNNING.value),
            waiting=await self._count(_RUNS.status == RunStatus.QUEUED.value),
        )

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
        return await self._active(owner)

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
        return DeletionImpact(
            run_count=runs[0],
            baseline_count=runs[1],
            baseline_started_at=runs[2] if runs[1] == 1 else None,
            schedule_count=scheduled[0],
            schedule_cron=scheduled[1] if scheduled[0] == 1 else None,
            blocking=tuple(await self._active(owner)),
        )

    async def _active(self, owner: RunOwner) -> list[EvaluationRun]:
        return await self._read(
            _runs()
            .where(
                _owned_by(owner, _RUNS.eval_set_id, _RUNS.knowledge_base_id),
                _RUNS.status.in_(_ACTIVE),
            )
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
