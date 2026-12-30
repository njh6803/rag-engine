"""표시 없이 어긋난 검색 사본을 찾아 표시를 남기고, 주인 없는 컬렉션을 지운다(qdrant-search 명세
"표시 없이 어긋난 것을 찾아 고치기", "사본 채우기"). 작업자가 뜰 때와 하루 한 번 정리 작업이 부른다.

전원이 나가 Qdrant가 마지막에 쓴 것을 잃으면 표시 없이 어긋난다. 다 채운 사본마다 조각이 양쪽에
있는지와 그룹과 갱신일을 견주고, 어긋난 문서에만 표시를 남긴다. 고치는 것은 반영 반복
(`reflect_marks.py`)이다. 벡터와 낱말은 견주지 않는다.

**견주는 동안 문서를 잠그지 않는다.** 조각 표와 사본을 조각 UUID 차례로 나란히 읽고, 읽는 사이에
바뀐 문서에는 까닭 없는 표시가 남을 수 있다. 반영할 때까지 '수집 중'으로 보일 뿐이고 반영이 한 번 더
넣고 지운다. 조각 표는
쪽마다 작업 단위를 따로 써서, Qdrant를 기다리는 동안 데이터베이스 연결을 쥐지 않는다.
"""

from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from itertools import batched
from typing import Final
from uuid import UUID

from rag_engine.app.copy_report import SHARED_REASONS, CopyFailed
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import SearchCopy, Transaction, UnitOfWork
from rag_engine.domain.search_copy import (
    SEARCH_COPY_FORMAT_VERSION,
    CopyChunkValues,
    CopyTarget,
)

# 조각 표를 한 번에 읽는 조각의 수.
PAGE_SIZE: Final = 1000
# 작업 단위 하나에서 표시를 남기는 문서의 수.
_MARKS_PER_TRANSACTION: Final = 500

type Hold = Callable[[Transaction], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class CopyCompared:
    """견준 버전 하나. `chunks`는 어느 한쪽에라도 있는 조각의 수이고 `documents`는 어긋났는데 표시가
    없던 문서의 수다. 이미 표시가 있는 문서는 번호만 새로 매기고 세지 않는다. 반영을 기다리는 문서를
    표시를 빠뜨린 것으로 세지 않으려는 것이다. 견주는 사이에 물러난 버전에는 표시가 남지 않는다."""

    index_version_id: UUID
    chunks: int
    documents: int


@dataclass(frozen=True, slots=True)
class CopyCheck:
    """한 일의 보고. 로그는 부른 쪽이 남긴다."""

    compared: tuple[CopyCompared, ...] = ()
    orphans_removed: int = 0
    failures: tuple[CopyFailed, ...] = ()

    def __add__(self, other: "CopyCheck") -> "CopyCheck":
        return CopyCheck(
            compared=self.compared + other.compared,
            orphans_removed=self.orphans_removed + other.orphans_removed,
            failures=self.failures + other.failures,
        )

    @property
    def reached(self) -> bool:
        """검색 저장소가 답했다. 거짓이면 견주지 못한 것이 있다."""
        return not any(failure.reason in SHARED_REASONS for failure in self.failures)


async def check_copies(
    unit_of_work: UnitOfWork,
    search_copy: SearchCopy,
    *,
    stopping: Callable[[], bool],
    hold: Hold | None = None,
    page_size: int = PAGE_SIZE,
) -> CopyCheck:
    """주인 없는 컬렉션을 지우고 다 채운 사본을 견준다. 검색 저장소에 닿지 못하면 남은 일을 두고
    돌아온다. `hold`를 주면 표시를 남기는 작업 단위의 끝에 부른다(작업의 담당 기록을 보는
    자리다)."""
    check = await _remove_orphans(unit_of_work, search_copy, stopping=stopping)
    if not check.reached:
        return check
    async with unit_of_work.begin() as transaction:
        targets = await transaction.index.list_copy_targets()
    for target in targets:
        if stopping() or not check.reached:
            break
        check += await _compare(
            unit_of_work, search_copy, target, stopping=stopping, hold=hold, page_size=page_size
        )
    return check


async def _remove_orphans(
    unit_of_work: UnitOfWork, search_copy: SearchCopy, *, stopping: Callable[[], bool]
) -> CopyCheck:
    """어느 사본의 줄에도 없는 이 설치의 컬렉션을 지운다. 목록을 먼저 읽고 줄을 그다음에 읽는다.
    컬렉션은 줄을 커밋한 뒤에 만들므로, 이 차례라야 막 만든 것을 지우지 않는다."""
    try:
        existing = await search_copy.list_collections()
    except SearchCopyError as error:
        return CopyCheck(failures=(CopyFailed(error.reason),))
    async with unit_of_work.begin() as transaction:
        known = await transaction.index.list_copy_ids()
    removed = 0
    failures: list[CopyFailed] = []
    for copy_id in sorted(existing - known):
        if stopping():
            break
        try:
            await search_copy.delete_collection(copy_id)
        except SearchCopyError as error:
            failures.append(CopyFailed(error.reason))
            if error.reason in SHARED_REASONS:
                break
        else:
            removed += 1
    return CopyCheck(orphans_removed=removed, failures=tuple(failures))


async def _compare(
    unit_of_work: UnitOfWork,
    search_copy: SearchCopy,
    target: CopyTarget,
    *,
    stopping: Callable[[], bool],
    hold: Hold | None,
    page_size: int,
) -> CopyCheck:
    """다 채운 사본 하나를 견준다. 채우는 중인 사본은 채우기가 끝까지 넣으므로 견주지 않는다."""
    copy_id = target.copy_id
    if (
        copy_id is None
        or target.filled_at is None
        or target.collection_created_at is None
        or target.format_version != SEARCH_COPY_FORMAT_VERSION
    ):
        return CopyCheck()
    version_id = target.index_version_id
    stored = _stored_values(unit_of_work, version_id, page_size)
    try:
        differing = await _differences(stored, search_copy.chunk_values(copy_id), stopping)
    except SearchCopyError as error:
        # 컬렉션이 없어졌으면 목록을 견주는 반영 반복이 채우기를 새로 시작한다.
        if error.reason is CopyFailureReason.MISSING:
            return CopyCheck()
        return CopyCheck(failures=(CopyFailed(error.reason, version_id),))
    finally:
        await stored.aclose()
    if differing is None:
        return CopyCheck()
    chunks, documents = differing
    newly_marked = 0
    for batch in batched(sorted(documents), _MARKS_PER_TRANSACTION):
        async with unit_of_work.begin() as transaction:
            newly_marked += await transaction.index.leave_drift_marks(version_id, batch)
            if hold is not None:
                await hold(transaction)
    return CopyCheck(compared=(CopyCompared(version_id, chunks, newly_marked),))


async def _stored_values(
    unit_of_work: UnitOfWork, index_version_id: UUID, page_size: int
) -> AsyncGenerator[CopyChunkValues]:
    """조각 표의 값을 조각 UUID 차례로 읽는다."""
    after: UUID | None = None
    while True:
        async with unit_of_work.begin() as transaction:
            page = await transaction.index.list_chunk_values(index_version_id, after, page_size)
        for values in page:
            yield values
        if len(page) < page_size:
            return
        after = page[-1].chunk_id


async def _differences(
    stored: AsyncIterator[CopyChunkValues],
    copied: AsyncIterator[CopyChunkValues],
    stopping: Callable[[], bool],
) -> tuple[int, set[UUID]] | None:
    """조각 UUID 차례인 두 흐름을 나란히 읽어, 본 조각의 수와 어긋난 조각의 문서를 낸다. 멈추라는
    신호가 오면 `None`이다."""
    chunks = 0
    documents: set[UUID] = set()
    ours = await anext(stored, None)
    theirs = await anext(copied, None)
    while ours is not None or theirs is not None:
        if stopping():
            return None
        chunks += 1
        if theirs is None or (ours is not None and ours.chunk_id < theirs.chunk_id):
            assert ours is not None
            documents.add(ours.document_id)
            ours = await anext(stored, None)
        elif ours is None or theirs.chunk_id < ours.chunk_id:
            documents.add(theirs.document_id)
            theirs = await anext(copied, None)
        else:
            if ours != theirs:
                documents.update((ours.document_id, theirs.document_id))
            ours = await anext(stored, None)
            theirs = await anext(copied, None)
    return chunks, documents
