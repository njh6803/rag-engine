"""옛 조각으로 검색되던 문서와 바뀌지 않은 재색인이 뒤에 복구되는지 찍는다.

`trial_reindex.py`와 같은 자리에 `tests/app/test_carry_recover.py`로 넣고 돈다. 새 규칙을 더한
사본에서만 돈다.
"""

from uuid import UUID

from tests.app.test_carry_trial import ONE_ATTEMPT, _넣는다, _돌린다, _찍는다
from tests.support.pipeline import Pipeline
from tests.support.reindex import current_version, set_chunk_tokens, start

from rag_engine.app.reingest_document import reingest_document
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import process_job


async def _칸(pipeline: Pipeline, document_id: UUID) -> str:
    current = await current_version(pipeline)
    state = (await pipeline.states(document_id))[current.id]
    해시 = "있음" if state.built_content_hash else "없음"
    return f"색인 상태 {state.status.value}, 조각 {state.chunk_count}개, 만든 내용 해시 {해시}"


async def test_다시_수집하면_새_조각이_된다(pipeline: Pipeline) -> None:
    ids = await _넣는다(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    await _돌린다(pipeline, [ids["출장.docx"]])
    print("\n[한 문서만 실패] 다시 수집 전:", await _칸(pipeline, ids["출장.docx"]))
    await reingest_document(
        pipeline.unit_of_work, ids["출장.docx"], request_id=new_id(), now=pipeline.clock[0]
    )
    print(
        "  누른 직후 조각:",
        len(await pipeline.chunk_texts(ids["출장.docx"], await current_version(pipeline))),
    )
    await process_job(pipeline.deps(retry=ONE_ATTEMPT), await pipeline.claim())
    print("  작업이 끝난 뒤:", await _칸(pipeline, ids["출장.docx"]))


async def test_모두_실패한_뒤_다시_재색인한다(pipeline: Pipeline) -> None:
    ids = await _넣는다(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    await _돌린다(pipeline, list(ids.values()))
    started = await start(pipeline)
    await _돌린다(pipeline, [])
    assert (await current_version(pipeline)).id == started.index_version_id
    await _찍는다(pipeline, "모두 실패한 뒤 재색인을 다시 시작", ids)
