"""LLM 관련성 판정의 시험 세계(eval-screen 티켓 23). 평가 시험의 세계(`evaluation_run_world`) 위에
문서 셋과 질의 셋을 두어 판정할 쌍이 아홉이 되게 하고, 판정기는 동작을 끼울 수 있는 가짜를 쓴다.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.evaluation_run_world import (
    DEFAULT_QUERIES,
    LEAVE,
    LEAVE_KEY,
    STARTER,
    TRAVEL,
    TRAVEL_KEY,
    Query,
    Reranking,
    index_file,
    make_set,
    passage,
    process,
    start,
    worker_deps,
)
from tests.support.pipeline import Pipeline

from rag_engine.app.evaluation_runs import (
    Rerank,
    RunReport,
    StartRequest,
    get_evaluation_run,
    start_evaluation,
    start_evaluation_judgment,
)
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import Job
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork

WELFARE = "복지 포인트는 해마다 1월에 지급한다."
WELFARE_KEY = "복지.docx"
IDENTITY = JudgeIdentity("claude-test", 1)
QUERIES = (
    *DEFAULT_QUERIES,
    Query("복지 포인트는 언제 지급하나", (passage(WELFARE, WELFARE_KEY),)),
)


class ScriptedJudge:
    """받은 호출을 기억하는 가짜 판정기. `relevant`에 든 글자열이 조각 글에 있으면 관련 있다고
    답한다. `act`는 호출마다 먼저 돌리고(호출의 순번 1부터), `fail`은 순번, 질의, 글을 받아 올릴
    예외를 낸다(올리지 않으면 `None`)."""

    def __init__(
        self,
        *,
        relevant: tuple[str, ...] = (LEAVE,),
        act: Callable[[int], Awaitable[None]] | None = None,
        fail: Callable[[int, str, str], Exception | None] | None = None,
    ) -> None:
        self.relevant = relevant
        self.act = act
        self.fail = fail
        self.calls: list[tuple[str, str]] = []
        self.running = 0
        self.peak = 0

    async def judge(self, query: str, text: str) -> bool:
        self.calls.append((query, text))
        number = len(self.calls)
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            if self.act is not None:
                await self.act(number)
            if self.fail is not None:
                error = self.fail(number, query, text)
                if error is not None:
                    raise error
        finally:
            self.running -= 1
        return any(word in text for word in self.relevant)


def judging_deps(
    pipeline: Pipeline,
    judge: ScriptedJudge | None,
    *,
    identity: JudgeIdentity = IDENTITY,
    retry: RetryPolicy | None = None,
    unit_of_work: UnitOfWork | None = None,
) -> IndexDocumentDeps:
    deps = worker_deps(pipeline, Reranking(), retry=retry, unit_of_work=unit_of_work)
    return replace(
        deps,
        judge=judge,
        judge_identity=None if judge is None else identity,
        judge_retry_delay_seconds=0.0,
    )


async def index_three(pipeline: Pipeline) -> None:
    await index_file(pipeline, LEAVE_KEY, LEAVE, "휴가")
    await index_file(pipeline, TRAVEL_KEY, TRAVEL, "출장")
    await index_file(pipeline, WELFARE_KEY, WELFARE, "복지")


async def allow_export(pipeline: Pipeline, *, allowed: bool = True) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET llm_export_allowed = :allowed WHERE id = :id"),
            {"allowed": allowed, "id": pipeline.knowledge_base.id},
        )


async def completed_run(
    pipeline: Pipeline,
    judge: ScriptedJudge | None = None,
    *,
    queries: tuple[Query, ...] = QUERIES,
    set_id: UUID | None = None,
    ask_judgment: bool = False,
) -> UUID:
    """내보내기를 허용한 지식베이스에서 평가를 끝까지 돌린 실행의 ID. `ask_judgment`면 시작할 때
    판정까지 걸고, `judge`가 있으면 평가를 돌린 작업자에 판정기가 있다."""
    set_id = set_id or await make_set(pipeline, *queries)
    if ask_judgment:
        run_id = await start_evaluation(
            pipeline.unit_of_work,
            StartRequest(
                eval_set_id=set_id,
                knowledge_base_id=pipeline.knowledge_base.id,
                rerank=Rerank.OFF,
                started_by=STARTER,
                judge=True,
            ),
            reranker_installed=True,
            judge_configured=True,
            request_id=new_id(),
            now=NOW,
        )
    else:
        run_id = await start(pipeline, set_id)
    await reflect(pipeline)
    await process(judging_deps(pipeline, judge), await pipeline.claim())
    return run_id


async def request_judgment(
    pipeline: Pipeline,
    run_id: UUID,
    *,
    identity: JudgeIdentity | None = IDENTITY,
    at: datetime = NOW,
) -> RunReport:
    return await start_evaluation_judgment(
        pipeline.unit_of_work, run_id, identity=identity, request_id=new_id(), now=at
    )


async def judge_queued(
    pipeline: Pipeline, judge: ScriptedJudge, *, retry: RetryPolicy | None = None
) -> Job:
    """대기 중인 판정 작업 하나를 꺼내 끝까지 돌리고 꺼낸 작업을 낸다."""
    job = await pipeline.claim()
    await process(judging_deps(pipeline, judge, retry=retry), job)
    return job


async def report(pipeline: Pipeline, run_id: UUID) -> RunReport:
    return await get_evaluation_run(pipeline.unit_of_work, run_id)


async def judgment_jobs(pipeline: Pipeline) -> list[tuple[str, str | None, int]]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT status, last_error_code, attempts FROM jobs"
                " WHERE kind = 'judge_evaluation' ORDER BY id"
            )
        )
        return [(row[0], row[1], row[2]) for row in rows]


async def verdicts(pipeline: Pipeline) -> list[bool]:
    """판정값이 선 조각의 줄의 판정값."""
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT relevant FROM eval_run_hits WHERE relevant IS NOT NULL")
        )
        return [row[0] for row in rows]


async def gather_at(count: int, event: asyncio.Event, number: int) -> None:
    """`count`번째 호출이 올 때까지 앞의 호출을 세워 둔다. 동시 요청이 그만큼 오지 않으면 시험이
    멈추지 않고 실패하게 60초만 기다린다."""
    if number >= count:
        event.set()
    async with asyncio.timeout(60):
        await event.wait()
