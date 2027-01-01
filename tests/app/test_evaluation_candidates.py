"""빠진 정답 후보의 목록과 기대 근거에 추가하기(eval-screen 티켓 25, 명세 "빠진 정답 후보").

실제 테스트 PostgreSQL 위에서 평가를 끝까지 돌리고 가짜 판정기로 판정한 뒤, 후보를 읽고 추가한다.
문서마다 조각이 하나라 질의 하나의 위쪽에는 세 문서의 조각이 오고, 그 가운데 기대 근거의 문서는
하나라 질의마다 후보가 둘이다.
"""

import asyncio
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.util import await_only
from tests.records import NOW
from tests.support.evaluation_run_world import (
    LEAVE,
    LEAVE_KEY,
    STARTER,
    TRAVEL,
    TRAVEL_KEY,
    Query,
    classified_as,
    document_only,
    index_file,
    make_set,
    passage,
    process,
    read_run,
    start,
)
from tests.support.interleaving import PausingUnitOfWork
from tests.support.judgment_world import (
    IDENTITY,
    QUERIES,
    WELFARE,
    WELFARE_KEY,
    ScriptedJudge,
    allow_export,
    completed_run,
    index_three,
    judge_queued,
    judging_deps,
    report,
    request_judgment,
)
from tests.support.pipeline import Pipeline
from tests.support.reindex import start_until_blocked

from rag_engine.app.evaluation_candidates import (
    CandidateView,
    add_candidate_evidence,
    list_evaluation_candidates,
)
from rag_engine.app.evaluation_queries import (
    QueryDraft,
    create_evaluation_query,
    delete_evaluation_query,
    list_evaluation_queries,
    update_evaluation_query,
)
from rag_engine.app.evaluation_runs import (
    cancel_evaluation_judgment,
    start_evaluation_judgment,
)
from rag_engine.domain.errors import (
    ErrorCode,
    EvidenceRefusedError,
    InvalidInput,
    RequestError,
)
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    EvidenceKind,
    ExpectedEvidence,
    QueryFilter,
    QueryStyle,
    TagPresence,
)
from rag_engine.domain.evaluation_runs import RunQueryFilter
from rag_engine.domain.identifiers import new_id

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

LATER = NOW + timedelta(hours=1)
LEAVE_QUESTION, TRAVEL_QUESTION, WELFARE_QUESTION = (query.text for query in QUERIES)


async def _judged(pipeline: Pipeline, queries: tuple[Query, ...] = QUERIES) -> UUID:
    """세 문서를 색인하고 평가와 판정을 끝까지 돌린 실행의 ID. 판정기는 모든 조각이 관련 있다고
    답한다."""
    await index_three(pipeline)
    await allow_export(pipeline)
    run_id = await completed_run(pipeline, queries=queries)
    await request_judgment(pipeline, run_id)
    await judge_queued(pipeline, ScriptedJudge(relevant=(LEAVE, TRAVEL, WELFARE)))
    return run_id


async def _list(
    pipeline: Pipeline,
    run_id: UUID,
    candidate_filter: RunQueryFilter | None = None,
    *,
    limit: int = 50,
    after: UUID | None = None,
) -> list[CandidateView]:
    return await list_evaluation_candidates(
        pipeline.unit_of_work, run_id, candidate_filter or RunQueryFilter(), limit, after
    )


def _place(view: CandidateView) -> tuple[str, str]:
    return view.candidate.query.query, view.candidate.hit.key


async def _find(pipeline: Pipeline, run_id: UUID, query: str, key: str) -> CandidateView:
    [found] = [v for v in await _list(pipeline, run_id) if _place(v) == (query, key)]
    return found


async def _add(
    pipeline: Pipeline,
    run_id: UUID,
    hit_id: UUID,
    kind: EvidenceKind = EvidenceKind.DOCUMENT,
    text: str | None = None,
) -> CandidateView:
    return await add_candidate_evidence(
        pipeline.unit_of_work,
        run_id,
        hit_id,
        kind=kind,
        passage=text,
        added_by=STARTER,
        now=LATER,
    )


async def _set_queries(pipeline: Pipeline, set_id: UUID) -> dict[str, EvaluationQuery]:
    found = await list_evaluation_queries(pipeline.unit_of_work, set_id, QueryFilter(), 100, None)
    return {item.query.query: item.query for item in found}


async def _set_modified_at(pipeline: Pipeline, set_id: UUID) -> object:
    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.evaluation_sets.get(set_id)
    assert found is not None
    return found.modified_at


def _code(error: pytest.ExceptionInfo[RequestError]) -> ErrorCode:
    return error.value.code


async def test_후보는_기대_근거에_닿지_않고_관련_있다고_본_조각이고_순위_다음_질의_차례다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)

    found = await _list(pipeline, run_id)

    assert len(found) == 6, f"후보 {len(found)}건"
    assert all(not view.candidate.hit.matched_evidence for view in found)
    ranks = [view.candidate.rank for view in found]
    positions = [view.candidate.query.position for view in found]
    assert list(zip(ranks, positions, strict=True)) == sorted(zip(ranks, positions, strict=True))
    assert {view.candidate.stage for view in found} == {"fused"}
    assert all(view.candidate.added is None for view in found)
    assert (await report(pipeline, run_id)).judgment_tally.candidates == 6


async def test_관련_없다고_본_조각은_후보가_아니다(pipeline: Pipeline) -> None:
    await index_three(pipeline)
    await allow_export(pipeline)
    run_id = await completed_run(pipeline)
    await request_judgment(pipeline, run_id)
    await judge_queued(pipeline, ScriptedJudge(relevant=(WELFARE,)))

    found = await _list(pipeline, run_id)

    assert sorted(_place(view) for view in found) == sorted(
        [(LEAVE_QUESTION, WELFARE_KEY), (TRAVEL_QUESTION, WELFARE_KEY)]
    )


async def test_문체와_꼬리표로_거르고_쪽을_나눈다(pipeline: Pipeline) -> None:
    run_id = await _judged(pipeline)
    everything = [view.candidate.hit_id for view in await _list(pipeline, run_id)]

    keyword = await _list(pipeline, run_id, RunQueryFilter(style=QueryStyle.KEYWORD))
    tagged = await _list(pipeline, run_id, RunQueryFilter(tag=" 휴가 "))
    untagged = await _list(pipeline, run_id, RunQueryFilter(presence=TagPresence.UNTAGGED))
    first = await _list(pipeline, run_id, limit=4)
    rest = await _list(pipeline, run_id, limit=4, after=first[-1].candidate.hit_id)
    unknown = await _list(pipeline, run_id, after=new_id())

    assert {view.candidate.query.query for view in keyword} == {TRAVEL_QUESTION}
    assert {view.candidate.query.query for view in tagged} == {LEAVE_QUESTION}
    assert {view.candidate.query.query for view in untagged} == {
        TRAVEL_QUESTION,
        WELFARE_QUESTION,
    }
    assert [view.candidate.hit_id for view in [*first, *rest]] == everything
    assert unknown == []


async def test_끝까지_돌지_않은_평가와_없는_실행의_후보는_거절한다(
    pipeline: Pipeline,
) -> None:
    await index_three(pipeline)
    await allow_export(pipeline)
    waiting = await start(pipeline, await make_set(pipeline, *QUERIES))
    with pytest.raises(RequestError) as unfinished:
        await _list(pipeline, waiting)
    assert _code(unfinished) is ErrorCode.EVALUATION_NOT_COMPLETED
    with pytest.raises(RequestError) as missing:
        await _list(pipeline, new_id())
    assert _code(missing) is ErrorCode.EVALUATION_RUN_NOT_FOUND


async def test_판정이_끝남이_아닌_실행의_후보_목록은_비어_있다(pipeline: Pipeline) -> None:
    run_id = await _judged(pipeline)
    [view, *_] = await _list(pipeline, run_id)
    await request_judgment(pipeline, run_id)

    queued = await _list(pipeline, run_id)
    with pytest.raises(RequestError) as hidden:
        await _add(pipeline, run_id, view.candidate.hit_id)
    await cancel_evaluation_judgment(pipeline.unit_of_work, run_id, now=NOW)
    cancelled = await _list(pipeline, run_id)

    assert queued == [] == cancelled
    assert _code(hidden) is ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND


@pytest.mark.parametrize("how", ["임시_삭제", "그룹에서_빠짐"])
async def test_지식베이스의_문서가_아닌_조각은_판정하지_않아_후보로_나오지_않는다(
    pipeline: Pipeline, how: str
) -> None:
    await index_three(pipeline)
    await allow_export(pipeline)
    run_id = await completed_run(pipeline)
    other = await pipeline.add_group("바깥 그룹")
    async with pipeline.engine.begin() as connection:
        column, value = ("deleted_at", NOW) if how == "임시_삭제" else ("group_id", other.id)
        await connection.execute(
            sa.text(f"UPDATE documents SET {column} = :value WHERE key = :key"),
            {"value": value, "key": WELFARE_KEY},
        )
    await request_judgment(pipeline, run_id)
    await judge_queued(pipeline, ScriptedJudge(relevant=(LEAVE, TRAVEL, WELFARE)))

    found = await _list(pipeline, run_id)

    assert WELFARE_KEY not in {view.candidate.hit.key for view in found}
    assert len(found) == 4


async def test_판정_뒤에_완전히_지운_문서의_조각은_글_없이_보이고_추가할_수_없다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.evaluation_runs.erase_hit_texts([target.candidate.hit.document_id])
    before = await _set_queries(pipeline, set_id)

    erased = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    for kind, text in ((EvidenceKind.DOCUMENT, None), (EvidenceKind.PASSAGE, WELFARE)):
        with pytest.raises(EvidenceRefusedError) as refused:
            await _add(pipeline, run_id, erased.candidate.hit_id, kind, text)
        assert refused.value.code is ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND

    assert (erased.candidate.hit.text, erased.candidate.hit.section) == (None, None)
    assert await _set_queries(pipeline, set_id) == before


async def test_글귀로_추가하면_질의의_기대_근거와_수정한_때가_바뀌고_지표는_그대로다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    run = await read_run(pipeline, run_id)
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)

    added = await _add(
        pipeline, run_id, target.candidate.hit_id, EvidenceKind.PASSAGE, "  해마다 1월 "
    )

    query = (await _set_queries(pipeline, run.eval_set_id))[LEAVE_QUESTION]
    assert query.evidence == (passage(), passage("해마다 1월", WELFARE_KEY))
    assert query.tags == ("휴가",)
    assert await _set_modified_at(pipeline, run.eval_set_id) == LATER
    assert added.candidate.added is not None
    assert (added.candidate.added.at, added.candidate.added.by) == (LATER, STARTER)
    after = await read_run(pipeline, run_id)
    assert after.metrics == run.metrics
    listed = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    assert listed.candidate.added == added.candidate.added
    assert listed.target is not None and listed.target.evidence == query.evidence


async def test_문서만으로_추가하고_같은_기대_근거가_있으면_세트를_바꾸지_않고_성공이다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, TRAVEL_QUESTION, LEAVE_KEY)
    await _add(pipeline, run_id, target.candidate.hit_id)
    first = (await _set_queries(pipeline, set_id))[TRAVEL_QUESTION]
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE eval_sets SET modified_at = :at WHERE id = :id"),
            {"at": NOW, "id": set_id},
        )

    again = await _add(pipeline, run_id, target.candidate.hit_id)

    assert first.evidence[-1] == ExpectedEvidence("default", LEAVE_KEY, EvidenceKind.DOCUMENT)
    assert (await _set_queries(pipeline, set_id))[TRAVEL_QUESTION] == first
    assert await _set_modified_at(pipeline, set_id) == NOW
    assert again.candidate.added is not None


@pytest.mark.parametrize("text", ["조각에 없는 글", "", "  "])
async def test_글귀가_비었거나_조각의_글에_없으면_글귀_칸의_오류다(
    pipeline: Pipeline, text: str
) -> None:
    run_id = await _judged(pipeline)
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)

    with pytest.raises(InvalidInput) as refused:
        await _add(pipeline, run_id, target.candidate.hit_id, EvidenceKind.PASSAGE, text)

    assert refused.value.loc == ("passage",)


async def test_문서가_수정되어_글귀가_없으면_거절하고_세트는_그대로다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    await index_file(pipeline, WELFARE_KEY, "복지 포인트 제도는 없어졌다.", "복지")
    before = await _set_queries(pipeline, set_id)

    with pytest.raises(EvidenceRefusedError) as refused:
        await _add(pipeline, run_id, target.candidate.hit_id, EvidenceKind.PASSAGE, "해마다 1월")

    assert refused.value.code is ErrorCode.PASSAGE_NOT_IN_DOCUMENT
    assert await _set_queries(pipeline, set_id) == before
    assert (await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)).candidate.added is None


async def test_기대_근거가_스무_개면_더하지_않는다(pipeline: Pipeline) -> None:
    # 앞에서부터 자른 글귀는 끝의 공백을 떼면 겹치므로 겹친 것을 뺀다.
    prefixes = dict.fromkeys(LEAVE[:length].strip() for length in range(1, len(LEAVE) + 1))
    twenty = tuple(passage(text) for text in list(prefixes)[:20])
    queries = (Query(LEAVE_QUESTION, twenty), *QUERIES[1:])
    run_id = await _judged(pipeline, queries)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)

    with pytest.raises(RequestError) as refused:
        await _add(pipeline, run_id, target.candidate.hit_id)

    assert _code(refused) is ErrorCode.TOO_MANY_EVIDENCE
    assert len((await _set_queries(pipeline, set_id))[LEAVE_QUESTION].evidence) == 20


async def _replace_queries(pipeline: Pipeline, set_id: UUID, *texts: str) -> None:
    """세트의 질의를 모두 지우고 같은 기대 근거의 새 질의를 넣는다. "모두 바꾸기"로 올린 것처럼
    질의의 UUID가 새로 생긴다."""
    for query in (await _set_queries(pipeline, set_id)).values():
        await delete_evaluation_query(pipeline.unit_of_work, set_id, query.id, now=NOW)
    for text in texts:
        await create_evaluation_query(
            pipeline.unit_of_work,
            classified_as(QueryStyle.SENTENCE),
            set_id,
            QueryDraft(text, None, (), (passage(),)),
            max_queries=100,
            now=NOW,
        )


async def test_원래_질의가_있는데_글을_고쳤으면_거절한다(pipeline: Pipeline) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    original = (await _set_queries(pipeline, set_id))[LEAVE_QUESTION]
    await update_evaluation_query(
        pipeline.unit_of_work,
        classified_as(QueryStyle.SENTENCE),
        set_id,
        original.id,
        QueryDraft("병가는 며칠인가", None, (), original.evidence),
        now=NOW,
    )

    with pytest.raises(RequestError) as refused:
        await _add(pipeline, run_id, target.candidate.hit_id)

    assert _code(refused) is ErrorCode.EVALUATION_QUERY_CHANGED
    assert (await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)).target is None


async def test_모두_바꾼_세트에_글이_같은_질의가_하나면_거기에_더한다(pipeline: Pipeline) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    await _replace_queries(pipeline, set_id, LEAVE_QUESTION, "다른 물음")

    await _add(pipeline, run_id, target.candidate.hit_id)

    query = (await _set_queries(pipeline, set_id))[LEAVE_QUESTION]
    assert [item.key for item in query.evidence] == [LEAVE_KEY, WELFARE_KEY]


@pytest.mark.parametrize("texts", [("다른 물음",), (LEAVE_QUESTION, LEAVE_QUESTION)])
async def test_모두_바꾼_세트에_글이_같은_질의가_없거나_여럿이면_거절한다(
    pipeline: Pipeline, texts: tuple[str, ...]
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    await _replace_queries(pipeline, set_id, *texts)

    with pytest.raises(RequestError) as refused:
        await _add(pipeline, run_id, target.candidate.hit_id)

    assert _code(refused) is ErrorCode.EVALUATION_QUERY_CHANGED


async def test_다른_실행의_줄과_후보가_아닌_줄은_404다(pipeline: Pipeline) -> None:
    run_id = await _judged(pipeline)
    async with pipeline.engine.connect() as connection:
        matched = (
            await connection.execute(
                sa.text("SELECT id FROM eval_run_hits WHERE cardinality(matched_evidence) > 0")
            )
        ).scalars()
        matched_id = next(iter(matched))

    for hit_id in (matched_id, new_id()):
        with pytest.raises(RequestError) as refused:
            await _add(pipeline, run_id, hit_id)
        assert _code(refused) is ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND


async def test_같은_질의에_두_후보를_겹쳐_더하면_세트_행에서_차례가_서고_둘_다_남는다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    travel = await _find(pipeline, run_id, LEAVE_QUESTION, TRAVEL_KEY)
    welfare = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    # 문서만으로 더할 때의 작업 단위는 읽기, 문서 찾기, 쓰기의 셋이다. 셋째(세트 행을 잠그고 쓰는
    # 것)를 커밋 직전에 멈춘다.
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=3)
    first = asyncio.create_task(
        add_candidate_evidence(
            paused,
            run_id,
            travel.candidate.hit_id,
            kind=EvidenceKind.DOCUMENT,
            passage=None,
            added_by=STARTER,
            now=LATER,
        )
    )
    async with asyncio.timeout(60):
        await paused.paused.wait()

    second = await start_until_blocked(
        pipeline.engine, _add(pipeline, run_id, welfare.candidate.hit_id)
    )
    waited = not second.done()
    paused.release.set()
    await first
    await second

    assert waited
    query = (await _set_queries(pipeline, set_id))[LEAVE_QUESTION]
    assert [item.key for item in query.evidence] == [LEAVE_KEY, TRAVEL_KEY, WELFARE_KEY]


async def test_질의의_글을_고치는_요청과_겹치면_기다렸다가_고친_글을_보고_거절한다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    original = (await _set_queries(pipeline, set_id))[LEAVE_QUESTION]
    # 문서만 적은 근거로 고칠 때의 작업 단위는 읽기, 문서 찾기, 쓰기의 셋이다.
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=3)
    edit = asyncio.create_task(
        update_evaluation_query(
            paused,
            classified_as(QueryStyle.SENTENCE),
            set_id,
            original.id,
            QueryDraft("병가는 며칠인가", None, (), (document_only(LEAVE_KEY),)),
            now=NOW,
        )
    )
    async with asyncio.timeout(60):
        await paused.paused.wait()

    add = await start_until_blocked(
        pipeline.engine, _add(pipeline, run_id, target.candidate.hit_id)
    )
    paused.release.set()
    await edit
    with pytest.raises(RequestError) as refused:
        await add

    assert _code(refused) is ErrorCode.EVALUATION_QUERY_CHANGED
    queries = await _set_queries(pipeline, set_id)
    assert queries["병가는 며칠인가"].evidence == (document_only(LEAVE_KEY),)


async def _add_while_held(
    pipeline: Pipeline,
    paused: PausingUnitOfWork,
    held: "asyncio.Task[object]",
    run_id: UUID,
    hit_id: UUID,
) -> "asyncio.Task[object]":
    """`held`가 실행 행을 잠근 채 커밋 직전에 멈춘 동안 추가를 시작하고, 잠금을 풀어 둘 다
    끝낸다. 추가의 작업을 낸다."""
    async with asyncio.timeout(60):
        await paused.paused.wait()
    adding = await start_until_blocked(pipeline.engine, _add(pipeline, run_id, hit_id))
    paused.release.set()
    await held
    return adding


async def test_판정을_다시_거는_요청과_겹치면_기다렸다가_후보가_없다고_거절한다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    before = await _set_queries(pipeline, set_id)
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    again = asyncio.create_task(
        start_evaluation_judgment(paused, run_id, identity=IDENTITY, request_id=new_id(), now=LATER)
    )

    adding = await _add_while_held(pipeline, paused, again, run_id, target.candidate.hit_id)
    with pytest.raises(RequestError) as refused:
        await adding

    assert _code(refused) is ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND
    assert await _set_queries(pipeline, set_id) == before


async def test_문서를_완전히_지우는_일과_겹치면_기다렸다가_글이_없다고_거절한다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    set_id = (await read_run(pipeline, run_id)).eval_set_id
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    before = await _set_queries(pipeline, set_id)
    paused = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async def erase() -> None:
        async with paused.begin() as transaction:
            await transaction.evaluation_runs.erase_hit_texts([target.candidate.hit.document_id])

    erasing = asyncio.create_task(erase())

    adding = await _add_while_held(pipeline, paused, erasing, run_id, target.candidate.hit_id)
    with pytest.raises(EvidenceRefusedError) as refused:
        await adding

    assert refused.value.code is ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND
    assert await _set_queries(pipeline, set_id) == before


async def test_추가한_줄은_모델을_바꿔_다시_판정해_관련_없다고_해도_후보에_남는다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)
    target = await _find(pipeline, run_id, LEAVE_QUESTION, WELFARE_KEY)
    await _add(pipeline, run_id, target.candidate.hit_id)
    other = JudgeIdentity("claude-other", 1)
    await request_judgment(pipeline, run_id, identity=other)
    await process(
        judging_deps(pipeline, ScriptedJudge(relevant=()), identity=other), await pipeline.claim()
    )

    found = await _list(pipeline, run_id)

    assert [_place(view) for view in found] == [(LEAVE_QUESTION, WELFARE_KEY)]
    assert found[0].candidate.added is not None
    assert (await report(pipeline, run_id)).judgment_tally.candidates == 1


async def _list_while_changing(
    pipeline: Pipeline, run_id: UUID, event_name: str, change: str
) -> tuple[list[CandidateView], int]:
    """후보 목록을 읽으며, 조각을 읽는 조회의 앞이나 뒤(`event_name`)에 다른 연결에서 `change`를
    커밋한다. 목록과 커밋한 횟수를 낸다."""
    changed: list[str] = []

    async def commit_change() -> None:
        async with pipeline.engine.begin() as connection:
            await connection.execute(sa.text(change), {"id": run_id})

    def at_hits_query(_connection: object, _cursor: object, statement: str, *_: object) -> None:
        # 이 호출 길에서 조각의 표를 처음 읽는 조회가 후보를 읽는 조회다.
        if not changed and "eval_run_hits" in statement:
            changed.append(change)
            await_only(commit_change())

    sync_engine = pipeline.engine.sync_engine
    event.listen(sync_engine, event_name, at_hits_query)
    try:
        found = await _list(pipeline, run_id)
    finally:
        event.remove(sync_engine, event_name, at_hits_query)
    return found, len(changed)


async def test_후보를_읽는_두_조회_사이에_실행이_지워지면_빈_목록이다(pipeline: Pipeline) -> None:
    run_id = await _judged(pipeline)

    found, changes = await _list_while_changing(
        pipeline, run_id, "after_cursor_execute", "DELETE FROM eval_runs WHERE id = :id"
    )

    assert changes == 1
    assert found == []


async def test_상태를_읽은_뒤_판정이_끝남이_아니게_되면_후보는_빈_목록이다(
    pipeline: Pipeline,
) -> None:
    run_id = await _judged(pipeline)

    found, changes = await _list_while_changing(
        pipeline,
        run_id,
        "before_cursor_execute",
        "UPDATE eval_runs SET judgment_status = 'queued' WHERE id = :id",
    )

    assert changes == 1
    assert found == []
