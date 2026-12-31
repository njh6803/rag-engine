"""재색인이나 다시 수집에서 문서 일부나 전부가 실패할 때 조각을 남기고 옮기고 버전을 물리는
규칙(qdrant-search 티켓 01, 명세 "재색인의 새 규칙").

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 돈다. 임베딩 서버만
`TeiStub`이다. "실패"는 임베더가 정한 글을 거부하거나(영구 실패), 파싱 실행기가 실패하거나, 스텁이
503으로 답해(일시 실패) 만든다.
"""

from collections.abc import Sequence
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import (
    FailingRunner,
    FlakyUnitOfWork,
    TransientFailingRunner,
    interrupting_embedder_for,
    rejecting_embedder_for,
)
from tests.support.pipeline import BACKOFF_BASE_SECONDS, Pipeline, stub_client_for
from tests.support.reindex import (
    building_version,
    current_version,
    ingest_and_index,
    set_chunk_tokens,
    start,
    version_of,
)

from rag_engine.adapters import index_elements
from rag_engine.adapters.tei import TeiEmbedderPool
from rag_engine.app.admin_queries import get_document_report
from rag_engine.app.index_document import index_document
from rag_engine.app.reingest_document import reingest_document
from rag_engine.app.reingest_failed_documents import (
    FailedReingestion,
    reingest_failed_documents,
)
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import (
    DocumentNotice,
    DocumentStatus,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    IngestAction,
)
from rag_engine.domain.errors import ErrorCode, PermanentFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Embedder, EmbedderFor
from rag_engine.worker.processing import process_job

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

EMBEDDINGS = "/v1/embeddings"
NEW_MODEL = "org/other-model"
휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
바뀐_휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 반 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")
빈_글 = docx_bytes("", "")
ONE_ATTEMPT = RetryPolicy(max_attempts=1, backoff_base_seconds=BACKOFF_BASE_SECONDS)


class _TextRejecting:
    """정한 말이 든 글의 임베딩만 영구 실패로 거부한다. 나머지는 실제 임베더에 맡긴다."""

    def __init__(self, inner: Embedder, word: str) -> None:
        self._inner = inner
        self._word = word

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        if any(self._word in text for text in texts):
            raise PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "시험용 영구 실패")
        return await self._inner.embed(texts)

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return await self._inner.count_tokens(texts)

    async def special_token_count(self) -> int:
        return await self._inner.special_token_count()

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        return await self._inner.token_spans(text)


def _rejecting_text(embedder_for: EmbedderFor, word: str) -> EmbedderFor:
    def make(version: IndexVersion) -> Embedder:
        return _TextRejecting(embedder_for(version), word)

    return make


async def _run_queued(pipeline: Pipeline, embedder_for: EmbedderFor | None = None) -> None:
    """대기 중인 작업을 모두 꺼내 작업자처럼 처리한다(영구 실패는 작업을 `failed`로 끝낸다)."""
    async with pipeline.engine.connect() as connection:
        queued = (
            await connection.execute(sa.text("SELECT count(*) FROM jobs WHERE status = 'queued'"))
        ).scalar_one()
    for _ in range(queued):
        await process_job(pipeline.deps(embedder_for=embedder_for), await pipeline.claim())
    await reflect(pipeline)


async def _fail_next_parse(pipeline: Pipeline, code: ErrorCode) -> None:
    """대기 중인 다음 작업을 파싱의 영구 실패로 끝낸다."""
    with pytest.raises(PermanentFailure) as failure:
        await index_document(
            pipeline.deps(parse_runner=FailingRunner(code)), await pipeline.claim()
        )
    assert failure.value.code is code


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


async def _state(pipeline: Pipeline, document_id: UUID, version: IndexVersion) -> IndexState | None:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.index.get_state(document_id, version.id)


async def _document_status(pipeline: Pipeline, document_id: UUID) -> DocumentStatus:
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
    assert document is not None
    return document.status


async def _versions_by_status(pipeline: Pipeline) -> list[IndexVersionStatus]:
    async with pipeline.unit_of_work.begin() as transaction:
        versions = await transaction.catalog.list_index_versions(pipeline.knowledge_base.id)
    return sorted(version.status for version in versions)


async def _change_model(pipeline: Pipeline, model: str = NEW_MODEL) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET embedding_model = :model"), {"model": model}
        )
    pipeline.stub.model_id = model
    await pipeline.pool.aclose()
    pipeline.pool = TeiEmbedderPool(stub_client_for(pipeline.stub), batch_size=32)


async def _two_documents(pipeline: Pipeline) -> tuple[UUID, UUID]:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    trip = await ingest_and_index(pipeline, 출장, "출장.docx")
    return vacation, trip


async def _reindexed_with_one_failure(pipeline: Pipeline) -> tuple[UUID, UUID]:
    """청킹을 바꾼 재색인에서 출장 문서만 실패해, 옛 설정의 조각으로 옮겨 담긴 새 버전으로 바뀐
    상태를 만든다."""
    vacation, trip = await _two_documents(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    await _run_queued(pipeline, _rejecting_text(pipeline.pool, "출장"))
    return vacation, trip


async def test_재색인에서_하나가_실패하면_앞서_만든_조각이_임베딩_없이_옮겨져_계속_검색된다(
    pipeline: Pipeline,
) -> None:
    vacation, trip = await _two_documents(pipeline)
    before = await pipeline.chunk_texts(trip)
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    embeddings = pipeline.stub.count(EMBEDDINGS)

    await _run_queued(pipeline, _rejecting_text(pipeline.pool, "출장"))

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    assert await pipeline.chunk_texts(trip, current) == before
    assert await _old_settings(pipeline, trip, current) == [True] * len(before)
    assert await _old_settings(pipeline, vacation, current) == [False]
    state = await _state(pipeline, trip, current)
    assert state is not None
    assert (state.status, state.chunk_count, state.error_code) == (
        IndexStateStatus.FAILED,
        len(before),
        ErrorCode.EMBEDDING_REJECTED,
    )
    # 성공한 휴가 문서를 만드는 중인 버전에 임베딩한 한 번만 늘었다. 현재 버전은 이미 맞게 만들어져
    # 있어 다시 만들지 않고, 옮겨 담기는 임베딩 서버를 부르지 않는다.
    assert pipeline.stub.count(EMBEDDINGS) == embeddings + 1


async def test_옮겨_담긴_문서를_다시_수집해_성공하면_새_설정의_조각으로_바뀐다(
    pipeline: Pipeline,
) -> None:
    _, trip = await _reindexed_with_one_failure(pipeline)

    again = await pipeline.ingest(출장, "출장.docx")
    await _run_queued(pipeline)

    assert again.action is IngestAction.REQUEUED
    current = await current_version(pipeline)
    assert await _old_settings(pipeline, trip, current) == [False]
    state = await _state(pipeline, trip, current)
    assert state is not None and state.status is IndexStateStatus.INDEXED


async def test_다시_수집이_성공하면_문서의_옛_설정_한_줄이_사라진다(pipeline: Pipeline) -> None:
    _, trip = await _reindexed_with_one_failure(pipeline)

    async def notice() -> DocumentNotice | None:
        return (await get_document_report(pipeline.unit_of_work, trip)).notice

    assert await notice() is DocumentNotice.OLD_SETTINGS

    await reingest_document(pipeline.unit_of_work, trip, request_id=new_id(), now=NOW)
    # 다시 수집을 기다리는 동안에는 옛 설정의 조각으로 계속 검색된다.
    assert await notice() is DocumentNotice.OLD_SETTINGS

    await _run_queued(pipeline)
    assert await notice() is None


async def test_새_파서가_읽지_못해도_내용이_그대로인_문서는_앞서_만든_조각이_남는다(
    pipeline: Pipeline,
) -> None:
    vacation, trip = await _two_documents(pipeline)
    before = await pipeline.chunk_texts(vacation)
    await set_chunk_tokens(pipeline)
    await start(pipeline)

    await _fail_next_parse(pipeline, ErrorCode.PARSE_FAILED)
    await _run_queued(pipeline)

    current = await current_version(pipeline)
    assert await pipeline.chunk_texts(vacation, current) == before
    assert await _old_settings(pipeline, vacation, current) == [True]
    assert await _old_settings(pipeline, trip, current) == [False]
    # 파일 자체를 읽지 못한 실패는 지금처럼 문서를 실패로 적는다.
    assert await _document_status(pipeline, vacation) is DocumentStatus.FAILED


async def test_원천의_파일이_바뀌었거나_없어진_실패는_해시가_같아도_조각을_지우고_옮기지_않는다(
    pipeline: Pipeline,
) -> None:
    vacation, _ = await _two_documents(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)

    await _fail_next_parse(pipeline, ErrorCode.SOURCE_CHANGED)
    await _run_queued(pipeline)

    current = await current_version(pipeline)
    assert await pipeline.chunk_texts(vacation, current) == []
    assert await pipeline.chunk_texts(vacation) == []


async def test_모델을_바꾸지_않은_재색인에서_빠진_문서를_모델_때문이라고_하지_않는다(
    pipeline: Pipeline,
) -> None:
    vacation, _ = await _two_documents(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    await _fail_next_parse(pipeline, ErrorCode.SOURCE_CHANGED)
    await _run_queued(pipeline)

    report = await get_document_report(pipeline.unit_of_work, vacation)

    assert (report.notice, [index.missing_by_model for index in report.indexes]) == (
        DocumentNotice.NOT_SEARCHABLE,
        [False],
    )


async def test_모두_실패하면_옛_색인이_남고_만들던_버전은_물러나며_다시_시작할_수_있다(
    pipeline: Pipeline,
) -> None:
    vacation, trip = await _two_documents(pipeline)
    texts = await pipeline.chunk_texts(vacation)
    await set_chunk_tokens(pipeline)
    first = await start(pipeline)
    pipeline.stub.fail(EMBEDDINGS, 503)

    for _ in range(2):
        await process_job(pipeline.deps(retry=ONE_ATTEMPT), await pipeline.claim())

    current = await current_version(pipeline)
    assert current.id == pipeline.version.id
    assert await version_of(pipeline, IndexVersionStatus.BUILDING) is None
    assert await _versions_by_status(pipeline) == [
        IndexVersionStatus.CURRENT,
        IndexVersionStatus.RETIRED,
    ]
    assert await pipeline.chunk_texts(vacation, current) == texts
    for document_id in (vacation, trip):
        state = await _state(pipeline, document_id, current)
        assert state is not None and state.status is IndexStateStatus.INDEXED
    pipeline.stub.forced_statuses.clear()
    second = await start(pipeline)
    assert second.index_version_id != first.index_version_id
    await _run_queued(pipeline)
    assert (await current_version(pipeline)).id == second.index_version_id


async def test_글_없는_문서의_성공은_조각을_만든_것으로_세지_않아_실패가_있으면_물린다(
    pipeline: Pipeline,
) -> None:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 빈_글, "빈.docx")
    await set_chunk_tokens(pipeline)
    await start(pipeline)

    await _run_queued(pipeline, _rejecting_text(pipeline.pool, "연차"))

    assert (await current_version(pipeline)).id == pipeline.version.id
    assert await pipeline.chunk_texts(vacation) != []


async def test_현재_버전에_조각이_하나도_없으면_모두_실패해도_바꾼다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(휴가, "휴가.docx")
    await _fail_next_parse(pipeline, ErrorCode.PARSE_FAILED)
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)

    await _fail_next_parse(pipeline, ErrorCode.PARSE_FAILED)

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    state = await _state(pipeline, ingested.document_id, current)
    assert state is not None and state.status is IndexStateStatus.FAILED


async def test_모델을_바꾼_재색인에서_하나만_실패하면_그_문서는_옮기지_않는다(
    pipeline: Pipeline,
) -> None:
    vacation, trip = await _two_documents(pipeline)
    await _change_model(pipeline)
    started = await start(pipeline)

    await _run_queued(pipeline, _rejecting_text(pipeline.pool, "출장"))

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    assert await pipeline.chunk_texts(trip, current) == []
    assert await pipeline.chunk_texts(vacation, current) != []


async def test_모델을_바꾼_재색인_도중에_넣었다가_실패한_문서는_물린_뒤_실패로_남는다(
    pipeline: Pipeline,
) -> None:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await _change_model(pipeline)
    await start(pipeline)
    added = await pipeline.ingest(출장, "출장.docx")
    building = await building_version(pipeline)
    rejecting = rejecting_embedder_for(pipeline.pool, [building.id], ErrorCode.EMBEDDING_REJECTED)
    vacation_job = await pipeline.claim()
    added_job = await pipeline.claim("worker-2")
    assert added_job.document_id == added.document_id

    # 넣은 문서의 작업을 먼저 끝낸다. 휴가가 먼저 끝나면 그 자리에서 버전이 물러나, 넣은 문서는
    # 만들던 버전에 실패를 남기지 않는다.
    await process_job(pipeline.deps(embedder_for=rejecting), added_job)
    await process_job(pipeline.deps(embedder_for=rejecting), vacation_job)

    current = await current_version(pipeline)
    assert current.id == pipeline.version.id
    state = await _state(pipeline, added.document_id, current)
    assert state is not None
    assert (state.status, state.error_code, state.chunk_count) == (
        IndexStateStatus.FAILED,
        ErrorCode.EMBEDDING_REJECTED,
        0,
    )
    untouched = await _state(pipeline, vacation, current)
    assert untouched is not None and untouched.status is IndexStateStatus.INDEXED

    result = await reingest_failed_documents(pipeline.unit_of_work, request_id=new_id(), now=NOW)

    assert result == FailedReingestion(reingested=1, remaining=0)
    assert "queued" in await pipeline.job_statuses(added.document_id)
    assert "queued" not in await pipeline.job_statuses(vacation)


async def test_모델을_바꾼_재색인이_현재_버전에_실패로_적혔던_문서의_지금_조각을_지우지_않는다(
    pipeline: Pipeline,
) -> None:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    # 다시 수집이 실패해 현재 버전에 실패로 적혔지만 지금 내용의 조각은 남은 문서를 만든다.
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(vacation)
        assert document is not None
        await transaction.index.save_state(
            IndexState(
                document_id=vacation,
                index_version_id=pipeline.version.id,
                status=IndexStateStatus.FAILED,
                chunk_count=1,
                built_content_hash=None,
                error_code=ErrorCode.EMBEDDING_REJECTED,
                updated_at=pipeline.clock[0],
            )
        )
    before = await pipeline.chunk_texts(vacation)
    await _change_model(pipeline)
    await start(pipeline)

    await _run_queued(pipeline, _rejecting_text(pipeline.pool, "연차"))

    assert (await current_version(pipeline)).id == pipeline.version.id
    assert await pipeline.chunk_texts(vacation) == before


async def test_재색인_도중에_내용을_고친_문서가_만드는_중인_버전에서만_거절되면_새_내용이_옮겨진다(
    pipeline: Pipeline,
) -> None:
    vacation, _ = await _two_documents(pipeline)
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    await pipeline.ingest(바뀐_휴가, "휴가.docx")
    building = await building_version(pipeline)

    def rejecting_new_text(version: IndexVersion) -> Embedder:
        inner = pipeline.pool(version)
        return _TextRejecting(inner, "반") if version.id == building.id else inner

    await _run_queued(pipeline, rejecting_new_text)

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    texts = await pipeline.chunk_texts(vacation, current)
    assert texts != [] and "반 년" in texts[0]
    assert await _old_settings(pipeline, vacation, current) == [True]


async def test_만드는_중인_버전에서_실패한_문서를_다시_맡으면_대기로_바뀌어_버전이_기다린다(
    pipeline: Pipeline,
) -> None:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    blank = await ingest_and_index(pipeline, 빈_글, "빈.docx")
    await _change_model(pipeline)
    await start(pipeline)
    building = await building_version(pipeline)
    first = await pipeline.claim()
    assert first.document_id == vacation
    await process_job(
        pipeline.deps(
            embedder_for=rejecting_embedder_for(
                pipeline.pool, [building.id], ErrorCode.EMBEDDING_REJECTED
            )
        ),
        first,
    )
    blank_job = await pipeline.claim("worker-2")
    assert blank_job.document_id == blank
    await pipeline.ingest(휴가, "휴가.docx")

    seen: list[tuple[bool, IndexStateStatus | None]] = []

    async def finish_blank_document() -> None:
        await process_job(pipeline.deps(), blank_job)
        # 여기서 단언하면 작업자가 예외를 삼키므로, 본 것을 모아 밖에서 단언한다.
        still_building = await version_of(pipeline, IndexVersionStatus.BUILDING) is not None
        state = await _state(pipeline, vacation, building)
        seen.append((still_building, None if state is None else state.status))

    await process_job(
        pipeline.deps(embedder_for=interrupting_embedder_for(pipeline.pool, finish_blank_document)),
        await pipeline.claim(),
    )
    await reflect(pipeline)

    # 다시 맡은 문서가 끝날 때까지 버전이 바뀌지 않는다.
    assert seen == [(True, IndexStateStatus.PENDING)]
    assert (await current_version(pipeline)).id == building.id


async def test_내용이_바뀐_뒤_재시도를_다_쓰면_이미_실패로_적힌_버전에_남은_조각도_지운다(
    pipeline: Pipeline,
) -> None:
    _, trip = await _reindexed_with_one_failure(pipeline)
    current = await current_version(pipeline)
    failed = await _state(pipeline, trip, current)
    assert failed is not None and failed.chunk_count > 0
    await pipeline.ingest(docx_bytes("제2조 출장", "출장비는 정액으로 정산한다."), "출장.docx")
    job = await pipeline.claim()

    flaky = FlakyUnitOfWork(pipeline.unit_of_work)
    await process_job(pipeline.deps(unit_of_work=flaky, retry=ONE_ATTEMPT), job)

    assert await pipeline.chunk_texts(trip, current) == []
    state = await _state(pipeline, trip, current)
    assert state is not None
    # 앞에 적힌 오류 코드와 때는 그대로고 남은 조각의 수만 고친다.
    assert (state.status, state.error_code, state.updated_at, state.chunk_count) == (
        IndexStateStatus.FAILED,
        failed.error_code,
        failed.updated_at,
        0,
    )


async def test_다시_수집이_일시_실패로_끝나도_지금_내용의_조각이_있으면_문서는_읽은_것이다(
    pipeline: Pipeline,
) -> None:
    vacation, _ = await _two_documents(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    await _fail_next_parse(pipeline, ErrorCode.PARSE_FAILED)
    await _run_queued(pipeline)
    before = await pipeline.chunk_texts(vacation, await current_version(pipeline))
    again = await pipeline.ingest(휴가, "휴가.docx")

    # 파싱을 마치기 전에 일시 실패로 끝나, 문서의 끝난 모양을 재시도 소진이 쓴다.
    await process_job(
        pipeline.deps(parse_runner=TransientFailingRunner(), retry=ONE_ATTEMPT),
        await pipeline.claim(),
    )

    assert again.action is IngestAction.REQUEUED
    current = await current_version(pipeline)
    assert await pipeline.chunk_texts(vacation, current) == before
    assert await _document_status(pipeline, vacation) is DocumentStatus.PARSED


async def test_암호가_걸린_것으로_다시_읽힌_문서는_살아_있는_버전마다_조각이_지워진다(
    pipeline: Pipeline,
) -> None:
    vacation, _ = await _two_documents(pipeline)
    await set_chunk_tokens(pipeline)
    await start(pipeline)

    await index_document(
        pipeline.deps(parse_runner=FailingRunner(ErrorCode.ENCRYPTED_DOCUMENT)),
        await pipeline.claim(),
    )
    await _run_queued(pipeline)

    assert await pipeline.chunk_texts(vacation) == []
    assert await pipeline.chunk_texts(vacation, await current_version(pipeline)) == []
    assert await _document_status(pipeline, vacation) is DocumentStatus.SKIPPED


async def test_낱말만_다시_뽑는_재색인은_옛_설정의_조각을_지닌_문서를_청킹부터_다시_한다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    vacation, trip = await _reindexed_with_one_failure(pipeline)
    monkeypatch.setattr(index_elements, "KEYWORD_RULES_VERSION", "2")
    started = await start(pipeline)
    embeddings = pipeline.stub.count(EMBEDDINGS)

    await _run_queued(pipeline)

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    assert await _old_settings(pipeline, trip, current) == [False]
    assert await _old_settings(pipeline, vacation, current) == [False]
    # 현재 버전과 만드는 중인 버전 모두 옛 설정의 조각을 지닌 출장만 임베딩한다. 휴가는 현재 버전이
    # 이미 맞게 만들어져 있고, 만드는 중인 버전은 낱말만 바꾼다.
    assert pipeline.stub.count(EMBEDDINGS) == embeddings + 2


async def test_지웠다_복구해도_옛_설정의_표시는_조각을_따라간다(pipeline: Pipeline) -> None:
    _, trip = await _reindexed_with_one_failure(pipeline)

    await pipeline.delete("출장.docx")
    restored = await pipeline.ingest(출장, "출장.docx")

    assert restored.action is IngestAction.RESTORED
    current = await current_version(pipeline)
    assert await _old_settings(pipeline, trip, current) == [True]


async def test_그룹을_옮겨도_옛_설정의_표시는_조각을_따라간다(pipeline: Pipeline) -> None:
    moved = await pipeline.add_group("팀B")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(pipeline.knowledge_base.id, moved.id)
    _, trip = await _reindexed_with_one_failure(pipeline)

    await pipeline.ingest(출장, "출장.docx", group=moved.id)

    current = await current_version(pipeline)
    assert await _old_settings(pipeline, trip, current) == [True]


async def test_파일을_읽지_못한_문서를_지웠다_복구하면_다시_처리해_실패가_다시_적힌다(
    pipeline: Pipeline,
) -> None:
    vacation, _ = await _two_documents(pipeline)
    before = await pipeline.chunk_texts(vacation)
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    await _fail_next_parse(pipeline, ErrorCode.PARSE_FAILED)
    await _run_queued(pipeline)

    await pipeline.delete("휴가.docx")
    restored = await pipeline.ingest(휴가, "휴가.docx")
    current = await current_version(pipeline)

    # 조각은 바로 돌아오고, 앞서 실패한 문서라 작업도 넣는다.
    assert restored.action is IngestAction.RESTORED
    assert restored.job_id is not None
    assert await pipeline.chunk_texts(vacation, current) == before
    await _fail_next_parse(pipeline, ErrorCode.PARSE_FAILED)
    assert await _document_status(pipeline, vacation) is DocumentStatus.FAILED
    assert await pipeline.chunk_texts(vacation, current) == before
