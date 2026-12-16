"""진단 묶음의 목록, 내려받기, 삭제와 생성 잠금(diag-bundle 티켓 12, 명세 "묶음 폴더와 묶음의
생애", "관리 API", "단위 시험").

묶음 폴더의 포트에 가짜를 끼운다. 가장 최근 묶음을 열려는 사이에 사라지면 그 묶음을 목록에서 빼고
그다음 묶음을 연다는 것, 폴더를 쓸 수 없을 때와 묶음이 없을 때의 오류 코드, 잠금이 끊겨도 풀리는
것을 본다.
"""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from rag_engine.app.manage_diag_bundles import (
    CreationGate,
    delete_diag_bundle,
    ensure_folder_writable,
    list_diag_bundles,
    read_diag_bundle,
)
from rag_engine.domain.diag_bundle_reading import ReadCheck
from rag_engine.domain.diag_bundles import (
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagBundleVia,
    DiagBundleWritten,
    DiagFolderError,
    DiagFolderUnavailableError,
)
from rag_engine.domain.diag_checks import CheckStatus
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import ErrorCode, RequestError


def _name(minute: int, via: DiagBundleVia = DiagBundleVia.SCREEN) -> DiagBundleName:
    return DiagBundleName(datetime(2026, 12, 16, 5, minute, 0, tzinfo=UTC), via)


def _content(*checks: dict[str, JsonValue]) -> bytes:
    document: dict[str, JsonValue] = {
        "format": 1,
        "created_at": "2026-12-16T05:00:00Z",
        "created_via": "screen",
        "checks": list(checks),
        "release": [],
    }
    return json.dumps(document, ensure_ascii=False).encode("utf-8")


DATABASE_OK: dict[str, JsonValue] = {
    "name": "database",
    "status": "ok",
    "code": "ok",
    "message": "연결됩니다.",
    "details": {},
}
READ_OK = ReadCheck(name="database", status=CheckStatus.OK, code="ok", message="연결됩니다.")


class FakeFolder:
    """묶음 폴더의 가짜. 파일을 메모리에 두고, 훑은 직후에 사라지는 파일을 흉내 낼 수 있다."""

    def __init__(self, files: dict[DiagBundleName, bytes] | None = None) -> None:
        self.files = dict(files or {})
        self.vanish_on_read: set[DiagBundleName] = set()
        self.unavailable = False
        self.scan_error: DiagFolderError | None = None
        self.read_error: DiagFolderError | None = None
        self.delete_error: DiagFolderError | None = None
        self.reads: list[DiagBundleName] = []

    def check_writable(self) -> None:
        if self.unavailable:
            raise DiagFolderUnavailableError("폴더를 쓸 수 없다")

    def scan(self) -> list[DiagBundleEntry]:
        if self.scan_error is not None:
            raise self.scan_error
        ordered = sorted(self.files, key=lambda name: name.text, reverse=True)
        return [DiagBundleEntry(name, len(self.files[name])) for name in ordered]

    def write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None = None,
    ) -> DiagBundleWritten:
        raise NotImplementedError

    def read(self, name: DiagBundleName) -> bytes:
        self.reads.append(name)
        if self.read_error is not None:
            raise self.read_error
        if name in self.vanish_on_read:
            self.files.pop(name, None)
        if name not in self.files:
            raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다")
        return self.files[name]

    def delete(self, name: DiagBundleName) -> None:
        if self.delete_error is not None:
            raise self.delete_error
        if name not in self.files:
            raise DiagBundleNotFoundError("그 이름의 진단 묶음이 없다")
        del self.files[name]

    def remove_stale_partials(self) -> tuple[str, ...]:
        raise NotImplementedError


# ---------------------------------------------------------------- 폴더 확인


async def test_폴더를_쓸_수_없으면_503_diagnostic_folder_unavailable이다() -> None:
    folder = FakeFolder()
    folder.unavailable = True

    with pytest.raises(RequestError) as caught:
        await ensure_folder_writable(folder)

    assert caught.value.code is ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE


async def test_폴더를_쓸_수_있으면_조용히_지난다() -> None:
    await ensure_folder_writable(FakeFolder())


# ---------------------------------------------------------------- 목록


async def test_묶음이_없으면_items가_비고_latest는_None이다() -> None:
    listing = await list_diag_bundles(FakeFolder())

    assert listing.items == ()
    assert listing.latest is None


async def test_목록은_최근_것부터_이름과_크기를_내고_가장_최근_묶음을_연다() -> None:
    older = _content()
    newest = _content(DATABASE_OK)
    folder = FakeFolder({_name(1): older, _name(3, DiagBundleVia.COMMAND): newest, _name(2): older})

    listing = await list_diag_bundles(folder)

    assert [(entry.name.text, entry.size) for entry in listing.items] == [
        (_name(3, DiagBundleVia.COMMAND).text, len(newest)),
        (_name(2).text, len(older)),
        (_name(1).text, len(older)),
    ]
    assert listing.latest is not None
    assert listing.latest.entry.name == _name(3, DiagBundleVia.COMMAND)
    assert listing.latest.checks == (READ_OK,)
    assert folder.reads == [_name(3, DiagBundleVia.COMMAND)], "가장 최근 묶음 하나만 연다"


async def test_가장_최근_묶음을_읽지_못하면_checks만_None이고_목록은_그대로다() -> None:
    folder = FakeFolder({_name(1): _content(DATABASE_OK), _name(2): "{ 깨진 json".encode()})

    listing = await list_diag_bundles(folder)

    assert [entry.name for entry in listing.items] == [_name(2), _name(1)]
    assert listing.latest is not None
    assert listing.latest.entry.name == _name(2)
    assert listing.latest.checks is None


async def test_가장_최근_묶음을_열려는_사이에_사라지면_목록에서_빼고_그다음_묶음을_연다() -> None:
    folder = FakeFolder({_name(1): _content(DATABASE_OK), _name(2): _content()})
    folder.vanish_on_read.add(_name(2))

    listing = await list_diag_bundles(folder)

    kept = [entry.name.text for entry in listing.items]
    assert kept == [_name(1).text], f"사라진 묶음이 목록에 남았다: {kept}"
    assert listing.latest is not None
    assert listing.latest.entry.name == _name(1)
    assert listing.latest.checks == (READ_OK,)
    assert folder.reads == [_name(2), _name(1)]


async def test_열려는_묶음이_모두_사라지면_목록이_비고_latest는_None이다() -> None:
    folder = FakeFolder({_name(1): _content(), _name(2): _content()})
    folder.vanish_on_read.update({_name(1), _name(2)})

    listing = await list_diag_bundles(folder)

    assert listing.items == ()
    assert listing.latest is None


async def test_가장_최근_묶음을_여는_일이_폴더_오류로_실패하면_checks가_None이다() -> None:
    folder = FakeFolder({_name(1): _content(DATABASE_OK)})
    folder.read_error = DiagFolderError("진단 묶음을 읽지 못했다")

    listing = await list_diag_bundles(folder)

    assert [entry.name for entry in listing.items] == [_name(1)]
    assert listing.latest is not None
    assert listing.latest.checks is None


async def test_폴더를_훑지_못하면_503_diagnostic_folder_unavailable이다() -> None:
    folder = FakeFolder()
    folder.scan_error = DiagFolderError("진단 묶음 폴더를 훑지 못했다")

    with pytest.raises(RequestError) as caught:
        await list_diag_bundles(folder)

    assert caught.value.code is ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE


# ---------------------------------------------------------------- 내려받기와 삭제


async def test_내려받기는_파일의_바이트를_그대로_낸다() -> None:
    content = _content(DATABASE_OK)

    assert await read_diag_bundle(FakeFolder({_name(1): content}), _name(1)) == content


async def test_없는_묶음을_내려받으면_404_diagnostic_bundle_not_found다() -> None:
    with pytest.raises(RequestError) as caught:
        await read_diag_bundle(FakeFolder(), _name(1))

    assert caught.value.code is ErrorCode.DIAGNOSTIC_BUNDLE_NOT_FOUND


async def test_읽다가_폴더_오류가_나면_503_diagnostic_folder_unavailable이다() -> None:
    folder = FakeFolder({_name(1): _content()})
    folder.read_error = DiagFolderError("진단 묶음을 읽지 못했다")

    with pytest.raises(RequestError) as caught:
        await read_diag_bundle(folder, _name(1))

    assert caught.value.code is ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE


async def test_삭제하면_그_묶음만_사라진다() -> None:
    folder = FakeFolder({_name(1): _content(), _name(2): _content()})

    await delete_diag_bundle(folder, _name(1))

    assert list(folder.files) == [_name(2)]


async def test_없는_묶음을_삭제하면_404_diagnostic_bundle_not_found다() -> None:
    with pytest.raises(RequestError) as caught:
        await delete_diag_bundle(FakeFolder(), _name(1))

    assert caught.value.code is ErrorCode.DIAGNOSTIC_BUNDLE_NOT_FOUND


async def test_지우다가_폴더_오류가_나면_503_diagnostic_folder_unavailable이다() -> None:
    folder = FakeFolder({_name(1): _content()})
    folder.delete_error = DiagFolderError("진단 묶음을 지우지 못했다")

    with pytest.raises(RequestError) as caught:
        await delete_diag_bundle(folder, _name(1))

    assert caught.value.code is ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE


# ---------------------------------------------------------------- 생성 잠금


async def test_잠금을_쥔_동안_들어온_생성은_409_diagnostic_bundle_in_progress다() -> None:
    gate = CreationGate()

    with gate.hold(), pytest.raises(RequestError) as caught, gate.hold():
        pass

    assert caught.value.code is ErrorCode.DIAGNOSTIC_BUNDLE_IN_PROGRESS


async def test_잠금은_끝나면_풀려_다음_생성이_들어온다() -> None:
    gate = CreationGate()
    with gate.hold():
        pass

    with gate.hold():
        pass


async def test_잠금_안에서_예외가_나도_풀린다() -> None:
    gate = CreationGate()

    with pytest.raises(RuntimeError), gate.hold():
        raise RuntimeError("처리하다 실패")

    with gate.hold():
        pass


async def test_잠금을_쥔_처리가_끊겨_취소돼도_풀린다() -> None:
    gate = CreationGate()
    entered = asyncio.Event()

    async def long_work() -> None:
        with gate.hold():
            entered.set()
            await asyncio.sleep(3600)

    task = asyncio.create_task(long_work())
    await entered.wait()
    with pytest.raises(RequestError), gate.hold():
        pass
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    with gate.hold():
        pass
