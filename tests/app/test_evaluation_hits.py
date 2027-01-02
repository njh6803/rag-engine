"""평가가 질의마다 저장하는 조각의 줄(eval-screen 티켓 11, 명세 "데이터 모델과 마이그레이션").

실제 테스트 PostgreSQL 위에서 평가를 작업자 길로 끝까지 돌리고, 저장한 줄을 질의 하나를 읽는
유스케이스로 본다. 임베딩 서버는 `TeiStub`이고 리랭커는 가짜다.
"""

from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.docx_files import docx_outline
from tests.support.evaluation_run_world import (
    LEAVE,
    LEAVE_KEY,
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
    read_queries,
    read_run,
    run_queued,
    start,
)
from tests.support.pipeline import Pipeline

from rag_engine.app.evaluation_runs import get_evaluation_run_query
from rag_engine.app.index_document import index_document
from rag_engine.domain.entities import EVALUATION_JOB_KINDS
from rag_engine.domain.evaluation_runs import RunHit, RunOutcome, RunQueryDetail
from rag_engine.domain.evaluation_scores import MissCause

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

_QUESTION = Query("연차 휴가는 며칠 생기나", (passage(), passage(TRAVEL, TRAVEL_KEY)))


async def _detail(pipeline: Pipeline, run_id: UUID, index: int = 0) -> RunQueryDetail:
    query = (await read_queries(pipeline, run_id))[index]
    return await get_evaluation_run_query(pipeline.unit_of_work, run_id, query.id)


async def _document_id(pipeline: Pipeline, key: str) -> UUID:
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get_by_key(pipeline.source.id, key)
    assert document is not None
    return document.id


def _by_key(hits: tuple[RunHit, ...]) -> dict[str, RunHit]:
    assert len({hit.key for hit in hits}) == len(hits)
    return {hit.key: hit for hit in hits}


async def _run(
    pipeline: Pipeline, *queries: Query, rerank: Rerank = Rerank.OFF, candidates: int = 50
) -> UUID:
    set_id = await make_set(pipeline, *queries)
    run_id = await start(pipeline, set_id, rerank=rerank)
    await run_queued(pipeline, Reranking(candidates=candidates))
    return run_id


async def test_위쪽에_든_조각마다_글과_단계별_순위와_점수를_한_줄로_남긴다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)

    run_id = await _run(pipeline, _QUESTION, rerank=Rerank.ON)

    detail = await _detail(pipeline, run_id)
    hits = _by_key(detail.hits)
    assert sorted(hits) == sorted([LEAVE_KEY, TRAVEL_KEY])
    leave = hits[LEAVE_KEY]
    assert (leave.text, leave.section) == (LEAVE, ("휴가",))
    assert (leave.source, leave.document_name) == ("default", "휴가")
    assert leave.document_id == await _document_id(pipeline, LEAVE_KEY)
    assert detail.hit_document_id(leave) == leave.document_id
    assert sorted(leave.places) == ["fused", "keyword", "rerank", "vector"]
    assert (leave.places["rerank"].rank, leave.places["rerank"].score) == (1, 2 / 5)
    assert leave.matched_evidence == (0,)
    travel = hits[TRAVEL_KEY]
    assert (travel.text, travel.matched_evidence) == (TRAVEL, (1,))
    # 키워드 후보에 들지 못한 단계에는 값이 없다.
    assert "keyword" not in travel.places
    assert travel.places["rerank"].rank == 2


async def test_리랭크를_재지_않은_실행의_줄에는_리랭크의_값이_없다(pipeline: Pipeline) -> None:
    await index_both(pipeline)

    run_id = await _run(pipeline, _QUESTION)

    detail = await _detail(pipeline, run_id)
    assert detail.hits
    assert all("rerank" not in hit.places for hit in detail.hits)


async def test_후보에_들지_못한_기대_근거의_조각은_색인에서_읽어_줄로_남긴다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    # 후보가 하나뿐이라 출장 문서만 두 후보에 든다.
    missed = Query("국내 출장 숙박비 실비", (passage(),))

    run_id = await _run(pipeline, missed, candidates=1)

    detail = await _detail(pipeline, run_id)
    assert detail.query.result is not None
    assert detail.query.result.miss_cause is MissCause.NOT_IN_CANDIDATES
    hits = _by_key(detail.hits)
    assert sorted(hits) == sorted([LEAVE_KEY, TRAVEL_KEY])
    evidence = hits[LEAVE_KEY]
    assert (evidence.text, evidence.section, evidence.places) == (LEAVE, ("휴가",), {})
    assert (evidence.matched_evidence, evidence.document_name) == ((0,), "휴가")
    assert hits[TRAVEL_KEY].matched_evidence == ()


async def test_리랭크에서_밀린_기대_근거의_조각은_그_순위와_함께_남긴다(
    pipeline: Pipeline,
) -> None:
    # 질의의 낱말이 든 문서 열한 건이 기대 근거의 문서보다 위에 온다.
    for number in range(11):
        await index_file(pipeline, f"안내{number}.docx", f"숙소 예약 안내 {number}", "안내")
    await index_file(pipeline, LEAVE_KEY, LEAVE, "휴가")
    missed = Query("숙소 예약 안내", (passage(),))

    run_id = await _run(pipeline, missed, rerank=Rerank.ON)

    detail = await _detail(pipeline, run_id)
    assert detail.query.result is not None
    assert detail.query.result.miss_cause is MissCause.LOST_IN_RERANK
    evidence = next(hit for hit in detail.hits if hit.key == LEAVE_KEY)
    assert (evidence.places["rerank"].rank, evidence.matched_evidence) == (12, (0,))
    assert evidence.text == LEAVE


async def test_닿는_조각이_여럿이면_마지막_단계의_순위가_가장_위인_것_하나를_남긴다(
    pipeline: Pipeline,
) -> None:
    for number in range(11):
        await index_file(pipeline, f"안내{number}.docx", f"숙소 예약 안내 {number}", "안내")
    # 문서에서 앞에 놓인 조각은 질의의 낱말이 없고, 뒤의 조각은 하나 있어 리랭크에서 더 위다.
    outline = docx_outline(
        (1, "첫째"), "연차 규정 본문이다.", (1, "둘째"), "연차 규정 안내 본문이다."
    )
    await pipeline.ingest(outline, LEAVE_KEY)
    await index_document(pipeline.deps(), await pipeline.claim(excluding=EVALUATION_JOB_KINDS))
    missed = Query("숙소 예약 안내", (passage("연차 규정"),))

    run_id = await _run(pipeline, missed, rerank=Rerank.ON)

    detail = await _detail(pipeline, run_id)
    assert detail.query.result is not None
    assert detail.query.result.miss_cause is MissCause.LOST_IN_RERANK
    [evidence] = [hit for hit in detail.hits if hit.key == LEAVE_KEY]
    assert (evidence.text, evidence.places["rerank"].rank) == ("연차 규정 안내 본문이다.", 12)


async def test_닿는_조각이_색인에_없으면_줄을_더하지_않는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    # 제목에만 있는 글은 조각의 글이 아니라 절 경로로만 간다.
    await index_file(pipeline, "머리말.docx", "본문은 다른 말이다.", "표지제목")
    missed = Query("휴가", (passage("표지제목", "머리말.docx"),))

    run_id = await _run(pipeline, missed, candidates=1)

    detail = await _detail(pipeline, run_id)
    assert detail.query.result is not None
    assert detail.query.result.miss_cause is MissCause.NO_MATCHING_CHUNK
    assert all(hit.matched_evidence == () for hit in detail.hits)


async def test_평가할_수_없는_질의에는_줄이_없다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, Query("연차", (passage(),)))
    run_id = await start(pipeline, set_id)
    await pipeline.delete(LEAVE_KEY)

    await run_queued(pipeline)

    detail = await _detail(pipeline, run_id)
    assert detail.query.result is not None
    assert detail.query.result.outcome is RunOutcome.UNEVALUABLE
    assert detail.hits == ()


async def test_문서를_수정해_다시_색인해도_앞_실행의_글은_그때의_것이다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    run_id = await _run(pipeline, Query("연차", (document_only(LEAVE_KEY),)))
    document_id = await _document_id(pipeline, LEAVE_KEY)

    pipeline.clock[0] += timedelta(days=1)
    await index_file(pipeline, LEAVE_KEY, "연차는 다음 해에 이월한다.", "휴가")

    detail = await _detail(pipeline, run_id)
    leave = _by_key(detail.hits)[LEAVE_KEY]
    assert (leave.text, leave.document_id) == (LEAVE, document_id)
    assert detail.hit_document_id(leave) == document_id


async def test_문서가_지워진_줄은_문서의_UUID를_내지_않고_글은_남는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    run_id = await _run(pipeline, Query("연차", (document_only(LEAVE_KEY),)))

    await pipeline.delete(LEAVE_KEY)

    detail = await _detail(pipeline, run_id)
    leave = _by_key(detail.hits)[LEAVE_KEY]
    assert leave.text == LEAVE
    assert detail.hit_document_id(leave) is None
    assert detail.document_id_of("default", LEAVE_KEY) is None


async def test_리랭크_점수를_기록해_다음_실행은_리랭커를_부르지_않는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _QUESTION)
    first, second = FakeReranker(), FakeReranker()
    await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline, Reranking(first))

    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    await run_queued(pipeline, Reranking(second))

    assert (first.pairs, second.pairs) == (2, 0)
    detail = await _detail(pipeline, run_id)
    assert _by_key(detail.hits)[LEAVE_KEY].places["rerank"].score == 2 / 5
    async with pipeline.engine.connect() as connection:
        rows = (await connection.execute(sa.text("SELECT * FROM eval_rerank_scores"))).all()
    assert len(rows) == 2
    stored = " ".join(str(value) for row in rows for value in row)
    assert not any(word in stored for word in (LEAVE, TRAVEL, _QUESTION.text))


async def test_최소_점수로_거른_뒤의_지표는_리랭크_뒤의_줄에서_계산한다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = 0.5"))
    queries = (
        Query("연차 휴가는 며칠 생기나", (passage(),), tags=("휴가",)),
        Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),)),
    )

    run_id = await _run(pipeline, *queries, rerank=Rerank.ON)

    metrics = (await read_run(pipeline, run_id)).metrics
    assert metrics is not None
    assert sorted(metrics.stages) == ["fused", "keyword", "min_score", "rerank", "vector"]
    assert metrics.stages["rerank"].hit_at_10 == 1.0
    assert (metrics.stages["min_score"].queries, metrics.stages["min_score"].hit_at_10) == (2, 0.5)
    assert metrics.tags["휴가"]["min_score"].hit_at_10 == 0.0
    # 걸러진 만큼 분자가 줄고 분모는 10 그대로다.
    assert metrics.stages["min_score"].expected_document_ratio_at_10 == 0.05


async def test_리랭크를_재지_않았거나_최소_점수가_없으면_거른_단계를_내지_않는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = 0.5"))
    without_rerank = await _run(pipeline, _QUESTION)
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE knowledge_bases SET min_score = NULL"))
    without_min_score = await _run(pipeline, _QUESTION, rerank=Rerank.ON)

    for run_id in (without_rerank, without_min_score):
        metrics = (await read_run(pipeline, run_id)).metrics
        assert metrics is not None
        assert "min_score" not in metrics.stages
