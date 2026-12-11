"""끊긴 백업 닫기(backup-upgrade 티켓 05, 명세 "한 번에 하나와 끊긴 백업", 스토리 27, 28).

실제 테스트 PostgreSQL 위에 도는 `backup` 작업 행(옵션 칸에 줄기를 적은 것과 비운 것)을 놓고, 실제
임시 폴더에 파일을 놓은 채 시계를 기한 너머로 옮겨 닫는다. 작업자가 만드는 중인 백업과 맞댄 시험은
`test_backup_worker.py`가 본다.
"""

import asyncio
import json
import os
from collections.abc import AsyncGenerator, Awaitable, Callable, Coroutine
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import (
    CLOSER,
    LATER,
    LEASE_SECONDS,
    STARTED,
    BackupWorld,
    header_of,
    write_backup,
)

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.close_interrupted_backups import (
    BackupClosing,
    ClosingKind,
    sweep_stray_partials,
)
from rag_engine.domain.backups import (
    BackupFailureRecord,
    BackupFolderError,
    BackupStem,
    BackupTrigger,
    FailurePlacement,
)
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork

STEM = BackupStem(STARTED, "now")
DAILY = BackupStem(STARTED, "daily")


@pytest.fixture
def world(engine: AsyncEngine, tmp_path: Path) -> BackupWorld:
    root = tmp_path / "backups"
    root.mkdir()
    return BackupWorld(engine, PostgresUnitOfWork(engine), root, LocalBackupFolder(root))


def _record(world: BackupWorld, stem: BackupStem) -> dict[str, object]:
    return json.loads((world.root / stem.failure_name).read_bytes())


def _place(world: BackupWorld, stem: BackupStem, code: str) -> None:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=STARTED,
        finished_at=STARTED,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=None,
        code=code,
    )
    world.folder.put_failure(stem, record)


async def test_기한이_지난_작업은_partial을_지우고_기록_하나를_남겨_실패로_닫는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.partial_name).write_bytes(b"half")

    closings = await world.close()

    assert world.names() == [STEM.failure_name]
    assert _record(world, STEM) == {
        "format": 1,
        "name": STEM.backup_name,
        "started_at": "2026-12-06T17:00:00Z",
        "finished_at": "2026-12-06T18:00:00Z",
        "trigger": "now",
        "job_id": str(job_id),
        "code": "interrupted",
    }
    job = await world.job(job_id)
    assert (job.status, job.last_error_code, job.finished_at) == (
        JobStatus.FAILED,
        ErrorCode.INTERRUPTED,
        LATER,
    )
    assert job.options == {"trigger": "now", "stem": STEM.text}
    assert closings == [BackupClosing(ClosingKind.FAILED, STEM.backup_name, job_id, "interrupted")]


async def test_예약이_만들려던_백업의_기록에는_예약의_ID와_이름이_든다(world: BackupWorld) -> None:
    schedule_id = await world.add_schedule("daily")
    await world.add_job(trigger=BackupTrigger.SCHEDULE, schedule_id=schedule_id, stem=DAILY)

    await world.close()

    record = _record(world, DAILY)
    assert record["trigger"] == "schedule"
    assert record["schedule_id"] == str(schedule_id)
    assert record["schedule_name"] == "daily"


async def test_기한이_지나지_않은_작업은_건드리지_않는다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM, leased_until=LATER + timedelta(seconds=1))
    (world.root / STEM.partial_name).write_bytes(b"half")

    closings = await world.close()

    assert closings == []
    assert world.names() == [STEM.partial_name]
    assert (await world.job(job_id)).status is JobStatus.RUNNING


async def test_닫을_작업도_치울_파일도_없으면_아무것도_하지_않는다(world: BackupWorld) -> None:
    assert await world.close() == []
    assert world.names() == []


async def test_실패_기록이_놓인_채_작업이_도는_상태로_남았으면_그_기록의_코드로_닫는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)
    _place(world, STEM, "interrupted")
    before = (world.root / STEM.failure_name).read_bytes()

    await world.close()

    assert world.names() == [STEM.failure_name]
    assert (world.root / STEM.failure_name).read_bytes() == before
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)


async def test_코드를_알_수_없는_기록이_놓여_있으면_내부_오류로_닫는다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    _place(world, STEM, "unknown_code_for_test")

    await world.close()

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)


class _RacingFolder(LocalBackupFolder):
    """실패 기록을 놓으려는 순간 다른 쪽이 먼저 기록을 놓은 것처럼 만든다."""

    def put_failure(self, stem: BackupStem, record: BackupFailureRecord) -> FailurePlacement:
        super().put_failure(stem, replace(record, code="internal_error"))
        return super().put_failure(stem, record)


async def test_다른_쪽이_먼저_놓은_기록이_그대로이고_작업은_그_기록의_코드로_닫힌다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)

    closings = await world.close(folder=_RacingFolder(world.root))

    assert world.names() == [STEM.failure_name]
    assert _record(world, STEM)["code"] == "internal_error"
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)
    assert closings == [
        BackupClosing(ClosingKind.FAILED, STEM.backup_name, job_id, "internal_error")
    ]


async def test_작업의_다_된_백업이_있으면_기록_없이_성공으로_닫는다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    write_backup(world.root / STEM.backup_name, header_of(job_id, STEM).to_json())
    (world.root / STEM.partial_name).write_bytes(b"half")

    closings = await world.close()

    assert world.names() == [STEM.backup_name]
    job = await world.job(job_id)
    assert (job.status, job.last_error_code, job.finished_at) == (JobStatus.SUCCEEDED, None, LATER)
    assert closings == [BackupClosing(ClosingKind.SUCCEEDED, STEM.backup_name, job_id, None)]


async def test_같은_이름이어도_머리_정보의_작업_ID가_다르면_성공으로_닫지_않는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)
    path = world.root / STEM.backup_name
    write_backup(path, header_of(new_id(), STEM).to_json())
    before = path.read_bytes()

    await world.close()

    assert path.read_bytes() == before
    assert world.names() == [STEM.backup_name, STEM.failure_name]
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)


async def test_머리_정보를_읽을_수_없는_같은_이름의_파일도_성공으로_닫지_않는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.backup_name).write_bytes(b"not a zip")

    await world.close()

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
    assert (world.root / STEM.backup_name).read_bytes() == b"not a zip"


async def test_줄기가_빈_작업은_시작_시각과_꼬리로_지은_줄기를_행에_적고_그_줄기로_닫는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job()

    await world.close()

    assert world.names() == [STEM.failure_name]
    job = await world.job(job_id)
    assert job.options == {"trigger": "now", "stem": STEM.text}
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)


async def test_줄기가_빈_예약_작업의_꼬리는_예약의_이름이다(world: BackupWorld) -> None:
    schedule_id = await world.add_schedule("daily")
    job_id = await world.add_job(trigger=BackupTrigger.SCHEDULE, schedule_id=schedule_id)

    await world.close()

    assert world.names() == [DAILY.failure_name]
    assert (await world.job(job_id)).options["stem"] == DAILY.text


async def test_지을_줄기의_파일이_이미_있으면_일_초_늦춘_줄기를_잡는다(world: BackupWorld) -> None:
    job_id = await world.add_job()
    (world.root / STEM.backup_name).write_bytes("다른 작업의 백업".encode())
    later = STEM.delayed(1)

    await world.close()

    assert world.names() == [STEM.backup_name, later.failure_name]
    assert (await world.job(job_id)).options["stem"] == later.text


async def test_줄기를_이틀_늦춰야_하면_빈_줄기가_나올_때까지_늦춘다(world: BackupWorld) -> None:
    await world.add_job()
    (world.root / STEM.backup_name).write_bytes(b"1")
    (world.root / STEM.delayed(1).partial_name).write_bytes(b"2")
    (world.root / STEM.delayed(2).failure_name).write_bytes(b"3")

    await world.close()

    assert STEM.delayed(3).failure_name in world.names()


async def test_지운_예약의_줄기_빈_작업은_기록_없이_성공으로_닫는다(world: BackupWorld) -> None:
    job_id = await world.add_job(trigger=BackupTrigger.SCHEDULE, schedule_id=new_id())

    closings = await world.close()

    assert world.names() == []
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.SUCCEEDED, None)
    assert "stem" not in job.options
    assert closings == [BackupClosing(ClosingKind.SKIPPED, None, job_id, None)]


async def test_옵션을_읽을_수_없는_작업은_내부_오류로_닫고_파일을_만들지_않는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(options={})

    await world.close()

    assert world.names() == []
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)


async def test_두_연결이_함께_닫으려_해도_한쪽만_가져가고_기록은_하나다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.partial_name).write_bytes(b"half")

    first, second = await asyncio.gather(
        world.close(closer="닫는-쪽-1"), world.close(closer="닫는-쪽-2")
    )

    assert sorted(len(result) for result in (first, second)) == [0, 1]
    assert world.names() == [STEM.failure_name]
    assert (await world.job(job_id)).status is JobStatus.FAILED


async def test_partial을_지우지_못하면_닫기가_멈추고_작업은_새_기한으로_도는_채로_남는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.partial_name).mkdir()

    closings = await world.close()

    assert closings == [BackupClosing(ClosingKind.STOPPED, STEM.backup_name, job_id, None)]
    job = await world.job(job_id)
    assert (job.status, job.worker_id, job.attempts) == (JobStatus.RUNNING, CLOSER, 2)
    assert job.leased_until == LATER + timedelta(seconds=LEASE_SECONDS)
    assert job.options == {"trigger": "now", "stem": STEM.text, "close_stopped": True}
    assert world.names() == [STEM.partial_name]


async def test_멈춘_작업은_새_기한이_지나기_전에는_다시_닫지_않는다(world: BackupWorld) -> None:
    await world.add_job(stem=STEM)
    (world.root / STEM.partial_name).mkdir()
    await world.close()

    again = await world.close(now=LATER + timedelta(seconds=LEASE_SECONDS - 1), closer="다른-쪽")

    assert again == []


async def test_멈춘_뒤_기한이_지나_다시_지우지_못해도_partial을_두고_실패로_닫는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.partial_name).mkdir()
    await world.close()

    closings = await world.close(now=LATER + timedelta(seconds=LEASE_SECONDS), closer="다른-쪽")

    assert world.names() == [STEM.partial_name, STEM.failure_name]
    assert (world.root / STEM.partial_name).is_dir()
    assert closings == [BackupClosing(ClosingKind.FAILED, STEM.backup_name, job_id, "interrupted")]
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
    assert job.options == {"trigger": "now", "stem": STEM.text, "close_stopped": True}


async def test_실패_기록을_놓지_못해도_작업은_실패로_닫고_표시를_남긴다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.failure_name).mkdir()

    closings = await world.close()

    assert (world.root / STEM.failure_name).is_dir()
    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
    assert job.options == {"trigger": "now", "stem": STEM.text, "record_unwritten": True}
    assert closings == [BackupClosing(ClosingKind.FAILED, STEM.backup_name, job_id, "interrupted")]


class _StealingFolder(LocalBackupFolder):
    """기록을 놓기 직전에 다른 닫는 쪽이 같은 작업을 가져간 것처럼 만든다."""

    def __init__(
        self,
        root: Path,
        loop: asyncio.AbstractEventLoop,
        steal: Callable[[], Coroutine[None, None, None]],
    ) -> None:
        super().__init__(root)
        self._loop = loop
        self._steal = steal

    def put_failure(self, stem: BackupStem, record: BackupFailureRecord) -> FailurePlacement:
        asyncio.run_coroutine_threadsafe(self._steal(), self._loop).result(timeout=30)
        return super().put_failure(stem, record)


async def test_닫는_사이_다른_쪽이_작업을_가져가면_더_쓰지_않고_예외도_내지_않는다(
    world: BackupWorld,
) -> None:
    job_id = await world.add_job(stem=STEM)

    async def steal() -> None:
        async with world.unit_of_work.begin() as transaction:
            taken = await transaction.jobs.claim_expired_backup(
                "다른-쪽", LATER + timedelta(seconds=LEASE_SECONDS), LEASE_SECONDS
            )
        assert taken is not None

    stealing = _StealingFolder(world.root, asyncio.get_running_loop(), steal)

    closings = await world.close(folder=stealing)

    assert closings == []
    job = await world.job(job_id)
    assert (job.status, job.worker_id) == (JobStatus.RUNNING, "다른-쪽")


@pytest.mark.parametrize(
    ("tail", "trigger", "schedule_name"),
    [("now", "now", None), ("command", "command", None), ("daily", "schedule", "daily")],
)
async def test_작업_행_없이_남은_partial은_지우고_이름에서_얻은_칸으로_기록을_남긴다(
    world: BackupWorld, tail: str, trigger: str, schedule_name: str | None
) -> None:
    stem = BackupStem(STARTED, tail)
    (world.root / stem.partial_name).write_bytes(b"half")

    closings = await world.close()

    assert world.names() == [stem.failure_name]
    expected: dict[str, object] = {
        "format": 1,
        "name": stem.backup_name,
        "started_at": "2026-12-06T17:00:00Z",
        "finished_at": "2026-12-06T18:00:00Z",
        "trigger": trigger,
        "job_id": None,
        "code": "interrupted",
    }
    if schedule_name is not None:
        expected["schedule_name"] = schedule_name
    assert _record(world, stem) == expected
    assert closings == [BackupClosing(ClosingKind.PARTIAL_REMOVED, stem.backup_name, None, None)]


async def test_그_줄기의_기록이_이미_있으면_partial만_지우고_새로_놓지_않는다(
    world: BackupWorld,
) -> None:
    _place(world, STEM, "internal_error")
    (world.root / STEM.partial_name).write_bytes(b"half")
    before = (world.root / STEM.failure_name).read_bytes()

    await world.close()

    assert world.names() == [STEM.failure_name]
    assert (world.root / STEM.failure_name).read_bytes() == before


async def test_도는_백업_작업이_있으면_partial을_지우지_않는다(world: BackupWorld) -> None:
    await world.add_job(stem=DAILY, leased_until=LATER + timedelta(minutes=5))
    (world.root / DAILY.partial_name).write_bytes(b"half")
    (world.root / STEM.partial_name).write_bytes(b"stale")

    closings = await world.close()

    assert closings == []
    assert world.names() == sorted([DAILY.partial_name, STEM.partial_name])


async def test_대기_중인_백업_작업만_있으면_남은_partial을_치운다(world: BackupWorld) -> None:
    await world.add_job(status=JobStatus.QUEUED, leased_until=None)
    (world.root / STEM.partial_name).write_bytes(b"stale")

    await world.close()

    assert world.names() == [STEM.failure_name]


async def test_세_꼴이_아닌_파일과_하위_폴더와_링크는_건드리지_않는다(
    world: BackupWorld, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.write_bytes(b"keep")
    (world.root / "notes.txt").write_bytes("메모".encode())
    (world.root / "sub").mkdir()
    (world.root / "sub" / STEM.partial_name).write_bytes(b"inner")
    (world.root / DAILY.partial_name).mkdir()
    link = BackupStem(STARTED, "link")
    (world.root / link.partial_name).symlink_to(outside)
    (world.root / STEM.partial_name).write_bytes(b"stale")

    await world.close()

    assert (world.root / "notes.txt").read_bytes() == "메모".encode()
    assert (world.root / "sub" / STEM.partial_name).read_bytes() == b"inner"
    assert (world.root / DAILY.partial_name).is_dir()
    assert (world.root / link.partial_name).is_symlink()
    assert outside.read_bytes() == b"keep"
    assert (world.root / STEM.failure_name).exists()
    assert not (world.root / DAILY.failure_name).exists()
    assert not (world.root / link.failure_name).exists()


class _StuckFolder(LocalBackupFolder):
    """지금 만드는 쪽이 열어 둔 파일처럼 `.partial`을 지우지 못한다."""

    def delete_partial(self, stem: BackupStem) -> bool:
        raise BackupFolderError("지우지 못했다")


async def test_남은_partial을_지우지_못하면_파일을_두고_넘어가며_예외를_내지_않는다(
    world: BackupWorld,
) -> None:
    (world.root / STEM.partial_name).write_bytes(b"stale")

    closings = await world.close(folder=_StuckFolder(world.root))

    assert closings == []
    assert world.names() == [STEM.partial_name]


class _VanishingFolder(LocalBackupFolder):
    """훑은 뒤 지우기 전에 그 백업이 다 되어 이름이 바뀐 것처럼 파일을 없앤다."""

    def delete_partial(self, stem: BackupStem) -> bool:
        os.unlink(self._root / stem.partial_name)
        return super().delete_partial(stem)


async def test_지우려는_순간_partial이_이미_없으면_기록을_남기지_않는다(world: BackupWorld) -> None:
    (world.root / STEM.partial_name).write_bytes(b"stale")

    closings = await world.close(folder=_VanishingFolder(world.root))

    assert closings == []
    assert world.names() == []


class _FireAfterFirstTransaction:
    """첫 트랜잭션이 끝난 직후 한 번 `hook`을 돌리는 작업 단위. 그 사이에 백업이 시작한 것을
    만든다."""

    def __init__(self, inner: UnitOfWork, hook: Callable[[], Awaitable[None]]) -> None:
        self._inner = inner
        self._hook = hook
        self._fired = False

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[Transaction]:
        async with self._inner.begin() as transaction:
            yield transaction
        if not self._fired:
            self._fired = True
            await self._hook()


async def test_폴더를_먼저_훑고_작업_행을_뒤에_보면_새_백업의_partial이_남는다(
    world: BackupWorld,
) -> None:
    started_later = BackupStem(STARTED + timedelta(minutes=30), "daily")
    (world.root / STEM.partial_name).write_bytes(b"stale")

    async def a_backup_starts() -> None:
        await world.add_job(stem=started_later, leased_until=LATER + timedelta(hours=1))
        (world.root / started_later.partial_name).write_bytes(b"new")

    uow = _FireAfterFirstTransaction(world.unit_of_work, a_backup_starts)

    await sweep_stray_partials(uow, world.folder, now=LATER)

    assert (world.root / started_later.partial_name).read_bytes() == b"new"
    assert not (world.root / started_later.failure_name).exists()
