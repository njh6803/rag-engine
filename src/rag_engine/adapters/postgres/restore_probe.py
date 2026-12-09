"""복원 명령이 덮어쓸 데이터베이스를 읽는 어댑터(`RestoreProbe`, backup-upgrade 명세 "복원").

복원은 이 서버의 모양과 다른 데이터베이스(표가 없는 빈 새 서버, 더 새 모양)에서도 돈다. 그래서 모양
번호를 먼저 읽고, 이 서버의 번호와 같을 때만 제품의 표(`documents`)를 센다. 다른 접속의 수는 제품의
표가 아니라 PostgreSQL이 내는 접속 목록에서 읽는다.

읽을 때마다 연결을 새로 열고 닫는다(`NullPool`). 풀이 연결을 쥐고 있으면 그 연결이 "다른 접속"으로
세어져 복원이 스스로를 거절한다. 읽는 연결 하나는 `pg_backend_pid()`로 뺀다.
"""

from typing import Final

import sqlalchemy as sa
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from rag_engine.adapters.postgres.migrate import async_database_url
from rag_engine.adapters.postgres.schema_revision import read_schema_revision
from rag_engine.domain.backup_restore import DatabaseState
from rag_engine.domain.errors import DatabaseUnreachableError

# 접속 목록에서 서버가 스스로 띄운 일꾼(자동 정리 같은 것)을 뺀다. 사람이나 프로그램이 붙인 접속만
# 센다.
_OTHER_CONNECTIONS: Final = (
    "SELECT count(*) FROM pg_stat_activity"
    " WHERE datname = current_database() AND pid <> pg_backend_pid()"
    " AND backend_type = 'client backend'"
)


class PostgresRestoreProbe:
    def __init__(self, database_url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            async_database_url(database_url), hide_parameters=True, poolclass=NullPool
        )

    async def read_state(self, head_revision: str) -> DatabaseState:
        try:
            return await self._read_state(head_revision)
        except (OperationalError, InterfaceError, OSError):
            raise DatabaseUnreachableError from None
        finally:
            await self._engine.dispose()

    async def _read_state(self, head_revision: str) -> DatabaseState:
        revision = await read_schema_revision(self._engine)
        async with self._engine.connect() as connection:
            name = str(await connection.scalar(sa.text("SELECT current_database()")))
            count: int | None = None
            if revision == head_revision:
                count = await connection.scalar(
                    sa.text("SELECT count(*) FROM public.documents WHERE deleted_at IS NULL")
                )
        return DatabaseState(name, revision, count)

    async def other_connections(self) -> int:
        try:
            async with self._engine.connect() as connection:
                count = await connection.scalar(sa.text(_OTHER_CONNECTIONS))
        except (OperationalError, InterfaceError, OSError):
            raise DatabaseUnreachableError from None
        finally:
            await self._engine.dispose()
        return int(count or 0)
