"""그룹의 유스케이스(group-kb 명세 "그룹", "관리 API", 티켓 05).

목록과 하나는 그룹마다 든 지식베이스와 문서·원천의 수를 함께 낸다. 만들기와 이름·설명 수정은 이름
규칙(`rag_engine.domain.resource_names`)을 건 뒤 저장하고, 같은 이름이 있으면 409
`group_name_taken`이다. 삭제는 비어 있을 때만 한다. 문서(임시 삭제해 보관 기간이 남은 것 포함)나
가져오는 원천(지운 뒤 보관 중인 것 포함)이 남으면 409 `group_not_empty`이고 기본 그룹은 409
`group_protected`다. 완전히 지운 문서의 삭제 기록 행은 남은 것으로 세지 않고, 삭제하는 작업 단위가
그 행들을 기본 그룹으로 옮긴 뒤 그룹을 지운다. 지식베이스에 든 빈 그룹은 소속과 함께 지운다.

그룹을 지우는 작업 단위는 그룹 행을 고치는 잠금(`FOR UPDATE`)으로 잡은 뒤 남은 것을 세고 지운다.
그룹에 문서나 원천을 넣는 작업 단위는 그룹 행을 함께 읽는 잠금(`FOR SHARE`)으로 먼저 잡아 그룹이
아직 있는지 본다. 그래서 삭제가 먼저 끝나면 뒤의 쓰기가 `group_not_found`를 받고, 쓰기가 먼저 끝나면
삭제가 `group_not_empty`를 받는다.
"""

from datetime import datetime, timedelta
from uuid import UUID

from rag_engine.domain.entities import Group, GroupUsage
from rag_engine.domain.errors import (
    ErrorCode,
    GroupNameTakenError,
    GroupNotEmptyError,
    InvalidInput,
    RequestError,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Catalog, LockMode, UnitOfWork
from rag_engine.domain.resource_names import InvalidResourceName, check_description, normalize_name

_NAME_KIND = "invalid_name"
_DESCRIPTION_KIND = "invalid_description"


def retention_ends_at(usage: GroupUsage, retention_days: int) -> datetime | None:
    """임시 삭제한 문서와 지운 원천 가운데 보관 기간이 가장 늦게 끝나는 때. 지운 것이 없으면
    `None`이다."""
    if usage.last_deleted_at is None:
        return None
    return usage.last_deleted_at + timedelta(days=retention_days)


async def list_group_usages(unit_of_work: UnitOfWork) -> list[GroupUsage]:
    """모든 그룹을 이름 순으로 낸다. 그룹마다 든 지식베이스와 문서·원천의 수가 따라온다."""
    async with unit_of_work.begin() as transaction:
        return await transaction.catalog.list_group_usages()


async def get_group(unit_of_work: UnitOfWork, group_id: UUID) -> GroupUsage:
    """그룹 하나를 낸다. 없으면 404 `group_not_found`다."""
    async with unit_of_work.begin() as transaction:
        return await _require_usage(transaction.catalog, group_id)


async def create_group(unit_of_work: UnitOfWork, name: str, description: str) -> GroupUsage:
    """그룹을 만든다. 이름이 규칙에 어긋나면 422 `validation_error`(`loc`이 `name`이나
    `description`)이고, 같은 이름이 있으면 409 `group_name_taken`이다."""
    group = Group(new_id(), _checked_name(name), _checked_description(description))
    async with unit_of_work.begin() as transaction:
        try:
            await transaction.catalog.create_group(group)
        except GroupNameTakenError:
            raise _name_taken() from None
        return await _require_usage(transaction.catalog, group.id)


async def update_group(
    unit_of_work: UnitOfWork, group_id: UUID, *, name: str | None, description: str | None
) -> GroupUsage:
    """보낸 칸만 고친다. 그룹 행을 고치는 잠금으로 잡은 뒤 읽고 쓰므로 같은 그룹을 동시에 고치면
    뒤에 도착한 요청이 이기고 반쯤 저장되는 일은 없다. 기본 그룹도 이름을 고칠 수 있다."""
    new_name = None if name is None else _checked_name(name)
    new_description = None if description is None else _checked_description(description)
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        locked = await _require_locked(catalog, group_id)
        try:
            await catalog.update_group(
                group_id,
                locked.name if new_name is None else new_name,
                locked.description if new_description is None else new_description,
            )
        except GroupNameTakenError:
            raise _name_taken() from None
        return await _require_usage(catalog, group_id)


async def delete_group(unit_of_work: UnitOfWork, group_id: UUID, *, retention_days: int) -> None:
    """비어 있는 그룹을 지운다. 없으면 404 `group_not_found`, 기본 그룹이면 409 `group_protected`,
    문서나 원천이 남았으면 409 `group_not_empty`(`GroupNotEmptyError`가 수 넷과 보관 기간이 끝나는
    때를 든다)다."""
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        locked = await _require_locked(catalog, group_id)
        if locked.is_default:
            raise RequestError(ErrorCode.GROUP_PROTECTED, "기본 그룹은 삭제할 수 없다")
        usage = await _require_usage(catalog, group_id)
        if not usage.is_empty:
            raise GroupNotEmptyError(
                document_count=usage.document_count,
                deleted_document_count=usage.deleted_document_count,
                source_count=usage.source_count,
                deleted_source_count=usage.deleted_source_count,
                retention_ends_at=retention_ends_at(usage, retention_days),
            )
        default = await catalog.get_default_group()
        if default is None:
            raise RuntimeError("기본 그룹이 없다")
        await transaction.documents.move_purged_documents(group_id, default.id)
        await catalog.delete_group(group_id)


def _checked_name(name: str) -> str:
    try:
        return normalize_name(name)
    except InvalidResourceName as error:
        raise InvalidInput(("name",), _NAME_KIND, str(error)) from None


def _checked_description(description: str) -> str:
    try:
        return check_description(description)
    except InvalidResourceName as error:
        raise InvalidInput(("description",), _DESCRIPTION_KIND, str(error)) from None


def _name_taken() -> RequestError:
    return RequestError(ErrorCode.GROUP_NAME_TAKEN, "같은 이름의 그룹이 이미 있다")


async def _require_locked(catalog: Catalog, group_id: UUID) -> Group:
    locked = await catalog.lock_group(group_id, LockMode.UPDATE)
    if locked is None:
        raise RequestError(ErrorCode.GROUP_NOT_FOUND, "그 UUID의 그룹이 없다")
    return locked


async def _require_usage(catalog: Catalog, group_id: UUID) -> GroupUsage:
    usage = await catalog.get_group_usage(group_id)
    if usage is None:
        raise RequestError(ErrorCode.GROUP_NOT_FOUND, "그 UUID의 그룹이 없다")
    return usage
