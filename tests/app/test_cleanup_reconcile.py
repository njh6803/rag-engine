"""정리 작업의 일곱째 단계: 지식베이스마다 맞추기 작업을 하나씩 넣는다(group-kb 티켓 04).

하루에 한 번 도는 정리 작업이, 지식베이스 소속을 바꾼 요청이 맞추기 작업을 넣지 못했거나 작업이
끝내 실패한 경우를 이어 주는 안전망이다. 이미 대기 중인 맞추기 작업이 있으면 새로 늘리지 않는다.
"""

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import claim_cleanup, cleanup_deps, run_cleanup_at
from tests.support.pipeline import Pipeline

from rag_engine.app.cleanup import run_cleanup
from rag_engine.domain.errors import AttemptLostError


async def _queued_reconcile_targets(pipeline: Pipeline) -> list[str | None]:
    """대기 중인 맞추기 작업이 맡은 지식베이스 UUID를 글자로 낸다."""
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT options ->> 'knowledge_base_id' AS target FROM jobs"
                " WHERE kind = 'reconcile_knowledge_base' AND status = 'queued'"
                " ORDER BY target"
            )
        )
        return [row.target for row in rows]


async def test_지식베이스마다_맞추기_작업을_하나씩_넣는다(pipeline: Pipeline) -> None:
    group = await pipeline.add_group("둘째 그룹")
    second, _ = await pipeline.add_knowledge_base("둘째", group)

    counts = await run_cleanup_at(pipeline)

    assert counts.reconcile_jobs_requested == 2
    assert await _queued_reconcile_targets(pipeline) == sorted(
        [str(pipeline.knowledge_base.id), str(second.id)]
    )


async def test_대기_중인_맞추기_작업이_있으면_더_넣지_않는다(pipeline: Pipeline) -> None:
    await run_cleanup_at(pipeline)

    # 맞추기 작업을 꺼내지 않은 채 정리 작업이 다시 돌아도 지식베이스마다 하나뿐이다.
    await run_cleanup_at(pipeline, days_later=1)

    assert await _queued_reconcile_targets(pipeline) == [str(pipeline.knowledge_base.id)]


async def test_작업_담당_기록을_잃은_정리_작업은_맞추기_작업을_넣지_않는다(
    pipeline: Pipeline,
) -> None:
    claimed = await claim_cleanup(pipeline)
    # 기한이 끝나 다른 작업자가 가져간 것처럼 시도 횟수를 올린다.
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE jobs SET attempts = attempts + 1 WHERE id = :id"), {"id": claimed.id}
        )

    with pytest.raises(AttemptLostError):
        await run_cleanup(cleanup_deps(pipeline), claimed)

    assert await _queued_reconcile_targets(pipeline) == []
