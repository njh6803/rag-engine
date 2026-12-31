"""기준 실행을 정하는 일과 실행에 붙는 기준과 견준 오르내림(eval-screen 티켓 12, 명세 "비교"와
"일이 겹칠 때"). 실제 테스트 PostgreSQL 위에 순위를 정해 둔 끝난 실행을 넣고 본다. 작업자까지
지나는 시험은 아래쪽에 따로 둔다.
"""

import asyncio
import threading
from collections.abc import Awaitable, Sequence
from datetime import datetime, timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import EVALUATION_RETENTION_DAYS, run_cleanup_at
from tests.records import NOW
from tests.support.evaluation_run_world import (
    DEFAULT_QUERIES,
    TRAVEL,
    TRAVEL_KEY,
    FakeReranker,
    Query,
    Rerank,
    Reranking,
    classified_as,
    index_both,
    make_set,
    passage,
    run_queued,
    start,
)
from tests.support.evaluation_seed import Seeded, seed_run
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import Pipeline

from rag_engine.adapters.postgres import evaluation_run_store
from rag_engine.adapters.postgres.evaluation_run_store import PostgresEvaluationRunStore
from rag_engine.app import evaluation_comparison
from rag_engine.app.evaluation_comparison import (
    BaselineComparison,
    ChangeSince,
    Matching,
    compare_evaluations,
    match_queries,
)
from rag_engine.app.evaluation_queries import (
    QueryDraft,
    list_evaluation_queries,
    update_evaluation_query,
)
from rag_engine.app.evaluation_runs import (
    delete_evaluation_run,
    get_evaluation_run,
    list_evaluation_runs,
    set_evaluation_baseline,
)
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.evaluation_queries import QueryFilter, QueryStyle
from rag_engine.domain.evaluation_runs import (
    EvaluationRun,
    QueryResult,
    RunFilter,
    RunHit,
    RunStatus,
    ScoredQuery,
)

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

LATER = NOW + timedelta(hours=1)
THREE = (Seeded("가", 1), Seeded("나", 2), Seeded("다", None))


async def _set_baseline(pipeline: Pipeline, run_id: UUID, at: datetime = NOW) -> EvaluationRun:
    report = await set_evaluation_baseline(pipeline.unit_of_work, run_id, now=at)
    return report.run


async def _comparison(pipeline: Pipeline, run_id: UUID) -> BaselineComparison | None:
    return (await get_evaluation_run(pipeline.unit_of_work, run_id)).baseline_comparison


async def _baselines(pipeline: Pipeline) -> list[UUID]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(sa.text("SELECT id FROM eval_runs WHERE is_baseline"))
        return [row[0] for row in rows]


@pytest.mark.parametrize("status", [RunStatus.QUEUED, RunStatus.RUNNING])
async def test_끝나지_않은_실행은_기준으로_정하지_못한다(
    pipeline: Pipeline, status: RunStatus
) -> None:
    run_id = await seed_run(pipeline, await make_set(pipeline), THREE, status=status)

    with pytest.raises(RequestError) as raised:
        await _set_baseline(pipeline, run_id)

    assert raised.value.code is ErrorCode.EVALUATION_NOT_COMPLETED
    assert await _baselines(pipeline) == []


async def test_없는_실행은_기준으로_정하지_못한다(pipeline: Pipeline) -> None:
    with pytest.raises(RequestError) as raised:
        await _set_baseline(pipeline, UUID(int=1))

    assert raised.value.code is ErrorCode.EVALUATION_RUN_NOT_FOUND


async def test_다른_실행을_기준으로_정하면_앞의_표시가_사라지고_정한_때가_적힌다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    first = await seed_run(pipeline, set_id, THREE)
    second = await seed_run(pipeline, set_id, THREE)
    await _set_baseline(pipeline, first)

    chosen = await _set_baseline(pipeline, second, LATER)

    assert chosen.is_baseline and chosen.baseline_set_at == LATER
    assert await _baselines(pipeline) == [second]
    former = (await get_evaluation_run(pipeline.unit_of_work, first)).run
    assert not former.is_baseline and former.baseline_set_at is None


async def test_이미_기준인_실행을_다시_정하면_정한_때가_그대로다(pipeline: Pipeline) -> None:
    run_id = await seed_run(pipeline, await make_set(pipeline), THREE)
    await _set_baseline(pipeline, run_id)

    again = await _set_baseline(pipeline, run_id, LATER)

    assert again.baseline_set_at == NOW


async def test_다른_짝의_기준은_그대로다(pipeline: Pipeline) -> None:
    other, _ = await pipeline.add_knowledge_base("other")
    set_id = await make_set(pipeline)
    here = await seed_run(pipeline, set_id, THREE)
    there = await seed_run(pipeline, set_id, THREE, knowledge_base=other)
    await _set_baseline(pipeline, here)

    await _set_baseline(pipeline, there)

    assert set(await _baselines(pipeline)) == {here, there}


async def test_오르내림은_두_실행에_함께_든_질의만으로_다시_계산한다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1), Seeded("나", None), Seeded("기준에만", 1), Seeded("뺌", 1)),
    )
    run_id = await seed_run(
        pipeline,
        set_id,
        (
            Seeded("가", 2),
            Seeded("나", 1),
            Seeded("새것에만", None),
            Seeded("뺌", unevaluable=True),
        ),
    )
    await _set_baseline(pipeline, baseline)

    comparison = await _comparison(pipeline, run_id)

    assert comparison is not None
    assert comparison.baseline_run_id == baseline
    assert comparison.common_queries == 2
    fused = comparison.stages["fused"]
    # 함께 든 둘의 순위는 기준이 1, 못 찾음이고 새 실행이 2, 1이다.
    assert (fused.hit_at_1, fused.hit_at_5, fused.mrr) == (0.0, 0.5, 0.25)
    assert comparison.baseline_stages == ("vector", "keyword", "fused")


async def test_기준이_재지_않은_단계에는_오르내림이_없다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, THREE)
    run_id = await seed_run(pipeline, set_id, THREE, rerank=True)
    await _set_baseline(pipeline, baseline)

    comparison = await _comparison(pipeline, run_id)

    assert comparison is not None
    assert "rerank" not in comparison.baseline_stages
    assert set(comparison.stages) == {"vector", "keyword", "fused"}
    assert comparison.common_queries == 3


async def test_함께_든_질의가_없으면_수가_0이고_오르내림이_없다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    run_id = await seed_run(pipeline, set_id, (Seeded("나", 1),))
    await _set_baseline(pipeline, baseline)

    comparison = await _comparison(pipeline, run_id)

    assert comparison is not None
    assert comparison.common_queries == 0
    assert comparison.stages == {}


async def test_기준_실행_자신과_끝나지_않은_실행과_기준이_없는_짝에는_비교가_없다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, THREE)
    queued = await seed_run(pipeline, set_id, THREE, status=RunStatus.QUEUED)
    lonely = await seed_run(pipeline, await make_set(pipeline), THREE)
    await _set_baseline(pipeline, baseline)

    for run_id in (baseline, queued, lonely):
        assert await _comparison(pipeline, run_id) is None


async def test_실행_목록에도_같은_오르내림이_붙는다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, THREE)
    run_id = await seed_run(pipeline, set_id, (Seeded("가", 1), Seeded("나", 1), Seeded("다", 1)))
    await _set_baseline(pipeline, baseline)

    listed = await list_evaluation_runs(pipeline.unit_of_work, RunFilter(), 20, None)

    found = {item.run.id: item.baseline_comparison for item in listed}
    assert found[baseline] is None
    newer = found[run_id]
    assert newer is not None
    assert newer.stages["fused"].hit_at_1 == pytest.approx(2 / 3)


async def test_세트의_지문이_다르면_수정했다고_알리고_때는_뒤에_뜬_사본의_것이다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    older = await seed_run(pipeline, set_id, (Seeded("가", 1),), set_modified_at=NOW)
    baseline = await seed_run(pipeline, set_id, THREE, set_modified_at=NOW)
    newer = await seed_run(pipeline, set_id, (Seeded("가", 1),), set_modified_at=LATER)
    same = await seed_run(pipeline, set_id, THREE, set_modified_at=LATER)
    await _set_baseline(pipeline, baseline)

    after = await _comparison(pipeline, newer)
    before = await _comparison(pipeline, older)
    unchanged = await _comparison(pipeline, same)

    assert after is not None and after.set_change is not None
    assert (after.set_change.since, after.set_change.modified_at) == (ChangeSince.BASELINE, LATER)
    assert before is not None and before.set_change is not None
    assert (before.set_change.since, before.set_change.modified_at) == (ChangeSince.RUN, NOW)
    # 고친 때가 뒤여도 지문이 같으면 알리지 않는다.
    assert unchanged is not None
    assert unchanged.set_change is None, "지문이 같으면 수정 표시가 없다"


async def _retag(pipeline: Pipeline, set_id: UUID, *, evidence_text: str | None = None) -> None:
    """첫 질의의 꼬리표를 고친다. `evidence_text`를 주면 기대 근거도 고친다."""
    listed = await list_evaluation_queries(pipeline.unit_of_work, set_id, QueryFilter(), 10, None)
    first = listed[0].query
    evidence = first.evidence if evidence_text is None else (passage(evidence_text, TRAVEL_KEY),)
    await update_evaluation_query(
        pipeline.unit_of_work,
        classified_as(QueryStyle.SENTENCE),
        set_id,
        first.id,
        QueryDraft(first.query, first.style, ("새꼬리표",), tuple(evidence)),
        now=LATER,
    )


@pytest.mark.parametrize(("evidence_text", "changed"), [(None, False), (TRAVEL, True)])
async def test_꼬리표만_고친_세트에는_수정했다는_표시가_서지_않는다(
    pipeline: Pipeline, evidence_text: str | None, *, changed: bool
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    baseline = await start(pipeline, set_id)
    await run_queued(pipeline)
    await _set_baseline(pipeline, baseline)
    await _retag(pipeline, set_id, evidence_text=evidence_text)

    pipeline.clock[0] = LATER
    run_id = await start(pipeline, set_id, at=LATER)
    await run_queued(pipeline)

    comparison = await _comparison(pipeline, run_id)
    assert comparison is not None
    assert (comparison.set_change is not None) is changed
    # 기대 근거를 고친 질의는 같은 질의가 아니라서 함께 든 수에서 빠진다.
    assert comparison.common_queries == (1 if changed else 2)
    old = await get_evaluation_run(pipeline.unit_of_work, baseline)
    assert old.evaluation_set_changed is changed


async def test_최소_점수로_거른_참고_단계의_오르내림은_실행_하나에만_싣는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = 0.25"))
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),)))
    baseline = await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline, Reranking(FakeReranker()))
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline, Reranking(FakeReranker()))
    await _set_baseline(pipeline, baseline)

    comparison = await _comparison(pipeline, run_id)
    listed = await list_evaluation_runs(pipeline.unit_of_work, RunFilter(), 20, None)

    assert comparison is not None
    assert comparison.stages["min_score"].hit_at_5 == 0.0
    assert "min_score" in comparison.baseline_stages
    in_list = {item.run.id: item.baseline_comparison for item in listed}[run_id]
    assert in_list is not None
    assert set(in_list.stages) == {"vector", "keyword", "fused", "rerank"}
    by_default = await compare_evaluations(pipeline.unit_of_work, baseline, run_id, None)
    assert (by_default.stage, by_default.comparable_stages[-1]) == ("rerank", "min_score")
    filtered = await compare_evaluations(pipeline.unit_of_work, baseline, run_id, "min_score")
    assert filtered.metrics is not None
    assert filtered.metrics.difference.hit_at_5 == 0.0
    fused_only = await start(pipeline, set_id, rerank=Rerank.OFF)
    await run_queued(pipeline, Reranking(FakeReranker()))
    with pytest.raises(InvalidInput):
        await compare_evaluations(pipeline.unit_of_work, baseline, fused_only, "min_score")


async def test_읽는_사이에_기준_실행이_삭제되면_참고_단계를_0점으로_세지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    await index_both(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = 0.25"))
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),)))
    baseline = await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline, Reranking(FakeReranker()))
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline, Reranking(FakeReranker()))
    await _set_baseline(pipeline, baseline)
    read = PostgresEvaluationRunStore.list_reranked_top

    async def delete_then_read(
        store: PostgresEvaluationRunStore, target: UUID, limit: int
    ) -> dict[UUID, list[RunHit]]:
        if target == baseline:
            await delete_evaluation_run(pipeline.unit_of_work, baseline)
        return await read(store, target, limit)

    monkeypatch.setattr(PostgresEvaluationRunStore, "list_reranked_top", delete_then_read)

    found = await _comparison(pipeline, run_id)

    assert found is None, "삭제된 기준 실행과는 견주지 않는다"


async def test_기준을_정하는_요청_둘이_겹쳐도_기준은_하나다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    first = await seed_run(pipeline, set_id, THREE)
    second = await seed_run(pipeline, set_id, THREE)
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async with asyncio.timeout(60):
        holding = asyncio.ensure_future(set_evaluation_baseline(paused, first, now=NOW))
        await paused.paused.wait()
        waiting = asyncio.ensure_future(
            set_evaluation_baseline(pipeline.unit_of_work, second, now=LATER)
        )
        done, _ = await asyncio.wait({waiting}, timeout=0.5)
        assert not done
        paused.release.set()
        await asyncio.gather(holding, waiting)

    assert await _baselines(pipeline) == [second]


async def _overlapping(
    paused: asyncio.Event,
    release: asyncio.Event,
    holding: Awaitable[object],
    blocked: Awaitable[object],
) -> list[object]:
    """`holding`이 `paused`에서 멈춘 채로 `blocked`를 시작해 기다리는지 본 뒤 둘의 결과를 낸다."""
    async with asyncio.timeout(60):
        first = asyncio.ensure_future(holding)
        await paused.wait()
        second = asyncio.ensure_future(blocked)
        done, _ = await asyncio.wait({second}, timeout=0.5)
        assert not done
        release.set()
        return list(await asyncio.gather(first, second, return_exceptions=True))


async def _expiring_pair(pipeline: Pipeline) -> tuple[UUID, UUID]:
    """날수 정리가 지울 끝난 실행과, 짝의 가장 최근 실행을 만든다."""
    await index_both(pipeline)
    set_id = await make_set(pipeline)
    old = await seed_run(pipeline, set_id, THREE, at=NOW)
    latest = await seed_run(pipeline, set_id, THREE, at=LATER)
    return old, latest


async def test_기준으로_정하는_요청이_먼저면_날수_정리가_그_실행을_남긴다(
    pipeline: Pipeline,
) -> None:
    old, latest = await _expiring_pair(pipeline)
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    results = await _overlapping(
        paused.paused,
        paused.release,
        set_evaluation_baseline(paused, old, now=NOW),
        run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION_DAYS + 1),
    )

    assert not [found for found in results if isinstance(found, BaseException)]
    listed = await list_evaluation_runs(pipeline.unit_of_work, RunFilter(), 20, None)
    assert {item.run.id for item in listed} == {old, latest}
    assert await _baselines(pipeline) == [old]


async def test_날수_정리가_먼저면_기준으로_정하는_요청은_없는_실행이라고_답한다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    old, _ = await _expiring_pair(pipeline)
    paused, release = asyncio.Event(), asyncio.Event()
    original = PostgresEvaluationRunStore.delete_expired

    async def delete_expired(
        store: PostgresEvaluationRunStore, finished_before: datetime, limit: int
    ) -> int:
        deleted = await original(store, finished_before, limit)
        if deleted:
            paused.set()
            await release.wait()
        return deleted

    monkeypatch.setattr(PostgresEvaluationRunStore, "delete_expired", delete_expired)

    results = await _overlapping(
        paused,
        release,
        run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION_DAYS + 1),
        set_evaluation_baseline(pipeline.unit_of_work, old, now=NOW),
    )

    failure = results[1]
    assert isinstance(failure, RequestError)
    assert failure.code is ErrorCode.EVALUATION_RUN_NOT_FOUND
    assert await _baselines(pipeline) == []


async def test_읽는_사이에_기준이_바뀌어도_기준이라고_낸_실행에는_견준_것이_붙지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_id = await make_set(pipeline)
    first = await seed_run(pipeline, set_id, THREE, at=NOW)
    second = await seed_run(pipeline, set_id, THREE, at=LATER)
    await _set_baseline(pipeline, first)
    get = PostgresEvaluationRunStore.get
    list_recent = PostgresEvaluationRunStore.list_recent
    switch_to: UUID | None = None

    async def switch() -> None:
        # 실행을 읽은 뒤 기준을 읽기 전에 다른 요청이 기준을 바꾸고 커밋한다.
        nonlocal switch_to
        target, switch_to = switch_to, None
        if target is not None:
            await _set_baseline(pipeline, target)

    async def get_then_switch(
        store: PostgresEvaluationRunStore, run_id: UUID
    ) -> EvaluationRun | None:
        found = await get(store, run_id)
        await switch()
        return found

    async def list_then_switch(
        store: PostgresEvaluationRunStore, run_filter: RunFilter, limit: int, after: UUID | None
    ) -> list[EvaluationRun]:
        found = await list_recent(store, run_filter, limit, after)
        await switch()
        return found

    monkeypatch.setattr(PostgresEvaluationRunStore, "get", get_then_switch)
    monkeypatch.setattr(PostgresEvaluationRunStore, "list_recent", list_then_switch)

    switch_to = second
    report = await get_evaluation_run(pipeline.unit_of_work, first)
    assert await _baselines(pipeline) == [second]
    assert report.run.is_baseline
    assert report.baseline_comparison is None

    switch_to = first
    listed = await list_evaluation_runs(pipeline.unit_of_work, RunFilter(), 20, None)
    assert await _baselines(pipeline) == [first]
    by_id = {item.run.id: item for item in listed}
    assert by_id[second].run.is_baseline
    assert by_id[second].baseline_comparison is None


async def test_목록을_다시_계산하는_동안_다른_일이_돌_수_있다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, THREE)
    await seed_run(pipeline, set_id, THREE)
    await _set_baseline(pipeline, baseline)
    turns = 0
    converted_at: set[int] = set()
    matching: set[int] = set()

    async def other_work() -> None:
        nonlocal turns
        while True:
            turns += 1
            await asyncio.sleep(0)

    def converted(found: UUID, fingerprint: str, result: QueryResult | None) -> ScoredQuery:
        converted_at.add(turns)
        return ScoredQuery(found, fingerprint, result)

    def matched(left: Sequence[ScoredQuery], right: Sequence[ScoredQuery]) -> Matching[ScoredQuery]:
        matching.add(threading.get_ident())
        return match_queries(left, right)

    monkeypatch.setattr(evaluation_run_store, "ScoredQuery", converted)
    monkeypatch.setattr(evaluation_comparison, "match_queries", matched)
    ticking = asyncio.create_task(other_work())

    await list_evaluation_runs(pipeline.unit_of_work, RunFilter(), 20, None)
    ticking.cancel()

    # 행을 한 번에 받아 바꾸면 두 실행의 행이 모두 같은 차례에 바뀐다.
    assert len(converted_at) == 2, "실행마다 나눠 읽는 사이에 다른 일이 돈다"
    assert matching and threading.get_ident() not in matching, "다시 계산은 다른 스레드에서 한다"
