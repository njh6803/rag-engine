"""백업 목록(backup-upgrade 티켓 08, 명세 "관리 API", 스토리 19, 20, 21, 22).

실제 테스트 PostgreSQL과 실제 임시 폴더 위에서 본다. 백업 폴더의 세 꼴과 파일이 아직 없는 백업
작업을 한 목록으로 내고, 같은 줄기의 파일이 둘 이상이면 한 줄로 낸다.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import STARTED, BackupWorld

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.list_backups import (
    BackupRow,
    BackupStatus,
    latest_entry_per_stem,
    list_backups,
)
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFailureDetail,
    BackupFailureRecord,
    BackupShape,
    BackupStem,
    BackupTrigger,
)
from rag_engine.domain.entities import JobStatus

DAILY = BackupStem(STARTED, "daily")
NOW = BackupStem(STARTED + timedelta(hours=1), "now")
COMMAND = BackupStem(STARTED + timedelta(hours=2), "command")


def _free_space(_: Path) -> int:
    return 777


@pytest.fixture
def world(engine: AsyncEngine, tmp_path: Path) -> BackupWorld:
    root = tmp_path / "backups"
    root.mkdir()
    # 남은 자리 읽기에는 정한 값을 내는 함수를 끼운다(디스크를 채우지 않는다).
    return BackupWorld(
        engine, PostgresUnitOfWork(engine), root, LocalBackupFolder(root, _free_space)
    )


def _failure(
    world: BackupWorld, stem: BackupStem, code: str, *, required: int | None = None
) -> None:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=None,
        code=code,
        required_bytes=required,
        free_bytes=None if required is None else required // 2,
    )
    (world.root / stem.failure_name).write_bytes(record.to_json())


async def _list(
    world: BackupWorld, *, limit: int = 50, after: BackupStem | None = None
) -> tuple[list[BackupRow], int, int, int]:
    listing = await list_backups(world.unit_of_work, world.folder, limit=limit, after=after)
    return listing.rows, listing.total_count, listing.total_bytes, listing.free_bytes


async def test_다_된_백업은_이름과_크기와_시작과_생성_방법을_낸다(world: BackupWorld) -> None:
    (world.root / DAILY.backup_name).write_bytes(b"x" * 10)

    rows, total_count, total_bytes, free_bytes = await _list(world)

    assert rows == [
        BackupRow(
            name=DAILY.backup_name,
            status=BackupStatus.COMPLETE,
            started_at=STARTED,
            trigger=BackupTrigger.SCHEDULE,
            schedule_name="daily",
            size_bytes=10,
            failure=None,
        )
    ]
    assert (total_count, total_bytes, free_bytes) == (1, 10, 777)


async def test_최근_것부터_내고_꼬리로_생성_방법을_가른다(world: BackupWorld) -> None:
    for stem in (DAILY, NOW, COMMAND):
        (world.root / stem.backup_name).write_bytes(b"x")

    rows, *_ = await _list(world)

    assert [(row.name, row.trigger, row.schedule_name) for row in rows] == [
        (COMMAND.backup_name, BackupTrigger.COMMAND, None),
        (NOW.backup_name, BackupTrigger.NOW, None),
        (DAILY.backup_name, BackupTrigger.SCHEDULE, "daily"),
    ]


async def test_실패_기록은_코드와_두_수를_내고_크기는_비운다(world: BackupWorld) -> None:
    _failure(world, DAILY, "no_space", required=2200)

    rows, _, total_bytes, _ = await _list(world)

    assert rows[0].status is BackupStatus.FAILED
    assert rows[0].size_bytes is None
    assert rows[0].failure == BackupFailureDetail("no_space", 2200, 1100)
    assert total_bytes == 0


async def test_만드는_중인_파일은_만드는_중으로_내고_크기를_센다(world: BackupWorld) -> None:
    (world.root / DAILY.partial_name).write_bytes(b"x" * 7)

    rows, _, total_bytes, _ = await _list(world)

    assert (rows[0].name, rows[0].status, rows[0].size_bytes) == (
        DAILY.backup_name,
        BackupStatus.RUNNING,
        7,
    )
    assert total_bytes == 7


async def test_같은_줄기의_파일이_둘_이상이면_먼저_있는_파일의_한_줄만_낸다(
    world: BackupWorld,
) -> None:
    (world.root / DAILY.backup_name).write_bytes(b"x" * 10)
    _failure(world, DAILY, "interrupted")
    (world.root / NOW.partial_name).write_bytes(b"x" * 3)
    _failure(world, NOW, "interrupted")

    rows, total_count, total_bytes, _ = await _list(world)

    assert [(row.name, row.status) for row in rows] == [
        (NOW.backup_name, BackupStatus.RUNNING),
        (DAILY.backup_name, BackupStatus.COMPLETE),
    ]
    assert rows[1].failure is None
    assert total_count == 2
    assert total_bytes == 13


async def test_세_꼴이_아닌_파일과_하위_폴더는_건드리지_않는다(world: BackupWorld) -> None:
    (world.root / "memo.txt").write_bytes(b"x")
    (world.root / "sub").mkdir()
    (world.root / DAILY.backup_name).write_bytes(b"x")

    rows, total_count, *_ = await _list(world)

    assert [row.name for row in rows] == [DAILY.backup_name]
    assert total_count == 1
    assert world.names() == ["memo.txt", DAILY.backup_name, "sub"]


async def test_쪽을_나누고_마지막으로_본_이름_다음부터_낸다(world: BackupWorld) -> None:
    for stem in (DAILY, NOW, COMMAND):
        (world.root / stem.backup_name).write_bytes(b"x")

    first, total_count, *_ = await _list(world, limit=2)
    second, *_ = await _list(world, limit=2, after=NOW)

    assert [row.name for row in first] == [COMMAND.backup_name, NOW.backup_name]
    assert [row.name for row in second] == [DAILY.backup_name]
    assert total_count == 3


async def test_같은_줄기의_두_파일은_after가_가리키는_이름이_한_줄이다(
    world: BackupWorld,
) -> None:
    (world.root / DAILY.backup_name).write_bytes(b"x")
    _failure(world, DAILY, "interrupted")
    (world.root / NOW.backup_name).write_bytes(b"x")

    first, total_count, *_ = await _list(world, limit=1)
    second, *_ = await _list(world, limit=1, after=NOW)

    assert [row.name for row in first] == [NOW.backup_name]
    assert [row.name for row in second] == [DAILY.backup_name]
    assert total_count == 2


async def test_파일이_없는_백업_작업은_첫_쪽_맨_앞에_두고_limit에_세지_않는다(
    world: BackupWorld,
) -> None:
    await world.add_job(trigger=BackupTrigger.NOW, status=JobStatus.QUEUED, leased_until=None)
    (world.root / DAILY.backup_name).write_bytes(b"x")
    (world.root / NOW.backup_name).write_bytes(b"x")

    first, total_count, *_ = await _list(world, limit=1)
    after, *_ = await _list(world, limit=1, after=NOW)

    assert [(row.name, row.status) for row in first] == [
        (None, BackupStatus.RUNNING),
        (NOW.backup_name, BackupStatus.COMPLETE),
    ]
    assert [row.name for row in after] == [DAILY.backup_name]
    assert total_count == 3


async def test_파일이_없는_작업의_줄은_작업의_옵션에서_줄기와_생성_방법을_읽는다(
    world: BackupWorld,
) -> None:
    schedule_id = await world.add_schedule("daily")
    await world.add_job(trigger=BackupTrigger.SCHEDULE, schedule_id=schedule_id, stem=DAILY)

    rows, total_count, total_bytes, _ = await _list(world)

    assert rows == [
        BackupRow(
            name=DAILY.backup_name,
            status=BackupStatus.RUNNING,
            started_at=STARTED,
            trigger=BackupTrigger.SCHEDULE,
            schedule_name="daily",
            size_bytes=None,
            failure=None,
        )
    ]
    assert (total_count, total_bytes) == (1, 0)


async def test_지운_예약의_작업이면_예약_이름이_빈_값이다(world: BackupWorld) -> None:
    schedule_id = await world.add_schedule("gone")
    await world.add_job(trigger=BackupTrigger.SCHEDULE, schedule_id=schedule_id)
    async with world.engine.begin() as connection:
        await connection.exec_driver_sql("DELETE FROM backup_schedules")

    rows, *_ = await _list(world)

    assert (rows[0].trigger, rows[0].schedule_name) == (BackupTrigger.SCHEDULE, None)


async def test_작업의_줄기로_된_파일이_폴더에_있으면_파일의_줄로만_낸다(
    world: BackupWorld,
) -> None:
    await world.add_job(trigger=BackupTrigger.NOW, stem=NOW)
    (world.root / NOW.backup_name).write_bytes(b"x" * 4)

    rows, total_count, *_ = await _list(world)

    assert [(row.name, row.status, row.size_bytes) for row in rows] == [
        (NOW.backup_name, BackupStatus.COMPLETE, 4)
    ]
    assert total_count == 1


@pytest.mark.parametrize("shape", [BackupShape.BACKUP, BackupShape.PARTIAL, BackupShape.FAILED])
async def test_작업의_줄기로_된_어느_꼴의_파일이든_한_줄이다(
    world: BackupWorld, shape: BackupShape
) -> None:
    await world.add_job(trigger=BackupTrigger.NOW, stem=NOW)
    (world.root / NOW.file_name(shape)).write_bytes(
        BackupFailureRecord(
            name=NOW.backup_name,
            started_at=STARTED,
            finished_at=STARTED,
            trigger=BackupTrigger.NOW,
            schedule_id=None,
            schedule_name=None,
            job_id=None,
            code="interrupted",
        ).to_json()
        if shape is BackupShape.FAILED
        else b"x"
    )

    rows, total_count, *_ = await _list(world)

    assert [row.name for row in rows] == [NOW.backup_name]
    assert total_count == 1


async def test_줄기가_아직_없는_작업의_줄은_이름과_시작이_빈_값이다(world: BackupWorld) -> None:
    await world.add_job(trigger=BackupTrigger.NOW, status=JobStatus.QUEUED, leased_until=None)

    rows, *_ = await _list(world)

    assert rows == [
        BackupRow(
            name=None,
            status=BackupStatus.RUNNING,
            started_at=None,
            trigger=BackupTrigger.NOW,
            schedule_name=None,
            size_bytes=None,
            failure=None,
        )
    ]


async def test_읽을_수_없는_옵션의_작업은_줄을_내지_않는다(world: BackupWorld) -> None:
    await world.add_job(options={"trigger": "엉뚱한-값"})

    rows, total_count, *_ = await _list(world)

    assert (rows, total_count) == ([], 0)


async def test_백업_파일의_속은_열지_않는다(world: BackupWorld) -> None:
    (world.root / DAILY.backup_name).write_bytes(b"not-a-zip")

    rows, *_ = await _list(world)

    assert rows[0].status is BackupStatus.COMPLETE


async def test_실패_기록을_읽을_수_없으면_내부_오류_코드로_낸다(world: BackupWorld) -> None:
    (world.root / DAILY.failure_name).write_bytes(json.dumps([1]).encode())

    rows, *_ = await _list(world)

    assert rows[0].failure == BackupFailureDetail("internal_error")


def test_줄기마다_먼저_있는_파일_하나만_남기고_최근_것부터_세운다() -> None:
    later = BackupStem(datetime(2026, 12, 7, tzinfo=UTC), "daily")
    entries = [
        BackupEntry(DAILY, BackupShape.FAILED, 5),
        BackupEntry(later, BackupShape.PARTIAL, 6),
        BackupEntry(DAILY, BackupShape.BACKUP, 7),
        BackupEntry(later, BackupShape.FAILED, 8),
    ]

    assert latest_entry_per_stem(entries) == [
        BackupEntry(later, BackupShape.PARTIAL, 6),
        BackupEntry(DAILY, BackupShape.BACKUP, 7),
    ]
