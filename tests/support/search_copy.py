"""검색 사본(Qdrant)을 쓰는 시험의 도우미(qdrant-search 티켓 08).

`FaultySearchCopy`는 진짜 Qdrant를 부르는 `SearchCopy`를 감싸, 정한 일에서 정한 까닭으로 실패하거나
요청을 보내기 직전에 멈춘다. Qdrant가 멈춤, 디스크에 자리가 없음, 요청 도중에 끼어드는 일처럼 진짜로
때를 맞추기 어려운 것을 만들 때 쓴다. 어댑터가 Qdrant의 답을 까닭으로 가르는 것은 어댑터
시험(`tests/adapters/test_qdrant_search_copy.py`)이 따로 본다.

`drop_own_collections`는 시험이 끝난 뒤 제 앞머리의 컬렉션을 지운다. 시험의 컬렉션은 데이터베이스
이름의 앞머리를 달고 있어 나란히 도는 다른 시험의 것은 지우지 않는다.
"""

import asyncio
from collections.abc import AsyncIterator, Collection, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import SearchCopy
from rag_engine.domain.search_copy import (
    CopyCandidates,
    CopyChunk,
    CopyChunkValues,
    CopyQuery,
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


class FaultySearchCopy:
    def __init__(self, inner: SearchCopy) -> None:
        self._inner = inner
        self._failures: dict[Operation, CopyFailureReason] = {}
        self._holds: dict[Operation, Hold] = {}

    def fail(self, reason: CopyFailureReason, *operations: Operation) -> None:
        """`operations`(안 적으면 여덟 모두)가 `recover`까지 그 까닭으로 실패한다."""
        for operation in operations or tuple(Operation):
            self._failures[operation] = reason

    def recover(self) -> None:
        self._failures.clear()

    def hold(self, operation: Operation) -> Hold:
        hold = Hold()
        self._holds[operation] = hold
        return hold

    async def _pass(self, operation: Operation) -> None:
        hold = self._holds.pop(operation, None)
        if hold is not None:
            hold.entered.set()
            await hold.release.wait()
        reason = self._failures.get(operation)
        if reason is not None:
            raise SearchCopyError(reason)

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
        await self._pass(Operation.UPSERT_CHUNKS)
        await self._inner.upsert_chunks(copy_id, chunks)

    async def delete_other_chunks(
        self, copy_id: UUID, document_id: UUID, keep: Collection[UUID]
    ) -> None:
        await self._pass(Operation.DELETE_OTHER_CHUNKS)
        await self._inner.delete_other_chunks(copy_id, document_id, keep)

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


async def drop_own_collections(copy: SearchCopy) -> None:
    for copy_id in await copy.list_collections():
        await copy.delete_collection(copy_id)
