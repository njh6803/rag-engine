"""진단 묶음의 활동 기록 셋(검색 지연, 로그인 기록, 작업 대기열)을 읽는 `DiagActivityReader` 어댑터
(diag-bundle 명세 "사실 칸", "층과 의존성").

세 저장소의 읽기 메서드(`SearchTimingStore.latency_report`, `OperatorStore.login_events_report`,
`JobQueue.queue_report`)를 한 곳에서 부른다. 읽는 호출을 취소하면 엔진 풀이 빌려 준 연결이
돌아온다(프로브 `database-read-cancel`).

엔진은 처음 읽을 때 `engine_factory`로 만든다. 접속 주소를 읽지 못해 엔진을 만들지 못하는 설치에서도
진단 명령이 묶음을 쓸 수 있게, 그 실패가 읽기의 오류로 올라와 그 칸이 `internal_error`가 되게 하려는
것이다. 서버처럼 이미 있는 엔진을 쓰는 쪽은 그 엔진을 돌려주는 함수를 넘기고 `dispose`를 부르지
않는다.
"""

from collections.abc import Callable
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.diag_activity import JobQueueReport, LoginEventsReport, SearchLatencyReport


class PostgresDiagActivityReader:
    def __init__(self, engine_factory: Callable[[], AsyncEngine]) -> None:
        self._engine_factory = engine_factory
        self._engine: AsyncEngine | None = None

    def _engine_of(self) -> AsyncEngine:
        if self._engine is None:
            self._engine = self._engine_factory()
        return self._engine

    async def read_search_latency(self, end: datetime) -> SearchLatencyReport:
        return await PostgresSearchTimingStore(self._engine_of()).latency_report(end)

    async def read_login_events(self, since: datetime, limit: int) -> LoginEventsReport:
        async with PostgresUnitOfWork(self._engine_of()).begin() as transaction:
            return await transaction.operators.login_events_report(since, limit)

    async def read_job_queue(self, now: datetime) -> JobQueueReport:
        async with PostgresUnitOfWork(self._engine_of()).begin() as transaction:
            return await transaction.jobs.queue_report(now)

    async def dispose(self) -> None:
        """이 읽기가 연 엔진을 닫는다. 읽은 적이 없으면 할 일이 없다."""
        if self._engine is not None:
            await self._engine.dispose()
