"""평가를 시작하고 작업자가 돌리는 시험 세계(eval-screen 티켓 09). `pipeline` 픽스처 위에 색인한
문서와 평가 세트를 두고, 실제 유스케이스로 평가를 시작하고 작업자의 `process_job`으로 돌린다. 임베딩
서버는 `TeiStub`이고 리랭커는 점수를 정해 주는 가짜다.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.search_copy import UnreachedSearchCopy

from rag_engine.app.evaluation_queries import QueryDraft, create_evaluation_query
from rag_engine.app.evaluation_runs import Rerank, StartRequest, start_evaluation
from rag_engine.app.evaluation_sets import create_evaluation_set
from rag_engine.app.evaluation_tools import EvaluationTools
from rag_engine.app.index_document import IndexDocumentDeps, index_document
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import EVALUATION_JOB_KINDS, Job, KnowledgeBase
from rag_engine.domain.evaluation_queries import (
    EvidenceKind,
    ExpectedEvidence,
    QueryStyle,
)
from rag_engine.domain.evaluation_runs import EvaluationRun, RunQuery, Starter, StarterKind
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import EmbedderFor, Reranker, UnitOfWork
from rag_engine.worker.processing import process_job

LEAVE_KEY = "휴가.docx"
TRAVEL_KEY = "출장.docx"
LEAVE = "연차 유급휴가는 1년을 근속하면 15일이 생긴다."
TRAVEL = "국내 출장의 숙박비는 실비로 지급한다."
STARTER = Starter(StarterKind.ACCOUNT, "bob")
RERANKER_URL = "http://reranker.test"
RERANKER_MODEL = "test-reranker"


def passage(text: str = LEAVE, key: str = LEAVE_KEY) -> ExpectedEvidence:
    return ExpectedEvidence("default", key, EvidenceKind.PASSAGE, passage=text)


def document_only(key: str) -> ExpectedEvidence:
    return ExpectedEvidence("default", key, EvidenceKind.DOCUMENT)


@dataclass(frozen=True, slots=True)
class Query:
    """세트에 넣을 질의 하나."""

    text: str
    evidence: tuple[ExpectedEvidence, ...]
    style: QueryStyle = QueryStyle.SENTENCE
    tags: tuple[str, ...] = ()


DEFAULT_QUERIES = (
    Query("연차 휴가는 며칠 생기나", (passage(),), tags=("휴가",)),
    Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),), style=QueryStyle.KEYWORD),
)


class FakeReranker:
    """글에 질의의 낱말이 많이 들수록 점수가 높은 가짜 리랭커. `act`를 주면 부를 때마다 먼저
    돌리고, `fail`을 주면 그 예외를 올린다."""

    def __init__(
        self,
        *,
        act: Callable[[], Awaitable[None]] | None = None,
        fail: Exception | None = None,
    ) -> None:
        self.act = act
        self.fail = fail
        self.calls = 0
        self.pairs = 0

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        self.calls += 1
        self.pairs += len(texts)
        if self.act is not None:
            await self.act()
        if self.fail is not None:
            raise self.fail
        words = query.split()
        return [sum(word in text for word in words) / (len(words) + 1) for text in texts]


@dataclass(slots=True)
class Reranking:
    """작업자가 받는 리랭커의 조립. `used`는 리랭커를 달라고 부른 지식베이스다."""

    reranker: Reranker | None = field(default_factory=FakeReranker)
    url: str | None = RERANKER_URL
    used: list[KnowledgeBase] = field(default_factory=list[KnowledgeBase])
    candidates: int = 50

    def tools(self) -> EvaluationTools:
        def reranker_for(knowledge_base: KnowledgeBase) -> Reranker | None:
            self.used.append(knowledge_base)
            return None if knowledge_base.reranker_endpoint is None else self.reranker

        return EvaluationTools(
            candidates=self.candidates,
            reranker_url=self.url,
            reranker_model=RERANKER_MODEL,
            reranker_for=reranker_for,
        )


async def index_file(pipeline: Pipeline, key: str, text: str, heading: str = "규정") -> None:
    await pipeline.ingest(docx_bytes(heading, text), key)
    await index_document(pipeline.deps(), await pipeline.claim(excluding=EVALUATION_JOB_KINDS))


async def index_both(pipeline: Pipeline) -> None:
    await index_file(pipeline, LEAVE_KEY, LEAVE, "휴가")
    await index_file(pipeline, TRAVEL_KEY, TRAVEL, "출장")


def classified_as(style: QueryStyle) -> Callable[[str], QueryStyle]:
    """어떤 글이든 `style`로 가르는 문체 분류기."""
    return lambda _text: style


async def make_set(pipeline: Pipeline, *queries: Query, name: str | None = None) -> UUID:
    """질의를 저장할 때의 확인을 거쳐 세트를 만들고 세트의 ID를 낸다."""
    created = await create_evaluation_set(
        pipeline.unit_of_work, name or f"세트 {new_id()}", "", NOW
    )
    for query in queries:
        await create_evaluation_query(
            pipeline.unit_of_work,
            classified_as(query.style),
            created.id,
            QueryDraft(query.text, query.style, query.tags, query.evidence),
            max_queries=100,
            now=NOW,
        )
    return created.id


async def start(
    pipeline: Pipeline,
    set_id: UUID,
    *,
    knowledge_base: KnowledgeBase | None = None,
    rerank: Rerank = Rerank.OFF,
    reranker_installed: bool = True,
    starter: Starter = STARTER,
    at: datetime = NOW,
    unit_of_work: UnitOfWork | None = None,
) -> UUID:
    """검색 사본이 있는 세계(`copy_world`를 쓰는 시험)에서는 평가가 재기 전에 사본을 채운다."""
    if not isinstance(pipeline.search_copy, UnreachedSearchCopy):
        await reflect(pipeline)
    return await start_evaluation(
        unit_of_work or pipeline.unit_of_work,
        StartRequest(
            eval_set_id=set_id,
            knowledge_base_id=(knowledge_base or pipeline.knowledge_base).id,
            rerank=rerank,
            started_by=starter,
        ),
        reranker_installed=reranker_installed,
        request_id=new_id(),
        now=at,
    )


def worker_deps(
    pipeline: Pipeline,
    reranking: Reranking | None = None,
    *,
    embedder_for: EmbedderFor | None = None,
    unit_of_work: UnitOfWork | None = None,
    retry: RetryPolicy | None = None,
) -> IndexDocumentDeps:
    tools = (reranking or Reranking()).tools()
    if retry is None:
        return pipeline.deps(embedder_for=embedder_for, unit_of_work=unit_of_work, evaluation=tools)
    return pipeline.deps(
        embedder_for=embedder_for, unit_of_work=unit_of_work, retry=retry, evaluation=tools
    )


async def process(deps: IndexDocumentDeps, job: Job, *, stop: asyncio.Event | None = None) -> None:
    await process_job(deps, job, lease_seconds=LEASE_SECONDS, stop=stop)


async def process_until_stopped(
    pipeline: Pipeline,
    job: Job,
    *,
    before_stop: Callable[[], Awaitable[None]] | None = None,
    hang_on_call: int = 1,
) -> None:
    """리랭커가 `hang_on_call`번째 부름에서 끝내 답하지 않는 동안 종료 신호를 주고, 작업자가
    돌아올 때까지 기다린다. `before_stop`은 신호를 주기 전에 끼어들 일이다. 리랭커의 답은 풀어
    주지 않는다. 마지막의 기다림 한도는 걸린 시간의 판정이 아니라 멈춰 버린 시험을 끊는 것이다."""
    stop = asyncio.Event()
    reranker = FakeReranker()

    async def hang() -> None:
        if reranker.calls == hang_on_call:
            if before_stop is not None:
                await before_stop()
            stop.set()
            await asyncio.Event().wait()

    reranker.act = hang
    deps = worker_deps(pipeline, Reranking(reranker))
    async with asyncio.timeout(60):
        await process(deps, job, stop=stop)


async def run_queued(pipeline: Pipeline, reranking: Reranking | None = None) -> None:
    """대기 중인 작업 하나를 꺼내 끝까지 돌린다."""
    await process(worker_deps(pipeline, reranking), await pipeline.claim())


async def read_run(pipeline: Pipeline, run_id: UUID) -> EvaluationRun:
    async with pipeline.unit_of_work.begin() as transaction:
        run = await transaction.evaluation_runs.get(run_id)
    assert run is not None
    return run


async def read_queries(pipeline: Pipeline, run_id: UUID) -> list[RunQuery]:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.evaluation_runs.list_queries(run_id)
