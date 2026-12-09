"""백업 목록(backup-upgrade 명세 "관리 API"의 `list_backups`, "백업 폴더에 두는 것").

백업 폴더의 세 꼴(다 된 백업, 만드는 중인 파일, 실패 기록)과, 폴더에 아직 그 줄기의 파일이 없는
백업 작업을 한 목록으로 낸다. 파일의 이름, 크기, 실패 기록만 읽고 백업 파일의 속은 열지 않는다. 생성
시각과 생성 방법은 이름에서 얻는다. 같은 줄기의 파일이 둘 이상이면 다 된 백업, 만드는 중인 파일,
실패 기록의 차례로 먼저 있는 파일의 것으로 한 줄만 낸다. 그래서 `after`가 가리키는 이름은 늘 한
줄이고 `total_count`도 줄기마다 하나로 센다.

파일이 아직 없는 백업 작업(대기 중이거나 돌기 시작해 아직 파일을 만들지 않은 것. 많아야 하나다)의
줄은 첫 쪽 맨 앞에 두고 `limit`에 세지 않는다. 그 작업의 줄기로 된 파일이 폴더에 있으면 파일의
줄로만 낸다. 작업을 파일보다 먼저 읽는다. 거꾸로 하면 그 사이에 끝난 작업의 파일을 놓칠 수 있다.

파일 시스템 호출은 스레드로 넘겨 이벤트 루프를 막지 않는다.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from rag_engine.app.backup_stems import stem_of
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFailureDetail,
    BackupFolderError,
    BackupJobOptions,
    BackupShape,
    BackupStem,
    BackupTrigger,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import BackupFolder, UnitOfWork


class BackupStatus(StrEnum):
    """목록의 줄 하나의 상태. 다 된 백업, 실패 기록, 만드는 중이다."""

    COMPLETE = "complete"
    FAILED = "failed"
    RUNNING = "running"


@dataclass(frozen=True, slots=True)
class BackupRow:
    """목록의 줄 하나. 빈 값은 `None`이다. `name`과 `started_at`은 줄기가 아직 없는 작업의 줄에서만
    비고, `size_bytes`는 다 된 것과 만드는 중인 것에만 있으며, `failure`는 실패 기록에만 있다."""

    name: str | None
    status: BackupStatus
    started_at: datetime | None
    trigger: BackupTrigger
    schedule_name: str | None
    size_bytes: int | None
    failure: BackupFailureDetail | None


@dataclass(frozen=True, slots=True)
class BackupListing:
    """목록의 한 쪽과 머리 정보. `total_count`는 줄 전체의 수(파일이 없는 작업의 줄 포함),
    `total_bytes`는 다 된 백업과 만드는 중인 파일의 크기 합, `free_bytes`는 백업 폴더가 든 디스크에
    남은 자리다."""

    rows: list[BackupRow]
    total_count: int
    total_bytes: int
    free_bytes: int


# 한 줄기에 파일이 둘 이상이면 이 차례로 먼저 있는 파일의 것을 따른다.
_PRECEDENCE = (BackupShape.BACKUP, BackupShape.PARTIAL, BackupShape.FAILED)
STATUS_OF_SHAPE = {
    BackupShape.BACKUP: BackupStatus.COMPLETE,
    BackupShape.PARTIAL: BackupStatus.RUNNING,
    BackupShape.FAILED: BackupStatus.FAILED,
}
_UNREADABLE_FAILURE = BackupFailureDetail(ErrorCode.INTERNAL_ERROR.value)


def latest_entry_per_stem(entries: list[BackupEntry]) -> list[BackupEntry]:
    """줄기마다 먼저 있는 파일 하나만 남기고 최근 것부터 세운다. 이름이 시각으로 시작하므로 줄기의
    글자 차례가 시간의 차례다. `backup list` 명령이 같은 규칙으로 찍는다."""
    chosen: dict[str, BackupEntry] = {}
    for entry in entries:
        kept = chosen.get(entry.stem.text)
        if kept is None or _PRECEDENCE.index(entry.shape) < _PRECEDENCE.index(kept.shape):
            chosen[entry.stem.text] = entry
    return sorted(chosen.values(), key=lambda entry: entry.stem.text, reverse=True)


async def list_backups(
    unit_of_work: UnitOfWork, folder: BackupFolder, *, limit: int, after: BackupStem | None
) -> BackupListing:
    """백업 목록의 한 쪽을 낸다. `after`는 마지막으로 본 줄의 줄기이고 그 줄기보다 앞선(더 옛) 줄을
    낸다. 폴더를 훑지 못하거나 남은 자리를 읽지 못하면 `BackupFolderError`다."""
    unfinished = await _unfinished_row(unit_of_work)
    entries = await asyncio.to_thread(folder.scan)
    free_bytes = await asyncio.to_thread(folder.free_bytes)
    latest = latest_entry_per_stem(entries)
    total_bytes = sum(
        entry.size for entry in entries if entry.shape in (BackupShape.BACKUP, BackupShape.PARTIAL)
    )
    head: list[BackupRow] = []
    waiting = unfinished is not None and unfinished.stem_text not in {
        entry.stem.text for entry in latest
    }
    if unfinished is not None and waiting and after is None:
        head.append(unfinished.row)
    older = [entry for entry in latest if after is None or entry.stem.text < after.text]
    rows = [await _row_of(folder, entry) for entry in older[:limit]]
    return BackupListing(
        rows=[*head, *rows],
        total_count=len(latest) + (1 if waiting else 0),
        total_bytes=total_bytes,
        free_bytes=free_bytes,
    )


@dataclass(frozen=True, slots=True)
class _Unfinished:
    """파일이 아직 없을 수 있는 백업 작업의 줄과 그 작업에 적힌 줄기의 글(없으면 `None`)."""

    row: BackupRow
    stem_text: str | None


async def _unfinished_row(unit_of_work: UnitOfWork) -> _Unfinished | None:
    """대기 중이거나 도는 백업 작업 하나의 줄. 작업이 없거나 옵션을 읽을 수 없으면 `None`이다."""
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.find_active_backup()
        if job is None:
            return None
        try:
            options = BackupJobOptions.from_mapping(job.options)
        except ValueError:
            return None
        schedule_name = (
            None
            if options.schedule_id is None
            else await transaction.backup_schedules.name_of(options.schedule_id)
        )
    stem = stem_of(options)
    row = BackupRow(
        name=None if stem is None else stem.backup_name,
        status=BackupStatus.RUNNING,
        started_at=None if stem is None else stem.started_at,
        trigger=options.trigger,
        schedule_name=schedule_name,
        size_bytes=None,
        failure=None,
    )
    return _Unfinished(row, None if stem is None else stem.text)


async def _row_of(folder: BackupFolder, entry: BackupEntry) -> BackupRow:
    stem = entry.stem
    failure = None
    if entry.shape is BackupShape.FAILED:
        failure = await _read_failure(folder, stem)
    return BackupRow(
        name=stem.backup_name,
        status=STATUS_OF_SHAPE[entry.shape],
        started_at=stem.started_at,
        trigger=stem.trigger,
        schedule_name=stem.schedule_name,
        size_bytes=None if entry.shape is BackupShape.FAILED else entry.size,
        failure=failure,
    )


async def _read_failure(folder: BackupFolder, stem: BackupStem) -> BackupFailureDetail:
    """실패 기록의 칸. 그사이 사라졌거나 읽지 못하면 코드를 알 수 없는 내부 오류로 낸다. 목록
    전체를 그 한 줄 때문에 실패시키지 않는다."""
    try:
        detail = await asyncio.to_thread(folder.read_failure, stem)
    except BackupFolderError:
        return _UNREADABLE_FAILURE
    return _UNREADABLE_FAILURE if detail is None else detail
