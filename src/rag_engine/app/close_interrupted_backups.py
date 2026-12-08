"""끊긴 백업 닫기(backup-upgrade 명세 "한 번에 하나와 끊긴 백업", 스토리 27, 28).

백업을 만들던 작업자나 명령이 죽으면 그 백업 작업은 작업 표에 도는 상태로 남고 백업 폴더에는 반쯤 쓴
파일 `<줄기>.backup.partial`이 남는다. 작업 담당 기록의 기한이 지난 `backup` 작업은 다시 돌지 않고,
먼저 본 쪽이 아래 차례로 닫는다. 서버(대시보드 경로)와 작업자(일정 확인)와 명령이 각자 이
유스케이스를 부른다. 서버와 작업자는 서로를 import하지 않는다.

1. 그 작업을 닫으려고 가져간다(`claim_expired_backup`). 두 쪽이 함께 봐도 한쪽만 가져간다. 줄기가
   비어 있으면 만드는 쪽이 줄기를 적기 전에 멈춘 것이라 그 작업의 파일은 하나도 없다. 시작 시각과
   꼬리로 빈 줄기를 지어 작업 행에 적는다. 꼬리를 알 수 없는 지운 예약의 작업은 기록 없이 성공으로
   닫는다.
2. 그 줄기의 `.partial`을 지운다. 지우지 못하면(Windows에서 만드는 쪽이 열어 둔 파일) 이번 닫기를 그
   자리에서 멈추고 멈췄다는 표시를 적는다. 표시가 있는 작업은 다음에 지우지 못해도 멈추지 않는다.
3. 그 줄기로 정해진 두 이름만 본다. 머리 정보의 `job_id`가 이 작업인 다 된 백업이 있으면 성공으로
   닫고, 실패 기록이 있으면 그 코드로 닫는다.
4. 둘 다 없으면 `interrupted` 실패 기록을 이미 있으면 실패하는 꼴로 놓고 작업을 실패로 닫는다.

파일을 만지는 차례에서는 작업 행을 늘 맨 끝에 닫는다. 어디서 죽어도 작업은 도는 상태로 남고 새로
잡힌 기한이 지나면 다음에 본 쪽이 처음부터 다시 밟는다. 옵션 칸이나 줄기, 예약 이름의 꼴이 틀려
줄기를 알 수 없는 작업은 만질 파일이 없어 바로 내부 오류로 닫는다. 남은 `.partial`은 아래 치우기가
본다. 도는 백업 작업이 없는데 `.partial`이 남아 있으면 지우고 같은 기록을
남긴다(`sweep_stray_partials`).

파일 시스템 호출은 스레드로 넘겨 이벤트 루프를 막지 않는다. 폴더를 쓰지 못해 생기는 일은 이
유스케이스를 부른 요청을 실패시키지 않는다. 로그는 부르는 쪽의 몫이다.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from rag_engine.domain.backups import (
    BackupFailureRecord,
    BackupFolderError,
    BackupJobOptions,
    BackupShape,
    BackupStem,
    BackupTrigger,
    parse_backup_file_name,
)
from rag_engine.domain.entities import Job, JobStatus, JsonValue
from rag_engine.domain.errors import JOB_ERROR_CODES, AttemptLostError, ErrorCode
from rag_engine.domain.ports import BackupFolder, JobOutcome, UnitOfWork


@dataclass(frozen=True, slots=True)
class BackupClosingDeps:
    """끊긴 백업을 닫는 쪽(작업자의 일정 확인, 서버의 대시보드 경로)이 쥐는 것. `closer_id`는 작업을
    가져가는 쪽의 이름이고 `lease_seconds`는 가져간 작업에 새로 잡는 기한이다."""

    folder: BackupFolder
    closer_id: str
    lease_seconds: float


class ClosingKind(StrEnum):
    """닫기가 한 일의 갈래."""

    FAILED = "failed"
    SUCCEEDED = "succeeded"
    SKIPPED = "skipped"
    STOPPED = "stopped"
    PARTIAL_REMOVED = "partial_removed"


@dataclass(frozen=True, slots=True)
class BackupClosing:
    """닫기가 한 일 하나. `name`은 만들려던 백업의 이름이고 지은 줄기가 없으면 `None`이다.
    `job_id`는 작업 행이 없는 `.partial`을 치웠으면 `None`이다. `code`는 작업을 실패로 닫았을 때의
    코드다."""

    kind: ClosingKind
    name: str | None
    job_id: UUID | None
    code: str | None


async def close_interrupted_backups(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    *,
    closer_id: str,
    now: datetime,
    lease_seconds: float,
) -> list[BackupClosing]:
    """기한이 지난 도는 `backup` 작업 하나를 닫고, 도는 백업 작업이 없는데 남은 `.partial`을 치운다.
    `closer_id`는 가져가는 쪽의 이름이고 `lease_seconds`는 가져간 작업에 새로 잡는 기한이다."""
    closings: list[BackupClosing] = []
    closed = await _close_expired_job(unit_of_work, folder, closer_id, now, lease_seconds)
    if closed is not None:
        closings.append(closed)
    closings.extend(await sweep_stray_partials(unit_of_work, folder, now=now))
    return closings


async def sweep_stray_partials(
    unit_of_work: UnitOfWork, folder: BackupFolder, *, now: datetime
) -> list[BackupClosing]:
    """도는 백업 작업이 없는데 폴더에 남은 `.partial`을 지우고 `interrupted` 기록을 남긴다. 폴더를
    먼저 훑고 그 뒤의 새 조회로 작업 행을 본다. 거꾸로 하면 그 사이에 시작한 백업의 `.partial`을
    지울 수 있다. 만드는 쪽은 자기 행이 도는 상태로 커밋된 뒤에야 `.partial`을 만들기 때문이다."""
    try:
        entries = await asyncio.to_thread(folder.scan)
    except BackupFolderError:
        return []
    stems = sorted(
        (entry.stem for entry in entries if entry.shape is BackupShape.PARTIAL),
        key=lambda stem: stem.text,
    )
    if not stems:
        return []
    async with unit_of_work.begin() as transaction:
        if await transaction.jobs.has_running_backup():
            return []
    removed: list[BackupClosing] = []
    for stem in stems:
        if await _remove_stray(folder, stem, now):
            removed.append(BackupClosing(ClosingKind.PARTIAL_REMOVED, stem.backup_name, None, None))
    return removed


async def _remove_stray(folder: BackupFolder, stem: BackupStem, now: datetime) -> bool:
    """남은 `.partial` 하나를 지우고 기록을 남긴다. 실제로 지웠으면 참이다. 이미 없으면(그사이 다
    되어 이름이 바뀌었다) 넘어가고, 지우지 못하면 그 파일을 두고 넘어간다."""
    try:
        deleted = await asyncio.to_thread(folder.delete_partial, stem)
    except BackupFolderError:
        return False
    if not deleted:
        return False
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=now,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=None,
        code=ErrorCode.INTERRUPTED.value,
    )
    try:
        await asyncio.to_thread(folder.put_failure, stem, record)
    except BackupFolderError:
        pass  # 지운 파일은 되돌릴 수 없다. 기록을 놓지 못한 채 넘어간다.
    return True


async def _close_expired_job(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    closer_id: str,
    now: datetime,
    lease_seconds: float,
) -> BackupClosing | None:
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.claim_expired_backup(closer_id, now, lease_seconds)
    if job is None:
        return None
    try:
        options = BackupJobOptions.from_mapping(job.options)
    except ValueError:
        failed = _failed(None, job, ErrorCode.INTERNAL_ERROR)
        return await _close_row(unit_of_work, job, now, failed)
    return await _close(unit_of_work, folder, job, options, now)


async def _close(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    job: Job,
    options: BackupJobOptions,
    now: datetime,
) -> BackupClosing | None:
    try:
        stem = await _stem_of(unit_of_work, folder, job, options)
    except _MalformedStem:
        failed = _failed(None, job, ErrorCode.INTERNAL_ERROR)
        return await _close_row(unit_of_work, job, now, failed)
    if stem is None:
        # 꺼졌거나 지워진 예약의 작업이라 실패 기록의 이름을 지을 수 없다. 백업 없이 닫는다.
        done = BackupClosing(ClosingKind.SKIPPED, None, job.id, None)
        return await _close_row(unit_of_work, job, now, done)
    if options.stem is None:
        options = replace(options, stem=stem.text)
        if not await _write_options(unit_of_work, job, options):
            return None
    try:
        await asyncio.to_thread(folder.delete_partial, stem)
    except BackupFolderError:
        if not options.close_stopped:
            return await _stop(unit_of_work, job, options, stem)
    return await _settle_from_files(unit_of_work, folder, job, options, stem, now)


async def _stem_of(
    unit_of_work: UnitOfWork, folder: BackupFolder, job: Job, options: BackupJobOptions
) -> BackupStem | None:
    """작업의 줄기. 옵션 칸에 적혀 있으면 그것이고, 비어 있으면 시작 시각과 꼬리로 빈 줄기를 짓는다.
    꼬리를 알 수 없으면 `None`이다."""
    if options.stem is not None:
        parsed = parse_backup_file_name(f"{options.stem}.backup")
        if parsed is None:
            raise _MalformedStem
        return parsed[0]
    tail = await _tail_of(unit_of_work, options)
    if tail is None:
        return None
    try:
        built = BackupStem.at(_started_at(job), tail)
    except ValueError:
        # 예약의 이름이 줄기의 꼬리 꼴에 맞지 않는다. 지은 줄기가 없으니 닫는 쪽이 정하지 않은
        # 입력으로 보고 내부 오류로 닫는다.
        raise _MalformedStem from None
    return await asyncio.to_thread(_free_stem, folder, built)


def _started_at(job: Job) -> datetime:
    """백업을 시작한 때. 시작 시각이 아직 없는 작업은 만든 때다."""
    return job.started_at if job.started_at is not None else job.created_at


class _MalformedStem(Exception):
    """작업의 옵션 칸에 적힌 줄기가 꼴에 맞지 않는다."""


async def _tail_of(unit_of_work: UnitOfWork, options: BackupJobOptions) -> str | None:
    if options.trigger is not BackupTrigger.SCHEDULE:
        return options.trigger.value
    if options.schedule_id is None:
        return None
    async with unit_of_work.begin() as transaction:
        return await transaction.backup_schedules.name_of(options.schedule_id)


def _free_stem(folder: BackupFolder, stem: BackupStem) -> BackupStem:
    """같은 줄기의 파일이 세 꼴 가운데 어느 꼴로든 이미 있으면 시각을 1초씩 늦춰 빈 줄기를
    잡는다."""
    while folder.stem_taken(stem):
        stem = stem.delayed(1)
    return stem


async def _write_options(unit_of_work: UnitOfWork, job: Job, options: BackupJobOptions) -> bool:
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.update_options(job, options.to_mapping())


async def _stop(
    unit_of_work: UnitOfWork, job: Job, options: BackupJobOptions, stem: BackupStem
) -> BackupClosing | None:
    """`.partial`을 지우지 못해 이번 닫기를 멈춘다. 작업은 새 기한으로 도는 상태에 남고 멈췄다는
    표시를 적는다. 표시를 쓰지 못했으면 다른 쪽이 가져간 작업이라 아무것도 하지 않는다."""
    if not await _write_options(unit_of_work, job, replace(options, close_stopped=True)):
        return None
    return BackupClosing(ClosingKind.STOPPED, stem.backup_name, job.id, None)


async def _settle_from_files(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    job: Job,
    options: BackupJobOptions,
    stem: BackupStem,
    now: datetime,
) -> BackupClosing | None:
    """닫는 차례의 셋째와 넷째. 이미 남은 다 된 백업이나 실패 기록을 보고, 없으면 기록을 놓는다."""
    try:
        header = await asyncio.to_thread(folder.read_header, stem)
    except BackupFolderError:
        header = None  # 읽을 수 없는 파일은 이 작업의 백업으로 믿지 않는다.
    if header is not None and header.job_id == job.id:
        done = BackupClosing(ClosingKind.SUCCEEDED, stem.backup_name, job.id, None)
        return await _close_row(unit_of_work, job, now, done)
    try:
        existing = await asyncio.to_thread(folder.read_failure_code, stem)
    except BackupFolderError:
        existing = None
    if existing is not None:
        return await _close_row(unit_of_work, job, now, _failed(stem, job, _error_code(existing)))
    return await _place_record(unit_of_work, folder, job, options, stem, now)


async def _place_record(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    job: Job,
    options: BackupJobOptions,
    stem: BackupStem,
    now: datetime,
) -> BackupClosing | None:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=_started_at(job),
        finished_at=now,
        trigger=options.trigger,
        schedule_id=options.schedule_id,
        schedule_name=stem.schedule_name if options.trigger is BackupTrigger.SCHEDULE else None,
        job_id=job.id,
        code=ErrorCode.INTERRUPTED.value,
    )
    try:
        placement = await asyncio.to_thread(folder.put_failure, stem, record)
    except BackupFolderError:
        # 기록조차 놓지 못했다. 작업은 실패로 닫고 기록을 쓰지 못했다는 표시를 같은 갱신에 적는다.
        unwritten = replace(options, record_unwritten=True).to_mapping()
        failed = _failed(stem, job, ErrorCode.INTERRUPTED)
        return await _close_row(unit_of_work, job, now, failed, options=unwritten)
    code = ErrorCode.INTERRUPTED if placement.placed else _error_code(placement.code)
    return await _close_row(unit_of_work, job, now, _failed(stem, job, code))


def _failed(stem: BackupStem | None, job: Job, code: ErrorCode) -> BackupClosing:
    name = None if stem is None else stem.backup_name
    return BackupClosing(ClosingKind.FAILED, name, job.id, code.value)


def _error_code(code: str) -> ErrorCode:
    """기록에 적힌 코드를 작업의 오류 코드로 읽는다. 모르는 코드이거나 작업의 오류 코드 칸에 들어갈
    수 없는 값(사람이 둔 기록의 `document_not_found` 같은 것)이면 내부 오류다. 계약의 열거
    밖의 값이 작업 응답으로 나가지 않게 한다."""
    try:
        known = ErrorCode(code)
    except ValueError:
        return ErrorCode.INTERNAL_ERROR
    return known if known in JOB_ERROR_CODES else ErrorCode.INTERNAL_ERROR


async def _close_row(
    unit_of_work: UnitOfWork,
    job: Job,
    now: datetime,
    closing: BackupClosing,
    *,
    options: Mapping[str, JsonValue] | None = None,
) -> BackupClosing | None:
    """작업 행을 맨 끝에 닫는다. 그사이 다른 쪽이 가져갔으면(`AttemptLostError`) 닫지 않고 `None`을
    낸다."""
    if closing.code is None:
        outcome = JobOutcome(JobStatus.SUCCEEDED, None)
    else:
        outcome = JobOutcome(JobStatus.FAILED, _error_code(closing.code))
    try:
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.finish(job, outcome, now, options=options)
    except AttemptLostError:
        return None
    return closing
