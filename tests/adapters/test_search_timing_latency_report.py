"""검색 시간의 저장소가 진단 묶음의 검색 지연을 센다(diag-bundle 티켓 10, 명세 "사실 칸", "서버
시험과 계약 시험").

테스트 PostgreSQL에 줄을 넣어 본다. 기간은 끝(`end`)을 기준으로 세고 시각은 시험이 고정한다.
백분위는 데이터베이스가 계산한다.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.domain.diag_activity import (
    HOURLY_ROWS,
    LatencyStage,
    LatencyWindow,
    StageLatency,
)
from rag_engine.domain.entities import SearchTiming

# 정시가 아닌 시각이다. 지금이 든 시간의 시작은 05:00이다.
END = datetime(2026, 12, 16, 5, 30, tzinfo=UTC)
FIRST_HOUR = datetime(2026, 12, 9, 6, 0, tzinfo=UTC)
EMPTY = StageLatency(count=0, p50_ms=None, p95_ms=None, max_ms=None)


@pytest.fixture
async def store(seeded_database_url: str) -> AsyncIterator[PostgresSearchTimingStore]:
    engine = create_engine(seeded_database_url)
    try:
        yield PostgresSearchTimingStore(engine)
    finally:
        await engine.dispose()


def _timing(
    at: datetime, total_ms: float, *, rerank_ms: float | None = None, qdrant_ms: float | None = None
) -> SearchTiming:
    return SearchTiming(
        searched_at=at,
        total_ms=total_ms,
        embedding_ms=total_ms / 10,
        sql_ms=total_ms / 5,
        rerank_ms=rerank_ms,
        qdrant_ms=qdrant_ms,
    )


async def test_검색이_없으면_기간_셋과_단계_다섯이_모두_건수_0이고_나머지는_비어_있다(
    store: PostgresSearchTimingStore,
) -> None:
    report = await store.latency_report(END)

    assert list(report.windows) == [LatencyWindow.HOUR, LatencyWindow.DAY, LatencyWindow.WEEK]
    for window in LatencyWindow:
        assert list(report.windows[window]) == list(LatencyStage), f"{window}의 단계 차례"
        assert all(stage == EMPTY for stage in report.windows[window].values()), window


async def test_가운데값과_느린_쪽_값과_가장_느린_값을_데이터베이스가_센다(
    store: PostgresSearchTimingStore,
) -> None:
    for total_ms in (100.0, 200.0, 300.0, 400.0, 500.0):
        await store.record(_timing(END - timedelta(minutes=10), total_ms))

    report = await store.latency_report(END)

    total = report.windows[LatencyWindow.HOUR][LatencyStage.TOTAL]
    assert total.count == 5, f"1시간의 전체 단계가 {total.count}건이다"
    assert total.p50_ms == pytest.approx(300.0)
    assert total.p95_ms == pytest.approx(480.0)
    assert total.max_ms == pytest.approx(500.0)
    # 임베딩과 SQL은 전체의 1/10과 1/5로 넣었다.
    embedding = report.windows[LatencyWindow.HOUR][LatencyStage.EMBEDDING]
    assert (embedding.count, embedding.p50_ms, embedding.max_ms) == (5, pytest.approx(30.0), 50.0)
    sql = report.windows[LatencyWindow.HOUR][LatencyStage.SQL]
    assert (sql.count, sql.p50_ms, sql.max_ms) == (5, pytest.approx(60.0), 100.0)


async def test_기간_셋은_끝에서_거슬러_센다(store: PostgresSearchTimingStore) -> None:
    await store.record(_timing(END - timedelta(minutes=30), 10.0))  # 1시간 안
    await store.record(_timing(END - timedelta(hours=5), 20.0))  # 24시간 안
    await store.record(_timing(END - timedelta(days=3), 30.0))  # 7일 안
    await store.record(_timing(END - timedelta(days=8), 9000.0))  # 어느 기간에도 들지 않는다
    await store.record(_timing(END + timedelta(minutes=1), 9000.0))  # 끝 뒤

    report = await store.latency_report(END)

    counts = {window: report.windows[window][LatencyStage.TOTAL].count for window in LatencyWindow}
    assert counts == {LatencyWindow.HOUR: 1, LatencyWindow.DAY: 2, LatencyWindow.WEEK: 3}


async def test_어떤_단계의_값이_빈_줄은_그_단계의_건수에_들지_않는다(
    store: PostgresSearchTimingStore,
) -> None:
    await store.record(_timing(END - timedelta(minutes=5), 100.0, rerank_ms=None))
    await store.record(_timing(END - timedelta(minutes=6), 200.0, rerank_ms=40.0))
    await store.record(_timing(END - timedelta(minutes=7), 300.0, rerank_ms=60.0))

    stages = (await store.latency_report(END)).windows[LatencyWindow.HOUR]

    assert stages[LatencyStage.TOTAL].count == 3
    rerank = stages[LatencyStage.RERANK]
    assert rerank.count == 2, f"리랭커를 쓰지 않은 줄까지 {rerank.count}건으로 센다"
    assert (rerank.p50_ms, rerank.max_ms) == (pytest.approx(50.0), 60.0)


async def test_시간_단위_추이는_늘_168줄이고_검색이_없던_시간도_건수_0으로_적는다(
    store: PostgresSearchTimingStore,
) -> None:
    await store.record(_timing(END - timedelta(minutes=10), 100.0))  # 05:20, 마지막 줄
    await store.record(_timing(END - timedelta(hours=2, minutes=5), 200.0))  # 03:25

    hourly = (await store.latency_report(END)).hourly

    assert len(hourly) == HOURLY_ROWS == 168
    assert hourly[0].hour == FIRST_HOUR
    assert hourly[-1].hour == datetime(2026, 12, 16, 5, 0, tzinfo=UTC), "마지막 줄은 지금이 든 시간"
    steps = {later.hour - earlier.hour for earlier, later in zip(hourly, hourly[1:], strict=False)}
    assert steps == {timedelta(hours=1)}
    assert {row.hour.utcoffset() for row in hourly} == {timedelta(0)}
    by_hour = {row.hour: row for row in hourly}
    assert (
        by_hour[datetime(2026, 12, 16, 5, 0, tzinfo=UTC)].count,
        by_hour[datetime(2026, 12, 16, 5, 0, tzinfo=UTC)].p95_ms,
    ) == (1, pytest.approx(100.0))
    assert by_hour[datetime(2026, 12, 16, 3, 0, tzinfo=UTC)].count == 1
    empty = by_hour[datetime(2026, 12, 16, 4, 0, tzinfo=UTC)]
    assert (empty.count, empty.p95_ms) == (0, None)
    assert sum(row.count for row in hourly) == 2


async def test_7일_전_시각부터_첫_줄의_정시_사이의_검색은_7일에만_들고_추이에는_들지_않는다(
    store: PostgresSearchTimingStore,
) -> None:
    # 7일 전의 그 시각은 12-09 05:30이고 첫 줄의 정시는 12-09 06:00이다.
    await store.record(_timing(datetime(2026, 12, 9, 5, 45, tzinfo=UTC), 111.0))
    await store.record(_timing(datetime(2026, 12, 9, 6, 10, tzinfo=UTC), 222.0))

    report = await store.latency_report(END)

    assert report.windows[LatencyWindow.WEEK][LatencyStage.TOTAL].count == 2
    assert report.hourly[0].hour == FIRST_HOUR
    assert report.hourly[0].count == 1, "첫 줄에는 06시대의 검색만 든다"
    assert sum(row.count for row in report.hourly) == 1


async def test_끝_뒤의_검색은_마지막_줄에도_들지_않는다(store: PostgresSearchTimingStore) -> None:
    await store.record(_timing(END + timedelta(minutes=5), 100.0))

    hourly = (await store.latency_report(END)).hourly

    assert hourly[-1].count == 0


async def test_Qdrant_단계의_셈에서_칸이_생기기_전의_빈_줄은_뺀다(
    store: PostgresSearchTimingStore,
) -> None:
    await store.record(_timing(END - timedelta(minutes=5), 100.0))
    await store.record(_timing(END - timedelta(minutes=6), 200.0, qdrant_ms=30.0))
    await store.record(_timing(END - timedelta(minutes=7), 300.0, qdrant_ms=50.0))

    stages = (await store.latency_report(END)).windows[LatencyWindow.HOUR]

    assert stages[LatencyStage.TOTAL].count == 3
    qdrant = stages[LatencyStage.QDRANT]
    assert qdrant.count == 2, f"빈 줄까지 {qdrant.count}건으로 센다"
    assert (qdrant.p50_ms, qdrant.max_ms) == (pytest.approx(40.0), 50.0)
