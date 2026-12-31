"""PostgreSQL `SearchTimingStore` 어댑터(admin 티켓 13, 명세 "검색에 걸린 시간의 표").

표는 시각과 시간 넷만 든다. 한 호출이 연결 하나를 열어 커밋까지 끝낸다. 집계는 요청할 때
데이터베이스가 계산하고, 범위는 호출한 쪽이 시계에서 읽어 넘긴다.
"""

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.domain.entities import SearchTiming
from rag_engine.domain.errors import ErrorCode, TransientFailure

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


@pytest.fixture
async def store(seeded_database_url: str) -> AsyncIterator[PostgresSearchTimingStore]:
    engine = create_engine(seeded_database_url)
    try:
        yield PostgresSearchTimingStore(engine)
    finally:
        await engine.dispose()


def _timing(total_ms: float, *, at: datetime = NOW, rerank_ms: float | None = None) -> SearchTiming:
    return SearchTiming(
        searched_at=at, total_ms=total_ms, embedding_ms=1.0, sql_ms=2.0, rerank_ms=rerank_ms
    )


async def test_검색이_없으면_건수가_0이고_가운데값과_느린_쪽의_값이_비어_있다(
    store: PostgresSearchTimingStore,
) -> None:
    latency = await store.summarize(NOW - timedelta(hours=24), NOW)

    assert (latency.count, latency.p50_ms, latency.p95_ms) == (0, None, None)


async def test_쓴_줄의_가운데값과_느린_쪽의_값을_범위_안에서만_센다(
    store: PostgresSearchTimingStore,
) -> None:
    for total_ms in (100.0, 200.0, 300.0, 400.0, 500.0):
        await store.record(_timing(total_ms, at=NOW - timedelta(hours=1)))
    # 범위 앞과 뒤의 줄은 세지 않는다.
    await store.record(_timing(9000.0, at=NOW - timedelta(hours=25)))
    await store.record(_timing(9000.0, at=NOW + timedelta(minutes=1)))

    latency = await store.summarize(NOW - timedelta(hours=24), NOW)

    assert latency.count == 5, f"범위 안의 줄이 {latency.count}건으로 센다"
    assert latency.p50_ms == pytest.approx(300.0)
    assert latency.p95_ms == pytest.approx(480.0)


async def test_리랭커를_쓰지_않은_검색은_그_칸이_비고_나머지_칸은_그대로_적힌다(
    store: PostgresSearchTimingStore, seeded_database_url: str
) -> None:
    await store.record(_timing(10.0, rerank_ms=None))
    await store.record(_timing(20.0, rerank_ms=7.5))

    engine = create_engine(seeded_database_url)
    try:
        async with engine.connect() as connection:
            rows = (
                (
                    await connection.execute(
                        sa.select(tables.search_timings).order_by(tables.search_timings.c.total_ms)
                    )
                )
                .mappings()
                .all()
            )
    finally:
        await engine.dispose()

    assert [
        (row["total_ms"], row["embedding_ms"], row["sql_ms"], row["rerank_ms"]) for row in rows
    ] == [
        (10.0, 1.0, 2.0, None),
        (20.0, 1.0, 2.0, 7.5),
    ]


async def test_Qdrant에_물은_시간을_그_칸에_적고_묻지_않았으면_비운다(
    store: PostgresSearchTimingStore, seeded_database_url: str
) -> None:
    await store.record(replace(_timing(10.0), qdrant_ms=3.5))
    await store.record(_timing(20.0))

    engine = create_engine(seeded_database_url)
    try:
        async with engine.connect() as connection:
            rows = await connection.execute(
                sa.select(tables.search_timings.c.qdrant_ms).order_by(
                    tables.search_timings.c.total_ms
                )
            )
            written = [row[0] for row in rows]
    finally:
        await engine.dispose()

    first, second = written
    assert (first, second) == (3.5, None), f"Qdrant 칸이 {first}, {second}로 적혔다"


async def test_보관_기간이_지난_줄만_지우고_기준_시각의_줄은_남긴다(
    store: PostgresSearchTimingStore,
) -> None:
    cutoff = NOW - timedelta(days=30)
    await store.record(_timing(1.0, at=cutoff - timedelta(seconds=1)))
    await store.record(_timing(2.0, at=cutoff))
    await store.record(_timing(3.0, at=NOW))

    deleted = await store.delete_before(cutoff)

    assert deleted == 1, f"기준 시각의 줄까지 포함해 {deleted}건을 지웠다"
    remaining = await store.summarize(cutoff - timedelta(days=1), NOW)
    assert remaining.count == 2


async def test_연결하지_못해_지우지_못하면_일시_실패로_올린다() -> None:
    engine = create_engine("postgresql://nobody:nothing@127.0.0.1:1/none?connect_timeout=2")
    try:
        with pytest.raises(TransientFailure) as caught:
            await PostgresSearchTimingStore(engine).delete_before(NOW)
    finally:
        await engine.dispose()

    assert caught.value.code is ErrorCode.DATABASE_UNAVAILABLE
