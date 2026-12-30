"""지식베이스 삭제와 주인 없는 버전 비우기가 다른 일과 겹칠 때를 본다(group-kb 명세 "일이 겹칠 때"와
"응용·어댑터 시험"의 겹치는 일, 티켓 10).

실제 테스트 PostgreSQL 위에서 작업 단위를 멈춰 세워 두 일의 차례를 정한다. 문서 삭제의 보관 복사
문장은 작업 단위를 커밋 직전에 멈추는 도우미(`PausingUnitOfWork`)로는 볼 수 없다. 그때는 문장이 끝나
외래 키 검사가 이미 버전 행을 잡고 있다. 그래서 삭제 보관함 표에 행이 들어가기 전에 도는 트리거가
시험이 쥔 권고 잠금을 기다리게 해 문장 안에서 멈춘다. 외래 키 검사는 문장이 끝날 때 도는 것이라,
멈춘 사이에 버전 행이 지워지면 문서 삭제가 `23503`으로 실패한다.
"""

import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import PausingUnitOfWork, interrupting_embedder_for
from tests.support.pipeline import Pipeline
from tests.support.reconcile_world import claim_reconcile, reconcile_deps
from tests.support.reindex import (
    MOMENT_SECONDS,
    POLL_LIMIT,
    POLL_SECONDS,
    index_exists,
    ingest_and_index,
    wait_for_lock_waiter,
)

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.catalog import PostgresCatalog
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app.admin_document_views import ChunkPage, get_document_chunks
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.index_document import index_document
from rag_engine.app.reconcile_knowledge_base import run_reconcile
from rag_engine.app.reindex import start_reindex
from rag_engine.app.retire_cleanup import clean_retired_versions
from rag_engine.domain.entities import IndexVersion, JobStatus
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
SUCCEEDED = JobOutcome(JobStatus.SUCCEEDED, None)
# 시험이 쥐는 권고 잠금의 열쇠. 제품의 잠금 열쇠(`0x524147..`)와 겹치지 않는 값이면 된다.
PAUSE_LOCK_KEY = 424242


async def _second(pipeline: Pipeline) -> tuple[UUID, IndexVersion]:
    knowledge_base, version = await pipeline.add_knowledge_base("사내", pipeline.group)
    return knowledge_base.id, version


async def _delete(pipeline: Pipeline, knowledge_base_id: UUID) -> None:
    await delete_knowledge_base(
        pipeline.unit_of_work, knowledge_base_id, request_id=new_id(), now=pipeline.clock[0]
    )


async def _count(pipeline: Pipeline, table: str, version_id: UUID) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.scalar(
            sa.text(f"SELECT count(*) FROM {table} WHERE index_version_id = :version"),
            {"version": version_id},
        )
    return int(found or 0)


async def _version_exists(pipeline: Pipeline, version_id: UUID) -> bool:
    async with pipeline.engine.connect() as connection:
        found = await connection.scalar(
            sa.text("SELECT count(*) FROM index_versions WHERE id = :version"),
            {"version": version_id},
        )
    return bool(found)


async def _waiters(pipeline: Pipeline, *, advisory: bool) -> int:
    """이 데이터베이스에서 잠금을 기다리는 백엔드의 수. `advisory`면 권고 잠금을, 아니면 그 밖의
    잠금(행, 트랜잭션)을 기다리는 것만 센다."""
    operator = "=" if advisory else "<>"
    async with pipeline.engine.connect() as connection:
        found = await connection.scalar(
            sa.text(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                f" AND wait_event {operator} 'advisory'"
            )
        )
    return int(found or 0)


@asynccontextmanager
async def archive_insert_paused(pipeline: Pipeline) -> AsyncGenerator[asyncio.Event]:
    """삭제 보관함에 행이 들어가기 직전에 멈추는 트리거를 걸고, 시험이 권고 잠금을 쥔 채 블록을
    돈다. 내는 이벤트를 세우면 잠금을 풀어 복사 문장이 이어진다. 블록을 나갈 때도 푼다."""
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "CREATE FUNCTION test_pause_archive() RETURNS trigger LANGUAGE plpgsql AS $$"
                f" BEGIN PERFORM pg_advisory_xact_lock({PAUSE_LOCK_KEY}); RETURN NEW; END $$"
            )
        )
        await connection.execute(
            sa.text(
                "CREATE TRIGGER test_pause_archive BEFORE INSERT ON archived_chunks"
                " FOR EACH ROW EXECUTE FUNCTION test_pause_archive()"
            )
        )
    release = asyncio.Event()
    async with pipeline.engine.connect() as holder:
        await holder.execute(sa.text(f"SELECT pg_advisory_lock({PAUSE_LOCK_KEY})"))

        async def unlock_when_released() -> None:
            await release.wait()
            await holder.execute(sa.text(f"SELECT pg_advisory_unlock({PAUSE_LOCK_KEY})"))

        unlocking = asyncio.create_task(unlock_when_released())
        try:
            yield release
        finally:
            release.set()
            await asyncio.wait_for(unlocking, timeout=MOMENT_SECONDS)


async def _wait_for_advisory_waiter(pipeline: Pipeline, task: "asyncio.Task[object]") -> None:
    for _ in range(POLL_LIMIT):
        if task.done() or await _waiters(pipeline, advisory=True) > 0:
            break
        await asyncio.sleep(POLL_SECONDS)
    assert not task.done(), "복사 문장이 멈추지 않고 끝났다"
    assert await _waiters(pipeline, advisory=True) > 0, "복사 문장이 트리거에 닿지 못했다"


async def test_주인_없는_버전을_비우는_사이의_문서_삭제는_커밋되고_버전_행은_남는다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    document_id = await ingest_and_index(pipeline, 휴가)
    await _delete(pipeline, second_id)
    maintenance = PostgresIndexMaintenance(pipeline.engine)
    # 벡터 색인을 미리 지운다. `DROP INDEX CONCURRENTLY`는 그 표를 읽는 작업 단위를 기다려,
    # 멈춘 문서 삭제가 있으면 비우기가 색인 단계에서 선다.
    await maintenance.drop_version_index(version.id)

    async with archive_insert_paused(pipeline) as release:
        deleting = asyncio.create_task(pipeline.delete())
        await _wait_for_advisory_waiter(pipeline, deleting)
        cleaning = asyncio.create_task(clean_retired_versions(maintenance, pipeline.search_copy))
        # 비우기가 끝나거나(버전 행을 먼저 잡지 않는 구현) 버전 행의 잠금을 기다릴 때까지 둔다.
        for _ in range(POLL_LIMIT):
            if cleaning.done() or await _waiters(pipeline, advisory=False) > 0:
                break
            await asyncio.sleep(POLL_SECONDS)
        release.set()
        await asyncio.wait_for(deleting, timeout=MOMENT_SECONDS)
        await asyncio.wait_for(cleaning, timeout=MOMENT_SECONDS)

    # 문서 삭제가 외래 키 오류 없이 커밋됐다. 옮긴 보관 조각이 남은 버전의 행은 지우지 않았다.
    assert await pipeline.archived_texts(document_id)
    assert await _count(pipeline, "archived_chunks", version.id) > 0
    assert await _version_exists(pipeline, version.id)

    await clean_retired_versions(maintenance, pipeline.search_copy)

    assert await _count(pipeline, "archived_chunks", version.id) == 0
    assert not await _version_exists(pipeline, version.id)


async def test_맞추기_작업이_벡터_색인을_만드는_사이의_삭제는_기다리고_버전_없는_색인이_없다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    await PostgresIndexMaintenance(pipeline.engine).drop_version_index(version.id)
    job = await claim_reconcile(pipeline, second_id)
    # 첫 작업 단위(벡터 색인 만들기)를 다 쓰고 커밋 직전에 멈춘다.
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    running = asyncio.create_task(
        run_reconcile(reconcile_deps(pipeline, unit_of_work=pausing), job)
    )
    reached = asyncio.create_task(pausing.paused.wait())
    done, _ = await asyncio.wait(
        {running, reached}, timeout=MOMENT_SECONDS, return_when=asyncio.FIRST_COMPLETED
    )
    assert reached in done, "맞추기 작업이 멈춤 지점에 닿지 못했다"
    deleting = asyncio.create_task(_delete(pipeline, second_id))
    try:
        await wait_for_lock_waiter(pipeline, deleting)
    finally:
        pausing.release.set()
        await asyncio.wait_for(running, timeout=MOMENT_SECONDS)
        await asyncio.wait_for(deleting, timeout=MOMENT_SECONDS)

    await clean_retired_versions(PostgresIndexMaintenance(pipeline.engine), pipeline.search_copy)

    assert not await _version_exists(pipeline, version.id)
    assert not await index_exists(pipeline, version)


async def test_임베딩하는_사이에_삭제하면_색인_작업은_주인_없는_버전에_아무것도_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    ingested = await pipeline.ingest(휴가)
    deleted: list[UUID] = []

    async def delete() -> None:
        # 임베딩은 버전마다 한 번씩 부르므로 처음 부를 때만 삭제한다.
        if not deleted:
            deleted.append(second_id)
            await _delete(pipeline, second_id)

    result = await index_document(
        pipeline.deps(embedder_for=interrupting_embedder_for(pipeline.pool, delete)),
        await pipeline.claim(),
    )

    assert result.outcome == SUCCEEDED
    assert deleted == [second_id]
    assert await _count(pipeline, "chunks", version.id) == 0
    assert await _count(pipeline, "document_index_states", version.id) == 0
    assert await pipeline.chunk_texts(ingested.document_id)


async def test_삭제가_커밋되기_전의_색인_작업_쓰기는_삭제를_기다렸다가_그_버전에_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    second_id, version = await _second(pipeline)
    ingested = await pipeline.ingest(휴가)
    job = await pipeline.claim()
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    deleting = asyncio.create_task(
        delete_knowledge_base(pausing, second_id, request_id=new_id(), now=pipeline.clock[0])
    )
    reached = asyncio.create_task(pausing.paused.wait())
    done, _ = await asyncio.wait(
        {deleting, reached}, timeout=MOMENT_SECONDS, return_when=asyncio.FIRST_COMPLETED
    )
    assert reached in done, "삭제가 멈춤 지점에 닿지 못했다"
    indexing = asyncio.create_task(index_document(pipeline.deps(), job))
    try:
        await wait_for_lock_waiter(pipeline, indexing)
    finally:
        pausing.release.set()
        await asyncio.wait_for(deleting, timeout=MOMENT_SECONDS)
        result = await asyncio.wait_for(indexing, timeout=MOMENT_SECONDS)

    assert result.outcome == SUCCEEDED
    assert await _count(pipeline, "chunks", version.id) == 0
    assert await _count(pipeline, "document_index_states", version.id) == 0
    assert await pipeline.chunk_texts(ingested.document_id)


async def test_삭제가_먼저_커밋되면_재색인_시작은_knowledge_base_not_found다(
    pipeline: Pipeline,
) -> None:
    second_id, _ = await _second(pipeline)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    deleting = asyncio.create_task(
        delete_knowledge_base(pausing, second_id, request_id=new_id(), now=pipeline.clock[0])
    )
    reached = asyncio.create_task(pausing.paused.wait())
    done, _ = await asyncio.wait(
        {deleting, reached}, timeout=MOMENT_SECONDS, return_when=asyncio.FIRST_COMPLETED
    )
    assert reached in done, "삭제가 멈춤 지점에 닿지 못했다"
    reindexing = asyncio.create_task(
        start_reindex(
            pipeline.unit_of_work,
            PostgresIndexMaintenance(pipeline.engine),
            pipeline.search_copy,
            compute_index_elements,
            second_id,
            request_id=new_id(),
            now=pipeline.clock[0],
        )
    )
    try:
        await wait_for_lock_waiter(pipeline, reindexing)
    finally:
        pausing.release.set()
        await asyncio.wait_for(deleting, timeout=MOMENT_SECONDS)

    with pytest.raises(RequestError) as caught:
        await asyncio.wait_for(reindexing, timeout=MOMENT_SECONDS)
    assert caught.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND


async def test_조각을_보는_사이에_삭제해도_조각_조회는_빈_결과를_낸다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    second_id, _ = await _second(pipeline)
    document_id = await ingest_and_index(pipeline, 휴가)
    deleted: list[UUID] = []
    list_versions = PostgresCatalog.list_index_versions

    async def delete_then_list(
        catalog: PostgresCatalog, knowledge_base_id: UUID
    ) -> Sequence[IndexVersion]:
        # 조각 조회가 버전 목록을 읽기 직전에 삭제가 커밋된다. 삭제도 같은 목록을 읽으므로 한 번만.
        if not deleted:
            deleted.append(knowledge_base_id)
            await _delete(pipeline, knowledge_base_id)
        return await list_versions(catalog, knowledge_base_id)

    monkeypatch.setattr(PostgresCatalog, "list_index_versions", delete_then_list)

    page = await get_document_chunks(
        pipeline.unit_of_work, document_id, knowledge_base=second_id, limit=10, after=None
    )

    assert deleted == [second_id]
    assert page == ChunkPage("사내", None, [], 0)
