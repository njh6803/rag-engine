"""평가를 시작하는 유스케이스(eval-screen 티켓 09, 명세 "평가 실행").

실제 테스트 PostgreSQL 위에서 수집과 색인을 실제 유스케이스로 하고, 시작 확인, 시작할 때 뜨는 세트의
사본과 지문, 대기 중인 실행의 응답, 사본을 뜨는 사이의 세트 수정, 삭제와의 겹침을 본다. 작업자가
도는 것은 `test_run_evaluation.py`가 본다.
"""

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW, make_knowledge_base
from tests.support.evaluation_run_world import (
    DEFAULT_QUERIES,
    Query,
    Rerank,
    index_both,
    make_set,
    passage,
    read_queries,
    read_run,
    start,
)
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import Pipeline

from rag_engine.adapters.postgres.evaluation_query_store import PostgresEvaluationQueryStore
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.evaluation_queries import QueryDraft, update_evaluation_query
from rag_engine.app.evaluation_runs import get_evaluation_run
from rag_engine.app.evaluation_sets import delete_evaluation_set, get_evaluation_set
from rag_engine.domain.entities import JobKind, KnowledgeBase
from rag_engine.domain.errors import ErrorCode, EvaluationInProgressError, RequestError
from rag_engine.domain.evaluation_queries import EvaluationQuery, QueryFilter, QueryStyle
from rag_engine.domain.evaluation_runs import RunStatus, set_fingerprint
from rag_engine.domain.identifiers import new_id

_REACH_SECONDS = 30.0


async def _jobs(pipeline: Pipeline, kind: JobKind) -> list[tuple[str, str]]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT status, options->>'run_id' FROM jobs WHERE kind = :kind ORDER BY id"),
            {"kind": kind.value},
        )
        return [(row[0], row[1]) for row in rows]


async def _reached[T](paused: asyncio.Event, running: asyncio.Task[T]) -> None:
    """`running`이 멈춤 지점에 닿기를 기다린다. 닿기 전에 예외로 끝나면 그 예외를 내고, 예외 없이
    끝났거나 제때 닿지 못하면 `AssertionError`다."""
    reached = asyncio.create_task(paused.wait())
    done, _ = await asyncio.wait(
        {reached, running}, timeout=_REACH_SECONDS, return_when=asyncio.FIRST_COMPLETED
    )
    if reached in done:
        return
    reached.cancel()
    if running in done:
        running.result()
    raise AssertionError("멈춤 지점에 닿지 못했다")


async def _empty_knowledge_base(pipeline: Pipeline) -> KnowledgeBase:
    """현재 색인 버전이 없는 지식베이스."""
    knowledge_base = make_knowledge_base("비어 있음")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_knowledge_base(knowledge_base)
    return knowledge_base


async def test_시작_확인_셋에_걸리면_실행도_작업도_남지_않는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    empty = await make_set(pipeline)
    full = await make_set(pipeline, *DEFAULT_QUERIES)
    unindexed = await _empty_knowledge_base(pipeline)

    with pytest.raises(RequestError) as no_queries:
        await start(pipeline, empty)
    with pytest.raises(RequestError) as no_version:
        await start(pipeline, full, knowledge_base=unindexed)
    with pytest.raises(RequestError) as no_reranker:
        await start(pipeline, full, rerank=Rerank.ON, reranker_installed=False)

    assert no_queries.value.code is ErrorCode.EVALUATION_SET_EMPTY
    assert no_version.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_INDEXED
    assert no_reranker.value.code is ErrorCode.RERANKER_NOT_INSTALLED
    assert await _jobs(pipeline, JobKind.RUN_EVALUATION) == []
    async with pipeline.unit_of_work.begin() as transaction:
        counts = await transaction.evaluation_runs.count_queue()
    assert counts.waiting == 0


async def test_없는_세트와_없는_지식베이스는_찾을_수_없다고_거절한다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)

    with pytest.raises(RequestError) as no_set:
        await start(pipeline, new_id())
    with pytest.raises(RequestError) as no_knowledge_base:
        await start(pipeline, set_id, knowledge_base=replace(pipeline.knowledge_base, id=new_id()))

    assert no_set.value.code is ErrorCode.EVALUATION_SET_NOT_FOUND
    assert no_knowledge_base.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND


@pytest.mark.parametrize(("enabled", "installed"), [(False, True), (True, True), (False, False)])
async def test_빈_리랭크_칸은_지식베이스_설정을_따른다(
    pipeline: Pipeline, *, enabled: bool, installed: bool
) -> None:
    await index_both(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET reranker_enabled = :enabled WHERE id = :id"),
            {"enabled": enabled, "id": pipeline.knowledge_base.id},
        )
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)

    run_id = await start(pipeline, set_id, rerank=Rerank.SETTING, reranker_installed=installed)

    assert (await read_run(pipeline, run_id)).rerank is enabled


async def test_리랭커를_쓰지_않는_지식베이스도_서버가_있으면_리랭크까지_잰다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)

    run_id = await start(pipeline, set_id, rerank=Rerank.ON, reranker_installed=True)

    assert (await read_run(pipeline, run_id)).rerank is True


async def test_시작하면_세트의_사본과_지문과_대기_중인_작업이_남는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    async with pipeline.unit_of_work.begin() as transaction:
        stored = await transaction.evaluation_queries.list_page(set_id, QueryFilter(), None, None)
        evaluation_set = await transaction.evaluation_sets.get(set_id)
    assert evaluation_set is not None

    run_id = await start(pipeline, set_id)
    run = await read_run(pipeline, run_id)
    copied = await read_queries(pipeline, run_id)

    assert run.status is RunStatus.QUEUED
    assert (run.eval_set_name, run.knowledge_base_name) == (evaluation_set.name, "default")
    assert run.eval_set_modified_at == evaluation_set.modified_at
    assert run.eval_set_fingerprint == set_fingerprint([query.fingerprint for query in stored])
    assert (run.query_count, run.measured_count, run.settings) == (2, 0, None)
    assert [
        (c.query_id, c.query, c.style, c.tags, c.evidence, c.fingerprint, c.result) for c in copied
    ] == [(q.id, q.query, q.style, q.tags, q.evidence, q.fingerprint, None) for q in stored]
    assert await _jobs(pipeline, JobKind.RUN_EVALUATION) == [("queued", str(run_id))]


async def test_문체와_꼬리표만_고친_세트는_지문이_같다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    first = await start(pipeline, set_id)
    async with pipeline.unit_of_work.begin() as transaction:
        [query, _] = await transaction.evaluation_queries.list_page(
            set_id, QueryFilter(), None, None
        )

    async def edit(draft: QueryDraft) -> str | None:
        await update_evaluation_query(
            pipeline.unit_of_work,
            lambda _text: QueryStyle.KEYWORD,
            set_id,
            query.id,
            draft,
            now=NOW + timedelta(minutes=1),
        )
        return (await read_run(pipeline, await start(pipeline, set_id))).eval_set_fingerprint

    restyled = await edit(
        QueryDraft(query.query, QueryStyle.KEYWORD, ("새 꼬리표",), query.evidence)
    )
    reworded = await edit(
        QueryDraft("연차가 며칠인가", QueryStyle.KEYWORD, ("새 꼬리표",), query.evidence)
    )

    before = (await read_run(pipeline, first)).eval_set_fingerprint
    assert restyled == before
    assert reworded != before


async def test_대기_중인_실행은_앞에서_기다리는_수와_도는_실행을_보인다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES, name="규정 질의")
    running = await start(pipeline, set_id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE eval_runs SET status = 'running' WHERE id = :id"), {"id": running}
        )
    second = await start(pipeline, set_id)
    third = await start(pipeline, set_id)

    report = await get_evaluation_run(pipeline.unit_of_work, third)

    assert report.has_document_only_evidence is False
    assert report.queue is not None
    assert report.queue.waiting_ahead == 1
    assert [
        (r.id, r.eval_set_name, r.knowledge_base_name, r.measured_count, r.query_count)
        for r in report.queue.running
    ] == [(running, "규정 질의", "default", 0, 2)]
    assert (await get_evaluation_run(pipeline.unit_of_work, second)).queue is not None
    assert (await get_evaluation_run(pipeline.unit_of_work, running)).queue is None


async def test_없는_실행은_찾을_수_없다(pipeline: Pipeline) -> None:
    with pytest.raises(RequestError) as caught:
        await get_evaluation_run(pipeline.unit_of_work, new_id())
    assert caught.value.code is ErrorCode.EVALUATION_RUN_NOT_FOUND


@pytest.mark.parametrize("style", [QueryStyle.SENTENCE, QueryStyle.KEYWORD])
async def test_사본을_뜨는_사이의_세트_수정은_사본에_섞이지_않는다(
    pipeline: Pipeline, style: QueryStyle, monkeypatch: pytest.MonkeyPatch
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, Query("원래 질의", (passage(),), style=style))
    async with pipeline.unit_of_work.begin() as transaction:
        [query] = await transaction.evaluation_queries.list_page(set_id, QueryFilter(), 1, None)
    # 세트 행을 읽고 질의를 읽기 전에 멈춘다. 사본을 다 쓴 뒤에 멈추면 실행 행의 외래 키가 이미 세트
    # 행을 잡고 있어, 세트 행을 잠그지 않아도 수정이 기다린다.
    paused, release = asyncio.Event(), asyncio.Event()
    list_page = PostgresEvaluationQueryStore.list_page

    async def pause_before_first_read(
        store: PostgresEvaluationQueryStore,
        set_id: UUID,
        query_filter: QueryFilter,
        limit: int | None,
        after: UUID | None,
    ) -> list[EvaluationQuery]:
        if not paused.is_set():
            paused.set()
            await release.wait()
        return await list_page(store, set_id, query_filter, limit, after)

    monkeypatch.setattr(PostgresEvaluationQueryStore, "list_page", pause_before_first_read)

    starting = asyncio.create_task(start(pipeline, set_id))
    await _reached(paused, starting)
    editing = asyncio.create_task(
        update_evaluation_query(
            pipeline.unit_of_work,
            lambda _text: style,
            set_id,
            query.id,
            QueryDraft("고친 질의", style, (), (passage(),)),
            now=NOW + timedelta(minutes=1),
        )
    )
    done, _ = await asyncio.wait({editing}, timeout=1.0)
    assert done == set(), "세트를 고치는 요청이 사본을 뜨는 동안 기다려야 한다"
    release.set()
    run_id = await starting
    await editing

    assert [copied.query for copied in await read_queries(pipeline, run_id)] == ["원래 질의"]


async def test_대기_중인_평가가_있는_세트와_지식베이스는_삭제하지_못한다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    second_knowledge_base, _ = await pipeline.add_knowledge_base("둘째", pipeline.group)
    first = await start(pipeline, set_id, knowledge_base=second_knowledge_base)
    second = await start(pipeline, set_id, knowledge_base=second_knowledge_base)

    with pytest.raises(EvaluationInProgressError) as for_set:
        await delete_evaluation_set(pipeline.unit_of_work, set_id)
    with pytest.raises(EvaluationInProgressError) as for_knowledge_base:
        await delete_knowledge_base(
            pipeline.unit_of_work, second_knowledge_base.id, request_id=new_id(), now=NOW
        )

    assert for_set.value.run_ids == (first, second)
    assert for_knowledge_base.value.run_ids == (first, second)


async def test_끝난_실행은_세트를_삭제할_때_함께_삭제한다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE eval_runs SET status = 'completed' WHERE id = :id"), {"id": run_id}
        )

    await delete_evaluation_set(pipeline.unit_of_work, set_id)

    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.evaluation_runs.get(run_id) is None


@pytest.mark.parametrize("deleted", ["set", "knowledge_base"])
async def test_삭제가_먼저면_겹친_시작은_찾을_수_없다(pipeline: Pipeline, deleted: str) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    knowledge_base, _ = await pipeline.add_knowledge_base("둘째", pipeline.group)
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async def delete() -> None:
        if deleted == "set":
            await delete_evaluation_set(paused, set_id)
        else:
            await delete_knowledge_base(paused, knowledge_base.id, request_id=new_id(), now=NOW)

    deleting = asyncio.create_task(delete())
    await _reached(paused.paused, deleting)
    starting = asyncio.create_task(start(pipeline, set_id, knowledge_base=knowledge_base))
    done, _ = await asyncio.wait({starting}, timeout=1.0)
    assert done == set()
    paused.release.set()
    await deleting

    with pytest.raises(RequestError) as caught:
        await starting
    assert caught.value.code is (
        ErrorCode.EVALUATION_SET_NOT_FOUND
        if deleted == "set"
        else ErrorCode.KNOWLEDGE_BASE_NOT_FOUND
    )


@pytest.mark.parametrize("deleted", ["set", "knowledge_base"])
async def test_시작이_먼저면_겹친_삭제는_거절된다(pipeline: Pipeline, deleted: str) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    knowledge_base, _ = await pipeline.add_knowledge_base("둘째", pipeline.group)
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    starting = asyncio.create_task(
        start(pipeline, set_id, knowledge_base=knowledge_base, unit_of_work=paused)
    )
    await _reached(paused.paused, starting)

    async def delete() -> None:
        if deleted == "set":
            await delete_evaluation_set(pipeline.unit_of_work, set_id)
        else:
            await delete_knowledge_base(
                pipeline.unit_of_work, knowledge_base.id, request_id=new_id(), now=NOW
            )

    deleting = asyncio.create_task(delete())
    done, _ = await asyncio.wait({deleting}, timeout=1.0)
    assert done == set()
    paused.release.set()
    run_id = await starting

    with pytest.raises(EvaluationInProgressError) as caught:
        await deleting
    assert caught.value.run_ids == (run_id,)


async def test_삭제_확인_칸은_실행과_기준_실행과_일정과_막는_실행을_센다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    finished = await start(pipeline, set_id, at=NOW)
    waiting = await start(pipeline, set_id, at=NOW + timedelta(minutes=1))
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE eval_runs SET status = 'completed', started_at = :at, is_baseline = true"
                " WHERE id = :id"
            ),
            {"at": NOW + timedelta(hours=1), "id": finished},
        )
        await connection.execute(
            sa.text(
                "INSERT INTO eval_schedules (id, eval_set_id, knowledge_base_id, rerank,"
                " schedule, enabled, last_enabled_at, created_at, updated_at) VALUES"
                " (:id, :set_id, :kb, false, '0 4 * * *', true, :at, :at, :at)"
            ),
            {"id": new_id(), "set_id": set_id, "kb": pipeline.knowledge_base.id, "at": NOW},
        )

    by_set = (await get_evaluation_set(pipeline.unit_of_work, set_id)).deletion

    assert (by_set.run_count, by_set.baseline_count) == (2, 1)
    assert by_set.baseline_started_at == NOW + timedelta(hours=1)
    assert (by_set.schedule_count, by_set.schedule_cron) == (1, "0 4 * * *")
    assert [(r.id, r.status, r.query_count) for r in by_set.blocking] == [
        (waiting, RunStatus.QUEUED, 2)
    ]
