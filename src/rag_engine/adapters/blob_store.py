"""로컬 볼륨 `BlobStore` 어댑터(명세 "포트 열셋과 그 값", ADR 0013 이력).

키 `blobs/<문서 UUID>/<원본 UUID>`를 데이터 폴더(`RAG_DATA_DIR`) 아래 같은 경로의 파일로 둔다. 파일
입출력은 스레드로 넘겨 이벤트 루프를 막지 않는다. 입출력 오류는 일시 실패 `blob_store_error`로 바꿔
올리고, 운영체제 오류의 메시지(경로가 든다)는 옮기지 않는다(원칙 V).
"""

import asyncio
import contextlib
import hashlib
import os
import shutil
from collections.abc import Iterable, Iterator
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Final
from uuid import uuid4

from rag_engine.adapters import disk_space
from rag_engine.domain.backup_restore import BlobUsage, is_blob_member
from rag_engine.domain.backups import BlobCopyError, BlobVanishedError
from rag_engine.domain.errors import ErrorCode, TransientFailure

# 원본 키의 첫 토막. 정리 작업이 데이터 폴더의 다른 파일을 건드리지 않게 이 아래만 훑는다.
BLOB_FOLDER: Final = "blobs"
# 백업이 원본을 읽는 조각의 크기. 큰 원본을 통째로 메모리에 올리지 않는다.
_READ_BYTES: Final = 1024 * 1024


class LocalBlobStore:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError("키가 데이터 폴더 밖을 가리킨다")
        return path

    async def write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        try:
            await asyncio.to_thread(self._write, path, data)
        except OSError:
            raise TransientFailure(ErrorCode.BLOB_STORE_ERROR, "원본을 쓰지 못했다") from None

    async def read(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except OSError:
            raise TransientFailure(ErrorCode.BLOB_STORE_ERROR, "원본을 읽지 못했다") from None

    async def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            await asyncio.to_thread(self._delete, path)
        except OSError:
            raise TransientFailure(ErrorCode.BLOB_STORE_ERROR, "원본을 지우지 못했다") from None

    async def list_written_before(self, cutoff: datetime) -> list[str]:
        try:
            return await asyncio.to_thread(self._list_written_before, cutoff.timestamp())
        except OSError:
            raise TransientFailure(ErrorCode.BLOB_STORE_ERROR, "원본을 훑지 못했다") from None

    def _list_written_before(self, cutoff: float) -> list[str]:
        """`blobs/<문서 UUID>/<원본 UUID>` 모양의 파일만 훑는다. 훑는 도중에 지워진 파일은 건너뛴다.
        링크는 따라가지 않는다. `blobs/`와 그 아래 문서 폴더가 링크이면 그 아래 파일은 훑지 않는다.
        `glob`이 폴더 링크를 따라 들어가므로 파일 쪽 링크만 보면 링크 아래 파일이 열거되고, 그
        키는 `delete`가 실제 경로로 풀어 데이터 폴더 밖이라 거부하거나 별칭이라 주인 없는 원본으로
        오판한다."""
        blob_root = self._root / BLOB_FOLDER
        if blob_root.is_symlink():
            return []
        found: list[str] = []
        for path in sorted(blob_root.glob("*/*")):
            try:
                if (
                    path.parent.is_symlink()
                    or path.is_symlink()
                    or not path.is_file()
                    or path.stat().st_mtime >= cutoff
                ):
                    continue
            except FileNotFoundError:
                continue
            found.append(path.relative_to(self._root).as_posix())
        return found

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.write_bytes(data)
        except OSError:
            path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _delete(path: Path) -> None:
        path.unlink(missing_ok=True)
        # 같은 문서의 다른 원본이 남았거나 폴더가 이미 없으면 치우지 않는다. 폴더는 비었을 때만
        # 치운다.
        with contextlib.suppress(OSError):
            path.parent.rmdir()


class LocalBlobSource:
    """백업이 복사할 원본을 읽는 어댑터(`BlobSource`). `LocalBlobStore`와 같은 키와 같은 폴더를
    쓰되, 읽기만 하고 스레드를 막는 평범한 함수다(백업을 만드는 쪽이 이벤트 루프 밖의 스레드에서
    부른다). 운영체제 오류의 메시지(경로가 든다)는 옮기지 않는다(원칙 V)."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def keys(self) -> list[str]:
        """`blobs/<문서 UUID>/<원본 UUID>` 모양의 보통 파일의 키를 이름 순서로 낸다. 링크는 따라가지
        않고 `blobs/`나 문서 폴더가 링크이면 그 아래는 내지 않는다(`LocalBlobStore`의 훑기와 같은
        규칙이다). 훑는 도중에 지워진 파일은 건너뛴다."""
        try:
            return self._scan()
        except OSError:
            raise BlobCopyError("원본을 훑지 못했다") from None

    def _scan(self) -> list[str]:
        blob_root = self._root / BLOB_FOLDER
        if blob_root.is_symlink():
            return []
        found: list[str] = []
        for folder in self._children(blob_root):
            try:
                if folder.is_symlink() or not folder.is_dir():
                    continue
            except FileNotFoundError:
                continue
            for path in self._children(folder):
                try:
                    if path.is_symlink() or not path.is_file():
                        continue
                except FileNotFoundError:
                    continue
                found.append(path.relative_to(self._root).as_posix())
        return found

    @staticmethod
    def _children(folder: Path) -> list[Path]:
        """폴더 바로 아래의 이름을 정렬해 낸다. 폴더가 없으면(훑는 도중에 지워졌거나 원본이 한 번도
        없었다) 빈 목록이다. 그 밖의 열거 오류는 그대로 올린다. `Path.glob`은 읽기 권한이 없는
        폴더를 말없이 건너뛰어 그 폴더의 원본이 빠진 백업이 성공하므로 쓰지 않는다."""
        try:
            with os.scandir(folder) as entries:
                return sorted(folder / entry.name for entry in entries)
        except (FileNotFoundError, NotADirectoryError):
            return []

    def read_chunks(self, key: str) -> Iterator[bytes]:
        """원본 하나를 조각으로 읽는다. 열 때 이미 없으면 `BlobVanishedError`, 키가 데이터 폴더
        밖을 가리키거나 읽지 못하면 `BlobCopyError`다. 제너레이터가 아니라 먼저 열어 보고 조각을
        내는 이터레이터를 돌려주므로, 열 때의 오류는 첫 조각을 받기 전에 난다."""
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise BlobCopyError("키가 데이터 폴더 밖을 가리킨다")
        try:
            file = path.open("rb")
        except FileNotFoundError:
            raise BlobVanishedError("복사하려던 원본이 이미 없다") from None
        except OSError:
            raise BlobCopyError("원본을 열지 못했다") from None
        return self._chunks(file)

    @staticmethod
    def _chunks(file: BinaryIO) -> Iterator[bytes]:
        with file:
            while True:
                try:
                    chunk = file.read(_READ_BYTES)
                except OSError:
                    raise BlobCopyError("원본을 읽지 못했다") from None
                if not chunk:
                    return
                yield chunk


def _raise(error: OSError) -> None:
    """`os.walk`의 `onerror`. 기본은 읽지 못한 폴더를 말없이 건너뛰므로, 건너뛰면 지울 수 없는
    폴더를 놓친다."""
    raise error


class LocalBlobTarget:
    """복원이 원본을 비우고 채우는 어댑터(`BlobRestoreTarget`). `LocalBlobStore`와 같은 키와 같은
    폴더를 쓰되 스레드를 막는 평범한 함수다(복원 명령이 이벤트 루프 밖의 스레드에서 부른다).
    운영체제 오류의 메시지(경로가 든다)는 옮기지 않는다(원칙 V). 원본은 `blobs/` 아래에만 두므로
    비울 때도 그 아래만 지우고 데이터 폴더의 다른 파일은 건드리지 않는다."""

    def __init__(self, root: Path, *, keep_out: Path | None = None) -> None:
        """`keep_out`은 복원이 지우면 안 되는 폴더(백업 폴더)다. 비울 원본 폴더 안에 있으면
        `check_writable`이 거절한다."""
        self._root = root.resolve()
        self._keep_out = keep_out

    def _existing_ancestor(self) -> Path:
        """데이터 폴더, 없으면 그 위에서 처음 있는 폴더. 아직 없는 폴더를 만들지 않고 쓸 수 있는지
        보려고 쓴다(복원의 읽기 확인은 아무것도 바꾸지 않는다)."""
        folder = self._root
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        return folder

    def check_writable(self) -> None:
        """쓸 수 있고 비울 수 있는지 본다. 폴더가 있으면 빈 파일 하나를 만들었다 지워 보고, 아직
        없으면 만들지 않고 그 위에서 처음 있는 폴더에 쓸 수 있는지만 본다. 데이터베이스가 커밋된
        뒤에 멈추지 않게 `blobs`가 폴더이고 그 아래를 지울 수 있는지, 백업 폴더가 그 아래에 있지
        않은지도 미리 본다. 거절 문구는 경로를 싣지 않는다(원칙 V)."""
        try:
            # 위 폴더를 탐색할 권한이 없으면 `exists()`도 `PermissionError`를 올린다.
            folder = self._existing_ancestor()
            if folder == self._root:
                self._write_probe()
                self._check_clearable()
                return
            writable = folder.is_dir() and os.access(folder, os.W_OK | os.X_OK)
        except OSError:
            raise BlobCopyError("데이터 폴더에 쓸 수 없다") from None
        if not writable:
            raise BlobCopyError("데이터 폴더에 쓸 수 없다")

    def _check_clearable(self) -> None:
        """`clear()`가 끝까지 지울 수 있는지 읽기만 하며 본다. `blobs`가 링크이면 링크만 지우므로
        가리키는 곳은 보지 않는다. 폴더 안의 항목을 지우려면 그 폴더에 쓰기와 탐색 권한이 있어야
        하므로 `blobs` 아래 폴더마다 그 권한을 본다."""
        blob_root = self._root / BLOB_FOLDER
        if self._keep_out_inside(blob_root):
            raise BlobCopyError("백업 폴더가 지울 원본 폴더(blobs) 안에 있다")
        if blob_root.is_symlink() or not blob_root.exists():
            return
        if not blob_root.is_dir():
            raise BlobCopyError("원본 폴더(blobs) 자리를 폴더가 아닌 것이 차지하고 있다")
        for walked in os.walk(blob_root, onerror=_raise):
            if not os.access(walked[0], os.W_OK | os.X_OK):
                raise BlobCopyError("원본 폴더(blobs) 안에 지울 수 없는 폴더가 있다")

    def _keep_out_inside(self, blob_root: Path) -> bool:
        """백업 폴더가 `blobs` 안에 있는지 두 눈으로 본다. 적힌 그대로의 위치(링크를 풀지 않은
        경로)가 `blobs` 아래이면, 그 길 위의 링크를 `clear()`가 지워 설정한 백업 경로가 사라진다.
        풀어 본 실제 위치가 `blobs` 아래이면 백업 파일이 지워진다. `blobs`가 링크이면 가리키는
        곳은 지우지 않으므로 풀어 본 쪽은 보지 않는다."""
        if self._keep_out is None:
            return False
        if Path(os.path.abspath(self._keep_out)).is_relative_to(os.path.abspath(blob_root)):
            return True
        if blob_root.is_symlink():
            return False
        return self._keep_out.resolve().is_relative_to(blob_root.resolve())

    def _write_probe(self) -> None:
        """있는 데이터 폴더에 빈 파일 하나를 만들었다 지운다. 쓰지 못하면 `OSError`다."""
        probe = self._root / f".restore-probe-{uuid4().hex}"
        try:
            probe.write_bytes(b"")
        finally:
            with contextlib.suppress(OSError):
                probe.unlink(missing_ok=True)

    def usage(self) -> BlobUsage:
        """지금 원본의 수와 바이트 수, 그 디스크의 남은 바이트 수."""
        try:
            keys = LocalBlobSource(self._root).keys()
            used = sum(os.lstat(self._root / key).st_size for key in keys)
            free = disk_space.free_bytes(self._existing_ancestor())
        except (OSError, BlobCopyError):
            raise BlobCopyError("원본의 크기를 읽지 못했다") from None
        return BlobUsage(len(keys), used, free)

    def clear(self) -> None:
        """`blobs/` 아래를 모두 지운다. `blobs`가 링크이면 링크만 지우고 가리키는 곳은 건드리지
        않는다."""
        blob_root = self._root / BLOB_FOLDER
        try:
            if blob_root.is_symlink():
                self._unlink_link(blob_root)
            elif blob_root.exists():
                shutil.rmtree(blob_root)
        except OSError:
            raise BlobCopyError("원본을 지우지 못했다") from None

    @staticmethod
    def _unlink_link(path: Path) -> None:
        """폴더를 가리키는 링크를 지운다. Windows는 폴더 링크를 `rmdir`로만 지우는 경우가 있다."""
        try:
            os.unlink(path)
        except OSError:
            os.rmdir(path)

    def write(self, key: str, chunks: Iterable[bytes], *, sha256: str, size: int) -> None:
        """원본 하나를 쓴다. 같은 폴더의 임시 파일에 다 쓰고 확인값을 대 본 뒤에야 제 이름으로
        바꾼다. 어긋나면 임시 파일을 지우고 `BlobCopyError`다. 조각을 내는 쪽이 올린 예외는 그대로
        올라오고 임시 파일은 지운다."""
        if not is_blob_member(key):
            raise BlobCopyError("원본의 키가 맞는 꼴이 아니다")
        path = self._root / key
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            digest, count = self._copy(temporary, chunks)
            if digest != sha256 or count != size:
                raise BlobCopyError("받은 원본이 확인값과 다르다")
            os.replace(temporary, path)
        except OSError:
            raise BlobCopyError("원본을 쓰지 못했다") from None
        finally:
            with contextlib.suppress(OSError):
                temporary.unlink(missing_ok=True)

    @staticmethod
    def _copy(temporary: Path, chunks: Iterable[bytes]) -> tuple[str, int]:
        temporary.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        count = 0
        with temporary.open("xb") as file:
            for chunk in chunks:
                file.write(chunk)
                digest.update(chunk)
                count += len(chunk)
        return digest.hexdigest(), count
