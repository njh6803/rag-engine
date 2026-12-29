"""저장한 기대 근거가 지금 문서와 맞는지 확인한다(eval-screen 티켓 05, 명세 "기대 근거의 확인").

실제 테스트 PostgreSQL 위에서 돈다. 문서와 파싱 결과는 저장소로 직접 넣고, 삭제, 복구, 원천 삭제,
정리, 그룹 빼기는 실제 유스케이스로 한다. 질의는 저장할 때의 확인을 거치지 않게 저장소로 넣는다.
평가 실행의 행은 시작하는 경로가 아직 없어 SQL로 넣는다. 요청이 겹치는 것은
`test_evidence_check_crossings.py`가 본다.
"""

import threading
import unicodedata
from datetime import timedelta

import pytest
from tests.app.test_cleanup import delete_source_and_drain, push_source, run_cleanup_at
from tests.records import NOW
from tests.support.evidence_world import (
    BODY,
    document_only,
    edit_evidence,
    page,
    paragraphs,
    passage,
    problems,
    put_document,
    put_run,
    put_set,
    recorded_checks,
    save_content,
)
from tests.support.pipeline import Pipeline

from rag_engine.app import evidence_check as evidence_check_module
from rag_engine.app.evaluation_sets import get_evaluation_set
from rag_engine.app.remove_knowledge_base_group import remove_knowledge_base_group
from rag_engine.app.restore_document import restore_document
from rag_engine.domain.entities import Block, BlockKind, DocumentStatus, SkipReason
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.domain.identifiers import new_id


async def test_문서에_맞는_기대_근거는_까닭이_없다(pipeline: Pipeline) -> None:
    await put_document(pipeline, blocks=[*paragraphs("휴가", page=1), *paragraphs(BODY, page=2)])
    set_id = await put_set(pipeline, [passage(), page(2), document_only()])

    report = await get_evaluation_set(pipeline.unit_of_work, set_id)

    assert await problems(pipeline, set_id) == [[None, None, None]]
    assert (report.attention.query_count, dict(report.attention.counts)) == (0, {})


async def test_글귀는_블록을_이은_글에서_공백과_조합형을_가리지_않고_찾는다(
    pipeline: Pipeline,
) -> None:
    await put_document(pipeline, blocks=paragraphs("연차 휴가는", "15일\t이다."))
    set_id = await put_set(
        pipeline,
        [
            passage("연차휴가는\n15일이다"),
            passage(unicodedata.normalize("NFD", "휴가는 15 일")),
            passage("15일이다. 연차"),
        ],
    )

    assert await problems(pipeline, set_id) == [
        [None, None, EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT]
    ]


async def test_절을_가르는_제목에만_있는_글귀도_문서에_있는_것이다(pipeline: Pipeline) -> None:
    heading = Block(BlockKind.HEADING, "제3장 휴가와 휴직", 1, None, 0)
    await put_document(pipeline, blocks=[heading, *paragraphs(BODY)])
    set_id = await put_set(pipeline, [passage("제3장 휴가와 휴직")])

    assert await problems(pipeline, set_id) == [[None]]


async def test_원천이나_키가_없으면_문서를_찾지_못한_것이다(pipeline: Pipeline) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage(key="없는.pdf"), document_only(source="없는 원천")])

    assert await problems(pipeline, set_id) == [[EvidenceProblem.DOCUMENT_NOT_FOUND] * 2]


async def test_임시_삭제한_문서는_삭제됨이고_되살리면_까닭이_없어진다(pipeline: Pipeline) -> None:
    document = await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage()], [document_only()])

    await pipeline.delete(document.key)
    deleted = await problems(pipeline, set_id)
    await restore_document(pipeline.unit_of_work, document.id, request_id=new_id(), now=NOW)

    assert deleted == [[EvidenceProblem.DOCUMENT_DELETED]] * 2
    assert await problems(pipeline, set_id) == [[None], [None]]


async def test_완전히_지워_삭제_기록만_남은_문서도_삭제됨이다(pipeline: Pipeline) -> None:
    document = await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage()])

    await pipeline.make_tombstone(document.id)

    assert await problems(pipeline, set_id) == [[EvidenceProblem.DOCUMENT_DELETED]]


async def test_원천을_지우면_삭제됨이고_원천까지_정리되면_찾지_못함이다(
    pipeline: Pipeline,
) -> None:
    source = await push_source(pipeline, "nas")
    await put_document(pipeline, blocks=paragraphs(BODY), source=source, fields={"blob_path": None})
    set_id = await put_set(pipeline, [passage(source="nas")])
    before = await problems(pipeline, set_id)

    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.mark_source_deleted(source.id, NOW)
    marked = await problems(pipeline, set_id)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.mark_source_restored(source.id, None)
    await delete_source_and_drain(pipeline, source)
    drained = await problems(pipeline, set_id)
    await run_cleanup_at(pipeline, days_later=31)

    assert before == [[None]]
    # 지움 표시만 서고 문서 행은 아직 그대로인 때도 삭제된 것이다.
    assert marked == [[EvidenceProblem.DOCUMENT_DELETED]]
    assert drained == [[EvidenceProblem.DOCUMENT_DELETED]]
    assert await problems(pipeline, set_id) == [[EvidenceProblem.DOCUMENT_NOT_FOUND]]


async def test_평가를_돌린_지식베이스에서_그룹을_빼면_지식베이스에_없는_문서다(
    pipeline: Pipeline,
) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage()])
    await put_run(pipeline, set_id, pipeline.knowledge_base)
    before = await problems(pipeline, set_id)

    await remove_knowledge_base_group(
        pipeline.unit_of_work,
        pipeline.knowledge_base.id,
        pipeline.group.id,
        request_id=new_id(),
        now=NOW,
    )

    assert before == [[None]]
    assert await problems(pipeline, set_id) == [[EvidenceProblem.DOCUMENT_NOT_IN_KNOWLEDGE_BASE]]


async def test_평가를_돌린_적이_없으면_지식베이스에_없는_문서를_세지_않는다(
    pipeline: Pipeline,
) -> None:
    group = await pipeline.add_group("어디에도 없는 그룹")
    await put_document(pipeline, blocks=paragraphs(BODY), group=group)
    set_id = await put_set(pipeline, [passage()])

    report = await get_evaluation_set(pipeline.unit_of_work, set_id)

    assert (report.attention.query_count, report.attention.target) == (0, None)


async def test_가장_최근에_평가를_시작한_지식베이스_하나에_댄다(pipeline: Pipeline) -> None:
    group = await pipeline.add_group("영업")
    sales, _ = await pipeline.add_knowledge_base("영업 지원", group)
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage()])
    await put_run(pipeline, set_id, pipeline.knowledge_base, at=NOW + timedelta(hours=1))
    # 먼저 시작한 것을 나중에 넣는다. 넣은 차례가 아니라 시작한 때로 고른다.
    await put_run(pipeline, set_id, sales, at=NOW)
    # 일정의 회차가 "시작하지 않음"으로 남은 것은 평가를 시작한 것이 아니다.
    await put_run(pipeline, set_id, sales, at=NOW + timedelta(hours=2), status="not_started")
    # 시작 확인에 걸려 돌지 못하고 실패로 남은 회차도 그렇다.
    await put_run(pipeline, set_id, sales, at=NOW + timedelta(hours=2), status="failed")
    first = (await get_evaluation_set(pipeline.unit_of_work, set_id)).attention

    await put_run(pipeline, set_id, sales, at=NOW + timedelta(hours=3), status="queued")
    second = (await get_evaluation_set(pipeline.unit_of_work, set_id)).attention

    assert first.target is not None
    assert second.target is not None
    assert (first.target.name, first.query_count) == ("default", 0)
    assert (second.target.name, second.query_count) == ("영업 지원", 1)
    assert dict(second.counts) == {EvidenceProblem.DOCUMENT_NOT_IN_KNOWLEDGE_BASE: 1}


async def test_다시_파싱되어_글귀가_사라지거나_쪽이_줄면_맞지_않게_된다(
    pipeline: Pipeline,
) -> None:
    document = await put_document(
        pipeline, blocks=[*paragraphs("휴가", page=1), *paragraphs(BODY, page=2)]
    )
    set_id = await put_set(pipeline, [passage(), page(2)], [page(1)])
    before = await problems(pipeline, set_id)

    await save_content(
        pipeline, document.id, paragraphs("휴가를 고쳤다.", page=1), NOW + timedelta(days=1)
    )
    changed = await problems(pipeline, set_id)
    attention = (await get_evaluation_set(pipeline.unit_of_work, set_id)).attention
    await save_content(
        pipeline, document.id, paragraphs("휴가", BODY, page=2), NOW + timedelta(days=2)
    )

    assert before == [[None, None], [None]]
    assert changed == [
        [EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT, EvidenceProblem.PAGE_NOT_IN_DOCUMENT],
        [None],
    ]
    # 질의 하나에 까닭이 둘이면 까닭마다 한 번씩 세고, 확인 필요는 질의 한 건이다.
    assert (attention.query_count, dict(attention.counts)) == (
        1,
        {EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT: 1, EvidenceProblem.PAGE_NOT_IN_DOCUMENT: 1},
    )
    assert await problems(pipeline, set_id) == [
        [None, None],
        [EvidenceProblem.PAGE_NOT_IN_DOCUMENT],
    ]


@pytest.mark.parametrize(
    "fields",
    [
        {"status": DocumentStatus.RECEIVED},
        {"status": DocumentStatus.FAILED, "error_code": ErrorCode.PARSE_FAILED},
        {"status": DocumentStatus.SKIPPED, "skip_reason": SkipReason.ENCRYPTED},
    ],
    ids=["색인을 기다림", "실패", "건너뜀"],
)
@pytest.mark.parametrize("blocks", [None, paragraphs("옛 글", page=1)], ids=["없음", "옛 결과"])
async def test_기다리거나_실패했거나_건너뛴_문서는_옛_파싱_결과가_남아도_맞지_않는_것이_아니다(
    pipeline: Pipeline, fields: dict[str, object], blocks: list[Block] | None
) -> None:
    await put_document(pipeline, blocks=blocks, fields=fields)
    set_id = await put_set(pipeline, [passage("문서에 없는 글귀"), page(99), document_only()])

    assert await problems(pipeline, set_id) == [[None, None, None]]


async def test_파싱_결과가_같으면_본문을_다시_읽지_않는다(pipeline: Pipeline) -> None:
    document = await put_document(pipeline, blocks=paragraphs(BODY, page=1))
    set_id = await put_set(pipeline, [passage(), page(1)])
    first = await problems(pipeline, set_id)

    # 파싱한 때는 그대로 두고 본문만 바꾼다. 다시 읽었다면 맞지 않는 것으로 나온다.
    await save_content(pipeline, document.id, paragraphs("다른 글", page=7), NOW)
    same = await problems(pipeline, set_id)
    attention = (await get_evaluation_set(pipeline.unit_of_work, set_id)).attention
    await save_content(
        pipeline, document.id, paragraphs("다른 글", page=7), NOW + timedelta(seconds=1)
    )

    assert first == same == [[None, None]]
    assert attention.query_count == 0
    assert await problems(pipeline, set_id) == [
        [EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT, EvidenceProblem.PAGE_NOT_IN_DOCUMENT]
    ]


async def test_질의를_고치면_옛_확인_결과가_남지_않는다(pipeline: Pipeline) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY, "출장비는 실비다."))
    set_id = await put_set(pipeline, [passage("없는 글귀")])
    before = await problems(pipeline, set_id)
    checked = await recorded_checks(pipeline)

    await edit_evidence(pipeline.unit_of_work, set_id, passage("출장비는 실비다"))

    assert before == [[EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT]]
    assert checked == [False]
    assert await recorded_checks(pipeline) == [None]
    assert await problems(pipeline, set_id) == [[None]]


async def test_글귀를_찾는_계산은_이벤트_루프의_스레드에서_하지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage()])
    threads: list[threading.Thread] = []
    original = evidence_check_module.normalize_text

    def record(text: str) -> str:
        threads.append(threading.current_thread())
        return original(text)

    monkeypatch.setattr(evidence_check_module, "normalize_text", record)

    await problems(pipeline, set_id)

    assert threads != []
    assert threading.current_thread() not in threads
