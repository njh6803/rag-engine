"""지식베이스 하나에 질의를 하나씩 재는 평가 유스케이스(eval-screen 티켓 02, 명세 "평가 실행").

실제 테스트 PostgreSQL 위에서 수집과 색인을 실제 유스케이스로 하고 `Evaluator`를 부른다. 임베딩
서버는 `TeiStub`이고 리랭커는 점수를 정해 주는 가짜다. 질의 전부를 도는 명령줄 도구의 길은
`tests/tools/test_search_eval_*.py`가 본다.

`NOTHING_PASSES` 필터는 후보를 하나도 남기지 않는다. 그러면 놓친 까닭이 색인의 조각 목록만으로
갈려(닿는 조각이 있으면 `not_in_candidates`, 없으면 `no_matching_chunk`), 읽어 둔 조각이 낡았는지가
결과에 드러난다.
"""

import asyncio
import threading
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pipeline import Pipeline

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.document_store import PostgresDocumentStore
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.app import eval_run
from rag_engine.app.eval_misses import MissCause
from rag_engine.app.eval_run import (
    EvalRunDeps,
    EvalRunError,
    EvaluationIndex,
    Evaluator,
    IndexVersionChanged,
    Measurement,
    PreparedQuery,
    open_evaluator,
)
from rag_engine.app.eval_stages import Stage
from rag_engine.app.index_document import index_document
from rag_engine.domain.entities import (
    CandidateScan,
    DiagnosedHit,
    DocumentContent,
    Source,
    SourceKind,
    StoredChunk,
)
from rag_engine.domain.errors import ErrorCode, PermanentFailure, TransientFailure
from rag_engine.domain.eval_set import (
    EvalFilter,
    EvalQuery,
    EvidenceItem,
    Expectation,
    PageEvidence,
    PassageEvidence,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Embedder, KeywordTokenizer, Reranker

# 검색과 평가가 Qdrant의 사본을 읽는다. `copy_world`가 `pipeline`에 진짜 사본을 끼운다
# (qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

KEY = "규정.pdf"
LEAVE = "annual leave is granted after one year"
TRAVEL = "business travel lodging is paid at cost"
NOTHING_PASSES = EvalFilter(
    groups=None, updated_after=datetime(2100, 1, 1, tzinfo=UTC), updated_before=None
)


class _ScoreByLength:
    """글이 길수록 점수가 높은 가짜 리랭커. 순서가 합친 순위와 갈릴 수 있게 한다."""

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        del query
        return [float(len(text)) for text in texts]


class _ActsWhileRanking:
    """리랭크하는 동안 정해 둔 일을 하는 가짜 리랭커다. 점수는 모두 같다."""

    def __init__(self, act: Callable[[], Awaitable[None]]) -> None:
        self.act = act

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        del query
        await self.act()
        return [1.0] * len(texts)


class _Failing:
    """임베딩과 리랭크를 부르면 정해 둔 실패를 올리는 가짜다. 청킹이 쓰는 토큰 세기는 `tokens`를
    주면 그 임베더에 넘긴다."""

    def __init__(self, failure: Exception, tokens: Embedder | None = None) -> None:
        self.failure = failure
        self.tokens = tokens

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        raise self.failure

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        raise self.failure

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        assert self.tokens is not None
        return await self.tokens.count_tokens(texts)

    async def special_token_count(self) -> int:
        assert self.tokens is not None
        return await self.tokens.special_token_count()

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        assert self.tokens is not None
        return await self.tokens.token_spans(text)


def _pdf(*pages: str) -> bytes:
    return pdf_bytes([PdfPage(text_block(line)) for line in pages])


async def _index(
    pipeline: Pipeline, data: bytes, key: str = KEY, *, group: UUID | None = None
) -> None:
    await pipeline.ingest(data, key, group=group)
    await index_document(pipeline.deps(), await pipeline.claim())


def _deps(pipeline: Pipeline, tokenize: KeywordTokenizer = tokenize_keywords) -> EvalRunDeps:
    return EvalRunDeps(
        unit_of_work=pipeline.unit_of_work,
        embedder_for=pipeline.pool,
        tokenize_keywords=tokenize,
        search_copy=pipeline.search_copy,
    )


async def _evaluator(
    pipeline: Pipeline,
    knowledge_base_id: UUID | None = None,
    *,
    reranker: Reranker | None = None,
    tokenize: KeywordTokenizer = tokenize_keywords,
) -> Evaluator:
    await reflect(pipeline)
    return await open_evaluator(
        _deps(pipeline, tokenize),
        knowledge_base_id or pipeline.knowledge_base.id,
        candidates=50,
        reranker=reranker,
    )


async def _measure(
    evaluator: Evaluator,
    *evidence: Expectation,
    query: str = LEAVE,
    query_filter: EvalFilter | None = None,
) -> Measurement:
    return await evaluator.measure(
        "human", EvidenceItem("q1", evidence, ()), EvalQuery("q1", query, query_filter)
    )


async def _chunk_count(pipeline: Pipeline) -> int:
    async with pipeline.engine.connect() as connection:
        return (await connection.execute(sa.text("SELECT count(*) FROM chunks"))).scalar_one()


def _a_day_later(pipeline: Pipeline) -> None:
    """파싱한 때와 색인 상태의 고친 때는 이 시계로 적힌다. 실제처럼 다음 색인은 뒤의 시각이다."""
    pipeline.clock[0] += timedelta(days=1)


def _page(page: int, *, source: str = "default", key: str = KEY) -> PageEvidence:
    return PageEvidence(source=source, document=key, page=page)


def _cause(measured: Measurement) -> MissCause | None:
    return None if measured.outcome.miss is None else measured.outcome.miss.cause


async def test_받은_지식베이스에_든_문서에서만_찾는다(pipeline: Pipeline) -> None:
    personnel = await pipeline.add_group("인사")
    other, _ = await pipeline.add_knowledge_base("other", personnel)
    await _index(pipeline, docx_bytes("휴가", LEAVE), "default.docx")
    await _index(pipeline, docx_bytes("휴가", LEAVE), "personnel.docx", group=personnel.id)

    in_default = await _measure(await _evaluator(pipeline))
    in_other = await _measure(await _evaluator(pipeline, other.id))

    assert {hit.hit.key for hit in in_default.ranked.rankings[Stage.VECTOR]} == {"default.docx"}
    assert {hit.hit.key for hit in in_other.ranked.rankings[Stage.VECTOR]} == {"personnel.docx"}


async def test_질의_하나의_결과는_네_단계의_순위와_점수를_든다(pipeline: Pipeline) -> None:
    await _index(pipeline, docx_bytes("휴가", LEAVE), "leave.docx")
    await _index(pipeline, docx_bytes("출장", TRAVEL), "travel.docx")

    measured = await _measure(await _evaluator(pipeline, reranker=_ScoreByLength()))

    rankings = measured.ranked.rankings
    assert list(rankings) == [Stage.VECTOR, Stage.KEYWORD, Stage.FUSED, Stage.RERANK]
    assert [hit.hit.key for hit in rankings[Stage.VECTOR]] == ["leave.docx", "travel.docx"]
    vector_scores = [hit.vector_score for hit in rankings[Stage.VECTOR]]
    assert all(score is not None and -1.0 <= score <= 1.0 + 1e-6 for score in vector_scores)
    assert vector_scores == sorted(vector_scores, key=lambda score: score or 0.0, reverse=True)
    keyword_scores = [hit.keyword_score for hit in rankings[Stage.KEYWORD]]
    assert keyword_scores and all(score is not None and score > 0 for score in keyword_scores)
    assert all(hit.hit.rrf_score > 0 for hit in rankings[Stage.FUSED])
    assert measured.ranked.scores is not None
    assert list(measured.ranked.scores) == sorted(measured.ranked.scores, reverse=True)


async def test_기대_근거의_문서는_원천_이름과_키로_찾는다(pipeline: Pipeline) -> None:
    other = Source(new_id(), "nas", SourceKind.PUSH, pipeline.clock[0])
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.create_source(other)
    await _index(pipeline, _pdf(LEAVE, TRAVEL))
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE documents SET source_id = :id"), {"id": other.id})
    await _index(pipeline, _pdf(LEAVE))
    evaluator = await _evaluator(pipeline)

    in_nas = await _measure(evaluator, _page(2, source="nas"), query_filter=NOTHING_PASSES)
    in_default = await _measure(evaluator, _page(2), query_filter=NOTHING_PASSES)

    assert _cause(in_nas) is MissCause.NOT_IN_CANDIDATES
    assert _cause(in_default) is MissCause.NO_MATCHING_CHUNK


async def test_질의_사이에_다시_파싱되어_색인되면_뒤_질의는_새_조각을_새_쪽_번호로_채점한다(
    pipeline: Pipeline,
) -> None:
    await _index(pipeline, _pdf(LEAVE))
    evaluator = await _evaluator(pipeline)
    before = await _measure(evaluator, _page(2))
    before_filtered = await _measure(evaluator, _page(2), query_filter=NOTHING_PASSES)

    _a_day_later(pipeline)
    await _index(pipeline, _pdf(LEAVE, TRAVEL))
    after = await _measure(evaluator, _page(2))
    after_filtered = await _measure(evaluator, _page(2), query_filter=NOTHING_PASSES)

    assert _cause(before) is MissCause.NO_MATCHING_CHUNK
    assert _cause(before_filtered) is MissCause.NO_MATCHING_CHUNK
    assert after.outcome.miss is None
    assert after.outcome.reach[Stage.FUSED][0] == frozenset({0})
    assert _cause(after_filtered) is MissCause.NOT_IN_CANDIDATES


async def test_리랭크하는_사이에_다시_파싱되어도_검색한_때의_쪽_번호로_채점한다(
    pipeline: Pipeline,
) -> None:
    await _index(pipeline, _pdf(LEAVE))

    async def reindex_onto_second_page() -> None:
        _a_day_later(pipeline)
        await _index(pipeline, pdf_bytes([PdfPage(), PdfPage(text_block(LEAVE))]))

    evaluator = await _evaluator(pipeline, reranker=_ActsWhileRanking(reindex_onto_second_page))

    during = await _measure(evaluator, _page(1))

    assert during.outcome.miss is None
    assert during.outcome.reach[Stage.RERANK][0] == frozenset({0})


async def test_리랭크하는_사이에_색인된_조각은_놓친_까닭에_섞지_않는다(
    pipeline: Pipeline,
) -> None:
    await _index(pipeline, _pdf(TRAVEL))

    async def reindex_with_the_passage() -> None:
        _a_day_later(pipeline)
        await _index(pipeline, _pdf(LEAVE))

    evaluator = await _evaluator(pipeline, reranker=_ActsWhileRanking(reindex_with_the_passage))

    during = await _measure(
        evaluator, PassageEvidence(source="default", document=KEY, passage=LEAVE)
    )

    assert _cause(during) is MissCause.NO_MATCHING_CHUNK


async def test_리랭크하는_사이에_조각이_지워져도_색인_계획의_후보가_모자란_것으로_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await _index(pipeline, _pdf(LEAVE))

    async def delete_chunks() -> None:
        async with pipeline.engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM chunks"))

    evaluator = await _evaluator(pipeline, reranker=_ActsWhileRanking(delete_chunks))
    everything = EvalFilter(
        groups=None, updated_after=datetime(2000, 1, 1, tzinfo=UTC), updated_before=None
    )

    during = await _measure(evaluator, _page(1), query_filter=everything)

    probe = during.outcome.filter_probe
    assert probe is not None
    assert (probe.expected_vectors, probe.index_vectors) == (1, 1)


async def test_지움_표시가_선_원천의_문서는_조각이_남아_있어도_없는_것으로_가린다(
    pipeline: Pipeline,
) -> None:
    await _index(pipeline, _pdf(LEAVE))
    evidence = PassageEvidence(source="default", document=KEY, passage=LEAVE)
    evaluator = await _evaluator(pipeline)
    before = await _measure(evaluator, evidence, query_filter=NOTHING_PASSES)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE sources SET deleted_at = :now"), {"now": pipeline.clock[0]}
        )

    after = await _measure(evaluator, evidence, query_filter=NOTHING_PASSES)

    assert await _chunk_count(pipeline) == 1
    assert _cause(before) is MissCause.NOT_IN_CANDIDATES
    assert _cause(after) is MissCause.NO_MATCHING_CHUNK


async def test_파싱한_때가_같아도_조각이_다시_쓰이면_새_조각으로_놓친_까닭을_가린다(
    pipeline: Pipeline,
) -> None:
    """임베딩이 일시 실패한 색인은 파싱 결과만 새로 남고 조각은 옛것이다. 다시 시도는 저장한 파싱
    결과를 다시 써 파싱한 때가 그대로인 채 조각만 바뀐다."""
    await _index(pipeline, _pdf(TRAVEL))
    _a_day_later(pipeline)
    await pipeline.ingest(_pdf(LEAVE), KEY)
    failing = _Failing(
        TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "임베딩 서버 없음"),
        pipeline.pool(pipeline.version),
    )
    with pytest.raises(TransientFailure):
        await index_document(pipeline.deps(embedder_for=lambda _: failing), await pipeline.claim())
    evidence = PassageEvidence(source="default", document=KEY, passage=LEAVE)
    evaluator = await _evaluator(pipeline)
    before = await _measure(evaluator, evidence, query_filter=NOTHING_PASSES)

    _a_day_later(pipeline)
    await index_document(pipeline.deps(), await pipeline.claim())
    after = await _measure(evaluator, evidence, query_filter=NOTHING_PASSES)

    assert await _chunk_count(pipeline) == 1
    assert _cause(before) is MissCause.NO_MATCHING_CHUNK
    assert _cause(after) is MissCause.NOT_IN_CANDIDATES


async def test_색인_상태가_지워진_뒤_조각이_지워져도_남은_조각으로_놓친_까닭을_가리지_않는다(
    pipeline: Pipeline,
) -> None:
    """지식베이스에서 그룹을 빼면 색인 상태를 먼저 지우고 조각은 맞추기 작업이 나중에 지운다.
    두 지움 사이에 읽어 둔 조각은 파싱한 때도 색인 상태도 그대로인 채 없어진다."""
    personnel = await pipeline.add_group("인사")
    other, version = await pipeline.add_knowledge_base("other", personnel)
    await _index(pipeline, _pdf(LEAVE), group=personnel.id)
    evidence = PassageEvidence(source="default", document=KEY, passage=LEAVE)
    evaluator = await _evaluator(pipeline, other.id)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.remove_group_from_knowledge_base(other.id, personnel.id)
        await transaction.index.delete_states_of_group(version.id, personnel.id)
    between = await _measure(evaluator, evidence, query_filter=NOTHING_PASSES)

    async with pipeline.unit_of_work.begin() as transaction:
        deleted = await transaction.index.delete_chunks_outside_groups(other.id, [version.id], 100)
    after = await _measure(evaluator, evidence, query_filter=NOTHING_PASSES)

    assert deleted > 0
    assert _cause(between) is MissCause.NOT_IN_CANDIDATES
    assert _cause(after) is MissCause.NO_MATCHING_CHUNK


async def test_바뀌지_않은_문서는_질의마다_다시_읽지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _index(pipeline, _pdf(LEAVE))
    reads: list[str] = []
    get_content = PostgresDocumentStore.get_content
    list_chunks = PostgresVectorIndex.list_chunks

    async def counting_content(
        store: PostgresDocumentStore, document_id: UUID
    ) -> DocumentContent | None:
        reads.append("content")
        return await get_content(store, document_id)

    async def counting_chunks(
        index: PostgresVectorIndex, document_id: UUID, index_version_id: UUID
    ) -> list[StoredChunk]:
        reads.append("chunks")
        return await list_chunks(index, document_id, index_version_id)

    monkeypatch.setattr(PostgresDocumentStore, "get_content", counting_content)
    monkeypatch.setattr(PostgresVectorIndex, "list_chunks", counting_chunks)
    evaluator = await _evaluator(pipeline)

    for _ in range(3):
        await _measure(evaluator, _page(2), query_filter=NOTHING_PASSES)

    assert sorted(reads) == ["chunks", "content"]


async def test_형태소_분석이_도는_동안_다른_비동기_일이_나아간다(pipeline: Pipeline) -> None:
    await _index(pipeline, _pdf(LEAVE))
    started, released = threading.Event(), threading.Event()
    waited: list[bool] = []

    def blocking(text: str) -> list[str]:
        # 호출마다 새로 기다린다. 루프 안에서 불리면 아래 `release`가 돌지 못해 시간이 넘는다.
        released.clear()
        started.set()
        waited.append(released.wait(timeout=2))
        return tokenize_keywords(text)

    async def release() -> None:
        while True:
            if started.is_set():
                started.clear()
                released.set()
            await asyncio.sleep(0.01)

    evaluator = await _evaluator(pipeline, tokenize=blocking)
    passage = PassageEvidence(source="default", document=KEY, passage=LEAVE)
    releasing = asyncio.create_task(release())

    await _measure(evaluator, passage, query_filter=NOTHING_PASSES)
    releasing.cancel()

    # 질의의 토큰, 놓친 질의의 낱말 겹침(질의와 글귀)까지 모두 루프 밖에서 돈다.
    assert waited == [True, True, True]


async def test_도는_사이_색인_버전이_바뀌면_다른_실패와_가려_받는_예외를_올린다(
    pipeline: Pipeline,
) -> None:
    await _index(pipeline, _pdf(LEAVE))
    evaluator = await _evaluator(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET current_index_version_id = NULL")
        )

    with pytest.raises(IndexVersionChanged, match="버전이 바뀌었다"):
        await _measure(evaluator, _page(1))

    assert issubclass(IndexVersionChanged, EvalRunError)


async def test_현재_버전이_없거나_없는_지식베이스는_열지_못한다(pipeline: Pipeline) -> None:
    with pytest.raises(EvalRunError, match="현재 버전이 없다"):
        await _evaluator(pipeline, new_id())

    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET current_index_version_id = NULL")
        )
    with pytest.raises(EvalRunError, match="현재 버전이 없다"):
        await _evaluator(pipeline)


@pytest.mark.parametrize(
    "failure",
    [
        TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "서버 없음"),
        PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "거절"),
    ],
    ids=["일시 실패", "영구 실패"],
)
async def test_임베딩과_리랭크의_실패는_바꾸지_않고_올린다(
    pipeline: Pipeline, failure: Exception
) -> None:
    await _index(pipeline, _pdf(LEAVE))
    failing = _Failing(failure)
    without_embedding = await open_evaluator(
        EvalRunDeps(
            unit_of_work=pipeline.unit_of_work,
            embedder_for=lambda _: failing,
            tokenize_keywords=tokenize_keywords,
            search_copy=pipeline.search_copy,
        ),
        pipeline.knowledge_base.id,
        candidates=50,
        reranker=None,
    )
    without_reranking = await _evaluator(pipeline, reranker=failing)

    with pytest.raises(type(failure)) as embedding:
        await _measure(without_embedding, _page(1))
    with pytest.raises(type(failure)) as reranking:
        await _measure(without_reranking, _page(1))

    assert embedding.value is failure
    assert reranking.value is failure


async def test_검색과_쪽_번호_읽기_사이에_다시_파싱되면_새_것으로_다시_잰다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _index(pipeline, _pdf(LEAVE))
    original = eval_run.diagnose
    changed: list[bool] = []

    async def reparsing(
        deps: EvalRunDeps,
        index: EvaluationIndex,
        prepared: PreparedQuery,
        *,
        candidates: int,
        scan: CandidateScan,
    ) -> tuple[DiagnosedHit, ...]:
        hits = await original(deps, index, prepared, candidates=candidates, scan=scan)
        if not changed:
            changed.append(True)
            _a_day_later(pipeline)
            # 글귀가 둘째 쪽으로 옮겨 간 새 판이다.
            await _index(pipeline, _pdf(TRAVEL, LEAVE))
        return hits

    monkeypatch.setattr(eval_run, "diagnose", reparsing)
    evaluator = await _evaluator(pipeline)

    measured = await _measure(evaluator, _page(2))

    # 옛 검색 줄에 새 쪽 번호를 대면 옛 조각의 블록이 첫째 쪽이 되어 놓친 것으로 센다.
    assert measured.outcome.miss is None
