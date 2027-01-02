"""LLM 관련성 판정의 관리 API(eval-screen 티켓 23, 명세 "관리 API", "평가 실행", "일정과 알림").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 작업자는 띄우지 않아 건 판정은 대기에
남고, 작업자가 도는 것은 `tests/app/test_judge_evaluation.py`가 본다. 끝난 평가는 SQL로 끝남으로
적는다. 판정기의 끝점은 가짜이고 서버가 그것을 부르지 않는 것을 본다.
"""

from collections.abc import Callable, Generator
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import httpx
import psycopg
import pytest
from pydantic import TypeAdapter
from tests.harness import RunningServer
from tests.support.claude_server import serve_claude_stub
from tests.support.claude_stub import JUDGE_API_KEY, JUDGE_MODEL, ClaudeStub
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorTier

ADMIN: Final = "/api/v1/admin"
SETS: Final = f"{ADMIN}/evaluation-sets"
RUNS: Final = f"{ADMIN}/evaluation-runs"
SCHEDULES: Final = f"{ADMIN}/evaluation-schedules"
OPTIONS: Final = f"{ADMIN}/evaluation-options"
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
DAILY: Final = "0 4 * * *"
OBJECTS: Final = TypeAdapter(list[dict[str, object]])


@pytest.fixture
def stub() -> Generator[tuple[ClaudeStub, str]]:
    claude = ClaudeStub()
    with serve_claude_stub(claude) as url:
        yield claude, url


def _world(run_server: Callable[..., RunningServer], **overrides: object) -> World:
    clock = FakeClock(STARTED)
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, **overrides)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


@pytest.fixture
def world(run_server: Callable[..., RunningServer], stub: tuple[ClaudeStub, str]) -> World:
    return _world(
        run_server, judge_url=stub[1], judge_model=JUDGE_MODEL, judge_api_key=JUDGE_API_KEY
    )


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


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _set(world: World, name: str = "사내 규정 질의") -> str:
    created = _body(_call(world, "POST", SETS, {"name": name}), 201)
    set_id = str(created["id"])
    with psycopg.connect(world.server.settings.database_url) as connection:
        query_id = new_id()
        connection.execute(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
            " fingerprint) VALUES (%s, %s, 0, '질의', 'sentence', false, '지문')",
            (query_id, UUID(set_id)),
        )
        connection.execute(
            "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key,"
            " kind) VALUES (%s, %s, 0, 'docs', 'a.md', 'document')",
            (new_id(), query_id),
        )
    return set_id


def _knowledge_base(world: World) -> str:
    listed: dict[str, list[dict[str, str]]] = _call(world, "GET", f"{ADMIN}/knowledge-bases").json()
    [knowledge_base] = listed["knowledge_bases"]
    return knowledge_base["id"]


def _export(world: World, knowledge_base_id: str, *, allowed: bool) -> None:
    _body(
        _call(
            world,
            "PATCH",
            f"{ADMIN}/knowledge-bases/{knowledge_base_id}",
            {"llm_export_allowed": allowed},
        )
    )


def _start(world: World, set_id: str, knowledge_base_id: str, **fields: object) -> httpx.Response:
    return _call(
        world,
        "POST",
        RUNS,
        {"evaluation_set_id": set_id, "knowledge_base_id": knowledge_base_id, **fields},
    )


def _complete(world: World, run_id: str) -> None:
    """대기 중인 실행을 작업자 없이 끝남으로 적고 그 평가 작업을 닫는다."""
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE eval_runs SET status = 'completed', finished_at = now() WHERE id = %s",
            (UUID(run_id),),
        )
        connection.execute("UPDATE jobs SET status = 'succeeded' WHERE kind = 'run_evaluation'")


def _judge(world: World, run_id: str) -> httpx.Response:
    return _call(world, "POST", f"{RUNS}/{run_id}/judgment")


def _cancel(world: World, run_id: str) -> httpx.Response:
    return _call(world, "POST", f"{RUNS}/{run_id}/judgment/cancel")


def test_끝난_평가에_판정을_걸면_202이고_취소하면_판정_취소됨이다(
    world: World, stub: tuple[ClaudeStub, str]
) -> None:
    set_id = _set(world)
    knowledge_base_id = _knowledge_base(world)
    _export(world, knowledge_base_id, allowed=True)
    run = _body(_start(world, set_id, knowledge_base_id), 202)
    run_id = str(run["id"])
    assert run["judge"] is False
    assert _code(_judge(world, run_id)) == (409, "evaluation_not_completed")
    _complete(world, run_id)

    queued = _body(_judge(world, run_id), 202)

    assert queued["judgment"] == {
        "status": "queued",
        "progress": {"measured": 0, "total": 0},
        "reason": None,
        "failure_category": None,
        "model": JUDGE_MODEL,
        "finished_at": None,
        "relevant_rate": None,
        "agreement_rate": None,
        "candidate_count": None,
    }
    assert _code(_judge(world, run_id)) == (409, "judgment_in_progress")
    assert _code(_call(world, "DELETE", f"{RUNS}/{run_id}")) == (409, "evaluation_in_progress")
    options = _body(_call(world, "GET", OPTIONS))
    assert (options["waiting_evaluations"], options["running_evaluations"]) == (1, 0)
    detail = _body(_call(world, "GET", f"{ADMIN}/knowledge-bases/{knowledge_base_id}"))
    blockers = OBJECTS.validate_python(detail["evaluation_blockers"])
    assert [(item["run_id"], item["kind"]) for item in blockers] == [(run_id, "judgment")]

    cancelled = _body(_cancel(world, run_id))

    judgment = cancelled["judgment"]
    assert isinstance(judgment, dict)
    assert (judgment["status"], judgment["finished_at"]) == (
        "cancelled",
        "2026-12-09T08:32:00Z",
    )
    assert _code(_cancel(world, run_id)) == (409, "judgment_not_running")
    assert stub[0].count() == 0


def test_없는_실행의_판정과_취소는_404다(world: World) -> None:
    assert _code(_judge(world, str(new_id()))) == (404, "evaluation_run_not_found")
    assert _code(_cancel(world, str(new_id()))) == (404, "evaluation_run_not_found")


def test_허용하지_않은_지식베이스는_걸기도_시작도_거절하고_실행이_생기지_않는다(
    world: World, stub: tuple[ClaudeStub, str]
) -> None:
    set_id = _set(world)
    knowledge_base_id = _knowledge_base(world)
    run_id = str(_body(_start(world, set_id, knowledge_base_id), 202)["id"])
    _complete(world, run_id)

    assert _code(_judge(world, run_id)) == (409, "llm_export_not_allowed")
    assert _code(_start(world, set_id, knowledge_base_id, judge=True)) == (
        409,
        "llm_export_not_allowed",
    )

    listed = OBJECTS.validate_python(_body(_call(world, "GET", RUNS))["evaluation_runs"])
    assert len(listed) == 1
    assert stub[0].count() == 0


def test_판정기가_없는_설치는_걸기와_시작을_거절한다(
    run_server: Callable[..., RunningServer],
) -> None:
    world = _world(run_server)
    set_id = _set(world)
    knowledge_base_id = _knowledge_base(world)
    _export(world, knowledge_base_id, allowed=True)
    run_id = str(_body(_start(world, set_id, knowledge_base_id), 202)["id"])
    _complete(world, run_id)

    assert _code(_judge(world, run_id)) == (409, "judge_not_configured")
    assert _code(_start(world, set_id, knowledge_base_id, judge=True)) == (
        409,
        "judge_not_configured",
    )
    created = _call(
        world,
        "POST",
        SCHEDULES,
        {
            "evaluation_set_id": set_id,
            "knowledge_base_id": knowledge_base_id,
            "schedule": DAILY,
            "judge": True,
        },
    )
    assert _code(created) == (409, "judge_not_configured")


def test_판정까지_걸어_시작하면_실행에_적힌다(world: World) -> None:
    set_id = _set(world)
    knowledge_base_id = _knowledge_base(world)
    _export(world, knowledge_base_id, allowed=True)

    run = _body(_start(world, set_id, knowledge_base_id, judge=True), 202)

    assert run["judge"] is True
    judgment = run["judgment"]
    assert isinstance(judgment, dict) and judgment["status"] == "none"


def test_판정을_켜는_저장만_거절하고_켜_둔_일정의_때는_고친다(world: World) -> None:
    set_id = _set(world)
    knowledge_base_id = _knowledge_base(world)
    body: dict[str, object] = {
        "evaluation_set_id": set_id,
        "knowledge_base_id": knowledge_base_id,
        "schedule": DAILY,
    }
    assert _code(_call(world, "POST", SCHEDULES, {**body, "judge": True})) == (
        409,
        "llm_export_not_allowed",
    )
    plain = _body(_call(world, "POST", SCHEDULES, body), 201)
    path = f"{SCHEDULES}/{plain['id']}"
    assert plain["judge"] is False
    assert _code(_call(world, "PATCH", path, {"judge": True})) == (409, "llm_export_not_allowed")
    _export(world, knowledge_base_id, allowed=True)
    assert _body(_call(world, "PATCH", path, {"judge": True}))["judge"] is True
    _export(world, knowledge_base_id, allowed=False)

    changed = _body(_call(world, "PATCH", path, {"schedule": "30 4 * * *", "drop_threshold": 0.05}))

    assert (changed["judge"], changed["schedule"]) == (True, "30 4 * * *")
    assert _body(_call(world, "PATCH", path, {"judge": True}))["judge"] is True
    assert _body(_call(world, "PATCH", path, {"judge": False}))["judge"] is False
