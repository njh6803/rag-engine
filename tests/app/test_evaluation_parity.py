"""명령줄 도구의 평가와 관리자 페이지의 평가는 같은 조건에서 같은 값을 낸다(eval-screen 티켓 11,
명세 "규칙과 저장").

같은 색인에 같은 질의와 기대 근거를 두 모양으로 댄다. 명령줄 도구의 모양은 읽어 온 묶음(`EvalSet`)을
`run_full_evaluation`에 넘기는 것이고, 화면의 모양은 평가 세트를 만들어 작업자가 끝까지 돌리는
것이다. 기대 근거는 문서와 글귀, 문서와 쪽만 쓰고 낡은 것이 없다.
"""

from tests.records import NOW
from tests.support.copy_world import CopyWorld, reflect
from tests.support.evaluation_run_world import (
    LEAVE,
    LEAVE_KEY,
    TRAVEL,
    TRAVEL_KEY,
    FakeReranker,
    Query,
    Rerank,
    index_both,
    index_file,
    make_set,
    passage,
    read_run,
    run_queued,
    start,
)
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pipeline import Pipeline

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.app.eval_metrics import aggregate
from rag_engine.app.eval_run import EvalRunDeps, Stage, run_full_evaluation
from rag_engine.app.index_document import index_document
from rag_engine.domain.entities import EVALUATION_JOB_KINDS
from rag_engine.domain.eval_set import (
    ChunkingConfig,
    EvalConfig,
    EvalDocument,
    EvalQuery,
    EvalSet,
    EvidenceItem,
    Expectation,
    PageEvidence,
    PassageEvidence,
    QueryList,
    QueryStyle,
)
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence

PDF_KEY = "규정.pdf"
PAGE_LINE = "sick leave needs a doctor note"
# 기대 근거 문서보다 질의의 낱말이 많이 든 문서. 위쪽 10개를 넘겨 지표가 1이 아닌 값이 되게 한다.
_DISTRACTORS = 12


def _page(page: int) -> ExpectedEvidence:
    return ExpectedEvidence("default", PDF_KEY, EvidenceKind.PAGE, page=page)


def _expectation(evidence: ExpectedEvidence) -> Expectation:
    if evidence.kind is EvidenceKind.PAGE:
        assert evidence.page is not None
        return PageEvidence(evidence.source, evidence.key, evidence.page)
    assert evidence.passage is not None
    return PassageEvidence(evidence.source, evidence.key, evidence.passage)


def _bundle(queries: tuple[Query, ...], keys: tuple[str, ...]) -> EvalSet:
    return EvalSet(
        format_version="1",
        name="같은 질의",
        config=EvalConfig(
            embedding_model="test",
            embedding_dimensions=1,
            reranker_model="test",
            chunking=ChunkingConfig("structure_first", 512, 64),
            search_candidates=50,
            tei_version="test",
            judge_model="test",
            judge_prompt_version="test",
        ),
        documents=tuple(
            EvalDocument(key, key, "", "", "", "", NOW.date(), "", 0, NOW) for key in keys
        ),
        evidence=tuple(
            EvidenceItem(f"q{index}", tuple(map(_expectation, query.evidence)), ())
            for index, query in enumerate(queries)
        ),
        query_lists=(
            QueryList(
                "human",
                QueryStyle.QUESTION,
                tuple(
                    EvalQuery(f"q{index}", query.text, None) for index, query in enumerate(queries)
                ),
            ),
        ),
        miss_reviews=(),
    )


async def test_명령줄_도구와_화면의_평가는_모든_단계에서_같은_지표를_낸다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    await index_both(pipeline)
    await pipeline.ingest(pdf_bytes([PdfPage(text_block(PAGE_LINE))]), PDF_KEY)
    await index_document(pipeline.deps(), await pipeline.claim(excluding=EVALUATION_JOB_KINDS))
    distractors = tuple(f"방해{number:02}.docx" for number in range(_DISTRACTORS))
    for key in distractors:
        await index_file(pipeline, key, "국내 출장의 숙박비 숙박비 정산 안내.", key)
    queries = (
        Query("연차 유급휴가는 며칠 생기나", (passage(LEAVE, LEAVE_KEY),)),
        Query("국내 출장의 숙박비 정산", (passage(TRAVEL, TRAVEL_KEY),)),
        Query("sick leave note", (_page(1),)),
        Query("국내 출장의 숙박비 정산 안내", (passage(LEAVE, LEAVE_KEY), _page(1))),
    )
    await reflect(pipeline)
    set_id = await make_set(pipeline, *queries)
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)

    await run_queued(pipeline)
    command_line = await run_full_evaluation(
        EvalRunDeps(
            unit_of_work=pipeline.unit_of_work,
            embedder_for=pipeline.pool,
            tokenize_keywords=tokenize_keywords,
            search_copy=pipeline.search_copy,
        ),
        FakeReranker(),
        _bundle(queries, (LEAVE_KEY, TRAVEL_KEY, PDF_KEY, *distractors)),
        knowledge_base_id=pipeline.knowledge_base.id,
        source_name="default",
        candidates=50,
    )

    metrics = (await read_run(pipeline, run_id)).metrics
    assert metrics is not None
    screen = {stage: metrics.stages[stage.value] for stage in Stage}
    assert screen == {
        stage: aggregate([outcome.score(stage) for outcome in command_line.outcomes])
        for stage in Stage
    }
    # 값이 모두 1이면 같다는 것이 아무것도 가리지 못한다.
    assert any(found.hit_at_10 < 1.0 for found in screen.values())
