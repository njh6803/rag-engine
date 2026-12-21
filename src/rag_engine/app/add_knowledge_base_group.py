"""지식베이스에 그룹을 넣는 유스케이스(group-kb 명세 "지식베이스에 그룹을 넣고 빼기", 티켓 08).

넣는 요청은 한 작업 단위에서 네 가지를 한다. 그룹 행을 함께 읽는 잠금으로 잡아 그룹이 있는지 보고
(없으면 404 `group_not_found`), 지식베이스 행을 고치는 잠금으로 잡고(없으면 404
`knowledge_base_not_found`), 소속을 더하고, 그 지식베이스의 맞추기 작업을 넣는다. 문서마다의 색인
작업은 요청이 넣지 않고 맞추기 작업이 묶음으로 넣는다. 문서가 많은 그룹을 넣는 요청이 화면의 30초
한도에 걸리지 않게 하려는 것이다.

이미 든 그룹을 다시 넣어도 결과가 같다. 소속은 그대로이고 맞추기 작업만 다시 넣는다(대기 중인
작업이 있으면 그 작업이 맡는다). 맞추기 작업이 끝까지 돌지 못해 색인 작업이 걸리지 않은 문서를
다시 잇는 손잡이이기도 하다. 맞추기 작업은 살아 있는 버전 가운데 하나라도 색인 상태가 없는 문서에
색인 작업을 넣는다. 그래서 살아 있는 버전 모두에 상태가 있는 문서는(실패로 적힌 문서도) 이 길로
다시 돌지 않고, 재색인 중에 버전 하나에만 상태가 없는 문서는 다시 돈다.

재색인 시작과 같은 지식베이스 행 잠금(`FOR UPDATE`)을 쥐므로 같은 지식베이스에서 둘은 한 번에
하나씩 돈다. 재색인 시작은 그때의 소속으로 문서를 고르고, 그 뒤에 넣은 그룹은 맞추기 작업이
채운다. 잠금 순서는 그룹 행, 지식베이스 행, 작업 행이다.
"""

from datetime import datetime
from uuid import UUID

from rag_engine.app.default_records import lock_group_shared
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import LockMode, UnitOfWork


async def add_knowledge_base_group(
    unit_of_work: UnitOfWork,
    knowledge_base_id: UUID,
    group_id: UUID,
    *,
    request_id: UUID,
    now: datetime,
) -> None:
    """그룹을 지식베이스에 넣고 맞추기 작업을 넣는다. 그룹이 없으면 404 `group_not_found`,
    지식베이스가 없으면 404 `knowledge_base_not_found`다."""
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        await lock_group_shared(catalog, group_id)
        locked = await catalog.lock_knowledge_bases([knowledge_base_id], LockMode.UPDATE)
        if not locked:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        await catalog.add_group_to_knowledge_base(knowledge_base_id, group_id)
        await transaction.jobs.enqueue_reconcile(knowledge_base_id, request_id, now)
