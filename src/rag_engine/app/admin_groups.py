"""그룹 목록(UUID, 이름, 설명)의 유스케이스(admin 명세 "화면이 쓰는 조회"). 원천 만들기 창의
그룹 칸이 쓴다. 그룹을 만들고 고치는 길은 group-kb가 짓는다."""

from rag_engine.domain.entities import Group
from rag_engine.domain.ports import UnitOfWork


async def list_groups(unit_of_work: UnitOfWork) -> list[Group]:
    """모든 그룹을 이름 순으로 낸다."""
    async with unit_of_work.begin() as transaction:
        return await transaction.catalog.list_groups()
