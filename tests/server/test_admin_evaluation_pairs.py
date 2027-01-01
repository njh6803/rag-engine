"""기준 실행, 짝, 두 실행 비교의 관리 API(eval-screen 티켓 12, 명세 "관리 API").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 작업자는 띄우지 않고, 끝난 실행은 저장소
포트로 순위를 정해 넣는다. 토큰과 인증 없는 요청의 거부는 `tests/server/test_permission_table.py`가
오퍼레이션 전부를 훑어 본다. 비교와 오르내림의 규칙은 `tests/app/`의 시험이 본다.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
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
from rag_engine.domain.evaluation_runs import RunStatus
from rag_engine.domain.evaluation_scores import MissCause
from rag_engine.domain.operators import OperatorTier

ADMIN: Final = "/api/v1/admin"
SETS: Final = f"{ADMIN}/evaluation-sets"
RUNS: Final = f"{ADMIN}/evaluation-runs"
PAIRS: Final = f"{ADMIN}/evaluation-pairs"
COMPARISONS: Final = f"{ADMIN}/evaluation-comparisons"
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
MISSING: Final = UUID(int=1)
# 응답 안쪽의 값을 타입이 있는 모양으로 읽는다. 모양이 다르면 여기서 실패한다.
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


def _set(world: World) -> str:
    return str(_body(_call(world, "POST", SETS, {"name": "사내 규정 질의"}), 201)["id"])


def _knowledge_base(world: World) -> tuple[str, str]:
    response = _call(world, "GET", f"{ADMIN}/knowledge-bases")
    assert response.status_code == 200, response.text
    listed: dict[str, list[dict[str, str]]] = response.json()
    [knowledge_base] = listed["knowledge_bases"]
    return knowledge_base["id"], knowledge_base["name"]


def _run(
    world: World,
    set_id: str,
    queries: Sequence[Seeded],
    *,
    status: RunStatus = RunStatus.COMPLETED,
    rerank: bool = False,
) -> str:
    knowledge_base_id, name = _knowledge_base(world)

    async def seed() -> UUID:
        engine = create_engine(world.server.settings.database_url)
        try:
            return await insert_run(
                PostgresUnitOfWork(engine),
                UUID(set_id),
                (UUID(knowledge_base_id), name),
                queries,
                status=status,
                rerank=rerank,
                at=STARTED,
            )
        finally:
            await engine.dispose()

    return str(run_in_selector_loop(seed()))


def test_기준으로_정하면_그_실행이_기준이고_다른_실행에_오르내림이_붙는다(world: World) -> None:
    set_id = _set(world)
    baseline = _run(world, set_id, (Seeded("가", 2),))
    run_id = _run(world, set_id, (Seeded("가", 1),))

    chosen = _body(_call(world, "PUT", f"{RUNS}/{baseline}/baseline"))

    assert (chosen["is_baseline"], chosen["baseline_comparison"]) == (True, None)
    detail = _body(_call(world, "GET", f"{RUNS}/{run_id}"))
    comparison = OBJECT.validate_python(detail["baseline_comparison"])
    assert comparison["baseline_run_id"] == baseline
    assert comparison["baseline_started_at"] == "2026-12-09T08:32:00Z"
    assert comparison["common_query_count"] == 1
    assert comparison["baseline_measured_stages"] == ["vector", "keyword", "fused"]
    fused = OBJECT.validate_python(OBJECT.validate_python(comparison["stages"])["fused"])
    assert fused["mrr"] == 0.5
    assert comparison["evaluation_set_change"] is None
    listed = OBJECTS.validate_python(_body(_call(world, "GET", RUNS))["evaluation_runs"])
    assert [(item["id"], item["baseline_comparison"]) for item in listed] == [
        (run_id, comparison),
        (baseline, None),
    ]


def test_끝나지_않았거나_없는_실행을_기준으로_정하면_거절한다(world: World) -> None:
    set_id = _set(world)
    queued = _run(world, set_id, (Seeded("가", 1),), status=RunStatus.QUEUED)

    unfinished = _call(world, "PUT", f"{RUNS}/{queued}/baseline")
    missing = _call(world, "PUT", f"{RUNS}/{MISSING}/baseline")

    assert _code(unfinished) == (409, "evaluation_not_completed")
    assert _code(missing) == (404, "evaluation_run_not_found")


def test_짝의_목록과_짝_하나를_낸다(world: World) -> None:
    set_id = _set(world)
    knowledge_base_id, name = _knowledge_base(world)
    completed = _run(world, set_id, (Seeded("가", 1),))
    queued = _run(world, set_id, (Seeded("가", 1),), status=RunStatus.QUEUED)
    _body(_call(world, "PUT", f"{RUNS}/{completed}/baseline"))

    listed = _body(_call(world, "GET", PAIRS))
    pair = _body(_call(world, "GET", f"{PAIRS}/{set_id}/{knowledge_base_id}"))

    [summary] = OBJECTS.validate_python(listed["evaluation_pairs"])
    [trend] = OBJECTS.validate_python(summary["recent_runs"])
    assert {key: trend[key] for key in trend if key != "stages"} == {
        "run_id": completed,
        "status": "completed",
        "rerank": False,
        "requested_at": "2026-12-09T08:32:00Z",
        "started_at": "2026-12-09T08:32:00Z",
    }
    stages = OBJECT.validate_python(trend["stages"])
    assert sorted(stages) == ["fused", "keyword", "vector"]
    assert OBJECT.validate_python(stages["fused"])["hit_at_5"] == 1.0
    assert listed == {
        "evaluation_pairs": [
            {
                "evaluation_set_id": set_id,
                "evaluation_set_name": "사내 규정 질의",
                "query_count": 0,
                "knowledge_base_id": knowledge_base_id,
                "knowledge_base_name": name,
                "has_baseline": True,
                "latest_run": {
                    "run_id": completed,
                    "started_at": "2026-12-09T08:32:00Z",
                    "finished_at": "2026-12-09T08:33:00Z",
                    "stage": "fused",
                    "hit_at_5": 1.0,
                    "mrr": 1.0,
                    "baseline_comparison": None,
                },
                "active_run": {
                    "run_id": queued,
                    "status": "queued",
                    "progress": {"measured": 0, "total": 1},
                },
                "schedule": None,
                "recent_runs": [trend],
                "baseline_stages": trend["stages"],
            }
        ]
    }
    assert pair["recent_runs"] == [trend]
    baseline = OBJECT.validate_python(pair["baseline"])
    active = OBJECTS.validate_python(pair["active_runs"])
    assert (baseline["id"], [run["id"] for run in active]) == (completed, [queued])
    assert pair["last_duration_seconds_without_rerank"] == 60
    assert pair["last_duration_seconds_with_rerank"] is None


def test_실행이_없는_짝은_빈_응답이고_세트나_지식베이스가_없으면_404다(world: World) -> None:
    set_id = _set(world)
    knowledge_base_id, _ = _knowledge_base(world)

    empty = _body(_call(world, "GET", f"{PAIRS}/{set_id}/{knowledge_base_id}"))
    no_set = _call(world, "GET", f"{PAIRS}/{MISSING}/{knowledge_base_id}")
    no_base = _call(world, "GET", f"{PAIRS}/{set_id}/{MISSING}")

    assert empty == {
        "evaluation_set_id": set_id,
        "knowledge_base_id": knowledge_base_id,
        "baseline": None,
        "active_runs": [],
        "last_duration_seconds_without_rerank": None,
        "last_duration_seconds_with_rerank": None,
        "schedule": None,
        "recent_runs": [],
    }
    assert _code(no_set) == (404, "evaluation_set_not_found")
    assert _code(no_base) == (404, "knowledge_base_not_found")


def test_두_실행을_견주면_조건과_수와_지표와_순위_갈래를_낸다(world: World) -> None:
    set_id = _set(world)
    left = _run(world, set_id, (Seeded("가", None), Seeded("나", 1)))
    right = _run(world, set_id, (Seeded("가", 1), Seeded("나", 1)), rerank=True)

    compared = _body(_call(world, "GET", f"{COMPARISONS}?left_run_id={left}&right_run_id={right}"))

    assert (compared["stage"], compared["comparable_stages"]) == (
        "fused",
        ["vector", "keyword", "fused"],
    )
    assert compared["query_counts"] == {
        "common": 2,
        "left_only": 0,
        "right_only": 0,
        "unevaluable": 0,
    }
    assert compared["differences"] == [
        {"condition": "rerank_measured", "field": None, "left": False, "right": True}
    ]
    metrics = OBJECT.validate_python(compared["metrics"])
    sides = tuple(
        OBJECT.validate_python(metrics[side])["hit_at_1"]
        for side in ("left", "right", "difference")
    )
    assert sides == (0.5, 1.0, 0.5)
    changes = OBJECT.validate_python(compared["rank_changes"])
    assert {name: OBJECT.validate_python(group)["total"] for name, group in changes.items()} == {
        "newly_missed": 0,
        "newly_found": 1,
        "moved_down": 0,
        "moved_up": 0,
        "unchanged": 1,
    }


def test_한쪽만_잰_단계나_없는_실행은_견주지_않는다(world: World) -> None:
    set_id = _set(world)
    left = _run(world, set_id, (Seeded("가", 1),))
    right = _run(world, set_id, (Seeded("가", 1),), rerank=True)
    query = f"{COMPARISONS}?left_run_id={left}&right_run_id="

    one_side = _call(world, "GET", f"{query}{right}&stage=rerank")
    unknown = _call(world, "GET", f"{query}{right}&stage=nothing")
    missing = _call(world, "GET", f"{query}{MISSING}")

    assert _code(one_side) == (422, "validation_error")
    assert one_side.json()["errors"][0]["loc"] == ["query", "stage"]
    assert _code(unknown) == (422, "validation_error")
    assert _code(missing) == (404, "evaluation_run_not_found")


def test_끝난_실행은_떨어진_곳마다의_수와_질의마다의_단계별_순위를_낸다(world: World) -> None:
    set_id = _set(world)
    run_id = _run(
        world,
        set_id,
        (
            Seeded("찾음", 2),
            Seeded("합칠 때", None, ranks={"vector": 3}, miss_cause=MissCause.LOST_IN_FUSION),
            Seeded("후보 밖", None, miss_cause=MissCause.NOT_IN_CANDIDATES),
            Seeded("후보 밖 둘", None, miss_cause=MissCause.NOT_IN_CANDIDATES),
            Seeded("평가 불가", unevaluable=True),
        ),
    )

    detail = _body(_call(world, "GET", f"{RUNS}/{run_id}"))
    listed = OBJECTS.validate_python(
        _body(_call(world, "GET", f"{RUNS}/{run_id}/queries"))["evaluation_run_queries"]
    )

    assert detail["missed_by_cause"] == {"lost_in_fusion": 1, "not_in_candidates": 2}
    assert [item["first_ranks"] for item in listed] == [
        {"vector": 2, "keyword": 2, "fused": 2},
        {"vector": 3, "keyword": None, "fused": None},
        {"vector": None, "keyword": None, "fused": None},
        {"vector": None, "keyword": None, "fused": None},
        {},
    ]


def test_끝나지_않은_실행은_떨어진_곳의_수가_비어_있다(world: World) -> None:
    set_id = _set(world)
    queued = _run(world, set_id, (Seeded("가", 1),), status=RunStatus.QUEUED)

    detail = _body(_call(world, "GET", f"{RUNS}/{queued}"))

    assert (detail["missed_by_cause"], detail["document_only_evidence_count"]) == ({}, 0)


def test_끝난_실행은_사본에_쓰인_꼬리표를_모두_낸다(world: World) -> None:
    set_id = _set(world)
    run_id = _run(
        world,
        set_id,
        (
            Seeded("가", 1, tags=("휴가", "계약")),
            Seeded("나", 2, tags=("계약",)),
            Seeded("다", unevaluable=True, tags=("평가 불가에만",)),
        ),
    )

    detail = _body(_call(world, "GET", f"{RUNS}/{run_id}"))

    assert detail["query_tags"] == ["계약", "평가 불가에만", "휴가"]
