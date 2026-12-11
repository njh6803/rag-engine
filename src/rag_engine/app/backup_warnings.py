"""백업 경고를 세는 유스케이스(backup-upgrade 명세 "백업 경고", 스토리 29, 30, 31).

경고는 세 종류이고 낼 때의 차례도 이 차례다.

- `latest_failed`(위험): 켜진 예약마다 본다. 꼬리가 그 예약의 이름인 다 된 백업과 그 예약의 ID가
  적힌 실패 기록 가운데 가장 최근 것이 실패 기록이면 그 예약의 줄이 뜬다. 같은 줄기의 다 된 백업과
  실패 기록은 시작 시각이 같으므로 다 된 백업을 더 최근으로 본다. 다 된 백업은 머리 정보를 읽지
  않고 꼬리로만 가린다. 실패 기록을 쓰지 못한 채 실패로 닫힌 그 예약의 작업도 실패 기록처럼 견줌에
  든다. 시각은 옵션 칸에 적힌 줄기의 것이다.
- `missed`(위험): 켜진 예약의 다음 실행 시각이 30분 넘게 지났는데 도는 백업 작업이 없거나, 켜진
  예약이 넣은 백업 작업이 넣은 때부터 30분 넘게 대기 중일 때 뜬다. 한 줄로 뜨고 가장 오래 밀린
  예약의 이름과 밀린 시각, 더 밀린 예약의 수를 싣는다.
- `none_enabled`(경고): 켜진 예약이 하나도 없는 동안 뜬다.

폴더를 훑지 못하면 `latest_failed`가 모두 빠지고 나머지는 그대로 센다. 기록을 쓰지 못한 작업도 다 된
백업과 견줄 수 없어, 견줄 것 없이 가장 최근이 되어 거짓 경고가 뜨는 것을 막는다. 경고를 세는 일
때문에 대시보드가 실패하지 않게 하려는 것이다. 폴더를 먼저 쓸 수 있는지는 서버가 뜰 때 본다.
파일 시스템 호출은 스레드로 넘겨 이벤트 루프를 막지 않는다.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

from rag_engine.app.backup_stems import stem_of
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFolderError,
    BackupJobOptions,
    BackupShape,
    job_error_code,
)
from rag_engine.domain.entities import Job, JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import BackupFolder, UnitOfWork

# 제때 돌지 않은 예약의 문턱. 일정 확인의 주기(5초)와 앞 백업을 기다리는 시간보다 넉넉하게 잡은
# 값이다. 설정으로 열지 않는다(명세 "설정").
MISSED_THRESHOLD: Final = timedelta(minutes=30)


class WarningKind(StrEnum):
    """경고의 종류 셋. 낼 때의 차례도 이 차례다."""

    LATEST_FAILED = "latest_failed"
    MISSED = "missed"
    NONE_ENABLED = "none_enabled"


@dataclass(frozen=True, slots=True)
class BackupWarning:
    """경고 하나. 빈 값은 `None`이다. `schedule_name`과 `at`은 `none_enabled`에서 비고, `code`는
    `latest_failed`에만, `required_bytes`와 `free_bytes`는 자리가 모자라 실패했고 필요한 자리를 알
    때의 `latest_failed`에만, `more`는 `missed`에만 있다. `at`은 실패한 백업을 시작한 시각이나 밀린
    시각이다(UTC)."""

    kind: WarningKind
    schedule_name: str | None = None
    at: datetime | None = None
    code: ErrorCode | None = None
    required_bytes: int | None = None
    free_bytes: int | None = None
    more: int | None = None


async def read_backup_warnings(
    unit_of_work: UnitOfWork, folder: BackupFolder, now: datetime
) -> list[BackupWarning]:
    """지금의 백업 경고를 차례대로 낸다. 경고가 없으면 빈 목록이다."""
    async with unit_of_work.begin() as transaction:
        schedules = await transaction.backup_schedules.list_all()
        enabled = [schedule for schedule in schedules if schedule.enabled]
        active = await transaction.jobs.find_active_backup()
        unrecorded = await transaction.jobs.list_unrecorded_backup_failures(
            [schedule.id for schedule in enabled]
        )
    if not enabled:
        return [BackupWarning(WarningKind.NONE_ENABLED)]
    entries = await _scan(folder)
    warnings = (
        []
        if entries is None
        else [
            warning
            for schedule in enabled
            if (warning := await _latest_failed(folder, schedule, entries, unrecorded)) is not None
        ]
    )
    missed = _missed(enabled, active, now)
    if missed is not None:
        warnings.append(missed)
    return warnings


async def _scan(folder: BackupFolder) -> list[BackupEntry] | None:
    """폴더의 파일 목록. 폴더를 훑지 못하면 `None`이다."""
    try:
        return await asyncio.to_thread(folder.scan)
    except BackupFolderError:
        return None


@dataclass(frozen=True, slots=True)
class _Record:
    """견줌에 드는 기록 하나. 다 된 백업(`warning`이 `None`)이거나 실패 기록(그 실패의 경고)이다."""

    started_at: datetime
    warning: BackupWarning | None

    @property
    def order(self) -> tuple[datetime, int]:
        """시작 시각이 같으면 다 된 백업이 더 최근이다."""
        return self.started_at, 0 if self.warning is not None else 1


async def _latest_failed(
    folder: BackupFolder,
    schedule: BackupSchedule,
    entries: list[BackupEntry],
    unrecorded: list[Job],
) -> BackupWarning | None:
    """그 예약의 가장 최근 기록이 실패이면 그 경고를, 아니면 `None`을 낸다."""
    records = [
        *await asyncio.to_thread(_folder_records, folder, schedule, entries),
        *_unrecorded_records(unrecorded, schedule),
    ]
    latest = max(records, key=lambda record: record.order, default=None)
    return None if latest is None else latest.warning


def _folder_records(
    folder: BackupFolder, schedule: BackupSchedule, entries: list[BackupEntry]
) -> list[_Record]:
    """폴더의 다 된 백업과 실패 기록 가운데 그 예약의 것. 꼬리가 예약의 이름인 파일만 본다. 예약의
    ID가 다르거나 빈 실패 기록과 읽지 못한 기록은 들지 않는다."""
    records: list[_Record] = []
    for entry in entries:
        if entry.stem.schedule_name != schedule.name:
            continue
        if entry.shape is BackupShape.BACKUP:
            records.append(_Record(entry.stem.started_at, warning=None))
        elif entry.shape is BackupShape.FAILED:
            try:
                detail = folder.read_failure(entry.stem)
            except BackupFolderError:
                continue
            if detail is None or detail.schedule_id != schedule.id:
                continue
            warning = BackupWarning(
                WarningKind.LATEST_FAILED,
                schedule_name=schedule.name,
                at=entry.stem.started_at,
                code=job_error_code(detail.code),
                required_bytes=detail.required_bytes,
                free_bytes=detail.free_bytes,
            )
            records.append(_Record(entry.stem.started_at, warning=warning))
    return records


def _unrecorded_records(jobs: list[Job], schedule: BackupSchedule) -> list[_Record]:
    """기록을 쓰지 못한 채 실패로 닫힌 그 예약의 작업. 시각은 옵션 칸에 적힌 줄기의 것이다. 경고의
    `code`는 작업 행의 실패 코드이고 두 크기는 빈 값이다."""
    records: list[_Record] = []
    for job in jobs:
        try:
            options = BackupJobOptions.from_mapping(job.options)
        except ValueError:
            continue
        stem = stem_of(options)
        if stem is None or options.schedule_id != schedule.id:
            continue
        warning = BackupWarning(
            WarningKind.LATEST_FAILED,
            schedule_name=schedule.name,
            at=stem.started_at,
            code=job.last_error_code or ErrorCode.INTERNAL_ERROR,
        )
        records.append(_Record(stem.started_at, warning=warning))
    return records


def _missed(
    enabled: list[BackupSchedule], active: Job | None, now: datetime
) -> BackupWarning | None:
    """제때 시작되지 않은 켜진 예약을 한 줄로 모은다. 예약마다 밀린 시각은 첫째 조건이면 지난 다음
    실행 시각, 둘째 조건이면 작업을 넣은 때이고, 한 예약이 둘 다이면 이른 쪽이다."""
    overdue: dict[str, datetime] = {}
    if active is None or active.status is not JobStatus.RUNNING:
        for schedule in enabled:
            due = schedule.next_run_at
            if due is not None and now - due > MISSED_THRESHOLD:
                overdue[schedule.name] = due
    if active is not None and active.status is JobStatus.QUEUED:
        waiting = _waiting_since(enabled, active, now)
        if waiting is not None:
            name, queued_at = waiting
            overdue[name] = min(queued_at, overdue.get(name, queued_at))
    if not overdue:
        return None
    name, at = min(overdue.items(), key=lambda item: (item[1], item[0]))
    return BackupWarning(WarningKind.MISSED, schedule_name=name, at=at, more=len(overdue) - 1)


def _waiting_since(
    enabled: list[BackupSchedule], active: Job, now: datetime
) -> tuple[str, datetime] | None:
    """켜진 예약이 넣은 대기 중의 작업이 넣은 때부터 30분 넘게 기다렸으면 그 예약의 이름과 넣은
    때."""
    if now - active.created_at <= MISSED_THRESHOLD:
        return None
    try:
        options = BackupJobOptions.from_mapping(active.options)
    except ValueError:
        return None
    for schedule in enabled:
        if schedule.id == options.schedule_id:
            return schedule.name, active.created_at
    return None
