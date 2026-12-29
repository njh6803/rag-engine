"""조각의 글이 그대로인 수집도 반영 대기 표시를 남기는지 본다(qdrant-search 10). 사본에도 그룹과
갱신일이 적혀 있어, 그 값만 바뀌어도 다시 반영해야 한다."""

from datetime import timedelta

from tests.records import NOW
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.search_copy_marks import clear_marks, marked

from rag_engine.worker.processing import run_once

DATA = docx_bytes("규정", "연차휴가는 입사 일 년 뒤부터 발생한다.")


async def _work(pipeline: Pipeline) -> None:
    await run_once(pipeline.deps(), worker_id="worker-work", lease_seconds=LEASE_SECONDS)


async def test_갱신일만_바뀐_수집은_표시를_남긴다(pipeline: Pipeline) -> None:
    result = await pipeline.ingest(DATA, "규정.docx", updated_at=NOW)
    await _work(pipeline)
    await clear_marks(pipeline.engine)

    await pipeline.ingest(DATA, "규정.docx", updated_at=NOW + timedelta(days=1))

    assert await marked(pipeline.engine) == {(result.document_id, pipeline.version.id)}


async def test_내용과_갱신일이_같은_수집은_표시를_남기지_않는다(pipeline: Pipeline) -> None:
    await pipeline.ingest(DATA, "규정.docx", updated_at=NOW)
    await _work(pipeline)
    await clear_marks(pipeline.engine)

    await pipeline.ingest(DATA, "규정.docx", updated_at=NOW)

    assert await marked(pipeline.engine) == set()


async def test_그룹만_바뀐_수집은_표시를_남긴다(pipeline: Pipeline) -> None:
    group = await pipeline.add_group("영업")
    result = await pipeline.ingest(DATA, "규정.docx")
    await _work(pipeline)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(pipeline.knowledge_base.id, group.id)
    await clear_marks(pipeline.engine)

    await pipeline.ingest(DATA, "규정.docx", group=group.id)

    assert await marked(pipeline.engine) == {(result.document_id, pipeline.version.id)}
