"""문서 목록의 글 거르기와 전체 수(admin 티켓 08).

`DocumentQuery.text`는 제목이나 키의 일부와 맞는 문서를 고르고 대소문자를 가르지 않는다. 와일드카드
글자(`%`, `_`)는 글자 그대로 찾는다. `count_documents`는 `limit`과 `after`를 보지 않고 같은 조건에
맞는 문서의 전체 수를 센다.
"""

from dataclasses import replace

from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import make_document, seed_source_and_group

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import DocumentQuery, DocumentStatus, OverallStatus


def _query(**overrides: object) -> DocumentQuery:
    return replace(
        DocumentQuery(state=None, group_id=None, key=None, limit=50, after=None), **overrides
    )


async def _seed(engine: AsyncEngine) -> PostgresUnitOfWork:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    documents = [
        make_document(source, group, "휴가/규정.pdf", title="연차 휴가 규정"),
        make_document(source, group, "출장/Report.pdf", title="출장비 정산"),
        make_document(source, group, "비율/100%.pdf", title="할인율"),
        make_document(source, group, "비율/1000.pdf", title="천 단위"),
        make_document(
            source, group, "끝난/완료.pdf", title="완료본", status=DocumentStatus.SKIPPED
        ),
    ]
    async with unit_of_work.begin() as transaction:
        for document in documents:
            await transaction.documents.add(document)
    return unit_of_work


async def _keys(unit_of_work: PostgresUnitOfWork, **overrides: object) -> list[str]:
    async with unit_of_work.begin() as transaction:
        found = await transaction.documents.list_documents(_query(**overrides))
    return sorted(document.key for document in found)


async def test_글은_제목이나_키의_일부와_맞는_문서를_고른다(engine: AsyncEngine) -> None:
    unit_of_work = await _seed(engine)

    assert await _keys(unit_of_work, text="연차") == ["휴가/규정.pdf"]
    assert await _keys(unit_of_work, text="출장/") == ["출장/Report.pdf"]
    assert await _keys(unit_of_work, text="없는 글") == []


async def test_글은_대소문자를_가르지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = await _seed(engine)

    assert await _keys(unit_of_work, text="REPORT") == ["출장/Report.pdf"]
    assert await _keys(unit_of_work, text="report.PDF") == ["출장/Report.pdf"]


async def test_와일드카드_글자는_글자_그대로_찾는다(engine: AsyncEngine) -> None:
    unit_of_work = await _seed(engine)

    assert await _keys(unit_of_work, text="100%") == ["비율/100%.pdf"]
    assert await _keys(unit_of_work, text="%") == ["비율/100%.pdf"]
    assert await _keys(unit_of_work, text="_") == []


async def test_글과_화면_상태는_둘_다_맞는_문서를_고른다(engine: AsyncEngine) -> None:
    unit_of_work = await _seed(engine)

    skipped = (OverallStatus.SKIPPED,)

    assert await _keys(unit_of_work, text="완료", overall_statuses=skipped) == ["끝난/완료.pdf"]
    assert await _keys(unit_of_work, text="연차", overall_statuses=skipped) == []


async def test_전체_수는_한도와_커서를_보지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = await _seed(engine)

    async with unit_of_work.begin() as transaction:
        everything = await transaction.documents.count_documents(_query(limit=1))
        first = await transaction.documents.list_documents(_query(limit=1))
        after = await transaction.documents.count_documents(_query(limit=1, after=first[0].id))
        sliced = await transaction.documents.count_documents(_query(limit=1, text="비율/"))

    assert (everything, after, sliced) == (5, 5, 2)
