"""재색인에서 문서가 실패할 때 검색에 무엇이 남는지 장면마다 찍는다. 단언하지 않고 찍기만 한다.

저장소의 사본에 `tests/app/test_carry_trial.py`로 넣고 pytest로 돈다. 순서는
`reindex-failure/run.sh`에 있다.
"""

from collections.abc import Sequence
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import DIMENSIONS, Pipeline, stub_client_for
from tests.support.reindex import current_version, set_chunk_tokens, start, versions_of

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.tei import TeiEmbedderPool
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.domain.errors import RagEngineError
from rag_engine.worker.processing import process_job

ONE_ATTEMPT = RetryPolicy(max_attempts=1, backoff_base_seconds=1.0)
문서들 = {
    "휴가.docx": docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다."),
    "출장.docx": docx_bytes("제2조 출장", "출장비는 실비로 정산한다."),
    "경조.docx": docx_bytes("제3조 경조", "경조금은 부서장이 신청한다."),
}
질문들 = {"휴가.docx": "연차휴가", "출장.docx": "출장비", "경조.docx": "경조금"}
EMBED = "/v1/embeddings"


async def _넣는다(pipeline: Pipeline) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}
    for key, data in 문서들.items():
        ids[key] = (await pipeline.ingest(data, key)).document_id
        await process_job(pipeline.deps(), await pipeline.claim())
    return ids


async def _모델을_바꾼다(pipeline: Pipeline) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET embedding_model = 'org/new'"))
    pipeline.stub.model_id = "org/new"
    pipeline.stub.dimensions = DIMENSIONS
    await pipeline.pool.aclose()
    pipeline.pool = TeiEmbedderPool(stub_client_for(pipeline.stub), batch_size=32)


async def _찾는다(pipeline: Pipeline, query: str) -> list[str] | str:
    deps = SearchDeps(
        unit_of_work=pipeline.unit_of_work,
        embedder_for=pipeline.pool,
        reranker_for=lambda _knowledge_base: None,
        tokenize_keywords=tokenize_keywords,
        candidates=20,
        max_top_k=8,
        timeout_seconds=30.0,
    )
    request = SearchRequest(
        query=query, top_k=3, knowledge_base=None, allowed_knowledge_base_ids=()
    )
    try:
        found = await search_documents(deps, request)
    except RagEngineError as error:
        return f"오류 {error.code.value}"
    return [hit.text for hit in found.hits]


async def _돌린다(pipeline: Pipeline, 죽는_문서: Sequence[UUID]) -> None:
    for _ in 문서들:
        job = await pipeline.claim()
        if job.document_id in 죽는_문서:
            pipeline.stub.fail(EMBED, 503)
            pipeline.stub.fail("/info", 503)
            pipeline.stub.fail("/tokenize", 503)
        await process_job(pipeline.deps(retry=ONE_ATTEMPT), job)
        pipeline.stub.forced_statuses.clear()


async def _찍는다(pipeline: Pipeline, title: str, ids: dict[str, UUID]) -> None:
    current = await current_version(pipeline)
    바뀜 = "새 색인으로 바뀜" if current.id != pipeline.version.id else "옛 색인 그대로"
    상태들 = sorted(version.status.value for version in await versions_of(pipeline))
    print(f"\n[{title}] {바뀜}, 버전 상태 {상태들}")
    for key, query in 질문들.items():
        found = await _찾는다(pipeline, query)
        texts = await pipeline.chunk_texts(ids[key], current)
        states = await pipeline.states(ids[key])
        state = states.get(current.id)
        나옴 = found if isinstance(found, str) else any(text in found for text in texts)
        print(
            f"  {key}: 조각 {len(texts)}개, 색인 상태"
            f" {state.status.value if state else '없음'}, 검색에 나옴: {나옴}"
        )


@pytest.mark.parametrize("죽는_수", [0, 1, 3])
async def test_청킹_설정을_바꾼_재색인(pipeline: Pipeline, 죽는_수: int) -> None:
    ids = await _넣는다(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    pipeline.stub.requests.clear()
    await _돌린다(pipeline, [ids["출장.docx"]] if 죽는_수 == 1 else list(ids.values())[:죽는_수])
    inputs = [body["input"] for body in pipeline.stub.bodies(EMBED)]
    await _찍는다(pipeline, f"조각 크기를 바꾼 재색인, 문서 3개 중 {죽는_수}개 실패", ids)
    보낸_글 = sum(len(texts) for texts in inputs if isinstance(texts, list))
    print(f"  재색인 동안 임베딩 서버에 보낸 글 {보낸_글}개")


@pytest.mark.parametrize("죽는_수", [1, 3])
async def test_모델을_바꾼_재색인(pipeline: Pipeline, 죽는_수: int) -> None:
    ids = await _넣는다(pipeline)
    await _모델을_바꾼다(pipeline)
    await start(pipeline)
    await _돌린다(pipeline, [ids["출장.docx"]] if 죽는_수 == 1 else list(ids.values()))
    await _찍는다(pipeline, f"임베딩 모델을 바꾼 재색인, 문서 3개 중 {죽는_수}개 실패", ids)
