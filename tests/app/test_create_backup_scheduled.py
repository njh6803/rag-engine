"""예약이 만드는 백업과 그 끝의 보관 정리(backup-upgrade 티켓 11, 명세 "백업 예약", "보관 정리",
"백업을 만드는 차례", 스토리 2, 11, 12, 25, 26).

백업을 만드는 유스케이스(`create_backup`)를 실제 테스트 PostgreSQL과 실제 임시 폴더 위에서 돌린다.
도구는 앞머리에 끼운 가짜 도구다(`BackupMaker`). 예약이 시킨 작업은 줄기를 정하는 때 그 예약을 다시
읽어, 지워졌거나 꺼져 있으면 백업 없이 작업을 닫는다.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_maker import BackupMaker, until
from tests.support.backup_schedule_world import (
    add_backup_schedule,
    put_manual_backup,
    put_scheduled_backup,
)
from tests.support.backup_world import STARTED
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.backup_schedules import BackupSchedules
from rag_engine.app.create_backup import BackupEnd, CreateBackupDeps
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import BackupFolderError, BackupStem, BackupTrigger
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.ports import BackupFolder

WAIT_SECONDS = 60.0


@pytest.fixture
def maker(engine: AsyncEngine, tmp_path: Path) -> BackupMaker:
    root = tmp_path / "backups"
    root.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    return BackupMaker(engine, PostgresUnitOfWork(engine), root, data)


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """문 파일이 생길 때까지 덤프가 끝나지 않게 하는 가짜 도구의 문."""
    path = tmp_path / "dump-gate"
    monkeypatch.setenv("FAKE_PG_DUMP_GATE", str(path))
    return path


async def _nightly(maker: BackupMaker, *, retention: int = 7) -> BackupSchedule:
    return await add_backup_schedule(
        maker.unit_of_work, "nightly", retention=retention, next_run_at=STARTED
    )


def _put_old(maker: BackupMaker, schedule: BackupSchedule, count: int) -> list[BackupStem]:
    return [
        put_scheduled_backup(maker.folder, maker.root, schedule, STARTED - timedelta(days=n + 1))
        for n in range(count)
    ]


def _backup_names(maker: BackupMaker) -> list[str]:
    return sorted(name for name in maker.names() if name.endswith(".backup"))


async def test_예약의_백업은_꼬리가_예약의_이름이고_머리_정보에_예약을_적는다(
    maker: BackupMaker,
) -> None:
    nightly = await _nightly(maker)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)

    result = await maker.run(job, options)

    stem = BackupStem(STARTED, "nightly")
    assert (result.end, result.name) == (BackupEnd.SUCCEEDED, stem.backup_name)
    header = maker.folder.read_header(stem)
    assert header is not None
    assert (header.trigger, header.schedule_id, header.schedule_name, header.job_id) == (
        BackupTrigger.SCHEDULE,
        nightly.id,
        "nightly",
        job.id,
    )
    row = await maker.row(job)
    assert (row.status, row.options["stem"]) == (JobStatus.SUCCEEDED, stem.text)


async def test_예약의_백업이_성공하면_그_직후_보관_개수를_넘는_옛_백업을_지운다(
    maker: BackupMaker,
) -> None:
    nightly = await _nightly(maker, retention=2)
    old = _put_old(maker, nightly, 3)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)

    result = await maker.run(job, options)

    new = BackupStem(STARTED, "nightly")
    assert result.end is BackupEnd.SUCCEEDED
    assert _backup_names(maker) == sorted([new.backup_name, old[0].backup_name])
    assert sorted(result.deleted) == sorted(stem.backup_name for stem in old[1:])


async def test_시계가_거꾸로_가서_옛_백업의_시각이_더_늦어도_방금_만든_백업은_남긴다(
    maker: BackupMaker,
) -> None:
    nightly = await _nightly(maker, retention=1)
    future = [
        put_scheduled_backup(maker.folder, maker.root, nightly, STARTED + timedelta(days=n))
        for n in (1, 2)
    ]
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)

    result = await maker.run(job, options)

    new = BackupStem(STARTED, "nightly")
    assert (result.end, _backup_names(maker)) == (BackupEnd.SUCCEEDED, [new.backup_name])
    assert sorted(result.deleted) == sorted(stem.backup_name for stem in future)


@pytest.mark.parametrize("trigger", [BackupTrigger.NOW, BackupTrigger.COMMAND])
async def test_지금_백업과_명령으로_만든_백업은_성공해도_예약의_백업을_지우지_않는다(
    maker: BackupMaker, trigger: BackupTrigger
) -> None:
    nightly = await _nightly(maker, retention=1)
    old = _put_old(maker, nightly, 3)
    job, options = await maker.start(BackupStem(STARTED, trigger.value), trigger=trigger)

    result = await maker.run(job, options)

    assert result.end is BackupEnd.SUCCEEDED
    assert result.deleted == ()
    assert {stem.backup_name for stem in old} <= set(maker.names())


async def test_예약의_백업이_실패하면_옛_백업을_지우지_않고_실패_기록에_예약을_적는다(
    maker: BackupMaker, monkeypatch: pytest.MonkeyPatch
) -> None:
    nightly = await _nightly(maker, retention=1)
    old = _put_old(maker, nightly, 3)
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)

    result = await maker.run(job, options)

    stem = BackupStem(STARTED, "nightly")
    assert (result.end, result.code) == (BackupEnd.FAILED, "dump_failed")
    assert result.deleted == ()
    assert {item.backup_name for item in old} <= set(maker.names())
    record = json.loads((maker.root / stem.failure_name).read_bytes())
    assert (record["schedule_id"], record["schedule_name"], record["trigger"]) == (
        str(nightly.id),
        "nightly",
        "schedule",
    )


@pytest.mark.parametrize("how", ["off", "deleted"])
async def test_시작할_때_예약이_꺼졌거나_지워졌으면_백업_없이_성공으로_닫고_기록을_남기지_않는다(
    maker: BackupMaker, how: str
) -> None:
    nightly = await _nightly(maker)
    old = _put_old(maker, nightly, 2)
    schedules = BackupSchedules(maker.unit_of_work, SEOUL_CALCULATOR)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)
    if how == "off":
        await schedules.disable("nightly", now=STARTED)
    else:
        await schedules.delete("nightly")

    result = await maker.run(job, options)

    assert (result.end, result.name, result.deleted) == (BackupEnd.SKIPPED, None, ())
    row = await maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.SUCCEEDED, None)
    assert maker.names() == sorted(stem.backup_name for stem in old)


@pytest.mark.parametrize("how", ["off", "deleted"])
async def test_예약의_백업이_도는_동안_끄거나_지워도_끝까지_만들고_보관_정리만_하지_않는다(
    maker: BackupMaker, gate: Path, how: str
) -> None:
    nightly = await _nightly(maker, retention=1)
    old = _put_old(maker, nightly, 3)
    schedules = BackupSchedules(maker.unit_of_work, SEOUL_CALCULATOR)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)
    running = asyncio.create_task(maker.run(job, options))
    await until(lambda: any(name.endswith(".partial") for name in maker.names()))
    if how == "off":
        await schedules.disable("nightly", now=STARTED)
    else:
        await schedules.delete("nightly")

    gate.write_bytes(b"open")
    result = await asyncio.wait_for(running, WAIT_SECONDS)

    new = BackupStem(STARTED, "nightly")
    assert (result.end, result.deleted) == (BackupEnd.SUCCEEDED, ())
    assert _backup_names(maker) == sorted([new.backup_name, *(stem.backup_name for stem in old)])
    assert (await maker.row(job)).status is JobStatus.SUCCEEDED


def maker_deps_with(maker: BackupMaker, folder: BackupFolder) -> CreateBackupDeps:
    """꾸러미에서 백업 폴더만 바꾼다."""
    return replace(maker.deps(), folder=folder)


class _CannotDelete(LocalBackupFolder):
    """지우는 호출이 모두 폴더 오류로 끝나는 백업 폴더."""

    def delete_finished(self, stem: BackupStem) -> bool:
        raise BackupFolderError("지우지 못했다")


async def test_보관_정리가_지우지_못해도_만든_백업은_성공으로_남는다(maker: BackupMaker) -> None:
    nightly = await _nightly(maker, retention=1)
    old = _put_old(maker, nightly, 2)
    stuck = _CannotDelete(maker.root)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)
    deps = maker_deps_with(maker, stuck)

    result = await maker.run(job, options, deps=deps)

    assert (result.end, result.deleted) == (BackupEnd.SUCCEEDED, ())
    assert (await maker.row(job)).status is JobStatus.SUCCEEDED
    assert {stem.backup_name for stem in old} <= set(maker.names())


async def test_보관_정리가_뜻밖의_예외로_실패해도_백업은_성공으로_남고_로그를_남긴다(
    maker: BackupMaker, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    nightly = await _nightly(maker, retention=1)
    old = _put_old(maker, nightly, 2)

    async def broken(*_arguments: object) -> list[str]:
        raise RuntimeError("정리가 뜻밖에 실패했다")

    monkeypatch.setattr("rag_engine.app.create_backup.retain_backups", broken)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)

    result = await maker.run(job, options)

    assert (result.end, result.deleted) == (BackupEnd.SUCCEEDED, ())
    assert (await maker.row(job)).status is JobStatus.SUCCEEDED
    assert {stem.backup_name for stem in old} <= set(maker.names())
    assert [record.getMessage() for record in caplog.records] == ["backup_retention_failed"]


class _TakenOverAfterRename(LocalBackupFolder):
    """이름을 바꾼 직후 다른 쪽이 그 작업을 가져간 것처럼 담당을 바꾼다."""

    def __init__(self, root: Path, after: Callable[[], None]) -> None:
        super().__init__(root)
        self._after = after

    def complete(self, stem: BackupStem) -> None:
        super().complete(stem)
        self._after()


async def test_이름을_바꾼_뒤_작업을_다른_쪽이_가져가_닫지_못했으면_보관_정리를_하지_않는다(
    maker: BackupMaker,
) -> None:
    nightly = await _nightly(maker, retention=1)
    old = _put_old(maker, nightly, 2)
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)
    loop = asyncio.get_running_loop()

    def take_over() -> None:
        asyncio.run_coroutine_threadsafe(maker.take_over(job), loop).result(WAIT_SECONDS)

    deps = maker_deps_with(maker, _TakenOverAfterRename(maker.root, take_over))

    result = await maker.run(job, options, deps=deps)

    new = BackupStem(STARTED, "nightly")
    assert (result.end, result.deleted) == (BackupEnd.SUCCEEDED, ())
    assert {new.backup_name, *(stem.backup_name for stem in old)} <= set(maker.names())
    assert (await maker.row(job)).status is JobStatus.RUNNING


async def test_손으로_만든_백업은_예약의_백업이_성공해도_그대로_남는다(maker: BackupMaker) -> None:
    nightly = await _nightly(maker, retention=1)
    manual = [
        put_manual_backup(maker.folder, maker.root, "now", STARTED - timedelta(days=9)),
        put_manual_backup(maker.folder, maker.root, "command", STARTED - timedelta(days=8)),
    ]
    job, options = await maker.start(None, trigger=BackupTrigger.SCHEDULE, schedule_id=nightly.id)

    await maker.run(job, options)

    assert {stem.backup_name for stem in manual} <= set(maker.names())
