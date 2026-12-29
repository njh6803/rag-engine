"""평가 세트를 CSV로 올리고 내려받는 유스케이스(eval-screen 명세 "CSV", "관리 API").

올리기는 파일을 읽어 확인하고(422 `csv_not_decodable`, `csv_invalid`), 상한을 넘으면 거절하고
(422 `too_many_queries`), 빈 문체를 추정한 뒤 한 작업 단위에서 저장한다. 어느 단계에서 거절하든
아무것도 저장하지 않는다. 있는 세트에 올릴 때는 세트 행을 잠근 채 "모두 바꾸기"면 지금 질의를
삭제하고 넣고, "덧붙이기"면 뒤에 넣고, "수정한 때"를 바꾼다. 상한은 잠근 뒤에 다시 센다.

CSV는 형식만 본다. 문서를 찾지 못하거나 글귀가 없는 기대 근거도 저장하고, 올린 질의 가운데
확인이 필요한 것의 수를 까닭마다 낸다. 그 확인은 저장하기 전에 마쳐, 저장을 확정한 뒤에는
데이터베이스를 더 읽지 않는다. 저장한 뒤의 실패가 올린 사람에게 실패로 보여 같은 파일을 다시 올리는
일을 줄이려는 것이다. 확인 결과는 적지 않고 다음 읽기가 채운다.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from rag_engine.app.evaluation_queries import StyleChoice, build_query, style_of
from rag_engine.app.evaluation_sets import (
    EvidenceAttention,
    evidence_attention,
    name_taken,
    new_evaluation_set,
    set_not_found,
)
from rag_engine.app.evidence_check import CheckTarget, assess_evidence, read_check_target
from rag_engine.domain.errors import (
    CsvInvalidError,
    ErrorCode,
    EvaluationSetNameTakenError,
    RequestError,
    TooManyQueriesError,
)
from rag_engine.domain.evaluation_csv import (
    ParsedCsv,
    decode_csv,
    parse_evaluation_csv,
    render_evaluation_csv,
)
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    EvidenceKind,
    QueryContent,
    QueryFilter,
)
from rag_engine.domain.evaluation_sets import EvaluationSet
from rag_engine.domain.evidence_check import EvidenceAssessment
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import QueryStyleEstimator, Transaction, UnitOfWork


class ImportMode(StrEnum):
    """있는 세트에 올리는 방식. 지금 질의를 모두 삭제하고 넣거나 뒤에 더한다."""

    REPLACE = "replace"
    APPEND = "append"


@dataclass(frozen=True, slots=True)
class CsvImport:
    """올린 결과. 수는 모두 올린 파일의 것이다. `attention`은 올린 질의 가운데 확인이 필요한
    것이다."""

    evaluation_set: EvaluationSet
    received_line_count: int
    query_count: int
    evidence_count: int
    document_only_evidence_count: int
    estimated_style_count: int
    attention: EvidenceAttention


@dataclass(frozen=True, slots=True)
class CsvExport:
    name: str
    data: bytes


async def import_evaluation_set(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    *,
    name: str,
    description: str,
    data: bytes,
    max_queries: int,
    now: datetime,
) -> CsvImport:
    """CSV의 질의를 담은 새 세트를 만든다."""
    created = new_evaluation_set(name, description, now)
    upload = await _parse_upload(data, max_queries)
    _refuse_excess(upload.query_count - max_queries, max_queries)
    styles = await _styles_of(estimate_style, upload.queries)
    assessment = await _assess(unit_of_work, upload.queries)
    try:
        async with unit_of_work.begin() as transaction:
            await transaction.evaluation_sets.add(created)
            queries = await _add_queries(transaction, created.id, upload.queries, styles)
            target = await read_check_target(transaction, created.id)
    except EvaluationSetNameTakenError:
        raise name_taken() from None
    return _report(created, upload, queries, assessment, target)


async def import_evaluation_queries(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    set_id: UUID,
    *,
    mode: ImportMode,
    data: bytes,
    max_queries: int,
    now: datetime,
) -> CsvImport:
    """CSV의 질의로 세트의 질의를 모두 바꾸거나 뒤에 더한다."""
    async with unit_of_work.begin() as transaction:
        if await transaction.evaluation_sets.get(set_id) is None:
            raise set_not_found()
        kept = await _kept_count(transaction, set_id, mode)
    upload = await _parse_upload(data, max_queries)
    # 문체를 추정하기 전에 상한을 먼저 본다. 잠근 뒤에 다시 본다.
    _refuse_excess(kept + upload.query_count - max_queries, max_queries)
    styles = await _styles_of(estimate_style, upload.queries)
    assessment = await _assess(unit_of_work, upload.queries)
    async with unit_of_work.begin() as transaction:
        locked = await transaction.evaluation_sets.lock(set_id)
        if locked is None:
            raise set_not_found()
        kept = await _kept_count(transaction, set_id, mode)
        _refuse_excess(kept + upload.query_count - max_queries, max_queries)
        if mode is ImportMode.REPLACE:
            await transaction.evaluation_queries.delete_all(set_id)
        queries = await _add_queries(transaction, set_id, upload.queries, styles)
        await transaction.evaluation_sets.touch(set_id, now)
        target = await read_check_target(transaction, set_id)
    return _report(replace(locked, modified_at=now), upload, queries, assessment, target)


async def export_evaluation_set(unit_of_work: UnitOfWork, set_id: UUID) -> CsvExport:
    """세트의 질의를 차례대로 적은 CSV."""
    async with unit_of_work.begin() as transaction:
        found = await transaction.evaluation_sets.get(set_id)
        if found is None:
            raise set_not_found()
        queries = await transaction.evaluation_queries.list_page(set_id, QueryFilter(), None, None)
    return CsvExport(found.name, await asyncio.to_thread(render_evaluation_csv, queries))


async def _parse_upload(data: bytes, max_queries: int) -> ParsedCsv:
    text = await asyncio.to_thread(decode_csv, data)
    if text is None:
        raise RequestError(ErrorCode.CSV_NOT_DECODABLE, "파일의 글자를 읽지 못했다")
    parsed = await asyncio.to_thread(parse_evaluation_csv, text, max_queries=max_queries)
    if parsed.error_count:
        raise CsvInvalidError(
            line_errors=parsed.errors,
            error_count=parsed.error_count,
            bad_line_count=parsed.bad_line_count,
        )
    return parsed


def _refuse_excess(excess: int, max_queries: int) -> None:
    if excess > 0:
        raise TooManyQueriesError(max_queries=max_queries, excess=excess)


async def _kept_count(transaction: Transaction, set_id: UUID, mode: ImportMode) -> int:
    """올린 뒤에도 남는 지금 질의의 수."""
    if mode is ImportMode.REPLACE:
        return 0
    return await transaction.evaluation_queries.count(set_id)


async def _styles_of(
    estimate_style: QueryStyleEstimator, contents: Sequence[QueryContent]
) -> list[StyleChoice]:
    return [await style_of(estimate_style, content) for content in contents]


async def _add_queries(
    transaction: Transaction,
    set_id: UUID,
    contents: Sequence[QueryContent],
    styles: Sequence[StyleChoice],
) -> list[EvaluationQuery]:
    # ID는 세트를 잠근 뒤에 차례대로 만든다. 새 세트는 아직 다른 요청이 볼 수 없다.
    first = await transaction.evaluation_queries.next_position(set_id)
    queries = [
        build_query(new_id(), set_id, first + index, content, style)
        for index, (content, style) in enumerate(zip(contents, styles, strict=True))
    ]
    await transaction.evaluation_queries.add_many(queries)
    return queries


async def _assess(unit_of_work: UnitOfWork, contents: Sequence[QueryContent]) -> EvidenceAssessment:
    evidence = [item for content in contents for item in content.evidence]
    return await assess_evidence(unit_of_work, evidence, {})


def _report(
    evaluation_set: EvaluationSet,
    upload: ParsedCsv,
    queries: Sequence[EvaluationQuery],
    assessment: EvidenceAssessment,
    target: CheckTarget | None,
) -> CsvImport:
    rows = [(query.id, item) for query in queries for item in query.evidence]
    return CsvImport(
        evaluation_set=evaluation_set,
        received_line_count=upload.row_count,
        query_count=len(queries),
        evidence_count=len(rows),
        document_only_evidence_count=sum(item.kind is EvidenceKind.DOCUMENT for _, item in rows),
        estimated_style_count=sum(query.style_auto for query in queries),
        attention=evidence_attention(rows, assessment, target),
    )
