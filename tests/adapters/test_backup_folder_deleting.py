"""백업 폴더 어댑터가 지우는 일과 실패 기록을 읽는 일(backup-upgrade 티켓 08, 명세 "관리 API").

실제 임시 폴더에서 본다. 다 된 백업과 실패 기록만 지우고, 링크와 폴더와 만드는 중인 파일과 세 꼴이
아닌 파일은 지우지 않는다.
"""

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.domain.backups import (
    BackupFailureDetail,
    BackupFailureRecord,
    BackupFolderError,
    BackupStem,
    BackupTrigger,
)

STARTED = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
STEM = BackupStem(STARTED, "daily")


@pytest.fixture
def folder(tmp_path: Path) -> LocalBackupFolder:
    return LocalBackupFolder(tmp_path)


def _record(code: str, *, required: int | None = None, free: int | None = None) -> bytes:
    return BackupFailureRecord(
        name=STEM.backup_name,
        started_at=STARTED,
        finished_at=STARTED,
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=None,
        schedule_name="daily",
        job_id=None,
        code=code,
        required_bytes=required,
        free_bytes=free,
    ).to_json()


def test_실패_기록의_코드와_두_수를_읽는다(folder: LocalBackupFolder, tmp_path: Path) -> None:
    (tmp_path / STEM.failure_name).write_bytes(_record("no_space", required=2_200, free=1_100))

    assert folder.read_failure(STEM) == BackupFailureDetail("no_space", 2_200, 1_100)


def test_실패_기록이_없으면_빈_값이다(folder: LocalBackupFolder) -> None:
    assert folder.read_failure(STEM) is None


def test_읽을_수_없는_실패_기록은_내부_오류로_읽는다(
    folder: LocalBackupFolder, tmp_path: Path
) -> None:
    (tmp_path / STEM.failure_name).write_bytes(b"not json")

    assert folder.read_failure(STEM) == BackupFailureDetail("internal_error")


def test_실패_기록의_이름을_폴더가_차지했으면_없는_것으로_읽는다(
    folder: LocalBackupFolder, tmp_path: Path
) -> None:
    (tmp_path / STEM.failure_name).mkdir()

    assert folder.read_failure(STEM) is None


def test_다_된_백업과_실패_기록을_함께_지우고_만드는_중인_파일은_두지_않는다(
    folder: LocalBackupFolder, tmp_path: Path
) -> None:
    (tmp_path / STEM.backup_name).write_bytes(b"backup")
    (tmp_path / STEM.failure_name).write_bytes(_record("interrupted"))
    (tmp_path / STEM.partial_name).write_bytes(b"half")
    (tmp_path / "other.txt").write_bytes(b"x")

    assert folder.delete_finished(STEM) is True

    assert sorted(path.name for path in tmp_path.iterdir()) == ["other.txt", STEM.partial_name]


def test_실패_기록만_있어도_지운다(folder: LocalBackupFolder, tmp_path: Path) -> None:
    (tmp_path / STEM.failure_name).write_bytes(_record("interrupted"))

    assert folder.delete_finished(STEM) is True

    assert list(tmp_path.iterdir()) == []


def test_지울_파일이_없으면_거짓이다(folder: LocalBackupFolder) -> None:
    assert folder.delete_finished(STEM) is False


def test_폴더는_지우지_않고_거짓이다(folder: LocalBackupFolder, tmp_path: Path) -> None:
    (tmp_path / STEM.backup_name).mkdir()
    (tmp_path / STEM.backup_name / "inside").write_bytes(b"x")

    assert folder.delete_finished(STEM) is False

    assert (tmp_path / STEM.backup_name / "inside").read_bytes() == b"x"


def test_링크는_지우지_않고_가리키는_파일도_그대로다(
    folder: LocalBackupFolder, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "secret.txt"
    target.write_bytes(b"secret")
    backups = tmp_path / "backups"
    backups.mkdir()
    link = backups / STEM.backup_name
    try:
        os.symlink(target, link)
    except OSError:
        pytest.fail("이 시험은 심볼릭 링크를 만들 수 있어야 한다")

    assert LocalBackupFolder(backups).delete_finished(STEM) is False

    assert target.read_bytes() == b"secret"
    assert link.is_symlink()


def test_지우지_못하면_폴더_오류다(
    folder: LocalBackupFolder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / STEM.backup_name).write_bytes(b"x")

    def refuse(path: object) -> None:
        raise PermissionError

    monkeypatch.setattr(os, "unlink", refuse)

    with pytest.raises(BackupFolderError):
        folder.delete_finished(STEM)
