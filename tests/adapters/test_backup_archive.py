"""다 된 백업 파일을 zip으로 열어 멤버를 읽는다(backup-upgrade 티켓 07, 명세 "복원"의 확인
1, 2, 6).

복원은 라이브러리의 "모두 풀기"를 쓰지 않는다. 이름을 꼴과 대 본 뒤 멤버를 하나씩 읽으므로, 이
어댑터는 이름과 내용을 낼 뿐 어디에도 풀어 쓰지 않는다.
"""

import os
import zipfile
from pathlib import Path

import pytest
from tests.support.restore_files import BLOB_KEY, STEM, BackupSpec, write_backup

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.domain.backups import BackupArchiveError, BackupNotFoundError


def _folder(tmp_path: Path) -> LocalBackupFolder:
    return LocalBackupFolder(tmp_path)


def test_없는_이름은_찾지_못한다(tmp_path: Path) -> None:
    with pytest.raises(BackupNotFoundError):
        _folder(tmp_path).open_archive(STEM)


def test_폴더는_백업이_아니다(tmp_path: Path) -> None:
    (tmp_path / STEM.backup_name).mkdir()

    with pytest.raises(BackupNotFoundError):
        _folder(tmp_path).open_archive(STEM)


def test_링크는_백업이_아니다(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    target = write_backup(outside, BackupSpec(), STEM)
    root = tmp_path / "backups"
    root.mkdir()
    (root / STEM.backup_name).symlink_to(target)
    with pytest.raises(BackupNotFoundError):
        LocalBackupFolder(root).open_archive(STEM)


def test_링크가_아닌_같은_이름의_보통_파일은_연다(tmp_path: Path) -> None:
    write_backup(tmp_path)
    archive = _folder(tmp_path).open_archive(STEM)
    archive.close()
    assert os.path.isfile(tmp_path / STEM.backup_name)


def test_zip이_아닌_파일은_열지_못한다(tmp_path: Path) -> None:
    (tmp_path / STEM.backup_name).write_bytes(b"this is not a zip")

    with pytest.raises(BackupArchiveError):
        _folder(tmp_path).open_archive(STEM)


def test_끝이_잘린_파일은_열지_못한다(tmp_path: Path) -> None:
    path = write_backup(tmp_path)
    data = path.read_bytes()
    path.write_bytes(data[:-40])

    with pytest.raises(BackupArchiveError):
        _folder(tmp_path).open_archive(STEM)


def test_멤버의_이름을_적힌_차례대로_내고_같은_이름은_두_번_낸다(tmp_path: Path) -> None:
    write_backup(tmp_path, BackupSpec(duplicate_dump=True))
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        names = archive.member_names()
    finally:
        archive.close()

    assert names == [
        "manifest.json",
        "database.pgdump",
        BLOB_KEY,
        "database.pgdump",
        "checksums.json",
    ]


def test_이름이_이상한_멤버도_이름_그대로_낸다_어디에도_풀지_않는다(tmp_path: Path) -> None:
    write_backup(tmp_path, BackupSpec(extra_members={"../escape.txt": b"x"}))
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        assert "../escape.txt" in archive.member_names()
    finally:
        archive.close()

    assert not (tmp_path.parent / "escape.txt").exists()


def test_작은_멤버를_통째로_읽고_한도를_넘으면_거절한다(tmp_path: Path) -> None:
    write_backup(tmp_path)
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        assert b'"format": 1' in archive.read_small("manifest.json", 4096)
        with pytest.raises(BackupArchiveError):
            archive.read_small("manifest.json", 10)
        with pytest.raises(BackupArchiveError):
            archive.read_small("없는-멤버", 4096)
    finally:
        archive.close()


def test_큰_멤버를_조각으로_읽고_이어_붙이면_원래_바이트다(tmp_path: Path) -> None:
    big = bytes(range(256)) * 20000
    write_backup(tmp_path, BackupSpec(dump=big))
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        chunks = list(archive.chunks("database.pgdump"))
    finally:
        archive.close()

    assert b"".join(chunks) == big
    assert len(chunks) > 1


def test_멤버의_바이트_하나가_바뀌면_읽다가_깨졌다고_알린다(tmp_path: Path) -> None:
    path = write_backup(tmp_path, BackupSpec(dump=b"A" * 5000))
    data = bytearray(path.read_bytes())
    data[data.index(b"A" * 100) + 50] = ord("B")
    path.write_bytes(bytes(data))
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        with pytest.raises(BackupArchiveError):
            list(archive.chunks("database.pgdump"))
    finally:
        archive.close()


def test_압축한_멤버는_풀면_얼마나_커질지_몰라_읽지_않는다(tmp_path: Path) -> None:
    path = tmp_path / STEM.backup_name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as built:
        built.writestr("manifest.json", b"x" * 1000)
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        with pytest.raises(BackupArchiveError):
            archive.read_small("manifest.json", 4096)
        with pytest.raises(BackupArchiveError):
            archive.chunks("manifest.json")
    finally:
        archive.close()


def test_표준_라이브러리가_멤버를_못_읽어도_복원은_같은_오류를_본다(tmp_path: Path) -> None:
    path = write_backup(tmp_path)
    archive = _folder(tmp_path).open_archive(STEM)
    try:
        archive.close()
        with pytest.raises(BackupArchiveError):
            archive.read_small("manifest.json", 4096)
    finally:
        archive.close()
    assert zipfile.is_zipfile(path)
