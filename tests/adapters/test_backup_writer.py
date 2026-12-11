"""백업 폴더 어댑터가 백업 파일을 쓰는 몫(backup-upgrade 티켓 06, 명세 "백업 파일", "백업을 만드는
차례").

실제 임시 폴더에 쓰고 표준 라이브러리의 zip으로 다시 읽어 본다. 남은 자리는 정한 값을 내는 함수를
넣어 디스크를 채우지 않는다(명세 "층과 의존성").
"""

import errno
import hashlib
import os
import stat
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.support.backup_world import STARTED

from rag_engine.adapters.backup_folder import LocalBackupFolder, folder_error_of
from rag_engine.domain.backups import (
    BackupFolderError,
    BackupFolderFullError,
    BackupHeader,
    BackupStem,
    BackupTrigger,
)
from rag_engine.domain.identifiers import new_id

STEM = BackupStem(STARTED, "command")


def _header() -> bytes:
    return BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=STARTED,
        trigger=BackupTrigger.COMMAND,
        schedule_id=None,
        schedule_name=None,
        job_id=new_id(),
    ).to_json()


def _write_whole(folder: LocalBackupFolder, stem: BackupStem = STEM) -> None:
    writer = folder.create_partial(stem)
    writer.write_small("manifest.json", _header())
    writer.write_stream("database.pgdump", iter([b"PGDMP", b"-dump"]))
    writer.finish()


def test_만드는_중인_파일은_주인만_읽고_쓰는_모드로_만든다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)

    writer = folder.create_partial(STEM)
    writer.abort()

    mode = stat.S_IMODE(os.stat(tmp_path / STEM.partial_name).st_mode)
    if os.name == "nt":
        # 윈도는 모드의 읽기와 쓰기 비트만 지킨다. 여기서는 만들어진 것만 본다.
        assert mode & stat.S_IWRITE
    else:
        assert mode == 0o600


def test_멤버는_차례대로_들고_내용과_세어_둔_값이_맞다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    writer = folder.create_partial(STEM)

    manifest = writer.write_small("manifest.json", b'{"a": 1}')
    dump = writer.write_stream("database.pgdump", iter([b"abc", b"", b"defg"]))
    writer.finish()
    folder.complete(STEM)

    with zipfile.ZipFile(tmp_path / STEM.backup_name) as archive:
        assert archive.namelist() == ["manifest.json", "database.pgdump"]
        assert archive.read("database.pgdump") == b"abcdefg"
        assert all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist())
    assert (manifest.name, manifest.size) == ("manifest.json", 8)
    assert manifest.sha256 == hashlib.sha256(b'{"a": 1}').hexdigest()
    assert (dump.name, dump.size) == ("database.pgdump", 7)
    assert dump.sha256 == hashlib.sha256(b"abcdefg").hexdigest()


def test_첫_멤버는_크기를_아는_채로_써서_앞머리만_읽어_머리_정보를_얻는다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    _write_whole(folder)
    folder.complete(STEM)

    header = folder.read_header(STEM)

    assert header is not None
    assert header.release == "1.2.0"
    assert header.trigger is BackupTrigger.COMMAND


def test_흘려_넣는_멤버는_zip64로_쓴다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    _write_whole(folder)
    folder.complete(STEM)

    with zipfile.ZipFile(tmp_path / STEM.backup_name) as archive:
        # 크기를 미리 모르는 멤버는 4GiB를 넘어도 쓰도록 zip64의 버전(45)으로 적는다.
        assert archive.getinfo("database.pgdump").extract_version >= 45


def test_이름을_바꾸면_partial이_사라지고_backup이_생긴다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    _write_whole(folder)

    folder.complete(STEM)

    assert sorted(path.name for path in tmp_path.iterdir()) == [STEM.backup_name]


def test_같은_이름의_백업이_이미_있으면_덮어쓰지_않고_오류다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # POSIX의 `rename`은 이미 있는 이름을 말없이 덮어쓴다(Windows는 거절한다). 어느 쪽에서도 같은
    # 일이 나는지 보려고 덮어쓰는 쪽으로 바꿔 끼운다.
    monkeypatch.setattr(os, "rename", os.replace)
    folder = LocalBackupFolder(tmp_path)
    (tmp_path / STEM.backup_name).write_bytes(b"first")
    _write_whole(folder)

    with pytest.raises(BackupFolderError):
        folder.complete(STEM)

    assert (tmp_path / STEM.backup_name).read_bytes() == b"first"
    assert (tmp_path / STEM.partial_name).exists()


def test_이름을_바꾼_뒤_POSIX에서는_백업_폴더도_디스크에_내려쓴다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = LocalBackupFolder(tmp_path)
    _write_whole(folder)
    synced: list[bool] = []
    real_fsync = os.fsync

    def fsync(descriptor: int) -> None:
        synced.append(stat.S_ISDIR(os.fstat(descriptor).st_mode))
        real_fsync(descriptor)

    monkeypatch.setattr(os, "fsync", fsync)

    folder.complete(STEM)

    # 윈도는 폴더를 파일처럼 열 수 없어 내려쓰지 않는다.
    assert any(synced) is (os.name != "nt")


def test_폴더를_내려쓰지_못해도_이미_바꾼_이름을_되돌리지_않는다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = LocalBackupFolder(tmp_path)
    _write_whole(folder)

    def fsync(descriptor: int) -> None:
        raise OSError(errno.EINVAL, "이 폴더는 내려쓰기를 받지 않는다")

    monkeypatch.setattr(os, "fsync", fsync)

    folder.complete(STEM)

    assert sorted(path.name for path in tmp_path.iterdir()) == [STEM.backup_name]


def test_만드는_중인_파일이_이미_없으면_이름을_바꾸지_못한다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)

    with pytest.raises(BackupFolderError):
        folder.complete(STEM)


def test_같은_줄기의_만드는_중인_파일이_이미_있으면_새로_만들지_않는다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    (tmp_path / STEM.partial_name).write_bytes(b"others")

    with pytest.raises(BackupFolderError):
        folder.create_partial(STEM)

    assert (tmp_path / STEM.partial_name).read_bytes() == b"others"


def test_멤버로_흘려_넣는_쪽의_예외는_바꾸지_않고_그대로_올린다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    writer = folder.create_partial(STEM)

    def failing() -> Iterator[bytes]:
        yield b"partial"
        raise RuntimeError("흘려 넣는 쪽의 실패")

    with pytest.raises(RuntimeError, match="흘려 넣는 쪽의 실패"):
        writer.write_stream("database.pgdump", failing())
    writer.abort()


def test_중단한_뒤에는_열린_핸들이_없어_만드는_중인_파일을_지울_수_있다(tmp_path: Path) -> None:
    folder = LocalBackupFolder(tmp_path)
    writer = folder.create_partial(STEM)
    writer.write_small("manifest.json", _header())

    writer.abort()
    writer.abort()  # 두 번째는 아무것도 하지 않는다.

    assert folder.delete_partial(STEM)
    assert list(tmp_path.iterdir()) == []


def test_남은_자리는_넣어_둔_함수가_폴더를_받아_정한_값을_낸다(tmp_path: Path) -> None:
    seen: list[Path] = []

    def reader(path: Path) -> int:
        seen.append(path)
        return 1234

    assert LocalBackupFolder(tmp_path, reader).free_bytes() == 1234
    assert seen == [tmp_path]


def test_남은_자리를_읽지_못하면_폴더_오류다(tmp_path: Path) -> None:
    def reader(path: Path) -> int:
        raise FileNotFoundError

    with pytest.raises(BackupFolderError):
        LocalBackupFolder(tmp_path, reader).free_bytes()


def test_남은_자리가_없다는_운영체제_오류는_자리_부족_오류로_바꾼다() -> None:
    assert isinstance(folder_error_of(OSError(errno.ENOSPC, "no space")), BackupFolderFullError)
    other = folder_error_of(OSError(errno.EACCES, "denied"))
    assert isinstance(other, BackupFolderError)
    assert not isinstance(other, BackupFolderFullError)
    assert "denied" not in str(other)
