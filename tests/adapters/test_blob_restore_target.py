"""복원이 파일 저장소(`data` 볼륨)를 비우고 채우는 어댑터(backup-upgrade 티켓 07).

확인 7(쓸 수 있는가)과 덮어쓸 것의 알림(원본 수와 바이트 수), 복원의 "원본은 덧씌우지 않고 비운 뒤
채운다"를 본다. 키는 아카이브가 낸 이름이라 꼴을 다시 대 보고, 쓰는 바이트의 확인값이 어긋나면
파일을 남기지 않는다.
"""

import hashlib
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from rag_engine.adapters.blob_store import LocalBlobTarget
from rag_engine.domain.backups import BlobCopyError

DOC = "11111111-1111-1111-1111-111111111111"
BLOB = "aaaaaaaa-0000-0000-0000-000000000001"
KEY = f"blobs/{DOC}/{BLOB}"
OTHER_KEY = f"blobs/{DOC}/aaaaaaaa-0000-0000-0000-000000000002"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(target: LocalBlobTarget, key: str, data: bytes) -> None:
    target.write(key, [data[:3], data[3:]], sha256=_sha(data), size=len(data))


def test_쓸_수_있는_폴더는_통과하고_흔적을_남기지_않는다(tmp_path: Path) -> None:
    LocalBlobTarget(tmp_path).check_writable()

    assert list(tmp_path.iterdir()) == []


def test_폴더가_아직_없으면_만들지_않고_쓸_수_있다고_본다(tmp_path: Path) -> None:
    root = tmp_path / "data" / "inner"

    target = LocalBlobTarget(root)
    target.check_writable()
    usage = target.usage()

    assert not (tmp_path / "data").exists()
    assert (usage.count, usage.used_bytes) == (0, 0)
    assert usage.free_bytes > 0


def test_위_폴더를_탐색할_권한이_없으면_원시_오류가_아니라_쓸_수_없다고_알린다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(self: Path) -> bool:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "exists", denied)

    with pytest.raises(BlobCopyError):
        LocalBlobTarget(tmp_path / "data").check_writable()


def test_폴더_자리를_파일이_차지하면_쓸_수_없다고_알린다(tmp_path: Path) -> None:
    root = tmp_path / "data"
    root.write_bytes(b"not a folder")

    with pytest.raises(BlobCopyError):
        LocalBlobTarget(root).check_writable()


def test_blobs_자리를_파일이_차지하면_데이터베이스를_바꾸기_전에_거절한다(tmp_path: Path) -> None:
    (tmp_path / "blobs").write_bytes(b"not a folder")

    with pytest.raises(BlobCopyError, match="폴더가 아닌 것"):
        LocalBlobTarget(tmp_path).check_writable()

    assert (tmp_path / "blobs").read_bytes() == b"not a folder"


def test_blobs_아래에_지울_수_없는_폴더가_있으면_거절한다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    locked = tmp_path / "blobs" / DOC
    locked.mkdir(parents=True)
    (locked / BLOB).write_bytes(b"x")
    real_access = os.access

    def deny_locked(path: str | os.PathLike[str], mode: int) -> bool:
        return False if Path(path) == locked else real_access(path, mode)

    # 관리자 권한으로 도는 시험 환경과 권한 비트가 없는 윈도에서도 같게 보이도록 판정만 바꾼다.
    monkeypatch.setattr(os, "access", deny_locked)

    with pytest.raises(BlobCopyError, match="지울 수 없는 폴더"):
        LocalBlobTarget(tmp_path).check_writable()

    assert (locked / BLOB).read_bytes() == b"x"


def test_blobs_아래를_다_지울_수_있으면_통과한다(tmp_path: Path) -> None:
    (tmp_path / "blobs" / DOC).mkdir(parents=True)
    (tmp_path / "blobs" / DOC / BLOB).write_bytes(b"x")

    LocalBlobTarget(tmp_path).check_writable()


def test_백업_폴더가_blobs_안이거나_blobs_자신이면_거절한다(tmp_path: Path) -> None:
    (tmp_path / "blobs" / "backups").mkdir(parents=True)

    for keep_out in (tmp_path / "blobs" / "backups", tmp_path / "blobs"):
        with pytest.raises(BlobCopyError, match="백업 폴더가 지울 원본 폴더"):
            LocalBlobTarget(tmp_path, keep_out=keep_out).check_writable()


def test_백업_폴더가_blobs_안의_링크를_거쳐_닿으면_거절한다(tmp_path: Path) -> None:
    backups = tmp_path / "backups"
    backups.mkdir()
    data = tmp_path / "data"
    (data / "blobs").mkdir(parents=True)
    (data / "blobs" / "link").symlink_to(backups, target_is_directory=True)

    with pytest.raises(BlobCopyError, match="백업 폴더가 지울 원본 폴더"):
        LocalBlobTarget(data, keep_out=data / "blobs" / "link").check_writable()

    assert (data / "blobs" / "link").is_symlink()


def test_blobs_자체가_링크여도_그_길로_닿는_백업_폴더는_거절한다(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    (outside / "backups").mkdir(parents=True)
    data = tmp_path / "data"
    data.mkdir()
    (data / "blobs").symlink_to(outside, target_is_directory=True)

    with pytest.raises(BlobCopyError, match="백업 폴더가 지울 원본 폴더"):
        LocalBlobTarget(data, keep_out=data / "blobs" / "backups").check_writable()


def test_blobs가_링크이고_백업_폴더가_가리키는_곳_옆이면_통과한다(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    (data / "blobs").symlink_to(outside, target_is_directory=True)
    (tmp_path / "backups").mkdir()

    LocalBlobTarget(data, keep_out=tmp_path / "backups").check_writable()


def test_백업_폴더가_데이터_폴더_밖이나_blobs_밖의_옆자리면_통과한다(tmp_path: Path) -> None:
    (tmp_path / "data" / "blobs").mkdir(parents=True)
    (tmp_path / "data" / "backups").mkdir()
    (tmp_path / "outside").mkdir()

    for keep_out in (tmp_path / "outside", tmp_path / "data" / "backups"):
        LocalBlobTarget(tmp_path / "data", keep_out=keep_out).check_writable()


def test_원본이_없으면_수도_바이트도_영이다(tmp_path: Path) -> None:
    usage = LocalBlobTarget(tmp_path).usage()

    assert usage.count == 0
    assert usage.used_bytes == 0
    assert usage.free_bytes > 0


def test_원본의_수와_바이트_수를_센다(tmp_path: Path) -> None:
    target = LocalBlobTarget(tmp_path)
    _write(target, KEY, b"hello world")
    _write(target, OTHER_KEY, b"abc")

    usage = target.usage()

    assert usage.count == 2
    assert usage.used_bytes == len(b"hello world") + len(b"abc")


def test_원본_말고_데이터_폴더의_다른_파일은_세지도_지우지도_않는다(tmp_path: Path) -> None:
    (tmp_path / "keep.txt").write_bytes(b"other")
    target = LocalBlobTarget(tmp_path)
    _write(target, KEY, b"data")

    target.clear()

    assert (tmp_path / "keep.txt").read_bytes() == b"other"
    assert target.usage().count == 0


def test_비우면_원본이_모두_사라지고_다시_채울_수_있다(tmp_path: Path) -> None:
    target = LocalBlobTarget(tmp_path)
    _write(target, KEY, b"data")

    target.clear()
    _write(target, KEY, b"fresh")

    assert (tmp_path / KEY).read_bytes() == b"fresh"


def test_비울_원본이_없어도_통과한다(tmp_path: Path) -> None:
    LocalBlobTarget(tmp_path).clear()


def test_blobs가_링크이면_링크만_지우고_가리키는_곳은_건드리지_않는다(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.txt").write_bytes(b"x")
    data = tmp_path / "data"
    data.mkdir()
    (data / "blobs").symlink_to(outside, target_is_directory=True)

    LocalBlobTarget(data).clear()

    assert (outside / "x.txt").read_bytes() == b"x"
    assert not (data / "blobs").exists()


def test_쓴_원본은_받은_바이트_그대로다(tmp_path: Path) -> None:
    target = LocalBlobTarget(tmp_path)

    _write(target, KEY, b"uploaded original")

    assert (tmp_path / KEY).read_bytes() == b"uploaded original"
    leftovers = [p for p in (tmp_path / "blobs" / DOC).iterdir() if p.name != BLOB]
    assert leftovers == []


@pytest.mark.parametrize(
    "key",
    [
        "../escape",
        f"blobs/{DOC}/../../escape",
        f"blobs/{DOC}/{BLOB.upper()}",
        f"blobs/{DOC}",
        "manifest.json",
        f"/blobs/{DOC}/{BLOB}",
        f"blobs/{DOC}/{BLOB}/extra",
    ],
)
def test_키가_원본_꼴이_아니면_쓰지_않는다(tmp_path: Path, key: str) -> None:
    root = tmp_path / "data"
    root.mkdir()

    with pytest.raises(BlobCopyError):
        LocalBlobTarget(root).write(key, [b"x"], sha256=_sha(b"x"), size=1)

    assert list(root.rglob("*")) == []
    assert not (tmp_path / "escape").exists()


def test_해시가_다르면_파일을_남기지_않는다(tmp_path: Path) -> None:
    target = LocalBlobTarget(tmp_path)

    with pytest.raises(BlobCopyError):
        target.write(KEY, [b"data"], sha256=_sha(b"other"), size=4)

    assert not (tmp_path / KEY).exists()
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_바이트_수가_다르면_파일을_남기지_않는다(tmp_path: Path) -> None:
    target = LocalBlobTarget(tmp_path)

    with pytest.raises(BlobCopyError):
        target.write(KEY, [b"data"], sha256=_sha(b"data"), size=99)

    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_조각을_내는_쪽이_중간에_실패하면_그_오류가_그대로_올라오고_파일이_남지_않는다(
    tmp_path: Path,
) -> None:
    class Boom(Exception):
        pass

    def chunks() -> Iterator[bytes]:
        yield b"half"
        raise Boom

    with pytest.raises(Boom):
        LocalBlobTarget(tmp_path).write(KEY, chunks(), sha256=_sha(b"halfmore"), size=8)

    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
