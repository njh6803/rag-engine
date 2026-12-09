"""백업 지우기(backup-upgrade 티켓 08, 명세 "관리 API"의 `delete_backup`, 스토리 23, 37).

실제 테스트 PostgreSQL과 실제 임시 폴더 위에서 본다. 다 된 백업과 실패 기록만 지우고, 만드는 중인
백업(`.partial`, 대기 중이거나 도는 작업에 적힌 줄기의 파일)은 거절한다.
"""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import STARTED, BackupWorld

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.delete_backup import delete_backup
from rag_engine.domain.backups import BackupFailureRecord, BackupStem, BackupTrigger
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.errors import ErrorCode, RequestError

DAILY = BackupStem(STARTED, "daily")
OTHER = BackupStem(STARTED + timedelta(hours=1), "now")


@pytest.fixture
def world(engine: AsyncEngine, tmp_path: Path) -> BackupWorld:
    root = tmp_path / "backups"
    root.mkdir()
    return BackupWorld(engine, PostgresUnitOfWork(engine), root, LocalBackupFolder(root))


def _failure_bytes(stem: BackupStem) -> bytes:
    return BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=None,
        code="interrupted",
    ).to_json()


async def _delete(world: BackupWorld, stem: BackupStem) -> None:
    await delete_backup(world.unit_of_work, world.folder, stem)


async def _rejected(world: BackupWorld, stem: BackupStem) -> ErrorCode:
    with pytest.raises(RequestError) as error:
        await _delete(world, stem)
    return error.value.code


async def test_다_된_백업은_그_이름의_파일만_지운다(world: BackupWorld) -> None:
    (world.root / DAILY.backup_name).write_bytes(b"x")
    (world.root / OTHER.backup_name).write_bytes(b"y")

    await _delete(world, DAILY)

    assert world.names() == [OTHER.backup_name]


async def test_실패_기록도_이름으로_지운다(world: BackupWorld) -> None:
    (world.root / DAILY.failure_name).write_bytes(_failure_bytes(DAILY))

    await _delete(world, DAILY)

    assert world.names() == []


async def test_같은_이름의_다_된_백업과_실패_기록은_함께_지운다(world: BackupWorld) -> None:
    (world.root / DAILY.backup_name).write_bytes(b"x")
    (world.root / DAILY.failure_name).write_bytes(_failure_bytes(DAILY))

    await _delete(world, DAILY)

    assert world.names() == []


async def test_그_이름의_백업이_없으면_찾을_수_없다(world: BackupWorld) -> None:
    (world.root / OTHER.backup_name).write_bytes(b"y")

    assert await _rejected(world, DAILY) is ErrorCode.BACKUP_NOT_FOUND

    assert world.names() == [OTHER.backup_name]


async def test_이름이_같은_폴더는_지우지_않고_찾을_수_없다(world: BackupWorld) -> None:
    (world.root / DAILY.backup_name).mkdir()
    (world.root / DAILY.backup_name / "inside").write_bytes(b"x")

    assert await _rejected(world, DAILY) is ErrorCode.BACKUP_NOT_FOUND

    assert (world.root / DAILY.backup_name / "inside").read_bytes() == b"x"


async def test_만드는_중인_파일이_있으면_거절하고_아무것도_지우지_않는다(
    world: BackupWorld,
) -> None:
    (world.root / DAILY.partial_name).write_bytes(b"half")
    (world.root / DAILY.failure_name).write_bytes(_failure_bytes(DAILY))

    assert await _rejected(world, DAILY) is ErrorCode.BACKUP_IN_PROGRESS

    assert world.names() == [DAILY.partial_name, DAILY.failure_name]


@pytest.mark.parametrize("status", [JobStatus.RUNNING, JobStatus.QUEUED])
async def test_대기_중이거나_도는_작업의_줄기로_된_파일은_거절한다(
    world: BackupWorld, status: JobStatus
) -> None:
    await world.add_job(
        trigger=BackupTrigger.SCHEDULE,
        stem=DAILY,
        status=status,
        leased_until=None if status is JobStatus.QUEUED else STARTED + timedelta(minutes=10),
    )
    (world.root / DAILY.backup_name).write_bytes(b"x")
    (world.root / DAILY.failure_name).write_bytes(_failure_bytes(DAILY))

    assert await _rejected(world, DAILY) is ErrorCode.BACKUP_IN_PROGRESS

    assert world.names() == [DAILY.backup_name, DAILY.failure_name]


async def test_도는_작업이_있어도_다른_줄기의_백업은_지운다(world: BackupWorld) -> None:
    await world.add_job(trigger=BackupTrigger.NOW, stem=OTHER)
    (world.root / DAILY.backup_name).write_bytes(b"x")

    await _delete(world, DAILY)

    assert world.names() == []


async def test_작업이_끝났으면_그_줄기의_파일도_지운다(world: BackupWorld) -> None:
    await world.add_job(trigger=BackupTrigger.NOW, stem=DAILY, status=JobStatus.SUCCEEDED)
    (world.root / DAILY.backup_name).write_bytes(b"x")

    await _delete(world, DAILY)

    assert world.names() == []
