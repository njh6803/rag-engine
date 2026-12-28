"""평가 세트의 질의를 추가하고 보고 수정하고 삭제하는 유스케이스(eval-screen 명세 "평가 세트",
"관리 API").

값이 규칙에 어긋나면 422 `validation_error`, 없는 세트면 404 `evaluation_set_not_found`, 그
세트에 없는 질의면 404 `evaluation_query_not_found`, 추가한 뒤의 질의 수가 상한을 넘으면 422
`too_many_queries`다. 상한은 추가할 때만 보므로 상한을 낮춘 뒤 이미 더 많은 세트도 읽고 수정할
수 있다.

새로 적은 기대 근거가 지금 문서와 맞지 않으면 422 `evidence_document_not_found`,
`passage_not_in_document`, `page_not_in_document`로 거절한다. 수정할 때 저장돼 있던 그대로인
기대 근거는 낡았어도 받는다. 그래야 문서가 바뀐 뒤에도 꼬리표 같은 다른 칸을 고칠 수 있다.
읽을 때는 기대 근거마다 맞지 않는 까닭을 낸다.

추가, 수정, 삭제는 세트 행을 잠그고 하고 세트의 "수정한 때"를 바꾼다. 문체 추정은 형태소
분석이라 잠금을 쥐기 전에 다른 스레드에서 한다. 기대 근거의 확인도 잠금을 쥐기 전에 끝낸다.
"""

import asyncio
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.evidence_check import (
    CheckTarget,
    assess_evidence,
    check_and_record_evidence,
    known_checks,
    read_check_target,
)
from rag_engine.domain.errors import (
    ErrorCode,
    EvidenceRefusedError,
    InvalidInput,
    RequestError,
    TooManyQueriesError,
)
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    ExpectedEvidence,
    InvalidQueryValue,
    QueryContent,
    QueryFilter,
    QueryStyle,
    checked_evidence,
    checked_query,
    normalize_query_content,
    query_fingerprint,
    tidy_filter_tag,
)
from rag_engine.domain.evidence_check import EvidenceAssessment, EvidenceProblem, StoredEvidence
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import QueryStyleEstimator, Transaction, UnitOfWork

_VALUE_KIND: Final = "invalid_value"
_REFUSALS: Final[Mapping[EvidenceProblem, tuple[ErrorCode, str]]] = {
    EvidenceProblem.DOCUMENT_NOT_FOUND: (
        ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND,
        "기대 근거의 문서를 찾지 못했다",
    ),
    EvidenceProblem.DOCUMENT_DELETED: (
        ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND,
        "기대 근거의 문서가 삭제됐다",
    ),
    EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT: (
        ErrorCode.PASSAGE_NOT_IN_DOCUMENT,
        "기대 근거의 글귀가 그 문서에 없다",
    ),
    EvidenceProblem.PAGE_NOT_IN_DOCUMENT: (
        ErrorCode.PAGE_NOT_IN_DOCUMENT,
        "기대 근거의 쪽이 그 문서에 없다",
    ),
}


@dataclass(frozen=True, slots=True)
class QueryDraft:
    """요청이 보낸 그대로의 질의. `style`이 `None`이면 글에서 추정한다."""

    query: str
    style: QueryStyle | None
    tags: Sequence[str]
    evidence: Sequence[ExpectedEvidence]


@dataclass(frozen=True, slots=True)
class CheckedQuery:
    """질의와, 그 기대 근거를 지금 문서에 대어 본 결과. `assessment`는 함께 읽은 질의들의 것이라 이
    질의의 것이 아닌 기대 근거도 들 수 있다. `target`은 지식베이스에 없는 문서를 가릴 때 댄
    지식베이스이고, 평가를 돌린 적이 없는 세트면 `None`이다."""

    query: EvaluationQuery
    assessment: EvidenceAssessment
    target: CheckTarget | None

    def problem_of(self, evidence: ExpectedEvidence) -> EvidenceProblem | None:
        """이 질의의 기대 근거가 맞지 않는 까닭. 맞으면 `None`이다."""
        return self.assessment.problem_of(
            evidence, None if self.target is None else self.target.group_ids
        )

    def document_id_of(self, evidence: ExpectedEvidence) -> UUID | None:
        """이 질의의 기대 근거가 가리키는 문서가 지금 있으면 그 ID."""
        document = self.assessment.live_document_of(evidence)
        return None if document is None else document.id

    def needs_check(self) -> bool:
        return any(self.problem_of(item) is not None for item in self.query.evidence)


@dataclass(frozen=True, slots=True)
class StyleChoice:
    """저장할 문체와 그것이 추정한 값인지."""

    value: QueryStyle
    auto: bool


def _set_not_found() -> RequestError:
    return RequestError(ErrorCode.EVALUATION_SET_NOT_FOUND, "그런 평가 세트가 없다")


def _query_not_found() -> RequestError:
    return RequestError(ErrorCode.EVALUATION_QUERY_NOT_FOUND, "이 평가 세트에 그런 질의가 없다")


def _invalid(error: InvalidQueryValue) -> InvalidInput:
    return InvalidInput(error.loc, _VALUE_KIND, str(error))


async def create_evaluation_query(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    set_id: UUID,
    draft: QueryDraft,
    *,
    max_queries: int,
    now: datetime,
) -> CheckedQuery:
    """세트의 맨 뒤에 질의를 추가한다."""
    content = _checked(draft)
    async with unit_of_work.begin() as transaction:
        await _require_set(transaction, set_id)
        target = await read_check_target(transaction, set_id)
    assessment = await assess_evidence(unit_of_work, content.evidence, {})
    _refuse_new_problems(draft, assessment, already_stored=())
    style = await style_of(estimate_style, content)
    async with unit_of_work.begin() as transaction:
        await _lock_set(transaction, set_id)
        excess = await transaction.evaluation_queries.count(set_id) + 1 - max_queries
        if excess > 0:
            raise TooManyQueriesError(max_queries=max_queries, excess=excess)
        # ID는 세트를 잠근 뒤에 만든다. 그래야 ID의 차례가 세트 안의 차례와 같아, 이어 읽기의
        # 기준인 질의가 삭제돼도 그 뒤를 고를 수 있다.
        position = await transaction.evaluation_queries.next_position(set_id)
        created = build_query(new_id(), set_id, position, content, style)
        await transaction.evaluation_queries.add(created)
        await transaction.evaluation_sets.touch(set_id, now)
    return CheckedQuery(created, assessment, target)


async def update_evaluation_query(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    set_id: UUID,
    query_id: UUID,
    draft: QueryDraft,
    *,
    now: datetime,
) -> CheckedQuery:
    """질의를 통째로 바꾼다. 차례는 그대로다."""
    content = _checked(draft)
    async with unit_of_work.begin() as transaction:
        await _require_set(transaction, set_id)
        await _found(transaction, set_id, query_id)
        stored = await transaction.evaluation_queries.list_query_evidence([query_id])
        target = await read_check_target(transaction, set_id)
    assessment = await assess_evidence(unit_of_work, content.evidence, known_checks(stored))
    style = await style_of(estimate_style, content)
    async with unit_of_work.begin() as transaction:
        await _lock_set(transaction, set_id)
        current = await _found(transaction, set_id, query_id)
        changed = build_query(current.id, set_id, current.position, content, style)
        # 잠근 뒤의 질의와 견준다. 확인하는 사이에 다른 요청이 바로잡은 낡은 글귀를 되살리지
        # 않는다.
        _refuse_new_problems(draft, assessment, already_stored=current.evidence)
        await transaction.evaluation_queries.replace(changed)
        await transaction.evaluation_sets.touch(set_id, now)
    return CheckedQuery(changed, assessment, target)


async def delete_evaluation_query(
    unit_of_work: UnitOfWork, set_id: UUID, query_id: UUID, *, now: datetime
) -> None:
    async with unit_of_work.begin() as transaction:
        await _lock_set(transaction, set_id)
        await _found(transaction, set_id, query_id)
        await transaction.evaluation_queries.delete(query_id)
        await transaction.evaluation_sets.touch(set_id, now)


async def get_evaluation_query(
    unit_of_work: UnitOfWork, set_id: UUID, query_id: UUID
) -> CheckedQuery:
    async with unit_of_work.begin() as transaction:
        await _require_set(transaction, set_id)
        found = await _found(transaction, set_id, query_id)
        read = await _read_with_checks(transaction, set_id, [found])
    [checked] = await _check(unit_of_work, set_id, read)
    return checked


async def list_evaluation_queries(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    query_filter: QueryFilter,
    limit: int,
    after: UUID | None,
) -> list[CheckedQuery]:
    return await _list_checked(unit_of_work, set_id, query_filter, limit, after)


async def list_queries_to_check(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    query_filter: QueryFilter,
    limit: int,
    after: UUID | None,
) -> list[CheckedQuery]:
    """맞지 않는 기대 근거가 있는 질의만 `limit`건까지 낸다. 맞는지는 확인해야 알므로 `after` 뒤의
    질의를 모두 읽어 확인한 다음 거른다."""
    checked = await _list_checked(unit_of_work, set_id, query_filter, None, after)
    return [item for item in checked if item.needs_check()][:limit]


async def preview_query_style(estimate_style: QueryStyleEstimator, text: str) -> QueryStyle:
    """저장하지 않고 문체만 추정한다. 글의 규칙은 저장할 때와 같다."""
    try:
        query = checked_query(text)
    except InvalidQueryValue as error:
        raise _invalid(error) from None
    return await asyncio.to_thread(estimate_style, query)


def _checked(draft: QueryDraft) -> QueryContent:
    try:
        return normalize_query_content(draft.query, draft.style, draft.tags, draft.evidence)
    except InvalidQueryValue as error:
        raise _invalid(error) from None


async def style_of(estimate_style: QueryStyleEstimator, content: QueryContent) -> StyleChoice:
    if content.style is not None:
        return StyleChoice(content.style, auto=False)
    return StyleChoice(await asyncio.to_thread(estimate_style, content.query), auto=True)


def build_query(
    query_id: UUID,
    set_id: UUID,
    position: int,
    content: QueryContent,
    style: StyleChoice,
) -> EvaluationQuery:
    return EvaluationQuery(
        id=query_id,
        eval_set_id=set_id,
        position=position,
        query=content.query,
        style=style.value,
        style_auto=style.auto,
        tags=content.tags,
        evidence=content.evidence,
        fingerprint=query_fingerprint(content.query, content.evidence),
    )


async def _lock_set(transaction: Transaction, set_id: UUID) -> None:
    if await transaction.evaluation_sets.lock(set_id) is None:
        raise _set_not_found()


async def _require_set(transaction: Transaction, set_id: UUID) -> None:
    if await transaction.evaluation_sets.get(set_id) is None:
        raise _set_not_found()


@dataclass(frozen=True, slots=True)
class _ReadQueries:
    """한 작업 단위에서 읽은 질의들과 그 기대 근거의 행, 댈 지식베이스."""

    queries: Sequence[EvaluationQuery]
    stored: Sequence[StoredEvidence]
    target: CheckTarget | None


async def _list_checked(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    query_filter: QueryFilter,
    limit: int | None,
    after: UUID | None,
) -> list[CheckedQuery]:
    if query_filter.tag is not None:
        query_filter = replace(query_filter, tag=tidy_filter_tag(query_filter.tag))
    async with unit_of_work.begin() as transaction:
        await _require_set(transaction, set_id)
        found = await transaction.evaluation_queries.list_page(set_id, query_filter, limit, after)
        read = await _read_with_checks(transaction, set_id, found)
    return await _check(unit_of_work, set_id, read)


async def _read_with_checks(
    transaction: Transaction, set_id: UUID, queries: Sequence[EvaluationQuery]
) -> _ReadQueries:
    return _ReadQueries(
        queries=queries,
        stored=await transaction.evaluation_queries.list_query_evidence(
            [query.id for query in queries]
        ),
        target=await read_check_target(transaction, set_id),
    )


async def _check(unit_of_work: UnitOfWork, set_id: UUID, read: _ReadQueries) -> list[CheckedQuery]:
    evidence = [item for query in read.queries for item in query.evidence]
    assessment = await check_and_record_evidence(unit_of_work, set_id, evidence, read.stored)
    return [CheckedQuery(query, assessment, read.target) for query in read.queries]


def _refuse_new_problems(
    draft: QueryDraft,
    assessment: EvidenceAssessment,
    *,
    already_stored: Collection[ExpectedEvidence],
) -> None:
    """새로 적은 기대 근거 가운데 맞지 않는 첫째를 요청에 적은 자리와 함께 거절한다. 같은 기대
    근거는 합쳐서 저장하므로 저장할 목록의 자리는 요청의 자리와 다를 수 있다."""
    for index, raw in enumerate(draft.evidence):
        evidence = checked_evidence(raw)
        problem = assessment.problem_of(evidence, None)
        if problem is not None and evidence not in already_stored:
            code, message = _REFUSALS[problem]
            raise EvidenceRefusedError(code, message, evidence_index=index)


async def _found(transaction: Transaction, set_id: UUID, query_id: UUID) -> EvaluationQuery:
    found = await transaction.evaluation_queries.get(set_id, query_id)
    if found is None:
        raise _query_not_found()
    return found
