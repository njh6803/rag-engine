"""`SearchTimingStore` 어댑터(admin 명세 "검색에 걸린 시간의 표"). 다른 표와 한 트랜잭션에 들 일이
없어 작업 단위 밖에서 부른다. 한 호출이 연결 하나를 열어 커밋까지 끝낸다.

시각은 호출한 쪽이 시계에서 읽어 넘긴 값이다. 집계는 요청할 때 데이터베이스가 계산하고,
`searched_at`의 색인으로 범위만 읽는다.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Final

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.error_translation import translate
from rag_engine.domain.diag_activity import (
    HOURLY_ROWS,
    HourLatency,
    LatencyStage,
    LatencyWindow,
    SearchLatencyReport,
    StageLatency,
)
from rag_engine.domain.entities import SearchLatency, SearchTiming

_MEDIAN: Final = 0.5
_SLOW: Final = 0.95
# 가운데값과 느린 쪽 값을 한 번의 정렬로 함께 구하는 백분위 배열(`percentile_cont`의 배열 꼴).
_QUANTILES: Final = sa.literal_column(
    f"ARRAY[{_MEDIAN}, {_SLOW}]::double precision[]", sa.ARRAY(sa.Float)
)

# 진단 묶음의 단계와 그 단계를 담은 열(`rerank_ms`와 `qdrant_ms`는 비는 줄이 있다).
_STAGE_COLUMNS: Final = {
    LatencyStage.TOTAL: tables.search_timings.c.total_ms,
    LatencyStage.EMBEDDING: tables.search_timings.c.embedding_ms,
    LatencyStage.QDRANT: tables.search_timings.c.qdrant_ms,
    LatencyStage.SQL: tables.search_timings.c.sql_ms,
    LatencyStage.RERANK: tables.search_timings.c.rerank_ms,
}
# `date_trunc`의 인자는 질의 인자가 아니라 글자 그대로 쓴다. 인자로 보내면 선택 목록과 묶는 식을
# 따로 지을 때 두 식이 달라 보여 데이터베이스가 거절한다(`GroupingError`. 같은 식 객체를 쓰면
# 통과한다). 글자 그대로 쓰면 어느 쪽이든 통과한다.
_HOUR: Final = sa.literal_column("'hour'", sa.Text)
_UTC: Final = sa.literal_column("'UTC'", sa.Text)


def _hour_start(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


async def _window_cells(
    connection: AsyncConnection, end: datetime
) -> Mapping[LatencyWindow, Mapping[LatencyStage, StageLatency]]:
    """기간 셋과 단계 다섯마다 건수, 가운데값, 느린 쪽 값, 가장 느린 값을 질의 하나로 센다.
    가운데값과 느린 쪽 값은 백분위 배열 하나로 함께 구해 단계마다 정렬을 한 번만 한다(50만 줄에서
    정렬이 비용의 대부분이다). 질의가 내는 값의 차례(기간, 단계, 건수와 백분위 둘과 최댓값)와 이를
    푸는 차례가 한 함수 안에 있다. 값이 빈 줄은 `count(열)`과 백분위가 알아서 건너뛴다."""
    searched_at = tables.search_timings.c.searched_at
    columns: list[sa.ColumnElement[int] | sa.ColumnElement[float] | sa.ColumnElement[list[float]]]
    columns = []
    for window in LatencyWindow:
        in_window = searched_at >= end - window.length
        for stage in LatencyStage:
            column = _STAGE_COLUMNS[stage]
            columns.append(sa.func.count(column).filter(in_window))
            columns.append(
                sa.func.percentile_cont(_QUANTILES).within_group(column).filter(in_window)
            )
            columns.append(sa.func.max(column).filter(in_window))
    statement = sa.select(*columns).where(
        searched_at >= end - LatencyWindow.WEEK.length, searched_at <= end
    )
    cells = iter((await connection.execute(statement)).one())
    windows: dict[LatencyWindow, Mapping[LatencyStage, StageLatency]] = {}
    for window in LatencyWindow:
        stages: dict[LatencyStage, StageLatency] = {}
        for stage in LatencyStage:
            count, quantiles, longest = (next(cells) for _ in range(3))
            p50, p95 = _as_quantile_pair(quantiles)
            stages[stage] = StageLatency(
                count=_as_int(count), p50_ms=p50, p95_ms=p95, max_ms=_as_float(longest)
            )
        windows[window] = stages
    return windows


async def _hour_cells(
    connection: AsyncConnection, first_hour: datetime, end: datetime
) -> dict[datetime, tuple[object, object]]:
    """UTC 정시로 묶어 시간마다 건수와 전체 단계의 p95를 센다. 검색이 없던 시간은 낸 값에 없다."""
    searched_at = tables.search_timings.c.searched_at
    hour = sa.func.date_trunc(_HOUR, searched_at, _UTC)
    total = tables.search_timings.c.total_ms
    statement = (
        sa.select(hour, sa.func.count(), sa.func.percentile_cont(_SLOW).within_group(total))
        .where(searched_at >= first_hour, searched_at <= end)
        .group_by(hour)
    )
    return {
        row[0]: (row[1], row[2])
        for row in (await connection.execute(statement)).all()
        if isinstance(row[0], datetime)
    }


def _hourly_of(
    first_hour: datetime, found: Mapping[datetime, tuple[object, object]]
) -> list[HourLatency]:
    rows: list[HourLatency] = []
    for offset in range(HOURLY_ROWS):
        hour = first_hour + timedelta(hours=offset)
        count, p95 = found.get(hour, (0, None))
        rows.append(HourLatency(hour=hour, count=_as_int(count), p95_ms=_as_float(p95)))
    return rows


def _as_int(value: object) -> int:
    if isinstance(value, int):
        return value
    raise TypeError(f"정수가 와야 하는 자리에 {type(value).__name__}이 왔다")


def _as_quantile_pair(value: Sequence[float] | None) -> tuple[float | None, float | None]:
    """백분위 배열(가운데값, 느린 쪽 값)을 푼다. 값이 빈 줄뿐이면 데이터베이스가 `NULL`을 낸다."""
    if value is None:
        return None, None
    median, slow = value
    return median, slow


def _as_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raise TypeError(f"숫자가 와야 하는 자리에 {type(value).__name__}이 왔다")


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
                    qdrant_ms=timing.qdrant_ms,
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

    async def latency_report(self, end: datetime) -> SearchLatencyReport:
        """진단 묶음의 검색 지연. 기간 셋의 집계는 질의 하나가 필터 집계로 세고, 1시간 단위 추이는
        UTC 정시로 묶은 질의 하나가 센다. 백분위는 데이터베이스가 계산하고 줄은 가져오지 않는다."""
        first_hour = _hour_start(end) - timedelta(hours=HOURLY_ROWS - 1)
        async with self._engine.connect() as connection:
            windows = await _window_cells(connection, end)
            hours = await _hour_cells(connection, first_hour, end)
        return SearchLatencyReport(windows=windows, hourly=_hourly_of(first_hour, hours))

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
