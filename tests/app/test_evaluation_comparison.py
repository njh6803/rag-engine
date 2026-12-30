"""두 평가 실행의 비교(eval-screen 티켓 12, 명세 "비교"). 질의를 맞대는 규칙은 값만으로 보고,
비교 하나의 응답은 실제 테스트 PostgreSQL 위에 순위를 정해 둔 끝난 실행을 넣고 본다.
"""

from uuid import UUID

import pytest
from tests.support.evaluation_run_world import make_set
from tests.support.evaluation_seed import Seeded, fingerprint_of, seed_run, settings
from tests.support.pipeline import Pipeline

from rag_engine.app.evaluation_comparison import (
    Comparison,
    Condition,
    RankChange,
    compare_evaluations,
    match_queries,
)
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.evaluation_queries import QueryStyle
from rag_engine.domain.evaluation_runs import (
    QueryResult,
    RunOutcome,
    RunStatus,
    ScoredQuery,
)


def _scored(number: int, key: str, *, unevaluable: bool = False) -> ScoredQuery:
    outcome = RunOutcome.UNEVALUABLE if unevaluable else RunOutcome.FOUND
    return ScoredQuery(UUID(int=number), fingerprint_of(key), QueryResult(outcome))


def test_지문이_같은_질의가_여럿이면_세트에_놓인_차례대로_하나씩_맞댄다() -> None:
    left = [_scored(1, "가"), _scored(2, "나"), _scored(3, "가"), _scored(4, "가")]
    right = [_scored(11, "가"), _scored(12, "가"), _scored(13, "다")]

    matching = match_queries(left, right)

    assert [(a.id.int, b.id.int) for a, b in matching.pairs] == [(1, 11), (3, 12)]
    assert (matching.left_only, matching.right_only, matching.unevaluable) == (2, 1, 0)


def test_어느_한쪽에서_평가할_수_없는_질의는_맞대지_않고_따로_센다() -> None:
    left = [_scored(1, "가", unevaluable=True), _scored(2, "나"), _scored(3, "다")]
    right = [_scored(11, "가"), _scored(12, "나", unevaluable=True), _scored(13, "다")]

    matching = match_queries(left, right)

    assert [(a.id.int, b.id.int) for a, b in matching.pairs] == [(3, 13)]
    assert (matching.left_only, matching.right_only, matching.unevaluable) == (0, 0, 2)


async def _compare(
    pipeline: Pipeline, left: UUID, right: UUID, stage: str | None = None
) -> Comparison:
    return await compare_evaluations(pipeline.unit_of_work, left, right, stage)


async def test_순위가_바뀐_질의를_다섯_갈래로_가른다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    left = await seed_run(
        pipeline,
        set_id,
        (
            Seeded("놓침", 3),
            Seeded("찾음", None),
            Seeded("내림", 1),
            Seeded("올림", 5),
            Seeded("그대로", 2),
            Seeded("둘다없음", None),
        ),
    )
    right = await seed_run(
        pipeline,
        set_id,
        (
            Seeded("놓침", None),
            Seeded("찾음", 4),
            Seeded("내림", 2),
            Seeded("올림", 1),
            Seeded("그대로", 2),
            Seeded("둘다없음", None),
        ),
    )

    changes = (await _compare(pipeline, left, right)).rank_changes

    assert {kind: [item.query for item in group.queries] for kind, group in changes.items()} == {
        RankChange.NEWLY_MISSED: ["놓침"],
        RankChange.NEWLY_FOUND: ["찾음"],
        RankChange.MOVED_DOWN: ["내림"],
        RankChange.MOVED_UP: ["올림"],
        RankChange.UNCHANGED: ["그대로", "둘다없음"],
    }
    missed = changes[RankChange.NEWLY_MISSED].queries[0]
    assert (missed.left_rank, missed.right_rank) == (3, None)


async def test_갈래마다_처음_50건과_전체_수를_낸다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    keys = [f"질의 {number:03}" for number in range(60)]
    left = await seed_run(pipeline, set_id, [Seeded(key, 1) for key in keys])
    right = await seed_run(pipeline, set_id, [Seeded(key, None) for key in keys])

    missed = (await _compare(pipeline, left, right)).rank_changes[RankChange.NEWLY_MISSED]

    assert missed.total == 60
    assert [item.query for item in missed.queries] == keys[:50]


async def test_견준_질의의_수_넷과_함께_든_질의만의_지표를_낸다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    left = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1), Seeded("나", None), Seeded("왼", 1), Seeded("뺌", 1)),
    )
    right = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1), Seeded("나", 1), Seeded("오", None), Seeded("뺌", unevaluable=True)),
    )

    compared = await _compare(pipeline, left, right)

    counts = compared.counts
    assert (counts.common, counts.left_only, counts.right_only, counts.unevaluable) == (2, 1, 1, 1)
    metrics = compared.metrics
    assert metrics is not None
    assert (metrics.left.hit_at_1, metrics.right.hit_at_1) == (0.5, 1.0)
    assert metrics.difference.hit_at_1 == 0.5


async def test_함께_든_질의가_없으면_지표가_없다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    left = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    right = await seed_run(pipeline, set_id, (Seeded("나", 1),))

    compared = await _compare(pipeline, left, right)

    assert compared.metrics is None
    assert (compared.styles, compared.tags) == ({}, {})


async def test_문체와_꼬리표의_표는_오른쪽_실행의_것으로_묶는다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    left = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", None, tags=("옛",), style=QueryStyle.KEYWORD), Seeded("나", 1)),
    )
    right = await seed_run(
        pipeline, set_id, (Seeded("가", 1, tags=("새",)), Seeded("나", 1, tags=("새",)))
    )

    compared = await _compare(pipeline, left, right)

    assert set(compared.tags) == {"새"}
    assert (compared.tags["새"].left.hit_at_1, compared.tags["새"].right.hit_at_1) == (0.5, 1.0)
    assert set(compared.styles) == {"sentence"}
    assert compared.styles["sentence"].left.queries == 2


async def test_지식베이스가_다른_두_실행도_견주고_다른_조건만_줄로_낸다(
    pipeline: Pipeline,
) -> None:
    other, _ = await pipeline.add_knowledge_base("other")
    set_id = await make_set(pipeline)
    left = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1),),
        run_settings=settings(
            chunking={"strategy": "recursive", "max_tokens": 400, "overlap_tokens": 32}
        ),
    )
    right = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1), Seeded("나", 1)),
        knowledge_base=other,
        rerank=True,
        run_settings=settings(
            index_version_number=2,
            index_version_id=UUID(int=2),
            chunking={
                "strategy": "recursive",
                "max_tokens": 400,
                "overlap_tokens": 64,
                "모르는_칸": "값",
            },
            reranker_enabled=True,
            reranker_model="test-reranker",
        ),
    )

    compared = await _compare(pipeline, left, right)

    found = {(item.condition, item.field): (item.left, item.right) for item in compared.differences}
    assert found == {
        (Condition.KNOWLEDGE_BASE, None): ("default", "other"),
        (Condition.INDEX_VERSION, None): (1, 2),
        (Condition.CHUNKING, "overlap_tokens"): (32, 64),
        (Condition.CHUNKING, "모르는_칸"): (None, "값"),
        (Condition.RERANKER, "enabled"): (False, True),
        (Condition.RERANKER, "model"): (None, "test-reranker"),
        (Condition.RERANK_MEASURED, None): (False, True),
        (Condition.EVALUATION_SET, None): (None, None),
    }
    assert compared.same_conditions == (
        Condition.EMBEDDING_MODEL,
        Condition.MIN_SCORE,
        Condition.CANDIDATES,
    )


async def test_지식베이스가_달라도_색인_버전의_번호가_같으면_줄로_내지_않는다(
    pipeline: Pipeline,
) -> None:
    other, _ = await pipeline.add_knowledge_base("other")
    set_id = await make_set(pipeline)
    left = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    right = await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1),),
        knowledge_base=other,
        run_settings=settings(index_version_id=UUID(int=2)),
    )

    compared = await _compare(pipeline, left, right)

    assert [item.condition for item in compared.differences] == [Condition.KNOWLEDGE_BASE]
    assert Condition.INDEX_VERSION in compared.same_conditions


async def test_단계를_적지_않으면_둘_다_잰_가장_뒤의_단계를_견준다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    without = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    with_rerank = await seed_run(pipeline, set_id, (Seeded("가", 1),), rerank=True)

    mixed = await _compare(pipeline, without, with_rerank)
    both = await _compare(pipeline, with_rerank, with_rerank)

    assert (mixed.stage, mixed.comparable_stages) == ("fused", ("vector", "keyword", "fused"))
    assert both.stage == "rerank"


@pytest.mark.parametrize("stage", ["rerank", "min_score"])
async def test_한쪽만_잰_단계를_물으면_거절한다(pipeline: Pipeline, stage: str) -> None:
    set_id = await make_set(pipeline)
    left = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    right = await seed_run(pipeline, set_id, (Seeded("가", 1),), rerank=True)

    with pytest.raises(InvalidInput) as raised:
        await _compare(pipeline, left, right, stage)

    assert raised.value.loc == ("stage",)


async def test_없는_실행이나_끝나지_않은_실행은_견주지_않는다(pipeline: Pipeline) -> None:
    set_id = await make_set(pipeline)
    done = await seed_run(pipeline, set_id, (Seeded("가", 1),))
    queued = await seed_run(pipeline, set_id, (Seeded("가", 1),), status=RunStatus.QUEUED)

    with pytest.raises(RequestError) as missing:
        await _compare(pipeline, done, UUID(int=1))
    with pytest.raises(RequestError) as unfinished:
        await _compare(pipeline, queued, done)

    assert missing.value.code is ErrorCode.EVALUATION_RUN_NOT_FOUND
    assert unfinished.value.code is ErrorCode.EVALUATION_NOT_COMPLETED
