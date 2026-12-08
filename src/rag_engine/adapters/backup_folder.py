"""백업 폴더(`RAG_BACKUP_DIR`)를 다루는 어댑터(backup-upgrade 명세 "백업 폴더에 두는 것").

이름이 세 꼴(`<줄기>.backup`, `<줄기>.backup.partial`, `<줄기>.failed.json`)에 맞고 그 폴더 바로
아래의 보통 파일인 것만 다룬다. 링크와 폴더와 세 꼴이 아닌 파일은 훑기에 나오지 않고 지우지도
않는다. 모든 메서드는 부르는 동안 스레드가 막히므로 이벤트 루프 밖의 스레드에서 부른다. 운영체제
오류는 `BackupFolderError`로 바꿔 올린다. 메시지에 경로를 싣지 않는다.

만드는 중인 파일을 열어 멤버를 쓰기, 다 됐다고 이름 바꾸기, 남은 자리 읽기는 백업을 만드는 쪽이
더한다.

실패 기록은 이미 있으면 실패하는 꼴로 놓는다. 임시 이름의 파일에 다 쓴 뒤 그 파일을 최종 이름에 하드
링크로 걸고 임시 파일을 지운다. 최종 이름에 기록이 이미 있으면 링크가 "이미 있다"로 실패하고 먼저
놓인 기록이 그대로 남는다(프로브 `fs-partial-semantics`). 최종 이름을 "없을 때만 만든다"로 열어 바로
쓰면 쓰는 도중에 죽을 때 덜 쓴 기록이 최종 이름에 남으므로 쓰지 않는다.
"""

import os
import stat
import struct
import zlib
from contextlib import suppress
from pathlib import Path
from typing import Final
from uuid import uuid4

from rag_engine.domain.backups import (
    BackupEntry,
    BackupFailureRecord,
    BackupFolderError,
    BackupHeader,
    BackupHeaderError,
    BackupShape,
    BackupStem,
    FailurePlacement,
    parse_backup_file_name,
)
from rag_engine.domain.errors import ErrorCode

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


class LocalBackupFolder:
    """운영체제의 폴더 하나를 백업 폴더로 쓰는 어댑터."""

    def __init__(self, root: Path) -> None:
        self._root = root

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

    def read_failure_code(self, stem: BackupStem) -> str | None:
        """그 줄기의 실패 기록에서 실패 코드를 읽는다. 기록이 없거나 보통 파일이 아니면 `None`이다.
        있는데 해석할 수 없거나(꼴이 틀렸거나 너무 깊게 겹쳤거나 `_MAX_RECORD_BYTES`보다 크면)
        `internal_error`다. 파일을 열거나 읽지 못하면 `BackupFolderError`다."""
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
        if len(data) > _MAX_RECORD_BYTES:
            return ErrorCode.INTERNAL_ERROR.value
        try:
            return BackupFailureRecord.parse_code(data)
        except ValueError:
            return ErrorCode.INTERNAL_ERROR.value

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
