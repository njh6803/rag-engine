"""`rag-engine backup create`의 조립(backup-upgrade 명세 "관리 명령", "한 번에 하나와 끊긴 백업").

서버 기계에서 백업 파일 하나를 만든다. 서버와 작업자가 멈춰 있든 떠 있든 돈다. 성공하면 표준 출력에
백업 파일의 이름 한 줄만 찍어 스크립트가 받아 다음 명령에 넘기게 한다. 실패하면 표준 출력에 아무것도
찍지 않는다. 진행과 까닭과 로그는 모두 표준 오류로 간다. 종료 코드는 0(성공), 1(실패나 거절)이고,
인자가 틀린 2는 인자 해석이 낸다.

차례는 다음과 같다.

1. 데이터베이스에 닿는지와 모양 번호가 이 서버의 마이그레이션 사슬의 끝과 같은지 본다.
2. 기한이 지난 도는 `backup` 작업을 닫고, 도는 백업 작업 없이 남은 `.partial`을 치운다.
3. 도는 백업 작업이 있으면 남은 초를 알리고 끝낸다. 대기 중인 백업 작업이 있으면 그 작업을 맡아 그
   작업의 꼬리로 만든다(작업자가 꺼져 있는 동안 눌린 '지금 백업'이다). 맡을 작업이 꺼졌거나 지워진
   예약의 것이면 백업 없이 닫고 처음부터 다시 본다. 없으면 자기 작업 행을 도는 상태로 넣는다.
4. 백업 만들기(`create_backup`)를 부른다. 도구가 표준 오류에 낸 글은 이 명령의 표준 오류에 그대로
   보이고 로그와 작업 기록과 실패 기록에는 싣지 않는다(원칙 V).

종료 신호(SIGINT, SIGTERM, Windows는 SIGBREAK)는 `stop`을 세워 `create_backup`이 그 자리에서 닫게
한다. 신호를 받는 조립은 `main`이 한다(`adapters`는 `worker`를 import하지 않는다).
"""

import asyncio
import logging
import math
import sys
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Final

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.blob_store import LocalBlobSource
from rag_engine.adapters.log_format import configure_logging, log_event
from rag_engine.adapters.pg_tools import PgTools
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.adapters.postgres.schema_revision import read_schema_revision
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.release_number import release_number
from rag_engine.adapters.settings import Settings
from rag_engine.app.backup_stems import free_stem
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.app.create_backup import (
    BackupEnd,
    BackupResult,
    CreateBackupDeps,
    create_backup,
)
from rag_engine.domain.backups import BackupJobOptions, BackupStem, BackupTrigger
from rag_engine.domain.entities import Job, JobStatus
from rag_engine.domain.errors import AttemptLostError, ErrorCode, TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome, ToolStderr, UnitOfWork

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
# 대기 중인 작업을 닫고 다시 보는 일을 거듭하는 상한. 끼어드는 쪽이 계속 작업을 넣어도 끝이 있다.
_MAX_ROUNDS: Final = 10
_LOGGER = logging.getLogger(__name__)

UNREACHABLE: Final = (
    "데이터베이스에 닿지 못했습니다. `docker compose up -d --wait postgres`로 데이터베이스를 먼저"
    " 띄우세요."
)
_TAKING_OVER: Final = "대기 중이던 백업을 이 명령이 대신 만듭니다"
_SKIPPING_SCHEDULE: Final = "대기 중이던 예약 백업은 예약이 꺼졌거나 삭제되어 건너뜁니다"
# 실패 코드마다 사람이 읽는 까닭. 도구가 낸 글은 싣지 않는다.
_REASONS: Final = {
    ErrorCode.DATABASE_UNREACHABLE: "데이터베이스에 닿지 못했습니다",
    ErrorCode.DUMP_FAILED: "데이터베이스를 덤프하는 도구(pg_dump)가 실패했습니다",
    ErrorCode.BLOB_COPY_FAILED: "올린 원본 문서를 읽지 못했습니다",
    ErrorCode.NO_SPACE: "백업 폴더에 남은 자리가 모자랍니다. 필요한 자리와 남은 자리는 실패 기록에"
    " 적혀 있습니다",
    ErrorCode.WRITE_FAILED: "백업 파일을 쓰지 못했습니다",
    ErrorCode.INTERRUPTED: "끊으라는 신호를 받아 멈췄습니다",
}


@dataclass(frozen=True, slots=True)
class _Taken:
    """이 명령이 맡은 작업 행과 그 옵션."""

    job: Job
    options: BackupJobOptions


def note(text: str) -> None:
    """진행과 까닭을 표준 오류에 한 줄 알린다. 표준 출력은 스크립트가 받는 값의 몫이다."""
    print(text, file=sys.stderr, flush=True)


def schema_mismatch_text(found: str | None, head: str) -> str:
    """데이터베이스의 모양 번호가 이 서버의 번호와 다를 때 알리는 글. 백업을 다루는 명령이 함께
    쓴다."""
    return (
        f"데이터베이스의 모양 번호({found or '없음'})가 이 서버의 번호({head})와 다릅니다."
        " 데이터베이스가 더 옛 모양이면 `rag-engine migrate`를 먼저 돌리세요."
        " 더 새 모양이면 그 모양을 아는 릴리스의 명령으로 치세요."
    )


def _now() -> datetime:
    return datetime.now(UTC)


async def create_backup_command(settings: Settings, stop: asyncio.Event) -> int:
    """`backup create`를 돌려 종료 코드를 낸다. 백업 폴더를 쓸 수 있는지는 부르는 쪽이 이미 봤다."""
    configure_logging(settings.log_format, stream="stderr")
    head = head_revision()
    engine = create_engine(settings.database_url)
    try:
        return await _run(settings, engine, head, stop)
    except TransientFailure:
        # 만드는 도중에 데이터베이스가 끊겼다. 접속 주소가 든 글을 옮기지 않는다(원칙 V).
        note(UNREACHABLE)
        return EXIT_FAILED
    finally:
        await engine.dispose()


async def _run(settings: Settings, engine: AsyncEngine, head: str, stop: asyncio.Event) -> int:
    try:
        found = await read_schema_revision(engine)
    except (SQLAlchemyError, OSError):
        note(UNREACHABLE)
        return EXIT_FAILED
    if found != head:
        note(schema_mismatch_text(found, head))
        return EXIT_FAILED
    unit_of_work = PostgresUnitOfWork(engine)
    folder = LocalBackupFolder(settings.backup_dir)
    worker = f"backup-command-{new_id()}"
    lease = float(settings.job_lease_seconds)
    deps = CreateBackupDeps(
        unit_of_work=unit_of_work,
        folder=folder,
        tools=PgTools(settings.database_url, prefix=settings.pg_tools_prefix),
        blobs=LocalBlobSource(settings.data_dir),
        release=release_number(),
        schema_revision=head,
        tool_stderr=ToolStderr.TERMINAL,
        lease_seconds=lease,
        clock=_now,
    )
    await close_and_log(_LOGGER, unit_of_work, BackupClosingDeps(folder, worker, lease), _now())
    taken = await _take_job(unit_of_work, folder, worker, lease)
    if isinstance(taken, int):
        return taken
    note(f"백업을 만드는 중입니다: {taken.options.stem}.backup")
    log_event(
        _LOGGER,
        "backup_started",
        backup=f"{taken.options.stem}.backup",
        job_id=str(taken.job.id),
    )
    started = time.monotonic()
    result = await create_backup(deps, taken.job, taken.options, stop=stop)
    return _report(result, taken, (time.monotonic() - started) * 1000)


def _report(result: BackupResult, taken: _Taken, duration_ms: float) -> int:
    """결과를 알리고 종료 코드를 낸다. 성공만 표준 출력에 이름을 찍는다."""
    job_id = str(taken.job.id)
    if result.end is BackupEnd.SUCCEEDED and result.name is not None:
        log_event(
            _LOGGER,
            "backup_finished",
            duration_ms=duration_ms,
            backup=result.name,
            job_id=job_id,
            size_bytes=result.size_bytes,
        )
        print(result.name, flush=True)
        return EXIT_OK
    if result.end is BackupEnd.FAILED and result.code is not None:
        log_event(
            _LOGGER,
            "backup_failed",
            level=logging.ERROR,
            duration_ms=duration_ms,
            backup=result.name,
            job_id=job_id,
            error_code=result.code,
            tool=result.tool,
            tool_exit_code=result.tool_exit_code,
        )
        note(f"백업을 만들지 못했습니다: {_reason(result.code)} ({result.code})")
        return EXIT_FAILED
    log_event(
        _LOGGER,
        "backup_withdrawn",
        level=logging.WARNING,
        duration_ms=duration_ms,
        backup=result.name,
        job_id=job_id,
        outcome=result.end.value,
    )
    note("다른 쪽이 이 백업 작업을 이어받아 이 명령은 파일을 남기지 않고 물러납니다")
    return EXIT_FAILED


def _reason(code: str) -> str:
    try:
        return _REASONS[ErrorCode(code)]
    except (ValueError, KeyError):
        return "예상하지 못한 오류가 났습니다"


async def _take_job(
    unit_of_work: UnitOfWork, folder: LocalBackupFolder, worker: str, lease: float
) -> _Taken | int:
    """만들 작업 행을 얻는다. 도는 백업이 있으면 알리고 종료 코드를 낸다."""
    for _ in range(_MAX_ROUNDS):
        async with unit_of_work.begin() as transaction:
            active = await transaction.jobs.find_active_backup()
        if active is None:
            taken = await _insert_own(unit_of_work, folder, worker, lease)
        elif active.status is JobStatus.RUNNING:
            note(_running_text(active))
            return EXIT_FAILED
        else:
            taken = await _take_queued(unit_of_work, folder, active, worker, lease)
        if taken is not None:
            return taken
    note("다른 쪽이 백업 작업을 계속 끼워 넣어 이 명령은 물러납니다. 잠시 뒤에 다시 치세요")
    return EXIT_FAILED


def _running_text(active: Job) -> str:
    remaining = 0
    if active.leased_until is not None:
        remaining = max(0, math.ceil((active.leased_until - _now()).total_seconds()))
    return f"백업이 도는 중입니다. 작업 담당 기록의 기한까지 {remaining}초 남았습니다"


async def _free_stem(folder: LocalBackupFolder, now: datetime, tail: str) -> BackupStem:
    """그 꼬리의 빈 줄기. 폴더를 훑으므로 스레드로 넘긴다. 꼬리가 줄기의 꼴에 맞지 않으면
    `ValueError`다."""
    return await asyncio.to_thread(free_stem, folder, BackupStem.at(now, tail))


async def _insert_own(
    unit_of_work: UnitOfWork, folder: LocalBackupFolder, worker: str, lease: float
) -> _Taken | None:
    """자기 작업 행을 도는 상태로 줄기와 함께 넣는다. 그사이 다른 쪽이 넣었으면 `None`이다."""
    now = _now()
    stem = await _free_stem(folder, now, BackupTrigger.COMMAND.value)
    options = BackupJobOptions(BackupTrigger.COMMAND, stem=stem.text)
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.start_backup_job(
            options.to_mapping(), worker, new_id(), now, lease
        )
    return None if job is None else _Taken(job, options)


async def _take_queued(
    unit_of_work: UnitOfWork, folder: LocalBackupFolder, queued: Job, worker: str, lease: float
) -> _Taken | None:
    """대기 중인 작업을 조건을 건 갱신 하나로 맡고 그 갱신에서 줄기도 적는다. 맡은 작업으로 백업을
    만들 수 없으면(꺼졌거나 지워진 예약, 읽을 수 없는 옵션) 백업 없이 닫는다. 어느 쪽이든 맡지
    못했거나 닫았으면 `None`을 내 처음부터 다시 보게 한다."""
    try:
        options = BackupJobOptions.from_mapping(queued.options)
    except ValueError:
        await _claim_and_close(unit_of_work, queued, worker, lease, ErrorCode.INTERNAL_ERROR)
        return None
    tail = await _tail_if_enabled(unit_of_work, options)
    if tail is None:
        note(_SKIPPING_SCHEDULE)
        await _claim_and_close(unit_of_work, queued, worker, lease, None)
        return None
    now = _now()
    try:
        stem = await _free_stem(folder, now, tail)
    except ValueError:
        # 예약의 이름이 줄기의 꼬리 꼴에 맞지 않는다. 만들 수 없는 입력이라 내부 오류로 닫는다.
        await _claim_and_close(unit_of_work, queued, worker, lease, ErrorCode.INTERNAL_ERROR)
        return None
    written = replace(options, stem=stem.text)
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.claim_queued_backup(
            queued, written.to_mapping(), worker, now, lease
        )
    if job is None:
        return None
    note(_TAKING_OVER)
    return _Taken(job, written)


async def _tail_if_enabled(unit_of_work: UnitOfWork, options: BackupJobOptions) -> str | None:
    """줄기의 꼬리. 예약이 시켰으면 켜져 있는 그 예약의 이름이고, 꺼졌거나 지워졌거나 예약의 ID가
    없으면 `None`이다. 예약이 아니면 `now`나 `command`다."""
    if options.trigger is not BackupTrigger.SCHEDULE:
        return options.trigger.value
    if options.schedule_id is None:
        return None
    async with unit_of_work.begin() as transaction:
        return await transaction.backup_schedules.name_if_enabled(options.schedule_id)


async def _claim_and_close(
    unit_of_work: UnitOfWork, queued: Job, worker: str, lease: float, code: ErrorCode | None
) -> None:
    """대기 작업을 맡아 곧바로 닫는다. 코드가 없으면 백업 없이 성공으로 닫고 있으면 그 코드로 실패로
    닫는다. 맡지 못했으면(그사이 다른 쪽이 맡았다) 아무것도 하지 않는다."""
    async with unit_of_work.begin() as transaction:
        claimed = await transaction.jobs.claim_queued_backup(
            queued, queued.options, worker, _now(), lease
        )
    if claimed is None:
        return
    outcome = (
        JobOutcome(JobStatus.SUCCEEDED, None)
        if code is None
        else JobOutcome(JobStatus.FAILED, code)
    )
    try:
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.finish(claimed, outcome, _now())
    except AttemptLostError:
        return
