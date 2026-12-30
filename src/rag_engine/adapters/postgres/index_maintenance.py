"""`IndexMaintenance` 어댑터. 물러난 버전의 정리를 작업 단위 밖에서 한다(명세 "데이터 모델과
스키마", "수집 파이프라인과 작업"의 버전 전환 항목, group-kb 명세 "맞추기 작업").

주인 없는 버전(삭제한 지식베이스의 버전)은 조각과 삭제 보관함의 조각을 묶음으로 비운 뒤 버전 행까지
지운다. 행을 지우는 작업 단위는 그 행을 고치는 잠금(`FOR UPDATE`)으로 잡고 조각이 남았는지 다시
본다. 문서 삭제가 조각을 보관함으로 옮기기 전에 그 행을 `FOR SHARE`로 잡으므로(`vector_index`의
`archive_chunks`), 여기서는 그 삭제가 끝난 뒤의 보관 조각이 보인다.

물러난 버전의 검색 사본은 컬렉션, 조각, 상태 줄(`search_copies`)의 차례로 지운다. 컬렉션을
지우는 것은 유스케이스가 하고 여기서는 그 줄을 읽고 지운다.

색인은 자동 커밋 연결에서 `DROP INDEX CONCURRENTLY IF EXISTS`로 지운다. 이 문장은 트랜잭션 안에서
부를 수 없고(`25001`), 일반 `DROP INDEX`와 달리 줄을 서도 그 뒤에 온 `SELECT`를 막지 않는다. 조각은
묶음마다 별도 트랜잭션에서 지운다. 묶음은 `FOR UPDATE SKIP LOCKED`로 고르므로 정리를 겹쳐 돌려도
서로 기다리지 않는다. 지울 색인의 이름은 UUID에서 지은 것이고 묶음 크기는 바인딩하므로 SQL 문자열에
바깥 글이 끼지 않는다.
"""

from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.catalog import index_version_of
from rag_engine.adapters.postgres.error_translation import translated
from rag_engine.adapters.postgres.vector_index import version_index_name
from rag_engine.domain.entities import IndexVersion, IndexVersionStatus


class PostgresIndexMaintenance:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def list_versions_to_clean(
        self, knowledge_base_id: UUID | None = None
    ) -> list[IndexVersion]:
        versions = tables.index_versions
        retired = sa.select(versions).where(versions.c.status == IndexVersionStatus.RETIRED.value)
        if knowledge_base_id is not None:
            retired = retired.where(versions.c.knowledge_base_id == knowledge_base_id)
        found: list[IndexVersion] = []
        async with translated(), self._engine.connect() as connection:
            for row in (await connection.execute(retired.order_by(versions.c.id))).mappings():
                version = index_version_of(row)
                # 주인 없는 버전은 남은 것이 없어도 행을 지워야 하므로 늘 낸다.
                ownerless = version.knowledge_base_id is None
                if ownerless or await self._has_leftover(connection, version):
                    found.append(version)
        return found

    async def get_version_copy(self, index_version_id: UUID) -> UUID | None:
        copies = tables.search_copies
        statement = sa.select(copies.c.copy_id).where(copies.c.index_version_id == index_version_id)
        async with translated(), self._engine.connect() as connection:
            return await connection.scalar(statement)

    async def delete_version_copy(self, index_version_id: UUID) -> None:
        copies = tables.search_copies
        async with translated(), self._engine.begin() as connection:
            await connection.execute(
                sa.delete(copies).where(copies.c.index_version_id == index_version_id)
            )

    async def drop_version_index(self, index_version_id: UUID) -> None:
        async with translated(), self._engine.connect() as connection:
            autocommit = await connection.execution_options(isolation_level="AUTOCOMMIT")
            name = version_index_name(index_version_id)
            await autocommit.execute(sa.text(f'DROP INDEX CONCURRENTLY IF EXISTS "{name}"'))

    async def delete_version_chunks(self, index_version_id: UUID, limit: int) -> int:
        chunks = tables.chunks
        batch = (
            sa.select(chunks.c.id)
            .where(chunks.c.index_version_id == index_version_id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        async with translated(), self._engine.begin() as connection:
            result = await connection.execute(sa.delete(chunks).where(chunks.c.id.in_(batch)))
            return result.rowcount

    async def delete_version_archived_chunks(self, index_version_id: UUID, limit: int) -> int:
        archived = tables.archived_chunks
        batch = (
            sa.select(archived.c.id)
            .where(archived.c.index_version_id == index_version_id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        async with translated(), self._engine.begin() as connection:
            result = await connection.execute(sa.delete(archived).where(archived.c.id.in_(batch)))
            return result.rowcount

    async def delete_ownerless_version(self, index_version_id: UUID) -> None:
        versions = tables.index_versions
        row = (
            sa.select(versions.c.id)
            .where(versions.c.id == index_version_id, versions.c.knowledge_base_id.is_(None))
            .with_for_update()
        )
        async with translated(), self._engine.begin() as connection:
            if await connection.scalar(row) is None:
                return
            for table in (tables.chunks, tables.archived_chunks):
                left = sa.select(table.c.id).where(table.c.index_version_id == index_version_id)
                if await connection.scalar(sa.select(left.exists())):
                    return
            states = tables.document_index_states
            await connection.execute(
                sa.delete(states).where(states.c.index_version_id == index_version_id)
            )
            await connection.execute(sa.delete(versions).where(versions.c.id == index_version_id))

    @staticmethod
    async def _has_leftover(connection: AsyncConnection, version: IndexVersion) -> bool:
        for table in (tables.chunks, tables.search_copies):
            left = sa.select(table.c.index_version_id).where(table.c.index_version_id == version.id)
            if await connection.scalar(sa.select(left.exists())):
                return True
        return bool(
            await connection.scalar(
                sa.select(sa.func.to_regclass(version_index_name(version.id)).is_not(None))
            )
        )
