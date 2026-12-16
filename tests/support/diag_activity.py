"""진단 묶음 시험이 쓰는 활동 기록 포트의 가짜와 값(diag-bundle 티켓 10).

가짜는 부른 횟수와 받은 인자를 적어 두고 정해 둔 값을 낸다. 읽는 동작을 바꿔 끝나지 않는 읽기나
오류로 끝나는 읽기를 흉내 낼 수 있다.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import NoReturn

from rag_engine.domain.diag_activity import (
    ErrorCodeCount,
    HourLatency,
    JobCount,
    JobQueueReport,
    LatencyStage,
    LatencyWindow,
    LoginEventsReport,
    SearchLatencyReport,
    StageLatency,
)
from rag_engine.domain.entities import JobKind, JobStatus
from rag_engine.domain.operators import LoginEvent, LoginEventKind

type Behavior[T] = Callable[[], Awaitable[T]]

QUIET = StageLatency(count=0, p50_ms=None, p95_ms=None, max_ms=None)
BUSY = StageLatency(count=7, p50_ms=12.5, p95_ms=80.0, max_ms=95.5)
FIRST_HOUR = datetime(2026, 12, 9, 6, 0, tzinfo=UTC)


def latency_report() -> SearchLatencyReport:
    """1시간은 건수가 있고 24시간과 7일은 비어 있는 보고. 추이는 첫 줄만 건수가 있다."""
    windows = {
        window: {stage: BUSY if window is LatencyWindow.HOUR else QUIET for stage in LatencyStage}
        for window in LatencyWindow
    }
    hourly = [
        HourLatency(hour=FIRST_HOUR + timedelta(hours=index), count=0, p95_ms=None)
        for index in range(168)
    ]
    hourly[0] = HourLatency(hour=FIRST_HOUR, count=3, p95_ms=42.0)
    return SearchLatencyReport(windows=windows, hourly=hourly)


def login_report(since: datetime) -> LoginEventsReport:
    rows = [
        LoginEvent(
            occurred_at=datetime(2026, 12, 15, 23, 0, tzinfo=UTC),
            kind=LoginEventKind.LOGIN_FAILED,
            target_account="kim",
            actor_account=None,
            remote_address="10.0.0.7",
        ),
        LoginEvent(
            occurred_at=datetime(2026, 12, 15, 22, 0, tzinfo=UTC),
            kind=LoginEventKind.ACCOUNT_CREATED,
            target_account="lee",
            actor_account="root",
            remote_address=None,
        ),
    ]
    counts = {kind: 0 for kind in LoginEventKind}
    counts[LoginEventKind.LOGIN_FAILED] = 5
    counts[LoginEventKind.ACCOUNT_CREATED] = 1
    return LoginEventsReport(since=since, rows=rows, omitted_count=4, counts_by_kind=counts)


def queue_report() -> JobQueueReport:
    return JobQueueReport(
        counts=[
            JobCount(JobKind.BACKUP, JobStatus.QUEUED, 2),
            JobCount(JobKind.INDEX_DOCUMENT, JobStatus.FAILED, 1),
        ],
        error_codes=[ErrorCodeCount("parse_failed", 1)],
        oldest_queued_seconds=3600,
        last_started_at=datetime(2026, 12, 16, 4, 30, tzinfo=UTC),
    )


class FakeActivity:
    """`DiagActivityReader`의 가짜. 읽은 인자를 적어 두고 정해 둔 동작을 한다."""

    def __init__(
        self,
        *,
        search_latency: Behavior[SearchLatencyReport] | None = None,
        login_events: Behavior[LoginEventsReport] | None = None,
        job_queue: Behavior[JobQueueReport] | None = None,
    ) -> None:
        self.latency_ends: list[datetime] = []
        self.login_calls: list[tuple[datetime, int]] = []
        self.queue_nows: list[datetime] = []
        self.cancelled: list[str] = []
        self._search_latency = search_latency
        self._login_events = login_events
        self._job_queue = job_queue

    async def read_search_latency(self, end: datetime) -> SearchLatencyReport:
        self.latency_ends.append(end)
        return await self._run("search_latency", self._search_latency, latency_report())

    async def read_login_events(self, since: datetime, limit: int) -> LoginEventsReport:
        self.login_calls.append((since, limit))
        return await self._run("login_events", self._login_events, login_report(since))

    async def read_job_queue(self, now: datetime) -> JobQueueReport:
        self.queue_nows.append(now)
        return await self._run("job_queue", self._job_queue, queue_report())

    async def _run[T](self, name: str, behavior: Behavior[T] | None, default: T) -> T:
        if behavior is None:
            return default
        try:
            return await behavior()
        except asyncio.CancelledError:
            self.cancelled.append(name)
            raise

    @property
    def reads(self) -> int:
        return len(self.latency_ends) + len(self.login_calls) + len(self.queue_nows)


async def never() -> NoReturn:
    """끝나지 않는 읽기."""
    await asyncio.Event().wait()
    raise AssertionError("끝나지 않는 가짜가 끝났다")
