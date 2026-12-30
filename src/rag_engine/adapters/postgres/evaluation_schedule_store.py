"""`EvaluationScheduleStore` 어댑터. 평가 일정의 표(`eval_schedules`)다(eval-screen 명세 "일정과
알림").
"""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Final
from uuid import UUID

import psycopg.errors
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.errors import EvaluationScheduleExistsError
from rag_engine.domain.evaluation_schedules import EvaluationSchedule

_COLUMNS: Final = tables.eval_schedules.c


def _schedule(row: sa.RowMapping) -> EvaluationSchedule:
    return EvaluationSchedule(
        id=row["id"],
        eval_set_id=row["eval_set_id"],
        knowledge_base_id=row["knowledge_base_id"],
        rerank=row["rerank"],
        schedule=row["schedule"],
        enabled=row["enabled"],
        next_run_at=row["next_run_at"],
        last_enabled_at=row["last_enabled_at"],
        drop_threshold=row["drop_threshold"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        judge=row["judge"],
    )


def _changeable(schedule: EvaluationSchedule) -> Mapping[str, object]:
    return {
        "rerank": schedule.rerank,
        "judge": schedule.judge,
        "schedule": schedule.schedule,
        "enabled": schedule.enabled,
        "next_run_at": schedule.next_run_at,
        "last_enabled_at": schedule.last_enabled_at,
        "drop_threshold": schedule.drop_threshold,
        "updated_at": schedule.updated_at,
    }


class PostgresEvaluationScheduleStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, schedule: EvaluationSchedule) -> None:
        try:
            await self._connection.execute(
                sa.insert(tables.eval_schedules).values(
                    id=schedule.id,
                    eval_set_id=schedule.eval_set_id,
                    knowledge_base_id=schedule.knowledge_base_id,
                    created_at=schedule.created_at,
                    **_changeable(schedule),
                )
            )
        except IntegrityError as error:
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise EvaluationScheduleExistsError("그 짝에 평가 일정이 이미 있다") from None
            raise

    async def lock(self, schedule_id: UUID) -> EvaluationSchedule | None:
        rows = await self._connection.execute(
            sa.select(tables.eval_schedules).where(_COLUMNS.id == schedule_id).with_for_update()
        )
        row = rows.mappings().one_or_none()
        return None if row is None else _schedule(row)

    async def update(self, schedule: EvaluationSchedule) -> None:
        await self._connection.execute(
            sa.update(tables.eval_schedules)
            .where(_COLUMNS.id == schedule.id)
            .values(dict(_changeable(schedule)))
        )

    async def set_next_run_at(self, schedule_id: UUID, next_run_at: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.eval_schedules)
            .where(_COLUMNS.id == schedule_id)
            .values(next_run_at=next_run_at)
        )

    async def delete(self, schedule_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.eval_schedules).where(_COLUMNS.id == schedule_id)
        )

    async def list_due(self, now: datetime) -> list[EvaluationSchedule]:
        return await self._read(
            sa.select(tables.eval_schedules)
            .where(_COLUMNS.enabled, _COLUMNS.next_run_at <= now)
            .order_by(_COLUMNS.next_run_at, _COLUMNS.id)
        )

    async def list_for_pairs(
        self, pairs: Collection[tuple[UUID, UUID]]
    ) -> list[EvaluationSchedule]:
        if not pairs:
            return []
        pair = sa.tuple_(_COLUMNS.eval_set_id, _COLUMNS.knowledge_base_id)
        return await self._read(sa.select(tables.eval_schedules).where(pair.in_(list(pairs))))

    async def _read(self, statement: sa.Select[tuple[object, ...]]) -> list[EvaluationSchedule]:
        rows = await self._connection.execute(statement)
        return [_schedule(row) for row in rows.mappings()]
