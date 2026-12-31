"""진단 묶음의 지식베이스 칸에 실리는 사본의 모습과 남은 표시가 데이터베이스에 적힌 값과 같은지 실제
PostgreSQL과 Qdrant 위에서 본다(qdrant-search 23).
"""

from datetime import timedelta

from tests.support.copy_world import CopyWorld
from tests.support.search_copy_marks import all_marks

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.app.admin_knowledge_bases import (
    KnowledgeBaseReport,
    list_knowledge_base_reports_with_search_copy,
)
from rag_engine.app.diag_index import index_check, knowledge_bases_fact
from rag_engine.domain.diag_bundles import iso_utc
from rag_engine.domain.diag_checks import ResultCode
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION


async def _reports(world: CopyWorld) -> list[KnowledgeBaseReport]:
    return await list_knowledge_base_reports_with_search_copy(
        world.pipeline.unit_of_work, compute_index_elements
    )


def _fact_of(reports: list[KnowledgeBaseReport]) -> dict[str, JsonValue]:
    (fact,) = knowledge_bases_fact(reports)
    assert isinstance(fact, dict)
    return fact


async def test_사본의_모습과_남은_표시가_데이터베이스에_적힌_값과_같다(
    copy_world: CopyWorld,
) -> None:
    first = await copy_world.index("규정.docx")
    await copy_world.index("휴가.docx", "경조사 휴가는 닷새다.")
    values = await copy_world.expected()
    chunks = len(values)
    of_first = sum(1 for document_id, _, _ in values.values() if document_id == first)
    marks = await all_marks(copy_world.pipeline.engine)

    # 채우기 전. 사본의 줄이 없고 색인 작업이 남긴 표시만 있다.
    reports = await _reports(copy_world)
    fact = _fact_of(reports)
    assert fact["search_copy"] == {
        "format_version": None,
        "fill_started_at": None,
        "filled_at": None,
        "chunk_count": chunks,
        "filled_chunk_count": 0,
    }
    assert fact["copy_marks"] == {
        "count": len(marks),
        "by_reason": {},
        "oldest_marked_at": iso_utc(min(mark.first_marked_at for mark in marks)),
    }
    assert index_check(reports).code is ResultCode.SEARCH_COPY_NOT_READY

    # 채우는 중. 문서 하나가 거절당해 남았다.
    copy_world.faulty.fail_document(first, CopyFailureReason.REJECTED)
    await copy_world.drain()
    state = await copy_world.state()
    assert state is not None
    (left,) = await all_marks(copy_world.pipeline.engine)

    reports = await _reports(copy_world)
    fact = _fact_of(reports)
    assert fact["search_copy"] == {
        "format_version": SEARCH_COPY_FORMAT_VERSION,
        "fill_started_at": iso_utc(state.fill_started_at),
        "filled_at": None,
        "chunk_count": chunks,
        "filled_chunk_count": chunks - of_first,
    }
    assert fact["copy_marks"] == {
        "count": 1,
        "by_reason": {"rejected": 1},
        "oldest_marked_at": iso_utc(left.first_marked_at),
    }
    assert index_check(reports).code is ResultCode.SEARCH_COPY_NOT_READY

    # 다 채웠다.
    copy_world.faulty.recover()
    copy_world.pipeline.clock[0] += timedelta(hours=1)
    await copy_world.drain()
    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is not None

    reports = await _reports(copy_world)
    fact = _fact_of(reports)
    assert fact["search_copy"] == {
        "format_version": SEARCH_COPY_FORMAT_VERSION,
        "fill_started_at": iso_utc(state.fill_started_at),
        "filled_at": iso_utc(state.filled_at),
        "chunk_count": chunks,
        "filled_chunk_count": chunks,
    }
    assert fact["copy_marks"] == {"count": 0, "by_reason": {}, "oldest_marked_at": None}
    assert index_check(reports).code is ResultCode.OK

    # 채운 뒤에 색인한 문서의 표시는 채우기가 남긴 것이 아니다. 채운 조각의 수에서 빼지 않는다.
    await copy_world.index("출장.docx", "출장비는 다음 달에 정산한다.")
    total = len(await copy_world.expected())
    (later,) = await all_marks(copy_world.pipeline.engine)

    fact = _fact_of(await _reports(copy_world))
    assert fact["search_copy"] == {
        "format_version": SEARCH_COPY_FORMAT_VERSION,
        "fill_started_at": iso_utc(state.fill_started_at),
        "filled_at": iso_utc(state.filled_at),
        "chunk_count": total,
        "filled_chunk_count": total,
    }
    assert fact["copy_marks"] == {
        "count": 1,
        "by_reason": {},
        "oldest_marked_at": iso_utc(later.first_marked_at),
    }
