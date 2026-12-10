"""예약이 만드는 백업과 보관 정리의 시험이 함께 쓰는 도우미(backup-upgrade 티켓 11).

백업 예약을 테스트 데이터베이스에 세우고, 백업 폴더에 예약이 만든 것처럼 머리 정보를 적은 다 된
백업과 실패 기록을 놓고, `backup` 작업 행을 읽는다.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import STARTED, write_backup
from tests.support.schedule_sources import EVERY_HOUR

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import (
    BackupFailureRecord,
    BackupHeader,
    BackupStem,
    BackupTrigger,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork


async def add_backup_schedule(
    unit_of_work: UnitOfWork,
    name: str,
    *,
    schedule: str = EVERY_HOUR,
    retention: int = 7,
    enabled: bool = True,
    next_run_at: datetime | None,
) -> BackupSchedule:
    """예약 하나를 표에 넣는다. 다음 실행 시각은 시험이 적는다."""
    created = BackupSchedule(
        id=new_id(),
        name=name,
        schedule=schedule,
        retention=retention,
        enabled=enabled,
        next_run_at=next_run_at,
        created_at=STARTED,
        updated_at=STARTED,
    )
    async with unit_of_work.begin() as transaction:
        await transaction.backup_schedules.add(created)
    return created


async def schedule_named(unit_of_work: UnitOfWork, name: str) -> BackupSchedule:
    async with unit_of_work.begin() as transaction:
        found = [
            item for item in await transaction.backup_schedules.list_all() if item.name == name
        ]
    assert len(found) == 1
    return found[0]


@dataclass(frozen=True, slots=True)
class BackupJobRow:
    id: UUID
    status: str
    options: dict[str, object]
    request_id: UUID


async def backup_job_rows(engine: AsyncEngine) -> list[BackupJobRow]:
    """`backup` 작업 행을 만든 차례대로 읽는다."""
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT id, status, options, request_id FROM jobs WHERE kind = 'backup' ORDER BY id"
            )
        )
        return [BackupJobRow(row.id, row.status, row.options, row.request_id) for row in rows]


async def close_backup_jobs(engine: AsyncEngine, *, status: str = "succeeded") -> None:
    """들어 있는 `backup` 작업을 모두 닫는다. 앞 백업이 끝난 것을 흉내 낸다."""
    async with engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE jobs SET status = :status, finished_at = now(), leased_until = NULL"
                " WHERE kind = 'backup'"
            ),
            {"status": status},
        )


def scheduled_stem(schedule: BackupSchedule, started_at: datetime) -> BackupStem:
    return BackupStem(started_at, schedule.name)


def put_scheduled_backup(
    folder: LocalBackupFolder,
    root: Path,
    schedule: BackupSchedule,
    started_at: datetime,
    *,
    schedule_id: UUID | None = None,
    extra: int = 0,
) -> BackupStem:
    """그 예약이 `started_at`에 만든 것처럼 다 된 백업 하나를 놓는다. 머리 정보의 예약 ID를
    `schedule_id`로 바꿔 다른 예약이 만든 같은 이름의 백업을 흉내 낼 수 있다."""
    stem = scheduled_stem(schedule, started_at)
    header = BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=started_at,
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=schedule.id if schedule_id is None else schedule_id,
        schedule_name=schedule.name,
        job_id=new_id(),
    )
    write_backup(root / stem.backup_name, header.to_json(), extra=extra)
    assert folder.read_header(stem) == header
    return stem


def put_manual_backup(
    folder: LocalBackupFolder, root: Path, tail: str, started_at: datetime
) -> BackupStem:
    """'지금 백업'(`now`)이나 명령(`command`)이 만든 것처럼 다 된 백업 하나를 놓는다."""
    stem = BackupStem(started_at, tail)
    header = BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=None,
        job_id=new_id(),
    )
    write_backup(root / stem.backup_name, header.to_json())
    assert folder.read_header(stem) == header
    return stem


def put_failure_record(
    folder: LocalBackupFolder,
    schedule: BackupSchedule,
    started_at: datetime,
    *,
    schedule_id: UUID | None = None,
    blank_id: bool = False,
) -> BackupStem:
    """그 예약이 `started_at`에 만들려다 실패한 실패 기록 하나를 놓는다. `blank_id`는 예약의 ID가 빈
    기록(작업 행 없이 남은 `.partial`을 치운 기록)이다."""
    stem = scheduled_stem(schedule, started_at)
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=started_at,
        finished_at=started_at + timedelta(seconds=5),
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=None if blank_id else (schedule.id if schedule_id is None else schedule_id),
        schedule_name=schedule.name,
        job_id=None if blank_id else new_id(),
        code="dump_failed",
    )
    placement = folder.put_failure(stem, record)
    assert placement.placed
    return stem
