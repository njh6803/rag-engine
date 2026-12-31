"""작업자가 평가를 돌리는 유스케이스(eval-screen 티켓 09, 명세 "평가 실행", "일이 겹칠 때").

실제 테스트 PostgreSQL 위에서 수집, 색인, 평가 시작을 실제 유스케이스로 하고 작업자의
`process_job`으로 돌린다. 임베딩 서버는 `TeiStub`이고 리랭커는 가짜다.
"""

from dataclasses import asdict
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.evaluation_run_world import (
    DEFAULT_QUERIES,
    LEAVE_KEY,
    RERANKER_MODEL,
    RERANKER_URL,
    TRAVEL,
    TRAVEL_KEY,
    FakeReranker,
    Query,
    Rerank,
    Reranking,
    document_only,
    index_both,
    index_file,
    make_set,
    passage,
    process,
    process_until_stopped,
    read_queries,
    read_run,
    run_queued,
    start,
    worker_deps,
)
from tests.support.gated_connectors import AfterCommitUnitOfWork
from tests.support.pipeline import BACKOFF_BASE_SECONDS, LEASE_SECONDS, Pipeline
from tests.support.search_copy import Operation

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.app.admin_knowledge_bases import get_knowledge_base_detail
from rag_engine.app.eval_metrics import aggregate
from rag_engine.app.evaluation_runs import get_evaluation_run
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import EVALUATION_JOB_KINDS, IndexVersion
from rag_engine.domain.errors import (
    CopyFailureReason,
    ErrorCode,
    PermanentFailure,
    TransientFailure,
)
from rag_engine.domain.evaluation_runs import RunOutcome, RunStatus, UnevaluableEvidence
from rag_engine.domain.evaluation_scores import MissCause
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.domain.ports import Embedder

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

_QUESTION = Query("연차 휴가는 며칠 생기나", (passage(),), tags=("휴가",))
_TRAVEL_QUESTION = Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),))


async def _job_rows(pipeline: Pipeline) -> list[tuple[str, str | None, int]]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT status, last_error_code, attempts FROM jobs"
                " WHERE kind = 'run_evaluation' ORDER BY id"
            )
        )
        return [(row[0], row[1], row[2]) for row in rows]


async def test_평가를_끝까지_돌려_설정과_결과와_지표를_남긴다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    queries = await read_queries(pipeline, run_id)
    detail = await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, pipeline.knowledge_base.id
    )
    assert (run.status, run.failure_code) == (RunStatus.COMPLETED, None)
    assert run.started_at == NOW and run.finished_at == NOW
    assert (run.measured_count, run.query_count) == (2, 2)
    assert run.settings is not None
    assert run.settings.index_version_id == pipeline.version.id
    assert detail.report.current is not None
    assert run.settings.index_version_number == detail.report.numbers[detail.report.current.id]
    assert run.settings.chunking == asdict(pipeline.version.chunking)
    assert run.settings.embedding_model == pipeline.version.embedding_model
    assert (run.settings.reranker_enabled, run.settings.reranker_model) == (False, None)
    assert run.settings.min_score == pipeline.knowledge_base.min_score
    assert run.settings.candidates == 50
    assert [query.result.outcome for query in queries if query.result] == [
        RunOutcome.FOUND,
        RunOutcome.FOUND,
    ]
    assert await _job_rows(pipeline) == [("succeeded", None, 1)]

    assert run.metrics is not None
    assert sorted(run.metrics.stages) == ["fused", "keyword", "vector"]
    fused = [query.result.scores["fused"] for query in queries if query.result]
    assert run.metrics.stages["fused"].queries == 2
    assert run.metrics.stages["fused"].hit_at_1 == sum(s.first_rank == 1 for s in fused) / 2
    assert run.metrics.stages["fused"].mrr == sum(1 / (s.first_rank or 1) for s in fused) / 2
    assert sorted(run.metrics.styles) == ["keyword", "sentence"]
    assert run.metrics.styles["sentence"]["fused"].queries == 1
    assert sorted(run.metrics.tags) == ["휴가"]
    assert run.metrics.tags["휴가"]["fused"].queries == 1
    # 꼬리표가 없는 질의는 따로 묶는다.
    assert run.metrics.untagged["fused"] == aggregate(
        [query.result.scores["fused"] for query in queries if query.result and not query.tags]
    )
    assert run.metrics.untagged["fused"].queries == 1
    # 요약은 질의마다 저장한 재료에서 다시 계산한 값과 같다.
    results = [(query, query.result) for query in queries if query.result]
    for stage, metrics in run.metrics.stages.items():
        assert metrics == aggregate([result.scores[stage] for _, result in results])
    for style, stages in run.metrics.styles.items():
        for stage, metrics in stages.items():
            assert metrics == aggregate(
                [result.scores[stage] for query, result in results if query.style.value == style]
            )
    for tag, stages in run.metrics.tags.items():
        for stage, metrics in stages.items():
            assert metrics == aggregate(
                [result.scores[stage] for query, result in results if tag in query.tags]
            )


async def test_세트와_지식베이스의_이름은_작업자가_돌기_시작할_때의_것을_적는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _QUESTION, name="옛 세트")
    run_id = await start(pipeline, set_id)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE eval_sets SET name = '새 세트'"))
        await connection.execute(sa.text("UPDATE knowledge_bases SET name = '새 지식베이스'"))

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    assert (run.eval_set_name, run.knowledge_base_name) == ("새 세트", "새 지식베이스")


async def test_리랭크를_잰_실행은_리랭크_뒤_단계와_모델을_남긴다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranking = Reranking(FakeReranker())

    await run_queued(pipeline, reranking)

    run = await read_run(pipeline, run_id)
    assert run.status is RunStatus.COMPLETED
    assert run.settings is not None and run.settings.reranker_model == RERANKER_MODEL
    assert run.metrics is not None
    assert sorted(run.metrics.stages) == ["fused", "keyword", "rerank", "vector"]
    assert [(kb.reranker_endpoint, kb.reranker_model) for kb in reranking.used] == [
        (RERANKER_URL, RERANKER_MODEL)
    ]


async def test_놓친_질의에는_떨어진_곳을_남긴다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("DELETE FROM chunks WHERE text LIKE '%숙박비%'"),
        )
    set_id = await make_set(pipeline, _TRAVEL_QUESTION)
    run_id = await start(pipeline, set_id)

    await run_queued(pipeline)

    [query] = await read_queries(pipeline, run_id)
    assert query.result is not None
    assert query.result.outcome is RunOutcome.MISSED
    assert query.result.miss_cause is MissCause.NO_MATCHING_CHUNK


async def test_시작한_뒤_맞지_않게_된_기대_근거는_평가할_수_없음으로_남는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    # 셋째 질의는 기대 근거 둘 가운데 뒤의 것 하나만 맞지 않게 된다.
    both = Query("휴가와 출장", (passage(TRAVEL, TRAVEL_KEY), passage()))
    set_id = await make_set(pipeline, _QUESTION, _TRAVEL_QUESTION, both)
    run_id = await start(pipeline, set_id)
    await index_file(pipeline, LEAVE_KEY, "휴가 규정은 별도 문서를 따른다.", "휴가")

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    first, second, third = await read_queries(pipeline, run_id)
    assert run.status is RunStatus.COMPLETED
    assert first.result is not None and second.result is not None
    assert third.result is not None and third.result.unevaluable == (
        UnevaluableEvidence(1, EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT),
    )
    assert first.result.outcome is RunOutcome.UNEVALUABLE
    assert first.result.unevaluable == (
        UnevaluableEvidence(0, EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT),
    )
    assert second.result.outcome is RunOutcome.FOUND
    assert (run.measured_count, run.query_count) == (3, 3)
    assert run.metrics is not None and run.metrics.stages["fused"].queries == 1


async def test_재는_중에_삭제한_문서의_질의는_놓친_것으로_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _QUESTION)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)

    async def delete_document_under_evaluation() -> None:
        await pipeline.delete(LEAVE_KEY)

    await run_queued(pipeline, Reranking(FakeReranker(act=delete_document_under_evaluation)))

    [query] = await read_queries(pipeline, run_id)
    assert query.result is not None
    outcome = query.result.outcome
    assert outcome is RunOutcome.UNEVALUABLE, f"삭제한 문서의 질의가 {outcome.value}로 남았다"
    assert query.result.unevaluable == (UnevaluableEvidence(0, EvidenceProblem.DOCUMENT_DELETED),)


async def test_재는_중에_지식베이스에서_빠진_문서의_질의는_놓친_것으로_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    removed = False

    async def remove_group_once() -> None:
        nonlocal removed
        if not removed:
            removed = True
            async with pipeline.unit_of_work.begin() as transaction:
                await transaction.catalog.remove_group_from_knowledge_base(
                    pipeline.knowledge_base.id, pipeline.group.id
                )

    await run_queued(pipeline, Reranking(FakeReranker(act=remove_group_once)))

    queries = await read_queries(pipeline, run_id)
    assert [query.result.unevaluable for query in queries if query.result] == [
        (UnevaluableEvidence(0, EvidenceProblem.DOCUMENT_NOT_IN_KNOWLEDGE_BASE),)
    ] * 2


async def test_색인에_실패한_문서를_가리키는_질의는_놓친_것으로_센다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _TRAVEL_QUESTION)
    pipeline.stub.fail("/v1/embeddings", 413)
    # 글귀는 그대로 든 새 내용이 임베딩에서 거절돼, 파싱은 되었지만 색인에는 조각이 없다.
    await pipeline.ingest(docx_bytes("출장", TRAVEL + " 덧붙인 말이다."), TRAVEL_KEY)
    await process(pipeline.deps(), await pipeline.claim(excluding=EVALUATION_JOB_KINDS))
    pipeline.stub.forced_statuses.clear()
    run_id = await start(pipeline, set_id)

    await run_queued(pipeline)

    [query] = await read_queries(pipeline, run_id)
    assert query.result is not None and query.result.outcome is RunOutcome.MISSED


async def test_색인_버전이_바뀌면_바뀐_번호를_남기고_실패한다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    version = await pipeline.add_building_version()

    async def switch_version() -> None:
        async with pipeline.engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "UPDATE knowledge_bases SET current_index_version_id = :version WHERE id = :id"
                ),
                {"version": version.id, "id": pipeline.knowledge_base.id},
            )

    await run_queued(pipeline, Reranking(FakeReranker(act=switch_version)))

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, ErrorCode.INDEX_VERSION_CHANGED)
    assert run.changed_index_version_number == 2
    assert run.measured_count == 0 and run.finished_at is not None
    assert await _job_rows(pipeline) == [("failed", "index_version_changed", 1)]


async def test_일시_실패한_평가는_다시_예약되고_끝낸_질의를_건너뛰어_잇는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker()

    async def fail_second_call() -> None:
        if reranker.calls == 2:
            raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "답하지 않는다")

    reranker.act = fail_second_call
    await run_queued(pipeline, Reranking(reranker))

    interrupted = await read_run(pipeline, run_id)
    assert (interrupted.status, interrupted.measured_count) == (RunStatus.RUNNING, 1)
    assert await _job_rows(pipeline) == [("queued", "reranker_unavailable", 0)]

    reranker.act = None
    reranker.calls = 0
    # 점수의 기록이 있으면 끝낸 질의를 다시 재도 리랭커를 부르지 않는다. 기록을 비워, 부른 수가 잰
    # 질의의 수와 같게 한다.
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("DELETE FROM eval_rerank_scores"))
    pipeline.clock[0] = NOW + timedelta(seconds=BACKOFF_BASE_SECONDS * 2)
    await run_queued(pipeline, Reranking(reranker))

    run = await read_run(pipeline, run_id)
    assert run.status is RunStatus.COMPLETED
    assert reranker.calls == 1, f"이어 돈 시도가 리랭커를 {reranker.calls}번 불렀다"

    assert run.started_at == NOW


async def test_이어_돌_때_색인_버전이_바뀌어_있으면_잰_수를_두고_실패한다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker()

    async def fail_second_call() -> None:
        if reranker.calls == 2:
            raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "답하지 않는다")

    reranker.act = fail_second_call
    await run_queued(pipeline, Reranking(reranker))
    version = await pipeline.add_building_version()
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET current_index_version_id = :version"),
            {"version": version.id},
        )
    pipeline.clock[0] = NOW + timedelta(seconds=BACKOFF_BASE_SECONDS * 2)

    await run_queued(pipeline, Reranking(reranker))

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, ErrorCode.INDEX_VERSION_CHANGED)
    assert (run.measured_count, run.changed_index_version_number) == (1, 2)


async def test_리랭크를_재지_않은_실행에서_후보에_들고_10위_밖이면_합칠_때_밀림이다(
    pipeline: Pipeline,
) -> None:
    await index_file(pipeline, TRAVEL_KEY, TRAVEL, "출장")
    # 질의의 낱말이 든 문서 열둘은 벡터와 키워드의 두 순위를 모두 받아, 벡터 순위만 받는 기대 근거의
    # 문서보다 합친 순위가 앞선다.
    for number in range(12):
        await index_file(
            pipeline, f"휴가{number}.docx", f"연차 유급휴가 근속 안내 {number}번이다.", "휴가"
        )
    question = Query("연차 유급휴가 근속", (passage(TRAVEL, TRAVEL_KEY),))
    set_id = await make_set(pipeline, question)
    run_id = await start(pipeline, set_id)

    await run_queued(pipeline)

    [query] = await read_queries(pipeline, run_id)
    assert query.result is not None
    assert query.result.outcome is RunOutcome.MISSED
    cause = query.result.miss_cause
    assert cause is MissCause.LOST_IN_FUSION, f"떨어진 곳이 {cause}로 남았다"


async def test_작업_담당을_잃은_시도는_결과를_쓰지_못하고_인수한_시도가_잇는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    stale = await pipeline.claim("worker-1")
    taken = await pipeline.claim("worker-2", later=LEASE_SECONDS * 2)

    await process(worker_deps(pipeline), stale)

    lost = await read_run(pipeline, run_id)
    assert (lost.status, lost.measured_count) == (RunStatus.QUEUED, 0)

    await process(worker_deps(pipeline), taken)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count) == (RunStatus.COMPLETED, 2)
    assert await _job_rows(pipeline) == [("succeeded", None, 2)]


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "x"), ErrorCode.RERANKER_UNAVAILABLE),
    ],
)
async def test_시도를_다_쓴_일시_실패는_실행을_그_코드로_실패로_닫는다(
    pipeline: Pipeline, failure: TransientFailure, code: ErrorCode
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    deps = worker_deps(
        pipeline,
        Reranking(FakeReranker(fail=failure)),
        retry=RetryPolicy(max_attempts=1, backoff_base_seconds=1.0),
    )

    await process(deps, await pipeline.claim())

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, code)
    assert await _job_rows(pipeline) == [("failed", code.value, 1)]


@pytest.mark.parametrize("trouble", ["unreachable", "filling"])
async def test_검색_사본에_물을_수_없으면_뒤로_미뤄_다시_해_돌아온_뒤_끝낸다(
    trouble: str, pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    if trouble == "unreachable":
        copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.SEARCH_CANDIDATES)
    else:
        await copy_world.forget_fill()

    await run_queued(pipeline)

    assert await _job_rows(pipeline) == [("queued", "search_copy_unavailable", 1)]
    assert (await read_run(pipeline, run_id)).failure_code is None
    copy_world.faulty.recover()
    await copy_world.drain()
    pipeline.clock[0] += timedelta(seconds=BACKOFF_BASE_SECONDS)

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count) == (RunStatus.COMPLETED, 2)


async def test_검색_사본을_끝내_쓸_수_없으면_시도를_다_쓰고_그_코드로_닫는다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.SEARCH_CANDIDATES)
    deps = worker_deps(pipeline, retry=RetryPolicy(max_attempts=1, backoff_base_seconds=1.0))

    await process(deps, await pipeline.claim())

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (
        RunStatus.FAILED,
        ErrorCode.SEARCH_COPY_UNAVAILABLE,
    )
    assert await _job_rows(pipeline) == [("failed", "search_copy_unavailable", 1)]


async def test_묻기_직전에_버전이_바뀌어_컬렉션이_없으면_색인_버전이_바뀐_것으로_닫는다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)

    async def switch_and_drop() -> None:
        state = await copy_world.state()
        assert state is not None
        version = await pipeline.add_building_version()
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.catalog.switch_current_version(pipeline.knowledge_base.id, version.id)
        await copy_world.qdrant.delete_collection(state.copy_id)

    copy_world.faulty.before(Operation.SEARCH_CANDIDATES, switch_and_drop)

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, ErrorCode.INDEX_VERSION_CHANGED)


async def test_작업_담당을_잃은_시도는_실패해도_실행을_닫지_못한다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker()

    async def lose_lease_then_fail() -> None:
        await pipeline.claim("worker-2", later=LEASE_SECONDS * 2)
        raise PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "거절")

    reranker.act = lose_lease_then_fail
    stale = await pipeline.claim("worker-1")

    await process(worker_deps(pipeline, Reranking(reranker)), stale)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code, run.finished_at) == (RunStatus.RUNNING, None, None)
    assert await _job_rows(pipeline) == [("running", None, 2)]


async def test_리랭커가_거절하면_다시_하지_않고_실패로_닫는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker(fail=PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "거절"))

    await run_queued(pipeline, Reranking(reranker))

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, ErrorCode.RERANKER_REJECTED)
    assert await _job_rows(pipeline) == [("failed", "reranker_rejected", 1)]


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "x"), ErrorCode.EMBEDDING_UNAVAILABLE),
        (PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "x"), ErrorCode.EMBEDDING_REJECTED),
        (ValueError("짐작하지 못한 오류"), ErrorCode.INTERNAL_ERROR),
    ],
)
async def test_임베딩의_실패와_예기치_않은_오류도_실행을_닫는다(
    pipeline: Pipeline, failure: Exception, code: ErrorCode
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)

    def failing(_version: IndexVersion) -> Embedder:
        raise failure

    deps = worker_deps(
        pipeline,
        embedder_for=failing,
        retry=RetryPolicy(max_attempts=1, backoff_base_seconds=1.0),
    )

    await process(deps, await pipeline.claim())

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, code)
    assert await _job_rows(pipeline) == [("failed", code.value, 1)]


@pytest.mark.parametrize(
    ("failure", "max_attempts"),
    [
        (TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "x"), 1),
        (TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "x"), 6),
        (ConnectionError("커밋 응답을 받지 못했다"), 6),
    ],
    ids=["상한번째_시도", "다시_예약", "예기치_않은_오류"],
)
async def test_완료_커밋의_응답을_잃어도_실행과_작업은_성공으로_남는다(
    pipeline: Pipeline, failure: Exception, max_attempts: int
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    losing = AfterCommitUnitOfWork(pipeline.unit_of_work)

    async def lose_completion_reply() -> None:
        if (await read_run(pipeline, run_id)).status is RunStatus.COMPLETED:
            losing.hook = None
            raise failure

    losing.hook = lose_completion_reply
    retry = RetryPolicy(max_attempts=max_attempts, backoff_base_seconds=1.0)

    await process(worker_deps(pipeline, unit_of_work=losing, retry=retry), await pipeline.claim())

    assert losing.hook is None, "완료한 작업 단위의 응답을 잃는 자리에 닿지 못했다"
    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.COMPLETED, None)
    assert await _job_rows(pipeline) == [("succeeded", None, 1)]


async def test_시도를_넘긴_작업을_인수하면_worker_lost로_닫는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    await pipeline.claim("worker-1")
    taken = await pipeline.claim("worker-2", later=LEASE_SECONDS * 2)

    await process(worker_deps(pipeline, retry=RetryPolicy(1, 1.0)), taken)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, ErrorCode.WORKER_LOST)


async def test_리랭커_서버가_없는_작업자가_리랭크_실행을_꺼내면_실패로_닫는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)

    await run_queued(pipeline, Reranking(url=None))

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (RunStatus.FAILED, ErrorCode.RERANKER_NOT_INSTALLED)
    assert run.started_at is None
    assert await _job_rows(pipeline) == [("failed", "reranker_not_installed", 1)]


async def test_완료된_작업을_다시_꺼내면_결과를_바꾸지_않는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    job = await pipeline.claim()
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE eval_runs SET status = 'completed' WHERE id = :id"), {"id": run_id}
        )

    await process(worker_deps(pipeline), job)

    assert await _job_rows(pipeline) == [("succeeded", None, 1)]
    assert (await read_run(pipeline, run_id)).measured_count == 0


async def _interrupted_after_one(pipeline: Pipeline) -> UUID:
    """리랭크 실행이 질의 하나를 잰 뒤 일시 실패로 대기 중에 되돌려졌고, 다시 꺼낼 때가 됐다."""
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker()

    async def fail_second_call() -> None:
        if reranker.calls == 2:
            raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "답하지 않는다")

    reranker.act = fail_second_call
    await run_queued(pipeline, Reranking(reranker))
    pipeline.clock[0] = NOW + timedelta(seconds=BACKOFF_BASE_SECONDS * 2)
    return run_id


@pytest.mark.parametrize("changed", ["후보_수", "리랭커_모델"])
async def test_이어_돌_때_리랭커_모델이나_후보_수가_다르면_더_재지_않고_실패한다(
    pipeline: Pipeline, changed: str
) -> None:
    run_id = await _interrupted_after_one(pipeline)
    reranker = FakeReranker()
    tools = Reranking(reranker, candidates=20 if changed == "후보_수" else 50).tools()
    if changed == "리랭커_모델":
        async with pipeline.engine.begin() as connection:
            await connection.execute(
                sa.text("UPDATE knowledge_bases SET reranker_model = 'other-reranker'")
            )

    await process(pipeline.deps(evaluation=tools), await pipeline.claim())

    run = await read_run(pipeline, run_id)
    assert (run.status, run.failure_code) == (
        RunStatus.FAILED,
        ErrorCode.EVALUATION_SETTINGS_CHANGED,
    )
    assert (run.measured_count, reranker.calls) == (1, 0)
    assert await _job_rows(pipeline) == [("failed", "evaluation_settings_changed", 1)]


async def test_이어_돌_때_최소_점수는_견주지_않고_적어_둔_값으로_끝까지_잰다(
    pipeline: Pipeline,
) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = 0.25"))
    run_id = await _interrupted_after_one(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = 0.75"))

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count) == (RunStatus.COMPLETED, 2)
    assert run.settings is not None and run.settings.min_score == 0.25


async def test_이어_도는_시도는_남은_질의의_기대_근거를_지금_문서에_다시_대어_본다(
    pipeline: Pipeline,
) -> None:
    run_id = await _interrupted_after_one(pipeline)
    await index_file(pipeline, TRAVEL_KEY, "출장 규정은 별도 문서를 따른다.", "출장")

    await run_queued(pipeline)

    run = await read_run(pipeline, run_id)
    first, second = await read_queries(pipeline, run_id)
    assert run.status is RunStatus.COMPLETED
    assert first.result is not None and first.result.outcome is RunOutcome.FOUND
    assert second.result is not None
    assert second.result.unevaluable == (
        UnevaluableEvidence(0, EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT),
    )


async def test_아무것도_저장하지_못한_일시_실패는_시도_횟수에_센다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker(fail=TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "x"))

    await run_queued(pipeline, Reranking(reranker))

    assert (await read_run(pipeline, run_id)).measured_count == 0
    assert await _job_rows(pipeline) == [("queued", "reranker_unavailable", 1)]


async def test_상한번째_시도도_결과를_저장했으면_다시_예약한다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker()

    async def fail_second_call() -> None:
        if reranker.calls == 2:
            raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "답하지 않는다")

    reranker.act = fail_second_call
    retry = RetryPolicy(max_attempts=1, backoff_base_seconds=1.0)

    await process(worker_deps(pipeline, Reranking(reranker), retry=retry), await pipeline.claim())

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count) == (RunStatus.RUNNING, 1)
    assert await _job_rows(pipeline) == [("queued", "reranker_unavailable", 0)]


@pytest.mark.parametrize("measured", [0, 1], ids=["잰_것이_없다", "하나를_쟀다"])
async def test_종료_신호를_받으면_답하지_않는_리랭커를_기다리지_않고_작업을_되돌린다(
    pipeline: Pipeline, measured: int
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)

    await process_until_stopped(pipeline, await pipeline.claim(), hang_on_call=measured + 1)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count, run.failure_code) == (
        RunStatus.RUNNING,
        measured,
        None,
    )
    assert await _job_rows(pipeline) == [("queued", None, 0)]

    await run_queued(pipeline)

    resumed = await read_run(pipeline, run_id)
    assert (resumed.status, resumed.measured_count) == (RunStatus.COMPLETED, 2)


async def test_남은_질의가_없는_시도가_완료_응답을_잃고_소진돼도_성공으로_남는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await start(pipeline, set_id)
    losing = AfterCommitUnitOfWork(pipeline.unit_of_work)
    retry = RetryPolicy(max_attempts=1, backoff_base_seconds=BACKOFF_BASE_SECONDS)

    async def lose_reply_of(status: RunStatus) -> None:
        run = await read_run(pipeline, run_id)
        if run.status is status and run.measured_count == len(DEFAULT_QUERIES):
            losing.hook = None
            raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "커밋 응답을 받지 못했다")

    # 첫 시도는 마지막 결과를 저장한 응답을 잃어 다시 예약되고, 둘째 시도에는 잴 질의가 없다.
    losing.hook = lambda: lose_reply_of(RunStatus.RUNNING)
    await process(worker_deps(pipeline, unit_of_work=losing, retry=retry), await pipeline.claim())
    pipeline.clock[0] = NOW + timedelta(seconds=BACKOFF_BASE_SECONDS * 2)
    losing.hook = lambda: lose_reply_of(RunStatus.COMPLETED)
    await process(worker_deps(pipeline, unit_of_work=losing, retry=retry), await pipeline.claim())

    assert losing.hook is None, "완료한 작업 단위의 응답을 잃는 자리에 닿지 못했다"
    assert (await read_run(pipeline, run_id)).status is RunStatus.COMPLETED
    assert await _job_rows(pipeline) == [("succeeded", None, 1)]


async def test_종료_신호로_되돌린_평가는_뒤에_줄_선_평가보다_먼저_다시_꺼낸다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    first = await start(pipeline, set_id, rerank=Rerank.ON)
    await start(pipeline, set_id, rerank=Rerank.ON, at=NOW + timedelta(seconds=1))
    pipeline.clock[0] = NOW + timedelta(minutes=1)

    await process_until_stopped(pipeline, await pipeline.claim())

    assert (await pipeline.claim()).evaluation_run_id == first


async def test_평가할_수_없는_질의의_문서만_적은_근거는_세지_않는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(
        pipeline,
        Query("연차 휴가", (document_only(LEAVE_KEY),)),
        Query("삭제할 문서", (document_only(TRAVEL_KEY),)),
    )
    run_id = await start(pipeline, set_id)
    await pipeline.delete(TRAVEL_KEY)

    await run_queued(pipeline)

    report = await get_evaluation_run(pipeline.unit_of_work, run_id)
    assert (report.document_only_evidence_count, report.has_document_only_evidence) == (1, True)
