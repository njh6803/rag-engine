"""데이터베이스에 적힌 모양 번호(마이그레이션 판)를 읽는다(backup-upgrade 명세 "관리 명령").

백업 명령은 이 번호가 이 서버의 마이그레이션 사슬의 끝(`migrate.head_revision`)과 같을 때만 백업을
만든다. 번호는 alembic이 적는 `alembic_version` 표에 있고, 표가 없는 빈 데이터베이스는 번호가 없다.
"""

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
