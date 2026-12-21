"""그룹 빼기와 문서 단위의 쓰기가 겹칠 때 뺀 그룹의 조각과 색인 상태가 되살아나지 않는지 본다
(group-kb 명세 "일이 겹칠 때"와 "응용·어댑터 시험"의 겹치는 일, 티켓 09).

실제 테스트 PostgreSQL 위에서 작업 단위를 멈춰 세워 두 일의 차례를 정한다. 그룹 빼기를 커밋 직전에
멈춰 두고(`paused_removal`) 문서 단위의 쓰기를 돌리면, 쓰기가 지식베이스 행을 잠그지 않는 구현은
기다리지 않고 끝나 조각이나 색인 상태를 쓴다. 쓰기가 임베딩하는 사이에 그룹 빼기를 끝까지 돌리면
(`interrupting_embedder_for`) 쓰기가 낡은 소속으로 쓴다. 선례는 `test_reindex_crossings.py`,
`test_ingest_crossings.py`다.
"""

import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.docx_files import docx_bytes, docx_outline
from tests.support.interleaving import (
    FailingRunner,
    PausingUnitOfWork,
    interrupting_embedder_for,
)
from tests.support.pipeline import Pipeline
from tests.support.reindex import (
    MOMENT_SECONDS,
    building_version,
    current_version,
    ingest_and_index,
    set_chunk_tokens,
    start,
    state_status,
    wait_for_lock_waiter,
)

from rag_engine.adapters.postgres.catalog import PostgresCatalog
from rag_engine.app.add_knowledge_base_group import add_knowledge_base_group
from rag_engine.app.index_document import index_document
from rag_engine.app.job_failure import exhaust
from rag_engine.app.remove_knowledge_base_group import remove_knowledge_base_group
from rag_engine.domain.entities import (
    DocumentStatus,
    IndexStateStatus,
    IndexVersion,
    JobStatus,
    KnowledgeBase,
)
from rag_engine.domain.errors import ErrorCode, PermanentFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome, LockMode
from rag_engine.worker.processing import process_job

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")


async def _remove(pipeline: Pipeline) -> None:
    """기본 지식베이스에서 기본 그룹을 뺀다."""
    await remove_knowledge_base_group(
        pipeline.unit_of_work,
        pipeline.knowledge_base.id,
        pipeline.group.id,
        request_id=new_id(),
        now=pipeline.clock[0],
    )


@asynccontextmanager
async def paused_removal(pipeline: Pipeline) -> AsyncGenerator[None]:
    """그룹 빼기의 작업 단위를 모든 쓰기를 마친 뒤 커밋 직전에 멈춰 둔다. 블록을 나가면 풀어 주고
    그룹 빼기가 끝나기를 기다린다."""
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    removing = asyncio.create_task(
        remove_knowledge_base_group(
            pausing,
            pipeline.knowledge_base.id,
            pipeline.group.id,
            request_id=new_id(),
            now=pipeline.clock[0],
        )
    )
    reached = asyncio.create_task(pausing.paused.wait())
    done, _ = await asyncio.wait(
        {removing, reached}, timeout=MOMENT_SECONDS, return_when=asyncio.FIRST_COMPLETED
    )
    assert reached in done, "그룹 빼기가 멈춤 지점에 닿지 못했다"
    try:
        yield
    finally:
        pausing.release.set()
        await asyncio.wait_for(removing, timeout=MOMENT_SECONDS)


async def _group_states(pipeline: Pipeline, document_id: UUID) -> int:
    """그 문서의 색인 상태 행 수(모든 버전)."""
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(
            sa.text("SELECT count(*) FROM document_index_states WHERE document_id = :document"),
            {"document": document_id},
        )
        return found.scalar_one()


async def _queued_count(pipeline: Pipeline) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(sa.text("SELECT count(*) FROM jobs WHERE status='queued'"))
        return found.scalar_one()


async def _chunk_rows(pipeline: Pipeline, document_id: UUID) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.execute(
            sa.text("SELECT count(*) FROM chunks WHERE document_id = :document"),
            {"document": document_id},
        )
        return found.scalar_one()


async def test_임베딩하는_사이_그룹을_빼면_조각도_색인_상태도_다시_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(휴가)

    async def remove_group() -> None:
        await _remove(pipeline)

    outcome = await index_document(
        pipeline.deps(embedder_for=interrupting_embedder_for(pipeline.pool, remove_group)),
        await pipeline.claim(),
    )

    assert outcome.outcome == JobOutcome(JobStatus.SUCCEEDED, None)
    rows = await _chunk_rows(pipeline, ingested.document_id)
    assert rows == 0, f"뺀 지식베이스에 조각이 생겼다({rows}개)"
    states = await _group_states(pipeline, ingested.document_id)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"


async def test_그룹_빼기가_행을_쥐면_색인_작업의_쓰기는_기다린_뒤_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(휴가)
    job = await pipeline.claim()

    async with paused_removal(pipeline):
        indexing = asyncio.create_task(index_document(pipeline.deps(), job))
        await wait_for_lock_waiter(pipeline, indexing)

    await asyncio.wait_for(indexing, timeout=MOMENT_SECONDS)
    rows = await _chunk_rows(pipeline, ingested.document_id)
    assert rows == 0, f"뺀 지식베이스에 조각이 생겼다({rows}개)"
    states = await _group_states(pipeline, ingested.document_id)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"


async def test_그룹_빼기가_행을_쥐면_건너뜀_기록은_기다린_뒤_색인_상태를_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(docx_outline(), "빈.docx")
    job = await pipeline.claim()

    async with paused_removal(pipeline):
        indexing = asyncio.create_task(index_document(pipeline.deps(), job))
        await wait_for_lock_waiter(pipeline, indexing)

    await asyncio.wait_for(indexing, timeout=MOMENT_SECONDS)
    states = await _group_states(pipeline, ingested.document_id)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(ingested.document_id)
    assert document is not None and document.status is DocumentStatus.SKIPPED


async def test_그룹_빼기가_행을_쥐면_영구_실패_기록은_기다린_뒤_색인_상태를_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(휴가)
    job = await pipeline.claim()

    async with paused_removal(pipeline):
        indexing = asyncio.create_task(
            index_document(pipeline.deps(parse_runner=FailingRunner()), job)
        )
        await wait_for_lock_waiter(pipeline, indexing)

    with pytest.raises(PermanentFailure):
        await asyncio.wait_for(indexing, timeout=MOMENT_SECONDS)
    states = await _group_states(pipeline, ingested.document_id)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(ingested.document_id)
    assert document is not None and document.status is DocumentStatus.FAILED


async def test_그룹_빼기가_행을_쥐면_재시도_소진_기록은_기다린_뒤_색인_상태를_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(휴가)
    job = await pipeline.claim()

    async with paused_removal(pipeline):
        exhausting = asyncio.create_task(
            exhaust(pipeline.deps(), job, ErrorCode.EMBEDDING_UNAVAILABLE)
        )
        await wait_for_lock_waiter(pipeline, exhausting)

    await asyncio.wait_for(exhausting, timeout=MOMENT_SECONDS)
    states = await _group_states(pipeline, ingested.document_id)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"


async def test_그룹_빼기가_행을_쥐면_삭제한_문서의_복구는_기다린_뒤_조각을_되돌리지_않는다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가)
    await pipeline.delete()
    assert await _chunk_rows(pipeline, document) == 0

    async with paused_removal(pipeline):
        restoring = asyncio.create_task(pipeline.ingest(휴가))
        await wait_for_lock_waiter(pipeline, restoring)

    await asyncio.wait_for(restoring, timeout=MOMENT_SECONDS)
    rows = await _chunk_rows(pipeline, document)
    assert rows == 0, f"뺀 지식베이스에 조각이 되돌아왔다({rows}개)"
    states = await _group_states(pipeline, document)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"


async def test_임베딩하는_사이_그룹을_다른_지식베이스에_넣으면_그_문서의_대기_작업이_생긴다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(휴가)
    other_base, other_version = await pipeline.add_knowledge_base("둘째")

    async def add_group() -> None:
        await add_knowledge_base_group(
            pipeline.unit_of_work,
            other_base.id,
            pipeline.group.id,
            request_id=new_id(),
            now=pipeline.clock[0],
        )

    await index_document(
        pipeline.deps(embedder_for=interrupting_embedder_for(pipeline.pool, add_group)),
        await pipeline.claim(),
    )

    # 처음 읽을 때는 없었던 대상 버전이 생겼으므로 같은 작업 단위에서 그 문서의 대기 작업이 하나
    # 선다.
    statuses = await pipeline.job_statuses(ingested.document_id)
    assert statuses == ["running", "queued"], f"그 문서의 대기 작업이 서지 않았다({statuses})"
    assert await state_status(pipeline, ingested.document_id, other_version) is None
    # 작업자가 대기 작업을 모두 돌리면 둘째 지식베이스에 채워진다.
    while await _queued_count(pipeline):
        await process_job(pipeline.deps(), await pipeline.claim())
    assert await pipeline.chunk_texts(ingested.document_id, other_version) != []


async def test_행을_잠근_바로_뒤_그룹이_다른_지식베이스에_들면_영구_실패_기록이_대기_작업을_세운다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    ingested = await pipeline.ingest(휴가)
    attached: list[IndexVersion] = []
    real_lock = PostgresCatalog.lock_knowledge_bases

    async def lock_then_attach(
        self: PostgresCatalog, knowledge_base_ids: Sequence[UUID], mode: LockMode
    ) -> list[KnowledgeBase]:
        locked = await real_lock(self, knowledge_base_ids, mode)
        if not attached:
            # 지식베이스 행을 잠근 바로 뒤에 다른 요청이 새 지식베이스를 이 그룹에 붙인다.
            _, version = await pipeline.add_knowledge_base("뒤에 붙음", pipeline.group)
            attached.append(version)
        return locked

    # 파싱이 영구 실패한 뒤의 기록 단계에서만 잠그므로 이 바꿔치기는 그 잠금에서 처음 일한다.
    monkeypatch.setattr(PostgresCatalog, "lock_knowledge_bases", lock_then_attach)

    job = await pipeline.claim()
    with pytest.raises(PermanentFailure):
        await index_document(pipeline.deps(parse_runner=FailingRunner()), job)

    # 잠그지 못한 새 버전에는 상태를 쓰지 않고, 그 문서의 대기 작업이 하나 선다. 잠근 지금 버전에는
    # 영구 실패가 적힌다.
    assert attached, "그룹이 다른 지식베이스에 붙지 않았다"
    attached_status = await state_status(pipeline, ingested.document_id, attached[0])
    assert attached_status is None, f"잠그지 못한 버전에 상태가 써졌다({attached_status!r})"
    current_status = await state_status(pipeline, ingested.document_id, pipeline.version)
    assert current_status is IndexStateStatus.FAILED, (
        f"지금 버전의 상태가 다르다({current_status!r})"
    )
    statuses = await pipeline.job_statuses(ingested.document_id)
    assert statuses == ["running", "queued"], f"그 문서의 대기 작업이 서지 않았다({statuses})"


async def test_수집이_행을_잠그기_전에_새_그룹이_빠지면_옛_그룹의_아직_안_됨을_걷고_전환된다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    moved = await pipeline.add_group("팀B")
    await add_knowledge_base_group(
        pipeline.unit_of_work,
        pipeline.knowledge_base.id,
        moved.id,
        request_id=new_id(),
        now=pipeline.clock[0],
    )
    # 그룹을 넣을 때 들어간 맞추기 작업을 먼저 돌려 비운다(문서가 아직 없어 할 일이 없다).
    await process_job(pipeline.deps(), await pipeline.claim())
    document = await ingest_and_index(pipeline, 휴가)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    building = await building_version(pipeline)
    assert await state_status(pipeline, document, building) is IndexStateStatus.PENDING
    removed: list[bool] = []
    real_lock = PostgresCatalog.lock_knowledge_bases

    async def remove_then_lock(
        self: PostgresCatalog, knowledge_base_ids: Sequence[UUID], mode: LockMode
    ) -> list[KnowledgeBase]:
        if not removed:
            # 수집이 소속을 읽은 뒤 지식베이스 행을 잠그기 전에 다른 요청이 새 그룹을 이
            # 지식베이스에서 뺀다. 수집이 읽은 소속에서는 이 지식베이스가 두 그룹을 모두 가진
            # "남는" 곳이다.
            removed.append(True)
            await remove_knowledge_base_group(
                pipeline.unit_of_work,
                pipeline.knowledge_base.id,
                moved.id,
                request_id=new_id(),
                now=pipeline.clock[0],
            )
        return await real_lock(self, knowledge_base_ids, mode)

    monkeypatch.setattr(PostgresCatalog, "lock_knowledge_bases", remove_then_lock)

    await pipeline.ingest(휴가, group=moved.id)

    assert removed, "수집이 지식베이스 행을 잠그지 않았다"
    # 문서는 이제 이 지식베이스에 들지 않는 그룹이다. 잠근 뒤에 소속을 다시 읽으면 이 지식베이스에서
    # 빠지는 곳으로 보아 만드는 중인 버전의 "아직 안 됨"을 걷고 전환 검사를 부른다.
    status = await state_status(pipeline, document, building)
    assert status is None, f"옮긴 문서의 색인 상태가 남았다({status!r})"
    current = await current_version(pipeline)
    assert current.id == building.id, "만드는 중인 버전이 전환되지 않았다"


async def test_그룹_빼기가_행을_쥐면_재색인_시작은_기다린_뒤_그_그룹_문서에_상태를_쓰지_않는다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가)
    await set_chunk_tokens(pipeline)

    async with paused_removal(pipeline):
        starting = asyncio.create_task(start(pipeline))
        await wait_for_lock_waiter(pipeline, starting)

    await asyncio.wait_for(starting, timeout=MOMENT_SECONDS)
    states = await _group_states(pipeline, document)
    assert states == 0, f"색인 상태가 다시 생겼다({states}개)"
