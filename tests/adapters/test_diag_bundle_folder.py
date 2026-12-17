"""진단 묶음 폴더 어댑터(diag-bundle 티켓 04, 명세 "묶음 폴더와 묶음의 생애", "어댑터 시험").

실제 임시 폴더에서 본다. 이름의 꼴, `.partial`을 거쳐 쓰는 것, 이미 있는 이름을 덮어쓰지 않는 것,
남길 개수, 방금 쓴 묶음이 이름 차례로 가장 앞이어도 남는 것, 낡은 `.partial`만 치우는 것, 꼴에 맞지
않는 파일과 하위 폴더와 링크를 건드리지 않는 것, 파일의 권한, 폴더를 쓸 수 없다고 보는 네 경우다.
선례는 `tests/adapters/test_backup_folder_check.py`와 `test_backup_folder_deleting.py`다.
"""

import errno
import logging
import os
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from rag_engine.adapters.diag_bundle_folder import LocalDiagBundleFolder
from rag_engine.domain.diag_bundles import (
    KEPT_BUNDLE_COUNT,
    STALE_PARTIAL_SECONDS,
    DiagBundleAbandonedError,
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagBundleVia,
    DiagFolderError,
    DiagFolderUnavailableError,
)

NOW = datetime(2026, 12, 13, 1, 20, 5, tzinfo=UTC)
SCREEN = DiagBundleVia.SCREEN
COMMAND = DiagBundleVia.COMMAND


def _name(seconds: int, via: DiagBundleVia = SCREEN) -> DiagBundleName:
    """`NOW`에서 `seconds`초 뒤(음수면 앞)의 이름."""
    return DiagBundleName(NOW + timedelta(seconds=seconds), via)


def _content(created_at: datetime) -> bytes:
    return f'{{"created_at": "{created_at.isoformat()}"}}'.encode()


def _fixed(content: bytes = b"{}") -> Callable[[datetime], bytes]:
    return lambda _created_at: content


def _make_folder(root: Path, clock_now: datetime = NOW) -> LocalDiagBundleFolder:
    return LocalDiagBundleFolder(root, clock=lambda: clock_now)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path / "diag"
    folder.mkdir()
    return folder


@pytest.fixture
def folder(root: Path) -> LocalDiagBundleFolder:
    return _make_folder(root)


def _put(root: Path, name: DiagBundleName, content: bytes = b"{}") -> Path:
    path = root / name.text
    path.write_bytes(content)
    return path


def _put_partial(root: Path, name: DiagBundleName, *, age_seconds: float) -> Path:
    """고쳐진 지 `age_seconds`초 된 임시 파일을 둔다(고쳐진 시각은 `NOW`에서 센다)."""
    path = root / name.partial_text
    path.write_bytes(b"{")
    moment = (NOW - timedelta(seconds=age_seconds)).timestamp()
    os.utime(path, (moment, moment))
    return path


def _names(root: Path) -> list[str]:
    return sorted(path.name for path in root.iterdir())


# ---------------------------------------------------------------- 폴더를 쓸 수 있는지 보기


def test_있고_쓸_수_있는_폴더는_지나고_흔적을_남기지_않는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    folder.check_writable()

    assert list(root.iterdir()) == []


def test_설정이_없으면_쓸_수_없다고_본다() -> None:
    with pytest.raises(DiagFolderUnavailableError):
        LocalDiagBundleFolder(None).check_writable()


def test_경로가_없으면_쓸_수_없다고_보고_만들지_않는다(tmp_path: Path) -> None:
    missing = tmp_path / "없는-진단-폴더"

    with pytest.raises(DiagFolderUnavailableError) as caught:
        LocalDiagBundleFolder(missing).check_writable()

    assert "없는-진단-폴더" not in str(caught.value)
    assert not missing.exists()


def test_폴더가_아니면_쓸_수_없다고_본다(tmp_path: Path) -> None:
    file = tmp_path / "diag"
    file.write_bytes(b"")

    with pytest.raises(DiagFolderUnavailableError):
        LocalDiagBundleFolder(file).check_writable()


def test_쓰기가_거절되면_쓸_수_없다고_보고_경로를_싣지_않는다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 폴더에 쓰기를 막는 방법은 운영체제마다 다르다(Windows는 폴더의 읽기 전용 표지가 파일 만들기를
    # 막지 않는다). 쓰기가 거절된 것을 파일을 만드는 자리에서 꾸며 낸다.
    def refuse(directory: Path) -> None:
        raise PermissionError(f"{directory} 쓰기가 거절됐다")

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder._create_probe_file", refuse)

    with pytest.raises(DiagFolderUnavailableError) as caught:
        folder.check_writable()

    assert str(root) not in str(caught.value)


def test_상위_폴더를_탐색할_수_없으면_경로_없이_쓸_수_없다고_본다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "탐색-불가"
    original = Path.exists

    def deny(self: Path, *, follow_symlinks: bool = True) -> bool:
        if self == target:
            raise PermissionError(f"{self} 탐색이 거절됐다")
        return original(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "exists", deny)

    with pytest.raises(DiagFolderUnavailableError) as caught:
        LocalDiagBundleFolder(target).check_writable()

    assert "탐색-불가" not in str(caught.value)


def test_설정이_없으면_다른_메서드도_쓸_수_없다고_본다() -> None:
    absent = LocalDiagBundleFolder(None)

    with pytest.raises(DiagFolderUnavailableError):
        absent.scan()
    with pytest.raises(DiagFolderUnavailableError):
        absent.write(NOW, SCREEN, _fixed())


# ---------------------------------------------------------------- 목록


def test_목록은_최근_것부터_이름과_크기와_만든_길을_낸다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    _put(root, _name(-20), b"1" * 3)
    _put(root, _name(0, COMMAND), b"2" * 5)
    _put(root, _name(0, SCREEN), b"3" * 7)

    assert folder.scan() == [
        DiagBundleEntry(_name(0, SCREEN), 7),
        DiagBundleEntry(_name(0, COMMAND), 5),
        DiagBundleEntry(_name(-20), 3),
    ]


def test_목록은_묶음을_열지_않고_크기를_파일에서_읽는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    # 내용이 JSON이 아니어도 목록에 든다. 이름이 꼴에 맞는 보통 파일이면 된다.
    _put(root, _name(0), b"\xff\xfe not json")

    assert folder.scan() == [DiagBundleEntry(_name(0), 11)]


def test_목록은_꼴에_맞지_않는_이름을_싣지_않는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    good = _name(0)
    _put(root, good)
    for bad in [
        good.text + "\n",  # 끝의 줄바꿈
        "rag-engine-diag-２０２６１２１３T012005Z-screen.json",  # 전각 숫자
        "rag-engine-diag-٢٠٢٦١٢١٣T012005Z-screen.json",  # 아라비아 인도 숫자
        "rag-engine-diag-20261213T012005Z-other.json",
        "rag-engine-diag-20261345T012005Z-screen.json",  # 없는 시각
        "notes.json",
    ]:
        try:
            (root / bad).write_bytes(b"x")
        except OSError:
            continue  # 이 운영체제가 만들 수 없는 이름(끝의 줄바꿈)은 건너뛴다.

    assert [entry.name for entry in folder.scan()] == [good]


def test_목록은_임시_파일과_하위_폴더와_링크를_싣지_않는다(
    tmp_path: Path, root: Path, folder: LocalDiagBundleFolder
) -> None:
    _put(root, _name(0))
    _put_partial(root, _name(-5), age_seconds=0)
    (root / _name(-10).text).mkdir()  # 이름이 꼴에 맞는 하위 폴더
    real = tmp_path / "밖에-있는-진짜.json"
    real.write_bytes(b"x" * 99)
    (root / _name(-15).text).symlink_to(real)  # 이름이 꼴에 맞는 링크

    assert [entry.name for entry in folder.scan()] == [_name(0)]


def test_빈_폴더의_목록은_비어_있다(folder: LocalDiagBundleFolder) -> None:
    assert folder.scan() == []


class _VanishedEntry:
    """훑는 사이에 지워져 상태를 읽으려는 순간 사라진 파일."""

    def __init__(self, name: str) -> None:
        self.name = name

    def is_file(self, *, follow_symlinks: bool = True) -> bool:
        raise FileNotFoundError(self.name)

    def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
        raise FileNotFoundError(self.name)


def test_훑는_도중에_사라진_파일은_목록에서_뺀다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(root, _name(0))
    original = os.scandir

    @contextmanager
    def scandir_with_vanished(path: Path) -> Generator[list[object]]:
        with original(path) as entries:
            yield [*entries, _VanishedEntry(_name(-10).text)]

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.scandir", scandir_with_vanished)

    assert [entry.name for entry in folder.scan()] == [_name(0)]


class _UnreadableEntry:
    """사라진 것이 아니라 상태를 읽다가 운영체제 오류가 난 파일."""

    def __init__(self, name: str) -> None:
        self.name = name

    def is_file(self, *, follow_symlinks: bool = True) -> bool:
        return True

    def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
        raise OSError(errno.EIO, "입출력 오류")


def test_사라진_것이_아니라_상태를_읽지_못한_파일이_있으면_빠진_목록을_내지_않고_오류로_올린다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(root, _name(0))
    original = os.scandir

    @contextmanager
    def scandir_with_unreadable(path: Path) -> Generator[list[object]]:
        with original(path) as entries:
            yield [*entries, _UnreadableEntry(_name(-10).text)]

    monkeypatch.setattr(
        "rag_engine.adapters.diag_bundle_folder.os.scandir", scandir_with_unreadable
    )

    with pytest.raises(DiagFolderError) as raised:
        folder.scan()
    assert not isinstance(raised.value, DiagBundleNotFoundError)


# ---------------------------------------------------------------- 쓰기


def test_임시_이름을_거쳐_쓰고_다_쓴_뒤에는_최종_이름만_남는다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 최종 이름을 거는 순간 폴더에는 다 쓴 내용이 든 임시 이름만 있고 최종 이름은 없다.
    at_link: list[tuple[list[str], bytes]] = []
    original = os.link

    def spy(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        at_link.append((_names(root), Path(source).read_bytes()))
        original(source, target)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.link", spy)

    result = folder.write(NOW, SCREEN, _content)

    assert result.name == _name(0)
    assert at_link == [([_name(0).partial_text], _content(NOW))]
    assert _names(root) == [_name(0).text]
    assert (root / _name(0).text).read_bytes() == _content(NOW)


def test_내용은_UTF_8_바이트_그대로_쓴다(root: Path, folder: LocalDiagBundleFolder) -> None:
    folder.write(NOW, COMMAND, _fixed('{"한글": "그대로"}'.encode()))

    assert (root / _name(0, COMMAND).text).read_bytes().decode() == '{"한글": "그대로"}'


def test_임시_파일은_새로_만들기만_하는_방식으로_주인만_읽고_쓰는_권한으로_연다(
    folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[tuple[str, int, int]] = []
    original = os.open

    def spy(path: str | os.PathLike[str], flags: int, mode: int = 0o777, **kwargs: int) -> int:
        opened.append((os.fspath(path), flags, mode))
        return original(path, flags, mode, **kwargs)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.open", spy)

    folder.write(NOW, SCREEN, _fixed())

    partial = [item for item in opened if item[0].endswith(_name(0).partial_text)]
    assert len(partial) == 1
    _, flags, mode = partial[0]
    assert flags & os.O_CREAT
    assert flags & os.O_EXCL
    assert mode == 0o600


def test_이름을_바꾸기_전에_디스크에_내려쓴다(
    folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 리눅스에서는 이름을 건 뒤 폴더에도 fsync를 하므로, 불렸는지만 보면 파일의 fsync를 빼도
    # 초록이다. 그래서 이름을 거는 호출(link)보다 앞서 fsync가 불렸는지 차례로 본다.
    events: list[str] = []
    original_fsync = os.fsync
    original_link = os.link

    def spy_fsync(descriptor: int) -> None:
        events.append("fsync")
        original_fsync(descriptor)

    def spy_link(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        events.append("link")
        original_link(source, target)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.fsync", spy_fsync)
    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.link", spy_link)

    folder.write(NOW, SCREEN, _fixed())

    assert "link" in events
    assert "fsync" in events[: events.index("link")]


def test_최종_이름이_이미_있으면_덮어쓰지_않고_다음_초의_이름으로_쓴다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    taken = _put(root, _name(0), "먼저 쓴 묶음".encode())

    result = folder.write(NOW, SCREEN, _content)

    assert result.name == _name(1)
    assert taken.read_bytes() == "먼저 쓴 묶음".encode()
    # 내용에 든 시각은 늦춘 이름의 시각이다.
    assert (root / _name(1).text).read_bytes() == _content(NOW + timedelta(seconds=1))


def test_임시_이름이_이미_있으면_그_파일은_그대로_두고_다음_초의_이름으로_쓴다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    other = _put_partial(root, _name(0), age_seconds=0)

    result = folder.write(NOW, SCREEN, _fixed(b"{}"))

    assert result.name == _name(1)
    assert other.read_bytes() == b"{"


def test_이름이_이어서_겹치면_빈_이름이_나올_때까지_늦춘다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    for second in range(3):
        _put(root, _name(second))

    assert folder.write(NOW, SCREEN, _fixed()).name == _name(3)


def test_화면과_명령이_같은_초에_만들어도_끝의_낱말이_달라_이름이_겹치지_않는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    _put(root, _name(0, SCREEN))

    assert folder.write(NOW, COMMAND, _fixed()).name == _name(0, COMMAND)


def test_쓰기가_실패하면_임시_파일을_지우고_아무것도_지우지_않는다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    for second in range(-KEPT_BUNDLE_COUNT, 0):
        _put(root, _name(second))
    before = _names(root)

    def full_disk(_descriptor: int) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.fsync", full_disk)

    with pytest.raises(DiagFolderError) as caught:
        folder.write(NOW, SCREEN, _fixed())

    assert _names(root) == before
    assert "남은 자리가 없다" in str(caught.value)
    assert str(root) not in str(caught.value)
    assert "No space" not in str(caught.value)


def test_내용을_짓다가_예외가_나도_임시_파일을_남기지_않는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    def broken(_created_at: datetime) -> bytes:
        raise RuntimeError("짓다가 끊겼다")

    with pytest.raises(RuntimeError):
        folder.write(NOW, SCREEN, broken)

    assert _names(root) == []


def test_끊겼다고_이미_알리면_내용을_짓지도_임시_파일을_열지도_않고_그만둔다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    rendered: list[datetime] = []

    def render(created_at: datetime) -> bytes:
        rendered.append(created_at)
        return b"{}"

    with pytest.raises(DiagBundleAbandonedError):
        folder.write(NOW, COMMAND, render, lambda: True)

    assert rendered == []
    assert _names(root) == []


def test_내려쓴_뒤_이름을_걸기_직전에_끊겼다고_알리면_임시_파일을_지우고_묶음을_남기지_않는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    for second in range(-3, 0):
        _put(root, _name(second))
    before = _names(root)
    answers = iter([False, True])  # 열기 전은 아직, 이름을 걸기 직전은 끊김

    with pytest.raises(DiagBundleAbandonedError):
        folder.write(NOW, COMMAND, _fixed(), lambda: next(answers))

    assert _names(root) == before


def test_이름을_건_뒤에는_끊겼다고_알려도_묶음을_지우지_않는다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    answers = iter([False, False, True])  # 세 번째 물음은 이름을 건 뒤라 오지 않는다

    written = folder.write(NOW, COMMAND, _fixed(), lambda: next(answers))

    assert _names(root) == [written.name.text]


# ---------------------------------------------------------------- 남길 개수


def test_열한_번째_묶음을_쓰면_이름_차례로_앞의_하나를_지워_열을_남긴다(
    root: Path, folder: LocalDiagBundleFolder, caplog: pytest.LogCaptureFixture
) -> None:
    for second in range(-KEPT_BUNDLE_COUNT, 0):  # 이미 열 개
        _put(root, _name(second))

    with caplog.at_level(logging.INFO):
        result = folder.write(NOW, SCREEN, _fixed())

    assert result.trimmed == (_name(-KEPT_BUNDLE_COUNT),)
    assert result.not_trimmed == ()
    assert len(_names(root)) == KEPT_BUNDLE_COUNT
    assert _name(-KEPT_BUNDLE_COUNT).text not in _names(root)
    assert _name(0).text in _names(root)
    trimmed_logs = [r for r in caplog.records if r.getMessage() == "diag_bundle_trimmed"]
    assert [r.__dict__["event_fields"] for r in trimmed_logs] == [
        {"name": _name(-KEPT_BUNDLE_COUNT).text}
    ]


def test_열_개_이하이면_아무것도_지우지_않는다(root: Path, folder: LocalDiagBundleFolder) -> None:
    for second in range(-(KEPT_BUNDLE_COUNT - 1), 0):  # 아홉 개
        _put(root, _name(second))

    result = folder.write(NOW, SCREEN, _fixed())

    assert result.trimmed == ()
    assert len(_names(root)) == KEPT_BUNDLE_COUNT


def test_화면과_명령으로_만든_묶음을_함께_센다(root: Path, folder: LocalDiagBundleFolder) -> None:
    for second in range(-5, 0):
        _put(root, _name(second, SCREEN))
        _put(root, _name(second, COMMAND))

    folder.write(NOW, COMMAND, _fixed())

    assert len(_names(root)) == KEPT_BUNDLE_COUNT


def test_방금_쓴_묶음의_이름이_가장_앞이어도_지우지_않고_그다음으로_앞선_것을_지운다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    # 서버의 시계가 뒤로 갔거나 명령이 오래 돌아, 방금 쓴 묶음의 이름이 이름 차례로 가장 앞이다.
    for second in range(1, KEPT_BUNDLE_COUNT + 1):
        _put(root, _name(second))

    result = folder.write(NOW, SCREEN, _fixed())

    assert result.name == _name(0)
    assert result.trimmed == (_name(1),)
    names = _names(root)
    assert _name(0).text in names
    assert _name(1).text not in names
    assert len(names) == KEPT_BUNDLE_COUNT


def test_다음_생성의_정리는_그_묶음을_여느_묶음과_같이_이름_차례로_다룬다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    for second in range(1, KEPT_BUNDLE_COUNT + 1):
        _put(root, _name(second))
    folder.write(NOW, SCREEN, _fixed())  # 이름이 가장 앞이지만 방금 쓴 것이라 남는다

    result = folder.write(NOW + timedelta(seconds=100), SCREEN, _fixed())

    assert _name(0) in result.trimmed
    assert _name(0).text not in _names(root)


def test_낡은_묶음을_지우지_못해도_쓰기는_성공하고_결과와_로그에_이름을_남긴다(
    root: Path,
    folder: LocalDiagBundleFolder,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    for second in range(-KEPT_BUNDLE_COUNT, 0):
        _put(root, _name(second))
    stuck = _name(-KEPT_BUNDLE_COUNT)
    original = os.unlink

    def refuse(path: str | os.PathLike[str], *args: int, **kwargs: int) -> None:
        if os.fspath(path).endswith(stuck.text):
            raise PermissionError(f"{path} 지우기가 거절됐다")
        original(path, *args, **kwargs)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.unlink", refuse)

    with caplog.at_level(logging.INFO):
        result = folder.write(NOW, SCREEN, _fixed())

    assert result.name == _name(0)
    assert result.trimmed == ()
    assert result.not_trimmed == (stuck,)
    assert (root / stuck.text).exists()
    failed = [r for r in caplog.records if r.getMessage() == "diag_bundle_trim_failed"]
    assert [r.__dict__["event_fields"] for r in failed] == [{"name": stuck.text}]
    assert str(root) not in caplog.text


def test_지우려는_사이에_다른_쪽이_먼저_지운_묶음은_지나친다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    for second in range(-KEPT_BUNDLE_COUNT, 0):
        _put(root, _name(second))
    gone = _name(-KEPT_BUNDLE_COUNT)
    original = os.unlink

    def vanish_first(path: str | os.PathLike[str], *args: int, **kwargs: int) -> None:
        if os.fspath(path).endswith(gone.text):
            original(path, *args, **kwargs)  # 다른 쪽이 먼저 지웠다
            raise FileNotFoundError(path)
        original(path, *args, **kwargs)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.unlink", vanish_first)

    result = folder.write(NOW, SCREEN, _fixed())

    assert result.not_trimmed == ()
    assert gone.text not in _names(root)


def test_정리는_꼴에_맞지_않는_파일과_하위_폴더와_링크를_세지도_지우지도_않는다(
    tmp_path: Path, root: Path, folder: LocalDiagBundleFolder
) -> None:
    for second in range(-KEPT_BUNDLE_COUNT, 0):
        _put(root, _name(second))
    keep_files = {
        "notes.json": "운영자의 메모".encode(),
        "notes.partial": b"x",
        "rag-engine-diag-20200101T000000Z-other.json": b"x",
    }
    for file_name, content in keep_files.items():
        (root / file_name).write_bytes(content)
    (root / "하위-폴더").mkdir()
    (root / "하위-폴더" / _name(-100).text).write_bytes("깊은 곳".encode())
    real = tmp_path / "밖의-진짜.json"
    real.write_bytes("밖".encode())
    (root / _name(-200).text).symlink_to(real)  # 이름은 가장 낡은 묶음이지만 링크다
    (root / _name(-300).text).mkdir()  # 이름이 꼴에 맞는 하위 폴더

    result = folder.write(NOW, SCREEN, _fixed())

    assert result.trimmed == (_name(-KEPT_BUNDLE_COUNT),)
    for file_name, content in keep_files.items():
        assert (root / file_name).read_bytes() == content
    assert (root / "하위-폴더" / _name(-100).text).read_bytes() == "깊은 곳".encode()
    assert (root / _name(-200).text).is_symlink()
    assert real.read_bytes() == "밖".encode()
    assert (root / _name(-300).text).is_dir()


# ---------------------------------------------------------------- 읽기와 지우기


def test_읽기는_파일을_끝까지_읽는다(root: Path, folder: LocalDiagBundleFolder) -> None:
    _put(root, _name(0), "내용 전부".encode())

    assert folder.read(_name(0)) == "내용 전부".encode()


def test_읽기는_쓰는_쪽_없는_FIFO로_바뀐_이름에서_멈추지_않도록_기다리지_않고_연다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    # FIFO는 리눅스에만 있어 윈도에서는 만들 수 없다. 이 PC에서도 같이 도는 시험이 되도록, 이 환경에
    # 없는 `O_NONBLOCK`을 표지 값으로 심고 읽기가 그 값을 열기 플래그에 싣는지 본다. 실제 열기에는
    # 표지 값을 빼고 넘긴다.
    marker = 0x40000000
    monkeypatch.setattr(os, "O_NONBLOCK", marker, raising=False)
    _put(root, _name(0), b"{}")
    seen: list[int] = []
    original = os.open

    def spy(path: str | os.PathLike[str], flags: int, mode: int = 0o777) -> int:
        seen.append(flags)
        return original(path, flags & ~marker, mode)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.open", spy)

    assert folder.read(_name(0)) == b"{}"
    assert seen
    assert all(flags & marker for flags in seen)


def test_없는_묶음은_읽을_수도_지울_수도_없다(folder: LocalDiagBundleFolder) -> None:
    with pytest.raises(DiagBundleNotFoundError):
        folder.read(_name(0))
    with pytest.raises(DiagBundleNotFoundError):
        folder.delete(_name(0))


def test_지우기는_그_묶음만_지우고_이름을_로그에_남긴다(
    root: Path, folder: LocalDiagBundleFolder, caplog: pytest.LogCaptureFixture
) -> None:
    _put(root, _name(0))
    other = _put(root, _name(-10))

    with caplog.at_level(logging.INFO):
        folder.delete(_name(0))

    assert _names(root) == [other.name]
    deleted = [r for r in caplog.records if r.getMessage() == "diag_bundle_deleted"]
    assert [r.__dict__["event_fields"] for r in deleted] == [{"name": _name(0).text}]


def test_지우기가_겹치면_뒤에_온_쪽은_없다로_끝난다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(root, _name(0))
    original = os.unlink

    def lose_the_race(path: str | os.PathLike[str], *args: int, **kwargs: int) -> None:
        original(path, *args, **kwargs)  # 다른 쪽이 그 사이에 지웠다
        raise FileNotFoundError(path)

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.unlink", lose_the_race)

    with pytest.raises(DiagBundleNotFoundError):
        folder.delete(_name(0))


def test_링크와_하위_폴더는_지우지도_읽지도_않고_가리키는_파일도_그대로다(
    tmp_path: Path, root: Path, folder: LocalDiagBundleFolder
) -> None:
    real = tmp_path / "밖의-진짜.json"
    real.write_bytes("밖".encode())
    link = root / _name(0).text
    link.symlink_to(real)
    directory = root / _name(-10).text
    directory.mkdir()

    for name in (_name(0), _name(-10)):
        with pytest.raises(DiagBundleNotFoundError):
            folder.delete(name)
        with pytest.raises(DiagBundleNotFoundError):
            folder.read(name)

    assert link.is_symlink()
    assert real.read_bytes() == "밖".encode()
    assert directory.is_dir()


def test_지우지_못하면_폴더_오류이고_경로를_싣지_않는다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(root, _name(0))

    def refuse(path: str | os.PathLike[str], *args: int, **kwargs: int) -> None:
        raise PermissionError(f"{path} 지우기가 거절됐다")

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.unlink", refuse)

    with pytest.raises(DiagFolderError) as caught:
        folder.delete(_name(0))

    assert not isinstance(caught.value, DiagBundleNotFoundError)
    assert str(root) not in str(caught.value)


# ---------------------------------------------------------------- 낡은 임시 파일


def test_고쳐진_지_한_시간이_넘은_임시_파일만_치우고_치운_이름을_낸다(
    root: Path, folder: LocalDiagBundleFolder, caplog: pytest.LogCaptureFixture
) -> None:
    stale = _put_partial(root, _name(-100), age_seconds=STALE_PARTIAL_SECONDS + 1)
    on_the_line = _put_partial(root, _name(-200), age_seconds=STALE_PARTIAL_SECONDS)
    recent = _put_partial(root, _name(-300), age_seconds=60)

    with caplog.at_level(logging.INFO):
        removed = folder.remove_stale_partials()

    assert removed == (stale.name,)
    assert not stale.exists()
    assert on_the_line.exists()
    assert recent.exists()
    logged = [r for r in caplog.records if r.getMessage() == "diag_partial_removed"]
    assert [r.__dict__["event_fields"] for r in logged] == [{"name": stale.name}]


def test_앞이_묶음_이름의_꼴이_아닌_임시_파일은_낡았어도_남긴다(
    root: Path, folder: LocalDiagBundleFolder
) -> None:
    old = NOW - timedelta(days=30)
    for file_name in ("notes.partial", "rag-engine-diag-20261213T012005Z-other.json.partial"):
        path = root / file_name
        path.write_bytes(b"x")
        os.utime(path, (old.timestamp(), old.timestamp()))

    assert folder.remove_stale_partials() == ()
    assert _names(root) == sorted(
        ["notes.partial", "rag-engine-diag-20261213T012005Z-other.json.partial"]
    )


def test_다_된_묶음과_링크와_하위_폴더는_낡았어도_치우지_않는다(
    tmp_path: Path, root: Path, folder: LocalDiagBundleFolder
) -> None:
    old = (NOW - timedelta(days=30)).timestamp()
    finished = _put(root, _name(-10))
    os.utime(finished, (old, old))
    real = tmp_path / "밖의-진짜"
    real.write_bytes("밖".encode())
    (root / _name(-20).partial_text).symlink_to(real)  # 이름이 `.partial`인 링크
    (root / _name(-30).partial_text).mkdir()  # 이름이 `.partial`인 하위 폴더

    assert folder.remove_stale_partials() == ()
    assert finished.exists()
    assert (root / _name(-20).partial_text).is_symlink()
    assert real.exists()
    assert (root / _name(-30).partial_text).is_dir()


def test_치우는_일은_쓰기와_따로_돌아_쓰지_못한_생성에서도_치운_것은_그대로다(
    root: Path, folder: LocalDiagBundleFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = _put_partial(root, _name(-100), age_seconds=STALE_PARTIAL_SECONDS + 1)
    kept = _put(root, _name(-50))
    assert folder.remove_stale_partials() == (stale.name,)

    def full_disk(_descriptor: int) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("rag_engine.adapters.diag_bundle_folder.os.fsync", full_disk)
    with pytest.raises(DiagFolderError):
        folder.write(NOW, SCREEN, _fixed())

    assert _names(root) == [kept.name]


def test_지금_시각은_주입한_시계에서_읽는다(root: Path) -> None:
    partial = _put_partial(root, _name(-100), age_seconds=100)
    later = _make_folder(root, NOW + timedelta(seconds=STALE_PARTIAL_SECONDS + 101))

    assert later.remove_stale_partials() == (partial.name,)


def test_폴더를_훑지_못하면_폴더_오류다(tmp_path: Path) -> None:
    gone = LocalDiagBundleFolder(tmp_path / "사라진-폴더", clock=lambda: NOW)

    with pytest.raises(DiagFolderError):
        gone.remove_stale_partials()
    with pytest.raises(DiagFolderError):
        gone.scan()
