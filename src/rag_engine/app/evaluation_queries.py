"""평가 세트의 질의를 추가하고 보고 수정하고 삭제하는 유스케이스(eval-screen 명세 "평가 세트",
"관리 API").

값이 규칙에 어긋나면 422 `validation_error`, 없는 세트면 404 `evaluation_set_not_found`, 그
세트에 없는 질의면 404 `evaluation_query_not_found`, 추가한 뒤의 질의 수가 상한을 넘으면 422
`too_many_queries`다. 상한은 추가할 때만 보므로 상한을 낮춘 뒤 이미 더 많은 세트도 읽고 수정할
수 있다.

추가, 수정, 삭제는 세트 행을 잠그고 하고 세트의 "수정한 때"를 바꾼다. 문체 추정은 형태소
분석이라 잠금을 쥐기 전에 다른 스레드에서 한다.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError, TooManyQueriesError
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    ExpectedEvidence,
    InvalidQueryValue,
    QueryContent,
    QueryFilter,
    QueryStyle,
    checked_query,
    normalize_query_content,
    query_fingerprint,
    tidy_filter_tag,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import QueryStyleEstimator, Transaction, UnitOfWork

_VALUE_KIND: Final = "invalid_value"


@dataclass(frozen=True, slots=True)
class QueryDraft:
    """요청이 보낸 그대로의 질의. `style`이 `None`이면 글에서 추정한다."""

    query: str
    style: QueryStyle | None
    tags: Sequence[str]
    evidence: Sequence[ExpectedEvidence]


@dataclass(frozen=True, slots=True)
class LocatedQuery:
    """질의와, 기대 근거가 가리키는 문서 가운데 지금 있는 것의 ID((원천 이름, 문서 키)마다).
    `document_ids`는 함께 읽은 질의들의 것이라 이 질의가 가리키지 않는 짝도 들 수 있다."""

    query: EvaluationQuery
    document_ids: dict[tuple[str, str], UUID]


@dataclass(frozen=True, slots=True)
class _Style:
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
) -> LocatedQuery:
    """세트의 맨 뒤에 질의를 추가한다."""
    content = _checked(draft)
    style = await _style_of(estimate_style, content)
    async with unit_of_work.begin() as transaction:
        await _lock_set(transaction, set_id)
        excess = await transaction.evaluation_queries.count(set_id) + 1 - max_queries
        if excess > 0:
            raise TooManyQueriesError(max_queries=max_queries, excess=excess)
        # ID는 세트를 잠근 뒤에 만든다. 그래야 ID의 차례가 세트 안의 차례와 같아, 이어 읽기의
        # 기준인 질의가 삭제돼도 그 뒤를 고를 수 있다.
        position = await transaction.evaluation_queries.next_position(set_id)
        created = _query(new_id(), set_id, position, content, style)
        await transaction.evaluation_queries.add(created)
        await transaction.evaluation_sets.touch(set_id, now)
        return await _located(transaction, created)


async def update_evaluation_query(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    set_id: UUID,
    query_id: UUID,
    draft: QueryDraft,
    *,
    now: datetime,
) -> LocatedQuery:
    """질의를 통째로 바꾼다. 차례는 그대로다."""
    content = _checked(draft)
    style = await _style_of(estimate_style, content)
    async with unit_of_work.begin() as transaction:
        await _lock_set(transaction, set_id)
        current = await _found(transaction, set_id, query_id)
        changed = _query(current.id, set_id, current.position, content, style)
        await transaction.evaluation_queries.replace(changed)
        await transaction.evaluation_sets.touch(set_id, now)
        return await _located(transaction, changed)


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
) -> LocatedQuery:
    async with unit_of_work.begin() as transaction:
        await _require_set(transaction, set_id)
        return await _located(transaction, await _found(transaction, set_id, query_id))


async def list_evaluation_queries(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    query_filter: QueryFilter,
    limit: int,
    after: UUID | None,
) -> list[LocatedQuery]:
    if query_filter.tag is not None:
        query_filter = replace(query_filter, tag=tidy_filter_tag(query_filter.tag))
    async with unit_of_work.begin() as transaction:
        await _require_set(transaction, set_id)
        found = await transaction.evaluation_queries.list_page(set_id, query_filter, limit, after)
        document_ids = await _document_ids(transaction, found)
    return [LocatedQuery(query, document_ids) for query in found]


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


async def _style_of(estimate_style: QueryStyleEstimator, content: QueryContent) -> _Style:
    if content.style is not None:
        return _Style(content.style, auto=False)
    return _Style(await asyncio.to_thread(estimate_style, content.query), auto=True)


def _query(
    query_id: UUID,
    set_id: UUID,
    position: int,
    content: QueryContent,
    style: _Style,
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


async def _found(transaction: Transaction, set_id: UUID, query_id: UUID) -> EvaluationQuery:
    found = await transaction.evaluation_queries.get(set_id, query_id)
    if found is None:
        raise _query_not_found()
    return found


async def _located(transaction: Transaction, query: EvaluationQuery) -> LocatedQuery:
    return LocatedQuery(query, await _document_ids(transaction, [query]))


async def _document_ids(
    transaction: Transaction, queries: Sequence[EvaluationQuery]
) -> dict[tuple[str, str], UUID]:
    return await transaction.evaluation_queries.find_document_ids(
        (evidence.source, evidence.key) for query in queries for evidence in query.evidence
    )
