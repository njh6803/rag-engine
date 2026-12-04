"""그룹 이름 목록을 읽는 어댑터(admin 09, 명세 "화면이 쓰는 조회").

원천 만들기 창이 고를 그룹 이름을 이름순으로 낸다. 만든 순서가 아니라 이름이 순서를 정한다.
"""

from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import Group
from rag_engine.domain.identifiers import new_id


async def test_그룹은_만든_순서가_아니라_이름순으로_나온다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    names = ["다-그룹", "가-그룹", "나-그룹"]
    async with unit_of_work.begin() as transaction:
        for name in names:
            await transaction.catalog.add_group(Group(new_id(), name, f"{name}의 설명"))

    async with unit_of_work.begin() as transaction:
        listed = await transaction.catalog.list_groups()

    mine = [group for group in listed if group.name in names]
    assert [group.name for group in mine] == sorted(names)
    assert [group.description for group in mine] == [f"{name}의 설명" for name in sorted(names)]
    assert [group.name for group in listed] == sorted(group.name for group in listed)
