"""임베딩 모델을 바꾼 설치에서 재색인이 어떻게 끝나는지 잰다(group-kb 14, PR 243의 리뷰 지적).

`tests/app/`에 복사해 pytest로 돈다(`Pipeline` 픽스처가 `tests/conftest.py`에 있다). 실제 테스트
PostgreSQL, 파서, 청커 위에서 돌고 임베딩 서버만 `TeiStub`이다. `migrate`가 지식베이스 행의 모델을
새 값으로 적는 일은 SQL로 흉내 내고, 다시 띄운 작업자는 새 `TeiEmbedderPool`로 흉내 낸다.
"""

from datetime import timedelta
from uuid import UUID

import sqlalchemy as sa
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import Pipeline, stub_client_for
from tests.support.reindex import (
    chunk_count,
    current_version,
    ingest_and_index,
    set_chunk_tokens,
    start,
)

from rag_engine.adapters.tei import TeiEmbedderPool
from rag_engine.worker.processing import process_job

NEW_MODEL = "org/other-model"


async def _swap_model(pipeline: Pipeline) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET embedding_model = :model"), {"model": NEW_MODEL}
        )
    pipeline.stub.model_id = NEW_MODEL
    await pipeline.pool.aclose()
    pipeline.pool = TeiEmbedderPool(stub_client_for(pipeline.stub), batch_size=32)


async def _reindex_until_idle(pipeline: Pipeline, document_id: UUID, label: str) -> None:
    started_at = pipeline.clock[0]
    started = await start(pipeline)
    while True:
        last = (await pipeline.job_rows(document_id))[-1]
        if last.status != "queued":
            break
        pipeline.clock[0] = max(pipeline.clock[0], last.run_after)
        await process_job(pipeline.deps(), await pipeline.claim())
    current = await current_version(pipeline)
    state = (await pipeline.states(document_id))[current.id]
    waited: timedelta = pipeline.clock[0] - started_at
    print(
        f"{label}: job={last.status} attempts={last.attempts} error={last.last_error_code}"
        f" backoff_total={waited.total_seconds():.0f}s"
        f" switched={current.id == started.index_version_id}"
        f" current_model={current.embedding_model} state={state.status.value}"
        f" chunks={await chunk_count(pipeline, current)}"
    )


async def test_probe(pipeline: Pipeline) -> None:
    document_id = await ingest_and_index(pipeline, docx_bytes("제1조 휴가", "연차휴가 규정이다."))
    before = await current_version(pipeline)
    print(f"before: model={before.embedding_model} chunks={await chunk_count(pipeline, before)}")
    await _swap_model(pipeline)
    await _reindex_until_idle(pipeline, document_id, "first")
    # 전환하면 "재색인 필요"가 사라져 화면의 단추도 사라진다. 청킹 크기를 바꾸면 다시 선다.
    await set_chunk_tokens(pipeline)
    await _reindex_until_idle(pipeline, document_id, "second-after-chunking-change")
