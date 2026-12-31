"""재색인 기록: 시작할 때 까닭을, 끝날 때 결과와 새 조각을 만들지 못한 문서의 수를 버전에 남긴다
(qdrant-search 티켓 03, 명세 "재색인 기록과 새 조각을 만들지 못한 문서").

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 돈다. 임베딩 서버만
`TeiStub`이다. 실패는 임베더가 정한 글을 거부하거나, 임베딩 서버가 503을 내거나, 파싱 실행기가
실패해 만든다.
"""

from collections.abc import Sequence
from dataclasses import fields
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import FailingRunner
from tests.support.pipeline import BACKOFF_BASE_SECONDS, Pipeline
from tests.support.reindex import (
    building_version,
    current_version,
    index_all_queued,
    ingest_and_index,
    set_chunk_tokens,
    start,
    versions_of,
)

from rag_engine.app.index_document import index_document
from rag_engine.app.reindex_record import changed_chunking_fields, failure_totals
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import (
    ChunkingConfig,
    ChunkingField,
    FailureTally,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    ReindexOutcome,
    ReindexReason,
    ReindexResult,
)
from rag_engine.domain.errors import ErrorCode, PermanentFailure
from rag_engine.domain.ports import Embedder, EmbedderFor
from rag_engine.worker.processing import process_job

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

EMBEDDINGS = "/v1/embeddings"
휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
바뀐_휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 반 년 뒤부터 발생한다.")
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


async def _run_queued(pipeline: Pipeline, embedder_for: EmbedderFor | None = None) -> None:
    async with pipeline.engine.connect() as connection:
        queued = (
            await connection.execute(sa.text("SELECT count(*) FROM jobs WHERE status = 'queued'"))
        ).scalar_one()
    for _ in range(queued):
        await process_job(pipeline.deps(embedder_for=embedder_for), await pipeline.claim())
    await reflect(pipeline)


async def _version(pipeline: Pipeline, version_id: UUID) -> IndexVersion:
    (found,) = [v for v in await versions_of(pipeline) if v.id == version_id]
    return found


def _result(version: IndexVersion) -> ReindexResult:
    assert version.reindex_result is not None
    return version.reindex_result


def _counts(result: ReindexResult) -> tuple[ReindexOutcome, int, int, ErrorCode | None]:
    return (
        result.outcome,
        result.failed_searchable,
        result.failed_missing,
        result.top_failure_code,
    )


def test_바뀐_청킹_칸의_이름은_청킹_설정의_칸을_빠짐없이_가진다() -> None:
    # 청킹 설정에 칸이 늘면 이 시험이 빨개져, 기록과 화면의 글도 같이 늘리게 한다.
    assert {field.name for field in fields(ChunkingConfig)} == {
        field.value for field in ChunkingField
    }


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        (ChunkingConfig("structure_first", 512, 64), ()),
        (ChunkingConfig("structure_first", 256, 64), (ChunkingField.MAX_TOKENS,)),
        (ChunkingConfig("structure_first", 512, 0), (ChunkingField.OVERLAP_TOKENS,)),
        (
            ChunkingConfig("semantic", 256, 0),
            (ChunkingField.STRATEGY, ChunkingField.MAX_TOKENS, ChunkingField.OVERLAP_TOKENS),
        ),
    ],
)
def test_바뀐_청킹_칸만_선언_순서로_낸다(
    after: ChunkingConfig, expected: tuple[ChunkingField, ...]
) -> None:
    before = ChunkingConfig("structure_first", 512, 64)

    assert changed_chunking_fields(before, after) == expected


def test_가장_많은_오류_코드는_검색되는_것과_빠진_것을_합쳐_센다() -> None:
    totals = failure_totals(
        [
            FailureTally(ErrorCode.EMBEDDING_REJECTED, searchable=True, count=2),
            FailureTally(ErrorCode.PARSE_FAILED, searchable=True, count=2),
            FailureTally(ErrorCode.PARSE_FAILED, searchable=False, count=1),
        ]
    )

    assert (totals.searchable, totals.missing, totals.top_code) == (4, 1, ErrorCode.PARSE_FAILED)


def test_가장_많은_오류_코드의_수가_같으면_코드_이름이_앞선_것이다() -> None:
    # 이름이 뒤인 코드를 먼저 주어, 받은 차례로 고르면 빨개지게 한다.
    totals = failure_totals(
        [
            FailureTally(ErrorCode.PARSE_FAILED, searchable=True, count=1),
            FailureTally(ErrorCode.EMBEDDING_REJECTED, searchable=False, count=1),
        ]
    )

    assert totals.top_code is ErrorCode.EMBEDDING_REJECTED


def test_실패가_없으면_수는_0이고_오류_코드가_없다() -> None:
    totals = failure_totals([])

    assert (totals.searchable, totals.missing, totals.top_code) == (0, 0, None)


async def test_재색인을_시작하면_까닭과_바뀐_청킹_칸을_적고_끝나기_전에는_결과가_없다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    first = await current_version(pipeline)
    await set_chunk_tokens(pipeline)

    await start(pipeline)

    building = await building_version(pipeline)
    assert building.reindex_reasons == (ReindexReason.CHUNKING_SETTINGS_CHANGED,)
    assert building.changed_chunking == (ChunkingField.MAX_TOKENS, ChunkingField.OVERLAP_TOKENS)
    assert building.reindex_result is None
    # 첫 색인은 재색인이 아니라 기록이 없다.
    assert (first.reindex_reasons, first.changed_chunking, first.reindex_result) == (
        None,
        None,
        None,
    )


async def test_바뀐_것_없이_시작한_재색인은_까닭과_바뀐_칸이_빈_목록이다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")

    started = await start(pipeline)

    version = await _version(pipeline, started.index_version_id)
    assert version.reindex_reasons == ()
    assert version.changed_chunking == ()


async def test_문서가_없는_지식베이스의_재색인은_시작과_함께_실패_없는_결과를_적는다(
    pipeline: Pipeline,
) -> None:
    started = await start(pipeline)

    version = await _version(pipeline, started.index_version_id)
    assert version.status is IndexVersionStatus.CURRENT
    assert _counts(_result(version)) == (ReindexOutcome.SWITCHED, 0, 0, None)


async def test_새_색인으로_바뀌면_검색되는_실패와_빠진_실패를_나눠_적는다(
    pipeline: Pipeline,
) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    # 비품은 첫 색인부터 실패해 옛 조각이 없다.
    await pipeline.ingest(비품, "비품.docx")
    await _run_queued(pipeline, _rejecting(pipeline, "비품"))
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)

    await _run_queued(pipeline, _rejecting(pipeline, "출장", "비품"))

    version = await _version(pipeline, started.index_version_id)
    assert version.status is IndexVersionStatus.CURRENT
    assert _counts(_result(version)) == (
        ReindexOutcome.SWITCHED,
        1,
        1,
        ErrorCode.EMBEDDING_REJECTED,
    )


async def test_모두_성공하면_실패의_수가_0이고_오류_코드가_없다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)

    await index_all_queued(pipeline)
    await reflect(pipeline)

    version = await _version(pipeline, started.index_version_id)
    assert _counts(_result(version)) == (ReindexOutcome.SWITCHED, 0, 0, None)


async def test_모두_실패해_옛_색인을_두면_물린_버전에_그_결과를_적는다(
    pipeline: Pipeline,
) -> None:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    pipeline.stub.fail(EMBEDDINGS, 503)

    for _ in range(2):
        await process_job(pipeline.deps(retry=ONE_ATTEMPT), await pipeline.claim())

    version = await _version(pipeline, started.index_version_id)
    assert version.status is IndexVersionStatus.RETIRED
    async with pipeline.unit_of_work.begin() as transaction:
        state = await transaction.index.get_state(vacation, version.id)
    assert state is not None and state.status is IndexStateStatus.FAILED
    assert _counts(_result(version)) == (ReindexOutcome.KEPT, 2, 0, state.error_code)


async def test_도중에_성공했다가_다시_수집해_실패한_문서는_세지_않는다(
    pipeline: Pipeline,
) -> None:
    vacation = await ingest_and_index(pipeline, 휴가, "휴가.docx")
    await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    first = await pipeline.claim()
    assert first.document_id == vacation
    await index_document(pipeline.deps(), first)
    # 출장의 작업은 쥐고만 있어 버전이 아직 바뀌지 않는다. 그사이 휴가를 고쳤다가 되돌려 다시
    # 수집하고, 그 작업을 파싱 실패로 끝낸다. 되돌린 내용의 새 설정 조각은 남는다.
    held = await pipeline.claim("worker-2")
    await pipeline.ingest(바뀐_휴가, "휴가.docx")
    await pipeline.ingest(휴가, "휴가.docx")
    again = await pipeline.claim("worker-3")
    assert again.document_id == vacation
    with pytest.raises(PermanentFailure) as failed:
        await index_document(
            pipeline.deps(parse_runner=FailingRunner(ErrorCode.PARSE_FAILED)), again
        )
    assert failed.value.code is ErrorCode.PARSE_FAILED
    async with pipeline.unit_of_work.begin() as transaction:
        state = await transaction.index.get_state(vacation, started.index_version_id)
    assert state is not None and state.status is IndexStateStatus.FAILED
    assert state.chunk_count > 0

    await process_job(pipeline.deps(embedder_for=_rejecting(pipeline, "출장")), held)
    await reflect(pipeline)

    version = await _version(pipeline, started.index_version_id)
    assert version.status is IndexVersionStatus.CURRENT
    assert _counts(_result(version)) == (
        ReindexOutcome.SWITCHED,
        1,
        0,
        ErrorCode.EMBEDDING_REJECTED,
    )


async def test_끝난_뒤에_다시_수집해_성공해도_기록은_그대로다(pipeline: Pipeline) -> None:
    await ingest_and_index(pipeline, 휴가, "휴가.docx")
    trip = await ingest_and_index(pipeline, 출장, "출장.docx")
    await set_chunk_tokens(pipeline)
    started = await start(pipeline)
    await _run_queued(pipeline, _rejecting(pipeline, "출장"))
    before = await _version(pipeline, started.index_version_id)

    await pipeline.ingest(출장, "출장.docx")
    await _run_queued(pipeline)

    async with pipeline.unit_of_work.begin() as transaction:
        state = await transaction.index.get_state(trip, started.index_version_id)
    assert state is not None and state.status is IndexStateStatus.INDEXED
    after = await _version(pipeline, started.index_version_id)
    assert after.reindex_result == before.reindex_result
    assert _counts(_result(after)) == (
        ReindexOutcome.SWITCHED,
        1,
        0,
        ErrorCode.EMBEDDING_REJECTED,
    )
