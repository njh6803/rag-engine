"""검색 사본(Qdrant)을 쓰는 시험의 도우미(qdrant-search 티켓 08).

`FaultySearchCopy`는 진짜 Qdrant를 부르는 `SearchCopy`를 감싸, 정한 일에서 정한 까닭으로 실패하거나
요청을 보내기 직전에 멈춘다. Qdrant가 멈춤, 디스크에 자리가 없음, 요청 도중에 끼어드는 일처럼 진짜로
때를 맞추기 어려운 것을 만들 때 쓴다. 어댑터가 Qdrant의 답을 까닭으로 가르는 것은 어댑터
시험(`tests/adapters/test_qdrant_search_copy.py`)이 따로 본다.

`fail_document`는 한 문서를 싣거나 지우는 요청만, `fail_copy`는 한 컬렉션에 싣거나 지우는 요청만
실패시킨다. 문서 하나의 값이 거절당하는 장면과 한 버전의 사본만 받지 못하는 장면이 쓴다. `before`와
`after`는 요청 하나의 앞뒤에서 시험의 코드를 돌린다(그사이 문서를 바꾸거나 작업을 끊는다).

`drop_own_collections`는 시험이 끝난 뒤 제 앞머리의 컬렉션을 지운다. 시험의 컬렉션은 데이터베이스
이름의 앞머리를 달고 있어 나란히 도는 다른 시험의 것은 지우지 않는다.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

import pytest

from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import SearchCopy
from rag_engine.domain.search_copy import (
    CopyCandidates,
    CopyChunk,
    CopyChunkValues,
    CopyQuery,
    CopyStoreProbe,
)


class Operation(StrEnum):
    """`SearchCopy`의 일 여덟. 값은 메서드 이름이다."""

    CREATE_COLLECTION = "create_collection"
    DELETE_COLLECTION = "delete_collection"
    LIST_COLLECTIONS = "list_collections"
    UPSERT_CHUNKS = "upsert_chunks"
    DELETE_OTHER_CHUNKS = "delete_other_chunks"
    SEARCH_CANDIDATES = "search_candidates"
    CHUNK_VALUES = "chunk_values"
    CHECK_ACCESS = "check_access"


@dataclass(slots=True)
class Hold:
    """한 일이 Qdrant에 요청을 보내기 직전에 멈춘다. `entered`는 그 일이 닿았다는 신호이고,
    `release`를 켜면 이어 간다. 멈추는 것은 한 번이다."""

    entered: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass(slots=True)
class _DocumentFailure:
    """한 문서의 요청 가운데 앞의 `after`번은 보내고 그 뒤를 실패시킨다."""

    reason: CopyFailureReason
    after: int
    seen: int = 0


class FaultySearchCopy:
    def __init__(self, inner: SearchCopy) -> None:
        self._inner = inner
        self._failures: dict[Operation, CopyFailureReason] = {}
        self._document_failures: dict[tuple[UUID, Operation], _DocumentFailure] = {}
        self._holds: dict[Operation, Hold] = {}
        self._copy_failures: dict[UUID, CopyFailureReason] = {}
        self._before: dict[Operation, Callable[[], Awaitable[None]]] = {}
        self._after: dict[Operation, Callable[[], Awaitable[None]]] = {}
        # 부른 일을 차례대로 적는다. 실패시킨 것도 든다.
        self.attempts: list[Operation] = []

    def fail(self, reason: CopyFailureReason, *operations: Operation) -> None:
        """`operations`(안 적으면 여덟 모두)가 `recover`까지 그 까닭으로 실패한다."""
        for operation in operations or tuple(Operation):
            self._failures[operation] = reason

    def fail_document(
        self,
        document_id: UUID,
        reason: CopyFailureReason,
        operation: Operation = Operation.UPSERT_CHUNKS,
        *,
        after: int = 0,
    ) -> None:
        """그 문서의 `operation` 요청 가운데 `after`번 뒤의 것을 `recover`까지 실패시킨다. 문서를
        아는 일은 넣기와 '남길 조각 말고 지우기'뿐이다."""
        self._document_failures[(document_id, operation)] = _DocumentFailure(reason, after)

    def fail_copy(self, copy_id: UUID, reason: CopyFailureReason) -> None:
        """그 컬렉션에 싣거나 지우는 요청을 `recover`까지 실패시킨다."""
        self._copy_failures[copy_id] = reason

    def recover(self) -> None:
        self._failures.clear()
        self._document_failures.clear()
        self._copy_failures.clear()

    def before(self, operation: Operation, run: Callable[[], Awaitable[None]]) -> None:
        """다음 `operation` 요청을 보내기 직전에 `run`을 한 번 돌린다. 예외를 올리면 요청을 보내지
        않는다."""
        self._before[operation] = run

    def after(self, operation: Operation, run: Callable[[], Awaitable[None]]) -> None:
        """다음에 성공하는 넣기나 지우기 요청의 바로 뒤에 `run`을 한 번 돌린다."""
        self._after[operation] = run

    def hold(self, operation: Operation) -> Hold:
        hold = Hold()
        self._holds[operation] = hold
        return hold

    async def _ran(
        self, hooks: dict[Operation, Callable[[], Awaitable[None]]], operation: Operation
    ) -> None:
        run = hooks.pop(operation, None)
        if run is not None:
            await run()

    async def _pass(
        self,
        operation: Operation,
        document_id: UUID | None = None,
        copy_id: UUID | None = None,
    ) -> None:
        self.attempts.append(operation)
        hold = self._holds.pop(operation, None)
        if hold is not None:
            hold.entered.set()
            await hold.release.wait()
        await self._ran(self._before, operation)
        reason = self._failures.get(operation)
        if reason is None and copy_id is not None:
            reason = self._copy_failures.get(copy_id)
        if reason is not None:
            raise SearchCopyError(reason)
        if document_id is None:
            return
        failure = self._document_failures.get((document_id, operation))
        if failure is None:
            return
        failure.seen += 1
        if failure.seen > failure.after:
            raise SearchCopyError(failure.reason)

    async def create_collection(self, copy_id: UUID, dimensions: int) -> None:
        await self._pass(Operation.CREATE_COLLECTION)
        await self._inner.create_collection(copy_id, dimensions)

    async def delete_collection(self, copy_id: UUID) -> None:
        await self._pass(Operation.DELETE_COLLECTION)
        await self._inner.delete_collection(copy_id)

    async def list_collections(self) -> frozenset[UUID]:
        await self._pass(Operation.LIST_COLLECTIONS)
        return await self._inner.list_collections()

    async def upsert_chunks(self, copy_id: UUID, chunks: Sequence[CopyChunk]) -> None:
        document_id = chunks[0].document_id if chunks else None
        await self._pass(Operation.UPSERT_CHUNKS, document_id, copy_id)
        await self._inner.upsert_chunks(copy_id, chunks)
        await self._ran(self._after, Operation.UPSERT_CHUNKS)

    async def delete_other_chunks(
        self, copy_id: UUID, document_id: UUID, keep: Collection[UUID]
    ) -> None:
        await self._pass(Operation.DELETE_OTHER_CHUNKS, document_id, copy_id)
        await self._inner.delete_other_chunks(copy_id, document_id, keep)
        await self._ran(self._after, Operation.DELETE_OTHER_CHUNKS)

    async def search_candidates(
        self, copy_id: UUID, query: CopyQuery, *, limit_seconds: float
    ) -> CopyCandidates:
        await self._pass(Operation.SEARCH_CANDIDATES)
        return await self._inner.search_candidates(copy_id, query, limit_seconds=limit_seconds)

    async def chunk_values(self, copy_id: UUID) -> AsyncIterator[CopyChunkValues]:
        await self._pass(Operation.CHUNK_VALUES)
        async for values in self._inner.chunk_values(copy_id):
            yield values

    async def check_access(self) -> None:
        await self._pass(Operation.CHECK_ACCESS)
        await self._inner.check_access()

    async def probe(self, *, limit_seconds: float) -> CopyStoreProbe:
        # 물어 보는 일에는 실패를 넣지 않는다. 부르는 곳이 진단 묶음뿐이다.
        return await self._inner.probe(limit_seconds=limit_seconds)


class UnreachedSearchCopy:
    """부르면 시험이 실패하는 사본. 사본의 줄이 없는 세계의 색인 작업은 Qdrant를 부르지 않는다.
    컬렉션의 목록만은 정리 작업이 주인 없는 컬렉션을 찾으며 늘 묻기에 빈 목록을 낸다."""

    async def create_collection(self, copy_id: UUID, dimensions: int) -> None:
        pytest.fail("사본을 부르지 않아야 한다")

    async def delete_collection(self, copy_id: UUID) -> None:
        pytest.fail("사본을 부르지 않아야 한다")

    async def list_collections(self) -> frozenset[UUID]:
        return frozenset()

    async def upsert_chunks(self, copy_id: UUID, chunks: Sequence[CopyChunk]) -> None:
        pytest.fail("사본을 부르지 않아야 한다")

    async def delete_other_chunks(
        self, copy_id: UUID, document_id: UUID, keep: Collection[UUID]
    ) -> None:
        pytest.fail("사본을 부르지 않아야 한다")

    async def search_candidates(
        self, copy_id: UUID, query: CopyQuery, *, limit_seconds: float
    ) -> CopyCandidates:
        pytest.fail("사본을 부르지 않아야 한다")

    def chunk_values(self, copy_id: UUID) -> AsyncIterator[CopyChunkValues]:
        pytest.fail("사본을 부르지 않아야 한다")

    async def check_access(self) -> None:
        pytest.fail("사본을 부르지 않아야 한다")

    async def probe(self, *, limit_seconds: float) -> CopyStoreProbe:
        pytest.fail("사본을 부르지 않아야 한다")


async def drop_own_collections(copy: SearchCopy) -> None:
    for copy_id in await copy.list_collections():
        await copy.delete_collection(copy_id)
