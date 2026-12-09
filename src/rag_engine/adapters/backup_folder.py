"""백업 폴더(`RAG_BACKUP_DIR`)를 다루는 어댑터(backup-upgrade 명세 "백업 폴더에 두는 것").

이름이 세 꼴(`<줄기>.backup`, `<줄기>.backup.partial`, `<줄기>.failed.json`)에 맞고 그 폴더 바로
아래의 보통 파일인 것만 다룬다. 링크와 폴더와 세 꼴이 아닌 파일은 훑기에 나오지 않고 지우지도
않는다. 모든 메서드는 부르는 동안 스레드가 막히므로 이벤트 루프 밖의 스레드에서 부른다. 운영체제
오류는 `BackupFolderError`로 바꿔 올린다. 메시지에 경로를 싣지 않는다.

만드는 중인 파일은 주인만 읽고 쓰는 모드(600)로 새로 만들고, 압축하지 않는 zip의 멤버를 쓴다.
첫 멤버는 크기를 아는 채로 한 번에 써서 머리에 크기가 적히게 하고(`read_header`가 앞머리만
읽는다), 흘려 넣는 멤버는 크기를 몰라도 4GiB를 넘게 쓸 수 있도록 zip64로 쓴다. 다 쓴 파일은 목차를
쓰고 디스크에 내려쓴 뒤 이름을 `.backup`으로 바꾼다.

실패 기록은 이미 있으면 실패하는 꼴로 놓는다. 임시 이름의 파일에 다 쓴 뒤 그 파일을 최종 이름에 하드
링크로 걸고 임시 파일을 지운다. 최종 이름에 기록이 이미 있으면 링크가 "이미 있다"로 실패하고 먼저
놓인 기록이 그대로 남는다(프로브 `fs-partial-semantics`). 최종 이름을 "없을 때만 만든다"로 열어 바로
쓰면 쓰는 도중에 죽을 때 덜 쓴 기록이 최종 이름에 남으므로 쓰지 않는다.
"""

import errno
import hashlib
import os
import stat
import struct
import zipfile
import zlib
from collections.abc import Iterable, Iterator
from contextlib import suppress
from pathlib import Path
from typing import IO, BinaryIO, Final
from uuid import uuid4

from rag_engine.adapters import disk_space
from rag_engine.domain.backups import (
    BackupArchiveError,
    BackupEntry,
    BackupFailureDetail,
    BackupFailureRecord,
    BackupFolderError,
    BackupFolderFullError,
    BackupHeader,
    BackupHeaderError,
    BackupNotFoundError,
    BackupShape,
    BackupStem,
    FailurePlacement,
    MemberDigest,
    parse_backup_file_name,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import BackupArchive, BackupWriter, FreeSpaceReader

# 머리 정보를 얻으려고 파일에서 읽는 앞머리의 바이트 수(프로브 `zip-stream`).
_HEAD_BYTES: Final = 65536
_MAX_HEADER_BYTES: Final = 4096
# 실패 기록은 칸 열 몇 개를 적은 작은 JSON이다. 사람이 둔 큰 파일을 통째로 메모리에 올리지 않게
# 이 크기까지만 읽는다.
_MAX_RECORD_BYTES: Final = 65536
_MANIFEST_NAME: Final = b"manifest.json"
_LOCAL_HEADER: Final = struct.Struct("<IHHHHHIIIHH")
_LOCAL_SIGNATURE: Final = 0x04034B50
_DATA_DESCRIPTOR_FLAG: Final = 0x08
_STORED: Final = 0
_ZIP64_SIZE: Final = 0xFFFFFFFF
_FAILURE_MODE: Final = 0o600
_PARTIAL_MODE: Final = 0o600
# zip의 멤버에 적는 시각은 만든 때가 아니라 고정한 값이다(같은 내용이 같은 바이트가 되게 한다).
_MEMBER_TIME: Final = (1980, 1, 1, 0, 0, 0)
_MEMBER_ATTRIBUTES: Final = 0o600 << 16
# 복원이 멤버를 읽는 조각의 크기.
_READ_CHUNK_BYTES: Final = 1024 * 1024
# 멤버를 읽다가 zip이 깨졌다고 알리는 예외들. 확인값이 맞지 않으면 `BadZipFile`, 닫은 뒤의 읽기는
# `ValueError`, 없는 멤버는 `KeyError`다.
_ARCHIVE_READ_ERRORS: Final = (
    zipfile.BadZipFile,
    OSError,
    EOFError,
    zlib.error,
    KeyError,
    ValueError,
    RuntimeError,
    NotImplementedError,
)


def folder_error_of(error: OSError) -> BackupFolderError:
    """운영체제 오류를 폴더 오류로 바꾼다. 남은 자리가 없다는 오류는 `BackupFolderFullError`다.
    메시지에 경로나 운영체제가 준 글을 싣지 않는다."""
    if error.errno == errno.ENOSPC:
        return BackupFolderFullError("백업 폴더에 남은 자리가 없다")
    return BackupFolderError("백업 폴더에 쓰지 못했다")


def _lstat(path: Path) -> os.stat_result | None:
    """링크를 따라가지 않고 파일의 상태를 낸다. 없으면 `None`이다."""
    try:
        return os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise BackupFolderError("파일의 상태를 읽지 못했다") from None


def _regular_file(path: Path) -> bool:
    """그 이름이 보통 파일인지 본다. 없거나 링크나 폴더면 거짓이다."""
    status = _lstat(path)
    return status is not None and stat.S_ISREG(status.st_mode)


def _entry_of(entry: os.DirEntry[str]) -> BackupEntry | None:
    """훑은 파일 하나가 세 꼴의 보통 파일이면 항목으로, 아니면 `None`으로 바꾼다."""
    parsed = parse_backup_file_name(entry.name)
    if parsed is None:
        return None
    try:
        if not entry.is_file(follow_symlinks=False):
            return None
        size = entry.stat(follow_symlinks=False).st_size
    except OSError:
        return None  # 훑는 사이에 사라진 파일이다.
    return BackupEntry(parsed[0], parsed[1], size)


def _first_member(head: bytes) -> bytes:
    """zip의 앞머리에서 첫 멤버의 내용을 낸다. 목차를 읽지 않는다. 첫 멤버는 `manifest.json`이고
    압축하지 않았으며 크기가 머리에 적혀 있어야 한다."""
    if len(head) < _LOCAL_HEADER.size:
        raise BackupHeaderError("zip의 첫 멤버를 읽을 수 없다")
    (signature, _, flags, method, _, _, checksum, compressed, _, name_length, extra_length) = (
        _LOCAL_HEADER.unpack(head[: _LOCAL_HEADER.size])
    )
    if signature != _LOCAL_SIGNATURE:
        raise BackupHeaderError("zip의 첫 멤버를 읽을 수 없다")
    if flags & _DATA_DESCRIPTOR_FLAG or method != _STORED or compressed == _ZIP64_SIZE:
        raise BackupHeaderError("첫 멤버가 크기를 아는 채로 압축 없이 쓰인 것이 아니다")
    name_end = _LOCAL_HEADER.size + name_length
    if head[_LOCAL_HEADER.size : name_end] != _MANIFEST_NAME:
        raise BackupHeaderError("첫 멤버가 manifest.json이 아니다")
    if compressed > _MAX_HEADER_BYTES:
        raise BackupHeaderError("머리 정보가 4KiB를 넘는다")
    start = name_end + extra_length
    data = head[start : start + compressed]
    if len(data) != compressed or zlib.crc32(data) != checksum:
        raise BackupHeaderError("머리 정보가 잘렸거나 깨졌다")
    return data


class _ZipBackupWriter:
    """만드는 중인 파일에 압축하지 않는 zip의 멤버를 쓴다(`BackupWriter`)."""

    def __init__(self, file: BinaryIO) -> None:
        self._file = file
        self._archive = zipfile.ZipFile(file, "w", zipfile.ZIP_STORED, allowZip64=True)
        self._closed = False

    @staticmethod
    def _info(name: str) -> zipfile.ZipInfo:
        info = zipfile.ZipInfo(name, date_time=_MEMBER_TIME)
        info.compress_type = zipfile.ZIP_STORED
        info.external_attr = _MEMBER_ATTRIBUTES
        return info

    def write_small(self, name: str, data: bytes) -> MemberDigest:
        try:
            self._archive.writestr(self._info(name), data)
        except OSError as error:
            raise folder_error_of(error) from None
        return MemberDigest(name, hashlib.sha256(data).hexdigest(), len(data))

    def write_stream(self, name: str, chunks: Iterable[bytes]) -> MemberDigest:
        digest = hashlib.sha256()
        size = 0
        try:
            member = self._archive.open(self._info(name), "w", force_zip64=True)
        except OSError as error:
            raise folder_error_of(error) from None
        iterator = iter(chunks)
        while True:
            # 흘려 넣는 쪽의 예외는 폴더 오류로 바꾸지 않으려고 쓰기와 따로 받는다.
            try:
                chunk = next(iterator)
            except StopIteration:
                break
            try:
                member.write(chunk)
            except OSError as error:
                raise folder_error_of(error) from None
            digest.update(chunk)
            size += len(chunk)
        try:
            member.close()
        except OSError as error:
            raise folder_error_of(error) from None
        return MemberDigest(name, digest.hexdigest(), size)

    def finish(self) -> None:
        try:
            self._archive.close()
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
        except OSError as error:
            raise folder_error_of(error) from None
        self._closed = True

    def abort(self) -> None:
        if self._closed:
            return
        self._closed = True
        # 쓰던 멤버가 열려 있으면 `ZipFile.close`가 거부하므로 파일을 먼저 떼고 파일만 닫는다.
        self._archive.fp = None
        with suppress(OSError):
            self._file.close()


class _ZipBackupArchive:
    """다 된 백업을 멤버 하나씩 읽는다(`BackupArchive`). 라이브러리의 "모두 풀기"를 쓰지 않으므로
    어디에도 파일을 쓰지 않는다. 멤버 이름은 `zipfile`이 읽은 대로 낸다(NUL 뒤는 잘리고
    Windows에서는 역슬래시가 슬래시로 바뀐다). 이름의 꼴은 부르는 쪽이 판정한다. 읽다가 zip이
    깨졌다고 알리는 모든 예외(확인값이 맞지 않는 멤버, 닫은 뒤의 읽기, 없는 멤버)는
    `BackupArchiveError` 하나로 바꿔 올린다."""

    def __init__(self, archive: zipfile.ZipFile) -> None:
        self._archive = archive

    def member_names(self) -> list[str]:
        return [info.filename for info in self._archive.infolist()]

    def _stored_info(self, name: str) -> zipfile.ZipInfo:
        """그 이름의 멤버 정보를 낸다. 없거나 압축한 멤버면 `BackupArchiveError`다. 압축한 멤버는
        풀면 얼마나 커질지 읽기 전에 알 수 없어 읽지 않는다."""
        try:
            info = self._archive.getinfo(name)
        except _ARCHIVE_READ_ERRORS:
            raise BackupArchiveError("백업 파일에 그 멤버가 없다") from None
        if info.compress_type != zipfile.ZIP_STORED:
            raise BackupArchiveError("압축한 멤버는 읽지 않는다")
        return info

    def read_small(self, name: str, limit: int) -> bytes:
        info = self._stored_info(name)
        if info.file_size > limit:
            raise BackupArchiveError("멤버가 읽을 수 있는 크기를 넘는다")
        try:
            with self._archive.open(info) as member:
                data = member.read(limit + 1)
        except _ARCHIVE_READ_ERRORS:
            raise BackupArchiveError("백업 파일의 멤버를 읽지 못했다") from None
        if len(data) > limit:
            raise BackupArchiveError("멤버가 읽을 수 있는 크기를 넘는다")
        return data

    def chunks(self, name: str) -> Iterator[bytes]:
        info = self._stored_info(name)
        try:
            member = self._archive.open(info)
        except _ARCHIVE_READ_ERRORS:
            raise BackupArchiveError("백업 파일의 멤버를 읽지 못했다") from None
        return self._iterate(member)

    @staticmethod
    def _iterate(member: IO[bytes]) -> Iterator[bytes]:
        with member:
            while True:
                try:
                    chunk = member.read(_READ_CHUNK_BYTES)
                except _ARCHIVE_READ_ERRORS:
                    raise BackupArchiveError("백업 파일의 멤버를 읽다가 깨졌다") from None
                if not chunk:
                    return
                yield chunk

    def close(self) -> None:
        with suppress(OSError):
            self._archive.close()


class LocalBackupFolder:
    """운영체제의 폴더 하나를 백업 폴더로 쓰는 어댑터. `free_space`는 남은 자리를 읽는 함수이고
    운영에서는 운영체제에 묻는다. 시험은 정한 값을 내는 함수를 넣는다."""

    def __init__(self, root: Path, free_space: FreeSpaceReader = disk_space.free_bytes) -> None:
        self._root = root
        self._free_space = free_space

    def create_partial(self, stem: BackupStem) -> BackupWriter:
        """그 줄기의 `.partial`을 새로 만들어 연다. 이미 있으면 `BackupFolderError`다."""
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(self._root / stem.partial_name, flags, _PARTIAL_MODE)
        except OSError as error:
            raise folder_error_of(error) from None
        file = os.fdopen(descriptor, "wb")
        try:
            return _ZipBackupWriter(file)
        except BaseException:
            file.close()
            raise

    def complete(self, stem: BackupStem) -> None:
        """`.partial`의 이름을 `.backup`으로 바꾼다. 그 파일이 이미 없으면(닫는 쪽이 지웠다)
        `BackupFolderError`다. 같은 이름의 `.backup`이 이미 있어도 `BackupFolderError`다. POSIX의
        `rename`은 이미 있는 이름을 말없이 덮어쓰므로(Windows는 거절한다) 먼저 보고, 같은 줄기를
        고른 두 명령 가운데 먼저 끝난 백업을 지우지 않는다. 바꾼 뒤에는 백업 폴더도 디스크에
        내려써서 전원이 꺼져도 이름이 남게 한다."""
        target = self._root / stem.backup_name
        if os.path.lexists(target):
            raise BackupFolderError("같은 이름의 백업이 이미 있다")
        try:
            os.rename(self._root / stem.partial_name, target)
        except FileNotFoundError:
            raise BackupFolderError("만드는 중인 파일이 이미 없다") from None
        except OSError as error:
            raise folder_error_of(error) from None
        self._sync_folder()

    def _sync_folder(self) -> None:
        """폴더를 디스크에 내려쓴다. 이름은 이미 바뀌었으므로 실패해도 오류로 올리지 않는다. 올리면
        `.backup`이 있는 줄기에 실패 기록이 또 놓인다. 폴더를 내려쓰지 못하는 파일 시스템도 있다.
        Windows는 폴더를 파일처럼 열 수 없어 건너뛴다."""
        if os.name == "nt":
            return
        with suppress(OSError):
            descriptor = os.open(self._root, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def free_bytes(self) -> int:
        """백업 폴더가 든 디스크의 남은 바이트 수. 읽지 못하면 `BackupFolderError`다."""
        try:
            return self._free_space(self._root)
        except OSError:
            raise BackupFolderError("남은 자리를 읽지 못했다") from None

    def scan(self) -> list[BackupEntry]:
        """세 꼴의 파일을 줄기와 꼴과 크기와 함께 낸다. 순서는 정하지 않는다."""
        try:
            with os.scandir(self._root) as entries:
                found = [item for item in map(_entry_of, entries) if item is not None]
        except OSError:
            raise BackupFolderError("백업 폴더를 훑지 못했다") from None
        return found

    def stem_taken(self, stem: BackupStem) -> bool:
        """그 줄기의 세 꼴 가운데 어느 이름이든 이미 무엇인가가 차지했으면(폴더와 링크도 그렇다)
        참이다."""
        return any(os.path.lexists(self._root / stem.file_name(shape)) for shape in BackupShape)

    def delete_partial(self, stem: BackupStem) -> bool:
        """그 줄기의 `.partial`을 지운다. 지웠으면 참이고 이미 없으면 거짓이다. 보통 파일이 아니거나
        지우지 못하면(Windows에서 만드는 쪽이 열어 둔 파일) `BackupFolderError`다."""
        path = self._root / stem.partial_name
        status = _lstat(path)
        if status is None:
            return False
        if not stat.S_ISREG(status.st_mode):
            raise BackupFolderError("만드는 중인 파일의 이름이 보통 파일이 아니다")
        try:
            os.unlink(path)
        except FileNotFoundError:
            return False
        except OSError:
            raise BackupFolderError("만드는 중인 파일을 지우지 못했다") from None
        return True

    def read_header(self, stem: BackupStem) -> BackupHeader | None:
        """그 줄기의 다 된 백업에서 머리 정보를 읽는다. 파일의 앞 65536바이트만 읽고 목차는 읽지
        않는다. 다 된 백업이 없거나 보통 파일이 아니면 `None`이다. 머리 정보를 읽을 수 없으면
        `BackupHeaderError`다."""
        path = self._root / stem.backup_name
        if not _regular_file(path):
            return None
        try:
            with path.open("rb") as file:
                head = file.read(_HEAD_BYTES)
        except FileNotFoundError:
            return None
        except OSError:
            raise BackupFolderError("백업 파일을 읽지 못했다") from None
        return BackupHeader.parse(_first_member(head))

    def open_archive(self, stem: BackupStem) -> BackupArchive:
        """그 줄기의 다 된 백업을 zip으로 연다. 보통 파일이 아니거나(없거나 링크이거나 폴더이다)
        없으면 `BackupNotFoundError`이고, zip으로 읽을 수 없으면(끝이 잘렸거나 zip이 아니다)
        `BackupArchiveError`다. 부른 쪽이 `close`로 닫는다."""
        path = self._root / stem.backup_name
        if not _regular_file(path):
            raise BackupNotFoundError("그 이름의 백업이 없다")
        try:
            return _ZipBackupArchive(zipfile.ZipFile(path, "r"))
        except FileNotFoundError:
            raise BackupNotFoundError("그 이름의 백업이 없다") from None
        except (zipfile.BadZipFile, EOFError, ValueError, NotImplementedError):
            raise BackupArchiveError("백업 파일을 zip으로 읽지 못했다") from None
        except OSError:
            raise BackupFolderError("백업 파일을 읽지 못했다") from None

    def read_failure_code(self, stem: BackupStem) -> str | None:
        """그 줄기의 실패 기록에서 실패 코드를 읽는다. 기록이 없거나 보통 파일이 아니면 `None`이다.
        있는데 해석할 수 없으면 `internal_error`다(`read_failure`와 같다)."""
        detail = self.read_failure(stem)
        return None if detail is None else detail.code

    def read_failure(self, stem: BackupStem) -> BackupFailureDetail | None:
        """그 줄기의 실패 기록에서 실패 코드와 자리가 모자랐을 때의 두 수를 읽는다. 기록이 없거나
        보통 파일이 아니면 `None`이다. 있는데 해석할 수 없거나(꼴이 틀렸거나 너무 깊게 겹쳤거나
        `_MAX_RECORD_BYTES`보다 크면) 코드가 `internal_error`다. 파일을 열거나 읽지 못하면
        `BackupFolderError`다."""
        path = self._root / stem.failure_name
        if not _regular_file(path):
            return None
        try:
            with path.open("rb") as file:
                data = file.read(_MAX_RECORD_BYTES + 1)
        except FileNotFoundError:
            return None
        except OSError:
            raise BackupFolderError("실패 기록을 읽지 못했다") from None
        unreadable = BackupFailureDetail(ErrorCode.INTERNAL_ERROR.value)
        if len(data) > _MAX_RECORD_BYTES:
            return unreadable
        try:
            return BackupFailureRecord.parse_detail(data)
        except ValueError:
            return unreadable

    def delete_finished(self, stem: BackupStem) -> bool:
        """그 줄기의 다 된 백업과 실패 기록을 지운다. 보통 파일만 지우고 링크와 폴더는 건드리지
        않는다. 하나라도 지웠으면 참이다. 지우지 못하면 `BackupFolderError`다."""
        deleted = False
        for shape in (BackupShape.BACKUP, BackupShape.FAILED):
            path = self._root / stem.file_name(shape)
            if not _regular_file(path):
                continue
            try:
                os.unlink(path)
            except FileNotFoundError:
                continue
            except OSError:
                raise BackupFolderError("백업 파일을 지우지 못했다") from None
            deleted = True
        return deleted

    def put_failure(self, stem: BackupStem, record: BackupFailureRecord) -> FailurePlacement:
        """실패 기록을 이미 있으면 실패하는 꼴로 놓는다. 자기 기록을 놓았으면 `placed`가 참이다.
        기록이 이미 있으면 먼저 놓인 것이 그대로 남고 그 기록의 코드를 낸다. 놓지 못하면(기록의
        이름을 폴더가 차지한 경우를 포함한다) `BackupFolderError`다. 임시 파일은 정상 종료와 오류 때
        지운다. 프로세스가 강제로 끊기면 남을 수 있고, 이름이 세 꼴이 아니라 훑기에는 나오지
        않는다."""
        final = self._root / stem.failure_name
        temporary = self._root / f".{stem.failure_name}.{uuid4().hex}.tmp"
        try:
            self._write_temporary(temporary, record.to_json())
            try:
                os.link(temporary, final)
            except FileExistsError:
                return self._placement_of_existing(stem)
            return FailurePlacement(placed=True, code=record.code)
        except OSError:
            raise BackupFolderError("실패 기록을 놓지 못했다") from None
        finally:
            with suppress(OSError):
                os.unlink(temporary)

    def _placement_of_existing(self, stem: BackupStem) -> FailurePlacement:
        code = self.read_failure_code(stem)
        if code is None:
            raise BackupFolderError("실패 기록의 이름을 보통 파일이 아닌 것이 차지했다")
        return FailurePlacement(placed=False, code=code)

    @staticmethod
    def _write_temporary(path: Path, data: bytes) -> None:
        """주인만 읽고 쓰는 모드로 임시 파일을 만들어 다 쓰고 디스크에 내려쓴다."""
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        descriptor = os.open(path, flags, _FAILURE_MODE)
        with os.fdopen(descriptor, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
