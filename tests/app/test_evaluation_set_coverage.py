"""평가 세트의 문서가 지식베이스마다 몇 건 들어 있는지(eval-screen 티켓 05, 명세 "기대 근거의
확인"의 "문서가 든 지식베이스" 표).

실제 테스트 PostgreSQL 위에서 돈다. 색인 버전의 번호는 지식베이스 화면이 쓰는 조회의 번호와 맞댄다.
"""

from dataclasses import replace

from tests.records import make_knowledge_base
from tests.support.evidence_world import (
    document_only,
    page,
    paragraphs,
    passage,
    put_document,
    put_set,
)
from tests.support.pipeline import Pipeline

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.app.admin_knowledge_bases import get_knowledge_base_detail
from rag_engine.app.evaluation_sets import KnowledgeBaseCoverage, get_evaluation_set


async def _coverage(pipeline: Pipeline) -> dict[str, KnowledgeBaseCoverage]:
    set_id = await put_set(pipeline)
    report = await get_evaluation_set(pipeline.unit_of_work, set_id)
    return {line.name: line for line in report.knowledge_bases}


async def test_서로_다른_문서를_세고_지식베이스마다_지금_든_문서만_센다(
    pipeline: Pipeline,
) -> None:
    sales = await pipeline.add_group("영업")
    unused = await pipeline.add_group("아무 데도 안 든 그룹")
    await pipeline.add_knowledge_base("영업 지원", sales)
    await pipeline.add_knowledge_base("전사 지식", sales, pipeline.group)
    await pipeline.add_knowledge_base("빈 지식베이스")
    await put_document(pipeline, "기본.pdf", paragraphs("글", page=1))
    await put_document(pipeline, "영업.pdf", group=sales)
    await put_document(pipeline, "남은 그룹.pdf", group=unused)
    await put_document(pipeline, "삭제.pdf")
    await pipeline.delete("삭제.pdf")
    set_id = await put_set(
        pipeline,
        # 같은 문서를 여러 방식과 여러 질의로 가리켜도 문서는 하나다.
        [passage("글", "기본.pdf"), page(1, "기본.pdf"), document_only("영업.pdf")],
        [document_only("기본.pdf"), document_only("남은 그룹.pdf")],
        [document_only("삭제.pdf"), document_only("없는.pdf")],
        # 키가 같아도 원천이 다르면 다른 문서다.
        [document_only("기본.pdf", source="없는 원천")],
    )

    report = await get_evaluation_set(pipeline.unit_of_work, set_id)

    assert report.document_count == 6
    assert {line.name: line.document_count for line in report.knowledge_bases} == {
        "default": 1,
        "영업 지원": 1,
        "전사 지식": 2,
        "빈 지식베이스": 0,
    }


async def test_색인_버전의_번호는_지식베이스_화면의_번호이고_만드는_중이면_재색인_중이다(
    pipeline: Pipeline,
) -> None:
    building = await pipeline.add_building_version()
    before = (await _coverage(pipeline))["default"]
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.switch_current_version(pipeline.knowledge_base.id, building.id)
    detail = await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, pipeline.knowledge_base.id
    )

    after = (await _coverage(pipeline))["default"]

    assert (before.current_version_number, before.reindexing) == (1, True)
    assert (after.current_version_number, after.reindexing) == (2, False)
    assert after.current_version_number == detail.report.numbers[building.id]


async def test_색인된_적이_없는_지식베이스는_번호가_없고_리랭커_사용을_그대로_낸다(
    pipeline: Pipeline,
) -> None:
    ranked, _ = await pipeline.add_knowledge_base("리랭커")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.update_knowledge_base(replace(ranked, reranker_enabled=True))
        await transaction.catalog.add_knowledge_base(
            replace(make_knowledge_base("새 지식베이스"), reranker_enabled=False)
        )

    lines = await _coverage(pipeline)

    assert (lines["리랭커"].current_version_number, lines["리랭커"].reranker_enabled) == (1, True)
    assert lines["새 지식베이스"].current_version_number is None
    assert lines["새 지식베이스"].reranker_enabled is False
