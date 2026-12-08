"""백업이 복사할 원본을 읽는 어댑터(backup-upgrade 티켓 06, 명세 "백업을 만드는 차례").

파일 저장소의 `blobs/<문서 UUID>/<원본 UUID>` 모양 파일만 훑고, 링크는 따라가지 않는다.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from rag_engine.adapters.blob_store import LocalBlobSource
from rag_engine.domain.backups import BlobCopyError, BlobVanishedError

DOC = "11111111-1111-1111-1111-111111111111"
ORIG = "22222222-2222-2222-2222-222222222222"
KEY = f"blobs/{DOC}/{ORIG}"


def _put(root: Path, key: str, data: bytes) -> None:
    path = root / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_저장소가_비어_있으면_키가_없다(tmp_path: Path) -> None:
    assert LocalBlobSource(tmp_path).keys() == []


def test_원본의_키를_차례대로_낸다(tmp_path: Path) -> None:
    _put(tmp_path, f"blobs/{DOC}/b", b"1")
    _put(tmp_path, f"blobs/{DOC}/a", b"2")
    _put(tmp_path, "blobs/22222222-0000-0000-0000-000000000000/c", b"3")

    assert LocalBlobSource(tmp_path).keys() == [
        f"blobs/{DOC}/a",
        f"blobs/{DOC}/b",
        "blobs/22222222-0000-0000-0000-000000000000/c",
    ]


def test_blobs_밖의_파일과_깊이가_다른_파일은_세지_않는다(tmp_path: Path) -> None:
    _put(tmp_path, KEY, b"x")
    _put(tmp_path, "other/file", b"x")
    _put(tmp_path, "blobs/loose", b"x")
    _put(tmp_path, f"blobs/{DOC}/deep/file", b"x")

    assert LocalBlobSource(tmp_path).keys() == [KEY]


def test_파일_링크와_링크_폴더_아래는_세지_않는다(tmp_path: Path) -> None:
    _put(tmp_path, KEY, b"x")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_bytes(b"secret")
    folder = tmp_path / "blobs"
    (folder / "linked-folder").symlink_to(outside, target_is_directory=True)
    (folder / DOC / "linked-file").symlink_to(outside / "secret")

    assert LocalBlobSource(tmp_path).keys() == [KEY]


def test_문서_폴더를_열거하지_못하면_빈_폴더로_넘기지_않고_복사_오류다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(tmp_path, KEY, b"x")
    denied = tmp_path.resolve() / "blobs" / DOC
    real_scandir = os.scandir

    def scandir(path: str) -> Iterator[os.DirEntry[str]]:
        if Path(path) == denied:
            raise PermissionError(13, "읽기 권한이 없다")
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", scandir)

    with pytest.raises(BlobCopyError) as caught:
        LocalBlobSource(tmp_path).keys()

    assert str(tmp_path) not in str(caught.value)


def test_원본을_조각으로_읽으면_이어_붙인_것이_내용이다(tmp_path: Path) -> None:
    data = os.urandom(3 * 1024 * 1024 + 17)
    _put(tmp_path, KEY, data)

    chunks = list(LocalBlobSource(tmp_path).read_chunks(KEY))

    assert len(chunks) > 1
    assert b"".join(chunks) == data


def test_빈_원본은_조각이_없거나_비어_있다(tmp_path: Path) -> None:
    _put(tmp_path, KEY, b"")

    assert b"".join(LocalBlobSource(tmp_path).read_chunks(KEY)) == b""


def test_열_때_이미_없으면_사라졌다는_오류다(tmp_path: Path) -> None:
    with pytest.raises(BlobVanishedError):
        list(LocalBlobSource(tmp_path).read_chunks(KEY))


def test_데이터_폴더_밖을_가리키는_키는_복사_오류다(tmp_path: Path) -> None:
    with pytest.raises(BlobCopyError):
        list(LocalBlobSource(tmp_path).read_chunks("../outside"))


def test_읽지_못하면_복사_오류이고_메시지에_경로가_없다(tmp_path: Path) -> None:
    # 파일 자리에 폴더가 있으면 열 수 없다(없는 파일이 아니다).
    (tmp_path / "blobs" / DOC / ORIG).mkdir(parents=True)

    with pytest.raises(BlobCopyError) as caught:
        list(LocalBlobSource(tmp_path).read_chunks(KEY))

    assert str(tmp_path) not in str(caught.value)
