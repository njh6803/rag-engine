"""진단 묶음 폴더(`RAG_DIAG_DIR`)를 다루는 어댑터(`DiagBundleFolder`, diag-bundle 명세 "묶음 폴더와
묶음의 생애", "묶음 폴더가 없거나 쓸 수 없을 때").

이름이 묶음의 꼴에 맞고 그 폴더 바로 아래의 보통 파일인 것만 다룬다. 링크와 하위 폴더와 꼴에 맞지
않는 파일은 훑기에 나오지 않고, 남길 개수를 셀 때도 지울 때도 건드리지 않는다. 링크는 따라가지
않는다. 운영체제의 오류는 `DiagFolderError`로 바꿔 올리고 메시지에 경로나 운영체제가 준 글을 싣지
않는다(원칙 V).

쓰기는 네 걸음이다. 임시 이름 `<파일 이름>.partial`을 새로 만들기만 하는 방식(`O_EXCL`)으로 열고,
주인만 읽고 쓰는 권한(0600)으로 내용을 쓰고, 디스크에 내려쓴 뒤(`fsync`), 이미 있는 파일을 덮어쓰지
않는 방식으로 최종 이름을 건다. 최종 이름은 임시 파일에 하드 링크로 건 뒤 임시 이름을 지운다. 링크는
최종 이름이 이미 있으면 "이미 있다"로 실패하므로 먼저 놓인 묶음이 그대로 남는다(`rename`은 POSIX에서
말없이 덮어쓴다). 두 걸음 사이에 끊기면 온전한 묶음 옆에 같은 내용의 `.partial`이 남고, 그것은
`remove_stale_partials`가 치운다.

시각을 보는 판정(낡은 임시 파일)은 지금 시각을 내는 함수를 생성자의 인자로 받는다. 시험은 가짜
시계를 넣는다.
"""

import errno
import logging
import os
import stat
import tempfile
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from rag_engine.adapters.log_format import log_event
from rag_engine.domain.diag_bundles import (
    KEPT_BUNDLE_COUNT,
    PARTIAL_SUFFIX,
    STALE_PARTIAL_SECONDS,
    DiagBundleAbandonedError,
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagBundleVia,
    DiagBundleWritten,
    DiagFolderError,
    DiagFolderUnavailableError,
    parse_diag_bundle_name,
)

_LOGGER = logging.getLogger(__name__)

_FILE_MODE: Final = 0o600
# 빈 이름을 찾으려고 시각을 늦추는 최대 횟수. 묶음은 열 개 남짓이라 이 수에 닿으면 폴더가 이상한
# 것이다.
_MAX_NAME_TRIES: Final = 100


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _create_probe_file(folder: Path) -> None:
    """폴더 안에 파일 하나를 만들었다가 바로 지운다(닫으면 사라지는 임시 파일이다). 쓸 수 있는지는
    운영체제에 묻지 않고 만들어 본다. 권한 비트를 읽는 방법은 Windows와 컨테이너의 마운트에서 실제
    쓰기 결과와 어긋난다."""
    with tempfile.TemporaryFile(dir=folder):
        pass


def _folder_error_of(error: OSError) -> DiagFolderError:
    """운영체제 오류를 폴더 오류로 바꾼다. 메시지에 경로나 운영체제가 준 글을 싣지 않는다."""
    if error.errno == errno.ENOSPC:
        return DiagFolderError("진단 묶음 폴더에 남은 자리가 없다")
    return DiagFolderError("진단 묶음 폴더에 쓰지 못했다")


def _lstat(path: Path) -> os.stat_result | None:
    """링크를 따라가지 않고 파일의 상태를 낸다. 없으면 `None`이다."""
    try:
        return os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise DiagFolderError("진단 묶음 파일의 상태를 읽지 못했다") from None


def _regular_file(path: Path) -> bool:
    """그 이름이 보통 파일인지 본다. 없거나 링크나 폴더면 거짓이다."""
    status = _lstat(path)
    return status is not None and stat.S_ISREG(status.st_mode)


def _entry_of(entry: os.DirEntry[str]) -> DiagBundleEntry | None:
    """훑은 파일 하나가 묶음 이름의 꼴에 맞는 보통 파일이면 항목으로, 아니면 `None`으로 바꾼다."""
    name = parse_diag_bundle_name(entry.name)
    if name is None:
        return None
    try:
        if not entry.is_file(follow_symlinks=False):
            return None
        size = entry.stat(follow_symlinks=False).st_size
    except FileNotFoundError:
        return None  # 훑는 사이에 사라진 파일이다.
    except OSError:
        # 사라진 것이 아니라 읽지 못한 파일을 조용히 빼면 빠진 목록이 성공처럼 나간다.
        raise DiagFolderError("진단 묶음 파일의 상태를 읽지 못했다") from None
    return DiagBundleEntry(name, size)


def _discard(path: Path) -> None:
    """쓰다 만 임시 파일을 지운다. 이미 없거나 지우지 못해도 올리지 않는다(남으면 낡은 임시 파일을
    치우는 일이 치운다)."""
    with suppress(OSError):
        os.unlink(path)


def _give_up_if(abandoned: Callable[[], bool] | None) -> None:
    """부르는 쪽이 끊었다고 알렸으면 쓰기를 그만둔다."""
    if abandoned is not None and abandoned():
        raise DiagBundleAbandonedError("부르는 쪽이 끊어 진단 묶음을 쓰다 그만두었다")


class LocalDiagBundleFolder:
    """운영체제의 폴더 하나를 진단 묶음 폴더로 쓰는 어댑터. `root`가 `None`이면 설정
    `RAG_DIAG_DIR`이 없는 것이라 모든 메서드가 `DiagFolderUnavailableError`를 올린다. `clock`은 지금
    시각을 내는 함수다."""

    def __init__(self, root: Path | None, clock: Callable[[], datetime] = _utc_now) -> None:
        self._root = root
        self._clock = clock

    def _require_root(self) -> Path:
        if self._root is None:
            raise DiagFolderUnavailableError("RAG_DIAG_DIR이 없다")
        return self._root

    def check_writable(self) -> None:
        root = self._require_root()
        try:
            exists = root.exists()
            is_folder = root.is_dir()
        except OSError:
            # 상위 폴더를 탐색할 권한이 없으면 "없다"가 아니라 운영체제 오류가 난다.
            raise DiagFolderUnavailableError(
                "RAG_DIAG_DIR이 가리키는 폴더를 열어 볼 수 없다"
            ) from None
        if not exists:
            raise DiagFolderUnavailableError("RAG_DIAG_DIR이 가리키는 폴더가 없다")
        if not is_folder:
            raise DiagFolderUnavailableError("RAG_DIAG_DIR이 가리키는 것이 폴더가 아니다")
        try:
            _create_probe_file(root)
        except OSError:
            raise DiagFolderUnavailableError("RAG_DIAG_DIR 폴더에 쓸 수 없다") from None

    def scan(self) -> list[DiagBundleEntry]:
        root = self._require_root()
        try:
            with os.scandir(root) as entries:
                found = [item for item in map(_entry_of, entries) if item is not None]
        except OSError:
            raise DiagFolderError("진단 묶음 폴더를 훑지 못했다") from None
        found.sort(key=lambda item: item.name.text, reverse=True)
        return found

    def write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None = None,
    ) -> DiagBundleWritten:
        root = self._require_root()
        first = DiagBundleName.at(created_at, via)
        for delay in range(_MAX_NAME_TRIES):
            candidate = first.delayed(delay)
            if self._write_once(root, candidate, render, abandoned):
                return self._trim_excess(root, candidate)
        raise DiagFolderError("진단 묶음의 빈 이름을 찾지 못했다")

    def _write_once(
        self,
        root: Path,
        name: DiagBundleName,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None,
    ) -> bool:
        """그 이름으로 한 번 써 본다. 최종 이름이나 임시 이름이 이미 있어 쓰지 못했으면 거짓이다.
        `abandoned`가 참이면 임시 파일을 열기 전과 최종 이름을 걸기 직전에 그만둔다."""
        final = root / name.text
        partial = root / name.partial_text
        if os.path.lexists(final):
            return False
        _give_up_if(abandoned)
        # 내용은 실제로 쓸 이름의 시각으로 먼저 짓는다. 지으면서 난 예외가 열린 파일을 남기지 않게
        # 한다.
        content = render(name.created_at)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(partial, flags, _FILE_MODE)
        except FileExistsError:
            return False
        except OSError as error:
            raise _folder_error_of(error) from None
        try:
            self._write_content(descriptor, content)
            _give_up_if(abandoned)
            linked = self._link(partial, final)
        finally:
            _discard(partial)
        if linked:
            self._sync_folder(root)
        return linked

    @staticmethod
    def _link(partial: Path, final: Path) -> bool:
        """임시 파일에 최종 이름을 건다. 이미 있으면 덮어쓰지 않고 거짓이다."""
        try:
            os.link(partial, final)
        except FileExistsError:
            return False
        except OSError as error:
            raise _folder_error_of(error) from None
        return True

    @staticmethod
    def _write_content(descriptor: int, content: bytes) -> None:
        """열어 둔 임시 파일에 내용을 쓰고 디스크에 내려쓴 뒤 닫는다."""
        try:
            with os.fdopen(descriptor, "wb") as file:
                file.write(content)
                file.flush()
                os.fsync(file.fileno())
        except OSError as error:
            raise _folder_error_of(error) from None

    @staticmethod
    def _sync_folder(root: Path) -> None:
        """폴더를 디스크에 내려쓴다. 이름은 이미 걸렸으므로 실패해도 오류로 올리지 않는다. Windows는
        폴더를 파일처럼 열 수 없어 건너뛴다."""
        if os.name == "nt":
            return
        with suppress(OSError):
            descriptor = os.open(root, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def _trim_excess(self, root: Path, written: DiagBundleName) -> DiagBundleWritten:
        """방금 쓴 묶음을 뺀 낡은 묶음을 이름 차례로 앞의 것부터 지워 `KEPT_BUNDLE_COUNT`개를
        남긴다. 훑지 못하거나 지우지 못해도 쓰기는 성공이고 다음 생성이 다시 지운다."""
        try:
            names = sorted((item.name for item in self.scan()), key=lambda item: item.text)
        except DiagFolderError:
            log_event(_LOGGER, "diag_bundle_trim_scan_failed", level=logging.WARNING)
            return DiagBundleWritten(written)
        excess = len(names) - KEPT_BUNDLE_COUNT
        candidates = [name for name in names if name != written]
        trimmed: list[DiagBundleName] = []
        not_trimmed: list[DiagBundleName] = []
        for name in candidates[: max(excess, 0)]:
            try:
                os.unlink(root / name.text)
            except FileNotFoundError:
                continue  # 다른 쪽이 먼저 지웠다.
            except OSError:
                not_trimmed.append(name)
                log_event(_LOGGER, "diag_bundle_trim_failed", level=logging.WARNING, name=name.text)
                continue
            trimmed.append(name)
            log_event(_LOGGER, "diag_bundle_trimmed", name=name.text)
        return DiagBundleWritten(written, tuple(trimmed), tuple(not_trimmed))

    def read(self, name: DiagBundleName) -> bytes:
        path = self._require_root() / name.text
        if not _regular_file(path):
            raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다")
        # 위 검사와 여는 사이에 이름이 링크로 바뀌어도 따라가지 않도록, 열 때도 링크를 따라가지 않고
        # 연 파일이 보통 파일인지 그 파일에서 다시 본다. 쓰는 쪽 없는 FIFO로 바뀌어도 열다가 멈추지
        # 않도록 기다리지 않고 연다(보통 파일은 영향이 없다). Windows에는 `O_NOFOLLOW`와
        # `O_NONBLOCK`이 없어 위 검사만 남는다.
        flags = (
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
            | getattr(os, "O_BINARY", 0)
        )
        try:
            descriptor = os.open(path, flags)
        except FileNotFoundError:
            raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다") from None
        except OSError as error:
            if error.errno == errno.ELOOP:
                raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다") from None
            raise DiagFolderError("진단 묶음을 읽지 못했다") from None
        try:
            with os.fdopen(descriptor, "rb") as file:
                if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                    raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다")
                return file.read()
        except OSError:
            raise DiagFolderError("진단 묶음을 읽지 못했다") from None

    def delete(self, name: DiagBundleName) -> None:
        path = self._require_root() / name.text
        if not _regular_file(path):
            raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다")
        try:
            os.unlink(path)
        except FileNotFoundError:
            raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다") from None
        except OSError:
            raise DiagFolderError("진단 묶음을 지우지 못했다") from None
        log_event(_LOGGER, "diag_bundle_deleted", name=name.text)

    def remove_stale_partials(self) -> tuple[str, ...]:
        root = self._require_root()
        cutoff = self._clock().timestamp() - STALE_PARTIAL_SECONDS
        try:
            with os.scandir(root) as entries:
                stale = [entry for entry in entries if _is_stale_partial(entry, cutoff)]
        except OSError:
            raise DiagFolderError("진단 묶음 폴더를 훑지 못했다") from None
        removed: list[str] = []
        for entry in stale:
            try:
                os.unlink(root / entry.name)
            except FileNotFoundError:
                continue  # 다른 쪽이 먼저 치웠다.
            except OSError:
                log_event(
                    _LOGGER, "diag_partial_remove_failed", level=logging.WARNING, name=entry.name
                )
                continue
            removed.append(entry.name)
            log_event(_LOGGER, "diag_partial_removed", name=entry.name)
        return tuple(removed)


def _is_stale_partial(entry: os.DirEntry[str], cutoff: float) -> bool:
    """앞이 묶음 이름의 꼴이고 끝이 `.partial`인 보통 파일이며 `cutoff`보다 전에 고쳐졌으면
    참이다."""
    if not entry.name.endswith(PARTIAL_SUFFIX):
        return False
    if parse_diag_bundle_name(entry.name.removesuffix(PARTIAL_SUFFIX)) is None:
        return False
    try:
        if not entry.is_file(follow_symlinks=False):
            return False
        return entry.stat(follow_symlinks=False).st_mtime < cutoff
    except OSError:
        return False  # 훑는 사이에 사라진 파일이다.
