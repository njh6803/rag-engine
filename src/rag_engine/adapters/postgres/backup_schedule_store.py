"""`BackupScheduleStore` 어댑터. 백업 예약의 표(`backup_schedules`)다(backup-upgrade 명세 "데이터
모델과 스키마").

관리 API가 예약을 만들고 보고 고치고 지우고, 끊긴 백업을 닫는 쪽이 예약의 이름을 읽는다.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Final
from uuid import UUID

import psycopg.errors
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.errors import BackupScheduleNameTakenError

_COLUMNS: Final = tables.backup_schedules.c


def _schedule(row: sa.RowMapping) -> BackupSchedule:
    return BackupSchedule(
        id=row["id"],
        name=row["name"],
        schedule=row["schedule"],
        retention=row["retention"],
        enabled=row["enabled"],
        next_run_at=row["next_run_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _values(schedule: BackupSchedule) -> Mapping[str, object]:
    return {
        "id": schedule.id,
        "name": schedule.name,
        "schedule": schedule.schedule,
        "retention": schedule.retention,
        "enabled": schedule.enabled,
        "next_run_at": schedule.next_run_at,
        "created_at": schedule.created_at,
        "updated_at": schedule.updated_at,
    }


class PostgresBackupScheduleStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def name_of(self, schedule_id: UUID) -> str | None:
        name: str | None = await self._connection.scalar(
            sa.select(_COLUMNS.name).where(_COLUMNS.id == schedule_id)
        )
        return name

    async def name_if_enabled(self, schedule_id: UUID) -> str | None:
        name: str | None = await self._connection.scalar(
            sa.select(_COLUMNS.name).where(_COLUMNS.id == schedule_id, _COLUMNS.enabled)
        )
        return name

    async def lock_enabled(self, schedule_id: UUID) -> BackupSchedule | None:
        # 키를 건드리지 않는 잠금은 예약을 끄거나 고치는 요청의 `FOR UPDATE`, 삭제, 같은 예약의 다른
        # 정리와 서로 부딪친다. 그래서 이 트랜잭션이 끝날 때까지 그 요청들이 기다린다.
        return await self._read(
            sa.select(tables.backup_schedules)
            .where(_COLUMNS.id == schedule_id, _COLUMNS.enabled)
            .with_for_update(key_share=True)
        )

    async def lock_due(self, now: datetime) -> list[BackupSchedule]:
        # 예약을 끄거나 고치는 요청이 `FOR UPDATE`로 잡은 행은 건너뛴다. 이 잠금은 키를 건드리지
        # 않는 잠금이라 그 요청과는 서로 부딪치고, 다른 일정 확인과도 부딪쳐 한 예약이 한 번만 돈다.
        rows = await self._connection.execute(
            sa.select(tables.backup_schedules)
            .where(_COLUMNS.enabled, _COLUMNS.next_run_at <= now)
            .order_by(_COLUMNS.next_run_at, sa.collate(_COLUMNS.name, "C"))
            .with_for_update(key_share=True, skip_locked=True)
        )
        return [_schedule(row) for row in rows.mappings()]

    async def set_next_run_at(self, schedule_id: UUID, next_run_at: datetime) -> bool:
        written = await self._connection.execute(
            sa.update(tables.backup_schedules)
            .where(_COLUMNS.id == schedule_id, _COLUMNS.enabled)
            .values(next_run_at=next_run_at)
            .returning(_COLUMNS.id)
        )
        return written.first() is not None

    async def list_all(self) -> list[BackupSchedule]:
        # 이름은 글자 코드 순서("C" 정렬)로 가른다. 데이터베이스의 기본 정렬은 구두점을 건너뛰어
        # `a-c`와 `ab`의 차례가 기계마다 달라질 수 있다.
        rows = await self._connection.execute(
            sa.select(tables.backup_schedules).order_by(sa.collate(_COLUMNS.name, "C"))
        )
        return [_schedule(row) for row in rows.mappings()]

    async def lock_by_name(self, name: str) -> BackupSchedule | None:
        return await self._read(
            sa.select(tables.backup_schedules).where(_COLUMNS.name == name).with_for_update()
        )

    async def _read(self, statement: sa.Select[tuple[object, ...]]) -> BackupSchedule | None:
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        return None if row is None else _schedule(row)

    async def add(self, schedule: BackupSchedule) -> None:
        try:
            await self._connection.execute(
                sa.insert(tables.backup_schedules).values(**_values(schedule))
            )
        except IntegrityError as error:
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise BackupScheduleNameTakenError("같은 이름의 백업 예약이 이미 있다") from None
            raise

    async def update(self, schedule: BackupSchedule) -> None:
        await self._connection.execute(
            sa.update(tables.backup_schedules)
            .where(_COLUMNS.id == schedule.id)
            .values(
                schedule=schedule.schedule,
                retention=schedule.retention,
                enabled=schedule.enabled,
                next_run_at=schedule.next_run_at,
                updated_at=schedule.updated_at,
            )
        )

    async def delete(self, schedule_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.backup_schedules).where(_COLUMNS.id == schedule_id)
        )
