"""백업 예약의 목록(backup-upgrade 명세 "관리 API"의 `list_backup_schedules`).

예약마다 그 예약이 만든 다 된 백업의 수(`backup_count`)와 가장 최근 기록(`last_backup`)을 함께 낸다.
기록은 그 예약의 다 된 백업과 실패 기록이고, 실패 기록을 쓰지 못해 옵션 칸에 표시를 적고 실패로 닫힌
그 예약의 작업도 실패 기록처럼 그 줄기의 시각으로 센다. 만드는 중인 파일과 대기 중인 작업은 들지
않는다.

어느 백업이 어느 예약의 것인지는 이름이 아니라 백업 파일의 머리 정보(실패 기록은 그 칸)에 적힌
예약의 ID로 가른다. 지운 예약과 같은 이름으로 새 예약을 만들어도 옛 예약의 백업을 새 예약의 것으로
세지 않는다. 머리 정보는 파일의 앞머리만 읽고, 꼬리가 그 예약의 이름인 파일만 읽는다. 예약의 백업은
늘 그 꼬리로 만들어지기 때문이다. 읽지 못한 파일은 그 예약의 것으로 세지 않고 목록을 실패시키지
않는다.

같은 줄기의 다 된 백업과 실패 기록은 시작 시각이 같으므로 다 된 백업을 더 최근으로 본다.
파일 시스템 호출은 스레드로 넘겨 이벤트 루프를 막지 않는다.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from rag_engine.app.backup_stems import stem_of
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFolderError,
    BackupJobOptions,
    BackupShape,
)
from rag_engine.domain.entities import Job
from rag_engine.domain.ports import BackupFolder, UnitOfWork


class BackupOutcome(StrEnum):
    """예약의 가장 최근 기록의 결과. 다 됐거나 실패했다."""

    COMPLETE = "complete"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class LastBackup:
    started_at: datetime
    status: BackupOutcome


@dataclass(frozen=True, slots=True)
class BackupScheduleSummary:
    """목록의 줄 하나. `last_backup`은 그 예약의 기록이 없으면 `None`이다."""

    schedule: BackupSchedule
    backup_count: int
    last_backup: LastBackup | None


@dataclass(frozen=True, slots=True)
class _Record:
    started_at: datetime
    outcome: BackupOutcome

    @property
    def order(self) -> tuple[datetime, int]:
        """시작 시각이 같으면 다 된 백업이 더 최근이다."""
        return self.started_at, 1 if self.outcome is BackupOutcome.COMPLETE else 0


async def list_backup_schedules(
    unit_of_work: UnitOfWork, folder: BackupFolder
) -> list[BackupScheduleSummary]:
    """예약을 이름의 차례로 낸다. 쪽을 나누지 않는다. 폴더를 훑지 못하면 `BackupFolderError`다."""
    async with unit_of_work.begin() as transaction:
        schedules = await transaction.backup_schedules.list_all()
        unrecorded = await transaction.jobs.list_unrecorded_backup_failures(
            [schedule.id for schedule in schedules]
        )
    if not schedules:
        return []
    entries = await asyncio.to_thread(folder.scan)
    summaries: list[BackupScheduleSummary] = []
    for schedule in schedules:
        owned = await asyncio.to_thread(_owned_records, folder, schedule, entries)
        records = [*owned.records, *_unrecorded_records(unrecorded, schedule)]
        latest = max(records, key=lambda record: record.order, default=None)
        summaries.append(
            BackupScheduleSummary(
                schedule=schedule,
                backup_count=owned.complete_count,
                last_backup=None
                if latest is None
                else LastBackup(started_at=latest.started_at, status=latest.outcome),
            )
        )
    return summaries


@dataclass(frozen=True, slots=True)
class _Owned:
    complete_count: int
    records: list[_Record]


def _owned_records(
    folder: BackupFolder, schedule: BackupSchedule, entries: list[BackupEntry]
) -> _Owned:
    """폴더의 다 된 백업과 실패 기록 가운데 그 예약의 것. 꼬리가 예약의 이름인 파일만 열어 본다."""
    complete_count = 0
    records: list[_Record] = []
    for entry in entries:
        if entry.stem.schedule_name != schedule.name:
            continue
        if entry.shape is BackupShape.BACKUP and _header_names(folder, entry, schedule):
            complete_count += 1
            records.append(_Record(entry.stem.started_at, BackupOutcome.COMPLETE))
        elif entry.shape is BackupShape.FAILED and _failure_names(folder, entry, schedule):
            records.append(_Record(entry.stem.started_at, BackupOutcome.FAILED))
    return _Owned(complete_count, records)


def _header_names(folder: BackupFolder, entry: BackupEntry, schedule: BackupSchedule) -> bool:
    """다 된 백업의 머리 정보에 적힌 예약의 ID가 이 예약의 것인가. 읽지 못하면 아니다."""
    try:
        header = folder.read_header(entry.stem)
    except BackupFolderError:
        return False
    return header is not None and header.schedule_id == schedule.id


def _failure_names(folder: BackupFolder, entry: BackupEntry, schedule: BackupSchedule) -> bool:
    """실패 기록에 적힌 예약의 ID가 이 예약의 것인가. 읽지 못하면 아니다."""
    try:
        detail = folder.read_failure(entry.stem)
    except BackupFolderError:
        return False
    return detail is not None and detail.schedule_id == schedule.id


def _unrecorded_records(jobs: list[Job], schedule: BackupSchedule) -> list[_Record]:
    """기록을 쓰지 못한 채 실패로 닫힌 그 예약의 작업. 시각은 옵션 칸에 적힌 줄기의 것이다."""
    records: list[_Record] = []
    for job in jobs:
        try:
            options = BackupJobOptions.from_mapping(job.options)
        except ValueError:
            continue
        stem = stem_of(options)
        if stem is not None and options.schedule_id == schedule.id:
            records.append(_Record(stem.started_at, BackupOutcome.FAILED))
    return records
