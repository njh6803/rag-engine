"""임베딩 서버와 리랭커의 주소를 읽는 어댑터(diag-bundle 티켓 08, 명세 "점검과 결과 코드").

테스트 PostgreSQL에 지식베이스와 색인 버전을 넣고, 점검이 닿아 볼 주소가 어떤 차례로 어디서 나오는지
본다. 임베딩 주소는 지식베이스 이름 차례로 지식베이스에 적힌 주소 다음에 살아 있는 버전(현재 버전과
만드는 중인 버전)의 주소가 오고, 물러난 버전의 주소는 나오지 않는다. 리랭커 주소는 지식베이스에
적힌 것만 나온다.
"""

from dataclasses import replace

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import make_index_version, make_knowledge_base

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.service_addresses import PostgresServiceAddressReader
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.diag_database_read import DatabaseReadTimedOutError, read_within_limit
from rag_engine.domain.entities import IndexVersionStatus, KnowledgeBase


async def _put(engine: AsyncEngine, knowledge_base: KnowledgeBase) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.catalog.add_knowledge_base(knowledge_base)


READ_LIMIT = 0.3


def _borrowed(engine: AsyncEngine) -> int:
    """엔진 풀이 빌려 주고 돌려받지 못한 연결의 수."""
    checkedout = getattr(engine.pool, "checkedout", None)
    assert callable(checkedout)
    count = checkedout()
    assert isinstance(count, int)
    return count


def _idle(engine: AsyncEngine) -> int:
    """엔진 풀이 돌려받아 쥐고 있는 연결의 수."""
    checkedin = getattr(engine.pool, "checkedin", None)
    assert callable(checkedin)
    count = checkedin()
    assert isinstance(count, int)
    return count


async def test_지식베이스가_없으면_두_목록이_모두_비어_있다(engine: AsyncEngine) -> None:
    reader = PostgresServiceAddressReader(lambda: engine)

    assert await reader.read_embedding_addresses() == []
    assert await reader.read_reranker_addresses() == []


async def test_임베딩_주소는_이름_차례로_지식베이스의_주소_다음에_살아_있는_버전의_주소다(
    engine: AsyncEngine,
) -> None:
    second = replace(make_knowledge_base("b"), embedding_endpoint="http://b-kb:80")
    first = replace(make_knowledge_base("a"), embedding_endpoint="http://a-kb:80")
    # 이름 차례(a, b)와 넣은 차례(b, a)가 다르다.
    await _put(engine, second)
    await _put(engine, first)
    building = replace(
        make_index_version(first, IndexVersionStatus.BUILDING),
        embedding_endpoint="http://a-building:80",
    )
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.catalog.add_index_version(building)

    addresses = await PostgresServiceAddressReader(lambda: engine).read_embedding_addresses()

    assert addresses == ["http://a-kb:80", "http://a-building:80", "http://b-kb:80"]


async def test_현재_버전의_주소도_나온다(engine: AsyncEngine) -> None:
    knowledge_base = replace(make_knowledge_base("a"), embedding_endpoint="http://kb:80")
    await _put(engine, knowledge_base)
    version = replace(
        make_index_version(knowledge_base, IndexVersionStatus.BUILDING),
        embedding_endpoint="http://current:80",
    )
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.catalog.add_index_version(version)
        await transaction.catalog.switch_current_version(knowledge_base.id, version.id)

    addresses = await PostgresServiceAddressReader(lambda: engine).read_embedding_addresses()

    assert addresses == ["http://kb:80", "http://current:80"]


async def test_물러난_버전의_주소는_나오지_않는다(engine: AsyncEngine) -> None:
    knowledge_base = replace(make_knowledge_base("a"), embedding_endpoint="http://kb:80")
    await _put(engine, knowledge_base)
    retired = replace(
        make_index_version(knowledge_base, IndexVersionStatus.RETIRED),
        embedding_endpoint="http://retired:80",
    )
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.catalog.add_index_version(retired)

    addresses = await PostgresServiceAddressReader(lambda: engine).read_embedding_addresses()

    assert addresses == ["http://kb:80"]


async def test_리랭커_주소는_리랭커를_적은_지식베이스의_것만_이름_차례로_나온다(
    engine: AsyncEngine,
) -> None:
    for name, reranker in [("c", "http://c-rer:80"), ("a", "http://a-rer:80"), ("b", None)]:
        await _put(
            engine,
            replace(
                make_knowledge_base(name),
                reranker_endpoint=reranker,
                reranker_model=None if reranker is None else "BAAI/bge-reranker-v2-m3",
            ),
        )

    addresses = await PostgresServiceAddressReader(lambda: engine).read_reranker_addresses()

    assert addresses == ["http://a-rer:80", "http://c-rer:80"]


async def test_리랭커를_적은_지식베이스가_없으면_목록이_비어_있다(engine: AsyncEngine) -> None:
    await _put(engine, make_knowledge_base("a"))

    assert await PostgresServiceAddressReader(lambda: engine).read_reranker_addresses() == []


async def test_엔진은_처음_읽을_때_한_번_만들고_dispose가_그_엔진을_닫는다(
    empty_database_url: str,
) -> None:
    created: list[AsyncEngine] = []

    def factory() -> AsyncEngine:
        engine = create_engine(empty_database_url)
        created.append(engine)
        return engine

    reader = PostgresServiceAddressReader(factory)
    await reader.dispose()  # 읽은 적이 없으면 엔진을 만들지도 않고 할 일도 없다
    assert created == []

    # 표가 없는 빈 데이터베이스라 읽기가 오류로 끝나도 엔진은 한 번만 만들고 연결은 돌아온다.
    with pytest.raises(Exception, match="knowledge_bases"):
        await reader.read_embedding_addresses()
    with pytest.raises(Exception, match="knowledge_bases"):
        await reader.read_reranker_addresses()
    assert len(created) == 1
    assert _idle(created[0]) == 1

    await reader.dispose()
    idle_after = _idle(created[0])
    assert idle_after == 0, f"dispose 뒤에 풀이 쥔 연결의 수: {idle_after}"


async def test_다른_접속이_표를_잠가_읽기가_막혀도_한도로_끊으면_쥔_연결이_돌아온다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    """프로브 `database-read-cancel`은 `engine.connect()`의 `pg_sleep`을 쟀다. 이 시험은 실제
    어댑터의 길(`PostgresUnitOfWork.begin()`과 카탈로그 질의)로 같은 것을 본다."""
    await _put(engine, replace(make_knowledge_base("a"), embedding_endpoint="http://a-kb:80"))
    reader = PostgresServiceAddressReader(lambda: engine)
    borrowed_before = _borrowed(engine)

    with psycopg.connect(empty_database_url) as locker:
        locker.execute("LOCK TABLE knowledge_bases IN ACCESS EXCLUSIVE MODE")
        for _ in range(3):
            with pytest.raises(DatabaseReadTimedOutError):
                await read_within_limit(reader.read_embedding_addresses, READ_LIMIT)
            with pytest.raises(DatabaseReadTimedOutError):
                await read_within_limit(reader.read_reranker_addresses, READ_LIMIT)
        borrowed_after = _borrowed(engine)
        locker.rollback()

    assert borrowed_after == borrowed_before, f"끊은 뒤에도 빌려 간 연결의 수: {borrowed_after}"
    addresses = await read_within_limit(reader.read_embedding_addresses, 5.0)
    assert addresses == ["http://a-kb:80"]


async def test_엔진을_만들지_못하면_읽기의_오류로_올라오고_dispose는_할_일이_없다() -> None:
    def broken() -> AsyncEngine:
        raise ValueError("만들 수 없는 주소다")

    reader = PostgresServiceAddressReader(broken)

    with pytest.raises(ValueError, match="만들 수 없는 주소다"):
        await reader.read_embedding_addresses()
    with pytest.raises(ValueError, match="만들 수 없는 주소다"):
        await reader.read_reranker_addresses()
    await reader.dispose()
