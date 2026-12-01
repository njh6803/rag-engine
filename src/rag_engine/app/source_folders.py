"""서버 폴더 목록의 유스케이스(admin 명세 "폴더 목록", 스토리 45, 46). 원천 만들기 창이 서버 폴더를
한 단계씩 눌러 내려가며 고를 수 있게, 폴더 하나 아래의 하위 폴더를 내고 폴더마다 다른 원천이 쓰는지
함께 낸다.

**쓰는지는 데이터베이스에 저장한 폴더의 경로와 글자로 견준다.** 디스크에서 다른 원천의 폴더를
확인하지 않으므로, 다른 원천의 공유 폴더가 끊겨 있어도 목록이 늦어지지 않는다. 토막 단위로
견주고 한글은 NFC로 맞춘다. 견주는 대상은 원천 만들기의 겹침 판정과 같이 지우지 않은 서버 경로
원천뿐이고, `for_source`에 적은 원천은 뺀다. 이 판정은 만들기를 누른 뒤의 판정(실제 폴더로도
견준다)과 드물게 어긋날 수 있고, 어긋난 폴더는 만들기가 409로 거절한다.

오류 글에는 경로를 싣지 않는다(원칙 V).
"""

import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from rag_engine.domain.connectors import (
    SERVER_PATH_CONNECTOR,
    ConnectorError,
    ConnectorFailureReason,
    ConnectorUnavailableError,
    FolderListing,
)
from rag_engine.domain.entities import JsonValue, Source, SourceKind
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.ports import UnitOfWork

type _Segments = tuple[str, ...]


class FolderLister(Protocol):
    """폴더 목록이 레지스트리에서 쓰는 메서드 하나(`ConnectorRegistry.list_folders`)."""

    async def list_folders(self, name: str, folder: str) -> FolderListing: ...


@dataclass(frozen=True, slots=True)
class FolderEntry:
    """폴더 하나. `path`는 부모 폴더 기준의 상대 경로이고 다시 이 목록의 `path`로 낼 수 있다.
    `used_by`는 그 폴더나 그 위의 폴더를 원천 폴더로 쓰는 원천의 이름이고, `contains_used`는 그
    폴더 아래 어딘가를 다른 원천이 쓰는지다. `selectable`은 둘 다 아닐 때 참이다."""

    name: str
    path: str
    selectable: bool
    used_by: str | None
    contains_used: bool


@dataclass(frozen=True, slots=True)
class FolderPage:
    """폴더 목록. `path`는 목록을 낸 폴더의 저장 경로(부모 폴더 자신은 빈 글자)다."""

    path: str
    folders: tuple[FolderEntry, ...]
    truncated: bool


def nfc_segments(folder: str) -> _Segments:
    """저장 경로를 `/`로 토막 내고 토막마다 NFC로 맞춘다(빈 글자는 빈 토막 하나다)."""
    return tuple(unicodedata.normalize("NFC", part) for part in folder.split("/"))


def _is_prefix(shorter: _Segments, longer: _Segments) -> bool:
    return longer[: len(shorter)] == shorter


def text_overlaps(first: str, second: str) -> bool:
    """저장해 둔 두 경로가 토막 단위로 같거나 한쪽이 다른 쪽의 앞머리인지. 원천 만들기의 겹침
    판정(실제 폴더로 가르지 못할 때)과 폴더 목록의 `used_by`가 같은 토막 나누기를 쓴다."""
    a, b = nfc_segments(first), nfc_segments(second)
    return _is_prefix(a, b) or _is_prefix(b, a)


def live_server_path_config(source: Source) -> Mapping[str, JsonValue] | None:
    """지우지 않은 서버 경로 원천의 저장 설정. 그 밖의 원천은 `None`이다. 원천 만들기의 겹침
    판정과 폴더 목록이 같은 원천을 견주도록 이 술어 하나를 함께 쓴다."""
    if (
        source.kind is not SourceKind.PULL
        or source.deleted_at is not None
        or source.connector != SERVER_PATH_CONNECTOR
    ):
        return None
    return source.config


def folder_of(config: Mapping[str, JsonValue] | None) -> str | None:
    """저장 설정의 폴더 글자. 글자가 아니면 `None`이다."""
    folder = None if config is None else config.get("folder")
    return folder if isinstance(folder, str) else None


class SourceFolders:
    def __init__(self, unit_of_work: UnitOfWork, registry: FolderLister) -> None:
        self._unit_of_work = unit_of_work
        self._registry = registry

    async def list(self, path: str, *, for_source: str | None) -> FolderPage:
        """`path`(부모 폴더 기준의 상대 경로. 빈 글자면 부모 폴더 자신) 아래의 하위 폴더를 낸다.
        모양이 틀린 경로는 422(`path` 칸), 가는 길의 토막이 없거나 폴더가 아니거나 링크면 404
        `folder_not_found`, 읽지 못하거나 한도까지 돌아오지 않으면 503 `source_unreadable`이다."""
        listing = await self._list(path)
        used = await self._used_folders(for_source)
        parent = nfc_segments(listing.folder) if listing.folder else ()
        folders = tuple(_entry(name, listing.folder, parent, used) for name in listing.names)
        return FolderPage(listing.folder, folders, listing.truncated)

    async def _list(self, path: str) -> FolderListing:
        reason = ConnectorFailureReason.UNREADABLE
        try:
            return await self._registry.list_folders(SERVER_PATH_CONNECTOR, path)
        except ConnectorUnavailableError:
            pass
        except ConnectorError as error:
            reason = error.reason
        # 예외 글에 경로가 실리지 않게 `except` 밖에서 올린다.
        if reason is ConnectorFailureReason.INVALID_CONFIG:
            raise InvalidInput(("path",), "invalid_path", "폴더 경로의 모양이 올바르지 않다")
        if reason in (ConnectorFailureReason.NOT_FOUND, ConnectorFailureReason.REJECTED):
            raise RequestError(ErrorCode.FOLDER_NOT_FOUND, "그 폴더를 찾을 수 없다")
        raise RequestError(ErrorCode.SOURCE_UNREADABLE, "서버 폴더를 읽을 수 없다")

    async def _used_folders(self, for_source: str | None) -> Sequence[tuple[str, _Segments]]:
        """다른 원천이 쓰는 폴더. (원천의 이름, 토막)이고 이름순이다."""
        async with self._unit_of_work.begin() as transaction:
            sources = await transaction.catalog.list_sources()
        found = [
            (source.name, nfc_segments(folder))
            for source in sources
            if (folder := folder_of(live_server_path_config(source))) is not None
            and source.name != for_source
        ]
        return sorted(found)


def _entry(
    name: str, parent_path: str, parent: _Segments, used: Sequence[tuple[str, _Segments]]
) -> FolderEntry:
    own = (*parent, unicodedata.normalize("NFC", name))
    used_by = next((source for source, folder in used if _is_prefix(folder, own)), None)
    contains_used = any(len(folder) > len(own) and _is_prefix(own, folder) for _, folder in used)
    return FolderEntry(
        name=name,
        path=f"{parent_path}/{name}" if parent_path else name,
        selectable=used_by is None and not contains_used,
        used_by=used_by,
        contains_used=contains_used,
    )
