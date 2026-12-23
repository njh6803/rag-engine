"""임베딩 서버와 리랭커의 주소를 읽는다(diag-bundle 명세 "점검과 결과 코드").

진단 묶음의 임베딩 서버와 리랭커 점검이 닿아 볼 주소는 지식베이스와 살아 있는 색인 버전에 적혀
있다. 검색은 색인 버전에 적힌 주소를 쓴다. 읽는 호출을 취소하면 엔진 풀이 빌려 준 연결이 돌아온다
(프로브 `database-read-cancel`).

엔진은 처음 읽을 때 `engine_factory`로 만든다. 접속 주소를 읽지 못해 엔진을 만들지 못하는
설치에서도 진단 명령이 묶음을 쓸 수 있게, 그 실패가 읽기의 오류로 올라와 점검이 `internal_error`가
되게 하려는 것이다(`PostgresSchemaRevisionReader`와 같은 이유다). 서버처럼 이미 있는 엔진을 쓰는
쪽은 그 엔진을 돌려주는 함수를 넘기고 `dispose`를 부르지 않는다.
"""

from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork


class PostgresServiceAddressReader:
    """`ServiceAddressReader` 포트의 PostgreSQL 구현."""

    def __init__(self, engine_factory: Callable[[], AsyncEngine]) -> None:
        self._engine_factory = engine_factory
        self._engine: AsyncEngine | None = None

    def _unit_of_work(self) -> PostgresUnitOfWork:
        if self._engine is None:
            self._engine = self._engine_factory()
        return PostgresUnitOfWork(self._engine)

    async def read_embedding_addresses(self) -> list[str]:
        addresses: list[str] = []
        async with self._unit_of_work().begin() as transaction:
            catalog = transaction.catalog
            # 카탈로그가 지식베이스를 이름 차례로 낸다.
            for knowledge_base in await catalog.list_knowledge_bases():
                addresses.append(knowledge_base.embedding_endpoint)
                for version in await catalog.list_live_index_versions(knowledge_base.id):
                    addresses.append(version.embedding_endpoint)
        return addresses

    async def read_reranker_addresses(self) -> list[str]:
        async with self._unit_of_work().begin() as transaction:
            knowledge_bases = await transaction.catalog.list_knowledge_bases()
        return [kb.reranker_endpoint for kb in knowledge_bases if kb.reranker_endpoint is not None]

    async def dispose(self) -> None:
        """이 읽기가 연 엔진을 닫는다. 읽은 적이 없으면 할 일이 없다."""
        if self._engine is not None:
            await self._engine.dispose()
