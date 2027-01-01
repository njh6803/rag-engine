"""LLM 관련성 판정(eval-screen 티켓 23, 명세 "LLM 관련성 판정", "일이 겹칠 때").

실제 테스트 PostgreSQL 위에서 평가를 끝까지 돌리고, 판정 작업을 작업자의 `process_job`으로 돌린다.
판정기는 받은 호출을 기억하는 가짜다.
"""

import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.evaluation_run_world import (
    LEAVE,
    LEAVE_KEY,
    STARTER,
    TRAVEL,
    Query,
    index_file,
    make_set,
    passage,
    process,
    read_run,
    start,
)
from tests.support.gated_connectors import AfterCommitUnitOfWork
from tests.support.interleaving import PausingUnitOfWork
from tests.support.judgment_world import (
    IDENTITY,
    QUERIES,
    WELFARE,
    ScriptedJudge,
    allow_export,
    completed_run,
    gather_at,
    index_three,
    judge_queued,
    judging_deps,
    judgment_jobs,
    report,
    request_judgment,
    verdicts,
)
from tests.support.pipeline import BACKOFF_BASE_SECONDS, LEASE_SECONDS, Pipeline
from tests.support.reindex import start_until_blocked
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.evaluation_runs import (
    Rerank,
    StartRequest,
    cancel_evaluation,
    cancel_evaluation_judgment,
    delete_evaluation_run,
    start_evaluation,
    start_evaluation_judgment,
)
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.app.evaluation_sets import delete_evaluation_set
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.app.schedule_check import check_evaluation_schedules
from rag_engine.domain.errors import (
    ErrorCode,
    EvaluationInProgressError,
    JudgeFailureCategory,
    JudgeRejected,
    JudgeUnavailable,
    RequestError,
)
from rag_engine.domain.evaluation_judgments import JudgeIdentity, JudgmentStatus
from rag_engine.domain.evaluation_runs import RunOwner, RunStatus
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")


async def _ready(pipeline: Pipeline) -> None:
    await index_three(pipeline)
    await allow_export(pipeline)


def _rejection(number: int, query: str, text: str) -> Exception:
    del number, query, text
    return JudgeRejected(JudgeFailureCategory.AUTHENTICATION, "인증 실패")


def _unanswered(number: int, query: str, text: str) -> Exception:
    del number, query, text
    return JudgeUnavailable(JudgeFailureCategory.USAGE_LIMIT, "한도 초과")


def _code(error: pytest.ExceptionInfo[RequestError]) -> ErrorCode:
    return error.value.code


async def _start_judged(pipeline: Pipeline, set_id: UUID, *, configured: bool = True) -> UUID:
    """판정까지 걸어 평가를 시작하는 요청."""
    await reflect(pipeline)
    return await start_evaluation(
        pipeline.unit_of_work,
        StartRequest(
            eval_set_id=set_id,
            knowledge_base_id=pipeline.knowledge_base.id,
            rerank=Rerank.OFF,
            started_by=STARTER,
            judge=True,
        ),
        reranker_installed=True,
        judge_configured=configured,
        request_id=new_id(),
        now=NOW,
    )


async def test_시작할_때_건_판정은_평가가_끝나면_돌고_참고_숫자_둘을_낸다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    judge = ScriptedJudge(relevant=(LEAVE,))
    run_id = await completed_run(pipeline, judge, ask_judgment=True)
    queued = await report(pipeline, run_id)
    assert queued.run.judgment.status is JudgmentStatus.QUEUED
    assert judge.calls == []

    await judge_queued(pipeline, judge)

    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.COMPLETED
    assert done.run.judgment.model == IDENTITY.model
    tally = done.judgment_tally
    # 질의 셋마다 조각 셋(문서 셋)이다. 관련 있다고 본 것은 휴가의 글이 든 조각 셋이다.
    assert (tally.total, tally.judged, tally.relevant) == (9, 9, 3)
    assert (tally.reached, tally.reached_relevant) == (3, 1)
    assert await judgment_jobs(pipeline) == [("succeeded", None, 1)]
    assert done.run.metrics == queued.run.metrics


async def test_LLM에는_질의의_글과_절_경로를_붙인_조각의_글만_간다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    judge = ScriptedJudge()
    await completed_run(pipeline, judge, ask_judgment=True)

    await judge_queued(pipeline, judge)

    queries = {query.text for query in QUERIES}
    assert {query for query, _ in judge.calls} == queries
    assert {text for _, text in judge.calls} == {
        f"휴가\n\n{LEAVE}",
        f"출장\n\n{TRAVEL}",
        f"복지\n\n{WELFARE}",
    }
    sent = " ".join(part for call in judge.calls for part in call)
    assert LEAVE_KEY not in sent and "default" not in sent


async def test_걸_수_없는_까닭마다_거절하고_판정기를_부르지_않는다(pipeline: Pipeline) -> None:
    await index_three(pipeline)
    set_id = await make_set(pipeline, *QUERIES)
    queued = await start(pipeline, set_id)
    judge = ScriptedJudge()

    with pytest.raises(RequestError) as not_completed:
        await request_judgment(pipeline, queued)
    assert _code(not_completed) is ErrorCode.EVALUATION_NOT_COMPLETED
    await process(judging_deps(pipeline, judge), await pipeline.claim())
    with pytest.raises(RequestError) as not_allowed:
        await request_judgment(pipeline, queued)
    assert _code(not_allowed) is ErrorCode.LLM_EXPORT_NOT_ALLOWED
    await allow_export(pipeline)
    with pytest.raises(RequestError) as not_configured:
        await request_judgment(pipeline, queued, identity=None)
    assert _code(not_configured) is ErrorCode.JUDGE_NOT_CONFIGURED
    await request_judgment(pipeline, queued)
    with pytest.raises(RequestError) as running:
        await request_judgment(pipeline, queued)
    assert _code(running) is ErrorCode.JUDGMENT_IN_PROGRESS
    with pytest.raises(RequestError) as missing:
        await request_judgment(pipeline, new_id())
    assert _code(missing) is ErrorCode.EVALUATION_RUN_NOT_FOUND
    assert judge.calls == []


@pytest.mark.parametrize(
    ("allowed", "configured", "code"),
    [
        (False, True, ErrorCode.LLM_EXPORT_NOT_ALLOWED),
        (True, False, ErrorCode.JUDGE_NOT_CONFIGURED),
    ],
)
async def test_판정까지_걸_수_없으면_평가를_시작하지_않는다(
    pipeline: Pipeline, *, allowed: bool, configured: bool, code: ErrorCode
) -> None:
    await index_three(pipeline)
    await allow_export(pipeline, allowed=allowed)
    set_id = await make_set(pipeline, *QUERIES)

    with pytest.raises(RequestError) as refused:
        await _start_judged(pipeline, set_id, configured=configured)

    assert _code(refused) is code
    async with pipeline.engine.connect() as connection:
        count = await connection.execute(sa.text("SELECT count(*) FROM eval_runs"))
        assert count.scalar_one() == 0


@pytest.mark.parametrize(
    ("allowed", "configured", "code"),
    [
        (False, True, ErrorCode.LLM_EXPORT_NOT_ALLOWED),
        (True, False, ErrorCode.JUDGE_NOT_CONFIGURED),
    ],
)
async def test_걸어_둔_판정은_끝날_때_안_되면_건너뜀으로_적고_평가는_끝난다(
    pipeline: Pipeline, *, allowed: bool, configured: bool, code: ErrorCode
) -> None:
    await _ready(pipeline)
    set_id = await make_set(pipeline, *QUERIES)
    judge = ScriptedJudge()
    run_id = await _start_judged(pipeline, set_id)
    await allow_export(pipeline, allowed=allowed)

    await process(judging_deps(pipeline, judge if configured else None), await pipeline.claim())

    run = await read_run(pipeline, run_id)
    assert run.status is RunStatus.COMPLETED
    assert (run.judgment.status, run.judgment.skip_reason) == (JudgmentStatus.SKIPPED, code)
    assert await judgment_jobs(pipeline) == []
    assert judge.calls == []


async def test_평가를_취소하면_걸어_둔_판정은_하지_않음으로_남는다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    set_id = await make_set(pipeline, *QUERIES)
    run_id = await _start_judged(pipeline, set_id)

    await cancel_evaluation(pipeline.unit_of_work, run_id, cancelled_by=STARTER, now=NOW)

    assert (await read_run(pipeline, run_id)).judgment.status is JudgmentStatus.NONE
    assert await judgment_jobs(pipeline) == []


async def test_요청은_넷까지_함께_보내고_도는_동안_허용을_끄면_새_요청이_없다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    reached = asyncio.Event()

    async def turn_off(number: int) -> None:
        if number == 4:
            await allow_export(pipeline, allowed=False)
        await gather_at(4, reached, number)

    judge = ScriptedJudge(act=turn_off)
    await judge_queued(pipeline, judge)

    done = await report(pipeline, run_id)
    sent = (len(judge.calls), judge.peak)
    assert sent == (4, 4), f"보낸 요청과 동시 요청의 수: {sent}"
    assert done.run.judgment.status is JudgmentStatus.STOPPED
    assert done.run.judgment.failure_code is ErrorCode.LLM_EXPORT_NOT_ALLOWED
    assert (done.judgment_tally.judged, len(await verdicts(pipeline))) == (4, 4)
    assert await judgment_jobs(pipeline) == [("failed", "llm_export_not_allowed", 1)]


@pytest.mark.parametrize("how", ["그룹에서_빠짐", "임시_삭제", "완전_삭제"])
async def test_지식베이스의_문서가_아니게_된_조각은_보내지_않고_분모에서_뺀다(
    pipeline: Pipeline, how: str
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    other = await pipeline.add_group("바깥 그룹")
    async with pipeline.engine.begin() as connection:
        document_id = (
            await connection.execute(
                sa.text("SELECT id FROM documents WHERE key = :key"), {"key": LEAVE_KEY}
            )
        ).scalar_one()
        if how == "그룹에서_빠짐":
            await connection.execute(
                sa.text("UPDATE documents SET group_id = :group WHERE id = :id"),
                {"group": other.id, "id": document_id},
            )
        elif how == "임시_삭제":
            await connection.execute(
                sa.text("UPDATE documents SET deleted_at = :now WHERE id = :id"),
                {"now": NOW, "id": document_id},
            )
        else:
            await connection.execute(
                sa.text(
                    "UPDATE eval_run_hits SET content = NULL, section_path = NULL"
                    " WHERE document_id = :id"
                ),
                {"id": document_id},
            )
    await request_judgment(pipeline, run_id)
    judge = ScriptedJudge()

    await judge_queued(pipeline, judge)

    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.COMPLETED
    leaked = [text for _, text in judge.calls if LEAVE in text]
    assert not leaked, f"빠진 문서의 조각을 보낸 수: {len(leaked)}"
    assert (len(judge.calls), done.judgment_tally.total, done.judgment_tally.judged) == (6, 6, 6)


async def test_판정한_쌍은_다시_보내지_않고_기록에는_글이_없다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    first = ScriptedJudge()
    run_id = await completed_run(pipeline, first, ask_judgment=True)
    await judge_queued(pipeline, first)
    second = ScriptedJudge()
    again = await completed_run(pipeline, second, ask_judgment=True)

    await judge_queued(pipeline, second)

    assert (len(first.calls), len(second.calls)) == (9, 0)
    done = await report(pipeline, again)
    assert done.run.judgment.status is JudgmentStatus.COMPLETED
    assert done.judgment_tally == (await report(pipeline, run_id)).judgment_tally
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(sa.text("SELECT * FROM eval_judgments"))
        records = rows.mappings().all()
    assert len(records) == 9
    stored = " ".join(str(value) for record in records for value in record.values())
    assert not any(text in stored for text in (LEAVE, TRAVEL, WELFARE, QUERIES[0].text))


async def test_조각_글이_같아도_질의가_다르면_다시_보낸다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    first = ScriptedJudge()
    await completed_run(pipeline, first, ask_judgment=True)
    await judge_queued(pipeline, first)
    second = ScriptedJudge()
    await completed_run(
        pipeline,
        second,
        queries=(Query("휴가는 언제 생기나", (passage(),)),),
        ask_judgment=True,
    )

    await judge_queued(pipeline, second)

    assert len(second.calls) == 3


async def test_모델이_다르면_판정값을_비우고_같으면_이어서_판정한다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    await judge_queued(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    same = ScriptedJudge()
    await judge_queued(pipeline, same)
    assert same.calls == []
    assert len(await verdicts(pipeline)) == 9
    other = JudgeIdentity("claude-other", 1)

    await request_judgment(pipeline, run_id, identity=other)

    assert await verdicts(pipeline) == []
    changed = ScriptedJudge()
    job = await pipeline.claim()
    await process(judging_deps(pipeline, changed, identity=other), job)
    assert len(changed.calls) == 9


@pytest.mark.parametrize(
    ("configured", "code"),
    [
        (True, ErrorCode.EVALUATION_SETTINGS_CHANGED),
        (False, ErrorCode.JUDGE_NOT_CONFIGURED),
    ],
)
async def test_설정이_다른_작업자는_요청_없이_실패로_끝낸다(
    pipeline: Pipeline, *, configured: bool, code: ErrorCode
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    judge = ScriptedJudge()
    deps = judging_deps(
        pipeline, judge if configured else None, identity=JudgeIdentity("claude-other", 1)
    )

    await process(deps, await pipeline.claim())

    done = await report(pipeline, run_id)
    assert (done.run.judgment.status, done.run.judgment.failure_code) == (
        JudgmentStatus.FAILED,
        code,
    )
    assert judge.calls == []
    assert await judgment_jobs(pipeline) == [("failed", code.value, 1)]


async def test_일시_실패는_요청마다_세_번_다시_보내고_다_쓰면_실패로_닫는다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge(), queries=QUERIES[:1])
    await request_judgment(pipeline, run_id)
    judge = ScriptedJudge(fail=_unanswered)

    await judge_queued(pipeline, judge, retry=RetryPolicy(1, BACKOFF_BASE_SECONDS))

    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.FAILED
    assert done.run.judgment.failure_code is ErrorCode.JUDGE_UNAVAILABLE
    assert done.run.judgment.failure_category is JudgeFailureCategory.USAGE_LIMIT
    assert len(judge.calls) == 4 * 3
    assert await judgment_jobs(pipeline) == [("failed", "judge_unavailable", 1)]


async def test_판정값을_새로_저장한_시도의_일시_실패는_시도_횟수에_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)

    def welfare_fails(number: int, query: str, text: str) -> Exception | None:
        del number, query
        return _unanswered(0, "", "") if WELFARE in text else None

    await judge_queued(pipeline, ScriptedJudge(fail=welfare_fails))

    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.RUNNING
    assert await judgment_jobs(pipeline) == [("queued", "judge_unavailable", 0)]
    judged = done.judgment_tally.judged
    assert judged > 0
    pipeline.clock[0] = NOW + timedelta(hours=1)
    rest = ScriptedJudge()
    await judge_queued(pipeline, rest)
    assert len(rest.calls) == 9 - judged
    assert (await report(pipeline, run_id)).run.judgment.status is JudgmentStatus.COMPLETED


async def test_거절이_연이어_다섯_번이면_판정을_실패로_끝낸다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    judge = ScriptedJudge(fail=_rejection)

    await judge_queued(pipeline, judge)

    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.FAILED
    assert done.run.judgment.failure_code is ErrorCode.JUDGE_REJECTED
    assert done.run.judgment.failure_category is JudgeFailureCategory.AUTHENTICATION
    assert 5 <= len(judge.calls) < 9
    assert (done.judgment_tally.judged, done.judgment_tally.relevant_rate) == (0, None)
    assert done.run.status is RunStatus.COMPLETED
    assert await judgment_jobs(pipeline) == [("failed", "judge_rejected", 1)]


async def test_거절_하나는_그_조각만_건너뛰고_판정은_끝난다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)

    def first_fails(number: int, query: str, text: str) -> Exception | None:
        return _rejection(number, query, text) if number == 1 else None

    await judge_queued(pipeline, ScriptedJudge(fail=first_fails))

    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.COMPLETED
    assert (done.judgment_tally.total, done.judgment_tally.judged) == (9, 8)


async def test_예상하지_못한_오류도_판정을_실패로_닫는다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)

    def broken(number: int, query: str, text: str) -> Exception:
        del number, query, text
        return RuntimeError("예상하지 못한 오류")

    await judge_queued(pipeline, ScriptedJudge(fail=broken))

    done = await report(pipeline, run_id)
    assert (done.run.judgment.status, done.run.judgment.failure_code) == (
        JudgmentStatus.FAILED,
        ErrorCode.INTERNAL_ERROR,
    )
    assert done.run.status is RunStatus.COMPLETED


async def test_시도를_다_쓴_작업을_인수하면_판정을_worker_lost로_닫는다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    await pipeline.claim()
    job = await pipeline.claim("worker-2", later=LEASE_SECONDS + 1)
    judge = ScriptedJudge()

    await process(judging_deps(pipeline, judge, retry=RetryPolicy(1, BACKOFF_BASE_SECONDS)), job)

    done = await report(pipeline, run_id)
    assert done.run.judgment.failure_code is ErrorCode.WORKER_LOST
    assert judge.calls == []


async def test_기한을_넘겨_넘어간_앞_시도는_판정값을_쓰지_못한다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge(), queries=QUERIES[:1])
    await request_judgment(pipeline, run_id)
    job = await pipeline.claim()
    reached = asyncio.Event()
    taken: list[UUID] = []

    # 요청 셋을 모두 세워 둔 뒤에 넘긴다. 다른 요청의 답을 저장하느라 작업 행이 잠긴 사이에 꺼내면
    # 그 행을 건너뛰고 기한이 지난 색인 작업을 꺼내, 이 작업은 넘어가지 않는다.
    async def taken_over(number: int) -> None:
        if number == 3:
            other = await pipeline.claim("worker-2", later=LEASE_SECONDS + 1)
            taken.append(other.id)
        await gather_at(3, reached, number)

    await process(judging_deps(pipeline, ScriptedJudge(act=taken_over)), job)

    assert taken == [job.id], "다른 작업자가 이 판정 작업을 꺼내지 못했다"
    assert await verdicts(pipeline) == []
    assert (await report(pipeline, run_id)).run.judgment.status is JudgmentStatus.RUNNING


async def test_취소하고_다시_걸면_옛_작업은_더_쓰지_않고_새_작업만_쓴다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge(), queries=QUERIES[:1])
    await request_judgment(pipeline, run_id)
    old_job = await pipeline.claim()
    reached = asyncio.Event()

    async def cancel_and_restart(number: int) -> None:
        if number == 3:
            cancelled = await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)
            assert cancelled.run.judgment.status is JudgmentStatus.CANCELLED
            assert cancelled.run.judgment.job_id is None
            await request_judgment(pipeline, run_id)
        await gather_at(3, reached, number)

    old = ScriptedJudge(act=cancel_and_restart)
    await process(judging_deps(pipeline, old), old_job)

    written = await verdicts(pipeline)
    assert written == [], f"취소한 옛 작업이 쓴 판정값의 수: {len(written)}"
    assert (await report(pipeline, run_id)).run.judgment.status is JudgmentStatus.QUEUED
    assert await judgment_jobs(pipeline) == [
        ("failed", "evaluation_cancelled", 1),
        ("queued", None, 0),
    ]
    new = ScriptedJudge()
    await judge_queued(pipeline, new)
    assert len(new.calls) == 3
    assert len(await verdicts(pipeline)) == 3


async def test_취소하고_실행을_삭제하면_옛_작업은_요청을_더_보내지_않는다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    job = await pipeline.claim()
    reached = asyncio.Event()

    async def cancel_and_delete(number: int) -> None:
        if number == 4:
            await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)
            await delete_evaluation_run(pipeline.unit_of_work, run_id)
        await gather_at(4, reached, number)

    judge = ScriptedJudge(act=cancel_and_delete)
    await process(judging_deps(pipeline, judge), job)

    assert len(judge.calls) == 4
    assert await judgment_jobs(pipeline) == [("failed", "evaluation_cancelled", 1)]


async def test_대기_중인_판정의_취소는_작업도_닫고_돌지_않는_판정은_못_취소한다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    with pytest.raises(RequestError) as idle:
        await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)
    assert _code(idle) is ErrorCode.JUDGMENT_NOT_RUNNING
    await request_judgment(pipeline, run_id)

    await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)

    assert await judgment_jobs(pipeline) == [("failed", "evaluation_cancelled", 0)]
    with pytest.raises(RequestError) as twice:
        await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)
    assert _code(twice) is ErrorCode.JUDGMENT_NOT_RUNNING


async def test_종료_신호를_받으면_답을_기다리지_않고_작업을_되돌린다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    job = await pipeline.claim()
    stop = asyncio.Event()

    async def hang(number: int) -> None:
        stop.set()
        await asyncio.Event().wait()

    async with asyncio.timeout(60):
        await process(judging_deps(pipeline, ScriptedJudge(act=hang)), job, stop=stop)

    assert await judgment_jobs(pipeline) == [("queued", None, 0)]
    assert (await report(pipeline, run_id)).run.judgment.status is JudgmentStatus.RUNNING


async def test_판정이_도는_실행과_세트와_지식베이스는_삭제하지_못한다(pipeline: Pipeline) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, ScriptedJudge())
    await request_judgment(pipeline, run_id)
    run = await read_run(pipeline, run_id)

    with pytest.raises(EvaluationInProgressError):
        await delete_evaluation_run(pipeline.unit_of_work, run_id)
    with pytest.raises(EvaluationInProgressError):
        await delete_evaluation_set(pipeline.unit_of_work, run.eval_set_id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET is_default = false"))
    with pytest.raises(EvaluationInProgressError):
        await delete_knowledge_base(
            pipeline.unit_of_work, run.knowledge_base_id, request_id=new_id(), now=NOW
        )
    async with pipeline.unit_of_work.begin() as transaction:
        impact = await transaction.evaluation_runs.deletion_impact(
            RunOwner(eval_set_id=run.eval_set_id)
        )
    assert [item.id for item in impact.blocking] == [run_id]
    assert impact.judgment_tallies[run_id].total == 9

    await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)

    await delete_evaluation_run(pipeline.unit_of_work, run_id)


async def test_판정이_도는_실행은_날수_정리가_지우지_않고_오래된_기록은_지운다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    set_id = await make_set(pipeline, *QUERIES)
    judge = ScriptedJudge()
    oldest = await completed_run(pipeline, judge, set_id=set_id, ask_judgment=True)
    await judge_queued(pipeline, judge)
    waiting = await completed_run(pipeline, set_id=set_id)
    latest = await completed_run(pipeline, set_id=set_id)
    await request_judgment(pipeline, waiting)
    later = NOW + timedelta(days=200)

    async with pipeline.unit_of_work.begin() as transaction:
        deleted = await transaction.evaluation_runs.delete_expired(later, 100)
        records = await transaction.judgment_records.delete_unused(later, 100)

    # 가장 최근에 끝까지 돈 실행은 남고, 판정이 대기 중인 실행도 남는다.
    assert (deleted, records) == (1, 9)
    async with pipeline.unit_of_work.begin() as transaction:
        remaining = [
            await transaction.evaluation_runs.get(run_id) for run_id in (oldest, waiting, latest)
        ]
    assert [run is not None for run in remaining] == [False, True, True]


async def test_보내기_전에_뺄_조각을_만난_사이에_취소하면_그_쌍을_보내지_않는다(
    pipeline: Pipeline,
) -> None:
    # 글과 절 경로가 같은 조각이 문서 둘에 있어 요청 하나가 두 줄을 판정한다.
    await index_file(pipeline, LEAVE_KEY, LEAVE, "휴가")
    await index_file(pipeline, "사본.docx", LEAVE, "휴가")
    await allow_export(pipeline)
    run_id = await completed_run(pipeline, queries=QUERIES[:1])
    await request_judgment(pipeline, run_id)
    job = await pipeline.claim()
    unit_of_work = AfterCommitUnitOfWork(pipeline.unit_of_work)
    committed = 0

    async def interfere() -> None:
        nonlocal committed
        committed += 1
        # 작업 단위의 차례는 저장된 결과 수 읽기, 꺼내기, 고르기, 보내기 전 확인, 빼기다.
        if committed == 3:
            async with pipeline.engine.begin() as connection:
                await connection.execute(
                    sa.text("UPDATE documents SET deleted_at = :now WHERE key = '사본.docx'"),
                    {"now": NOW},
                )
        if committed == 4:
            await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)

    unit_of_work.hook = interfere
    judge = ScriptedJudge()

    await process(judging_deps(pipeline, judge, unit_of_work=unit_of_work), job)

    assert committed >= 4
    assert judge.calls == []
    assert await judgment_jobs(pipeline) == [("failed", "evaluation_cancelled", 1)]


async def test_보내기_전에_뺄_조각을_만난_사이에_허용을_끄면_그_쌍을_보내지_않는다(
    pipeline: Pipeline,
) -> None:
    # 글과 절 경로가 같은 조각이 문서 둘에 있어 요청 하나가 두 줄을 판정한다.
    await index_file(pipeline, LEAVE_KEY, LEAVE, "휴가")
    await index_file(pipeline, "사본.docx", LEAVE, "휴가")
    await allow_export(pipeline)
    run_id = await completed_run(pipeline, queries=QUERIES[:1])
    await request_judgment(pipeline, run_id)
    job = await pipeline.claim()
    unit_of_work = AfterCommitUnitOfWork(pipeline.unit_of_work)
    committed = 0

    async def interfere() -> None:
        nonlocal committed
        committed += 1
        # 작업 단위의 차례는 저장된 결과 수 읽기, 꺼내기, 고르기, 보내기 전 확인, 빼기다.
        if committed == 3:
            async with pipeline.engine.begin() as connection:
                await connection.execute(
                    sa.text("UPDATE documents SET deleted_at = :now WHERE key = '사본.docx'"),
                    {"now": NOW},
                )
        if committed == 4:
            await allow_export(pipeline, allowed=False)

    unit_of_work.hook = interfere
    judge = ScriptedJudge()

    await process(judging_deps(pipeline, judge, unit_of_work=unit_of_work), job)

    assert committed >= 4
    assert judge.calls == [], f"허용을 끈 뒤에 보낸 요청의 수: {len(judge.calls)}"
    done = await report(pipeline, run_id)
    assert done.run.judgment.status is JudgmentStatus.STOPPED


async def test_뺀_조각이_생긴_시도도_새_판정값을_저장했으면_시도_횟수에_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    run_id = await completed_run(pipeline, queries=QUERIES[:2])
    await request_judgment(pipeline, run_id)

    def welfare_fails(number: int, query: str, text: str) -> Exception | None:
        del number, query
        return _unanswered(0, "", "") if WELFARE in text else None

    async def welfare_after_the_others(number: int) -> None:
        # 복지 쌍의 실패가 먼저 끝나면 남은 쌍을 더 보내지 않아, 나머지 넷이 저장된 뒤에 실패시킨다.
        if WELFARE in first.calls[number - 1][1]:
            async with asyncio.timeout(60):
                while len(await verdicts(pipeline)) < 4:
                    await asyncio.sleep(0.01)

    first = ScriptedJudge(fail=welfare_fails, act=welfare_after_the_others)
    await judge_queued(pipeline, first)
    assert (await report(pipeline, run_id)).judgment_tally.judged == 4
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE documents SET deleted_at = :now WHERE key <> '복지.docx'"),
            {"now": NOW},
        )
    pipeline.clock[0] = NOW + timedelta(hours=1)

    def one_welfare_fails(number: int, query: str, text: str) -> Exception | None:
        del number, text
        return _unanswered(0, "", "") if query == QUERIES[1].text else None

    await judge_queued(pipeline, ScriptedJudge(fail=one_welfare_fails))

    assert await judgment_jobs(pipeline) == [("queued", "judge_unavailable", 0)]


async def test_판정까지_거는_일정의_회차는_판정이_도는_짝에도_시작한다(
    pipeline: Pipeline,
) -> None:
    await _ready(pipeline)
    set_id = await make_set(pipeline, *QUERIES)
    run_id = await completed_run(pipeline, set_id=set_id)
    await request_judgment(pipeline, run_id)
    schedules = EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR, judge_configured=True)
    await schedules.create(
        set_id,
        pipeline.knowledge_base.id,
        schedule="0 4 * * *",
        rerank=Rerank.OFF,
        drop_threshold=Decimal("0.02"),
        now=NOW,
        judge=Switch.ON,
    )

    rounds = [
        round_
        async for round_ in check_evaluation_schedules(
            pipeline.unit_of_work,
            SEOUL_CALCULATOR,
            reranker_installed=False,
            now=NOW + timedelta(days=1),
        )
    ]

    assert [round_.status for round_ in rounds] == [RunStatus.QUEUED]
    assert (await read_run(pipeline, rounds[0].run_id)).judge is True


async def _two_completed_runs(pipeline: Pipeline) -> tuple[UUID, UUID]:
    """같은 짝의 끝난 실행 둘. 앞의 것은 날수가 지나면 지울 수 있다."""
    await _ready(pipeline)
    set_id = await make_set(pipeline, *QUERIES[:1])
    older = await completed_run(pipeline, set_id=set_id)
    newer = await completed_run(pipeline, set_id=set_id)
    return older, newer


async def _cleanup(unit_of_work: UnitOfWork) -> int:
    async with unit_of_work.begin() as transaction:
        return await transaction.evaluation_runs.delete_expired(NOW + timedelta(days=200), 100)


async def test_날수_정리가_지우려는_실행에_판정을_먼저_걸면_실행이_남는다(
    pipeline: Pipeline,
) -> None:
    older, _ = await _two_completed_runs(pipeline)
    holding = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    requesting = asyncio.create_task(
        start_evaluation_judgment(holding, older, identity=IDENTITY, request_id=new_id(), now=NOW)
    )
    async with asyncio.timeout(60):
        await holding.paused.wait()
    cleaning = await start_until_blocked(pipeline.engine, _cleanup(pipeline.unit_of_work))
    holding.release.set()
    await requesting

    removed = await cleaning
    assert removed == 0, f"날수 정리가 지운 실행의 수: {removed}"
    assert (await read_run(pipeline, older)).judgment.status is JudgmentStatus.QUEUED


async def test_날수_정리가_먼저_지우면_판정을_거는_요청은_404다(pipeline: Pipeline) -> None:
    older, _ = await _two_completed_runs(pipeline)
    holding = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    cleaning = asyncio.create_task(_cleanup(holding))
    async with asyncio.timeout(60):
        await holding.paused.wait()
    requesting = await start_until_blocked(pipeline.engine, request_judgment(pipeline, older))
    holding.release.set()

    assert await cleaning == 1
    with pytest.raises(RequestError) as missing:
        await requesting
    assert _code(missing) is ErrorCode.EVALUATION_RUN_NOT_FOUND


async def test_한_문장의_파라미터_한도를_넘는_수의_판정도_적고_읽는다(pipeline: Pipeline) -> None:
    # psycopg는 한 문장에 바인드 파라미터를 65,535개까지 받는다. 판정 기록은 행마다 7개, 찾는 쌍은
    # 2개, 판정값과 뺀 표시를 적는 줄은 1개를 쓴다. 질의 수의 상한은 설정이라 더 커질 수 있다.
    keys = [(f"{number:064d}", f"{number:064d}") for number in range(33_000)]
    hit_ids = [new_id() for _ in range(66_000)]
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.judgment_records.save(IDENTITY, dict.fromkeys(keys, True), NOW)
        await transaction.evaluation_runs.set_verdicts(dict.fromkeys(hit_ids, True))
        await transaction.evaluation_runs.mark_judgment_exclusions(hit_ids, hit_ids)

    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.judgment_records.find(IDENTITY, keys)

    assert len(found) == 33_000
