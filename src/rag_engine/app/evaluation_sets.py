"""평가 세트를 만들고 보고 이름과 설명을 고치고 삭제하는 유스케이스(eval-screen 명세 "평가 세트",
"관리 API").

이름과 설명의 규칙에 어긋나면 422 `validation_error`, 이름이 겹치면 409
`evaluation_set_name_taken`, 없는 세트면 404 `evaluation_set_not_found`다. 이름과 설명만 고치면
세트의 "수정한 때"는 그대로다. 삭제는 세트 행을 잠그고 한다.
"""

from dataclasses import replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.knowledge_base_checks import checked_description
from rag_engine.domain.errors import (
    ErrorCode,
    EvaluationSetNameTakenError,
    InvalidInput,
    RequestError,
)
from rag_engine.domain.evaluation_sets import EvaluationSet, normalize_evaluation_set_name
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork
from rag_engine.domain.resource_names import InvalidResourceName

_NAME_KIND: Final = "invalid_name"


def _not_found() -> RequestError:
    return RequestError(ErrorCode.EVALUATION_SET_NOT_FOUND, "그런 평가 세트가 없다")


def _name_taken() -> RequestError:
    return RequestError(ErrorCode.EVALUATION_SET_NAME_TAKEN, "같은 이름의 평가 세트가 이미 있다")


def _checked_name(name: str) -> str:
    try:
        return normalize_evaluation_set_name(name)
    except InvalidResourceName as error:
        raise InvalidInput(("name",), _NAME_KIND, str(error)) from None


async def create_evaluation_set(
    unit_of_work: UnitOfWork, name: str, description: str, now: datetime
) -> EvaluationSet:
    """질의가 없는 평가 세트를 만든다. "수정한 때"는 만든 때에서 시작한다."""
    created = EvaluationSet(
        id=new_id(),
        name=_checked_name(name),
        description=checked_description(description),
        modified_at=now,
        created_at=now,
    )
    try:
        async with unit_of_work.begin() as transaction:
            await transaction.evaluation_sets.add(created)
    except EvaluationSetNameTakenError:
        raise _name_taken() from None
    return created


async def list_evaluation_sets(
    unit_of_work: UnitOfWork, limit: int, after: UUID | None
) -> list[EvaluationSet]:
    async with unit_of_work.begin() as transaction:
        return await transaction.evaluation_sets.list_recent(limit, after)


async def get_evaluation_set(unit_of_work: UnitOfWork, set_id: UUID) -> EvaluationSet:
    async with unit_of_work.begin() as transaction:
        found = await transaction.evaluation_sets.get(set_id)
    if found is None:
        raise _not_found()
    return found


async def update_evaluation_set(
    unit_of_work: UnitOfWork, set_id: UUID, *, name: str | None, description: str | None
) -> EvaluationSet:
    """보낸 칸만 고친다. "수정한 때"는 바꾸지 않는다."""
    new_name = None if name is None else _checked_name(name)
    new_description = None if description is None else checked_description(description)
    try:
        async with unit_of_work.begin() as transaction:
            current = await _locked(transaction, set_id)
            changed = replace(
                current,
                name=current.name if new_name is None else new_name,
                description=current.description if new_description is None else new_description,
            )
            await transaction.evaluation_sets.update(changed)
    except EvaluationSetNameTakenError:
        raise _name_taken() from None
    return changed


async def delete_evaluation_set(unit_of_work: UnitOfWork, set_id: UUID) -> None:
    async with unit_of_work.begin() as transaction:
        await _locked(transaction, set_id)
        await transaction.evaluation_sets.delete(set_id)


async def _locked(transaction: Transaction, set_id: UUID) -> EvaluationSet:
    found = await transaction.evaluation_sets.lock(set_id)
    if found is None:
        raise _not_found()
    return found
