"""백업 폴더 어댑터(backup-upgrade 티켓 05, 명세 "백업 폴더에 두는 것", "한 번에 하나와 끊긴 백업").

실제 임시 폴더에서 세 꼴 훑기, `.partial` 지우기, 머리 정보 읽기, 실패 기록 놓기를 본다. 세 꼴이
아닌 파일과 하위 폴더와 링크는 건드리지 않는다.
"""

import json
import os
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest

from rag_engine.adapters import backup_folder
from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFailureRecord,
    BackupFolderError,
    BackupHeader,
    BackupHeaderError,
    BackupShape,
    BackupStem,
    BackupTrigger,
)

STARTED = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
JOB_ID = UUID("01990000-0000-7000-8000-000000000001")
STEM = BackupStem(STARTED, "daily")
HEADER = BackupHeader(
    format=1,
    product="rag-engine",
    release="1.2.0",
    schema_revision="0007",
    started_at=STARTED,
    trigger=BackupTrigger.NOW,
    schedule_id=None,
    schedule_name=None,
    job_id=JOB_ID,
)


def _record(code: str = "interrupted", stem: BackupStem = STEM) -> BackupFailureRecord:
    return BackupFailureRecord(
        name=stem.backup_name,
        started_at=STARTED,
        finished_at=STARTED + timedelta(minutes=10),
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=JOB_ID,
        code=code,
    )


def _write_backup(path: Path, header: bytes = HEADER.to_json(), *, extra: int = 0) -> None:
    """머리 정보를 첫 멤버로 담은 작은 zip(압축하지 않는다)을 쓴다. `extra`는 뒤에 붙일 멤버의
    크기다."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("manifest.json", header)
        archive.writestr("database.pgdump", b"d" * extra)


@pytest.fixture
def folder(tmp_path: Path) -> LocalBackupFolder:
    return LocalBackupFolder(tmp_path)


def test_훑기는_세_꼴의_파일을_줄기와_크기와_함께_낸다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    other = BackupStem(STARTED, "weekly")
    (tmp_path / STEM.backup_name).write_bytes(b"12345")
    (tmp_path / STEM.partial_name).write_bytes(b"123")
    (tmp_path / other.failure_name).write_bytes(b"1234567")

    found = folder.scan()

    assert sorted(found, key=lambda entry: (entry.stem.tail, entry.shape)) == [
        BackupEntry(STEM, BackupShape.BACKUP, 5),
        BackupEntry(STEM, BackupShape.PARTIAL, 3),
        BackupEntry(other, BackupShape.FAILED, 7),
    ]


def test_훑기는_세_꼴이_아닌_파일과_하위_폴더와_링크를_내지_않는다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "backups"
    root.mkdir()
    (root / "notes.txt").write_text("메모")
    (root / "rag-engine-20261206T170000Z-daily.backup.tmp").write_bytes(b"x")
    (root / ".rag-engine-20261206T170000Z-daily.failed.json.abc.tmp").write_bytes(b"x")
    (root / "rag-engine-20261206T170001Z-daily.backup").mkdir()
    (root / "rag-engine-20261206T170002Z-daily.backup.partial").mkdir()
    (outside / "real.backup").write_bytes(b"x")
    (root / "rag-engine-20261206T170003Z-daily.backup").symlink_to(outside / "real.backup")
    (root / "sub").mkdir()
    (root / "sub" / STEM.backup_name).write_bytes(b"x")
    (root / STEM.backup_name).write_bytes(b"ok")

    assert LocalBackupFolder(root).scan() == [BackupEntry(STEM, BackupShape.BACKUP, 2)]


def test_폴더가_비어_있으면_훑기도_비어_있다(folder: LocalBackupFolder) -> None:
    assert folder.scan() == []


def test_줄기가_차지된_것은_세_꼴_어느_것이든_폴더든_본다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    for name in (STEM.backup_name, STEM.partial_name, STEM.failure_name):
        (tmp_path / name).mkdir()
        assert folder.stem_taken(STEM)
        (tmp_path / name).rmdir()

    assert not folder.stem_taken(STEM)


def test_partial_지우기는_지우면_참이고_이미_없으면_거짓이다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    (tmp_path / STEM.partial_name).write_bytes(b"half")

    assert folder.delete_partial(STEM) is True
    assert not (tmp_path / STEM.partial_name).exists()
    assert folder.delete_partial(STEM) is False


def test_partial_지우기는_다른_꼴의_같은_줄기_파일을_건드리지_않는다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    (tmp_path / STEM.backup_name).write_bytes(b"done")
    (tmp_path / STEM.failure_name).write_bytes(b"{}")

    assert folder.delete_partial(STEM) is False
    assert (tmp_path / STEM.backup_name).read_bytes() == b"done"
    assert (tmp_path / STEM.failure_name).read_bytes() == b"{}"


def test_partial이_폴더면_지우기는_이미_없다가_아닌_오류로_실패하고_폴더는_남는다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    (tmp_path / STEM.partial_name).mkdir()
    (tmp_path / STEM.partial_name / "inside").write_bytes(b"x")

    with pytest.raises(BackupFolderError):
        folder.delete_partial(STEM)

    assert (tmp_path / STEM.partial_name / "inside").read_bytes() == b"x"


def test_partial이_링크면_지우기는_오류로_실패하고_가리키는_파일은_남는다(
    tmp_path: Path,
) -> None:
    root = tmp_path / "backups"
    root.mkdir()
    target = tmp_path / "target"
    target.write_bytes(b"keep")
    (root / STEM.partial_name).symlink_to(target)

    with pytest.raises(BackupFolderError):
        LocalBackupFolder(root).delete_partial(STEM)

    assert target.read_bytes() == b"keep"


def test_머리_정보는_첫_멤버에서_읽는다(tmp_path: Path, folder: LocalBackupFolder) -> None:
    _write_backup(tmp_path / STEM.backup_name)

    assert folder.read_header(STEM) == HEADER


def test_머리_정보는_앞머리만_읽으므로_뒤가_잘리거나_큰_멤버가_뒤따라도_읽는다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    path = tmp_path / STEM.backup_name
    _write_backup(path, extra=300_000)
    path.write_bytes(path.read_bytes()[:100_000])

    assert folder.read_header(STEM) == HEADER


def test_다된_백업이_없으면_머리_정보는_없다(folder: LocalBackupFolder) -> None:
    assert folder.read_header(STEM) is None


def test_다된_백업_이름이_폴더나_링크면_머리_정보는_없다(tmp_path: Path) -> None:
    root = tmp_path / "backups"
    root.mkdir()
    real = tmp_path / "real.backup"
    _write_backup(real)
    other = BackupStem(STARTED, "link")
    (root / STEM.backup_name).mkdir()
    (root / other.backup_name).symlink_to(real)
    folder = LocalBackupFolder(root)

    assert folder.read_header(STEM) is None
    assert folder.read_header(other) is None


@pytest.mark.parametrize("content", [b"", b"not a zip at all", b"PK\x03\x04" + b"\x00" * 10])
def test_zip이_아닌_파일의_머리_정보는_머리_정보_오류다(
    tmp_path: Path, folder: LocalBackupFolder, content: bytes
) -> None:
    (tmp_path / STEM.backup_name).write_bytes(content)

    with pytest.raises(BackupHeaderError):
        folder.read_header(STEM)


def test_첫_멤버가_manifest가_아니면_머리_정보_오류다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    with zipfile.ZipFile(tmp_path / STEM.backup_name, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("database.pgdump", b"d")
        archive.writestr("manifest.json", HEADER.to_json())

    with pytest.raises(BackupHeaderError):
        folder.read_header(STEM)


def test_머리_정보의_글이_꼴에_맞지_않으면_머리_정보_오류다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    _write_backup(tmp_path / STEM.backup_name, b'{"format": 1}')

    with pytest.raises(BackupHeaderError):
        folder.read_header(STEM)


def test_압축한_첫_멤버는_머리_정보_오류다(tmp_path: Path, folder: LocalBackupFolder) -> None:
    with zipfile.ZipFile(tmp_path / STEM.backup_name, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", HEADER.to_json())

    with pytest.raises(BackupHeaderError):
        folder.read_header(STEM)


def test_실패_기록을_놓으면_최종_이름에_기록이_있고_임시_파일은_남지_않는다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    placement = folder.put_failure(STEM, _record())

    assert (placement.placed, placement.code) == (True, "interrupted")
    written = json.loads((tmp_path / STEM.failure_name).read_bytes())
    assert written["code"] == "interrupted"
    assert written["name"] == STEM.backup_name
    assert os.listdir(tmp_path) == [STEM.failure_name]


def test_실패_기록이_이미_있으면_먼저_놓인_기록이_그대로이고_그_코드를_낸다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    folder.put_failure(STEM, _record("dump_failed"))
    before = (tmp_path / STEM.failure_name).read_bytes()

    placement = folder.put_failure(STEM, _record("interrupted"))

    assert (placement.placed, placement.code) == (False, "dump_failed")
    assert (tmp_path / STEM.failure_name).read_bytes() == before
    assert os.listdir(tmp_path) == [STEM.failure_name]


def test_먼저_놓인_기록을_읽을_수_없으면_내부_오류의_코드로_낸다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    (tmp_path / STEM.failure_name).write_bytes(b"{ broken")

    placement = folder.put_failure(STEM, _record())

    assert (placement.placed, placement.code) == (False, "internal_error")
    assert (tmp_path / STEM.failure_name).read_bytes() == b"{ broken"


def test_실패_기록_이름이_폴더면_놓지_못하고_오류로_실패하며_임시_파일이_남지_않는다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    (tmp_path / STEM.failure_name).mkdir()

    with pytest.raises(BackupFolderError):
        folder.put_failure(STEM, _record())

    assert os.listdir(tmp_path) == [STEM.failure_name]


def test_폴더가_사라져_쓸_수_없으면_실패_기록_놓기는_백업_폴더_오류다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path / "gone")

    with pytest.raises(BackupFolderError):
        folder.put_failure(STEM, _record())


def test_실패_기록은_주인만_읽고_쓰는_모드로_만든다(
    monkeypatch: pytest.MonkeyPatch, folder: LocalBackupFolder
) -> None:
    modes: list[int] = []
    real_open = os.open

    def spy(path: str | os.PathLike[str], flags: int, mode: int = 0o777) -> int:
        modes.append(mode)
        return real_open(path, flags, mode)

    monkeypatch.setattr(backup_folder.os, "open", spy)

    folder.put_failure(STEM, _record())

    assert modes == [0o600], f"실패 기록을 연 모드 {[oct(mode) for mode in modes]}"


def test_실패_기록의_코드를_읽는다(tmp_path: Path, folder: LocalBackupFolder) -> None:
    assert folder.read_failure_code(STEM) is None
    folder.put_failure(STEM, _record("no_space"))

    assert folder.read_failure_code(STEM) == "no_space"


def test_읽을_수_없는_실패_기록의_코드는_내부_오류이고_폴더면_기록이_없는_것이다(
    tmp_path: Path, folder: LocalBackupFolder
) -> None:
    (tmp_path / STEM.failure_name).write_bytes(b"{ broken")
    other = BackupStem(STARTED, "weekly")
    (tmp_path / other.failure_name).mkdir()

    assert folder.read_failure_code(STEM) == "internal_error"
    assert folder.read_failure_code(other) is None
