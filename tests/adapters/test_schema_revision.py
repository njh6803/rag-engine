"""데이터베이스의 모양 번호(마이그레이션 버전)를 읽는 어댑터(backup-upgrade 티켓 06, 명세 "관리
명령").

백업 명령은 데이터베이스의 번호가 이 서버의 마이그레이션 사슬의 끝과 같을 때만 백업을 만든다. 표가
하나도 없는 빈 데이터베이스는 번호가 없는 것이고 사슬의 끝과 다른 것이다.
"""

from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.adapters.postgres.schema_revision import read_schema_revision


async def test_올린_데이터베이스는_사슬의_끝_번호를_낸다(engine: AsyncEngine) -> None:
    assert await read_schema_revision(engine) == head_revision()


async def test_표가_없는_빈_데이터베이스는_번호가_없다(empty_database_url: str) -> None:
    empty = create_engine(empty_database_url)
    try:
        assert await read_schema_revision(empty) is None
    finally:
        await empty.dispose()
