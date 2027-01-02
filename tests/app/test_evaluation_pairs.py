"""평가 세트와 지식베이스의 짝을 읽는 유스케이스(eval-screen 티켓 12, 명세 "관리 API"). 실제
테스트 PostgreSQL 위에 순위를 정해 둔 실행을 넣고 본다.
"""

from collections.abc import Collection
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from tests.records import NOW
from tests.support.evaluation_run_world import make_set
from tests.support.evaluation_seed import Seeded, seed_run
from tests.support.pipeline import Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.postgres.evaluation_run_store import PostgresEvaluationRunStore
from rag_engine.app.evaluation_pairs import get_evaluation_pair, list_evaluation_pairs
from rag_engine.app.evaluation_runs import Rerank, set_evaluation_baseline
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.evaluation_runs import EvaluationRun, RunStatus
from rag_engine.domain.evaluation_schedules import EvaluationSchedule

ONE = (Seeded("가", 1),)


async def test_실행이_하나라도_있는_조합만_최근에_요청한_짝부터_낸다(pipeline: Pipeline) -> None:
    other, _ = await pipeline.add_knowledge_base("other")
    first = await make_set(pipeline, name="먼저")
    second = await make_set(pipeline, name="나중")
    await make_set(pipeline, name="실행 없음")
    await seed_run(pipeline, first, ONE)
    await seed_run(pipeline, second, ONE, knowledge_base=other, status=RunStatus.QUEUED)

    pairs = await list_evaluation_pairs(pipeline.unit_of_work)

    assert [(pair.eval_set_name, pair.knowledge_base_name) for pair in pairs] == [
        ("나중", "other"),
        ("먼저", "default"),
    ]


async def test_짝의_줄은_가장_최근에_끝난_실행과_기준과_도는_평가를_함께_낸다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, (Seeded("가", 2),), at=NOW)
    latest = await seed_run(pipeline, set_id, ONE, at=NOW + timedelta(hours=1))
    waiting = await seed_run(pipeline, set_id, ONE, status=RunStatus.QUEUED)
    running = await seed_run(pipeline, set_id, ONE, status=RunStatus.RUNNING)
    await set_evaluation_baseline(pipeline.unit_of_work, baseline, now=NOW)

    (pair,) = await list_evaluation_pairs(pipeline.unit_of_work)

    assert pair.has_baseline
    assert pair.latest is not None and pair.latest.run.id == latest
    comparison = pair.latest.baseline_comparison
    assert comparison is not None and comparison.stages["fused"].mrr == 0.5
    assert pair.active is not None and pair.active.id == running
    assert waiting != running


async def test_짝의_줄의_질의_수는_지금_세트의_것이고_끝난_실행이_없으면_비어_있다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    first = await seed_run(pipeline, set_id, ONE, status=RunStatus.QUEUED)
    await seed_run(pipeline, set_id, ONE, status=RunStatus.QUEUED)

    (pair,) = await list_evaluation_pairs(pipeline.unit_of_work)

    assert (pair.query_count, pair.has_baseline, pair.latest) == (0, False, None)
    assert pair.active is not None and pair.active.id == first


async def test_짝_하나는_기준과_도는_평가와_잰_곳마다_최근에_걸린_시간을_낸다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, ONE, at=NOW, took=timedelta(seconds=30))
    await seed_run(pipeline, set_id, ONE, at=NOW + timedelta(hours=1), took=timedelta(seconds=40.6))
    await seed_run(
        pipeline,
        set_id,
        ONE,
        rerank=True,
        at=NOW + timedelta(hours=2),
        took=timedelta(seconds=90),
    )
    waiting = await seed_run(pipeline, set_id, ONE, status=RunStatus.QUEUED)
    await set_evaluation_baseline(pipeline.unit_of_work, baseline, now=NOW)

    pair = await get_evaluation_pair(pipeline.unit_of_work, set_id, pipeline.knowledge_base.id)

    assert pair.baseline is not None and pair.baseline.id == baseline
    assert [run.id for run in pair.active] == [waiting]
    assert (pair.seconds_without_rerank, pair.seconds_with_rerank) == (41, 90)


async def test_실행이_없는_짝은_빈_값을_낸다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)

    pair = await get_evaluation_pair(pipeline.unit_of_work, set_id, pipeline.knowledge_base.id)

    assert (pair.baseline, pair.active) == (None, ())
    assert (pair.seconds_without_rerank, pair.seconds_with_rerank) == (None, None)


@pytest.mark.parametrize(
    ("missing", "code"),
    [
        ("set", ErrorCode.EVALUATION_SET_NOT_FOUND),
        ("knowledge_base", ErrorCode.KNOWLEDGE_BASE_NOT_FOUND),
    ],
)
async def test_세트나_지식베이스가_없는_짝만_찾을_수_없다(
    pipeline: Pipeline, missing: str, code: ErrorCode
) -> None:
    set_id = UUID(int=1) if missing == "set" else await make_set(pipeline)
    knowledge_base_id = UUID(int=2) if missing == "knowledge_base" else pipeline.knowledge_base.id

    with pytest.raises(RequestError) as raised:
        await get_evaluation_pair(pipeline.unit_of_work, set_id, knowledge_base_id)

    assert raised.value.code is code


async def test_짝_목록을_읽는_사이에_기준이_정해져도_기준_여부와_견준_값이_어긋나지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_id = await make_set(pipeline)
    older = await seed_run(pipeline, set_id, (Seeded("가", 2),), at=NOW)
    await seed_run(pipeline, set_id, ONE, at=NOW + timedelta(hours=1))
    list_baselines = PostgresEvaluationRunStore.list_baselines
    switched = False

    async def list_then_set(
        store: PostgresEvaluationRunStore, pairs: Collection[tuple[UUID, UUID]]
    ) -> list[EvaluationRun]:
        # 목록이 기준을 처음 읽은 뒤에 다른 요청이 기준을 정하고 커밋한다.
        nonlocal switched
        found = await list_baselines(store, pairs)
        if not switched:
            switched = True
            await set_evaluation_baseline(pipeline.unit_of_work, older, now=NOW)
        return found

    monkeypatch.setattr(PostgresEvaluationRunStore, "list_baselines", list_then_set)

    (pair,) = await list_evaluation_pairs(pipeline.unit_of_work)

    assert switched
    assert not pair.has_baseline
    assert pair.latest is not None and pair.latest.baseline_comparison is None


async def _daily(pipeline: Pipeline, set_id: UUID) -> EvaluationSchedule:
    return await EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR).create(
        set_id,
        pipeline.knowledge_base.id,
        schedule="0 4 * * *",
        rerank=Rerank.OFF,
        drop_threshold=Decimal("0.02"),
        now=NOW,
    )


async def test_실행_없이_일정만_있는_짝도_목록에_나오고_꺼진_일정도_나온다(
    pipeline: Pipeline,
) -> None:
    with_runs = await make_set(pipeline, name="실행 있음")
    await seed_run(pipeline, with_runs, ONE)
    only_schedule = await make_set(pipeline, name="일정만")
    created = await _daily(pipeline, only_schedule)
    await EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR).update(
        created.id, enabled=Switch.OFF, now=NOW
    )

    pairs = await list_evaluation_pairs(pipeline.unit_of_work)

    # 일정의 식별자(UUIDv7)가 앞 짝의 실행보다 뒤에 만들어졌다.
    assert [pair.eval_set_name for pair in pairs] == ["일정만", "실행 있음"]
    scheduled, ran = pairs
    assert scheduled.schedule is not None
    assert (scheduled.schedule.id, scheduled.schedule.enabled) == (created.id, False)
    assert (scheduled.latest, scheduled.active, scheduled.has_baseline) == (None, None, False)
    assert ran.schedule is None


async def test_짝_하나는_그_짝의_일정을_낸다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    created = await _daily(pipeline, set_id)
    other = await make_set(pipeline, name="다른")

    found = await get_evaluation_pair(pipeline.unit_of_work, set_id, pipeline.knowledge_base.id)
    none = await get_evaluation_pair(pipeline.unit_of_work, other, pipeline.knowledge_base.id)

    assert found.schedule == created
    assert none.schedule is None


async def test_짝의_흐름은_끝난_실행만_요청한_차례로_낸다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    completed = await seed_run(pipeline, set_id, (Seeded("가", 2),), at=NOW)
    failed = await seed_run(
        pipeline, set_id, ONE, status=RunStatus.FAILED, at=NOW + timedelta(hours=1)
    )
    cancelled = await seed_run(
        pipeline, set_id, ONE, status=RunStatus.CANCELLED, at=NOW + timedelta(hours=2)
    )
    skipped = await seed_run(
        pipeline, set_id, ONE, status=RunStatus.NOT_STARTED, at=NOW + timedelta(hours=3)
    )
    await seed_run(pipeline, set_id, ONE, status=RunStatus.RUNNING, at=NOW + timedelta(hours=4))
    await seed_run(pipeline, set_id, ONE, status=RunStatus.QUEUED, at=NOW + timedelta(hours=5))

    detail = await get_evaluation_pair(pipeline.unit_of_work, set_id, pipeline.knowledge_base.id)
    (summary,) = await list_evaluation_pairs(pipeline.unit_of_work)

    assert [(run.id, run.status) for run in detail.trend] == [
        (completed, RunStatus.COMPLETED),
        (failed, RunStatus.FAILED),
        (cancelled, RunStatus.CANCELLED),
        (skipped, RunStatus.NOT_STARTED),
    ]
    assert detail.trend == summary.trend
    first = detail.trend[0]
    assert (first.rerank, first.requested_at, first.started_at) == (False, NOW, NOW)
    assert first.stages["fused"].mrr == 0.5
    assert [dict(run.stages) for run in detail.trend[1:]] == [{}, {}, {}]
    assert detail.trend[3].started_at is None


async def test_흐름은_짝_하나에_30개_목록에_12개까지_가장_최근_것을_낸다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    other = await make_set(pipeline, name="다른 세트")
    seeded = [
        await seed_run(pipeline, set_id, ONE, at=NOW + timedelta(hours=hour)) for hour in range(31)
    ]
    others = [await seed_run(pipeline, other, ONE)]

    detail = await get_evaluation_pair(pipeline.unit_of_work, set_id, pipeline.knowledge_base.id)
    listed = {
        pair.eval_set_id: [run.id for run in pair.trend]
        for pair in await list_evaluation_pairs(pipeline.unit_of_work)
    }

    assert [run.id for run in detail.trend] == seeded[-30:]
    assert listed == {set_id: seeded[-12:], other: others}


async def test_짝의_줄은_기준_실행의_단계별_지표를_함께_낸다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    baseline = await seed_run(pipeline, set_id, (Seeded("가", 2),), at=NOW)
    (before,) = await list_evaluation_pairs(pipeline.unit_of_work)
    await set_evaluation_baseline(pipeline.unit_of_work, baseline, now=NOW)

    (after,) = await list_evaluation_pairs(pipeline.unit_of_work)

    assert before.baseline_stages is None
    assert after.baseline_stages is not None
    assert after.baseline_stages["fused"].mrr == 0.5
