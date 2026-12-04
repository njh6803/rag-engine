"""폴더 목록의 유스케이스(admin 09, 명세 "폴더 목록").

폴더마다 `used_by`, `contains_used`, `selectable`을 데이터베이스에 저장한 서버 경로 원천의 폴더와
글자로 견주어 낸다. 토막 단위로 견주고 한글은 NFC로 맞춘다. 견주는 대상은 원천 만들기의 겹침
판정과 같이 지우지 않은 서버 경로 원천뿐이다. 디스크는 가짜 레지스트리가 대신한다.
"""

import unicodedata
from collections.abc import Mapping

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.source_folders import FolderEntry, SourceFolders
from rag_engine.domain.connectors import (
    ConnectorError,
    ConnectorFailureReason,
    ConnectorUnavailableError,
    FolderListing,
)
from rag_engine.domain.entities import Group, JsonValue, Source, SourceKind
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.identifiers import new_id


class _Listings:
    """경로마다 정해 둔 목록을 돌려주는 레지스트리. 없는 경로는 `not_found`다."""

    def __init__(self, listings: Mapping[str, FolderListing | ConnectorFailureReason]) -> None:
        self._listings = listings

    async def list_folders(self, name: str, folder: str) -> FolderListing:
        found = self._listings.get(folder, ConnectorFailureReason.NOT_FOUND)
        if isinstance(found, ConnectorFailureReason):
            raise ConnectorError(found)
        return found


def _listing(folder: str, *names: str, truncated: bool = False) -> FolderListing:
    return FolderListing(folder=folder, names=names, truncated=truncated)


async def _add_source(
    engine: AsyncEngine,
    name: str,
    folder: str | None,
    *,
    kind: SourceKind = SourceKind.PULL,
    connector: str = "server_path",
    deleted: bool = False,
) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        group = await transaction.catalog.get_group("모임")
        if group is None:
            group = Group(new_id(), "모임", "")
            await transaction.catalog.add_group(group)
        config: Mapping[str, JsonValue] | None = None if folder is None else {"folder": folder}
        await transaction.catalog.create_source(
            Source(
                new_id(),
                name,
                kind,
                NOW,
                deleted_at=NOW if deleted else None,
                connector=connector if kind is SourceKind.PULL else None,
                config=config,
                group_id=group.id if kind is SourceKind.PULL else None,
            )
        )


async def _list(
    engine: AsyncEngine,
    listings: Mapping[str, FolderListing | ConnectorFailureReason],
    path: str = "",
    for_source: str | None = None,
) -> tuple[str, tuple[FolderEntry, ...], bool]:
    page = await SourceFolders(PostgresUnitOfWork(engine), _Listings(listings)).list(
        path, for_source=for_source
    )
    return page.path, page.folders, page.truncated


def _by_name(folders: tuple[FolderEntry, ...]) -> dict[str, FolderEntry]:
    return {entry.name: entry for entry in folders}


async def test_원천이_없으면_모든_폴더가_고를_수_있고_경로는_부모_기준의_상대_경로다(
    engine: AsyncEngine,
) -> None:
    path, folders, truncated = await _list(engine, {"": _listing("", "가", "나")})

    assert (path, truncated) == ("", False)
    assert [(entry.name, entry.path) for entry in folders] == [("가", "가"), ("나", "나")]
    assert all(
        entry.selectable and entry.used_by is None and not entry.contains_used for entry in folders
    )


async def test_안으로_내려간_목록의_폴더_경로는_그_폴더의_경로를_앞에_붙인다(
    engine: AsyncEngine,
) -> None:
    path, folders, _ = await _list(engine, {"가/나": _listing("가/나", "다")}, "가/나")

    assert path == "가/나"
    assert [entry.path for entry in folders] == ["가/나/다"]


async def test_원천이_쓰는_폴더는_그_원천의_이름과_함께_고를_수_없다(engine: AsyncEngine) -> None:
    await _add_source(engine, "nas-handbook", "규정")

    _, folders, _ = await _list(engine, {"": _listing("", "규정", "기타")})

    used, free = _by_name(folders)["규정"], _by_name(folders)["기타"]
    assert (used.used_by, used.selectable, used.contains_used) == ("nas-handbook", False, False)
    assert (free.used_by, free.selectable, free.contains_used) == (None, True, False)


async def test_쓰는_폴더_아래의_폴더도_그_원천이_쓰는_것으로_본다(engine: AsyncEngine) -> None:
    await _add_source(engine, "nas-handbook", "규정")

    _, folders, _ = await _list(engine, {"규정": _listing("규정", "부록")}, "규정")

    (entry,) = folders
    assert (entry.used_by, entry.selectable) == ("nas-handbook", False)


async def test_쓰는_폴더를_품은_폴더는_contains_used만_참이고_고를_수_없다(
    engine: AsyncEngine,
) -> None:
    await _add_source(engine, "deep", "공유/팀/문서")

    listings = {"": _listing("", "공유"), "공유": _listing("공유", "팀", "휴지통")}

    _, folders, _ = await _list(engine, listings)
    _, inner, _ = await _list(engine, listings, "공유")

    top = _by_name(folders)["공유"]
    assert (top.used_by, top.contains_used, top.selectable) == (None, True, False)
    team, trash = _by_name(inner)["팀"], _by_name(inner)["휴지통"]
    assert (team.used_by, team.contains_used, team.selectable) == (None, True, False)
    assert (trash.contains_used, trash.selectable) == (False, True)


async def test_이름만_앞머리가_같은_폴더는_겹치지_않는다(engine: AsyncEngine) -> None:
    await _add_source(engine, "wiki", "docs")

    _, folders, _ = await _list(engine, {"": _listing("", "docs", "docs2", "do")})

    found = _by_name(folders)
    assert found["docs"].used_by == "wiki"
    assert (found["docs2"].selectable, found["do"].selectable) == (True, True)


async def test_한글은_NFC로_맞춰_견준다(engine: AsyncEngine) -> None:
    composed = "한글폴더"
    decomposed = unicodedata.normalize("NFD", composed)
    await _add_source(engine, "wiki", decomposed)

    _, folders, _ = await _list(engine, {"": _listing("", composed)})

    assert [(entry.used_by, entry.selectable) for entry in folders] == [("wiki", False)]


async def test_지운_원천과_밀어_넣는_원천과_다른_커넥터의_원천은_쓰는_것으로_세지_않는다(
    engine: AsyncEngine,
) -> None:
    await _add_source(engine, "gone", "가", deleted=True)
    await _add_source(engine, "pushed", None, kind=SourceKind.PUSH)
    await _add_source(engine, "elsewhere", "나", connector="other")

    _, folders, _ = await _list(engine, {"": _listing("", "가", "나")})

    assert [entry.selectable for entry in folders] == [True, True]


async def test_for_source에_적은_원천은_견주는_대상에서_뺀다(engine: AsyncEngine) -> None:
    await _add_source(engine, "mine", "가")
    await _add_source(engine, "other", "나")

    _, folders, _ = await _list(engine, {"": _listing("", "가", "나")}, for_source="mine")

    found = _by_name(folders)
    assert (found["가"].selectable, found["가"].used_by) == (True, None)
    assert (found["나"].selectable, found["나"].used_by) == (False, "other")


async def test_없는_원천의_이름을_for_source로_적어도_아무것도_빼지_않는다(
    engine: AsyncEngine,
) -> None:
    await _add_source(engine, "other", "가")

    _, folders, _ = await _list(engine, {"": _listing("", "가")}, for_source="없는\0원천")

    assert [entry.used_by for entry in folders] == ["other"]


async def test_넘친_목록의_truncated를_그대로_낸다(engine: AsyncEngine) -> None:
    _, _, truncated = await _list(engine, {"": _listing("", "가", truncated=True)})

    assert truncated is True


async def test_디스크의_이름으로_바뀐_경로를_응답의_경로로_낸다(engine: AsyncEngine) -> None:
    decomposed = unicodedata.normalize("NFD", "한글")

    path, folders, _ = await _list(engine, {"한글": _listing(decomposed, "하위")}, "한글")

    assert path == decomposed
    assert [entry.path for entry in folders] == [f"{decomposed}/하위"]


@pytest.mark.parametrize(
    ("reason", "code"),
    [
        (ConnectorFailureReason.NOT_FOUND, ErrorCode.FOLDER_NOT_FOUND),
        (ConnectorFailureReason.REJECTED, ErrorCode.FOLDER_NOT_FOUND),
        (ConnectorFailureReason.UNREADABLE, ErrorCode.SOURCE_UNREADABLE),
    ],
)
async def test_폴더를_열지_못한_까닭을_오류_코드로_옮긴다(
    engine: AsyncEngine, reason: ConnectorFailureReason, code: ErrorCode
) -> None:
    with pytest.raises(RequestError) as raised:
        await _list(engine, {"가": reason}, "가")

    assert raised.value.code is code
    # 오류 글은 고정된 문장이고 폴더 경로가 섞이지 않는다.
    assert str(raised.value) in {"그 폴더를 찾을 수 없다", "서버 폴더를 읽을 수 없다"}


async def test_경로의_모양이_틀리면_path_칸의_422다(engine: AsyncEngine) -> None:
    with pytest.raises(InvalidInput) as raised:
        await _list(engine, {"../밖": ConnectorFailureReason.INVALID_CONFIG}, "../밖")

    assert raised.value.loc == ("path",)
    assert "밖" not in str(raised.value)


async def test_서버_경로_커넥터를_쓸_수_없으면_원천을_읽을_수_없다는_503이다(
    engine: AsyncEngine,
) -> None:
    class _Unavailable:
        async def list_folders(self, name: str, folder: str) -> FolderListing:
            raise ConnectorUnavailableError

    with pytest.raises(RequestError) as raised:
        await SourceFolders(PostgresUnitOfWork(engine), _Unavailable()).list("", for_source=None)

    assert raised.value.code is ErrorCode.SOURCE_UNREADABLE
