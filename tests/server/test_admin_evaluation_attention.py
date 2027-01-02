"""평가의 "확인 필요"의 관리 API(eval-screen 티켓 19, 명세 "관리 API", "떨어짐과 실패의 표시").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 작업자는 띄우지 않고, 회차의 실행은 저장소
포트로 넣는다. 떨어짐과 실패의 규칙은 `tests/app/test_evaluation_attention.py`, 토큰과 인증 없는
요청의 거부는 `tests/server/test_permission_table.py`가 본다.
"""

from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import httpx
import pytest
from pydantic import TypeAdapter
from tests.harness import RunningServer
from tests.support.evaluation_seed import Seeded, insert_run
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_runs import RunStatus
from rag_engine.domain.operators import OperatorTier

ADMIN: Final = "/api/v1/admin"
SETS: Final = f"{ADMIN}/evaluation-sets"
SCHEDULES: Final = f"{ADMIN}/evaluation-schedules"
ATTENTION: Final = f"{ADMIN}/evaluation-attention"
DASHBOARD: Final = f"{ADMIN}/dashboard"
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
GOOD: Final = tuple(Seeded(f"q{index}", 1) for index in range(4))
# 네 건 가운데 한 건을 놓친다.
LOW: Final = (*GOOD[:3], Seeded("q3", None))
OBJECTS: Final = TypeAdapter(list[dict[str, object]])


@pytest.fixture
def world(run_server: Callable[..., RunningServer]) -> World:
    clock = FakeClock(STARTED)
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


def _call(
    world: World, method: str, path: str, body: dict[str, object] | None = None
) -> httpx.Response:
    return httpx.request(
        method,
        world.server.base_url + path,
        headers=logged_in_cookie(world, "bob"),
        json=body,
    )


def _body(response: httpx.Response, status: int = 200) -> dict[str, object]:
    assert response.status_code == status, response.text
    body: dict[str, object] = response.json()
    return body


def _attention(world: World) -> list[dict[str, object]]:
    return OBJECTS.validate_python(_body(_call(world, "GET", ATTENTION))["evaluation_attention"])


def _dashboard_attention(world: World) -> list[dict[str, object]]:
    return OBJECTS.validate_python(_body(_call(world, "GET", DASHBOARD))["evaluation_attention"])


def _knowledge_base(world: World) -> tuple[str, str]:
    response = _call(world, "GET", f"{ADMIN}/knowledge-bases")
    assert response.status_code == 200, response.text
    listed: dict[str, list[dict[str, str]]] = response.json()
    [knowledge_base] = listed["knowledge_bases"]
    return knowledge_base["id"], knowledge_base["name"]


def _scheduled_set(world: World) -> tuple[str, str]:
    """평가 세트와 기본 지식베이스의 일정을 만들고 (세트, 일정)의 UUID를 낸다."""
    set_id = str(_body(_call(world, "POST", SETS, {"name": "사내 규정 질의"}), 201)["id"])
    body: dict[str, object] = {
        "evaluation_set_id": set_id,
        "knowledge_base_id": _knowledge_base(world)[0],
        "schedule": "0 4 * * *",
    }
    return set_id, str(_body(_call(world, "POST", SCHEDULES, body), 201)["id"])


def _seeded[T](world: World, seed: Callable[[PostgresUnitOfWork], Awaitable[T]]) -> T:
    async def run() -> T:
        engine = create_engine(world.server.settings.database_url)
        try:
            return await seed(PostgresUnitOfWork(engine))
        finally:
            await engine.dispose()

    return run_in_selector_loop(run())


def _run(
    world: World,
    set_id: str,
    queries: Sequence[Seeded],
    *,
    at: datetime,
    schedule_id: str | None = None,
    status: RunStatus = RunStatus.COMPLETED,
) -> UUID:
    knowledge_base_id, name = _knowledge_base(world)

    async def seed(unit_of_work: PostgresUnitOfWork) -> UUID:
        return await insert_run(
            unit_of_work,
            UUID(set_id),
            (UUID(knowledge_base_id), name),
            queries,
            status=status,
            at=at,
            schedule_id=None if schedule_id is None else UUID(schedule_id),
        )

    return _seeded(world, seed)


def _fail(world: World, run_id: UUID, *, at: datetime) -> None:
    async def seed(unit_of_work: PostgresUnitOfWork) -> None:
        async with unit_of_work.begin() as transaction:
            await transaction.evaluation_runs.fail(run_id, ErrorCode.EMBEDDING_UNAVAILABLE, at)

    _seeded(world, seed)


def test_일정이_없으면_두_응답이_빈_목록을_낸다(world: World) -> None:
    assert _attention(world) == []
    assert _dashboard_attention(world) == []


def test_떨어짐과_실패가_목록과_대시보드에_같은_항목으로_나온다(world: World) -> None:
    set_id, schedule_id = _scheduled_set(world)
    knowledge_base_id, knowledge_base_name = _knowledge_base(world)
    baseline = _run(world, set_id, GOOD, at=STARTED - timedelta(days=1))
    assert _call(world, "PUT", f"{ADMIN}/evaluation-runs/{baseline}/baseline").status_code == 200
    round_at = STARTED + timedelta(days=1)
    dropped = _run(world, set_id, LOW, at=round_at, schedule_id=schedule_id)
    failed_at = STARTED + timedelta(days=2)
    failed = _run(
        world, set_id, GOOD, at=failed_at, schedule_id=schedule_id, status=RunStatus.RUNNING
    )
    _fail(world, failed, at=failed_at + timedelta(seconds=30))

    listed = _attention(world)

    pair = {
        "evaluation_set_id": set_id,
        "evaluation_set_name": "사내 규정 질의",
        "knowledge_base_id": knowledge_base_id,
        "knowledge_base_name": knowledge_base_name,
    }
    assert listed == [
        {
            **pair,
            "kind": "failure",
            "run_id": str(failed),
            "requested_at": "2026-12-11T08:32:00Z",
            "started_at": "2026-12-11T08:32:00Z",
            "finished_at": "2026-12-11T08:32:30Z",
            "drop": None,
            "failure": {
                "code": "embedding_unavailable",
                "progress": {"measured": 0, "total": 4},
            },
        },
        {
            **pair,
            "kind": "drop",
            "run_id": str(dropped),
            "requested_at": "2026-12-10T08:32:00Z",
            "started_at": "2026-12-10T08:32:00Z",
            "finished_at": "2026-12-10T08:33:00Z",
            "drop": {
                "baseline_run_id": str(baseline),
                "stage": "fused",
                "hit_at_5": {"baseline": 1.0, "current": 0.75},
                "mrr": {"baseline": 1.0, "current": 0.75},
                "drop_threshold": 0.02,
            },
            "failure": None,
        },
    ]
    assert _dashboard_attention(world) == listed
