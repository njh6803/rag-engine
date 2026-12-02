"""`SearchTimingStore` 어댑터(admin 명세 "검색에 걸린 시간의 표"). 다른 표와 한 트랜잭션에 들 일이
없어 작업 단위 밖에서 부른다. 한 호출이 연결 하나를 열어 커밋까지 끝낸다.

시각은 호출한 쪽이 시계에서 읽어 넘긴 값이다. 집계는 요청할 때 데이터베이스가 계산하고,
`searched_at`의 색인으로 범위만 읽는다.
"""

from datetime import datetime
from typing import Final

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.error_translation import translate
from rag_engine.domain.entities import SearchLatency, SearchTiming

_MEDIAN: Final = 0.5
_SLOW: Final = 0.95


class PostgresSearchTimingStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def record(self, timing: SearchTiming) -> None:
        async with self._engine.begin() as connection:
            await connection.execute(
                sa.insert(tables.search_timings).values(
                    searched_at=timing.searched_at,
                    total_ms=timing.total_ms,
                    embedding_ms=timing.embedding_ms,
                    sql_ms=timing.sql_ms,
                    rerank_ms=timing.rerank_ms,
                )
            )

    async def summarize(self, since: datetime, until: datetime) -> SearchLatency:
        total = tables.search_timings.c.total_ms
        statement = sa.select(
            sa.func.count(),
            sa.func.percentile_cont(_MEDIAN).within_group(total),
            sa.func.percentile_cont(_SLOW).within_group(total),
        ).where(
            tables.search_timings.c.searched_at >= since,
            tables.search_timings.c.searched_at <= until,
        )
        async with self._engine.connect() as connection:
            count, p50, p95 = (await connection.execute(statement)).one()
        return SearchLatency(count=count, p50_ms=p50, p95_ms=p95)

    async def delete_before(self, cutoff: datetime) -> int:
        """정리 작업이 부른다. 데이터베이스의 일시 오류는 일시 실패로 올려 작업이 다시 예약되게 한다
        (드라이버 예외의 메시지에는 연결 정보가 들 수 있어 그대로 올리지 않는다. 원칙 V)."""
        try:
            async with self._engine.begin() as connection:
                result = await connection.execute(
                    sa.delete(tables.search_timings).where(
                        tables.search_timings.c.searched_at < cutoff
                    )
                )
        except DBAPIError as error:
            transient = translate(error)
            if transient is None:
                raise
            raise transient from None
        return result.rowcount
