"""문서 단위의 쓰기가 지식베이스 행을 잠그고 소속과 살아 있는 버전을 다시 읽는 자리(group-kb 명세
"일이 겹칠 때", 티켓 09).

살아 있는 버전에 문서의 조각이나 색인 상태를 새로 쓰는 작업 단위는 모두 같은 차례를 따른다. 문서
행을 잠근 뒤, 그 문서의 그룹이 든 지식베이스 행을 ID 순으로 잠그고, **잠근 뒤에** 소속과 살아 있는
버전을 다시 읽어 쓸 버전을 정한다. 그룹 넣기와 빼기, 재색인 시작, 지식베이스 삭제가 지식베이스
행을 고치는 잠금으로 잡으므로, 이 쓰기는 그 요청들보다 온전히 앞서거나
온전히 뒤선다. 잠그기 전에 읽은 소속으로 쓰면 그 사이에 그룹을 뺀 지식베이스에 조각이나 색인 상태가
다시 생긴다.

지식베이스 행의 잠금은 기본이 함께 읽는 잠금이다. 만드는 중인 버전에 쓰고 전환 검사를 부르는 곳은
고치는 잠금으로 잡는다. 전환 검사가 그 행을 `FOR UPDATE`로 올려 잠그는데, 함께 읽는 잠금에서 올리면
같은 지식베이스를 쓰는 작업 둘이 서로를 기다리기 때문이다. 전환 검사를 부르지 않는 복구와 앞 결과
지우기(`Exclusive.NONE`)는 만드는 중인 버전에 써도 함께 읽는 잠금이다. 어느 지식베이스를 고치는
잠금으로 잡을지는 부르는 쪽이 `Exclusive`로 정한다.

부르는 쪽은 낸 값의 `writable`에만 쓴다. 잠근 지식베이스의 살아 있는 버전 가운데 쓸 수 있는 잠금을
쥔 것이다. `unreached`는 처음 읽을 때는 없었는데 지금은 대상인 버전이 있다는 뜻이다(그사이 그룹이
다른 지식베이스에 들어갔거나 재색인이 시작됐다). 그 버전은 잠그지 않았거나 쓰기에 모자란 잠금이라
쓰지 않고, 부르는 쪽이 같은 작업 단위에서 그 문서의 대기 작업을 하나 넣어(`follow_up`) 다음 작업이
채우게 한다.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from rag_engine.domain.entities import IndexVersion, IndexVersionStatus
from rag_engine.domain.ports import LockMode, Transaction


class Exclusive(StrEnum):
    """어느 지식베이스 행을 고치는 잠금으로 잡을지."""

    # 잠그기 전에 읽은 버전 가운데 만드는 중인 버전이 있는 지식베이스만(전환 검사가 그 행을 올려
    # 잠근다).
    BUILDING = "building"
    # 소속 지식베이스 모두.
    ALL = "all"
    # 하나도 없다. 전환 검사를 부르지 않는 쓰기(내용이 같은 복구, 앞 결과 지우기)다.
    NONE = "none"


@dataclass(frozen=True, slots=True)
class Targets:
    """잠근 뒤에 다시 읽은 쓸 버전. `writable`은 쓸 수 있는 잠금을 쥔 버전이고, `unreached`는 그렇지
    못한 대상 버전이 있으면 참이다."""

    writable: list[IndexVersion]
    unreached: bool


async def lock_targets(
    transaction: Transaction,
    group_id: UUID,
    exclusive: Exclusive,
    *,
    also_exclusive: Collection[UUID] = (),
    held: Collection[UUID] | None = None,
) -> Targets:
    """그 그룹이 든 지식베이스 행을 ID 순으로 잠그고, 잠근 뒤에 읽은 소속과 살아 있는 버전을 낸다.
    부르는 쪽이 문서 행을 먼저 잠근 작업 단위 안에서 부르고, 작업 행(`hold_attempt`)은 이 호출 뒤에
    잠근다. `also_exclusive`는 `exclusive`가 정한 것에 더해 고치는 잠금으로 잡을 지식베이스다.
    고치는 잠금으로 잡은 지식베이스는 살아 있는 버전 행도 잠근다(버전을 바꾸거나 물릴 수 있다).

    `held`는 부른 쪽이 조각을 고치기 전에 이미 잠근 지식베이스다(세기는 함께 읽는 잠금 이상이다).
    주면 아무것도 새로 잠그지 않고, 그 밖의 지식베이스의 버전은 `unreached`다. `Exclusive.NONE`에만
    준다."""
    catalog = transaction.catalog
    modes = (
        await _lock_group(transaction, group_id, exclusive, also_exclusive)
        if held is None
        else dict.fromkeys(held, LockMode.SHARE)
    )
    writable: list[IndexVersion] = []
    unreached = False
    for knowledge_base in await catalog.list_knowledge_bases_of_group(group_id):
        if knowledge_base.id not in modes:
            unreached = True
            continue
        for version in await catalog.list_live_index_versions(knowledge_base.id):
            if (
                version.status is IndexVersionStatus.BUILDING
                and modes[knowledge_base.id] is not LockMode.UPDATE
                and exclusive is not Exclusive.NONE
            ):
                unreached = True
                continue
            writable.append(version)
    return Targets(writable, unreached)


async def _lock_group(
    transaction: Transaction,
    group_id: UUID,
    exclusive: Exclusive,
    also_exclusive: Collection[UUID],
) -> dict[UUID, LockMode]:
    """그 그룹이 든 지식베이스 행을 잠그고 잠근 것마다 그 세기를 낸다."""
    catalog = transaction.catalog
    modes: dict[UUID, LockMode] = {}
    for knowledge_base in await catalog.list_knowledge_bases_of_group(group_id):
        modes[knowledge_base.id] = await _mode_of(
            transaction, knowledge_base.id, exclusive, also_exclusive
        )
    locked = await lock_in_order(transaction, modes)
    await catalog.lock_live_index_versions(
        [kb_id for kb_id, mode in locked.items() if mode is LockMode.UPDATE]
    )
    return locked


async def lock_in_order(
    transaction: Transaction, modes: Mapping[UUID, LockMode]
) -> dict[UUID, LockMode]:
    """지식베이스 행을 ID 순으로 하나씩 `modes`의 세기로 잠그고 잠근 것마다 그 세기를 낸다. 그사이
    삭제된 것은 빠진다."""
    locked: dict[UUID, LockMode] = {}
    for knowledge_base_id in sorted(modes):
        for row in await transaction.catalog.lock_knowledge_bases(
            [knowledge_base_id], modes[knowledge_base_id]
        ):
            locked[row.id] = modes[knowledge_base_id]
    return locked


async def _mode_of(
    transaction: Transaction,
    knowledge_base_id: UUID,
    exclusive: Exclusive,
    also_exclusive: Collection[UUID],
) -> LockMode:
    if exclusive is Exclusive.ALL or knowledge_base_id in also_exclusive:
        return LockMode.UPDATE
    if exclusive is Exclusive.NONE:
        return LockMode.SHARE
    live = await transaction.catalog.list_live_index_versions(knowledge_base_id)
    has_building = any(version.status is IndexVersionStatus.BUILDING for version in live)
    return LockMode.UPDATE if has_building else LockMode.SHARE


async def follow_up(
    transaction: Transaction, document_id: UUID, request_id: UUID, now: datetime
) -> UUID:
    """처음 읽을 때는 없던 대상 버전이 생겼을 때 그 문서의 대기 작업을 하나 넣고 그 식별자를 낸다.
    같은 문서의 대기 작업이 이미 있으면 그 작업이 맡고, 낸 값은 그 작업의 식별자다."""
    return (await transaction.jobs.enqueue(document_id, request_id, now)).id
