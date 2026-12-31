"""활동 기록 어댑터와 묶음의 세 사실 칸(diag-bundle 티켓 10, 명세 "사실 칸", "단위 시험"의
비밀 시험, "서버 시험과 계약 시험").

테스트 PostgreSQL에 붙은 진짜 어댑터로 읽는다. 운영자 계정의 비밀번호 해시와 비밀번호 링크의
해시에 표지를 심어 묶음의 글에 표지가 없는지 보고, 한도로 끊은 읽기가 연결을 쥔 채 남지 않는지
본다.
"""

import asyncio
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.diag_search_copy import ProbedSearchCopy
from tests.support.diag_source_fakes import FakeConnections, FakeSources

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.diag_activity_reader import PostgresDiagActivityReader
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import revision_chain, upgrade_to_head
from rag_engine.adapters.postgres.schema_revision import PostgresSchemaRevisionReader
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.adapters.postgres.service_addresses import PostgresServiceAddressReader
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.admin_knowledge_bases import list_knowledge_base_reports
from rag_engine.app.create_diag_bundle import CreateDiagBundleDeps, create_diag_bundle
from rag_engine.app.diag_database_read import DatabaseReadTimedOutError, read_within_limit
from rag_engine.domain.diag_activity import LOGIN_EVENTS_ROW_LIMIT, LatencyStage, LatencyWindow
from rag_engine.domain.diag_bundles import (
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagBundleVia,
    DiagBundleWritten,
)
from rag_engine.domain.diag_settings import SettingsReport
from rag_engine.domain.entities import JobKind, JobStatus, SearchTiming
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import (
    LoginEvent,
    LoginEventKind,
    OperatorAccount,
    OperatorTier,
    PasswordLink,
)
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult

NOW = datetime(2026, 12, 16, 5, 30, tzinfo=UTC)
PASSWORD_MARKER = "표지-비밀번호해시-ZXQ"
LINK_MARKER = "표지-링크해시-ZXQ"
READ_LIMIT = 0.3
ROUNDS = 3
# 잠긴 표를 한도로 끊고도 이 시간 안에 돌아오지 못하면 읽기가 끝나기를 기다린 것이다.
PROMPT = 5.0


class _Reach:
    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        raise AssertionError("이 시험은 HTTP에 닿아 보지 않는다")

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        return ReachResult(reason=None, host="postgres", port=5432)


class _Folder:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def check_writable(self) -> None: ...

    def scan(self) -> list[DiagBundleEntry]:
        raise NotImplementedError

    def write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None = None,
    ) -> DiagBundleWritten:
        name = DiagBundleName.at(created_at, via)
        self.files[name.text] = render(name.created_at)
        return DiagBundleWritten(name)

    def read(self, name: DiagBundleName) -> bytes:
        raise DiagBundleNotFoundError("없다")

    def delete(self, name: DiagBundleName) -> None:
        raise NotImplementedError

    def remove_stale_partials(self) -> tuple[str, ...]:
        return ()


async def _seed(engine: AsyncEngine) -> None:
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.operators.add_account(
            OperatorAccount(
                name="kim",
                tier=OperatorTier.ADMIN,
                password_hash=PASSWORD_MARKER,
                disabled_at=None,
                failed_attempts=2,
                locked_until=None,
                created_at=NOW,
            )
        )
        await transaction.operators.add_password_link(
            PasswordLink(
                token_hash=LINK_MARKER,
                account_name="kim",
                created_at=NOW,
                expires_at=NOW + timedelta(days=1),
                used_at=None,
                revoked_at=None,
            )
        )
        await transaction.operators.add_login_event(
            LoginEvent(
                occurred_at=NOW - timedelta(hours=1),
                kind=LoginEventKind.LOGIN_FAILED,
                target_account="kim",
                actor_account=None,
                remote_address="10.0.0.7",
            )
        )
        await transaction.jobs.enqueue_cleanup(NOW - timedelta(days=1), new_id(), NOW)


async def _record_search(engine: AsyncEngine) -> None:
    store = PostgresSearchTimingStore(engine)
    await store.record(
        SearchTiming(
            searched_at=NOW - timedelta(minutes=5),
            total_ms=120.0,
            embedding_ms=20.0,
            sql_ms=30.0,
            rerank_ms=None,
        )
    )


async def test_진짜_어댑터가_세_칸을_읽고_운영자_계정의_해시는_묶음의_글에_없다(
    engine: AsyncEngine,
) -> None:
    await _seed(engine)
    await _record_search(engine)
    folder = _Folder()
    deps = CreateDiagBundleDeps(
        reach=_Reach(),
        folder=folder,
        schema=PostgresSchemaRevisionReader(lambda: engine),
        activity=PostgresDiagActivityReader(lambda: engine),
        sources=FakeSources(),
        connectors=FakeConnections(),
        knowledge_base_reports=lambda: list_knowledge_base_reports(
            PostgresUnitOfWork(engine), compute_index_elements
        ),
        search_copy=ProbedSearchCopy(),
        migration_chain=revision_chain(),
        addresses=PostgresServiceAddressReader(lambda: engine),
        database_url="postgresql://rag:pw@postgres:5432/ragdb",
        default_embedding_url=None,
        default_reranker_url=None,
        admin_page_url=None,
        settings=SettingsReport(values=(), withheld=()),
        release=["rag-engine 0.1.0"],
        clock=lambda: NOW,
    )

    await create_diag_bundle(deps, DiagBundleVia.COMMAND)

    text = next(iter(folder.files.values())).decode("utf-8")
    assert PASSWORD_MARKER not in text
    assert LINK_MARKER not in text
    document = json.loads(text)
    for key in ("search_latency", "login_events", "job_queue"):
        assert "unavailable" not in document[key], f"{key}: {document[key]}"
    assert document["search_latency"]["windows"]["1h"]["total"]["count"] == 1
    assert document["login_events"]["rows"][0]["target_account"] == "kim"
    assert document["job_queue"]["counts"] == [{"kind": "cleanup", "status": "queued", "count": 1}]


async def test_읽기_셋이_저장소의_값을_그대로_낸다(engine: AsyncEngine) -> None:
    await _seed(engine)
    await _record_search(engine)
    reader = PostgresDiagActivityReader(lambda: engine)

    latency = await reader.read_search_latency(NOW)
    events = await reader.read_login_events(NOW - timedelta(days=30), LOGIN_EVENTS_ROW_LIMIT)
    queue = await reader.read_job_queue(NOW)

    total = latency.windows[LatencyWindow.HOUR][LatencyStage.TOTAL]
    assert (total.count, total.max_ms) == (1, 120.0)
    assert [row.target_account for row in events.rows] == ["kim"]
    assert [(count.kind, count.status, count.count) for count in queue.counts] == [
        (JobKind.CLEANUP, JobStatus.QUEUED, 1)
    ]
    assert queue.oldest_queued_seconds == 0


async def test_엔진을_처음_읽을_때_한_번_만들고_dispose가_그_엔진을_닫는다(
    empty_database_url: str,
) -> None:
    await asyncio.to_thread(upgrade_to_head, empty_database_url)
    created: list[AsyncEngine] = []

    def factory() -> AsyncEngine:
        created.append(create_engine(empty_database_url))
        return created[-1]

    reader = PostgresDiagActivityReader(factory)
    await reader.dispose()  # 읽은 적이 없으면 엔진을 만들지도 않는다
    assert created == []

    await reader.read_job_queue(NOW)
    await reader.read_login_events(NOW - timedelta(days=30), 10)
    await reader.read_search_latency(NOW)
    assert len(created) == 1

    await reader.dispose()
    checkedin = getattr(created[0].pool, "checkedin", None)
    assert callable(checkedin)
    assert checkedin() == 0


async def test_엔진을_만들지_못하면_읽기의_오류로_올라온다() -> None:
    def broken() -> AsyncEngine:
        raise ValueError("만들 수 없는 주소다")

    reader = PostgresDiagActivityReader(broken)

    with pytest.raises(ValueError):
        await reader.read_job_queue(NOW)
    await reader.dispose()


# ---------------------------------------------------------------- 한도로 끊은 읽기


def _server_connections(database_url: str) -> int:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT count(*) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
        ).fetchone()
    assert row is not None
    return int(row[0])


def _borrowed(engine: AsyncEngine) -> int:
    checkedout = getattr(engine.pool, "checkedout", None)
    assert callable(checkedout)
    count = checkedout()
    assert isinstance(count, int)
    return count


@pytest.mark.parametrize(
    "table",
    ["search_timings", "login_events", "jobs"],
    ids=["검색_지연", "로그인_기록", "작업_대기열"],
)
async def test_잠긴_표의_읽기를_한도로_끊기를_되풀이해도_쥔_연결이_늘지_않는다(
    engine: AsyncEngine, empty_database_url: str, table: str
) -> None:
    reader = PostgresDiagActivityReader(lambda: engine)
    reads = {
        "search_timings": lambda: reader.read_search_latency(NOW),
        "login_events": lambda: reader.read_login_events(NOW - timedelta(days=30), 10),
        "jobs": lambda: reader.read_job_queue(NOW),
    }
    read = reads[table]
    before_borrowed = _borrowed(engine)

    # 다른 접속이 표를 통째로 잠가 읽기가 답하지 않게 한다.
    with psycopg.connect(empty_database_url) as locker:
        locker.execute(
            sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(sql.Identifier(table))
        )
        before_connections = _server_connections(empty_database_url)
        started = time.monotonic()
        for _ in range(ROUNDS):
            with pytest.raises(DatabaseReadTimedOutError):
                await read_within_limit(read, READ_LIMIT)
        elapsed = time.monotonic() - started
        assert elapsed < PROMPT, "잠긴 표의 읽기를 기다렸다"
        assert _borrowed(engine) == before_borrowed
        settled = _server_connections(empty_database_url)
        deadline = time.monotonic() + 3.0
        while settled > before_connections and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
            settled = _server_connections(empty_database_url)
        assert settled == before_connections

    # 잠금을 풀면 같은 엔진으로 다시 읽힌다.
    assert await read_within_limit(read, 5.0) is not None
