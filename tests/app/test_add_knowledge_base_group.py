"""지식베이스에 그룹을 넣는 유스케이스(group-kb 명세 "지식베이스에 그룹을 넣고 빼기", 티켓 08).

실제 테스트 PostgreSQL 위에서 돈다. 소속과 맞추기 작업, 이미 든 그룹을 다시 넣는 일, 오류, 넣은
그룹의 문서가 색인되어 새 지식베이스에 채워지는 일, 재색인 중에 넣은 그룹의 문서가 살아 있는 버전
둘에 채워지는 일, 재색인 시작과 그룹 넣기가 같은 지식베이스 행 잠금에서 차례로 도는 일, 그룹
삭제와 그룹 넣기가 그룹 행 잠금에서 차례로 도는 일을 본다.
"""

import asyncio
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import Pipeline
from tests.support.reindex import (
    MOMENT_SECONDS,
    building_version,
    current_version,
    index_all_queued,
    ingest_and_index,
    paused_reindex,
    set_chunk_tokens,
    start,
    state_status,
    wait_for_lock_waiter,
)

from rag_engine.app.add_knowledge_base_group import add_knowledge_base_group
from rag_engine.domain.entities import Group, IndexState, IndexStateStatus
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import process_job

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")
복지 = docx_bytes("제3조 복지", "복지 포인트는 매년 연초에 지급한다.")


async def _add(pipeline: Pipeline, knowledge_base_id: UUID, group: Group | UUID) -> None:
    group_id = group if isinstance(group, UUID) else group.id
    await add_knowledge_base_group(
        pipeline.unit_of_work,
        knowledge_base_id,
        group_id,
        request_id=new_id(),
        now=pipeline.clock[0],
    )


async def _work_until_idle(pipeline: Pipeline) -> None:
    """대기 중인 작업이 없을 때까지 하나씩 꺼내 처리한다."""
    while await _queued_count(pipeline):
        await process_job(pipeline.deps(), await pipeline.claim())


async def _queued_count(pipeline: Pipeline) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(sa.text("SELECT count(*) FROM jobs WHERE status='queued'"))
        return found.scalar_one()


async def _queued_reconcile_count(pipeline: Pipeline) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(
            sa.text(
                "SELECT count(*) FROM jobs"
                " WHERE kind = 'reconcile_knowledge_base' AND status = 'queued'"
            )
        )
        return found.scalar_one()


async def _member_ids(pipeline: Pipeline, knowledge_base_id: UUID) -> list[UUID]:
    async with pipeline.unit_of_work.begin() as transaction:
        groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base_id)
    return [group.id for group in groups]


async def _group_with_unindexed_document(
    pipeline: Pipeline, name: str, data: bytes
) -> tuple[Group, UUID]:
    """어느 지식베이스에도 들지 않은 그룹과 그 그룹의 문서를 만든다. 문서의 색인 작업은 소속이
    없어 아무 버전에도 쓰지 않고 끝난다."""
    group = await pipeline.add_group(name)
    ingested = await pipeline.ingest(data, f"{name}.docx", group=group.id)
    await process_job(pipeline.deps(), await pipeline.claim())
    return group, ingested.document_id


async def test_그룹을_넣으면_소속이_생기고_맞추기_작업이_대기한다(pipeline: Pipeline) -> None:
    other = await pipeline.add_group("영업")
    knowledge_base, _ = await pipeline.add_knowledge_base("새")

    await _add(pipeline, knowledge_base.id, other)

    members = await _member_ids(pipeline, knowledge_base.id)
    assert members == [other.id], f"소속이 생기지 않았다({len(members)}개)"
    queued = await _queued_reconcile_count(pipeline)
    assert queued == 1, f"맞추기 작업이 대기하지 않았다({queued}개)"


async def test_이미_든_그룹을_다시_넣어도_소속은_하나이고_대기_작업은_하나다(
    pipeline: Pipeline,
) -> None:
    other = await pipeline.add_group("영업")
    knowledge_base, _ = await pipeline.add_knowledge_base("새", other)

    await _add(pipeline, knowledge_base.id, other)
    await _add(pipeline, knowledge_base.id, other)

    assert await _member_ids(pipeline, knowledge_base.id) == [other.id]
    assert await _queued_reconcile_count(pipeline) == 1


async def test_없는_그룹은_group_not_found이고_맞추기_작업도_소속도_남지_않는다(
    pipeline: Pipeline,
) -> None:
    knowledge_base, _ = await pipeline.add_knowledge_base("새")

    with pytest.raises(RequestError) as caught:
        await _add(pipeline, knowledge_base.id, new_id())

    assert caught.value.code is ErrorCode.GROUP_NOT_FOUND
    assert await _member_ids(pipeline, knowledge_base.id) == []
    assert await _queued_reconcile_count(pipeline) == 0


async def test_없는_지식베이스는_knowledge_base_not_found이고_맞추기_작업이_남지_않는다(
    pipeline: Pipeline,
) -> None:
    other = await pipeline.add_group("영업")

    with pytest.raises(RequestError) as caught:
        await _add(pipeline, new_id(), other)

    assert caught.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND
    assert await _queued_reconcile_count(pipeline) == 0


async def test_넣은_그룹의_문서는_맞추기_뒤_새_지식베이스에_색인되고_다른_그룹의_조각은_그대로다(
    pipeline: Pipeline,
) -> None:
    kept = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    other, moved = await _group_with_unindexed_document(pipeline, "영업", 출장)
    knowledge_base, version = await pipeline.add_knowledge_base("새")
    before = await pipeline.chunk_texts(kept)

    await _add(pipeline, knowledge_base.id, other)
    # 넣은 직후 그 그룹의 문서는 새 지식베이스의 버전에 색인 상태가 없다("수집 중").
    assert await state_status(pipeline, moved, version) is None
    await _work_until_idle(pipeline)

    assert await state_status(pipeline, moved, version) is IndexStateStatus.INDEXED
    assert await pipeline.chunk_texts(moved, version) != []
    assert await pipeline.chunk_texts(kept) == before


async def test_맞추기_작업이_색인_작업을_걸지_못한_문서도_다시_넣으면_이어진다(
    pipeline: Pipeline,
) -> None:
    other, moved = await _group_with_unindexed_document(pipeline, "영업", 출장)
    knowledge_base, version = await pipeline.add_knowledge_base("새", other)
    # 소속은 있는데 맞추기 작업이 돌지 못한 모양이다. 색인 상태도 작업도 없다.
    assert await state_status(pipeline, moved, version) is None

    await _add(pipeline, knowledge_base.id, other)
    await _work_until_idle(pipeline)

    assert await state_status(pipeline, moved, version) is IndexStateStatus.INDEXED


async def test_색인_상태가_실패로_적힌_문서는_다시_넣어도_다시_돌지_않는다(
    pipeline: Pipeline,
) -> None:
    other, failed = await _group_with_unindexed_document(pipeline, "영업", 출장)
    knowledge_base, version = await pipeline.add_knowledge_base("새", other)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.save_state(
            IndexState(
                document_id=failed,
                index_version_id=version.id,
                status=IndexStateStatus.FAILED,
                chunk_count=0,
                built_content_hash=None,
                error_code=ErrorCode.PARSE_FAILED,
                updated_at=pipeline.clock[0],
            )
        )

    await _add(pipeline, knowledge_base.id, other)
    await _work_until_idle(pipeline)

    assert await state_status(pipeline, failed, version) is IndexStateStatus.FAILED
    assert await pipeline.chunk_texts(failed, version) == []


async def test_재색인_중에_넣은_그룹의_문서는_살아_있는_버전_둘에_채워진다(
    pipeline: Pipeline,
) -> None:
    held = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    other, moved = await _group_with_unindexed_document(pipeline, "영업", 출장)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    # 만드는 중인 버전이 전환되지 않게 휴가 문서의 색인 작업을 지워 그 문서를 `pending`으로 남긴다.
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.delete_queued(held)
    building = await building_version(pipeline)
    current = await current_version(pipeline)
    # 만드는 중인 버전에 넣은 그룹의 문서의 색인 상태를 미리 적어 두지 않는다.

    await _add(pipeline, pipeline.knowledge_base.id, other)
    assert await state_status(pipeline, moved, building) is None
    # 맞추기 작업이 색인 작업을 넣게만 하고 색인 작업은 아직 돌리지 않는다.
    await process_job(pipeline.deps(), await pipeline.claim())
    await index_all_queued(pipeline)

    assert await pipeline.chunk_texts(moved, current) != []
    assert await pipeline.chunk_texts(moved, building) != []


async def test_버전이_먼저_전환돼도_넣은_그룹의_남은_문서는_새_현재_버전에_이어서_채워진다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    other, first = await _group_with_unindexed_document(pipeline, "영업", 출장)
    second_ingested = await pipeline.ingest(복지, "복지.docx", group=other.id)
    second = second_ingested.document_id
    await process_job(pipeline.deps(), await pipeline.claim())
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    building = await building_version(pipeline)

    await _add(pipeline, pipeline.knowledge_base.id, other)
    await process_job(pipeline.deps(), await pipeline.claim())  # 맞추기 작업
    # 재색인이 시작할 때 넣은 문서(휴가)의 색인 작업이 먼저 돌아 만드는 중인 버전이 전환된다.
    held_job = await pipeline.claim()
    assert held_job.document_id not in {first, second}
    await process_job(pipeline.deps(), held_job)
    await reflect(pipeline)
    switched = await current_version(pipeline)
    assert switched.id == building.id

    await _work_until_idle(pipeline)

    for document in (first, second):
        assert await state_status(pipeline, document, switched) is IndexStateStatus.INDEXED
        assert await pipeline.chunk_texts(document, switched) != []


async def test_문서_단위의_쓰기가_행을_함께_읽는_잠금으로_쥐면_그룹_넣기는_그것이_끝나길_기다린다(
    pipeline: Pipeline,
) -> None:
    other = await pipeline.add_group("영업")
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("SELECT id FROM knowledge_bases FOR SHARE"))
        adding = asyncio.create_task(_add(pipeline, pipeline.knowledge_base.id, other))
        await wait_for_lock_waiter(pipeline, adding)
        members = await _member_ids(pipeline, pipeline.knowledge_base.id)
        assert members == [pipeline.group.id], "기다리는 동안 소속이 바뀌었다"

    await asyncio.wait_for(adding, timeout=MOMENT_SECONDS)
    assert set(await _member_ids(pipeline, pipeline.knowledge_base.id)) == {
        pipeline.group.id,
        other.id,
    }


async def test_재색인_시작이_행을_쥐면_그룹_넣기는_기다린_뒤_맞추기가_채운다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    other, moved = await _group_with_unindexed_document(pipeline, "영업", 출장)
    await set_chunk_tokens(pipeline)

    async with paused_reindex(pipeline):
        adding = asyncio.create_task(_add(pipeline, pipeline.knowledge_base.id, other))
        await wait_for_lock_waiter(pipeline, adding)
        assert await _member_ids(pipeline, pipeline.knowledge_base.id) == [pipeline.group.id]

    await asyncio.wait_for(adding, timeout=MOMENT_SECONDS)
    building = await building_version(pipeline)
    # 재색인 시작은 그때의 소속으로 문서를 골랐으므로 새 그룹의 문서는 아직 색인 상태가 없다.
    assert await state_status(pipeline, moved, building) is None
    await _work_until_idle(pipeline)
    await reflect(pipeline)
    switched = await current_version(pipeline)
    assert await state_status(pipeline, moved, switched) is IndexStateStatus.INDEXED


async def test_그룹_넣기가_행을_쥐면_재색인_시작은_기다린_뒤_새_소속으로_문서를_고른다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    other, moved = await _group_with_unindexed_document(pipeline, "영업", 출장)
    await set_chunk_tokens(pipeline)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    adding = asyncio.create_task(
        add_knowledge_base_group(
            pausing,
            pipeline.knowledge_base.id,
            other.id,
            request_id=new_id(),
            now=pipeline.clock[0],
        )
    )
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    starting = asyncio.create_task(start(pipeline))
    await wait_for_lock_waiter(pipeline, starting)
    pausing.release.set()
    await asyncio.wait_for(asyncio.gather(adding, starting), timeout=MOMENT_SECONDS)

    building = await building_version(pipeline)
    assert await state_status(pipeline, moved, building) is IndexStateStatus.PENDING


async def test_그룹_삭제가_그룹_행을_쥐면_그룹_넣기는_기다린_뒤_group_not_found가_된다(
    pipeline: Pipeline,
) -> None:
    other = await pipeline.add_group("영업")
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("DELETE FROM groups WHERE id = :id"), {"id": other.id})
        adding = asyncio.create_task(_add(pipeline, pipeline.knowledge_base.id, other))
        await wait_for_lock_waiter(pipeline, adding)

    with pytest.raises(RequestError) as caught:
        await asyncio.wait_for(adding, timeout=MOMENT_SECONDS)

    assert caught.value.code is ErrorCode.GROUP_NOT_FOUND
    assert await _member_ids(pipeline, pipeline.knowledge_base.id) == [pipeline.group.id]
