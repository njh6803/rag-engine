"""작업자가 검색 사본을 스스로 채우는지 본다(qdrant-search 11, 명세 "사본 채우기").

실제 테스트 PostgreSQL과 Qdrant 위에서 반영 반복을 돌린다. 채우는 도중의 때는
`tests/support/search_copy.py`의 `FaultySearchCopy`가 만든다.
"""

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import httpx
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld, copied, copy_state
from tests.support.interleaving import FailingCommitUnitOfWork
from tests.support.search_copy import FaultySearchCopy, Operation
from tests.support.search_copy_marks import all_marks, marked

from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyReport
from rag_engine.app.fill_copies import find_lost_copies, start_fill
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION

EMBEDDINGS = "/v1/embeddings"


async def test_이미_있는_조각으로_사본을_채우고_임베딩_서버를_부르지_않는다(
    copy_world: CopyWorld,
) -> None:
    first = await copy_world.index("규정.docx")
    second = await copy_world.index("휴가.docx", "경조사 휴가는 닷새다.")
    embedded = copy_world.pipeline.stub.count(EMBEDDINGS)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.format_version == SEARCH_COPY_FORMAT_VERSION
    assert state.collection_created_at is not None
    assert state.filled_at is not None
    stored = await copy_world.stored()
    assert stored == await copy_world.expected()
    assert {values[0] for values in stored.values()} == {first, second}
    assert await all_marks(copy_world.pipeline.engine) == []
    assert copy_world.pipeline.stub.count(EMBEDDINGS) == embedded


async def test_조각이_없는_버전은_컬렉션을_만들자마자_다_채운_것이_된다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is not None
    assert await copy_world.stored() == {}


async def test_만드는_중인_버전의_빈_사본도_채운다(copy_world: CopyWorld) -> None:
    building = await copy_world.pipeline.add_building_version()

    await copy_world.drain()

    state = await copy_world.state(building)
    assert state is not None
    assert state.filled_at is not None


async def test_다_채우기_전에는_다_채운_때를_적지_않는다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.UPSERT_CHUNKS)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.collection_created_at is not None
    assert state.filled_at is None


async def test_형식_버전이_다르면_새_사본으로_다시_채우고_옛_컬렉션을_지운다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE search_copies SET format_version = 0"))

    await copy_world.drain()

    after = await copy_world.state()
    assert after is not None
    assert after.copy_id != before.copy_id
    assert after.format_version == SEARCH_COPY_FORMAT_VERSION
    assert after.filled_at is not None
    assert await copy_world.stored() == await copy_world.expected()
    assert await copy_world.qdrant.list_collections() == {after.copy_id}


async def test_넣기가_컬렉션이_없다고_끝나면_새_사본으로_다시_채운다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    await copy_world.qdrant.delete_collection(before.copy_id)
    await copy_world.index("휴가.docx", "경조사 휴가는 닷새다.")

    # 컬렉션의 목록을 견주지 않고도 넣기의 404만으로 안다.
    for _ in range(3):
        report = await run_copy_cycle(
            copy_world.deps, comparison=Comparison.NOT_DUE, stopping=lambda: False
        )
        assert not report.errors

    after = await copy_world.state()
    assert after is not None
    assert after.copy_id != before.copy_id
    assert after.filled_at is not None
    assert await copy_world.stored() == await copy_world.expected()


async def test_만든_컬렉션이_목록에_없으면_새_사본으로_다시_채운다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    await copy_world.qdrant.delete_collection(before.copy_id)

    await copy_world.drain()

    after = await copy_world.state()
    assert after is not None
    assert after.copy_id != before.copy_id
    assert await copy_world.stored() == await copy_world.expected()


async def test_컬렉션의_목록은_견줄_때만_읽는다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    await copy_world.qdrant.delete_collection(before.copy_id)

    await run_copy_cycle(copy_world.deps, comparison=Comparison.NOT_DUE, stopping=lambda: False)

    assert await copy_world.state() == before


async def test_채우는_동안_새로_올린_문서는_다_채웠는지를_셀_때_빠진다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    # 채우기를 시작만 하고 넣기는 실패시켜 채우는 도중을 만든다.
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.UPSERT_CHUNKS)
    await copy_world.drain()
    added = await copy_world.index("휴가.docx", "경조사 휴가는 닷새다.")
    copy_world.faulty.recover()
    copy_world.faulty.fail_document(added, CopyFailureReason.REJECTED)

    await copy_world.drain()

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is not None
    assert await marked(copy_world.pipeline.engine) == {(added, copy_world.pipeline.version.id)}


async def test_두_반영_반복이_함께_돌아도_채우기는_한_번만_시작된다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")

    await asyncio.gather(copy_world.drain(), copy_world.drain())

    state = await copy_world.state()
    assert state is not None
    assert await copy_world.qdrant.list_collections() == {state.copy_id}
    assert await copy_world.stored() == await copy_world.expected()


async def test_컬렉션만_만들고_찾기_색인_전에_죽어도_다음_차례가_같은_컬렉션을_마저_만든다(
    copy_world: CopyWorld, qdrant_url: str, qdrant_api_key: str
) -> None:
    await copy_world.index("규정.docx")
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.CREATE_COLLECTION)
    await copy_world.drain()
    started = await copy_world.state()
    assert started is not None
    assert started.collection_created_at is None
    # 앞선 시도가 컬렉션까지만 만들고 끊긴 모양을 Qdrant에 직접 만든다.
    name = f"{copy_world.qdrant.collection_prefix}{started.copy_id.hex}"
    async with httpx.AsyncClient(base_url=qdrant_url, headers={"api-key": qdrant_api_key}) as http:
        body = {
            "vectors": {"dense": {"size": 16, "distance": "Cosine"}},
            "sparse_vectors": {"words": {"modifier": "idf"}},
        }
        (await http.put(f"/collections/{name}", json=body)).raise_for_status()
        copy_world.faulty.recover()

        await copy_world.drain()

        described = await http.get(f"/collections/{name}")
    finished = await copy_world.state()
    assert finished is not None
    assert finished.copy_id == started.copy_id
    assert finished.filled_at is not None
    assert set(described.json()["result"]["payload_schema"]) == {"document", "group", "updated_at"}
    assert await copy_world.stored() == await copy_world.expected()


async def test_먼저_다_채운_지식베이스에는_다른_쪽이_덜_찼어도_때가_적힌다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    group = await pipeline.add_group("영업")
    _, other = await pipeline.add_knowledge_base("영업", group)
    held = await copy_world.index("규정.docx")
    sales = await copy_world.index("영업.docx", "영업 규정은 따로 둔다.", group=group.id)
    copy_world.faulty.fail_document(held, CopyFailureReason.REJECTED)

    await copy_world.drain()

    slow = await copy_world.state()
    fast = await copy_world.state(other)
    assert slow is not None
    assert fast is not None
    assert slow.filled_at is None
    assert fast.filled_at is not None
    assert {values[0] for values in (await copy_world.stored(other)).values()} == {sales}


async def test_옛_사본의_UUID로는_표시를_지우지_않는다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    hold = copy_world.faulty.hold(Operation.DELETE_OTHER_CHUNKS)
    draining = asyncio.create_task(copy_world.drain())
    await hold.entered.wait()
    # 옛 사본에 넣는 사이에 다른 작업자가 채우기를 다시 시작한 모양이다.
    old = await copy_world.state()
    assert old is not None
    new_copy_id = UUID(int=old.copy_id.int ^ 1)
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE search_copies SET copy_id = :copy, collection_created_at = NULL"),
            {"copy": new_copy_id},
        )
    hold.release.set()

    await draining

    state = await copy_state(copy_world.pipeline.engine, copy_world.pipeline.version.id)
    assert state is not None
    assert state.copy_id == new_copy_id
    assert state.filled_at is not None
    assert await copied(copy_world.qdrant, new_copy_id) == await copy_world.expected()


async def test_시계가_일_분을_지나기_전에는_거절된_문서를_다시_넣지_않는다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index("규정.docx")
    copy_world.faulty.fail_document(document, CopyFailureReason.REJECTED)
    await copy_world.drain()
    copy_world.faulty.recover()
    copy_world.pipeline.clock[0] += timedelta(seconds=59)

    await copy_world.drain()

    assert await marked(copy_world.pipeline.engine) != set()

    copy_world.pipeline.clock[0] += timedelta(seconds=2)
    await copy_world.drain()

    assert await marked(copy_world.pipeline.engine) == set()


async def _cycle(copy_world: CopyWorld) -> CopyReport:
    return await run_copy_cycle(
        copy_world.deps, comparison=Comparison.NOT_DUE, stopping=lambda: False
    )


async def test_컬렉션을_만든_사본에는_늦게_실패한_만들기가_까닭을_남기지_않는다(
    copy_world: CopyWorld,
) -> None:
    hold = copy_world.faulty.hold(Operation.CREATE_COLLECTION)
    late = asyncio.create_task(_cycle(copy_world))
    await hold.entered.wait()
    await _cycle(copy_world)
    copy_world.faulty.fail(CopyFailureReason.BAD_KEY, Operation.CREATE_COLLECTION)
    hold.release.set()

    await late

    state = await copy_world.state()
    assert state is not None
    assert state.collection_created_at is not None
    assert state.rejection_code is None


async def test_지우기가_컬렉션이_없다고_끝나도_새_사본으로_다시_채운다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    await copy_world.index("규정.docx")
    copy_world.faulty.fail(CopyFailureReason.MISSING, Operation.DELETE_OTHER_CHUNKS)
    await _cycle(copy_world)
    copy_world.faulty.recover()

    await copy_world.drain()

    after = await copy_world.state()
    assert after is not None
    assert after.copy_id != before.copy_id
    assert await copy_world.stored() == await copy_world.expected()


async def test_다른_작업자가_새_사본을_먼저_시작했으면_컬렉션이_없다는_답에_쉬지_않는다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    await copy_world.index("규정.docx")
    hold = copy_world.faulty.hold(Operation.UPSERT_CHUNKS)
    late = asyncio.create_task(_cycle(copy_world))
    await hold.entered.wait()
    await start_fill(copy_world.deps, copy_world.pipeline.version.id, replaces=before.copy_id)
    copy_world.faulty.fail(CopyFailureReason.MISSING, Operation.UPSERT_CHUNKS)
    hold.release.set()

    report = await late

    assert not report.resting


async def test_채우기를_시작한_뒤의_단계가_실패해도_시작은_보고한다(copy_world: CopyWorld) -> None:
    broken = _BrokenCreation(copy_world.faulty)

    report = await run_copy_cycle(
        replace(copy_world.deps, search_copy=broken),
        comparison=Comparison.NOT_DUE,
        stopping=lambda: False,
    )

    assert [fill.index_version_id for fill in report.started] == [copy_world.pipeline.version.id]
    assert [type(error) for error in report.errors] == [RuntimeError]


class _BrokenCreation(FaultySearchCopy):
    """컬렉션을 만들다 예기치 않은 예외를 내는 사본."""

    async def create_collection(self, copy_id: UUID, dimensions: int) -> None:
        raise RuntimeError("시험용 예외")


async def test_잃은_사본_하나를_다시_시작하지_못해도_앞서_시작한_것은_보고한다(
    copy_world: CopyWorld,
) -> None:
    group = await copy_world.pipeline.add_group("영업")
    await copy_world.pipeline.add_knowledge_base("영업", group)
    await copy_world.drain()
    for copy_id in await copy_world.qdrant.list_collections():
        await copy_world.qdrant.delete_collection(copy_id)
    # 첫 작업 단위는 사본의 줄을 읽고, 둘째와 셋째가 채우기를 하나씩 시작한다.
    failing = FailingCommitUnitOfWork(copy_world.pipeline.unit_of_work, fail_on=3)

    report = await find_lost_copies(replace(copy_world.deps, unit_of_work=failing))

    assert len(report.started) == 1
    assert len(report.errors) == 1
