"""대시보드와 지식베이스 하나의 조회가 내는 검색 사본의 진행(qdrant-search 티켓 20, 명세 "화면:
대시보드", "화면: 지식베이스").

실제 테스트 PostgreSQL과 Qdrant 위에서 반영 반복을 돌려 채우기를 만든다. 채우다 만 때는
`FaultySearchCopy`가 한 문서의 넣기를 거절해 만든다. 시계는 `Pipeline.clock`이 정한다.
"""

from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import CopyWorld
from tests.support.search_copy import Operation

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.app.admin_dashboard import PreparingKnowledgeBase, read_dashboard
from rag_engine.app.admin_knowledge_bases import get_knowledge_base_detail
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.search_copy import CopyProgress, CopyReadiness, CopyTarget

# 현재 버전의 조각을 만드는 중인 버전에 그대로 옮겨 담는다.
_COPY_CHUNKS = sa.text(
    "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
    " location, embedding, keywords, source_content_hash, group_id, updated_at,"
    " effective_date, access_groups, old_settings)"
    " SELECT gen_random_uuid(), document_id, :building, ordinal, text, token_count,"
    " location, embedding, keywords, source_content_hash, group_id, updated_at,"
    " effective_date, access_groups, old_settings"
    " FROM chunks WHERE index_version_id = :current"
)


def _later(world: CopyWorld, hours: int) -> None:
    world.pipeline.clock[0] = NOW + timedelta(hours=hours)


async def _preparing(world: CopyWorld) -> tuple[PreparingKnowledgeBase, ...]:
    report = await read_dashboard(
        world.pipeline.unit_of_work,
        PostgresSearchTimingStore(world.pipeline.engine),
        world.pipeline.clock[0],
    )
    return report.preparing


async def _by_name(world: CopyWorld) -> dict[str, CopyProgress]:
    return {found.name: found.progress for found in await _preparing(world)}


async def _detail_copy(world: CopyWorld, knowledge_base_id: UUID) -> CopyProgress | None:
    detail = await get_knowledge_base_detail(
        world.pipeline.unit_of_work, compute_index_elements, knowledge_base_id
    )
    return detail.copy_progress


async def _two_documents(world: CopyWorld) -> tuple[UUID, UUID]:
    """조각이 셋인 문서와 둘인 문서를 넣고 색인까지 마친다. 사본은 아직 없다."""
    first = await world.index("규정.docx")
    await world.fill_chunks(first, 3)
    second = await world.index("휴가.docx", "경조사 휴가는 닷새다.")
    await world.fill_chunks(second, 2)
    return first, second


async def test_채우다_만_지식베이스는_채우는_중과_전체_조각_수와_채운_조각_수를_낸다(
    copy_world: CopyWorld,
) -> None:
    _, second = await _two_documents(copy_world)
    copy_world.faulty.fail_document(second, CopyFailureReason.REJECTED)

    await copy_world.drain()

    knowledge_base = copy_world.pipeline.knowledge_base
    filling = CopyProgress(CopyReadiness.FILLING, total_chunks=5, filled_chunks=3)
    assert await _preparing(copy_world) == (
        PreparingKnowledgeBase(knowledge_base.id, knowledge_base.name, filling),
    )
    assert await _detail_copy(copy_world, knowledge_base.id) == filling


async def test_사본을_아직_시작하지_않은_지식베이스는_기다리는_중이다(
    copy_world: CopyWorld,
) -> None:
    await _two_documents(copy_world)

    waiting = CopyProgress(CopyReadiness.WAITING, total_chunks=5, filled_chunks=0)
    assert await _by_name(copy_world) == {copy_world.pipeline.knowledge_base.name: waiting}
    assert await _detail_copy(copy_world, copy_world.pipeline.knowledge_base.id) == waiting


async def test_시작했어도_채운_조각이_없으면_기다리는_중이다(copy_world: CopyWorld) -> None:
    await _two_documents(copy_world)
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.UPSERT_CHUNKS)

    await copy_world.drain()

    assert await _by_name(copy_world) == {
        copy_world.pipeline.knowledge_base.name: CopyProgress(
            CopyReadiness.WAITING, total_chunks=5, filled_chunks=0
        )
    }


async def test_컬렉션을_만들지_못한_사본은_뒤에_올린_문서의_조각도_채운_것으로_세지_않는다(
    copy_world: CopyWorld,
) -> None:
    await _two_documents(copy_world)
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.CREATE_COLLECTION)
    await copy_world.drain()
    # 채우기를 시작한 뒤에 올린 문서라 채우기가 남긴 표시가 없다.
    third = await copy_world.index("출장.docx", "국내 출장은 하루 전에 알린다.")
    await copy_world.fill_chunks(third, 4)

    waiting = CopyProgress(CopyReadiness.WAITING, total_chunks=9, filled_chunks=0)
    assert await _by_name(copy_world) == {copy_world.pipeline.knowledge_base.name: waiting}
    assert await _detail_copy(copy_world, copy_world.pipeline.knowledge_base.id) == waiting
    # 진단 묶음의 '채운 조각 수'도 같은 규칙으로 센다.
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        report = await transaction.index.read_copy_report(copy_world.pipeline.version.id)
    assert report.filled_chunk_count == 0


async def test_형식_버전이_다른_사본은_다_채웠어도_기다리는_중이다(copy_world: CopyWorld) -> None:
    await _two_documents(copy_world)
    await copy_world.drain()
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE search_copies SET format_version = 0"))

    waiting = CopyProgress(CopyReadiness.WAITING, total_chunks=5, filled_chunks=0)
    assert await _by_name(copy_world) == {copy_world.pipeline.knowledge_base.name: waiting}
    assert await _detail_copy(copy_world, copy_world.pipeline.knowledge_base.id) == waiting


async def _filled_in_three_places(world: CopyWorld) -> list[int]:
    """채운 조각 수를 대시보드, 지식베이스 화면, 진단 묶음의 차례로 낸다."""
    knowledge_base = world.pipeline.knowledge_base
    async with world.pipeline.unit_of_work.begin() as transaction:
        report = await transaction.index.read_copy_report(world.pipeline.version.id)
    detail = await _detail_copy(world, knowledge_base.id)
    assert detail is not None
    return [
        (await _by_name(world))[knowledge_base.name].filled_chunks,
        detail.filled_chunks,
        report.filled_chunk_count,
    ]


async def test_채우는_동안_Qdrant에_닿지_않을_때_올린_문서는_반영해야_채운_것으로_센다(
    copy_world: CopyWorld,
) -> None:
    _, second = await _two_documents(copy_world)
    copy_world.faulty.fail_document(second, CopyFailureReason.REJECTED)
    await copy_world.drain()
    assert await _filled_in_three_places(copy_world) == [3, 3, 3]

    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    # 채우기를 시작한 뒤에 올린 문서라 채우기가 남긴 표시가 없다.
    third = await copy_world.index("출장.docx", "국내 출장은 하루 전에 알린다.")
    await copy_world.fill_chunks(third, 4)
    await copy_world.drain()

    assert await _filled_in_three_places(copy_world) == [3, 3, 3]
    assert (await _by_name(copy_world))[copy_world.pipeline.knowledge_base.name].total_chunks == 9

    # 둘째 문서는 그대로 거절당하게 두어 사본이 다 채워지지 않은 채로 남는다.
    copy_world.faulty.recover()
    copy_world.faulty.fail_document(second, CopyFailureReason.REJECTED)
    _later(copy_world, 1)
    await copy_world.drain()

    assert await _filled_in_three_places(copy_world) == [7, 7, 7]


async def test_채우는_중에_이미_채운_문서가_바뀌면_다시_반영하기_전까지_채운_수에서_빠진다(
    copy_world: CopyWorld,
) -> None:
    first, second = await _two_documents(copy_world)
    await copy_world.index("출장.docx", "국내 출장은 하루 전에 알린다.")
    copy_world.faulty.fail_document(second, CopyFailureReason.REJECTED)
    await copy_world.drain()
    assert await _filled_in_three_places(copy_world) == [4, 4, 4]

    # 조각을 다시 쓰는 다시 수집이다. 이미 넣은 첫 문서에 표시가 새로 남는다.
    await copy_world.fill_chunks(first, 3)

    assert await _filled_in_three_places(copy_world) == [1, 1, 1]
    await copy_world.drain()
    assert await _filled_in_three_places(copy_world) == [4, 4, 4]


async def test_모두_다_채웠으면_방금_채웠어도_목록이_비어_있다(copy_world: CopyWorld) -> None:
    await _two_documents(copy_world)

    await copy_world.drain()

    assert await _preparing(copy_world) == ()
    assert await _detail_copy(copy_world, copy_world.pipeline.knowledge_base.id) == CopyProgress(
        CopyReadiness.READY, total_chunks=5, filled_chunks=5
    )


async def test_조각이_없는_지식베이스는_사본이_없어도_보이지_않는다(copy_world: CopyWorld) -> None:
    empty, _ = await copy_world.pipeline.add_knowledge_base(
        "빈 것", await copy_world.pipeline.add_group("빈 그룹")
    )

    assert await _preparing(copy_world) == ()
    assert await _detail_copy(copy_world, empty.id) == CopyProgress(
        CopyReadiness.WAITING, total_chunks=0, filled_chunks=0
    )


async def test_지금_채우는_것이_시작한_뒤에_다_채운_지식베이스를_함께_보인다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    slow = await copy_world.index("규정.docx")
    sales_group = await pipeline.add_group("영업")
    old_group = await pipeline.add_group("옛")
    sales, sales_version = await pipeline.add_knowledge_base("영업 지원", sales_group)
    old, _ = await pipeline.add_knowledge_base("옛 것", old_group)
    await copy_world.index("영업.docx", group=sales_group.id)
    await copy_world.index("옛.docx", group=old_group.id)
    await copy_world.drain()

    # 규정의 사본을 다시 채우기 시작하고 그 문서는 거절당한다. 그 뒤에 영업 지원을 다시 채운다.
    _later(copy_world, 1)
    await copy_world.forget_fill()
    copy_world.faulty.fail_document(slow, CopyFailureReason.REJECTED)
    await copy_world.drain()
    _later(copy_world, 2)
    await copy_world.forget_fill(sales_version)
    await copy_world.drain()

    states = {name: progress.state for name, progress in (await _by_name(copy_world)).items()}
    assert states == {
        pipeline.knowledge_base.name: CopyReadiness.WAITING,
        sales.name: CopyReadiness.READY,
    }
    assert old.name not in states


async def test_형식_버전이_옛것인_줄의_시작_때로는_다_채운_지식베이스를_고르지_않는다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    sales_group = await pipeline.add_group("영업")
    sales, sales_version = await pipeline.add_knowledge_base("영업 지원", sales_group)
    await _two_documents(copy_world)
    await copy_world.index("영업.docx", group=sales_group.id)
    await copy_world.drain()
    _later(copy_world, 1)
    await copy_world.forget_fill(sales_version)
    await copy_world.drain()
    # 규정의 줄만 옛 형식이다. 아직 다시 채우기를 시작하지 않아 줄의 시작 때는 옛날 것이다.
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE search_copies SET format_version = 0 WHERE index_version_id = :version"
            ),
            {"version": pipeline.version.id},
        )

    states = {name: progress.state for name, progress in (await _by_name(copy_world)).items()}
    assert states == {pipeline.knowledge_base.name: CopyReadiness.WAITING}
    assert sales.name not in states


async def test_읽는_사이_현재_버전이_바뀌면_지식베이스_하나의_조회는_진행을_비운다(
    copy_world: CopyWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _two_documents(copy_world)

    # 현재 버전을 읽은 뒤에 버전이 전환되면 살아 있는 버전의 목록에서 그 버전이 빠진다.
    async def switched(index: PostgresVectorIndex) -> list[CopyTarget]:
        return []

    monkeypatch.setattr(PostgresVectorIndex, "list_copy_targets", switched)

    assert await _detail_copy(copy_world, copy_world.pipeline.knowledge_base.id) is None


async def test_만드는_중인_색인_버전의_사본은_넣지_않는다(copy_world: CopyWorld) -> None:
    await _two_documents(copy_world)
    await copy_world.drain()
    building = await copy_world.pipeline.add_building_version()
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(
            _COPY_CHUNKS,
            {"current": copy_world.pipeline.version.id, "building": building.id},
        )

    assert await _preparing(copy_world) == ()
