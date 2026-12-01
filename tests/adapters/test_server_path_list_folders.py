"""서버 경로 커넥터의 폴더 목록(admin 09, 명세 "폴더 목록").

부모 폴더 아래의 하위 폴더 한 단계를 이름순으로 낸다. 폴더만 내고 파일, 심볼릭 링크, 숨김 폴더는
내지 않는다. 가는 길은 원천 폴더를 여는 길(`locate_folder`)과 같아서 링크를 따르지 않고 토막마다
내려가고, 적은 글자로 못 찾으면 NFC로 맞춘 이름이 같은 폴더가 하나뿐일 때만 그 폴더로 본다.
"""

import unicodedata
from pathlib import Path

import pytest
from tests.support.server_path_faults import refuse_listing

from rag_engine.adapters.connectors.server_path import list_folders
from rag_engine.domain.connectors import MAX_LISTED_FOLDERS, ConnectorError, ConnectorFailureReason


@pytest.fixture
def parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "sources"
    path.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(path))
    return path


async def _reason_of(folder: str) -> ConnectorFailureReason:
    with pytest.raises(ConnectorError) as raised:
        await list_folders(folder)
    return raised.value.reason


async def test_빈_경로는_부모_폴더_아래의_하위_폴더를_이름순으로_낸다(parent: Path) -> None:
    for name in ("다", "가", "나"):
        (parent / name).mkdir()

    listing = await list_folders("")

    assert (listing.folder, listing.names, listing.truncated) == ("", ("가", "나", "다"), False)


async def test_파일과_숨김_폴더는_내지_않는다(parent: Path) -> None:
    (parent / "폴더").mkdir()
    (parent / ".숨김").mkdir()
    (parent / "문서.pdf").write_bytes(b"x")

    listing = await list_folders("")

    assert listing.names == ("폴더",)


async def test_심볼릭_링크인_폴더는_내지_않는다(parent: Path, tmp_path: Path) -> None:
    (tmp_path / "밖").mkdir()
    (parent / "링크").symlink_to(tmp_path / "밖", target_is_directory=True)
    (parent / "진짜").mkdir()

    assert (await list_folders("")).names == ("진짜",)


async def test_여러_단계의_경로는_그_폴더_아래를_내고_끝의_빗금은_걷는다(parent: Path) -> None:
    (parent / "가" / "나" / "다").mkdir(parents=True)
    (parent / "가" / "나" / "라").mkdir()
    (parent / "가" / "마").mkdir()

    listing = await list_folders("가/나/")

    assert (listing.folder, listing.names) == ("가/나", ("다", "라"))


async def test_하위_폴더가_없으면_빈_목록이다(parent: Path) -> None:
    (parent / "빈").mkdir()

    listing = await list_folders("빈")

    assert (listing.folder, listing.names, listing.truncated) == ("빈", (), False)


async def test_NFC로_맞춘_이름이_하나뿐이면_그_폴더로_보고_디스크의_이름을_낸다(
    parent: Path,
) -> None:
    composed = "한글폴더"
    decomposed = unicodedata.normalize("NFD", composed)
    assert decomposed != composed
    (parent / decomposed / "하위").mkdir(parents=True)

    listing = await list_folders(composed)

    assert (listing.folder, listing.names) == (decomposed, ("하위",))


async def test_이름순은_글자_순서다(parent: Path) -> None:
    for name in ("b", "Z", "a", "10", "2"):
        (parent / name).mkdir()

    assert (await list_folders("")).names == ("10", "2", "Z", "a", "b")


async def test_천_개까지는_모두_내고_넘으면_앞의_천_개와_함께_truncated다(parent: Path) -> None:
    for number in range(MAX_LISTED_FOLDERS):
        (parent / f"폴더{number:04d}").mkdir()

    exact = await list_folders("")
    (parent / "폴더9999").mkdir()
    over = await list_folders("")

    assert (len(exact.names), exact.truncated) == (MAX_LISTED_FOLDERS, False)
    assert (len(over.names), over.truncated) == (MAX_LISTED_FOLDERS, True)
    assert over.names == exact.names


async def test_없는_폴더는_not_found다(parent: Path) -> None:
    assert await _reason_of("없는폴더") is ConnectorFailureReason.NOT_FOUND


async def test_가는_길의_토막이_없어도_not_found다(parent: Path) -> None:
    (parent / "가").mkdir()

    assert await _reason_of("가/없는/다") is ConnectorFailureReason.NOT_FOUND


async def test_가는_길의_토막이_링크이면_rejected다(parent: Path, tmp_path: Path) -> None:
    (tmp_path / "밖" / "하위").mkdir(parents=True)
    (parent / "링크").symlink_to(tmp_path / "밖", target_is_directory=True)

    assert await _reason_of("링크/하위") is ConnectorFailureReason.REJECTED
    assert await _reason_of("링크") is ConnectorFailureReason.REJECTED


async def test_폴더가_아니라_파일이면_rejected다(parent: Path) -> None:
    (parent / "파일").write_bytes(b"x")

    assert await _reason_of("파일") is ConnectorFailureReason.REJECTED


@pytest.mark.parametrize("folder", ["../밖", "/절대", "가//나", "가\\나", "가/./나", "가\0나"])
async def test_경로의_모양이_틀리면_파일_시스템을_보기_전에_invalid_config다(
    parent: Path, folder: str
) -> None:
    assert await _reason_of(folder) is ConnectorFailureReason.INVALID_CONFIG


async def test_부모_폴더가_없으면_unreadable이다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_SOURCES_DIR", str(tmp_path / "없는부모"))

    assert await _reason_of("") is ConnectorFailureReason.UNREADABLE


async def test_폴더를_열거할_수_없으면_unreadable이다(
    parent: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (parent / "잠김").mkdir()
    refuse_listing(monkeypatch, "잠김")

    assert await _reason_of("잠김") is ConnectorFailureReason.UNREADABLE
