"""백업을 만드는 차례(backup-upgrade 티켓 06, 명세 "백업을 만드는 차례", "백업 파일").

명령과 작업자가 함께 쓰는 유스케이스를 실제 테스트 PostgreSQL과 실제 임시 폴더 위에서 돌린다. 도구는
앞머리에 끼운 가짜 도구이고, 남은 자리를 읽는 함수와 시계도 시험이 정한다. 그 밖은 진짜다. 다만 쓰는
도중의 남은 자리 부족과 실패 기록을 쓰지 못하는 일은 디스크를 채우지 않고는 만들 수 없어서 그 한
호출만 바꾼 백업 폴더를 끼운다.
"""

import asyncio
import hashlib
import itertools
import json
import os
import stat
import threading
import time
import zipfile
from collections.abc import Generator, Iterable, Iterator
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_maker import STEM, WORKER, BackupMaker, until
from tests.support.backup_world import STARTED, header_of, write_backup
from tests.support.fake_pg_tool import DEFAULT_DUMP

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.blob_store import LocalBlobSource
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.create_backup import BackupEnd
from rag_engine.domain.backups import (
    BackupFailureRecord,
    BackupFolderError,
    BackupFolderFullError,
    BackupHeader,
    BackupJobOptions,
    BackupStem,
    BackupTrigger,
    BlobCopyError,
    FailurePlacement,
    MemberDigest,
)
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.errors import DatabaseToolError, ErrorCode, TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import BackupWriter, BlobSource, ToolStderr, Transaction

DOC = "11111111-1111-1111-1111-111111111111"
BLOB_ONE = f"blobs/{DOC}/aaaaaaaa-0000-0000-0000-000000000001"
BLOB_TWO = f"blobs/{DOC}/aaaaaaaa-0000-0000-0000-000000000002"


@pytest.fixture
def maker(engine: AsyncEngine, tmp_path: Path) -> BackupMaker:
    root = tmp_path / "backups"
    root.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    return BackupMaker(engine, PostgresUnitOfWork(engine), root, data)


def _record(maker: BackupMaker, stem: BackupStem = STEM) -> dict[str, object]:
    return json.loads((maker.root / stem.failure_name).read_bytes())


async def test_만들면_이름이_backup인_파일_하나만_남고_멤버가_차례대로_든다(
    maker: BackupMaker,
) -> None:
    maker.put_blob(BLOB_ONE, b"first original")
    maker.put_blob(BLOB_TWO, b"second original")
    job, options = await maker.start()

    result = await maker.run(job, options)

    assert (result.end, result.name, result.code) == (BackupEnd.SUCCEEDED, STEM.backup_name, None)
    assert maker.names() == [STEM.backup_name]
    with zipfile.ZipFile(maker.root / STEM.backup_name) as archive:
        assert archive.namelist() == [
            "manifest.json",
            "database.pgdump",
            BLOB_ONE,
            BLOB_TWO,
            "checksums.json",
        ]
        assert archive.read("database.pgdump") == DEFAULT_DUMP
        assert archive.read(BLOB_ONE) == b"first original"
        assert all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())


async def test_머리_정보의_칸이_맞게_적히고_첫_멤버라_앞머리만으로_읽힌다(
    maker: BackupMaker,
) -> None:
    job, options = await maker.start()

    await maker.run(job, options)

    assert maker.folder.read_header(STEM) == BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=STARTED,
        trigger=BackupTrigger.COMMAND,
        schedule_id=None,
        schedule_name=None,
        job_id=job.id,
    )


async def test_확인값에_쓰면서_센_sha256과_바이트_수와_끝난_때가_멤버마다_적힌다(
    maker: BackupMaker,
) -> None:
    maker.put_blob(BLOB_ONE, b"original")
    job, options = await maker.start()

    await maker.run(job, options)

    with zipfile.ZipFile(maker.root / STEM.backup_name) as archive:
        checksums = json.loads(archive.read("checksums.json"))
        assert checksums["finished_at"] == "2026-12-06T17:00:00Z"
        assert [member["name"] for member in checksums["members"]] == [
            "manifest.json",
            "database.pgdump",
            BLOB_ONE,
        ]
        for member in checksums["members"]:
            data = archive.read(member["name"])
            assert member["bytes"] == len(data)
            assert member["sha256"] == hashlib.sha256(data).hexdigest()


async def test_작업은_성공으로_닫히고_기한이_비워진다(maker: BackupMaker) -> None:
    job, options = await maker.start()

    await maker.run(job, options)

    row = await maker.row(job)
    assert (row.status, row.last_error_code, row.leased_until) == (JobStatus.SUCCEEDED, None, None)


async def test_백업_파일은_주인만_읽고_쓰는_모드로_만들어진다(maker: BackupMaker) -> None:
    job, options = await maker.start()

    await maker.run(job, options)

    if os.name != "nt":
        assert stat.S_IMODE((maker.root / STEM.backup_name).stat().st_mode) == 0o600


class _GhostBlobs:
    """훑을 때는 있었는데 열 때는 이미 없는 원본이 하나 끼는 원본 읽기."""

    def __init__(self, real: BlobSource) -> None:
        self._real = real

    def keys(self) -> list[str]:
        return [f"blobs/{DOC}/00000000-ghost", *self._real.keys()]

    def read_chunks(self, key: str) -> Iterator[bytes]:
        return self._real.read_chunks(key)


async def test_복사를_시작할_때_없어진_원본은_건너뛴다(maker: BackupMaker) -> None:
    maker.put_blob(BLOB_ONE, b"kept")
    job, options = await maker.start()
    deps = replace(maker.deps(), blobs=_GhostBlobs(LocalBlobSource(maker.data_dir)))

    result = await maker.run(job, options, deps=deps)

    assert result.end is BackupEnd.SUCCEEDED
    with zipfile.ZipFile(maker.root / STEM.backup_name) as archive:
        assert BLOB_ONE in archive.namelist()
        assert not any("ghost" in name for name in archive.namelist())


async def test_줄기가_비어_있으면_정해서_작업_행에_적고_세_꼴이_모두_그_줄기를_쓴다(
    maker: BackupMaker,
) -> None:
    (maker.root / STEM.failure_name).write_bytes(b'{"code": "interrupted"}')
    job, options = await maker.start(stem=None)
    taken = STEM.delayed(1)

    result = await maker.run(job, options)

    assert result.name == taken.backup_name
    row = await maker.row(job)
    assert row.options == BackupJobOptions(BackupTrigger.COMMAND, stem=taken.text).to_mapping()
    assert maker.names() == sorted([STEM.failure_name, taken.backup_name])


async def test_가장_최근_백업의_크기에_십_퍼센트를_더한_값이_남은_자리보다_크면_시작하지_않는다(
    maker: BackupMaker,
) -> None:
    previous = BackupStem(STARTED.replace(hour=1), "daily")
    write_backup(
        maker.root / previous.backup_name, header_of(new_id(), previous).to_json(), extra=1000
    )
    size = (maker.root / previous.backup_name).stat().st_size
    maker.free_space = lambda _folder: size  # 필요한 자리는 크기의 1.1배라 모자란다.
    job, options = await maker.start()

    result = await maker.run(job, options)

    assert (result.end, result.code) == (BackupEnd.FAILED, "no_space")
    record = _record(maker)
    assert record["code"] == "no_space"
    assert record["required_bytes"] == -(-size * 110 // 100)
    assert record["free_bytes"] == size
    assert maker.names() == sorted([previous.backup_name, STEM.failure_name])
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.NO_SPACE)


async def test_다_된_백업이_없으면_남은_자리를_보지_않는다(maker: BackupMaker) -> None:
    maker.free_space = lambda _folder: 0
    job, options = await maker.start()

    assert (await maker.run(job, options)).end is BackupEnd.SUCCEEDED


async def test_남은_자리가_딱_필요한_만큼이면_만든다(maker: BackupMaker) -> None:
    previous = BackupStem(STARTED.replace(hour=1), "daily")
    write_backup(maker.root / previous.backup_name, header_of(new_id(), previous).to_json())
    size = (maker.root / previous.backup_name).stat().st_size
    maker.free_space = lambda _folder: -(-size * 110 // 100)
    job, options = await maker.start()

    assert (await maker.run(job, options)).end is BackupEnd.SUCCEEDED


async def test_도구가_실패하면_dump_failed이고_만들던_파일은_지우고_기록을_놓는다(
    maker: BackupMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    monkeypatch.setenv("FAKE_PG_STDERR", "표지-글-비밀")
    job, options = await maker.start()

    result = await maker.run(job, options)

    assert (result.end, result.code) == (BackupEnd.FAILED, "dump_failed")
    assert (result.tool, result.tool_exit_code) == ("pg_dump", 1)
    assert maker.names() == [STEM.failure_name]
    record = _record(maker)
    assert record["code"] == "dump_failed"
    assert record["job_id"] == str(job.id)
    assert "required_bytes" not in record
    assert "표지-글-비밀" not in (maker.root / STEM.failure_name).read_text(encoding="utf-8")
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.DUMP_FAILED)


class _Refusal:
    async def __aenter__(self) -> Transaction:
        raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "데이터베이스를 잠시 쓸 수 없다")

    async def __aexit__(self, *exception: object) -> None:
        return None


class _UnreachableDatabase:
    """어느 작업 단위도 열지 못하는, 데이터베이스에 닿지 못하는 때."""

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return _Refusal()


async def test_도구가_실패했고_데이터베이스에도_닿지_못하면_database_unreachable이다(
    maker: BackupMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    job, options = await maker.start()
    deps = replace(maker.deps(), unit_of_work=_UnreachableDatabase())

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.code) == (BackupEnd.FAILED, "database_unreachable")
    assert _record(maker)["code"] == "database_unreachable"
    # 작업을 닫지 못했다. 기록이 놓였으므로 다음에 본 쪽이 그 코드로 닫는다.
    assert (await maker.row(job)).status is JobStatus.RUNNING


class _UnreachableOnceWritten:
    """다 쓴 `.partial`이 폴더에 있는 동안에는 데이터베이스에 닿지 못하는 작업 단위다. 쓰는 동안은
    기한을 늘리는 주기가 길어 작업 단위를 열 일이 없으므로, 닿지 못하는 때는 이름을 바꾸기 직전의
    기한 늘리기 하나다."""

    def __init__(self, inner: PostgresUnitOfWork, partial: Path) -> None:
        self._inner = inner
        self._partial = partial

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return _Refusal() if self._partial.exists() else self._inner.begin()


async def test_이름을_바꾸기_직전에_데이터베이스에_닿지_못해도_다_쓴_백업은_버리지_않는다(
    maker: BackupMaker,
) -> None:
    job, options = await maker.start()
    flaky = _UnreachableOnceWritten(
        PostgresUnitOfWork(maker.engine), maker.root / STEM.partial_name
    )
    deps = replace(maker.deps(), unit_of_work=flaky)

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.name) == (BackupEnd.SUCCEEDED, STEM.backup_name)
    assert maker.names() == [STEM.backup_name]
    assert (await maker.row(job)).status is JobStatus.SUCCEEDED


class _BrokenBlobs:
    def __init__(self, real: BlobSource) -> None:
        self._real = real

    def keys(self) -> list[str]:
        return self._real.keys()

    def read_chunks(self, key: str) -> Iterator[bytes]:
        def chunks() -> Iterator[bytes]:
            yield b"da"
            raise BlobCopyError("원본을 읽지 못했다")

        return chunks()


async def test_원본을_읽다_실패하면_blob_copy_failed이다(maker: BackupMaker) -> None:
    maker.put_blob(BLOB_ONE, b"data")
    job, options = await maker.start()
    deps = replace(maker.deps(), blobs=_BrokenBlobs(LocalBlobSource(maker.data_dir)))

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.code) == (BackupEnd.FAILED, "blob_copy_failed")
    assert maker.names() == [STEM.failure_name]


async def test_만드는_중인_파일을_만들지_못하면_write_failed이다(maker: BackupMaker) -> None:
    (maker.root / STEM.partial_name).mkdir()  # 같은 이름의 폴더가 있어 파일을 새로 만들 수 없다.
    job, options = await maker.start()

    result = await maker.run(job, options)

    assert (result.end, result.code) == (BackupEnd.FAILED, "write_failed")
    assert _record(maker)["code"] == "write_failed"


class _FullDiskWriter:
    def __init__(self, real: BackupWriter) -> None:
        self._real = real

    def write_small(self, name: str, data: bytes) -> MemberDigest:
        return self._real.write_small(name, data)

    def write_stream(self, name: str, chunks: Iterable[bytes]) -> MemberDigest:
        raise BackupFolderFullError("백업 폴더에 남은 자리가 없다")

    def finish(self) -> None:
        self._real.finish()

    def abort(self) -> None:
        self._real.abort()


class _FullDiskFolder(LocalBackupFolder):
    def create_partial(self, stem: BackupStem) -> BackupWriter:
        return _FullDiskWriter(super().create_partial(stem))


async def test_쓰다가_남은_자리가_없으면_no_space이고_필요한_자리는_적지_않는다(
    maker: BackupMaker,
) -> None:
    job, options = await maker.start()
    deps = replace(maker.deps(), folder=_FullDiskFolder(maker.root))

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.code) == (BackupEnd.FAILED, "no_space")
    record = _record(maker)
    assert record["code"] == "no_space"
    assert "required_bytes" not in record
    assert "free_bytes" not in record
    assert maker.names() == [STEM.failure_name]


class _OneChunkThenFullWriter(_FullDiskWriter):
    """덤프의 첫 조각을 받은 뒤에 자리가 없다고 실패하는 쓰기."""

    def write_stream(self, name: str, chunks: Iterable[bytes]) -> MemberDigest:
        if name == "database.pgdump":
            next(iter(chunks))
        raise BackupFolderFullError("백업 폴더에 남은 자리가 없다")


class _OneChunkThenFullFolder(LocalBackupFolder):
    def create_partial(self, stem: BackupStem) -> BackupWriter:
        return _OneChunkThenFullWriter(super().create_partial(stem))


class _ClosureTrackingTools:
    """덤프 제너레이터가 닫히면 `closed`를 세우는 도구. 실제 도구라면 이때 자식 프로세스를
    멈춘다."""

    def __init__(self) -> None:
        self.closed = threading.Event()

    def dump(
        self,
        *,
        stderr: ToolStderr = ToolStderr.DISCARD,
        cancel: threading.Event | None = None,
    ) -> Generator[bytes, None, None]:
        try:
            yield DEFAULT_DUMP
            yield DEFAULT_DUMP
        finally:
            self.closed.set()

    def verify(self, dump: Iterable[bytes], *, stderr: ToolStderr = ToolStderr.DISCARD) -> None:
        raise AssertionError("백업 만들기는 덤프를 풀어 보지 않는다")

    def restore(
        self,
        dump: Iterable[bytes],
        *,
        after_dump_sql: str | None = None,
        stderr: ToolStderr = ToolStderr.DISCARD,
    ) -> None:
        raise AssertionError("백업 만들기는 되돌리지 않는다")


async def test_쓰다가_실패하면_덤프_도구를_가비지_수거를_기다리지_않고_바로_멈춘다(
    maker: BackupMaker,
) -> None:
    job, options = await maker.start()
    tools = _ClosureTrackingTools()
    deps = replace(maker.deps(), tools=tools, folder=_OneChunkThenFullFolder(maker.root))

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.code) == (BackupEnd.FAILED, "no_space")
    assert tools.closed.is_set()


async def test_실패_기록이_이미_있으면_놓지_않고_그_기록의_코드로_작업을_닫는다(
    maker: BackupMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    earlier = BackupFailureRecord(
        name=STEM.backup_name,
        started_at=STARTED,
        finished_at=STARTED,
        trigger=BackupTrigger.COMMAND,
        schedule_id=None,
        schedule_name=None,
        job_id=None,
        code=ErrorCode.INTERRUPTED.value,
    )
    maker.folder.put_failure(STEM, earlier)
    before = (maker.root / STEM.failure_name).read_bytes()
    job, options = await maker.start()

    result = await maker.run(job, options)

    assert (result.end, result.code) == (BackupEnd.FAILED, "interrupted")
    assert (maker.root / STEM.failure_name).read_bytes() == before
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)


class _UnwritableRecordFolder(LocalBackupFolder):
    def put_failure(self, stem: BackupStem, record: BackupFailureRecord) -> FailurePlacement:
        raise BackupFolderError("실패 기록을 쓰지 못했다")


async def test_실패_기록을_쓰지_못하면_작업은_실패로_닫히고_옵션에_표시가_남는다(
    maker: BackupMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    job, options = await maker.start()
    deps = replace(maker.deps(), folder=_UnwritableRecordFolder(maker.root))

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.code) == (BackupEnd.FAILED, "dump_failed")
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.DUMP_FAILED)
    assert (
        row.options
        == BackupJobOptions(
            BackupTrigger.COMMAND, stem=STEM.text, record_unwritten=True
        ).to_mapping()
    )
    assert maker.names() == []


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """문 파일이 생길 때까지 덤프가 끝나지 않게 하는 가짜 도구의 문."""
    path = tmp_path / "dump-gate"
    monkeypatch.setenv("FAKE_PG_DUMP_GATE", str(path))
    return path


async def test_만드는_도중_다른_쪽이_작업을_가져가면_이름을_바꾸지_않고_기록도_남기지_않는다(
    maker: BackupMaker, gate: Path
) -> None:
    job, options = await maker.start()
    running = asyncio.create_task(maker.run(job, options))
    await until(lambda: (maker.root / STEM.partial_name).exists())
    await maker.take_over(job)

    gate.write_bytes(b"open")
    result = await asyncio.wait_for(running, 60)

    assert result.end is BackupEnd.LOST
    assert maker.names() == []
    row = await maker.row(job)
    assert (row.status, row.worker_id) == (JobStatus.RUNNING, "가져간-쪽")


async def test_기한을_늘리는_쪽이_먼저_알아채도_같은_끝이다(maker: BackupMaker, gate: Path) -> None:
    maker.lease_seconds = 0.3  # 0.1초마다 기한을 늘려 본다.
    job, options = await maker.start()
    running = asyncio.create_task(maker.run(job, options))
    await until(lambda: (maker.root / STEM.partial_name).exists())
    await maker.take_over(job)

    result = await asyncio.wait_for(running, 60)  # 문을 열지 않아도 멈춘다.

    assert result.end is BackupEnd.LOST
    assert maker.names() == []
    assert (await maker.row(job)).worker_id == "가져간-쪽"


async def test_백업이_도는_동안_작업_담당_기록의_기한이_늘어난다(
    maker: BackupMaker, gate: Path
) -> None:
    maker.lease_seconds = 0.3
    ticks = itertools.count()
    deps = replace(maker.deps(), clock=lambda: STARTED + timedelta(seconds=next(ticks)))
    job, options = await maker.start()
    stop = asyncio.Event()
    running = asyncio.create_task(maker.run(job, options, deps=deps, stop=stop))
    await until(lambda: (maker.root / STEM.partial_name).exists())

    # 가짜 시계의 첫 값이 STARTED라 첫 갱신은 처음 기한과 같은 값을 쓴다. 기한이 늘어 보이려면
    # 갱신이 두 번 끝나야 하고 그 시간은 기계의 부하에 따라 달라서, 정한 시간만 자지 않고 값이
    # 바뀔 때까지 본다. 갱신이 멈췄으면 30초 남짓 뒤에 아래 단언이 실패한다.
    still = await maker.row(job)
    for _ in range(600):
        if still.leased_until != job.leased_until:
            break
        await asyncio.sleep(0.05)
        still = await maker.row(job)
    stop.set()
    await asyncio.wait_for(running, 60)

    assert (still.status, still.worker_id) == (JobStatus.RUNNING, WORKER)
    assert still.leased_until is not None
    assert job.leased_until is not None
    assert still.leased_until > job.leased_until


async def test_끊으라는_신호를_받으면_interrupted로_닫고_만들던_파일을_지운다(
    maker: BackupMaker, gate: Path
) -> None:
    job, options = await maker.start()
    stop = asyncio.Event()
    running = asyncio.create_task(maker.run(job, options, stop=stop))
    await until(lambda: (maker.root / STEM.partial_name).exists())

    stop.set()
    result = await asyncio.wait_for(running, 60)

    assert (result.end, result.code) == (BackupEnd.FAILED, "interrupted")
    assert maker.names() == [STEM.failure_name]
    assert _record(maker)["code"] == "interrupted"
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)


class _DyingTools:
    """덤프를 한 조각 낸 뒤 `release`가 서면 종료 코드 1로 죽는 도구. 신호가 선 다음에 도구가 죽는
    순서를 정확히 만든다."""

    def __init__(self, release: threading.Event) -> None:
        self._release = release

    def dump(
        self,
        *,
        stderr: ToolStderr = ToolStderr.DISCARD,
        cancel: threading.Event | None = None,
    ) -> Generator[bytes, None, None]:
        yield DEFAULT_DUMP
        self._release.wait(30)
        raise DatabaseToolError("pg_dump", 1)

    def verify(self, dump: Iterable[bytes], *, stderr: ToolStderr = ToolStderr.DISCARD) -> None:
        raise AssertionError("백업 만들기는 덤프를 풀어 보지 않는다")

    def restore(
        self,
        dump: Iterable[bytes],
        *,
        after_dump_sql: str | None = None,
        stderr: ToolStderr = ToolStderr.DISCARD,
    ) -> None:
        raise AssertionError("백업 만들기는 되돌리지 않는다")


class _SilentUntilCancelledTools(_DyingTools):
    """덤프를 한 조각 낸 뒤 조각을 내지 않고 막혀 있다가, 받은 취소 알림이 서면 실제 도구가 죽은
    것처럼 종료 코드 1로 실패하는 도구. 알림을 받지 못하면 막힌 채 시험이 시간 초과로 실패하므로
    알림을 안 넘긴 쪽을 곧바로 가른다."""

    def __init__(self) -> None:
        super().__init__(threading.Event())
        self.waiting = threading.Event()  # 첫 조각 뒤 다음 조각을 기다리며 막히기 시작했다.

    def dump(
        self,
        *,
        stderr: ToolStderr = ToolStderr.DISCARD,
        cancel: threading.Event | None = None,
    ) -> Generator[bytes, None, None]:
        yield DEFAULT_DUMP
        self.waiting.set()
        if cancel is None:
            # 알림을 받지 못한 도구는 막힌 채 남는다(실제 도구라면 조각을 내지 않고 기다린다).
            time.sleep(20)
        else:
            cancel.wait(60)
        raise DatabaseToolError("pg_dump", 1)


async def test_신호가_서면_조각을_기다리며_막힌_덤프_도구도_멈추고_interrupted로_닫는다(
    maker: BackupMaker,
) -> None:
    job, options = await maker.start()
    tools = _SilentUntilCancelledTools()
    deps = replace(maker.deps(), tools=tools)
    stop = asyncio.Event()
    running = asyncio.create_task(maker.run(job, options, deps=deps, stop=stop))
    # 도구가 막힌 뒤에 신호를 보낸다. 먼저 보내면 첫 조각에서 취소를 알아채 알림을 넘기는지 가르지
    # 못한다.
    await until(tools.waiting.is_set)

    stop.set()
    result = await asyncio.wait_for(running, 10)  # 도구가 막힌 60초를 기다리지 않는다.

    assert (result.end, result.code) == (BackupEnd.FAILED, "interrupted")
    assert maker.names() == [STEM.failure_name]
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)


async def test_신호가_선_뒤에_도구가_죽어도_실패의_까닭은_interrupted이다(
    maker: BackupMaker,
) -> None:
    # Windows의 `CTRL_BREAK_EVENT`는 같은 프로세스 그룹의 덤프 도구에도 닿아 도구가 죽는다. 도구가
    # 죽은 까닭이 신호이므로 `dump_failed`로 닫으면 사람이 도구를 의심하게 된다.
    release = threading.Event()
    job, options = await maker.start()
    deps = replace(maker.deps(), tools=_DyingTools(release))
    stop = asyncio.Event()
    running = asyncio.create_task(maker.run(job, options, deps=deps, stop=stop))
    await until(lambda: (maker.root / STEM.partial_name).exists())

    stop.set()
    await asyncio.sleep(0.2)  # 이벤트 루프가 신호를 보고 스레드에 멈추라고 알릴 틈을 준다.
    release.set()
    result = await asyncio.wait_for(running, 60)

    assert (result.end, result.code) == (BackupEnd.FAILED, "interrupted")
    assert _record(maker)["code"] == "interrupted"
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
