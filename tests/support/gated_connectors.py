"""동기화 취소 시험이 쓰는 멈출 수 있는 가짜 커넥터와 작업 단위 덮개(admin 티켓 07, 명세 "Testing
Decisions" ①).

가져오는 원천의 문서는 색인 작업도 원본을 커넥터로 다시 읽는다(`index_document._read_original`).
그래서 동기화가 닫힌 뒤에는 `open_all`로 문을 열어 두지 않으면 색인 작업이 같은 자리에서 멈춘다.

`GatedFolder`는 파일을 읽는 호출(`fetch`)마다 시험이 풀어 줄 때까지 멈춘다. 멈춘 순간 `arrived`에 그
키가 올라가므로 시험은 "작업자가 지금 이 파일에서 멈췄다"를 기다린 뒤 취소를 요청하고, 다시 풀어
준다. `AfterCommitUnitOfWork`는 작업 단위가 하나 끝날 때마다 시험이 건 걸이를 부른다. 걸이 안에서
멈추면 작업자는 그 작업 단위를 끝낸 자리에서 멈춘다. 삭제 반영처럼 커넥터를 부르지 않는 단계에
끼어들 때 쓴다.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field

from rag_engine.domain.connectors import (
    Connector,
    ConnectorError,
    ConnectorFailureReason,
    FetchedItem,
    FolderListing,
    FolderLocation,
    FolderTarget,
    ListedItem,
    SourceReader,
)
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.ports import Transaction, UnitOfWork


@dataclass(slots=True)
class GatedFolder:
    """폴더 안의 파일. `fetch`는 `allow`로 풀어 준 만큼만 돌아가고 나머지는 멈춘다. `open_all`을
    부르면 더는 멈추지 않는다."""

    files: dict[str, tuple[bytes, str]] = field(
        default_factory=lambda: dict[str, tuple[bytes, str]]()
    )
    # 파일 읽기가 멈춘 순간 그 키를 올린다.
    arrived: asyncio.Queue[str] = field(default_factory=lambda: asyncio.Queue[str]())
    fetches: list[str] = field(default_factory=lambda: list[str]())
    # 이 키의 읽기는 읽을 수 없는 파일로 실패한다.
    unreadable: set[str] = field(default_factory=lambda: set[str]())
    permits: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(0))
    is_open: bool = False

    def put(self, key: str, data: bytes, marker: str = "m1") -> None:
        self.files[key] = (data, marker)

    def allow(self, count: int = 1) -> None:
        for _ in range(count):
            self.permits.release()

    def open_all(self) -> None:
        self.is_open = True
        self.allow(len(self.files) + 1)

    async def wait_arrived(self, timeout: float = 30.0) -> str:
        return await asyncio.wait_for(self.arrived.get(), timeout)


class _GatedReader:
    def __init__(self, folder: GatedFolder) -> None:
        self._folder = folder

    async def list(self) -> AsyncIterator[ListedItem]:
        for key, (data, marker) in list(self._folder.files.items()):
            yield ListedItem(key=key, change_marker=marker, size_bytes=len(data))

    async def fetch(self, key: str) -> FetchedItem:
        folder = self._folder
        folder.fetches.append(key)
        if not folder.is_open:
            folder.arrived.put_nowait(key)
            await folder.permits.acquire()
        if key in folder.unreadable:
            raise ConnectorError(ConnectorFailureReason.UNREADABLE)
        return FetchedItem(data=folder.files[key][0], mime=None, updated_at=None, metadata={})


class GatedRegistry:
    """원천의 이름과 설정과 상관없이 같은 폴더를 연다."""

    def __init__(self, folder: GatedFolder) -> None:
        self.folder = folder

    def create(self, name: str, config: Mapping[str, JsonValue]) -> Connector:
        raise NotImplementedError

    async def locate_folder(self, name: str, config: Mapping[str, JsonValue]) -> FolderLocation:
        raise NotImplementedError

    async def list_folders(self, name: str, folder: str) -> FolderListing:
        raise NotImplementedError

    async def survey_folders(self, targets: Sequence[FolderTarget]) -> list[FolderLocation | None]:
        raise NotImplementedError

    def open_reader(
        self, name: str, config: Mapping[str, JsonValue], *, source: str, timeout_seconds: float
    ) -> SourceReader:
        return _GatedReader(self.folder)

    async def check_connection(
        self, name: str, config: Mapping[str, JsonValue], source: str
    ) -> None:
        raise NotImplementedError


type AfterCommit = Callable[[], Awaitable[None]]


class AfterCommitUnitOfWork:
    """실제 작업 단위에 맡기되, 작업 단위 하나가 커밋된 직후마다 `hook`을 부른다. `hook`이 없으면
    아무 일도 하지 않는다."""

    def __init__(self, inner: UnitOfWork) -> None:
        self._inner = inner
        self.hook: AfterCommit | None = None

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        async with self._inner.begin() as transaction:
            yield transaction
        if self.hook is not None:
            await self.hook()
