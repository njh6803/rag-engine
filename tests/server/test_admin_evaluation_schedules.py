"""평가 일정의 관리 API(eval-screen 티켓 18, 명세 "관리 API", "일정과 알림").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 작업자는 띄우지 않는다. 회차의 규칙은
`tests/app/test_evaluation_schedule_check.py`, 토큰과 인증 없는 요청의 거부는
`tests/server/test_permission_table.py`가 본다.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import psycopg
import pytest
from pydantic import TypeAdapter
from tests.harness import RunningServer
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
from rag_engine.adapters.schedule import CronsimScheduleCalculator
from rag_engine.app.schedule_check import check_evaluation_schedules
from rag_engine.domain.operators import OperatorTier

ADMIN: Final = "/api/v1/admin"
SETS: Final = f"{ADMIN}/evaluation-sets"
SCHEDULES: Final = f"{ADMIN}/evaluation-schedules"
PREVIEW: Final = f"{SCHEDULES}/preview"
PAIRS: Final = f"{ADMIN}/evaluation-pairs"
RUNS: Final = f"{ADMIN}/evaluation-runs"
MISSING: Final = UUID(int=1)
# 2026-12-09 08:32 UTC는 수요일이고 서버 시간대(서울)로 17:32다. 매일 04:00은 그날 19:00 UTC다.
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
DAILY: Final = "0 4 * * *"
OBJECT: Final = TypeAdapter(dict[str, object])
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


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _set(world: World, name: str = "사내 규정 질의") -> str:
    return str(_body(_call(world, "POST", SETS, {"name": name}), 201)["id"])


def _default_knowledge_base(world: World) -> str:
    response = _call(world, "GET", f"{ADMIN}/knowledge-bases")
    assert response.status_code == 200, response.text
    listed: dict[str, list[dict[str, str]]] = response.json()
    [knowledge_base] = listed["knowledge_bases"]
    return knowledge_base["id"]


def _create(world: World, set_id: str, knowledge_base_id: str, **fields: object) -> httpx.Response:
    return _call(
        world,
        "POST",
        SCHEDULES,
        {
            "evaluation_set_id": set_id,
            "knowledge_base_id": knowledge_base_id,
            "schedule": DAILY,
            **fields,
        },
    )


def test_일정을_만들면_201이고_켜진_채_다음_때와_기본_폭을_낸다(world: World) -> None:
    set_id, knowledge_base_id = _set(world), _default_knowledge_base(world)

    detail = _body(_call(world, "GET", f"{ADMIN}/knowledge-bases/{knowledge_base_id}"))

    body = _body(_create(world, set_id, knowledge_base_id), 201)

    UUID(str(body.pop("id")))
    # 잴 곳을 적지 않으면 지식베이스의 리랭커 사용 설정을 따른다.
    assert body == {
        "evaluation_set_id": set_id,
        "knowledge_base_id": knowledge_base_id,
        "schedule": DAILY,
        "rerank": OBJECT.validate_python(detail["settings"])["reranker_enabled"],
        "enabled": True,
        "next_run_at": "2026-12-09T19:00:00Z",
        "drop_threshold": 0.02,
    }


def test_폭과_잴_곳을_적어_만든다(world: World) -> None:
    body = _body(
        _create(
            world,
            _set(world),
            _default_knowledge_base(world),
            rerank=True,
            drop_threshold=0.015,
        ),
        201,
    )

    assert (body["rerank"], body["drop_threshold"]) == (True, 0.015)


@pytest.mark.parametrize("threshold", [0, -0.1, 1.001, 0.0005, "0.02"])
def test_폭은_0보다_크고_1_이하이며_소수_셋째_자리까지다(world: World, threshold: object) -> None:
    refused = _create(world, _set(world), _default_knowledge_base(world), drop_threshold=threshold)

    assert _code(refused) == (422, "validation_error")
    assert refused.json()["errors"][0]["loc"] == ["body", "drop_threshold"]


def test_폭_1은_받는다(world: World) -> None:
    body = _body(_create(world, _set(world), _default_knowledge_base(world), drop_threshold=1), 201)

    assert body["drop_threshold"] == 1.0


def test_틀린_일정은_백업_예약과_같은_검증_오류다(world: World) -> None:
    refused = _create(world, _set(world), _default_knowledge_base(world), schedule="x")

    assert _code(refused) == (422, "validation_error")
    [error] = refused.json()["errors"]
    assert (error["loc"], error["type"]) == (["body", "schedule"], "invalid_schedule")


def test_같은_짝의_둘째_일정과_없는_세트와_지식베이스의_거절(world: World) -> None:
    set_id, knowledge_base_id = _set(world), _default_knowledge_base(world)
    _body(_create(world, set_id, knowledge_base_id), 201)

    assert _code(_create(world, set_id, knowledge_base_id)) == (409, "evaluation_schedule_exists")
    assert _code(_create(world, str(MISSING), knowledge_base_id)) == (
        404,
        "evaluation_set_not_found",
    )
    assert _code(_create(world, set_id, str(MISSING))) == (404, "knowledge_base_not_found")


def test_고치면_보낸_칸만_바뀌고_끄면_다음_때가_빈다(world: World) -> None:
    created = _body(_create(world, _set(world), _default_knowledge_base(world)), 201)
    path = f"{SCHEDULES}/{created['id']}"

    off = _body(_call(world, "PATCH", path, {"enabled": False}))
    changed = _body(_call(world, "PATCH", path, {"schedule": "30 2 * * *", "drop_threshold": 0.05}))
    on = _body(_call(world, "PATCH", path, {"enabled": True}))

    assert (off["enabled"], off["next_run_at"], off["schedule"]) == (False, None, DAILY)
    assert (changed["schedule"], changed["drop_threshold"], changed["next_run_at"]) == (
        "30 2 * * *",
        0.05,
        None,
    )
    assert (on["enabled"], on["next_run_at"]) == (True, "2026-12-09T17:30:00Z")


@pytest.mark.parametrize("field", ["evaluation_set_id", "knowledge_base_id", "judge"])
def test_세트와_지식베이스와_판정_칸은_고치지_못한다(world: World, field: str) -> None:
    created = _body(_create(world, _set(world), _default_knowledge_base(world)), 201)

    refused = _call(world, "PATCH", f"{SCHEDULES}/{created['id']}", {field: str(MISSING)})

    assert _code(refused) == (422, "validation_error")
    [error] = refused.json()["errors"]
    assert (error["loc"], error["type"]) == (["body", field], "extra_forbidden")


def test_판정을_걸지는_만들_때도_받지_않는다(world: World) -> None:
    refused = _create(world, _set(world), _default_knowledge_base(world), judge=True)

    assert _code(refused) == (422, "validation_error")
    [error] = refused.json()["errors"]
    assert (error["loc"], error["type"]) == (["body", "judge"], "extra_forbidden")


def test_삭제하면_204이고_없는_일정은_404다(world: World) -> None:
    created = _body(_create(world, _set(world), _default_knowledge_base(world)), 201)
    path = f"{SCHEDULES}/{created['id']}"

    assert _call(world, "DELETE", path).status_code == 204

    assert _code(_call(world, "DELETE", path)) == (404, "evaluation_schedule_not_found")
    assert _code(_call(world, "PATCH", path, {})) == (404, "evaluation_schedule_not_found")


def test_미리_보기는_지금보다_뒤의_때_셋과_시간대를_내고_저장하지_않는다(world: World) -> None:
    body = _body(_call(world, "POST", PREVIEW, {"schedule": DAILY}))

    assert body == {
        "next_runs": [
            "2026-12-09T19:00:00Z",
            "2026-12-10T19:00:00Z",
            "2026-12-11T19:00:00Z",
        ],
        "timezone": "Asia/Seoul",
    }
    refused = _call(world, "POST", PREVIEW, {"schedule": "0 0 31 2 *"})
    assert _code(refused) == (422, "validation_error")
    assert _body(_call(world, "GET", PAIRS))["evaluation_pairs"] == []


def test_짝의_목록과_짝_하나에_일정이_실리고_일정만_있는_짝도_나온다(world: World) -> None:
    set_id, knowledge_base_id = _set(world), _default_knowledge_base(world)
    created = _body(_create(world, set_id, knowledge_base_id, rerank=True), 201)

    listed = OBJECTS.validate_python(_body(_call(world, "GET", PAIRS))["evaluation_pairs"])
    detail = _body(_call(world, "GET", f"{PAIRS}/{set_id}/{knowledge_base_id}"))

    [pair] = listed
    assert (pair["evaluation_set_id"], pair["latest_run"], pair["active_run"]) == (
        set_id,
        None,
        None,
    )
    assert pair["schedule"] == created
    assert detail["schedule"] == created


def test_세트와_지식베이스의_삭제_확인_칸이_일정_수를_세고_삭제가_일정을_함께_지운다(
    world: World,
) -> None:
    created = _body(
        _call(world, "POST", f"{ADMIN}/knowledge-bases", {"name": "둘째", "groups": []}), 201
    )
    second = str(created["id"])
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE knowledge_bases SET current_index_version_id = (SELECT id FROM index_versions"
            " WHERE knowledge_base_id = %s LIMIT 1) WHERE id = %s",
            (UUID(second), UUID(second)),
        )
    first_set, other_set = _set(world, "가"), _set(world, "나")
    _body(_create(world, first_set, second, schedule="0 4 * * *"), 201)
    _body(_create(world, other_set, second, schedule="0 5 * * *"), 201)

    set_body = _body(_call(world, "GET", f"{SETS}/{first_set}"))
    base_body = _body(_call(world, "GET", f"{ADMIN}/knowledge-bases/{second}"))

    assert set_body["evaluation_schedules_to_delete"] == {"count": 1, "schedule": "0 4 * * *"}
    assert base_body["evaluation_schedules_to_delete"] == {"count": 2, "schedule": None}
    assert _call(world, "DELETE", f"{SETS}/{first_set}").status_code == 204
    assert _call(world, "DELETE", f"{ADMIN}/knowledge-bases/{second}").status_code == 204
    assert _body(_call(world, "GET", PAIRS))["evaluation_pairs"] == []
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute("SELECT count(*) FROM eval_schedules").fetchone()
    assert row == (0,)


def _check(world: World, now: datetime) -> None:
    """작업자가 하는 평가 일정의 확인을 서버의 데이터베이스에 한 번 돌린다."""

    async def run() -> None:
        engine = create_engine(world.server.settings.database_url)
        try:
            async for _ in check_evaluation_schedules(
                PostgresUnitOfWork(engine),
                CronsimScheduleCalculator(ZoneInfo("Asia/Seoul")),
                reranker_installed=True,
                now=now,
            ):
                pass
        finally:
            await engine.dispose()

    run_in_selector_loop(run())


def test_회차의_실행은_일정이_시작한_것으로_보이고_시작하지_않은_까닭을_낸다(
    world: World,
) -> None:
    set_id, knowledge_base_id = _set(world), _default_knowledge_base(world)
    _body(_create(world, set_id, knowledge_base_id, rerank=False), 201)
    # 질의가 없는 세트라 첫 회차는 실패한 실행이 된다.
    _check(world, STARTED + timedelta(days=1))

    [failed] = OBJECTS.validate_python(_body(_call(world, "GET", RUNS))["evaluation_runs"])
    assert (failed["status"], failed["failure_code"]) == ("failed", "evaluation_set_empty")
    assert failed["started_by"] == {"kind": "schedule", "name": DAILY}
    assert failed["not_started_reason"] is None
    assert failed["finished_at"] == failed["requested_at"]

    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute("UPDATE eval_runs SET status = 'queued', finished_at = NULL")
    _check(world, STARTED + timedelta(days=2))

    skipped = OBJECTS.validate_python(_body(_call(world, "GET", RUNS))["evaluation_runs"])[0]
    assert (skipped["status"], skipped["not_started_reason"]) == ("not_started", "queued")
    detail = _body(_call(world, "GET", f"{RUNS}/{skipped['id']}"))
    assert detail["not_started_reason"] == "queued"
