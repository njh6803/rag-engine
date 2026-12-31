"""검색에 걸린 시간을 표에 적는 일(admin 티켓 13, 명세 "검색에 걸린 시간의 표").

결과를 낸 검색만 한 줄 적고, 쓰기는 검색의 응답을 기다리게 하지 않는다. 쓰기가 실패하거나 한도
안에 끝나지 않으면 그 줄을 버리고 경고 한 줄만 남기며 검색은 그대로 결과를 낸다. 저장은 가짜로 바꿔
끼운다.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import pytest
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld, reflect
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.search_copy import Operation

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres import tables
from rag_engine.app.search import (
    SearchDeps,
    SearchRequest,
    SearchResults,
    search_documents,
    settle_timing_writes,
)
from rag_engine.domain.diag_activity import SearchLatencyReport
from rag_engine.domain.entities import SearchLatency, SearchTiming
from rag_engine.domain.errors import (
    CopyFailureReason,
    ErrorCode,
    RagEngineError,
    SearchCopyError,
    TransientFailure,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Embedder, Reranker
from rag_engine.worker.processing import run_once

# 검색과 평가가 Qdrant의 사본을 읽는다. `copy_world`가 `pipeline`에 진짜 사본을 끼운다
# (qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

_LOGGER = "rag_engine.app.search"
_REQUEST = SearchRequest(
    query="연차휴가", top_k=5, knowledge_base=None, allowed_knowledge_base_ids=()
)


@dataclass
class _Store:
    """적은 줄을 모은다. `fail`이면 쓰지 못하고, `gate`가 있으면 그 문이 열릴 때까지 쓰지 않는다."""

    rows: list[SearchTiming] = field(default_factory=lambda: [])
    fail: bool = False
    gate: asyncio.Event | None = None

    async def record(self, timing: SearchTiming) -> None:
        if self.gate is not None:
            await self.gate.wait()
        if self.fail:
            raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "쓰지 못한다")
        self.rows.append(timing)

    async def summarize(self, since: datetime, until: datetime) -> SearchLatency:
        raise AssertionError("이 시험은 집계를 부르지 않는다")

    async def delete_before(self, cutoff: datetime) -> int:
        raise AssertionError("이 시험은 지우지 않는다")

    async def latency_report(self, end: datetime) -> SearchLatencyReport:
        raise AssertionError("이 시험은 진단 묶음의 집계를 부르지 않는다")


class _Reranker:
    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        return [1.0 / (index + 1) for index in range(len(texts))]


class _BrokenEmbedder:
    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "임베딩 서버가 없다")

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        raise AssertionError("부르지 않는다")

    async def special_token_count(self) -> int:
        raise AssertionError("부르지 않는다")

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        raise AssertionError("부르지 않는다")


async def _index_one_document(pipeline: Pipeline) -> None:
    await pipeline.ingest(docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다."))
    await run_once(pipeline.deps(), worker_id="worker-1", lease_seconds=LEASE_SECONDS)


async def _search(
    pipeline: Pipeline,
    store: _Store,
    *,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    write_timeout_seconds: float = 1.0,
    request: SearchRequest = _REQUEST,
) -> SearchResults:
    await reflect(pipeline)
    deps = SearchDeps(
        unit_of_work=pipeline.unit_of_work,
        embedder_for=lambda _version: embedder or pipeline.pool(pipeline.version),
        reranker_for=lambda _knowledge_base: reranker,
        tokenize_keywords=tokenize_keywords,
        search_copy=pipeline.search_copy,
        candidates=20,
        max_top_k=8,
        timeout_seconds=30.0,
        timing_store=store,
        now=lambda: pipeline.clock[0],
        timing_write_timeout_seconds=write_timeout_seconds,
    )
    return await search_documents(deps, request)


async def test_결과를_낸_검색은_시각과_걸린_시간_넷을_한_줄_적는다(pipeline: Pipeline) -> None:
    await _index_one_document(pipeline)
    store = _Store()

    found = await _search(pipeline, store, reranker=_Reranker())
    await settle_timing_writes()

    [row] = store.rows
    assert row.searched_at == pipeline.clock[0]
    assert row.embedding_ms == pytest.approx(found.timings.embedding_ms)
    assert row.sql_ms == pytest.approx(found.timings.sql_ms)
    assert row.rerank_ms == pytest.approx(found.timings.rerank_ms)
    assert row.total_ms >= row.embedding_ms + row.sql_ms + found.timings.rerank_ms


async def test_리랭커를_쓰지_않은_검색은_리랭커_칸이_빈다(pipeline: Pipeline) -> None:
    await _index_one_document(pipeline)
    store = _Store()

    await _search(pipeline, store, reranker=None)
    await settle_timing_writes()

    [row] = store.rows
    assert row.rerank_ms is None


async def test_맞는_조각이_없는_검색도_검색을_했으므로_적는다(pipeline: Pipeline) -> None:
    await _index_one_document(pipeline)
    store = _Store()

    found = await _search(
        pipeline,
        store,
        request=SearchRequest(
            query="연차휴가",
            top_k=5,
            knowledge_base=None,
            allowed_knowledge_base_ids=(),
            groups=(new_id(),),
        ),
    )
    await settle_timing_writes()

    assert found.hits == ()
    assert len(store.rows) == 1


async def test_리랭커가_있어도_후보가_없어_부르지_않았으면_리랭커_칸이_빈다(
    pipeline: Pipeline,
) -> None:
    await _index_one_document(pipeline)
    store = _Store()

    await _search(
        pipeline,
        store,
        reranker=_Reranker(),
        request=SearchRequest(
            query="연차휴가",
            top_k=5,
            knowledge_base=None,
            allowed_knowledge_base_ids=(),
            groups=(new_id(),),
        ),
    )
    await settle_timing_writes()

    [row] = store.rows
    assert row.rerank_ms is None, f"리랭커를 부르지 않았는데 리랭커 칸에 {row.rerank_ms}ms가 적혔다"


async def test_실패한_검색은_적지_않는다(pipeline: Pipeline) -> None:
    await _index_one_document(pipeline)
    store = _Store()

    with pytest.raises(RagEngineError) as caught:
        await _search(pipeline, store, embedder=_BrokenEmbedder())
    await settle_timing_writes()

    assert caught.value.code is ErrorCode.SEARCH_UNAVAILABLE
    assert store.rows == []


async def test_현재_색인_버전이_없는_지식베이스의_빈_검색은_적지_않는다(pipeline: Pipeline) -> None:
    store = _Store()
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.update(tables.knowledge_bases).values(current_index_version_id=None)
        )

    found = await _search(pipeline, store)
    await settle_timing_writes()

    assert found.hits == ()
    assert store.rows == []


async def test_쓰기가_실패해도_검색은_결과를_내고_경고_한_줄만_남긴다(
    pipeline: Pipeline, caplog: pytest.LogCaptureFixture
) -> None:
    await _index_one_document(pipeline)
    store = _Store(fail=True)

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        found = await _search(pipeline, store)
        await settle_timing_writes()

    assert found.hits
    assert [record.getMessage() for record in caplog.records if record.name == _LOGGER] == [
        "search_timing_dropped"
    ]
    assert store.rows == []


async def test_쓰기가_한도_안에_끝나지_않으면_그_줄을_버리고_경고_한_줄만_남긴다(
    pipeline: Pipeline, caplog: pytest.LogCaptureFixture
) -> None:
    await _index_one_document(pipeline)
    store = _Store(gate=asyncio.Event())

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        found = await _search(pipeline, store, write_timeout_seconds=0.05)
        await settle_timing_writes()

    assert found.hits
    assert [record.getMessage() for record in caplog.records if record.name == _LOGGER] == [
        "search_timing_dropped"
    ]
    assert store.rows == []


async def test_검색은_쓰기가_끝나기를_기다리지_않는다(pipeline: Pipeline) -> None:
    await _index_one_document(pipeline)
    gate = asyncio.Event()
    store = _Store(gate=gate)

    found = await _search(pipeline, store, write_timeout_seconds=30.0)

    assert found.hits
    assert store.rows == []
    gate.set()
    await settle_timing_writes()
    assert len(store.rows) == 1


async def test_질의_글은_경고_로그에도_남지_않는다(
    pipeline: Pipeline, caplog: pytest.LogCaptureFixture
) -> None:
    await _index_one_document(pipeline)

    with caplog.at_level(logging.DEBUG):
        await _search(pipeline, _Store(fail=True))
        await settle_timing_writes()

    assert "연차휴가" not in caplog.text


async def test_Qdrant에_물은_시간은_되풀이까지_더해_한_칸에_적는다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await _index_one_document(pipeline)
    await reflect(pipeline)
    asks = 0

    async def slow_and_drop_a_chunk() -> None:
        nonlocal asks
        asks += 1
        await asyncio.sleep(0.1)

    # 첫 물음의 앞에서 늦추고 조각을 지워 다시 묻게 한다.
    async def first() -> None:
        await slow_and_drop_a_chunk()
        async with pipeline.engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM chunks"))
        copy_world.faulty.before(Operation.SEARCH_CANDIDATES, slow_and_drop_a_chunk)

    copy_world.faulty.before(Operation.SEARCH_CANDIDATES, first)
    store = _Store()

    found = await _search(pipeline, store)
    await settle_timing_writes()

    [row] = store.rows
    assert asks == 2
    assert found.timings.qdrant_ms is not None
    assert found.timings.qdrant_ms >= 200, (
        f"{asks}번 물었는데 더한 시간이 모자라다: {found.timings.qdrant_ms}ms"
    )
    assert row.qdrant_ms == pytest.approx(found.timings.qdrant_ms), (
        f"표의 Qdrant 칸이 {row.qdrant_ms}이다"
    )
    # 확인 SQL의 칸에 Qdrant에 물은 시간이 겹쳐 들면 단계의 합이 전체를 넘는다. 기계의 빠르기에
    # 기대지 않는 비교다.
    assert row.qdrant_ms is not None
    stages = (row.embedding_ms, row.sql_ms, row.qdrant_ms)
    assert sum(stages) <= row.total_ms, (
        f"{len(stages)}단계의 합이 전체를 넘는다: {stages}, 전체 {row.total_ms}ms"
    )


async def test_다시_묻다가_컬렉션이_없어도_앞서_물은_시간을_버리지_않는다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await _index_one_document(pipeline)
    await reflect(pipeline)
    asks = 0

    async def slow() -> None:
        nonlocal asks
        asks += 1
        await asyncio.sleep(0.1)

    # 첫 물음은 답을 받고 조각이 지워져 다시 묻는다. 둘째는 컬렉션이 없다고 실패하고, 셋째는 다시
    # 읽은 뒤의 물음이다.
    async def second() -> None:
        await slow()
        copy_world.faulty.before(Operation.SEARCH_CANDIDATES, slow)
        raise SearchCopyError(CopyFailureReason.MISSING)

    async def first() -> None:
        await slow()
        async with pipeline.engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM chunks"))
        copy_world.faulty.before(Operation.SEARCH_CANDIDATES, second)

    copy_world.faulty.before(Operation.SEARCH_CANDIDATES, first)

    found = await _search(pipeline, _Store())
    await settle_timing_writes()

    assert asks == 3
    assert found.timings.qdrant_ms is not None
    assert found.timings.qdrant_ms >= 300, (
        f"{asks}번 물었는데 더한 시간이 모자라다: {found.timings.qdrant_ms}ms"
    )
