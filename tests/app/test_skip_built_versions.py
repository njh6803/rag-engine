"""이미 맞게 만든 버전의 조각은 다시 만들지 않는 규칙(qdrant-search 티켓 02, 명세 "재색인의 새
규칙").

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 돈다. 임베딩 서버만
`TeiStub`이다. "새로 만들었다"는 조각 ID가 바뀐 것과 임베딩 호출이 는 것으로 본다.
"""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import interrupting_embedder_for, rejecting_embedder_for
from tests.support.pipeline import Pipeline
from tests.support.reindex import (
    building_version,
    chunk_count,
    current_version,
    index_all_queued,
    ingest_and_index,
    set_chunk_tokens,
    start,
)

from rag_engine.adapters import index_elements
from rag_engine.app.index_document import index_document
from rag_engine.domain.entities import (
    DocumentStatus,
    IndexStateStatus,
    IndexVersion,
    IngestAction,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import process_job

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

EMBEDDINGS = "/v1/embeddings"
휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")

type Breaker = Callable[[Pipeline, UUID], Awaitable[None]]


async def _chunk_ids(pipeline: Pipeline, document_id: UUID, version: IndexVersion) -> list[UUID]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT id FROM chunks WHERE document_id = :document"
                " AND index_version_id = :version ORDER BY ordinal"
            ),
            {"document": document_id, "version": version.id},
        )
        return [row[0] for row in rows]


async def _old_settings(pipeline: Pipeline, document_id: UUID, version: IndexVersion) -> list[bool]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT old_settings FROM chunks WHERE document_id = :document"
                " AND index_version_id = :version ORDER BY ordinal"
            ),
            {"document": document_id, "version": version.id},
        )
        return [row[0] for row in rows]


async def _execute(pipeline: Pipeline, statement: str, document_id: UUID) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text(statement), {"document": document_id})


async def _enqueue(pipeline: Pipeline, document_id: UUID) -> None:
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document_id, new_id(), pipeline.clock[0])


def _embedded_texts(pipeline: Pipeline) -> int:
    """임베딩 서버가 받은 글의 수."""
    total = 0
    for body in pipeline.stub.bodies(EMBEDDINGS):
        texts = body["input"]
        assert isinstance(texts, list)
        total += len(texts)
    return total


async def _parsed_by_old_parser(pipeline: Pipeline, document_id: UUID) -> None:
    await _execute(
        pipeline,
        "UPDATE document_contents SET parser_library_version = '0' WHERE document_id = :document",
        document_id,
    )


async def _not_succeeded(pipeline: Pipeline, document_id: UUID) -> None:
    async with pipeline.unit_of_work.begin() as transaction:
        state = await transaction.index.get_state(document_id, pipeline.version.id)
        assert state is not None
        await transaction.index.save_state(replace(state, status=IndexStateStatus.PENDING))


async def _built_from_other_content(pipeline: Pipeline, document_id: UUID) -> None:
    async with pipeline.unit_of_work.begin() as transaction:
        state = await transaction.index.get_state(document_id, pipeline.version.id)
        assert state is not None
        await transaction.index.save_state(replace(state, built_content_hash="0" * 64))


async def _no_chunks(pipeline: Pipeline, document_id: UUID) -> None:
    await _execute(pipeline, "DELETE FROM chunks WHERE document_id = :document", document_id)


async def _chunks_of_old_settings(pipeline: Pipeline, document_id: UUID) -> None:
    await _execute(
        pipeline,
        "UPDATE chunks SET old_settings = true WHERE document_id = :document",
        document_id,
    )


async def test_이미_맞게_만든_버전은_조각을_그대로_두고_임베딩을_부르지_않는다(
    pipeline: Pipeline,
) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    before = await _chunk_ids(pipeline, document_id, pipeline.version)
    embeddings = pipeline.stub.count(EMBEDDINGS)
    await _enqueue(pipeline, document_id)

    await index_document(pipeline.deps(), await pipeline.claim())

    assert before
    assert await _chunk_ids(pipeline, document_id, pipeline.version) == before
    assert pipeline.stub.count(EMBEDDINGS) == embeddings


@pytest.mark.parametrize(
    "break_one",
    [
        _parsed_by_old_parser,
        _not_succeeded,
        _built_from_other_content,
        _no_chunks,
        _chunks_of_old_settings,
    ],
    ids=["파서_버전이_다름", "성공이_아님", "해시가_다름", "조각이_없음", "옛_설정의_조각"],
)
async def test_다섯_조건_가운데_하나라도_어긋나면_새로_만든다(
    pipeline: Pipeline, break_one: Breaker
) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    before = await _chunk_ids(pipeline, document_id, pipeline.version)
    await break_one(pipeline, document_id)
    embeddings = pipeline.stub.count(EMBEDDINGS)
    await _enqueue(pipeline, document_id)

    await index_document(pipeline.deps(), await pipeline.claim())

    after = await _chunk_ids(pipeline, document_id, pipeline.version)
    assert after and after != before
    assert pipeline.stub.count(EMBEDDINGS) == embeddings + 1
    assert await _old_settings(pipeline, document_id, pipeline.version) == [False] * len(after)


async def test_다시_파싱한_시도가_일시_실패해도_다음_시도는_새_파싱_결과로_만든다(
    pipeline: Pipeline,
) -> None:
    # 수집 작업을 끝내 둔다. `ingest_and_index`는 작업을 도는 채로 남겨, 시각을 옮기면 담당 기록이
    # 만료된 그 작업이 새 작업보다 먼저 꺼내진다.
    document_id = (await pipeline.ingest(휴가)).document_id
    await process_job(pipeline.deps(), await pipeline.claim())
    before = await _chunk_ids(pipeline, document_id, pipeline.version)
    pipeline.clock[0] = NOW + timedelta(hours=1)
    await _parsed_by_old_parser(pipeline, document_id)
    await _enqueue(pipeline, document_id)
    pipeline.stub.fail(EMBEDDINGS, 503)
    await process_job(pipeline.deps(), await pipeline.claim())
    pipeline.stub.forced_statuses.clear()
    failed = (await pipeline.job_rows(document_id))[-1]
    assert (failed.status, failed.last_error_code) == ("queued", "embedding_unavailable")

    # 둘째 시도는 첫 시도가 저장한 파싱 결과를 다시 쓴다. 지금 있는 조각은 그보다 앞의 파싱 결과로
    # 만든 것이다.
    await process_job(pipeline.deps(), await pipeline.claim(later=3600))

    after = await _chunk_ids(pipeline, document_id, pipeline.version)
    assert after and after != before


async def test_파서_버전이_바뀌면_낱말만_다시_뽑는_재색인도_복사하지_않고_새로_만든다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    monkeypatch.setattr(index_elements, "KEYWORD_RULES_VERSION", "2")
    await start(pipeline)
    await _parsed_by_old_parser(pipeline, document_id)
    embeddings = pipeline.stub.count(EMBEDDINGS)

    await index_document(pipeline.deps(), await pipeline.claim())

    # 현재 버전과 만드는 중인 버전을 새 파싱 결과로 하나씩 만든다.
    assert pipeline.stub.count(EMBEDDINGS) == embeddings + 2


async def test_한쪽에서만_실패한_문서를_다시_수집하면_실패한_쪽만_새로_만든다(
    pipeline: Pipeline,
) -> None:
    _, other = await pipeline.add_knowledge_base("둘째", pipeline.group)
    ingested = await pipeline.ingest(휴가)
    await process_job(
        pipeline.deps(
            embedder_for=rejecting_embedder_for(
                pipeline.pool, [other.id], ErrorCode.EMBEDDING_REJECTED
            )
        ),
        await pipeline.claim(),
    )
    before = await _chunk_ids(pipeline, ingested.document_id, pipeline.version)
    assert before and await _chunk_ids(pipeline, ingested.document_id, other) == []
    embeddings = pipeline.stub.count(EMBEDDINGS)

    again = await pipeline.ingest(휴가)
    await process_job(pipeline.deps(), await pipeline.claim())

    assert again.action is IngestAction.REQUEUED
    assert await _chunk_ids(pipeline, ingested.document_id, pipeline.version) == before
    assert await _chunk_ids(pipeline, ingested.document_id, other) != []
    assert pipeline.stub.count(EMBEDDINGS) == embeddings + 1


async def test_재색인은_임베딩_서버에_만드는_중인_버전의_조각만큼만_보낸다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    sent_before = _embedded_texts(pipeline)

    await index_all_queued(pipeline)
    await reflect(pipeline)

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    assert _embedded_texts(pipeline) - sent_before == await chunk_count(pipeline, current)


async def test_읽은_뒤에_맞던_버전의_색인_상태가_사라지면_대기_작업을_넣는다(
    pipeline: Pipeline,
) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    await set_chunk_tokens(pipeline)
    await start(pipeline)

    async def drop_current_state() -> None:
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.index.delete_state(document_id, pipeline.version.id)

    await index_document(
        pipeline.deps(embedder_for=interrupting_embedder_for(pipeline.pool, drop_current_state)),
        await pipeline.claim(),
    )

    assert (await pipeline.job_statuses(document_id))[-1] == "queued"


async def _reindexed_with_one_old_document(pipeline: Pipeline) -> tuple[UUID, str, bytes]:
    """청킹을 바꾼 재색인에서 문서 둘 가운데 하나가 실패해, 그 문서만 옛 설정의 조각으로 새 현재
    버전에 옮겨 담긴 상태를 만든다. 실패한 문서의 ID, 키, 원본을 낸다."""
    files = {
        await ingest_and_index(pipeline, 휴가, "휴가.docx"): ("휴가.docx", 휴가),
        await ingest_and_index(pipeline, 출장, "출장.docx"): ("출장.docx", 출장),
    }
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    await index_document(pipeline.deps(), await pipeline.claim())
    failing = await pipeline.claim()
    await process_job(
        pipeline.deps(
            embedder_for=rejecting_embedder_for(
                pipeline.pool, [started.index_version_id], ErrorCode.EMBEDDING_REJECTED
            )
        ),
        failing,
    )
    await reflect(pipeline)
    document_id = failing.index_document_id
    key, data = files[document_id]
    return document_id, key, data


async def test_옛_설정의_조각을_지닌_문서를_복구하면_바로_검색되고_색인_작업이_하나_들어간다(
    pipeline: Pipeline,
) -> None:
    document_id, key, data = await _reindexed_with_one_old_document(pipeline)
    current = await current_version(pipeline)
    old = await pipeline.chunk_texts(document_id, current)
    assert await _old_settings(pipeline, document_id, current) == [True] * len(old)
    await pipeline.delete(key)

    restored = await pipeline.ingest(data, key)

    assert restored.action is IngestAction.RESTORED
    assert await pipeline.chunk_texts(document_id, current) == old
    assert (await pipeline.job_statuses(document_id)).count("queued") == 1
    state = (await pipeline.states(document_id))[current.id]
    assert (state.status, state.chunk_count) == (IndexStateStatus.PENDING, len(old))

    await index_all_queued(pipeline)
    await reflect(pipeline)

    new = await pipeline.chunk_texts(document_id, current)
    assert new
    assert await _old_settings(pipeline, document_id, current) == [False] * len(new)
    state = (await pipeline.states(document_id))[current.id]
    assert state.status is IndexStateStatus.INDEXED


async def test_만드는_중인_버전의_옛_설정_조각을_복구하면_성공으로_적어_전환을_막지_않는다(
    pipeline: Pipeline,
) -> None:
    files = {
        await ingest_and_index(pipeline, 휴가, "휴가.docx"): ("휴가.docx", 휴가),
        await ingest_and_index(pipeline, 출장, "출장.docx"): ("출장.docx", 출장),
    }
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    building = await building_version(pipeline)
    failing = await pipeline.claim()
    await process_job(
        pipeline.deps(
            embedder_for=rejecting_embedder_for(
                pipeline.pool, [building.id], ErrorCode.EMBEDDING_REJECTED
            )
        ),
        failing,
    )
    document_id = failing.index_document_id
    key, data = files[document_id]
    await pipeline.delete(key)

    await pipeline.ingest(data, key)

    states = await pipeline.states(document_id)
    assert states[pipeline.version.id].status is IndexStateStatus.INDEXED
    assert states[building.id].status is IndexStateStatus.INDEXED
    assert await _old_settings(pipeline, document_id, building) != []
    assert (await pipeline.job_statuses(document_id)).count("queued") == 1

    await index_all_queued(pipeline)
    await reflect(pipeline)

    current = await current_version(pipeline)
    assert current.id == building.id
    new = await pipeline.chunk_texts(document_id, current)
    assert new
    assert await _old_settings(pipeline, document_id, current) == [False] * len(new)
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
    assert document is not None and document.status is DocumentStatus.PARSED


async def test_채울_수_없게_된_현재_버전의_옛_설정_조각을_복구하면_대기를_적지_않는다(
    pipeline: Pipeline,
) -> None:
    # 지식베이스의 임베딩 모델이 바뀌면 작업자는 그 현재 버전에 쓰지 않는다
    # (`unservable_current_ids`). 거기에 대기를 적으면 지워 줄 작업이 없어 문서가 '수집 중'에
    # 머문다. 다른 지식베이스가 있어야 작업자가 그 버전을 뺀다.
    await pipeline.add_knowledge_base("새", pipeline.group)
    document_id = await ingest_and_index(pipeline, 휴가)
    await _chunks_of_old_settings(pipeline, document_id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET embedding_model = 'other' WHERE id = :id"),
            {"id": pipeline.knowledge_base.id},
        )
    await pipeline.delete()

    restored = await pipeline.ingest(휴가)
    await index_all_queued(pipeline)

    assert restored.action is IngestAction.RESTORED
    state = (await pipeline.states(document_id))[pipeline.version.id]
    assert state.status is IndexStateStatus.INDEXED
    assert await pipeline.chunk_texts(document_id, pipeline.version)
