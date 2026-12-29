"""`EvaluationSetStore` 어댑터. 평가 세트의 표(`eval_sets`)다(eval-screen 명세 "데이터 모델과
마이그레이션").
"""

from datetime import datetime
from typing import Final
from uuid import UUID

import psycopg.errors
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.errors import EvaluationSetNameTakenError
from rag_engine.domain.evaluation_runs import RunStatus
from rag_engine.domain.evaluation_sets import EvaluationSet

_COLUMNS: Final = tables.eval_sets.c
_NAME_TAKEN_MESSAGE: Final = "같은 이름의 평가 세트가 이미 있다"


def _evaluation_set(row: sa.RowMapping) -> EvaluationSet:
    return EvaluationSet(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        modified_at=row["modified_at"],
        created_at=row["created_at"],
    )


def _evaluated(set_id: UUID) -> tuple[sa.ColumnElement[bool], ...]:
    """그 세트의 실행 가운데 대기 중이거나 한 번이라도 돌기 시작한 것. 일정의 회차가 시작하지 못하고
    남긴 실행은 들지 않는다."""
    runs = tables.eval_runs.c
    return (
        runs.eval_set_id == set_id,
        sa.or_(runs.started_at.is_not(None), runs.status == RunStatus.QUEUED.value),
    )


class PostgresEvaluationSetStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add(self, evaluation_set: EvaluationSet) -> None:
        await self._write(
            sa.insert(tables.eval_sets).values(
                id=evaluation_set.id,
                name=evaluation_set.name,
                description=evaluation_set.description,
                modified_at=evaluation_set.modified_at,
                created_at=evaluation_set.created_at,
            )
        )

    async def get(self, set_id: UUID) -> EvaluationSet | None:
        return await self._read(sa.select(tables.eval_sets).where(_COLUMNS.id == set_id))

    async def list_recent(self, limit: int, after: UUID | None) -> list[EvaluationSet]:
        # 식별자가 UUIDv7이라 ID의 차례가 만든 차례다.
        query = sa.select(tables.eval_sets).order_by(_COLUMNS.id.desc()).limit(limit)
        if after is not None:
            query = query.where(_COLUMNS.id < after)
        rows = await self._connection.execute(query)
        return [_evaluation_set(row) for row in rows.mappings()]

    async def lock(self, set_id: UUID) -> EvaluationSet | None:
        return await self._read(
            sa.select(tables.eval_sets).where(_COLUMNS.id == set_id).with_for_update()
        )

    async def lock_shared(self, set_id: UUID) -> EvaluationSet | None:
        return await self._read(
            sa.select(tables.eval_sets).where(_COLUMNS.id == set_id).with_for_update(read=True)
        )

    async def find_last_evaluated_knowledge_base(self, set_id: UUID) -> UUID | None:
        runs = tables.eval_runs.c
        statement = (
            sa.select(runs.knowledge_base_id)
            .where(*_evaluated(set_id))
            .order_by(runs.requested_at.desc(), runs.id.desc())
            .limit(1)
        )
        return (await self._connection.execute(statement)).scalar_one_or_none()

    async def list_evaluated_knowledge_bases(self, set_id: UUID) -> list[UUID]:
        statement = (
            sa.select(tables.eval_runs.c.knowledge_base_id).where(*_evaluated(set_id)).distinct()
        )
        return list((await self._connection.execute(statement)).scalars())

    async def count(self) -> int:
        statement = sa.select(sa.func.count()).select_from(tables.eval_sets)
        return (await self._connection.execute(statement)).scalar_one()

    async def update(self, evaluation_set: EvaluationSet) -> None:
        await self._write(
            sa.update(tables.eval_sets)
            .where(_COLUMNS.id == evaluation_set.id)
            .values(name=evaluation_set.name, description=evaluation_set.description)
        )

    async def delete(self, set_id: UUID) -> None:
        await self._connection.execute(sa.delete(tables.eval_sets).where(_COLUMNS.id == set_id))

    async def touch(self, set_id: UUID, modified_at: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.eval_sets).where(_COLUMNS.id == set_id).values(modified_at=modified_at)
        )

    async def _read(self, statement: sa.Select[tuple[object, ...]]) -> EvaluationSet | None:
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        return None if row is None else _evaluation_set(row)

    async def _write(self, statement: sa.Insert | sa.Update) -> None:
        try:
            await self._connection.execute(statement)
        except IntegrityError as error:
            # 이 표의 유일 제약은 기본 키와 이름 둘이고 기본 키는 새로 만든 UUID라 겹치지 않는다.
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise EvaluationSetNameTakenError(_NAME_TAKEN_MESSAGE) from None
            raise
