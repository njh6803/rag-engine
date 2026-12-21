"""데이터베이스에 적힌 모양 번호(마이그레이션 버전)를 읽는다(backup-upgrade 명세 "관리 명령").

백업 명령은 이 번호가 이 서버의 마이그레이션 사슬의 끝(`migrate.head_revision`)과 같을 때만 백업을
만든다. 번호는 alembic이 적는 `alembic_version` 표에 있고, 표가 없는 빈 데이터베이스는 번호가 없다.
"""

from collections.abc import Callable

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine


async def read_schema_revision(engine: AsyncEngine) -> str | None:
    """데이터베이스의 모양 번호. 표가 없거나 번호가 적혀 있지 않으면 `None`이다. 데이터베이스에 닿지
    못하면 드라이버의 오류가 그대로 올라온다(부르는 쪽이 "닿지 못함"으로 가른다)."""
    async with engine.connect() as connection:
        table = await connection.scalar(sa.text("SELECT to_regclass('public.alembic_version')"))
        if table is None:
            return None
        revision: str | None = await connection.scalar(
            sa.text("SELECT version_num FROM public.alembic_version")
        )
        return revision


class PostgresSchemaRevisionReader:
    """`SchemaRevisionReader` 포트의 PostgreSQL 구현. 진단 묶음의 마이그레이션 점검이 쓴다. 읽는
    호출을 취소하면 엔진 풀이 빌려 준 연결이 돌아온다(프로브 `database-read-cancel`).

    엔진은 처음 읽을 때 `engine_factory`로 만든다. 접속 주소를 읽지 못해 엔진을 만들지 못하는
    설치에서도 진단 명령이 묶음을 쓸 수 있게, 그 실패가 읽기의 오류로 올라와 점검이
    `internal_error`가 되게 하려는 것이다. 서버처럼 이미 있는 엔진을 쓰는 쪽은 그 엔진을 돌려주는
    함수를 넘기고 `dispose`를 부르지 않는다."""

    def __init__(self, engine_factory: Callable[[], AsyncEngine]) -> None:
        self._engine_factory = engine_factory
        self._engine: AsyncEngine | None = None

    async def read_schema_revision(self) -> str | None:
        if self._engine is None:
            self._engine = self._engine_factory()
        return await read_schema_revision(self._engine)

    async def dispose(self) -> None:
        """이 읽기가 연 엔진을 닫는다. 읽은 적이 없으면 할 일이 없다."""
        if self._engine is not None:
            await self._engine.dispose()
