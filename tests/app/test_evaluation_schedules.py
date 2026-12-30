"""평가 일정을 만들고 고치고 지우는 유스케이스와 미리 보기(eval-screen 티켓 18, 명세 "일정과 알림").

실제 테스트 PostgreSQL 위에서 돈다. 계산기는 서울 시각이고 "지금"은 시험이 넘기는 값이다. 일정의
회차는 `test_evaluation_schedule_check.py`가 본다.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.evaluation_run_world import (
    Query,
    index_both,
    make_set,
    passage,
)
from tests.support.evaluation_seed import Seeded, seed_run, settings
from tests.support.pipeline import Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.app.evaluation_runs import Rerank, get_evaluation_run, set_evaluation_baseline
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.app.schedule_check import check_evaluation_schedules
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.identifiers import new_id

# `NOW`(2026-11-11 수요일 09:00 UTC)는 서울로 18:00이다. 매주 월요일 03:00은 11-16 03:00(서울)이고
# UTC로 11-15 18:00, 매일 04:00은 11-12 04:00(서울)이고 UTC로 11-11 19:00이다.
MONDAY = "0 3 * * 1"
DAILY = "0 4 * * *"
NEXT_MONDAY = datetime(2026, 11, 15, 18, 0, tzinfo=UTC)
NEXT_DAY = datetime(2026, 11, 11, 19, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
async def _indexed(pipeline: Pipeline) -> None:
    """질의의 기대 근거는 색인된 문서를 가리켜야 저장된다."""
    await index_both(pipeline)


def _schedules(pipeline: Pipeline) -> EvaluationSchedules:
    return EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR)


async def _update_knowledge_bases(pipeline: Pipeline, column: str, *, value: object) -> None:
    statement = sa.text(f"UPDATE knowledge_bases SET {column} = :value")
    async with pipeline.engine.begin() as connection:
        await connection.execute(statement, {"value": value})


async def _set(pipeline: Pipeline, name: str | None = None) -> UUID:
    return await make_set(pipeline, Query("출장 숙박비", (passage(),)), name=name)


async def _create(
    pipeline: Pipeline,
    set_id: UUID,
    *,
    schedule: str = MONDAY,
    rerank: Rerank = Rerank.SETTING,
    drop_threshold: Decimal = Decimal("0.02"),
    now: datetime = NOW,
) -> EvaluationSchedule:
    return await _schedules(pipeline).create(
        set_id,
        pipeline.knowledge_base.id,
        schedule=schedule,
        rerank=rerank,
        drop_threshold=drop_threshold,
        now=now,
    )


async def test_만든_일정은_켜진_채로_다음_때와_켠_때를_가진다(pipeline: Pipeline) -> None:
    set_id = await _set(pipeline)

    created = await _create(pipeline, set_id, drop_threshold=Decimal("0.015"))

    assert (created.enabled, created.schedule, created.drop_threshold) == (
        True,
        MONDAY,
        Decimal("0.015"),
    )
    assert (created.next_run_at, created.last_enabled_at) == (NEXT_MONDAY, NOW)
    assert (created.eval_set_id, created.knowledge_base_id) == (
        set_id,
        pipeline.knowledge_base.id,
    )


@pytest.mark.parametrize("enabled", [True, False])
async def test_리랭크까지_잴지를_적지_않으면_지식베이스의_리랭커_사용_설정을_따른다(
    pipeline: Pipeline, *, enabled: bool
) -> None:
    await _update_knowledge_bases(pipeline, "reranker_enabled", value=enabled)

    created = await _create(pipeline, await _set(pipeline))

    assert created.rerank is enabled


async def test_같은_짝의_둘째_일정은_거절한다(pipeline: Pipeline) -> None:
    set_id = await _set(pipeline)
    await _create(pipeline, set_id)

    with pytest.raises(RequestError) as refused:
        await _create(pipeline, set_id, schedule=DAILY)

    assert refused.value.code is ErrorCode.EVALUATION_SCHEDULE_EXISTS


async def test_다른_세트의_일정은_같은_지식베이스에_또_만들_수_있다(pipeline: Pipeline) -> None:
    await _create(pipeline, await _set(pipeline, "가"))

    await _create(pipeline, await _set(pipeline, "나"))


async def test_없는_세트나_지식베이스에는_일정을_만들지_못한다(pipeline: Pipeline) -> None:
    set_id = await _set(pipeline)

    with pytest.raises(RequestError) as no_set:
        await _create(pipeline, new_id())
    with pytest.raises(RequestError) as no_knowledge_base:
        await _schedules(pipeline).create(
            set_id,
            new_id(),
            schedule=MONDAY,
            rerank=Rerank.OFF,
            drop_threshold=Decimal("0.02"),
            now=NOW,
        )

    assert no_set.value.code is ErrorCode.EVALUATION_SET_NOT_FOUND
    assert no_knowledge_base.value.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND


async def test_틀린_일정은_다른_예약과_같은_검증_오류다(pipeline: Pipeline) -> None:
    set_id = await _set(pipeline)

    with pytest.raises(InvalidInput) as refused:
        await _create(pipeline, set_id, schedule="0 3 * *")

    assert (refused.value.loc, refused.value.kind) == (("schedule",), "invalid_schedule")


async def test_색인되지_않고_질의가_없어도_일정은_저장된다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    await _update_knowledge_bases(pipeline, "current_index_version_id", value=None)

    created = await _create(pipeline, set_id, rerank=Rerank.ON)

    assert created.enabled


async def test_끄면_다음_때가_비고_켜면_그때부터_다시_세고_켠_때를_적는다(
    pipeline: Pipeline,
) -> None:
    created = await _create(pipeline, await _set(pipeline))
    later = NOW + timedelta(days=10)

    disabled = await _schedules(pipeline).update(created.id, enabled=Switch.OFF, now=later)
    again = await _schedules(pipeline).update(
        created.id, enabled=Switch.ON, now=later + timedelta(minutes=1)
    )

    assert (disabled.enabled, disabled.next_run_at, disabled.last_enabled_at) == (False, None, NOW)
    assert again.enabled
    assert again.next_run_at is not None and again.next_run_at > later
    assert again.last_enabled_at == later + timedelta(minutes=1)


async def test_이미_켜진_일정을_또_켜면_켠_때와_다음_때가_그대로다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, await _set(pipeline))

    same = await _schedules(pipeline).update(
        created.id, enabled=Switch.ON, now=NOW + timedelta(days=30)
    )

    assert (same.next_run_at, same.last_enabled_at) == (NEXT_MONDAY, NOW)


async def test_때를_고치면_고친_때부터_다시_세고_같은_때를_보내면_밀린_회차를_버리지_않는다(
    pipeline: Pipeline,
) -> None:
    created = await _create(pipeline, await _set(pipeline))
    # 다음 때(NEXT_MONDAY)가 지났고 작업자가 아직 회차를 넣지 않은 시각이다.
    overdue = NEXT_MONDAY + timedelta(minutes=1)

    same = await _schedules(pipeline).update(created.id, schedule=MONDAY, now=overdue)
    changed = await _schedules(pipeline).update(created.id, schedule=DAILY, now=NOW)

    assert same.next_run_at == NEXT_MONDAY, f"다음 때가 {same.next_run_at:%m-%d}로 옮겨졌다"
    assert (changed.schedule, changed.next_run_at) == (DAILY, NEXT_DAY)


async def test_폭과_잴_곳을_고치고_꺼진_일정의_때를_고쳐도_다음_때는_빈_채다(
    pipeline: Pipeline,
) -> None:
    created = await _create(pipeline, await _set(pipeline), rerank=Rerank.OFF)
    await _schedules(pipeline).update(created.id, enabled=Switch.OFF, now=NOW)

    changed = await _schedules(pipeline).update(
        created.id, schedule=DAILY, rerank=Switch.ON, drop_threshold=Decimal("0.05"), now=NOW
    )

    assert (changed.schedule, changed.rerank, changed.drop_threshold) == (
        DAILY,
        True,
        Decimal("0.05"),
    )
    assert (changed.enabled, changed.next_run_at) == (False, None)


async def test_틀린_때로_고치면_거절하고_그대로_둔다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, await _set(pipeline))

    with pytest.raises(InvalidInput) as refused:
        await _schedules(pipeline).update(created.id, schedule="x", now=NOW)
    assert (refused.value.loc, refused.value.kind) == (("schedule",), "invalid_schedule")

    same = await _schedules(pipeline).update(created.id, now=NOW)
    assert same.schedule == MONDAY


async def test_없는_일정은_고치지도_지우지도_못한다(pipeline: Pipeline) -> None:
    with pytest.raises(RequestError) as updated:
        await _schedules(pipeline).update(new_id(), enabled=Switch.OFF, now=NOW)
    with pytest.raises(RequestError) as deleted:
        await _schedules(pipeline).delete(new_id())

    assert updated.value.code is ErrorCode.EVALUATION_SCHEDULE_NOT_FOUND
    assert deleted.value.code is ErrorCode.EVALUATION_SCHEDULE_NOT_FOUND


async def test_일정을_지워도_그_일정으로_돈_실행과_기준_실행이_남는다(pipeline: Pipeline) -> None:
    set_id = await _set(pipeline)
    created = await _create(pipeline, set_id)
    scheduled = await seed_run(pipeline, set_id, (Seeded("가", 1),), schedule_id=created.id)
    baseline = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    await set_evaluation_baseline(pipeline.unit_of_work, baseline, now=NOW)

    await _schedules(pipeline).delete(created.id)

    assert (await get_evaluation_run(pipeline.unit_of_work, scheduled)).run.schedule_id is None
    assert (await get_evaluation_run(pipeline.unit_of_work, baseline)).run.is_baseline
    # 일정이 없어졌으니 같은 짝에 다시 만들 수 있다.
    await _create(pipeline, set_id)


@pytest.mark.parametrize("status", ["queued", "running"])
async def test_일정을_꺼도_지워도_대기_중이거나_도는_회차는_그대로다(
    pipeline: Pipeline, status: str
) -> None:
    set_id = await _set(pipeline)
    created = await _create(pipeline, set_id, schedule=DAILY)
    rounds = check_evaluation_schedules(
        pipeline.unit_of_work,
        SEOUL_CALCULATOR,
        reranker_installed=False,
        now=NOW + timedelta(days=1),
    )
    [handled] = [item async for item in rounds]
    if status == "running":
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.evaluation_runs.record_start(
                handled.run_id,
                settings(),
                NOW,
                eval_set_name="세트",
                knowledge_base_name=pipeline.knowledge_base.name,
            )

    await _schedules(pipeline).update(created.id, enabled=Switch.OFF, now=NOW)
    await _schedules(pipeline).delete(created.id)

    run = (await get_evaluation_run(pipeline.unit_of_work, handled.run_id)).run
    assert (run.status.value, run.schedule_id) == (status, None)
    async with pipeline.engine.connect() as connection:
        jobs = await connection.execute(
            sa.text("SELECT status FROM jobs WHERE kind = 'run_evaluation'")
        )
        assert [row[0] for row in jobs] == ["queued"]


def test_미리_보기는_지금보다_뒤의_때_셋을_낸다(pipeline: Pipeline) -> None:
    runs = _schedules(pipeline).preview(DAILY, NOW)

    assert runs == [NEXT_DAY, NEXT_DAY + timedelta(days=1), NEXT_DAY + timedelta(days=2)]


def test_미리_보기도_틀린_때는_검증_오류다(pipeline: Pipeline) -> None:
    with pytest.raises(InvalidInput) as refused:
        _schedules(pipeline).preview("bad", NOW)

    assert (refused.value.loc, refused.value.kind) == (("schedule",), "invalid_schedule")
