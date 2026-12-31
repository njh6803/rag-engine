"""진단 묶음의 사실 칸 가운데 데이터베이스가 쌓은 활동 기록 셋의 값(diag-bundle 명세 "사실 칸").

검색 지연(`search_latency`), 로그인 기록(`login_events`), 작업 대기열(`job_queue`)이다. 읽는 포트
(`DiagActivityReader`)가 이 값을 내고, 묶음의 글로 바꾸는 일은 응용 층이 한다. 백분위와 건수는
데이터베이스가 계산하므로 줄을 서버로 가져와 세지 않는다.

여기에는 비밀이 들어올 자리가 없다. 로그인 기록의 줄은 시각, 종류, 계정 이름 둘, 접속 주소뿐이고
운영자 계정의 비밀번호 해시와 갱신용 번호, 비밀번호 링크의 해시는 읽지도 않는다. 작업은 종류, 상태,
오류 코드의 수와 두 시각뿐이고 작업의 옵션과 문서와 원천의 ID는 읽지 않는다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

from rag_engine.domain.entities import JobKind, JobStatus
from rag_engine.domain.operators import LoginEvent, LoginEventKind

# 검색 지연의 `hourly`는 최근 7일을 1시간 단위로 나눈 168줄이다. ADR 0032가 정한 수라 늘리지 않는다.
HOURLY_ROWS: Final = 168
# 로그인 기록은 최근 30일의 줄을 싣고 줄 수에 상한을 둔다(명세 "사실 칸").
LOGIN_EVENTS_DAYS: Final = 30
LOGIN_EVENTS_ROW_LIMIT: Final = 2000


class FactName(StrEnum):
    """이 모듈이 다루는 사실 칸의 이름. 값은 묶음의 칸 이름이다."""

    SEARCH_LATENCY = "search_latency"
    LOGIN_EVENTS = "login_events"
    JOB_QUEUE = "job_queue"


class LatencyWindow(StrEnum):
    """검색 지연을 세는 기간. 값은 묶음의 `windows` 키다. 끝은 묶음의 `created_at`이다."""

    HOUR = "1h"
    DAY = "24h"
    WEEK = "7d"

    @property
    def length(self) -> timedelta:
        return _WINDOW_LENGTHS[self]


_WINDOW_LENGTHS: Final = {
    LatencyWindow.HOUR: timedelta(hours=1),
    LatencyWindow.DAY: timedelta(hours=24),
    LatencyWindow.WEEK: timedelta(days=7),
}


class LatencyStage(StrEnum):
    """검색 시간의 단계. 값은 묶음의 `windows` 아래 키다."""

    TOTAL = "total"
    EMBEDDING = "embedding"
    QDRANT = "qdrant"
    SQL = "sql"
    RERANK = "rerank"


@dataclass(frozen=True, slots=True)
class StageLatency:
    """한 기간의 한 단계. 줄이 없으면 `count`가 0이고 나머지는 `None`이다. 그 단계의 값이 비어 있는
    줄(리랭커를 쓰지 않은 검색)은 건수에 들지 않는다."""

    count: int
    p50_ms: float | None
    p95_ms: float | None
    max_ms: float | None


@dataclass(frozen=True, slots=True)
class HourLatency:
    """1시간 단위의 한 줄. `hour`는 그 시간의 시작(UTC 정시)이고 `p95_ms`는 전체 단계다. 검색이 없던
    시간은 `count`가 0이고 `p95_ms`가 `None`이다."""

    hour: datetime
    count: int
    p95_ms: float | None


@dataclass(frozen=True, slots=True)
class SearchLatencyReport:
    """검색 지연의 기간별 집계와 1시간 단위 추이. `hourly`는 늘 168줄이고 오래된 시간부터다."""

    windows: Mapping[LatencyWindow, Mapping[LatencyStage, StageLatency]]
    hourly: Sequence[HourLatency]


@dataclass(frozen=True, slots=True)
class LoginEventsReport:
    """최근 30일의 로그인 기록. `rows`는 최근 것부터이고 상한을 넘겨 빠진 줄의 수는
    `omitted_count`다. `counts_by_kind`는 30일 전체의 종류별 건수이고 빠진 줄도 센다."""

    since: datetime
    rows: Sequence[LoginEvent]
    omitted_count: int
    counts_by_kind: Mapping[LoginEventKind, int]


@dataclass(frozen=True, slots=True)
class JobCount:
    """작업 표에 남은 줄 가운데 한 종류와 상태의 짝의 수."""

    kind: JobKind
    status: JobStatus
    count: int


@dataclass(frozen=True, slots=True)
class ErrorCodeCount:
    """마지막 오류 코드가 `code`인 작업의 수."""

    code: str
    count: int


@dataclass(frozen=True, slots=True)
class JobQueueReport:
    """작업 대기열의 집계. 작업 표에 남은 줄 전체를 센다. `oldest_queued_seconds`는 대기 상태인 작업
    가운데 가장 먼저 넣은 것이 넣어진 뒤 지난 초(없으면 `None`)이고 `last_started_at`은 작업의 시작
    시각 가운데 가장 늦은 것(없으면 `None`)이다."""

    counts: Sequence[JobCount]
    error_codes: Sequence[ErrorCodeCount]
    oldest_queued_seconds: int | None
    last_started_at: datetime | None
