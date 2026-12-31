"""재색인이 새 조각이 검색 사본에 모두 들어간 뒤에 새 색인으로 바뀌는지 본다(qdrant-search 14, 명세
"버전 전환과 물러난 버전 정리", 장면 "버전 전환", "검사를 빠뜨림", "문서 하나의 잘못된 값", "모두
실패").

실제 테스트 PostgreSQL과 Qdrant 위에서 돈다. 1분마다의 검사가 결과를 가리지 않게, 표시를 지우거나
거절을 적는 자리를 보는 시험은 검사 없이 반영 반복을 돌린다.
"""

from datetime import timedelta
from uuid import UUID

import sqlalchemy as sa
from tests.support.copy_world import CopyWorld
from tests.support.interleaving import rejecting_embedder_for
from tests.support.reindex import (
    building_version,
    current_version,
    set_chunk_tokens,
    start,
    version_of,
    versions_of,
)
from tests.support.search_copy_marks import clear_marks, marked

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.app.admin_knowledge_bases import BuildProgress, get_knowledge_base_detail
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.delete_document import delete_document
from rag_engine.domain.entities import IndexVersion, IndexVersionStatus, ReindexOutcome
from rag_engine.domain.errors import CopyFailureReason, ErrorCode

VACATION = "연차휴가는 입사 일 년 뒤부터 발생한다."
CONDOLENCE = "경조사 휴가는 닷새다."


async def _reindex(
    world: CopyWorld, *documents: tuple[str, str]
) -> tuple[list[UUID], IndexVersion]:
    """문서를 넣고 사본을 다 채운 뒤 재색인을 시작한다. 새 버전의 사본 줄은 아직 없다."""
    ids = [await world.index(key, text) for key, text in documents]
    await world.drain()
    await set_chunk_tokens(world.pipeline)
    await start(world.pipeline)
    return ids, await building_version(world.pipeline)


async def _one_reindex(world: CopyWorld) -> tuple[UUID, IndexVersion]:
    ids, building = await _reindex(world, ("규정.docx", VACATION))
    return ids[0], building


async def _two_reindex(world: CopyWorld) -> tuple[UUID, UUID, IndexVersion]:
    ids, building = await _reindex(world, ("규정.docx", VACATION), ("휴가.docx", CONDOLENCE))
    return ids[0], ids[1], building


async def _cycle(world: CopyWorld, comparison: Comparison) -> None:
    report = await run_copy_cycle(world.deps, comparison=comparison, stopping=lambda: False)
    assert not report.errors, report.errors


async def _assert_current(world: CopyWorld, version: IndexVersion, after: str) -> None:
    current = await current_version(world.pipeline)
    assert current.id == version.id, f"{after} 뒤에도 새 버전이 현재 버전이 아니다"


async def _assert_building(world: CopyWorld, version: IndexVersion, after: str) -> None:
    building = await version_of(world.pipeline, IndexVersionStatus.BUILDING)
    assert building is not None and building.id == version.id, f"{after} 뒤에 이미 바뀌었다"


async def _assert_no_building(world: CopyWorld, after: str) -> None:
    building = await version_of(world.pipeline, IndexVersionStatus.BUILDING)
    assert building is None, f"{after} 뒤에도 만드는 중인 버전이 남았다"


async def _progress(world: CopyWorld) -> BuildProgress:
    detail = await get_knowledge_base_detail(
        world.pipeline.unit_of_work, compute_index_elements, world.pipeline.knowledge_base.id
    )
    building = detail.report.building
    assert building is not None
    return building


async def test_새_조각을_다_만들어도_사본에_반영하기_전에는_바뀌지_않고_반영하면_바뀐다(
    copy_world: CopyWorld,
) -> None:
    _, building = await _one_reindex(copy_world)
    old = await current_version(copy_world.pipeline)

    await copy_world.work_without_copy()

    await _assert_building(copy_world, building, "색인만 마친")
    await _assert_current(copy_world, old, "색인만 마친")

    await copy_world.cycle_until_idle()

    await _assert_current(copy_world, building, "반영 반복")
    assert await copy_world.stored(building) == await copy_world.expected(building)


async def test_색인_작업이_새_사본에_넣고_표시를_지우면_그_자리에서_바뀐다(
    copy_world: CopyWorld,
) -> None:
    _, building = await _one_reindex(copy_world)
    # 반복 한 번이 새 버전의 빈 컬렉션을 만든다.
    await _cycle(copy_world, Comparison.NOT_DUE)
    await _assert_building(copy_world, building, "빈 사본을 만든")

    await copy_world.work()

    await _assert_current(copy_world, building, "색인 작업")


async def test_조각이_없는_새_버전은_사본을_다_채웠다고_적을_때_바뀐다(
    copy_world: CopyWorld,
) -> None:
    building = await copy_world.pipeline.add_building_version()

    await _cycle(copy_world, Comparison.NOT_DUE)

    await _assert_current(copy_world, building, "컬렉션을 만든")


async def test_마지막_남은_문서가_값이_잘못돼_거절되면_그때_바뀐다(copy_world: CopyWorld) -> None:
    _, rejected, building = await _two_reindex(copy_world)
    await copy_world.work_without_copy()
    copy_world.faulty.fail_document(rejected, CopyFailureReason.REJECTED)
    await copy_world.cycle_until_idle()
    assert await marked(copy_world.pipeline.engine) == {(rejected, building.id)}
    await _assert_building(copy_world, building, "그 밖의 거절")

    copy_world.faulty.recover()
    copy_world.faulty.fail_document(rejected, CopyFailureReason.INVALID)
    copy_world.pipeline.clock[0] += timedelta(minutes=2)
    await copy_world.cycle_until_idle()

    await _assert_current(copy_world, building, "값이 잘못됨을 적은")
    assert await marked(copy_world.pipeline.engine) == {(rejected, building.id)}


async def test_그_밖의_거절이_남으면_바뀌지_않고_풀리면_바뀐다(copy_world: CopyWorld) -> None:
    _, rejected, building = await _two_reindex(copy_world)
    await copy_world.work_without_copy()
    copy_world.faulty.fail_document(rejected, CopyFailureReason.REJECTED)

    await copy_world.drain()

    await _assert_building(copy_world, building, "그 밖의 거절")

    copy_world.faulty.recover()
    copy_world.pipeline.clock[0] += timedelta(minutes=2)
    await copy_world.cycle_until_idle()

    await _assert_current(copy_world, building, "거절이 풀린")


async def test_모든_문서의_값이_거절되면_바뀌지_않는다(copy_world: CopyWorld) -> None:
    first, second, building = await _two_reindex(copy_world)
    await copy_world.work_without_copy()
    copy_world.faulty.fail_document(first, CopyFailureReason.INVALID)
    copy_world.faulty.fail_document(second, CopyFailureReason.INVALID)

    await copy_world.drain()
    await copy_world.drain()

    await _assert_building(copy_world, building, "모든 문서가 거절된")


async def test_조각이_하나도_없는_버전은_표시가_남아도_사본을_기다리지_않고_바뀐다(
    copy_world: CopyWorld,
) -> None:
    document_id, building = await _one_reindex(copy_world)
    await copy_world.work_without_copy()
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)

    await delete_document(
        copy_world.pipeline.unit_of_work,
        "규정.docx",
        source_name=None,
        now=copy_world.pipeline.clock[0],
    )

    assert (document_id, building.id) in await marked(copy_world.pipeline.engine)
    await _assert_current(copy_world, building, "조각을 모두 지운")


async def test_Qdrant가_멈춘_채로_모두_실패한_재색인은_바로_물러나_다시_시작할_수_있다(
    copy_world: CopyWorld,
) -> None:
    _, building = await _one_reindex(copy_world)
    old = await current_version(copy_world.pipeline)
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    rejecting = rejecting_embedder_for(
        copy_world.pipeline.pool, [building.id], ErrorCode.EMBEDDING_REJECTED
    )

    await copy_world.work_with(copy_world.pipeline.deps(embedder_for=rejecting))

    await _assert_no_building(copy_world, "모두 실패한")
    await _assert_current(copy_world, old, "모두 실패한")
    retired = next(v for v in await versions_of(copy_world.pipeline) if v.id == building.id)
    assert retired.reindex_result is not None
    assert retired.reindex_result.outcome is ReindexOutcome.KEPT
    await start(copy_world.pipeline)


async def test_표시도_대기도_없는데_만드는_중인_버전은_1분마다의_검사가_바꾼다(
    copy_world: CopyWorld,
) -> None:
    _, building = await _one_reindex(copy_world)
    await _cycle(copy_world, Comparison.NOT_DUE)
    await copy_world.work_without_copy()
    await clear_marks(copy_world.pipeline.engine)

    await _cycle(copy_world, Comparison.NOT_DUE)

    await _assert_building(copy_world, building, "1분 전의 반복")

    await _cycle(copy_world, Comparison.DUE)

    await _assert_current(copy_world, building, "1분마다의 검사")


async def test_표시가_없는데_채우는_중인_사본은_1분마다의_검사가_다_채운_것으로_적는다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE search_copies SET filled_at = NULL"))

    await _cycle(copy_world, Comparison.NOT_DUE)

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is None

    await _cycle(copy_world, Comparison.DUE)

    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is not None, f"다 채운 때가 비었다 (형식 {state.format_version})"


async def test_재색인의_진행은_사본까지_반영한_문서만_끝난_것으로_센다(
    copy_world: CopyWorld,
) -> None:
    _, held_back, building = await _two_reindex(copy_world)
    await copy_world.work_without_copy()

    before = await _progress(copy_world)

    assert (before.pending, before.indexed, before.failed) == (2, 0, 0), (
        f"반영 전의 진행: 대기 {before.pending}, 성공 {before.indexed}"
    )
    copy_world.faulty.fail_document(held_back, CopyFailureReason.REJECTED)
    await copy_world.cycle_until_idle()

    after = await _progress(copy_world)

    assert after.version.id == building.id
    assert (after.pending, after.indexed, after.failed) == (1, 1, 0)
