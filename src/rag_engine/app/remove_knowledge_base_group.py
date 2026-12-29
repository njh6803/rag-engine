"""지식베이스에서 그룹을 빼는 유스케이스(group-kb 명세 "지식베이스에 그룹을 넣고 빼기", 티켓 09).

빼는 요청은 한 작업 단위에서 다섯 가지를 한다. 지식베이스 행을 고치는 잠금으로 잡고(없으면 404
`knowledge_base_not_found`), 소속을 지우고, 그 지식베이스의 살아 있는 버전(현재 버전과 만드는 중인
버전)에서 그 그룹 문서의 색인 상태를 지우고, 만드는 중인 버전이 있으면 버전 전환 검사를 부르고,
맞추기 작업을 넣는다.

조각 행은 요청이 지우지 않는다. 검색은 조각을 고를 때 그 조각의 그룹이 그 지식베이스에 들어 있는지를
늘 함께 보므로, 소속이 지워진 순간부터 그 조각은 검색에 나오지 않는다. 조각이 차지한 자리는 맞추기
작업이 뒤에서 묶음으로 비운다. 조각을 지우는 시간은 조각 수보다 가파르게 늘어(조각 5만 개에 19초
남짓) 화면의 30초 한도를 넘을 수 있기 때문이다. 지식베이스 화면은 그 그룹을 든 그룹 목록에서 바로
빼고, 지식베이스의 조각 수는 색인 상태에서 세므로 요청이 끝난 직후부터 줄어 있다.

들지 않은 그룹을 빼도 아무 일도 없이 끝난다(204). 뺀 그룹을 다시 넣는 것은 언제든 받는다. 자리를
비우기 전에 다시 넣으면 남은 조각이 검색에 다시 나오고, 맞추기 작업이 넣은 색인 작업이 문서마다
그 조각을 새로 갈아 끼운다.

그룹을 빼는 사이에 그 그룹 문서의 색인 작업이 돌아도 뺀 지식베이스에 조각이나 색인 상태가 다시
생기지 않는 것은 이 요청이 지식베이스 행을 고치는 잠금으로 잡기 때문이다. 문서 단위의 쓰기는 문서
행을 잠근 뒤 그 문서의 그룹이 든 지식베이스 행을 잠그고 잠근 뒤에 소속을 다시
읽으므로(`lock_targets`) 이 요청보다 온전히 앞서거나 온전히 뒤선다.
"""

from datetime import datetime
from uuid import UUID

from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import IndexVersionStatus
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import LockMode, UnitOfWork


async def remove_knowledge_base_group(
    unit_of_work: UnitOfWork,
    knowledge_base_id: UUID,
    group_id: UUID,
    *,
    request_id: UUID,
    now: datetime,
) -> None:
    """그룹을 지식베이스에서 빼고 맞추기 작업을 넣는다. 지식베이스가 없으면 404
    `knowledge_base_not_found`다. 들지 않은 그룹이면 아무것도 바꾸지 않는다."""
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        locked = await catalog.lock_knowledge_bases([knowledge_base_id], LockMode.UPDATE)
        if not locked:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        await catalog.lock_live_index_versions([knowledge_base_id])
        members = await catalog.list_groups_of_knowledge_base(knowledge_base_id)
        if group_id not in {group.id for group in members}:
            return
        await catalog.remove_group_from_knowledge_base(knowledge_base_id, group_id)
        for version in await catalog.list_live_index_versions(knowledge_base_id):
            await transaction.index.delete_states_of_group(version.id, group_id)
            if version.status is IndexVersionStatus.BUILDING:
                await check_version_switch(transaction, version)
        await transaction.jobs.enqueue_reconcile(knowledge_base_id, request_id, now)
