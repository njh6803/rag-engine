"""지식베이스를 삭제하는 유스케이스와, 주인 없는 버전을 작업자가 비우는 일(group-kb 명세 "지식베이스
삭제"와 "맞추기 작업"의 넷째 일, 티켓 10).

실제 테스트 PostgreSQL 위에서 돈다. 요청이 끝난 직후(작업자가 돌기 전)의 모습, 작업자가 돈 뒤
조각과 삭제 보관함의 조각과 벡터 색인과 버전 행이 하나도 없는 것, 재색인 중인 지식베이스의 삭제,
기본 지식베이스의 보호, 임시 삭제한 문서를 복구하면 남은 지식베이스의 조각만 돌아오는 것, 정리
작업이 비울 작업을 넣는 것을 본다.
"""

from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import run_cleanup_at
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import Pipeline
from tests.support.reconcile_world import claim_reconcile, reconcile_deps
from tests.support.reindex import index_exists, ingest_and_index, set_chunk_tokens

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app.create_knowledge_base import NewKnowledgeBase, create_knowledge_base
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.installation import RerankerServer
from rag_engine.app.reconcile_knowledge_base import ReconcileCounts, run_reconcile
from rag_engine.app.reindex import start_reindex
from rag_engine.app.restore_document import restore_document
from rag_engine.app.retire_cleanup import clean_retired_versions
from rag_engine.domain.entities import IndexVersion
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import process_job

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")


async def _delete(pipeline: Pipeline, knowledge_base_id: UUID) -> None:
    await delete_knowledge_base(
        pipeline.unit_of_work, knowledge_base_id, request_id=new_id(), now=pipeline.clock[0]
    )


async def _second(pipeline: Pipeline) -> tuple[UUID, IndexVersion]:
    """기본 그룹을 함께 쓰는 둘째 지식베이스. 수집한 문서의 조각이 두 지식베이스의 버전에 다
    든다."""
    knowledge_base, version = await pipeline.add_knowledge_base("사내", pipeline.group)
    return knowledge_base.id, version


async def _count(pipeline: Pipeline, table: str, version_id: UUID) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.scalar(
            sa.text(f"SELECT count(*) FROM {table} WHERE index_version_id = :version"),
            {"version": version_id},
        )
    return int(found or 0)


async def _version_rows(pipeline: Pipeline, version_id: UUID) -> list[tuple[UUID | None, str]]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT knowledge_base_id, status FROM index_versions WHERE id = :version"),
            {"version": version_id},
        )
        return [(row.knowledge_base_id, row.status) for row in rows]


async def _queued_reconcile_targets(pipeline: Pipeline) -> list[str | None]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT options ->> 'knowledge_base_id' AS target FROM jobs"
                " WHERE kind = 'reconcile_knowledge_base' AND status = 'queued'"
                " ORDER BY target"
            )
        )
        return [row.target for row in rows]


async def _drop_queued_jobs(pipeline: Pipeline) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("DELETE FROM jobs WHERE status = 'queued'"))


async def _work_until_idle(pipeline: Pipeline) -> None:
    while True:
        async with pipeline.engine.connect() as connection:
            queued = await connection.scalar(
                sa.text("SELECT count(*) FROM jobs WHERE status = 'queued'")
            )
        if not queued:
            return
        await process_job(pipeline.deps(), await pipeline.claim())


async def _is_gone(pipeline: Pipeline, version: IndexVersion) -> None:
    """그 버전의 조각, 보관 조각, 색인 상태, 벡터 색인, 버전 행이 하나도 없다."""
    assert await _count(pipeline, "chunks", version.id) == 0
    archived = await _count(pipeline, "archived_chunks", version.id)
    assert archived == 0, f"삭제 보관함의 조각이 남았다({archived}개)"
    assert await _count(pipeline, "document_index_states", version.id) == 0
    assert not await index_exists(pipeline, version)
    assert await _version_rows(pipeline, version.id) == []


# 요청이 끝난 직후 ----------------------------------------------------------------------------


async def test_삭제한_직후_지식베이스는_조회와_목록에서_사라지고_같은_이름으로_바로_생성된다(
    pipeline: Pipeline,
) -> None:
    second_id, _ = await _second(pipeline)

    await _delete(pipeline, second_id)

    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.catalog.get_knowledge_base_by_id(second_id) is None
        names = [kb.name for kb in await transaction.catalog.list_knowledge_bases()]
        assert await transaction.catalog.list_groups_of_knowledge_base(second_id) == []
    assert names == ["default"]
    created = await create_knowledge_base(
        pipeline.unit_of_work,
        compute_index_elements,
        NewKnowledgeBase(name="사내"),
        reranker=RerankerServer(None, None),
        request_id=new_id(),
        now=pipeline.clock[0],
    )
    assert created != second_id


async def test_삭제한_직후_색인_버전은_주인_없는_물러난_버전이고_색인_상태는_없고_조각은_남는다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    document_id = await ingest_and_index(pipeline, 휴가)
    assert await _count(pipeline, "chunks", version.id) > 0
    await _drop_queued_jobs(pipeline)

    await _delete(pipeline, second_id)

    assert await _version_rows(pipeline, version.id) == [(None, "retired")]
    states = await _count(pipeline, "document_index_states", version.id)
    assert states == 0, f"삭제 요청 뒤에도 색인 상태가 남았다({states}개)"
    # 조각 행과 벡터 색인은 요청이 지우지 않는다.
    assert await _count(pipeline, "chunks", version.id) > 0
    assert await index_exists(pipeline, version)
    # 문서, 원본, 그룹, 다른 지식베이스의 조각과 색인 상태는 그대로다.
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
        assert await transaction.catalog.get_group_by_id(pipeline.group.id) is not None
    assert document is not None and document.deleted_at is None
    assert await _count(pipeline, "chunks", pipeline.version.id) > 0
    assert await _count(pipeline, "document_index_states", pipeline.version.id) == 1
    targets = await _queued_reconcile_targets(pipeline)
    assert targets == [None], f"지식베이스를 비운 맞추기 작업이 대기하지 않았다({targets})"


async def test_없는_지식베이스는_knowledge_base_not_found다(pipeline: Pipeline) -> None:
    with pytest.raises(RequestError) as caught:
        await _delete(pipeline, new_id())

    assert caught.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND


async def test_기본_지식베이스는_삭제하지_못하고_아무것도_바뀌지_않는다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가)
    await _drop_queued_jobs(pipeline)

    with pytest.raises(RequestError) as caught:
        await _delete(pipeline, pipeline.knowledge_base.id)

    assert caught.value.code is ErrorCode.KNOWLEDGE_BASE_PROTECTED
    assert await _version_rows(pipeline, pipeline.version.id) == [
        (pipeline.knowledge_base.id, "current")
    ]
    assert await _count(pipeline, "document_index_states", pipeline.version.id) == 1
    async with pipeline.unit_of_work.begin() as transaction:
        members = await transaction.catalog.list_groups_of_knowledge_base(
            pipeline.knowledge_base.id
        )
    assert [group.id for group in members] == [pipeline.group.id]
    assert await _queued_reconcile_targets(pipeline) == []


# 작업자가 돈 뒤 -----------------------------------------------------------------------------


async def test_작업자가_돌면_주인_없는_버전의_조각과_보관_조각과_벡터_색인과_버전_행이_없다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    await ingest_and_index(pipeline, 휴가)
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await pipeline.delete("출장.docx")
    assert await _count(pipeline, "archived_chunks", version.id) > 0

    await _delete(pipeline, second_id)
    await _work_until_idle(pipeline)

    await _is_gone(pipeline, version)
    # 남은 지식베이스의 것은 그대로다.
    assert await _count(pipeline, "chunks", pipeline.version.id) > 0
    assert await _count(pipeline, "archived_chunks", pipeline.version.id) > 0


async def test_재색인_중인_지식베이스도_삭제되고_두_버전_모두_비워진다(pipeline: Pipeline) -> None:
    second_id, current = await _second(pipeline)
    await ingest_and_index(pipeline, 휴가)
    await set_chunk_tokens(pipeline)
    started = await start_reindex(
        pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        second_id,
        request_id=new_id(),
        now=pipeline.clock[0],
    )
    async with pipeline.unit_of_work.begin() as transaction:
        building = await transaction.catalog.get_index_version(started.index_version_id)
    assert building is not None

    await _delete(pipeline, second_id)

    assert await _version_rows(pipeline, current.id) == [(None, "retired")]
    assert await _version_rows(pipeline, building.id) == [(None, "retired")]
    assert await _count(pipeline, "document_index_states", building.id) == 0
    await _work_until_idle(pipeline)
    await _is_gone(pipeline, current)
    await _is_gone(pipeline, building)


async def test_조각과_벡터_색인을_비운_뒤_멈춘_주인_없는_버전을_다음_정리가_끝까지_지운다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    await ingest_and_index(pipeline, 휴가)
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await pipeline.delete("규정.docx")
    await pipeline.delete("출장.docx")
    await _delete(pipeline, second_id)
    # 벡터 색인과 조각까지 비우고 멈춘 모양: 삭제 보관함의 조각과 버전 행만 남았다.
    maintenance = PostgresIndexMaintenance(pipeline.engine)
    await maintenance.drop_version_index(version.id)
    while await maintenance.delete_version_chunks(version.id, 100):
        pass
    assert await _count(pipeline, "archived_chunks", version.id) > 1

    # 묶음을 하나로 줄여 보관 조각을 여러 번에 지운다.
    cleaned = await clean_retired_versions(maintenance, pipeline.search_copy, batch_chunks=1)

    assert [(item.index_version_id, item.knowledge_base_id) for item in cleaned] == [
        (version.id, None)
    ]
    await _is_gone(pipeline, version)


async def test_조각이_없는_주인_없는_버전도_버전_행이_있는_동안_찾아_지운다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    await _delete(pipeline, second_id)
    maintenance = PostgresIndexMaintenance(pipeline.engine)
    await maintenance.drop_version_index(version.id)

    await clean_retired_versions(maintenance, pipeline.search_copy)

    rows = await _version_rows(pipeline, version.id)
    assert rows == [], f"조각 없는 주인 없는 버전의 행이 남았다({rows})"


async def test_삭제한_지식베이스에_조각이_있던_임시_삭제_문서를_복구하면_남은_조각만_돌아온다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    document_id = await ingest_and_index(pipeline, 휴가)
    indexed = await pipeline.chunk_texts(document_id)
    await pipeline.delete()
    await _delete(pipeline, second_id)
    await _work_until_idle(pipeline)

    await restore_document(
        pipeline.unit_of_work, document_id, request_id=new_id(), now=pipeline.clock[0]
    )

    assert await pipeline.chunk_texts(document_id) == indexed
    assert await _count(pipeline, "chunks", version.id) == 0


# 맞추기 작업과 정리 작업 ----------------------------------------------------------------------


async def test_삭제된_지식베이스의_맞추기_작업은_물러난_버전_비우기만_한다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    await ingest_and_index(pipeline, 휴가)
    await _drop_queued_jobs(pipeline)
    await _delete(pipeline, second_id)
    await _drop_queued_jobs(pipeline)

    counts = await run_reconcile(
        reconcile_deps(pipeline), await claim_reconcile(pipeline, second_id)
    )

    assert counts == ReconcileCounts(
        knowledge_base_found=False,
        vector_indexes_created=0,
        index_jobs_enqueued=0,
        chunks_deleted=0,
        versions_cleaned=1,
    )
    await _is_gone(pipeline, version)


async def test_정리_작업은_주인_없는_버전이_남아_있으면_그것을_비울_맞추기_작업도_넣는다(
    pipeline: Pipeline,
) -> None:
    second_id, _ = await _second(pipeline)
    await _delete(pipeline, second_id)
    await _drop_queued_jobs(pipeline)

    counts = await run_cleanup_at(pipeline)

    requested = counts.reconcile_jobs_requested
    assert requested == 2, f"주인 없는 버전을 비울 작업을 세지 않았다({requested}개)"
    assert await _queued_reconcile_targets(pipeline) == [str(pipeline.knowledge_base.id), None]


async def test_주인_없는_버전이_없으면_정리_작업은_지식베이스_없는_작업을_넣지_않는다(
    pipeline: Pipeline,
) -> None:
    await run_cleanup_at(pipeline)

    assert await _queued_reconcile_targets(pipeline) == [str(pipeline.knowledge_base.id)]
