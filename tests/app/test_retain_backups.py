"""보관 정리(backup-upgrade 티켓 11, 명세 "보관 정리", "백업 폴더에 두는 것", 스토리 11, 25, 26).

예약의 백업이 성공한 직후 그 작업이 하는 정리를 실제 테스트 PostgreSQL(예약의 켜짐과 보관 개수)과
실제 임시 폴더(백업 파일과 실패 기록) 위에서 돌린다. 후보는 꼬리가 그 예약의 이름인 다 된 백업이고,
머리 정보에 적힌 예약의 ID가 같은 것만 최근 것부터 세어 보관 개수를 넘는 것을 지운다.
"""

import asyncio
import threading
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_schedule_world import (
    add_backup_schedule,
    put_failure_record,
    put_manual_backup,
    put_scheduled_backup,
    schedule_named,
)
from tests.support.backup_world import STARTED, write_backup
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.backup_schedules import BackupSchedules
from rag_engine.app.retain_backups import retain_backups
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import BackupEntry, BackupFolderError, BackupStem
from rag_engine.domain.identifiers import new_id


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "backups"
    folder.mkdir()
    return folder


@pytest.fixture
def folder(root: Path) -> LocalBackupFolder:
    return LocalBackupFolder(root)


def _names(root: Path) -> list[str]:
    return sorted(path.name for path in root.iterdir())


async def _nightly(engine: AsyncEngine, *, retention: int) -> BackupSchedule:
    return await add_backup_schedule(
        PostgresUnitOfWork(engine), "nightly", retention=retention, next_run_at=STARTED
    )


async def test_보관_개수를_넘는_그_예약의_백업만_지우고_최근_것을_남긴다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=3)
    stems = [
        put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=n)) for n in range(6)
    ]

    deleted = await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert sorted(deleted) == sorted(stem.backup_name for stem in stems[3:])
    assert _names(root) == sorted(stem.backup_name for stem in stems[:3])


async def test_정리를_거치지_못한_옛_백업도_함께_세어_한꺼번에_지운다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    for n in range(10):
        put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=n))

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert _names(root) == [BackupStem(STARTED, "nightly").backup_name]


async def test_개수_안이면_아무것도_지우지_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=3)
    for n in range(3):
        put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=n))
    before = _names(root)

    deleted = await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert deleted == []
    assert _names(root) == before


async def test_지금_백업과_명령으로_만든_백업은_개수를_넘어도_지우지_않고_세지도_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    mine = put_scheduled_backup(folder, root, nightly, STARTED)
    old_now = put_manual_backup(folder, root, "now", STARTED - timedelta(days=1))
    old_command = put_manual_backup(folder, root, "command", STARTED - timedelta(days=2))
    older = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=3))

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert _names(root) == sorted([mine.backup_name, old_now.backup_name, old_command.backup_name])
    assert older.backup_name not in _names(root)


async def test_다른_예약의_백업은_지우지_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    weekly = await add_backup_schedule(
        PostgresUnitOfWork(engine), "weekly", retention=1, next_run_at=STARTED
    )
    put_scheduled_backup(folder, root, nightly, STARTED)
    put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))
    others = [
        put_scheduled_backup(folder, root, weekly, STARTED - timedelta(days=n)) for n in range(4)
    ]

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert {stem.backup_name for stem in others} <= set(_names(root))


async def test_같은_이름의_지운_예약이_만든_백업은_세지도_지우지도_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    ghost = put_scheduled_backup(
        folder, root, nightly, STARTED - timedelta(days=2), schedule_id=new_id()
    )
    mine = put_scheduled_backup(folder, root, nightly, STARTED)
    older = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert _names(root) == sorted([mine.backup_name, ghost.backup_name])
    assert older.backup_name not in _names(root)


async def test_머리_정보를_읽을_수_없는_파일은_세지도_지우지도_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    broken = BackupStem(STARTED - timedelta(days=5), "nightly")
    write_backup(root / broken.backup_name, b"{not json")
    put_scheduled_backup(folder, root, nightly, STARTED)
    older = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert broken.backup_name in _names(root)
    assert older.backup_name not in _names(root)


async def test_끝이_잘려_목차가_없는_백업도_앞머리의_머리_정보로_센다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    mine = put_scheduled_backup(folder, root, nightly, STARTED)
    truncated = put_scheduled_backup(
        folder, root, nightly, STARTED - timedelta(days=1), extra=20_000
    )
    path = root / truncated.backup_name
    path.write_bytes(path.read_bytes()[:10_000])

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert _names(root) == [mine.backup_name]


async def test_남긴_백업_가운데_가장_오래된_것보다_오래된_그_예약의_실패_기록을_함께_지운다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=2)
    kept_new = put_scheduled_backup(folder, root, nightly, STARTED)
    kept_old = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=2))
    put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=4))
    newer_failure = put_failure_record(folder, nightly, STARTED - timedelta(days=1))
    older_failure = put_failure_record(folder, nightly, STARTED - timedelta(days=3))
    oldest_failure = put_failure_record(folder, nightly, STARTED - timedelta(days=5))

    deleted = await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert _names(root) == sorted(
        [kept_new.backup_name, kept_old.backup_name, newer_failure.failure_name]
    )
    assert older_failure.failure_name in deleted
    assert oldest_failure.failure_name in deleted


async def test_다른_예약과_지운_예약과_예약이_빈_실패_기록은_지우지_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    put_scheduled_backup(folder, root, nightly, STARTED)
    ghost_failure = put_failure_record(
        folder, nightly, STARTED - timedelta(days=3), schedule_id=new_id()
    )
    blank_failure = put_failure_record(folder, nightly, STARTED - timedelta(days=4), blank_id=True)

    await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert {ghost_failure.failure_name, blank_failure.failure_name} <= set(_names(root))


async def test_실패_기록만_있고_남길_백업이_없으면_실패_기록은_지우지_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    failure = put_failure_record(folder, nightly, STARTED - timedelta(days=3))

    deleted = await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert deleted == []
    assert _names(root) == [failure.failure_name]


@pytest.mark.parametrize("how", ["off", "deleted"])
async def test_꺼졌거나_지워진_예약은_자기가_만든_백업을_지우지_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder, how: str
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    nightly = await _nightly(engine, retention=1)
    for n in range(4):
        put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=n))
    schedules = BackupSchedules(unit_of_work, SEOUL_CALCULATOR)
    if how == "off":
        await schedules.disable("nightly", now=STARTED)
    else:
        await schedules.delete("nightly")
    before = _names(root)

    deleted = await retain_backups(unit_of_work, folder, nightly.id)

    assert deleted == []
    assert _names(root) == before


async def test_보관_개수는_정리하는_때_저장된_값을_쓴다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    nightly = await _nightly(engine, retention=5)
    for n in range(5):
        put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=n))
    await BackupSchedules(unit_of_work, SEOUL_CALCULATOR).update(
        "nightly", schedule=None, retention=2, now=STARTED
    )
    assert (await schedule_named(unit_of_work, "nightly")).retention == 2

    await retain_backups(unit_of_work, folder, nightly.id)

    assert len(_names(root)) == 2


class _FailsToDelete(LocalBackupFolder):
    """어느 줄기를 지울 때만 폴더 오류를 낸다."""

    def __init__(self, root: Path, stuck: Callable[[BackupStem], bool]) -> None:
        super().__init__(root)
        self._stuck = stuck

    def delete_finished(self, stem: BackupStem) -> bool:
        if self._stuck(stem):
            raise BackupFolderError("지우지 못했다")
        return super().delete_finished(stem)


async def test_하나를_지우지_못해도_나머지는_지우고_지운_이름만_낸다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    put_scheduled_backup(folder, root, nightly, STARTED)
    stuck = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))
    other = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=2))
    blocking = _FailsToDelete(root, lambda stem: stem == stuck)

    deleted = await retain_backups(PostgresUnitOfWork(engine), blocking, nightly.id)

    assert deleted == [other.backup_name]
    assert stuck.backup_name in _names(root)


async def test_지우지_못해_남은_백업도_남긴_것으로_세어_그보다_새_실패_기록은_지우지_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    put_scheduled_backup(folder, root, nightly, STARTED)
    stuck = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=2))
    newer_failure = put_failure_record(folder, nightly, STARTED - timedelta(days=1))
    older_failure = put_failure_record(folder, nightly, STARTED - timedelta(days=3))
    blocking = _FailsToDelete(root, lambda stem: stem == stuck)

    deleted = await retain_backups(PostgresUnitOfWork(engine), blocking, nightly.id)

    assert deleted == [older_failure.failure_name]
    assert newer_failure.failure_name in _names(root)


async def test_같은_줄기의_백업과_실패_기록이_함께_있으면_지운_두_파일의_이름을_모두_낸다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    put_scheduled_backup(folder, root, nightly, STARTED)
    old = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))
    put_failure_record(folder, nightly, STARTED - timedelta(days=1))

    deleted = await retain_backups(PostgresUnitOfWork(engine), folder, nightly.id)

    assert deleted == [old.backup_name, old.failure_name]
    assert _names(root) == [BackupStem(STARTED, "nightly").backup_name]


class _FailsAfterBackup(LocalBackupFolder):
    """백업은 지우고 실패 기록은 못 지워 폴더 오류를 낸다."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self._where = root

    def delete_finished(self, stem: BackupStem) -> bool:
        (self._where / stem.backup_name).unlink()
        raise BackupFolderError("실패 기록을 지우지 못했다")


async def test_백업을_지운_뒤_실패_기록을_못_지워도_이미_지운_백업의_이름은_낸다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    put_scheduled_backup(folder, root, nightly, STARTED)
    old = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))
    put_failure_record(folder, nightly, STARTED - timedelta(days=1))

    deleted = await retain_backups(PostgresUnitOfWork(engine), _FailsAfterBackup(root), nightly.id)

    assert deleted == [old.backup_name]
    assert old.failure_name in _names(root)


class _BlocksWhileScanning(LocalBackupFolder):
    """훑기에서 풀어 줄 때까지 멈춰 정리가 파일을 다루는 동안을 흉내 낸다."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.entered = threading.Event()
        self.release = threading.Event()

    def scan(self) -> list[BackupEntry]:
        self.entered.set()
        assert self.release.wait(timeout=60)
        return super().scan()


async def test_정리가_끝날_때까지_예약을_끄는_요청은_기다린다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    nightly = await _nightly(engine, retention=1)
    put_scheduled_backup(folder, root, nightly, STARTED)
    put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))
    blocking = _BlocksWhileScanning(root)
    retention = asyncio.create_task(retain_backups(unit_of_work, blocking, nightly.id))
    try:
        assert await asyncio.to_thread(blocking.entered.wait, 60)
        disabling = asyncio.create_task(
            BackupSchedules(unit_of_work, SEOUL_CALCULATOR).disable("nightly", now=STARTED)
        )

        finished, _ = await asyncio.wait({disabling}, timeout=1.0)
        blocking.release.set()
        await retention
        await disabling
    finally:
        blocking.release.set()

    assert finished == set()
    assert not (await schedule_named(unit_of_work, "nightly")).enabled


async def test_같은_예약의_정리_둘이_겹쳐도_서로의_백업을_모두_지우지는_않는다(
    engine: AsyncEngine, root: Path, folder: LocalBackupFolder
) -> None:
    nightly = await _nightly(engine, retention=1)
    first = put_scheduled_backup(folder, root, nightly, STARTED)
    second = put_scheduled_backup(folder, root, nightly, STARTED - timedelta(days=1))
    unit_of_work = PostgresUnitOfWork(engine)

    await asyncio.gather(
        retain_backups(unit_of_work, folder, nightly.id, keep=first),
        retain_backups(unit_of_work, folder, nightly.id, keep=second),
    )

    assert len(_names(root)) == 1
