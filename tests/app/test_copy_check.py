"""표시 없이 어긋난 사본을 견줘 찾고, 주인 없는 컬렉션을 지우는지 본다(qdrant-search 12, 명세
"표시 없이 어긋난 것을 찾아 고치기", "사본 채우기", "Testing Decisions"의 장면 "견주기", "주인 없는
컬렉션").

실제 테스트 PostgreSQL과 Qdrant 위에서 `check_copies`를 부른다. 사본은 어댑터로 직접 어긋나게
만든다.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS
from tests.support.search_copy import FaultySearchCopy, Operation
from tests.support.search_copy_marks import all_marks, marked

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app.check_copies import CopyCheck, CopyCompared, check_copies
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyFailed
from rag_engine.domain.entities import Chunk, JobStatus
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import SearchCopy
from rag_engine.domain.search_copy import CopyChunk, CopyChunkValues
from rag_engine.worker.processing import run_once

PROCESSING_LOGGER = "rag_engine.worker.processing"


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[dict[str, object]]:
    formatter = JsonLinesFormatter()
    lines: list[dict[str, object]] = [
        json.loads(formatter.format(record))
        for record in caplog.records
        if record.name == PROCESSING_LOGGER
    ]
    return [line for line in lines if line["event"] == event]


async def _check(
    copy_world: CopyWorld, *, search_copy: SearchCopy | None = None, page_size: int = 1000
) -> CopyCheck:
    return await check_copies(
        copy_world.pipeline.unit_of_work,
        search_copy or copy_world.faulty,
        stopping=lambda: False,
        page_size=page_size,
    )


async def _chunks(copy_world: CopyWorld, document_id: UUID) -> list[CopyChunk]:
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        return await transaction.index.list_copy_chunks(document_id, copy_world.pipeline.version.id)


async def _copy_id(copy_world: CopyWorld) -> UUID:
    state = await copy_world.state()
    assert state is not None
    return state.copy_id


async def _fill_random_ids(copy_world: CopyWorld, document_id: UUID, count: int) -> None:
    """문서의 조각을 무작위 UUID의 조각 `count`개로 갈아 끼운다. `new_id`는 만든 차례로 커지므로,
    양쪽의 읽는 차례가 UUID 차례인지 보려면 무작위 UUID가 있어야 한다."""
    version = copy_world.pipeline.version.id
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
        (first, *_) = await transaction.index.list_chunks(document_id, version)
        assert document is not None
        await transaction.index.replace_chunks(
            document_id,
            version,
            [
                Chunk(
                    id=uuid4(),
                    document_id=document_id,
                    index_version_id=version,
                    ordinal=ordinal,
                    text=first.text,
                    token_count=first.token_count,
                    location=first.location,
                    embedding=first.embedding,
                    keyword_text=first.text,
                    source_content_hash=first.source_content_hash,
                    group_id=document.group_id,
                    updated_at=document.updated_at,
                    effective_date=document.effective_date,
                    access_groups=document.access_groups,
                )
                for ordinal in range(count)
            ],
        )


async def test_빠진_조각과_남는_조각과_다른_그룹과_갱신일의_문서에만_표시를_남긴다(
    copy_world: CopyWorld,
) -> None:
    missing = await copy_world.index("빠짐.docx")
    extra = await copy_world.index("남음.docx", "남는 조각이 생기는 문서다.")
    regrouped = await copy_world.index("그룹.docx", "그룹이 달라지는 문서다.")
    redated = await copy_world.index("갱신일.docx", "갱신일이 달라지는 문서다.")
    await copy_world.index("그대로.docx", "그대로인 문서다.")
    await copy_world.fill_chunks(missing, 3)
    await copy_world.drain()
    copy_id = await _copy_id(copy_world)
    qdrant = copy_world.qdrant
    (dropped, *kept) = await _chunks(copy_world, missing)
    await qdrant.delete_other_chunks(copy_id, missing, [chunk.chunk_id for chunk in kept])
    (copied,) = await _chunks(copy_world, extra)
    await qdrant.upsert_chunks(copy_id, [replace(copied, chunk_id=new_id())])
    (grouped,) = await _chunks(copy_world, regrouped)
    await qdrant.upsert_chunks(copy_id, [replace(grouped, group_id=new_id())])
    (dated,) = await _chunks(copy_world, redated)
    later = dated.updated_at + timedelta(microseconds=1)
    await qdrant.upsert_chunks(copy_id, [replace(dated, updated_at=later)])
    assert await marked(copy_world.pipeline.engine) == set()

    check = await _check(copy_world)

    version = copy_world.pipeline.version.id
    marks = await all_marks(copy_world.pipeline.engine)
    assert {(mark.document_id, mark.index_version_id) for mark in marks} == {
        (document, version) for document in (missing, extra, regrouped, redated)
    }
    # 반영할 때까지 '수집 중'으로 보이게 조각이 바뀌어 남은 표시라고 적는다.
    assert {(mark.left_by_chunk_change, mark.left_by_filling) for mark in marks} == {(True, False)}
    assert check.compared == (CopyCompared(version, chunks=8, documents=4),)
    assert check.failures == ()
    assert dropped.chunk_id not in await copy_world.stored()

    await copy_world.drain()

    assert await copy_world.stored() == await copy_world.expected()
    assert await marked(copy_world.pipeline.engine) == set()


async def test_여러_쪽에_걸쳐_읽어도_같은_사본에는_표시를_남기지_않는다(
    copy_world: CopyWorld, qdrant_url: str, qdrant_api_key: str
) -> None:
    for number in range(3):
        document = await copy_world.index(f"{number}.docx", f"{number}번 규정이다.")
        await _fill_random_ids(copy_world, document, 9)
    await copy_world.drain()
    database_name = copy_world.pipeline.engine.url.database
    assert database_name is not None
    paged = QdrantSearchCopy(qdrant_url, qdrant_api_key, database_name, scroll_page_size=4)
    try:
        check = await _check(copy_world, search_copy=paged, page_size=5)
    finally:
        await paged.aclose()

    assert check.compared == (CopyCompared(copy_world.pipeline.version.id, chunks=27, documents=0),)
    assert await marked(copy_world.pipeline.engine) == set()


class _ChangingCopy(FaultySearchCopy):
    """조각의 값을 하나 읽은 뒤에 `change`를 한 번 돌리는 사본."""

    def __init__(self, inner: SearchCopy, change: Callable[[], Awaitable[None]]) -> None:
        super().__init__(inner)
        self._change: Callable[[], Awaitable[None]] | None = change

    async def chunk_values(self, copy_id: UUID) -> AsyncIterator[CopyChunkValues]:
        async for values in super().chunk_values(copy_id):
            yield values
            change, self._change = self._change, None
            if change is not None:
                await change()


async def test_견주는_도중에_문서가_바뀌어도_끝나고_반영하면_같아진다(
    copy_world: CopyWorld, qdrant_url: str, qdrant_api_key: str
) -> None:
    grown = await copy_world.index("늘어남.docx")
    await copy_world.index("지움.docx", "지워지는 문서다.")
    await copy_world.fill_chunks(grown, 6)
    await copy_world.drain()

    async def change() -> None:
        await copy_world.fill_chunks(grown, 11)
        await copy_world.pipeline.delete("지움.docx")
        await copy_world.index("새로.docx", "견주는 도중에 올린 문서다.")

    database_name = copy_world.pipeline.engine.url.database
    assert database_name is not None
    paged = QdrantSearchCopy(qdrant_url, qdrant_api_key, database_name, scroll_page_size=2)
    try:
        async with asyncio.timeout(60):
            check = await _check(copy_world, search_copy=_ChangingCopy(paged, change), page_size=2)
    finally:
        await paged.aclose()
    assert check.failures == ()

    await copy_world.drain()

    assert await copy_world.stored() == await copy_world.expected()
    assert await marked(copy_world.pipeline.engine) == set()


async def test_다_채우지_못한_사본은_견주지_않는다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.UPSERT_CHUNKS)
    await copy_world.drain()
    copy_world.faulty.recover()
    before = await all_marks(copy_world.pipeline.engine)

    check = await _check(copy_world)

    assert check.compared == ()
    assert Operation.CHUNK_VALUES not in copy_world.faulty.attempts
    assert await all_marks(copy_world.pipeline.engine) == before


async def test_컬렉션이_없어진_사본은_견주기에서_넘어간다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.qdrant.delete_collection(await _copy_id(copy_world))

    check = await _check(copy_world)

    # 채우기를 새로 시작하는 것은 목록을 견주는 반영 반복의 일이다.
    assert (check.compared, check.failures) == ((), ())
    assert await marked(copy_world.pipeline.engine) == set()


async def test_읽는_도중에_닿지_못하면_표시를_남기지_않고_까닭을_알린다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.CHUNK_VALUES)

    check = await _check(copy_world)

    assert check.failures == (
        CopyFailed(CopyFailureReason.UNREACHABLE, copy_world.pipeline.version.id),
    )
    assert not check.reached
    assert await marked(copy_world.pipeline.engine) == set()


async def test_목록을_읽지_못하면_지우지도_견주지도_않는다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    copy_world.faulty.fail(CopyFailureReason.BAD_KEY, Operation.LIST_COLLECTIONS)

    check = await _check(copy_world)

    assert check.failures == (CopyFailed(CopyFailureReason.BAD_KEY),)
    assert not check.reached
    assert Operation.CHUNK_VALUES not in copy_world.faulty.attempts


async def test_제_앞머리의_주인_없는_컬렉션은_지우고_앞머리가_다른_것은_둔다(
    copy_world: CopyWorld, make_search_copy: Callable[..., QdrantSearchCopy]
) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.qdrant.create_collection(new_id(), 16)
    other = make_search_copy()
    foreign = new_id()
    await other.create_collection(foreign, 16)

    check = await _check(copy_world)

    assert check.orphans_removed == 1
    assert await copy_world.qdrant.list_collections() == {await _copy_id(copy_world)}
    assert await other.list_collections() == {foreign}


async def test_견주는_사이에_막_만든_컬렉션은_두고_간다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    old = await _copy_id(copy_world)
    await copy_world.forget_fill()
    hold = copy_world.faulty.hold(Operation.LIST_COLLECTIONS)
    checking = asyncio.create_task(_check(copy_world))
    await hold.entered.wait()
    # 목록을 읽기 전에 다른 작업자가 새 사본을 시작하고 컬렉션을 만든다.
    report = await run_copy_cycle(
        copy_world.deps, comparison=Comparison.NOT_DUE, stopping=lambda: False
    )
    assert report.created == (copy_world.pipeline.version.id,)
    hold.release.set()

    check = await checking

    new = await _copy_id(copy_world)
    assert new != old
    assert check.orphans_removed == 1
    assert await copy_world.qdrant.list_collections() == {new}


async def _run_cleanup_job(copy_world: CopyWorld) -> None:
    """정리 작업을 넣고 작업자를 한 번 돌린다."""
    now = copy_world.pipeline.clock[0]
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        queued = await transaction.jobs.enqueue_cleanup(now + timedelta(days=1), new_id(), now)
    assert queued is not None
    deps = copy_world.pipeline.deps(search_copy=copy_world.faulty)
    while await run_once(deps, worker_id="worker-check", lease_seconds=LEASE_SECONDS) > 0:
        pass


async def _cleanup_status(copy_world: CopyWorld) -> str:
    async with copy_world.pipeline.engine.connect() as connection:
        status = await connection.scalar(sa.text("SELECT status FROM jobs WHERE kind = 'cleanup'"))
    return str(status)


async def test_정리_작업이_어긋난_문서를_찾고_주인_없는_컬렉션을_지운다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.qdrant.delete_other_chunks(await _copy_id(copy_world), document, ())
    await copy_world.qdrant.create_collection(new_id(), 16)

    await _run_cleanup_job(copy_world)

    assert await marked(copy_world.pipeline.engine) == {(document, copy_world.pipeline.version.id)}
    assert await copy_world.qdrant.list_collections() == {await _copy_id(copy_world)}
    assert await _cleanup_status(copy_world) == JobStatus.SUCCEEDED.value


async def test_정리_작업은_닿지_못하면_까닭을_남기고_성공으로_끝난다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)

    with caplog.at_level(logging.INFO, logger=PROCESSING_LOGGER):
        await _run_cleanup_job(copy_world)

    assert [line["reason"] for line in _events(caplog, "copy_failed")] == ["unreachable"]

    assert await _cleanup_status(copy_world) == JobStatus.SUCCEEDED.value
    assert await marked(copy_world.pipeline.engine) == set()


async def test_멈추라는_신호가_오면_표시를_남기지_않고_돌아온다(copy_world: CopyWorld) -> None:
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.qdrant.delete_other_chunks(await _copy_id(copy_world), document, ())

    check = await check_copies(
        copy_world.pipeline.unit_of_work, copy_world.faulty, stopping=lambda: True
    )

    assert check.compared == ()
    assert await marked(copy_world.pipeline.engine) == set()


async def test_견주는_중에_멈추라는_신호가_오면_표시를_남기지_않고_돌아온다(
    copy_world: CopyWorld,
) -> None:
    damaged = await copy_world.index("먼저.docx")
    await copy_world.index("둘째.docx", "둘째 문서다.")
    await copy_world.index("셋째.docx", "셋째 문서다.")
    await copy_world.drain()
    await copy_world.qdrant.delete_other_chunks(await _copy_id(copy_world), damaged, ())
    stopped = asyncio.Event()

    async def stop() -> None:
        stopped.set()

    check = await check_copies(
        copy_world.pipeline.unit_of_work,
        _ChangingCopy(copy_world.qdrant, stop),
        stopping=stopped.is_set,
    )

    assert stopped.is_set()
    assert check.compared == ()
    assert await marked(copy_world.pipeline.engine) == set()


async def test_이미_표시가_있는_문서는_표시한_문서의_수에_세지_않는다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.qdrant.delete_other_chunks(await _copy_id(copy_world), document, ())

    first = await _check(copy_world)
    second = await _check(copy_world)

    assert [compared.documents for compared in first.compared] == [1]
    assert [compared.documents for compared in second.compared] == [0]
    version_id = copy_world.pipeline.version.id
    assert await marked(copy_world.pipeline.engine) == {(document, version_id)}


async def test_멈추라는_신호가_오면_주인_없는_컬렉션을_지우지_않는다(copy_world: CopyWorld) -> None:
    orphan = new_id()
    await copy_world.qdrant.create_collection(orphan, 16)

    check = await check_copies(
        copy_world.pipeline.unit_of_work, copy_world.faulty, stopping=lambda: True
    )

    assert check.orphans_removed == 0
    assert orphan in await copy_world.qdrant.list_collections()


async def test_정리_작업은_견준_조각의_수와_표시한_문서의_수를_로그에_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.qdrant.delete_other_chunks(await _copy_id(copy_world), document, ())

    with caplog.at_level(logging.INFO, logger=PROCESSING_LOGGER):
        await _run_cleanup_job(copy_world)

    (compared,) = _events(caplog, "copy_compared")
    assert (compared["index_version_id"], compared["chunks"], compared["documents"]) == (
        str(copy_world.pipeline.version.id),
        1,
        1,
    )


async def test_조각이_없는_문서도_올려_둔_조각이_남아_있으면_표시를_남긴다(
    copy_world: CopyWorld,
) -> None:
    """표에서 조각이 모두 빠진 문서의 조각이 사본에 남은 때다."""
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("DELETE FROM chunks WHERE document_id = :document"), {"document": document}
        )

    check = await _check(copy_world)

    assert [compared.documents for compared in check.compared] == [1]
    await copy_world.drain()
    assert await copy_world.stored() == {}


async def test_새_문서를_넣어_다시_견줘도_어긋남이_없다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    await copy_world.pipeline.ingest(docx_bytes("휴가", "경조사 휴가는 닷새다."), "휴가.docx")
    await copy_world.work()
    await copy_world.drain()

    check = await _check(copy_world)

    assert [compared.documents for compared in check.compared] == [0]
