"""백업 만들기(backup-upgrade 명세 "백업을 만드는 차례", "백업 파일", "한 번에 하나와 끊긴 백업").

관리 명령(`rag-engine backup create`)과 작업자가 함께 쓰는 유스케이스다. 부르는 쪽이 도는 상태의
`backup` 작업 행을 이미 맡아 두고(명령은 스스로 넣거나 대기 중인 행을 맡고, 작업자는 꺼낸다) 그 행과
옵션을 넘기면, 이 유스케이스가 아래 차례로 백업 파일을 만들고 작업 행을 맨 끝에 닫는다.

1. 줄기를 정해 작업 행에 적는다(옵션 칸에 줄기가 아직 없을 때만).
2. 자리를 미리 본다. 가장 최근에 다 된 백업의 크기에 10%를 더한 값이 남은 자리보다 크면
   `no_space`다.
3. `<줄기>.backup.partial`을 만들어 머리 정보를 첫 멤버로 쓰고, 덤프(`pg_dump -Fc`의 표준 출력)와
   원본(`blobs/…`)을 흘려 넣은 뒤 확인값을 마지막 멤버로 쓰고 파일을 닫아 디스크에 내려쓴다.
4. 기한을 조건을 걸어 한 번 늘려 보고, 늘었으면 이름을 `.backup`으로 바꾸고 작업을 성공으로 닫는다.
5. 예약이 시킨 백업이고 작업을 닫았으면 그 예약의 보관 정리(`retain_backups`)를 한다. 예약이
   꺼졌거나 지워졌으면(시작할 때는 백업 없이 닫고, 도는 동안이면 정리만 건너뛴다) 하지 않는다.
   정리가 실패해도 만든 백업은 성공으로 남는다.

디스크 입출력과 도구를 기다리는 일은 한 스레드에서 돌려 이벤트 루프를 막지 않는다. 그 사이 이벤트
루프에서는 작업 담당 기록의 기한을 `lease_seconds / 3`마다 조건을 걸어 늘린다. 늘리지 못하면(다른
쪽이 끊긴 것으로 보고 가져갔다) 스레드에 멈추라고 알리고, 만들던 파일을 지우고, 실패 기록도 작업 행
쓰기도 하지 않고 끝낸다. 작업 행은 늘 맨 끝에 닫는다. 어디서 죽어도 작업은 도는 상태로 남아 기한이
지난 뒤 닫는 쪽(`close_interrupted_backups`)이 이어받는다.

멈추라는 알림(`stop`)은 스레드가 다음 조각을 받을 때 본다. 도구가 조각을 내지 않는 동안에는 그
조각이 올 때까지 기다린다.

도구가 표준 오류에 낸 글은 이 모듈이 읽지 않는다. 부르는 쪽이 고른 곳(`ToolStderr`)으로 바로
간다(원칙 V). 실패 기록과 결과에는 코드, 도구의 이름, 종료 코드, 수만 싣는다.
"""

import asyncio
import contextlib
import logging
import threading
from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

from rag_engine.app.backup_stems import free_stem, tail_if_enabled
from rag_engine.app.retain_backups import retain_backups
from rag_engine.domain.backups import (
    CHECKSUMS_MEMBER,
    DATABASE_MEMBER,
    HEADER_FORMAT,
    MANIFEST_MEMBER,
    PRODUCT,
    BackupEntry,
    BackupFailureRecord,
    BackupFolderError,
    BackupFolderFullError,
    BackupHeader,
    BackupJobOptions,
    BackupShape,
    BackupStem,
    BackupTrigger,
    BlobCopyError,
    BlobVanishedError,
    MemberDigest,
    job_error_code,
    parse_backup_file_name,
    render_checksums,
    required_free_bytes,
)
from rag_engine.domain.entities import Job, JobStatus, JsonValue
from rag_engine.domain.errors import (
    AttemptLostError,
    DatabaseToolError,
    ErrorCode,
    TransientFailure,
)
from rag_engine.domain.ports import (
    BackupFolder,
    BackupWriter,
    BlobSource,
    DatabaseTools,
    JobOutcome,
    ToolStderr,
    UnitOfWork,
)

logger = logging.getLogger(__name__)

# 기한을 늘리는 주기가 기한의 몇 분의 일인지. 두 번을 놓쳐도 기한이 끝나기 전에 늘릴 수 있다.
_EXTEND_DIVISOR: Final = 3
# 끊으라는 신호가 도구나 쓰기를 먼저 죽일 수 있어, 신호가 선 채로 이 코드로 실패하면 신호 탓으로
# 본다.
_STOP_CAUSED_CODES: Final = frozenset(
    {ErrorCode.DUMP_FAILED, ErrorCode.DATABASE_UNREACHABLE, ErrorCode.WRITE_FAILED}
)


@dataclass(frozen=True, slots=True)
class CreateBackupDeps:
    """백업을 만드는 쪽(명령, 작업자)이 쥐는 것. `release`와 `schema_revision`은 머리 정보에 적고,
    `tool_stderr`는 도구가 낸 글을 보낼 곳(명령은 터미널, 작업자는 버린다)이다. `clock`은 지금
    시각(UTC)을 낸다. `lease_seconds`는 작업 담당 기록의 기한이다."""

    unit_of_work: UnitOfWork
    folder: BackupFolder
    tools: DatabaseTools
    blobs: BlobSource
    release: str
    schema_revision: str
    tool_stderr: ToolStderr
    lease_seconds: float
    clock: Callable[[], datetime]


class BackupEnd(StrEnum):
    """백업 만들기가 끝난 모양. `LOST`는 작업을 다른 쪽이 가져가 이쪽은 아무것도 남기지 않고 물러난
    것이고, `SKIPPED`는 줄기의 꼬리를 알 수 없는(꺼졌거나 지워진 예약의) 작업을 백업 없이 닫은
    것이다."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    LOST = "lost"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class BackupResult:
    """백업 만들기의 결과. `name`은 만들려던 백업의 이름이고, `code`는 실패한 코드다. `size_bytes`는
    성공했을 때 쓴 멤버의 바이트 수를 더한 값이다. 도구가 실패했으면 `tool`과 `tool_exit_code`가 그
    이름과 종료 코드다(종료 코드가 없으면 도구를 띄우지 못한 것이다). `deleted`는 예약의 백업이
    성공한 직후 보관 정리가 지운 파일의 이름이다."""

    end: BackupEnd
    name: str | None
    code: str | None = None
    size_bytes: int | None = None
    tool: str | None = None
    tool_exit_code: int | None = None
    deleted: tuple[str, ...] = ()


class _Cancelled(Exception):
    """스레드가 멈추라는 알림을 보고 쓰기를 그만두었다."""


class _NoSpace(Exception):
    """미리 본 남은 자리가 필요한 자리보다 모자라다."""

    def __init__(self, required: int, free: int) -> None:
        super().__init__("백업 폴더에 남은 자리가 모자란다")
        self.required = required
        self.free = free


@dataclass(frozen=True, slots=True)
class _Failure:
    code: ErrorCode
    required_bytes: int | None = None
    free_bytes: int | None = None
    tool: str | None = None
    tool_exit_code: int | None = None


class _Run:
    """한 번의 백업 만들기가 이벤트 루프와 스레드 사이에 나누는 표시. `cancel`이 서면 스레드가
    멈춘다. `lost`는 기한을 늘리지 못해 작업을 잃었다는 뜻이다."""

    def __init__(self) -> None:
        self.cancel = threading.Event()
        self.lost = False


async def create_backup(
    deps: CreateBackupDeps,
    job: Job,
    options: BackupJobOptions,
    *,
    stop: asyncio.Event,
    started: Callable[[BackupStem], None] | None = None,
) -> BackupResult:
    """도는 상태로 맡아 둔 `job`의 백업을 만든다. `stop`이 서면(끊으라는 신호) 그 자리에서 멈추고
    `interrupted`로 닫는다. 이름을 이미 바꾼 뒤면 성공으로 닫는다. `started`를 주면 줄기를 얻어
    파일을 만들기 시작하기 직전에 그 줄기로 부른다(줄기를 작업자가 꺼낸 뒤 정하므로 시작을 이름과
    함께 남기려는 부르는 쪽의 걸이다)."""
    prepared = await _prepare(deps, job, options)
    if isinstance(prepared, BackupResult):
        return prepared
    options, stem = prepared
    if started is not None:
        started(stem)
    run = _Run()
    keeper = asyncio.create_task(_keep_lease(deps, job, run))
    watcher = asyncio.create_task(stop.wait())
    writing = asyncio.create_task(asyncio.to_thread(_write_file, deps, job, options, stem, run))
    try:
        await asyncio.wait({writing, watcher}, return_when=asyncio.FIRST_COMPLETED)
        if not writing.done():
            run.cancel.set()
        failure = await _failure_of(deps, writing)
    finally:
        keeper.cancel()
        watcher.cancel()
        await asyncio.gather(keeper, watcher, return_exceptions=True)
    if run.lost:
        return await _withdraw(deps, stem)
    if stop.is_set() and (failure is None or _caused_by_stop(failure)):
        failure = _Failure(ErrorCode.INTERRUPTED)
    if failure is not None:
        return await _fail(deps, job, options, stem, failure)
    return await _succeed(deps, job, options, stem, writing.result())


def _caused_by_stop(failure: _Failure) -> bool:
    """끊으라는 신호가 서 있을 때 이 실패가 신호 탓일 수 있는지. Windows의 `CTRL_BREAK_EVENT`는 같은
    프로세스 그룹의 덤프 도구에도 닿아 도구가 먼저 죽는다. 도구의 실패와 쓰기 중단은 신호가 만들 수
    있으므로 `interrupted`로 닫고, 남은 자리 부족처럼 신호와 상관없는 실패는 그 코드를 지킨다."""
    return failure.code in _STOP_CAUSED_CODES


async def _prepare(
    deps: CreateBackupDeps, job: Job, options: BackupJobOptions
) -> tuple[BackupJobOptions, BackupStem] | BackupResult:
    """줄기를 얻는다. 옵션 칸에 있으면 그것이고, 비어 있으면 정해서 작업 행에 적는다. 줄기를 얻지
    못하면 그 작업을 닫은 결과를 낸다."""
    if options.stem is not None:
        parsed = parse_backup_file_name(f"{options.stem}.backup")
        if parsed is None:
            return await _close_without_backup(deps, job, ErrorCode.INTERNAL_ERROR)
        return options, parsed[0]
    tail = await tail_if_enabled(deps.unit_of_work, options)
    if tail is None:
        return await _close_without_backup(deps, job, None)
    try:
        built = BackupStem.at(job.started_at if job.started_at is not None else deps.clock(), tail)
    except ValueError:
        return await _close_without_backup(deps, job, ErrorCode.INTERNAL_ERROR)
    stem = await asyncio.to_thread(free_stem, deps.folder, built)
    written = replace(options, stem=stem.text)
    async with deps.unit_of_work.begin() as transaction:
        applied = await transaction.jobs.update_options(job, written.to_mapping())
    if not applied:
        return BackupResult(BackupEnd.LOST, None)
    return written, stem


async def _close_without_backup(
    deps: CreateBackupDeps, job: Job, code: ErrorCode | None
) -> BackupResult:
    """줄기를 얻지 못한 작업을 파일 없이 닫는다. 코드가 없으면 백업 없이 성공으로 닫는다(지워진
    예약의 작업이다). 있으면 그 코드로 실패로 닫는다. 만질 파일이 없어 실패 기록은 놓지 않는다."""
    outcome = JobOutcome(JobStatus.SUCCEEDED, None) if code is None else _failed(code)
    closed = await _close_row(deps, job, outcome)
    if not closed:
        return BackupResult(BackupEnd.LOST, None)
    if code is None:
        return BackupResult(BackupEnd.SKIPPED, None)
    return BackupResult(BackupEnd.FAILED, None, code.value)


def _failed(code: ErrorCode) -> JobOutcome:
    return JobOutcome(JobStatus.FAILED, code)


async def _close_row(
    deps: CreateBackupDeps,
    job: Job,
    outcome: JobOutcome,
    options: dict[str, JsonValue] | None = None,
) -> bool:
    """작업 행을 닫는다. 다른 쪽이 가져간 행이면 닫지 않고 거짓이다."""
    try:
        async with deps.unit_of_work.begin() as transaction:
            await transaction.jobs.finish(job, outcome, deps.clock(), options=options)
    except AttemptLostError:
        return False
    return True


async def _extend(deps: CreateBackupDeps, job: Job) -> bool:
    """작업 담당 기록의 기한을 늘린다. 작업을 잃었으면(다른 쪽이 가져갔거나 이미 닫혔다)
    거짓이다."""
    until = deps.clock() + timedelta(seconds=deps.lease_seconds)
    try:
        async with deps.unit_of_work.begin() as transaction:
            await transaction.jobs.extend_lease(job, until)
    except AttemptLostError:
        return False
    return True


async def _keep_lease(deps: CreateBackupDeps, job: Job, run: _Run) -> None:
    """기한을 주기마다 늘린다. 작업을 잃으면 스레드에 멈추라고 알리고 끝난다. 데이터베이스에 잠시
    닿지 못한 것은 다음 주기에 다시 늘려 본다."""
    interval = deps.lease_seconds / _EXTEND_DIVISOR
    while True:
        await asyncio.sleep(interval)
        try:
            alive = await _extend(deps, job)
        except Exception:  # 늘리기 하나가 어떻게 실패해도 다음 주기에 다시 늘려 본다
            continue
        if not alive:
            run.lost = True
            run.cancel.set()
            return


def _write_file(
    deps: CreateBackupDeps, job: Job, options: BackupJobOptions, stem: BackupStem, run: _Run
) -> int:
    """스레드에서 도는 쓰기. 자리를 미리 보고 `.partial`에 멤버를 쓰고 닫는다. 쓴 멤버의 바이트 수를
    더한 값을 낸다. 어디서 실패하든 파일을 닫는다(지우는 일은 이벤트 루프 쪽이 한다)."""
    _check_space(deps.folder)
    writer = deps.folder.create_partial(stem)
    try:
        return _write_members(deps, job, options, stem, run, writer)
    except BaseException:
        writer.abort()
        raise


def _write_members(
    deps: CreateBackupDeps,
    job: Job,
    options: BackupJobOptions,
    stem: BackupStem,
    run: _Run,
    writer: BackupWriter,
) -> int:
    header = BackupHeader(
        format=HEADER_FORMAT,
        product=PRODUCT,
        release=deps.release,
        schema_revision=deps.schema_revision,
        started_at=job.started_at if job.started_at is not None else stem.started_at,
        trigger=options.trigger,
        schedule_id=options.schedule_id,
        schedule_name=stem.schedule_name if options.trigger is BackupTrigger.SCHEDULE else None,
        job_id=job.id,
    )
    members = [writer.write_small(MANIFEST_MEMBER, header.to_json())]
    dump = _watched(deps.tools.dump(stderr=deps.tool_stderr, cancel=run.cancel), run.cancel)
    with contextlib.closing(dump):  # 쓰다 실패해도 도구를 바로 멈추려고 직접 닫는다
        members.append(writer.write_stream(DATABASE_MEMBER, dump))
    # 복사를 시작할 때 파일 저장소에 있는 원본을 차례로 넣는다. 그 뒤에 올라온 원본은 넣지 않는다.
    for key in deps.blobs.keys():
        if run.cancel.is_set():
            raise _Cancelled
        copied = _copy_blob(deps.blobs, writer, key, run.cancel)
        if copied is not None:
            members.append(copied)
    if run.cancel.is_set():
        raise _Cancelled
    checksums = writer.write_small(CHECKSUMS_MEMBER, render_checksums(deps.clock(), members))
    writer.finish()
    return sum(member.size for member in [*members, checksums])


def _copy_blob(
    blobs: BlobSource, writer: BackupWriter, key: str, cancel: threading.Event
) -> MemberDigest | None:
    """원본 하나를 멤버로 넣는다. 열 때 이미 없으면(훑은 뒤 지워졌다) 건너뛰고 `None`이다."""
    try:
        chunks = blobs.read_chunks(key)
    except BlobVanishedError:
        return None
    watched = _watched(chunks, cancel)
    with contextlib.closing(watched):
        return writer.write_stream(key, watched)


def _watched(source: Iterator[bytes], cancel: threading.Event) -> Generator[bytes, None, None]:
    """조각을 그대로 넘기되, 멈추라는 알림이 서 있으면 다음 조각 앞에서 `_Cancelled`를 올린다.
    조각을 받기 시작한 뒤에 끝나거나 멈추거나 닫히면 원천을 닫는다(도구를 띄웠다면 거기서
    멈춘다). 쓰는 쪽이 중간에 실패하면 이 제너레이터는 `yield`에서 멈춘 채 남으므로 부르는 쪽이
    `close()`로 닫아야 한다. 한 조각도 받기 전에 버려진 이터레이터는 닫지 못하고 가비지 수거가
    거둔다."""
    try:
        for chunk in source:
            if cancel.is_set():
                raise _Cancelled
            yield chunk
    finally:
        if isinstance(source, Generator):
            source.close()


def _check_space(folder: BackupFolder) -> None:
    """가장 최근에 다 된 백업의 크기에 10%를 더한 값이 남은 자리보다 크면 `_NoSpace`를 올린다.
    다 된 백업이 없으면 보지 않는다."""
    latest = _latest_backup(folder.scan())
    if latest is None:
        return
    required = required_free_bytes(latest.size)
    free = folder.free_bytes()
    if required > free:
        raise _NoSpace(required, free)


def _latest_backup(entries: list[BackupEntry]) -> BackupEntry | None:
    done = [entry for entry in entries if entry.shape is BackupShape.BACKUP]
    return max(done, key=lambda entry: (entry.stem.started_at, entry.stem.text), default=None)


async def _failure_of(deps: CreateBackupDeps, writing: "asyncio.Task[int]") -> _Failure | None:
    """끝난 쓰기에서 실패의 코드를 가른다. 성공이면 `None`이다."""
    try:
        await writing
    except _Cancelled:
        return _Failure(ErrorCode.INTERRUPTED)
    except _NoSpace as error:
        return _Failure(ErrorCode.NO_SPACE, error.required, error.free)
    except BackupFolderFullError:
        return _Failure(ErrorCode.NO_SPACE)
    except BackupFolderError:
        return _Failure(ErrorCode.WRITE_FAILED)
    except DatabaseToolError as error:
        # 도구가 실패한 까닭이 데이터베이스에 닿지 못해서인지 한 번 더 본다.
        code = (
            ErrorCode.DUMP_FAILED
            if await _database_reachable(deps)
            else ErrorCode.DATABASE_UNREACHABLE
        )
        return _Failure(code, tool=error.tool, tool_exit_code=error.exit_code)
    except BlobCopyError:
        return _Failure(ErrorCode.BLOB_COPY_FAILED)
    except Exception:  # 짐작하지 못한 실패도 파일을 치우고 닫으려고 같은 길로 보낸다
        return _Failure(ErrorCode.INTERNAL_ERROR)
    return None


async def _database_reachable(deps: CreateBackupDeps) -> bool:
    try:
        async with deps.unit_of_work.begin() as transaction:
            await transaction.jobs.has_running_backup()
    except TransientFailure:
        return False
    return True


async def _delete_partial(deps: CreateBackupDeps, stem: BackupStem) -> None:
    with contextlib.suppress(BackupFolderError):
        await asyncio.to_thread(deps.folder.delete_partial, stem)


async def _withdraw(deps: CreateBackupDeps, stem: BackupStem) -> BackupResult:
    """작업을 잃었다. 자기 `.partial`만 지우고 실패 기록도 작업 행 쓰기도 하지 않고 물러난다."""
    await _delete_partial(deps, stem)
    return BackupResult(BackupEnd.LOST, stem.backup_name)


async def _succeed(
    deps: CreateBackupDeps, job: Job, options: BackupJobOptions, stem: BackupStem, size: int
) -> BackupResult:
    """다 쓴 파일의 이름을 바꾸고 작업을 성공으로 닫는다. 이름을 바꾸기 직전에 기한을 한 번 늘려
    보고, 늘지 않았으면 다른 쪽이 가져간 것이라 물러난다. 데이터베이스에 닿지 못해 가리지 못했으면
    다 쓴 백업을 버리지 않고 이름을 바꾼다. 이름을 바꾼 백업은 머리 정보의 작업 ID로 이어받는 쪽이
    성공으로 닫는다. 작업을 닫은 뒤 예약이 시킨 백업이면 보관 정리를 하고 지운 이름을 결과에 싣는다.
    닫는 갱신이 먹지 않았거나 닿지 못했으면(작업을 다른 쪽이 가져갔다) 정리하지 않는다."""
    try:
        holding = await _extend(deps, job)
    except TransientFailure:
        holding = True
    if not holding:
        return await _withdraw(deps, stem)
    try:
        await asyncio.to_thread(deps.folder.complete, stem)
    except BackupFolderError:
        # 만드는 중인 파일이 이미 없거나 이름을 바꾸지 못했다. 작업을 아직 쥐고 있는지는 실패를
        # 닫는 길이 다시 본다.
        return await _fail(deps, job, options, stem, _Failure(ErrorCode.WRITE_FAILED))
    # 이름을 바꾼 뒤에는 닫는 갱신이 먹지 않거나 데이터베이스에 닿지 못해도 더 하지 않는다. 다 된
    # 백업이 있고 머리 정보의 작업 ID가 이 작업이라, 이어받는 쪽이 성공으로 닫는다.
    closed = False
    with contextlib.suppress(TransientFailure):
        closed = await _close_row(deps, job, JobOutcome(JobStatus.SUCCEEDED, None))
    deleted = await _retain_scheduled(deps, options, stem) if closed else []
    return BackupResult(
        BackupEnd.SUCCEEDED, stem.backup_name, size_bytes=size, deleted=tuple(deleted)
    )


async def _retain_scheduled(
    deps: CreateBackupDeps, options: BackupJobOptions, stem: BackupStem
) -> list[str]:
    """예약이 시킨 백업이면 보관 정리를 하고 지운 파일의 이름을 낸다. 방금 만든 `stem`은 늘
    남긴다. 정리가 어떻게 실패해도 이미 만든 백업과 닫은 작업을 건드리지 않는다. 실패는 지운 것이
    없다는 결과로 삼고 로그에 남겨, 정리가 계속 실패해 백업이 쌓이는 것을 운영자가 알 수 있게
    한다."""
    if options.trigger is not BackupTrigger.SCHEDULE or options.schedule_id is None:
        return []
    try:
        return await retain_backups(deps.unit_of_work, deps.folder, options.schedule_id, keep=stem)
    except Exception as error:  # 정리 하나가 실패해도 만든 백업은 성공으로 남긴다
        logger.warning("backup_retention_failed", exc_info=error)
        return []


async def _fail(
    deps: CreateBackupDeps,
    job: Job,
    options: BackupJobOptions,
    stem: BackupStem,
    failure: _Failure,
) -> BackupResult:
    """실패를 닫는다. `.partial`을 지우고, 기한을 늘려 작업을 아직 쥐고 있는지 보고, 실패 기록을
    이미 있으면 실패하는 꼴로 놓은 뒤 작업을 실패로 닫는다."""
    await _delete_partial(deps, stem)
    try:
        holding = await _extend(deps, job)
    except TransientFailure:
        holding = (
            True  # 데이터베이스에 닿지 못해 가리지 못했다. 기록은 먼저 놓인 것을 지키므로 잇는다.
        )
    if not holding:
        return BackupResult(BackupEnd.LOST, stem.backup_name)
    code = failure.code
    unwritten = False
    try:
        placement = await asyncio.to_thread(
            deps.folder.put_failure, stem, _record_of(deps, job, options, stem, failure)
        )
    except BackupFolderError:
        unwritten = True
    else:
        if not placement.placed:
            code = job_error_code(placement.code)
    written = replace(options, record_unwritten=True).to_mapping() if unwritten else None
    try:
        closed = await _close_row(deps, job, _failed(code), written)
    except TransientFailure:
        closed = True  # 기록은 놓았다. 닿지 않아 닫지 못한 작업은 이어받는 쪽이 그 코드로 닫는다.
    if not closed:
        return BackupResult(BackupEnd.LOST, stem.backup_name)
    return BackupResult(
        BackupEnd.FAILED,
        stem.backup_name,
        code.value,
        tool=failure.tool,
        tool_exit_code=failure.tool_exit_code,
    )


def _record_of(
    deps: CreateBackupDeps, job: Job, options: BackupJobOptions, stem: BackupStem, failure: _Failure
) -> BackupFailureRecord:
    return BackupFailureRecord(
        name=stem.backup_name,
        started_at=job.started_at if job.started_at is not None else stem.started_at,
        finished_at=deps.clock(),
        trigger=options.trigger,
        schedule_id=options.schedule_id,
        schedule_name=stem.schedule_name if options.trigger is BackupTrigger.SCHEDULE else None,
        job_id=job.id,
        code=failure.code.value,
        required_bytes=failure.required_bytes,
        free_bytes=failure.free_bytes,
    )
