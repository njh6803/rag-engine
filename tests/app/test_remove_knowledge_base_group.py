"""지식베이스에서 그룹을 빼는 유스케이스(group-kb 명세 "지식베이스에 그룹을 넣고 빼기", 티켓 09).

실제 테스트 PostgreSQL 위에서 돈다. 요청이 끝난 직후(작업자가 돌기 전)의 모습, 같은 그룹이 든 다른
지식베이스와 다른 그룹의 문서가 그대로인 것, 만드는 중인 버전의 전환, 작업자가 자리를 비운 뒤의
모습, 뺀 그룹을 자리를 비우기 전과 뒤에 다시 넣는 일을 본다.
"""

from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import Pipeline
from tests.support.reindex import (
    building_version,
    current_version,
    ingest_and_index,
    set_chunk_tokens,
    start,
    state_status,
)

from rag_engine.app.add_knowledge_base_group import add_knowledge_base_group
from rag_engine.app.remove_knowledge_base_group import remove_knowledge_base_group
from rag_engine.domain.entities import IndexStateStatus
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import process_job

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")


async def _remove(pipeline: Pipeline, knowledge_base_id: UUID, group_id: UUID) -> None:
    await remove_knowledge_base_group(
        pipeline.unit_of_work,
        knowledge_base_id,
        group_id,
        request_id=new_id(),
        now=pipeline.clock[0],
    )


async def _add(pipeline: Pipeline, knowledge_base_id: UUID, group_id: UUID) -> None:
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


async def _chunk_rows(pipeline: Pipeline, group_id: UUID) -> int:
    """그 그룹의 조각 행 수(모든 버전, 검색 표). 요청이 지우지 않고 작업자가 비우는 것을 본다."""
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(
            sa.text("SELECT count(*) FROM chunks WHERE group_id = :group"), {"group": group_id}
        )
        return found.scalar_one()


async def _summed_chunks(pipeline: Pipeline, version_id: UUID, group_id: UUID) -> int:
    async with pipeline.unit_of_work.begin() as transaction:
        sums = await transaction.index.sum_chunks_by_group(version_id, [group_id])
    return sums.get(group_id, 0)


async def test_그룹을_빼면_소속과_색인_상태가_바로_지워지고_조각_행은_남으며_맞추기_작업이_대기한다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    assert await _summed_chunks(pipeline, pipeline.version.id, pipeline.group.id) > 0

    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)

    members = await _member_ids(pipeline, pipeline.knowledge_base.id)
    assert members == [], f"소속이 지워지지 않았다({len(members)}개)"
    status = await state_status(pipeline, document, pipeline.version)
    assert status is None, f"색인 상태가 지워지지 않았다({status!r})"
    # 조각 수는 색인 상태에서 세므로 아직 비우지 않은 조각이 섞이지 않는다.
    assert await _summed_chunks(pipeline, pipeline.version.id, pipeline.group.id) == 0
    # 조각 행은 요청이 지우지 않는다. 자리는 작업자가 비운다.
    assert await pipeline.chunk_texts(document) != []
    queued = await _queued_reconcile_count(pipeline)
    assert queued == 1, f"맞추기 작업이 대기하지 않았다({queued}개)"


async def test_작업자가_돈_뒤에는_뺀_그룹의_조각_행이_하나도_없다(pipeline: Pipeline) -> None:
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)

    await _work_until_idle(pipeline)

    assert await pipeline.chunk_texts(document) == []
    assert await _chunk_rows(pipeline, pipeline.group.id) == 0


async def test_같은_그룹이_든_다른_지식베이스의_색인은_그대로다(pipeline: Pipeline) -> None:
    other_base, other_version = await pipeline.add_knowledge_base("둘째", pipeline.group)
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    before = await pipeline.chunk_texts(document, other_version)
    assert before != []

    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)
    await _work_until_idle(pipeline)

    assert await pipeline.chunk_texts(document) == []
    assert await pipeline.chunk_texts(document, other_version) == before
    assert await state_status(pipeline, document, other_version) is IndexStateStatus.INDEXED
    assert await _member_ids(pipeline, other_base.id) == [pipeline.group.id]


async def test_다른_그룹의_문서는_그대로다(pipeline: Pipeline) -> None:
    other = await pipeline.add_group("영업")
    await _add(pipeline, pipeline.knowledge_base.id, other.id)
    kept_document = await pipeline.ingest(출장, "출장.docx", group=other.id)
    await _work_until_idle(pipeline)
    before = await pipeline.chunk_texts(kept_document.document_id)
    assert before != []
    removed = await ingest_and_index(pipeline, 휴가, "휴가.docx")

    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)
    await _work_until_idle(pipeline)

    assert await pipeline.chunk_texts(removed) == []
    assert await pipeline.chunk_texts(kept_document.document_id) == before
    assert await _member_ids(pipeline, pipeline.knowledge_base.id) == [other.id]


async def test_들지_않은_그룹을_빼도_아무것도_바뀌지_않고_맞추기_작업도_넣지_않는다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    stranger = await pipeline.add_group("영업")

    await _remove(pipeline, pipeline.knowledge_base.id, stranger.id)

    assert await _member_ids(pipeline, pipeline.knowledge_base.id) == [pipeline.group.id]
    assert await state_status(pipeline, document, pipeline.version) is IndexStateStatus.INDEXED
    assert await _queued_reconcile_count(pipeline) == 0


async def test_없는_지식베이스는_knowledge_base_not_found이고_맞추기_작업이_남지_않는다(
    pipeline: Pipeline,
) -> None:
    with pytest.raises(RequestError) as caught:
        await _remove(pipeline, new_id(), pipeline.group.id)

    assert caught.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND
    assert await _queued_reconcile_count(pipeline) == 0


async def test_만드는_중인_버전의_남은_아직_안_됨이_뺀_그룹의_문서뿐이면_버전이_전환된다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    building = await building_version(pipeline)
    # 재색인 시작이 문서의 색인 작업을 넣었고 아직 돌리지 않았으므로 문서는 만드는 중인 버전에서
    # "아직 안 됨"이다. 그 문서가 든 그룹을 빼면 남은 "아직 안 됨"이 없어져 버전이 전환된다.
    assert await state_status(pipeline, (await _only_document(pipeline)), building) is (
        IndexStateStatus.PENDING
    )

    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)

    current = await current_version(pipeline)
    assert current.id == building.id, (
        "만드는 중인 버전이 전환되지 않았다"
        f"(현재 버전이 옛 버전이다: {current.id == pipeline.version.id})"
    )


async def _only_document(pipeline: Pipeline) -> UUID:
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(sa.text("SELECT id FROM documents"))
        return found.scalar_one()


async def test_자리를_비우기_전에_다시_넣으면_남은_조각이_그대로_나오고_색인_작업이_갈아_끼운다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    before = await pipeline.chunk_texts(document)
    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)

    await _add(pipeline, pipeline.knowledge_base.id, pipeline.group.id)
    # 다시 넣은 직후에는 남아 있던 조각이 그대로 검색 표에 있다.
    assert await pipeline.chunk_texts(document) == before
    await _work_until_idle(pipeline)

    assert await pipeline.chunk_texts(document) == before
    assert await state_status(pipeline, document, pipeline.version) is IndexStateStatus.INDEXED


async def test_자리를_비운_뒤에_다시_넣으면_맞추기_작업이_문서를_다시_채운다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await _remove(pipeline, pipeline.knowledge_base.id, pipeline.group.id)
    await _work_until_idle(pipeline)
    assert await pipeline.chunk_texts(document) == []

    await _add(pipeline, pipeline.knowledge_base.id, pipeline.group.id)
    await _work_until_idle(pipeline)

    assert await pipeline.chunk_texts(document) != []
    assert await state_status(pipeline, document, pipeline.version) is IndexStateStatus.INDEXED
