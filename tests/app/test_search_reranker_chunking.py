"""검색이 리랭커 풀에 넘기는 청킹(group-kb 명세 스토리 26, 티켓 07).

청킹을 고치면 재색인이 끝날 때까지 옛 색인으로 검색이 계속된다. 리랭커 풀은 받은 지식베이스의
청킹으로 리랭커 서버의 입력 한도를 검사하므로, 설정의 새 청킹이 아니라 색인된 버전의 청킹을 받아야
입력 한도가 작은 리랭커에서도 옛 색인 검색이 실패하지 않는다.
"""

from collections.abc import Sequence
from dataclasses import replace

from tests.support.copy_world import CopyWorld, reflect
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.domain.entities import ChunkingConfig, KnowledgeBase
from rag_engine.worker.processing import run_once

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
_REQUEST = SearchRequest(
    query="연차휴가", top_k=5, knowledge_base=None, allowed_knowledge_base_ids=()
)


class _FixedReranker:
    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        return [0.5 for _ in texts]


async def test_설정의_청킹이_바뀌어도_리랭커_풀은_색인된_버전의_청킹을_받는다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await pipeline.ingest(휴가, "휴가.docx")
    await run_once(pipeline.deps(), worker_id="worker-1", lease_seconds=LEASE_SECONDS)
    indexed = pipeline.version.chunking
    bigger = ChunkingConfig(indexed.strategy, indexed.max_tokens * 4, indexed.overlap_tokens)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.update_knowledge_base(
            replace(pipeline.knowledge_base, chunking=bigger)
        )
    received: list[ChunkingConfig] = []

    def reranker_for(knowledge_base: KnowledgeBase) -> _FixedReranker:
        received.append(knowledge_base.chunking)
        return _FixedReranker()

    await reflect(pipeline)
    deps = SearchDeps(
        unit_of_work=pipeline.unit_of_work,
        embedder_for=lambda _version: pipeline.pool(pipeline.version),
        reranker_for=reranker_for,
        tokenize_keywords=tokenize_keywords,
        search_copy=pipeline.search_copy,
        candidates=20,
        max_top_k=8,
        timeout_seconds=30.0,
    )

    found = await search_documents(deps, _REQUEST)

    assert found.hits != ()
    assert received == [indexed], (
        f"리랭커 풀이 설정의 새 청킹({bigger})을 받았다. 색인된 버전의 청킹({indexed})이어야 한다"
    )
