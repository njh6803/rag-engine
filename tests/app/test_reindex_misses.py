"""재색인에서 새 조각을 만들지 못한 문서의 목록(`reindex_misses`)과 마지막 재색인을 고르는 차례
(qdrant-search 티켓 04, 명세 "재색인 기록과 새 조각을 만들지 못한 문서").

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 돈다. 임베딩 서버만
`TeiStub`이다. 실패는 임베더가 정한 글을 거부하거나, 임베딩 서버가 503을 내거나, 파싱 실행기가
실패해 만든다.
"""

from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import (
    RETENTION_DAYS,
    delete_source_and_drain,
    ingest_into,
    push_source,
    run_cleanup_at,
)
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import FailingRunner
from tests.support.pipeline import BACKOFF_BASE_SECONDS, DIMENSIONS, Pipeline, stub_client_for
from tests.support.reindex import (
    current_version,
    ingest_and_index,
    set_chunk_tokens,
    start,
)

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.adapters.tei import TeiEmbedderPool
from rag_engine.app.admin_knowledge_bases import get_knowledge_base_detail
from rag_engine.app.admin_queries import get_document_report
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.reindex import ReindexStarted, start_reindex
from rag_engine.app.reingest_document import reingest_document
from rag_engine.app.remove_knowledge_base_group import remove_knowledge_base_group
from rag_engine.app.restore_document import restore_document
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import DocumentNotice, IndexVersion, IndexVersionStatus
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
빈_휴가 = docx_bytes("")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")
비품 = docx_bytes("제3조 비품", "비품은 부서마다 신청한다.")
ONE_ATTEMPT = RetryPolicy(max_attempts=1, backoff_base_seconds=BACKOFF_BASE_SECONDS)


class _Rejecting:
    """정한 말 가운데 하나가 든 글의 임베딩만 영구 실패로 거부한다."""

    def __init__(self, inner: Embedder, words: Sequence[str]) -> None:
        self._inner = inner
        self._words = words

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        if any(word in text for word in self._words for text in texts):
            raise PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "시험용 영구 실패")
        return await self._inner.embed(texts)

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return await self._inner.count_tokens(texts)

    async def special_token_count(self) -> int:
        return await self._inner.special_token_count()

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        return await self._inner.token_spans(text)


def _rejecting(pipeline: Pipeline, *words: str) -> EmbedderFor:
    def make(version: IndexVersion) -> Embedder:
        return _Rejecting(pipeline.pool(version), words)

    return make


async def _run_queued(pipeline: Pipeline, *rejected_words: str) -> None:
    async with pipeline.engine.connect() as connection:
        queued = (
            await connection.execute(sa.text("SELECT count(*) FROM jobs WHERE status = 'queued'"))
        ).scalar_one()
    embedder_for = _rejecting(pipeline, *rejected_words)
    for _ in range(queued):
        await process_job(pipeline.deps(embedder_for=embedder_for), await pipeline.claim())
    await reflect(pipeline)


async def _change_model(pipeline: Pipeline) -> None:
    """지식베이스의 임베딩 모델을 바꾸고 임베딩 서버를 새 모델로 다시 띄운 것처럼 만든다."""
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET embedding_model = :model"), {"model": NEW_MODEL}
        )
    pipeline.stub.model_id = NEW_MODEL
    pipeline.stub.dimensions = DIMENSIONS
    await pipeline.pool.aclose()
    pipeline.pool = TeiEmbedderPool(stub_client_for(pipeline.stub), batch_size=32)


async def _reindex_rejecting(pipeline: Pipeline, *words: str) -> ReindexStarted:
    """청킹 크기를 바꾼 재색인을 끝까지 돌린다. 정한 말이 든 문서는 임베딩이 거부된다."""
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    await _run_queued(pipeline, *words)
    return started


async def _misses(pipeline: Pipeline) -> tuple[int, int, int]:
    """지식베이스 하나의 조회가 내는 검색되는 수, 검색되지 않는 수, 그 가운데 모델 때문인 수."""
    detail = await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, pipeline.knowledge_base.id
    )
    misses = detail.reindex_misses
    return (misses.searchable, misses.missing, misses.missing_by_model)


async def _rows(pipeline: Pipeline) -> set[tuple[UUID, UUID, bool]]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT document_id, index_version_id, by_model FROM reindex_misses")
        )
        return {(row[0], row[1], row[2]) for row in rows}


async def test_새_색인으로_바뀌면_새_조각을_만들지_못한_문서를_적고_나눠_센다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    trip = await ingest_and_index(pipeline, 출장, "출장.docx")
    # 비품은 첫 색인부터 실패해 옮겨 올 조각이 없다.
    supplies = (await pipeline.ingest(비품, "비품.docx")).document_id
    await _run_queued(pipeline, "비품")
    assert await _misses(pipeline) == (0, 0, 0)

    started = await _reindex_rejecting(pipeline, "출장", "비품")

    assert await _rows(pipeline) == {
        (trip, started.index_version_id, False),
        (supplies, started.index_version_id, False),
    }
    assert await _misses(pipeline) == (1, 1, 0)


async def test_모델을_바꾼_재색인은_옛_조각이_있던_문서만_모델_때문이라고_적는다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    trip = await ingest_and_index(pipeline, 출장, "출장.docx")
    supplies = (await pipeline.ingest(비품, "비품.docx")).document_id
    await _run_queued(pipeline, "비품")
    await _change_model(pipeline)
    started = await start(pipeline)

    await _run_queued(pipeline, "출장", "비품")

    assert await _rows(pipeline) == {
        (trip, started.index_version_id, True),
        (supplies, started.index_version_id, False),
    }
    assert await _misses(pipeline) == (0, 2, 1)


async def test_재색인_뒤에_내용이_바뀌어_또_실패한_문서는_모델_때문으로_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _change_model(pipeline)
    await start(pipeline)
    await _run_queued(pipeline, "휴가")
    assert await _misses(pipeline) == (0, 1, 1)

    await pipeline.ingest(바뀐_휴가, "휴가.docx")
    await _run_queued(pipeline, "휴가")

    assert await _misses(pipeline) == (0, 1, 0), "내용이 바뀌면 모델 때문이 아니다"


async def test_바꾸지_않고_물리면_적지_않는다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    await start(pipeline)
    pipeline.stub.fail(EMBEDDINGS, 503)

    for _ in range(2):
        await process_job(pipeline.deps(retry=ONE_ATTEMPT), await pipeline.claim())

    assert await _rows(pipeline) == set()
    assert await _misses(pipeline) == (0, 0, 0)


async def test_재색인이_끝난_뒤에_새로_실패한_문서는_세지_않는다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _reindex_rejecting(pipeline, "출장")
    before = await _misses(pipeline)

    # 처음 들어온 문서와, 재색인에서 성공했던 문서가 뒤에 실패한다.
    await pipeline.ingest(비품, "비품.docx")
    await pipeline.ingest(바뀐_휴가, "휴가.docx")
    await _run_queued(pipeline, "비품", "휴가")

    assert before == (1, 0, 0)
    assert await _misses(pipeline) == (1, 0, 0)


async def test_다시_수집하는_동안_줄었다가_또_실패하면_돌아온다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _reindex_rejecting(pipeline, "출장")
    await pipeline.ingest(출장, "출장.docx")
    job = await pipeline.claim()
    # 작업자가 문서를 맡으면 앞의 실패 상태를 지우므로, 임베딩 서버가 잠깐 멈춘 시도 뒤에는 실패가
    # 아니다.
    pipeline.stub.fail(EMBEDDINGS, 503)

    await process_job(pipeline.deps(), job)

    assert await _misses(pipeline) == (0, 0, 0)
    assert len(await _rows(pipeline)) == 1

    pipeline.stub.forced_statuses.clear()
    # 다시 시도할 작업은 백오프가 지난 뒤에 꺼내진다. 더 늦게 꺼내면 작업 담당 기록이 끝난 앞의
    # 작업이 먼저 나온다.
    again = await pipeline.claim(later=BACKOFF_BASE_SECONDS * 2)
    await process_job(pipeline.deps(embedder_for=_rejecting(pipeline, "출장")), again)

    assert await _misses(pipeline) == (1, 0, 0)


async def test_다시_성공한_문서는_목록에서_빠지고_모두_성공하면_0이다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    supplies = await ingest_and_index(pipeline, 비품, "비품.docx")
    started = await _reindex_rejecting(pipeline, "출장", "비품")
    assert await _misses(pipeline) == (2, 0, 0)

    await pipeline.ingest(출장, "출장.docx")
    await _run_queued(pipeline)

    assert await _rows(pipeline) == {(supplies, started.index_version_id, False)}
    assert await _misses(pipeline) == (1, 0, 0)

    await pipeline.ingest(비품, "비품.docx")
    await _run_queued(pipeline)

    assert await _rows(pipeline) == set()


async def test_건너뜀으로_끝난_문서는_목록에서_뺀다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _reindex_rejecting(pipeline, "휴가")

    await pipeline.ingest(빈_휴가, "휴가.docx")
    await _run_queued(pipeline)

    assert await _rows(pipeline) == set()
    assert await _misses(pipeline) == (0, 0, 0)


async def test_지웠다가_복구해_또_실패한_문서는_다시_센다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    trip = await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    await process_job(pipeline.deps(), await pipeline.claim())
    # 파일을 읽지 못한 문서는 복구하면 작업이 들어가 다시 읽는다.
    unreadable = pipeline.deps(parse_runner=FailingRunner(ErrorCode.PARSE_FAILED))
    await process_job(unreadable, await pipeline.claim())
    await reflect(pipeline)
    assert await _misses(pipeline) == (1, 0, 0)

    await pipeline.delete("출장.docx")

    assert await _misses(pipeline) == (0, 0, 0)
    assert await _rows(pipeline) == {(trip, started.index_version_id, False)}

    await restore_document(pipeline.unit_of_work, trip, request_id=new_id(), now=NOW)

    # 복구는 보관한 조각을 되돌려 `indexed`로 적는다. 다시 읽기 전까지는 실패가 아니라 세지 않는다.
    assert await _misses(pipeline) == (0, 0, 0), "실패가 아닌 문서는 세지 않는다"

    await process_job(unreadable, await pipeline.claim())

    assert await _misses(pipeline) == (1, 0, 0)


async def test_옛_설정의_조각으로_검색되던_문서를_복구해_또_실패하면_다시_센다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    trip = await ingest_and_index(pipeline, 출장, "출장.docx")
    started = await _reindex_rejecting(pipeline, "출장")
    assert await _misses(pipeline) == (1, 0, 0)
    await pipeline.delete("출장.docx")
    await restore_document(pipeline.unit_of_work, trip, request_id=new_id(), now=NOW)
    # 옛 설정의 조각이 돌아온 문서는 '대기'로 적히고 작업이 들어가, 다시 만들기 전에는 세지 않는다.
    assert await _misses(pipeline) == (0, 0, 0)

    await _run_queued(pipeline, "출장")

    assert await _rows(pipeline) == {(trip, started.index_version_id, False)}
    assert await _misses(pipeline) == (1, 0, 0)


async def test_지식베이스에서_빠진_문서는_세지_않고_줄은_둔다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _reindex_rejecting(pipeline, "출장")
    rows = await _rows(pipeline)

    await remove_knowledge_base_group(
        pipeline.unit_of_work,
        pipeline.knowledge_base.id,
        pipeline.group.id,
        request_id=new_id(),
        now=NOW,
    )

    assert await _misses(pipeline) == (0, 0, 0)
    assert await _rows(pipeline) == rows


async def test_버전이_물러나면_그_버전의_목록을_모두_지운다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    first = await _reindex_rejecting(pipeline, "출장")
    assert {row[1] for row in await _rows(pipeline)} == {first.index_version_id}

    await start(pipeline)
    await _run_queued(pipeline)

    assert await _rows(pipeline) == set()


async def test_지식베이스를_지우면_그_버전들의_목록도_지운다(pipeline: Pipeline) -> None:
    # 기본 지식베이스는 지울 수 없어 하나를 더 두고 그것을 다시 색인한다.
    other, _ = await pipeline.add_knowledge_base("새", pipeline.group)
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    await start_at(pipeline, timedelta(), other.id)
    await _run_queued(pipeline, "출장")
    assert await _rows(pipeline) != set()

    await delete_knowledge_base(pipeline.unit_of_work, other.id, request_id=new_id(), now=NOW)

    assert await _rows(pipeline) == set()


async def test_지운_원천의_문서는_세지_않는다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _reindex_rejecting(pipeline, "출장")

    # 원천 삭제는 지움 표시를 먼저 세우고 문서는 작업이 뒤에 지운다.
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE sources SET deleted_at = now()"))

    assert await _misses(pipeline) == (0, 0, 0), "지운 원천의 문서는 세지 않는다"


async def test_버전의_행이_지워지면_목록의_줄도_함께_지워진다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    started = await _reindex_rejecting(pipeline, "출장")
    other = await pipeline.add_building_version()
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE reindex_misses SET index_version_id = :other"), {"other": other.id}
        )
        await connection.execute(
            sa.text("DELETE FROM index_versions WHERE id = :other"), {"other": other.id}
        )

    assert await _rows(pipeline) == set()
    assert (await current_version(pipeline)).id == started.index_version_id


async def test_문서의_행이_지워지면_목록의_줄도_함께_지워진다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    source = await push_source(pipeline, "crm")
    await ingest_into(pipeline, source, "출장.docx")
    await _run_queued(pipeline)
    await _reindex_rejecting(pipeline, "출장")
    await delete_source_and_drain(pipeline, source)
    assert len(await _rows(pipeline)) == 1

    # 문서의 행은 지운 원천을 보관 기간 뒤에 정리할 때 지워진다. 지운 문서의 정리는 행을 남긴다.
    await run_cleanup_at(pipeline, days_later=RETENTION_DAYS + 1)

    assert await _rows(pipeline) == set()


async def test_마지막_재색인은_요청_시각이_아니라_버전을_만든_차례로_고른다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    # 작업은 넣은 시각 뒤에만 꺼내지므로 작업자의 시계를 두 요청 시각보다 뒤에 둔다.
    pipeline.clock[0] = NOW + timedelta(hours=1)
    await start_at(pipeline, timedelta(minutes=2))
    await _run_queued(pipeline)
    # 뒤에 만든 재색인이 더 앞선 요청 시각을 가진다. 요청 시각은 지식베이스를 잠그기 전에 받는다.
    later = await start_at(pipeline, timedelta(minutes=1))
    await _run_queued(pipeline)

    detail = await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, pipeline.knowledge_base.id
    )

    assert detail.report.last_reindex is not None
    assert detail.report.last_reindex.id == later.index_version_id
    assert detail.report.last_reindex.status is IndexVersionStatus.CURRENT


async def start_at(
    pipeline: Pipeline, after: timedelta, knowledge_base_id: UUID | None = None
) -> ReindexStarted:
    return await start_reindex(
        pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        knowledge_base_id or pipeline.knowledge_base.id,
        request_id=new_id(),
        now=NOW + after,
    )


async def _line(pipeline: Pipeline, document_id: UUID) -> tuple[DocumentNotice | None, list[bool]]:
    """문서 화면이 읽는 한 줄과, 지식베이스마다의 `missing_by_model`."""
    report = await get_document_report(pipeline.unit_of_work, document_id)
    return (report.notice, [index.missing_by_model for index in report.indexes])


async def test_문서_조회는_모델_때문에_빠진_지식베이스를_내고_다시_성공하면_없앤다(
    pipeline: Pipeline,
) -> None:
    kept = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    missed = await ingest_and_index(pipeline, 출장, "출장.docx")
    await _change_model(pipeline)
    await start(pipeline)
    await _run_queued(pipeline, "출장")

    assert await _line(pipeline, kept) == (None, [False])
    assert await _line(pipeline, missed) == (DocumentNotice.NOT_SEARCHABLE, [True])

    await reingest_document(pipeline.unit_of_work, missed, request_id=new_id(), now=NOW)
    await _run_queued(pipeline)

    assert await _line(pipeline, missed) == (None, [False])


async def test_문서_조회는_내용이_바뀌어_또_실패한_문서를_모델_때문이라고_하지_않는다(
    pipeline: Pipeline,
) -> None:
    document = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    # 모두 실패하면 새 색인으로 바뀌지 않으므로, 성공하는 문서를 하나 둔다.
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await _change_model(pipeline)
    await start(pipeline)
    await _run_queued(pipeline, "휴가")
    assert await _line(pipeline, document) == (DocumentNotice.NOT_SEARCHABLE, [True])

    await pipeline.ingest(바뀐_휴가, "휴가.docx")
    await _run_queued(pipeline, "휴가")

    assert await _line(pipeline, document) == (DocumentNotice.NOT_SEARCHABLE, [False])
