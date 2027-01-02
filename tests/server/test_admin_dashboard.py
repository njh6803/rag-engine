"""대시보드 집계 `GET /api/v1/admin/dashboard`(admin 티켓 13, 명세 "화면이 쓰는 조회").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 검색을 MCP 클라이언트로 부르고 집계를 읽는다. 걸린
시간은 응답을 낸 뒤 따로 적으므로 집계가 맞을 때까지 잠깐 기다리며 읽는다. 임베딩 서버만 스텁이다.
"""

import time
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Final

import httpx
import psycopg
import pytest
from tests.harness import RunningServer
from tests.support.round_trip import RoundTrip, output, wire_stubs

from rag_engine.domain.entities import SearchLatency, SearchTiming
from rag_engine.server.admin_dashboard_api import DashboardResponse

DASHBOARD: Final = "/api/v1/admin/dashboard"
_WAIT_SECONDS: Final = 10.0


def _read(server: RunningServer, token: str | None = None) -> httpx.Response:
    return httpx.get(
        server.base_url + DASHBOARD,
        headers={"Authorization": f"Bearer {token or server.admin_token}"},
    )


def _read_until_count(server: RunningServer, count: int) -> DashboardResponse:
    """걸린 시간의 쓰기가 끝나 건수가 `count`가 될 때까지 기다리며 읽는다."""
    deadline = time.monotonic() + _WAIT_SECONDS
    while True:
        body = DashboardResponse.model_validate(_read(server).json())
        if body.search_latency.count == count or time.monotonic() > deadline:
            return body
        time.sleep(0.05)


def _sql(server: RunningServer, statement: str, *params: object) -> None:
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        connection.execute(statement.encode(), params)


class _UnwritableStore:
    """쓰지 못하는 저장. 집계는 빈 값이다."""

    async def record(self, timing: SearchTiming) -> None:
        raise ConnectionError("표에 쓰지 못한다")

    async def summarize(self, since: datetime, until: datetime) -> SearchLatency:
        return SearchLatency(count=0, p50_ms=None, p95_ms=None)

    async def delete_before(self, cutoff: datetime) -> int:
        return 0


async def test_검색이_없으면_건수가_0이고_가운데값과_느린_쪽의_값이_null이다(
    round_trip: RoundTrip,
) -> None:
    response = _read(round_trip.server)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "documents",
        "chunks",
        "search_latency",
        "backup",
        "failed_documents",
        "evaluation_attention",
        "search_copy",
    }
    assert body["evaluation_attention"] == []
    assert body["search_copy"] == {"status": "ok", "knowledge_bases": []}
    assert body["search_latency"] == {
        "window_hours": 24,
        "count": 0,
        "p50_ms": None,
        "p95_ms": None,
    }
    assert body["documents"] == {
        "total": 0,
        "waiting": 0,
        "ingesting": 0,
        "indexed": 0,
        "no_knowledge_base": 0,
        "skipped": 0,
        "failed": 0,
    }
    assert body["chunks"] == 0


async def test_검색을_몇_번_하면_건수가_그만큼이고_가운데값과_느린_쪽의_값이_있다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await round_trip.work()

    for _ in range(3):
        assert output(await round_trip.search("연차휴가")).results != []

    latency = _read_until_count(round_trip.server, 3).search_latency
    assert (latency.window_hours, latency.count) == (24, 3)
    assert latency.p50_ms is not None and latency.p95_ms is not None
    assert 0 < latency.p50_ms <= latency.p95_ms


async def test_최근_24시간_안의_검색만_센다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    for hours_ago in (25, 23, 1):
        _sql(
            server,
            "INSERT INTO search_timings (searched_at, total_ms, embedding_ms, sql_ms)"
            " VALUES (now() - make_interval(hours => %s), 10, 4, 3)",
            hours_ago,
        )

    count = _read(server).json()["search_latency"]["count"]

    assert count == 2, f"24시간 창에 든 검색이 {count}건이다"


@pytest.fixture
def unwritable_round_trip(run_server: Callable[..., RunningServer]) -> Iterator[RoundTrip]:
    """검색 시간 표에 쓰지 못하는 저장을 끼운 서버. 서버를 띄우는 고정물은 이벤트 루프 밖에서
    불러야 해서 시험 밖의 고정물로 둔다."""
    with wire_stubs(run_server(search_timing_store=_UnwritableStore())) as wired:
        yield wired


async def test_표에_쓰지_못해도_검색은_성공한다(unwritable_round_trip: RoundTrip) -> None:
    round_trip = unwritable_round_trip
    await round_trip.ingest("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await round_trip.work()

    found = await round_trip.search("연차휴가")

    assert found.is_error is not True
    assert output(found).results != []


async def test_문서_상태마다_하나씩_둔_문서의_일곱_칸과_조각의_수가_맞는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    for title in ("가", "나", "다", "라"):
        await round_trip.ingest(
            f"제{title}조", f"{title} 문서의 본문이다.", filename=f"{title}.docx"
        )
    # 어느 지식베이스에도 들지 않은 그룹의 문서는 파싱을 마쳐도 색인할 버전이 없다.
    await round_trip.add_group("무소속")
    await round_trip.ingest(
        "제사조",
        "사 문서의 본문이다.",
        filename="사.docx",
        fields={"group": str(round_trip.group_id("무소속"))},
    )
    await round_trip.work()
    # 색인된 넷 가운데 하나는 실패, 하나는 건너뜀, 하나는 지운다. 남은 하나가 성공이다.
    _sql(
        server,
        "UPDATE documents SET status = 'failed', error_code = 'parse_failed' WHERE key = %s",
        "가.docx",
    )
    _sql(server, "UPDATE documents SET status = 'skipped' WHERE key = %s", "나.docx")
    deleted = await round_trip.delete("다.docx")
    assert deleted.status_code == 204
    # 받은 뒤 작업자가 돌지 않은 문서(대기)와, 작업이 돌고 있는 문서(수집 중).
    await round_trip.ingest("제마조", "마 문서의 본문이다.", filename="마.docx")
    await round_trip.ingest("제바조", "바 문서의 본문이다.", filename="바.docx")
    _sql(
        server,
        "UPDATE jobs SET status = 'running', attempts = 1, worker_id = 'w',"
        " leased_until = now() + interval '1 hour', started_at = now()"
        " WHERE document_id = (SELECT id FROM documents WHERE key = %s)",
        "바.docx",
    )

    body = _read(server).json()

    assert body["documents"] == {
        "total": 6,
        "waiting": 1,
        "ingesting": 1,
        "indexed": 1,
        "no_knowledge_base": 1,
        "skipped": 1,
        "failed": 1,
    }
    # 지운 문서의 조각은 삭제 보관함으로 옮겨져 현재 버전의 조각이 아니다. 문서 하나가 조각 하나다.
    assert body["chunks"] == 3


async def test_읽기_토큰과_토큰_없는_요청은_집계를_읽지_못한다(round_trip: RoundTrip) -> None:
    reader = await round_trip.issue_reader()

    assert _read(round_trip.server, reader).status_code == 403
    assert httpx.get(round_trip.server.base_url + DASHBOARD).status_code == 401
