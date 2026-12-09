"""`BackupScheduleStore` 어댑터. 백업 예약의 표(`backup_schedules`)다(backup-upgrade 명세 "데이터
모델과 스키마").

끊긴 백업을 닫는 쪽이 예약의 이름을 읽는 몫만 있다. 예약을 만들고 고치고 지우는 몫은 백업 예약을
다루는 티켓이 이 클래스에 더한다.
"""

from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables


class PostgresBackupScheduleStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def name_of(self, schedule_id: UUID) -> str | None:
        name: str | None = await self._connection.scalar(
            sa.select(tables.backup_schedules.c.name).where(
                tables.backup_schedules.c.id == schedule_id
            )
        )
        return name

    async def name_if_enabled(self, schedule_id: UUID) -> str | None:
        schedules = tables.backup_schedules
        name: str | None = await self._connection.scalar(
            sa.select(schedules.c.name).where(schedules.c.id == schedule_id, schedules.c.enabled)
        )
        return name
