"""빠진 정답 후보의 관리 API(eval-screen 티켓 25, 명세 "관리 API", "빠진 정답 후보").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 작업자는 띄우지 않아, 끝난 평가와 판정한
조각의 줄은 SQL로 적는다. 후보를 고르는 규칙과 추가의 거절은
`tests/app/test_evaluation_candidates.py`가 본다.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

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

from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorTier

ADMIN: Final = "/api/v1/admin"
SETS: Final = f"{ADMIN}/evaluation-sets"
RUNS: Final = f"{ADMIN}/evaluation-runs"
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)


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


OBJECTS: Final = TypeAdapter(list[dict[str, object]])


def _body(response: httpx.Response, status: int = 200) -> dict[str, object]:
    assert response.status_code == status, response.text
    body: dict[str, object] = response.json()
    return body


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _evidence_count(world: World, set_id: str) -> int:
    """세트의 첫 질의에 있는 기대 근거의 수."""
    listed = _body(_call(world, "GET", f"{SETS}/{set_id}/queries"))
    [query] = OBJECTS.validate_python(listed["evaluation_queries"])
    return len(OBJECTS.validate_python(query["evidence"]))


def _judged_run(world: World) -> tuple[str, str, str]:
    """판정이 끝난 실행에 후보 하나를 적고 (세트, 실행, 후보)의 ID를 낸다. 세트의 질의는 문서
    `a.md`를 기대하고 후보는 문서 `b.md`의 조각이다."""
    set_id = str(_body(_call(world, "POST", SETS, {"name": "사내 규정 질의"}), 201)["id"])
    query_id = new_id()
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
            " fingerprint) VALUES (%s, %s, 1, '질의', 'sentence', false, '지문')",
            (query_id, UUID(set_id)),
        )
        connection.execute(
            "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key,"
            " kind) VALUES (%s, %s, 0, 'docs', 'a.md', 'document')",
            (new_id(), query_id),
        )
    listed: dict[str, list[dict[str, str]]] = _call(world, "GET", f"{ADMIN}/knowledge-bases").json()
    [knowledge_base] = listed["knowledge_bases"]
    started = _call(
        world,
        "POST",
        RUNS,
        {"evaluation_set_id": set_id, "knowledge_base_id": knowledge_base["id"]},
    )
    run_id = str(_body(started, 202)["id"])
    hit_id = new_id()
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE eval_runs SET status = 'completed', finished_at = now(),"
            " judgment_status = 'completed', rerank = false WHERE id = %s",
            (UUID(run_id),),
        )
        [run_query_id] = connection.execute(
            "UPDATE eval_run_queries SET outcome = 'missed' WHERE run_id = %s RETURNING id",
            (UUID(run_id),),
        ).fetchall()
        connection.execute(
            "INSERT INTO eval_run_hits (id, run_query_id, document_id, source_name,"
            " document_key, document_name, section_path, content, fused_rank, fused_score,"
            " relevant) VALUES (%s, %s, %s, 'docs', 'b.md', 'b.md', ARRAY['복지'],"
            " '복지 포인트는 1월에 준다.', 2, 0.5, true)",
            (hit_id, run_query_id[0], new_id()),
        )
    return set_id, run_id, str(hit_id)


def test_후보_목록은_조각의_글과_더해질_질의의_기대_근거를_낸다(world: World) -> None:
    _, run_id, hit_id = _judged_run(world)

    body = _body(_call(world, "GET", f"{RUNS}/{run_id}/candidates"))

    [candidate] = OBJECTS.validate_python(body["evaluation_candidates"])
    assert {key: value for key, value in candidate.items() if key != "run_query_id"} == {
        "id": hit_id,
        "query": "질의",
        "style": "sentence",
        "tags": [],
        "stage": "fused",
        "rank": 2,
        "source": "docs",
        "key": "b.md",
        "document_name": "b.md",
        "section": ["복지"],
        "text": "복지 포인트는 1월에 준다.",
        "document_id": None,
        "target_evidence": [
            {
                "kind": "document",
                "source": "docs",
                "key": "a.md",
                "passage": None,
                "page": None,
                "document_id": None,
            }
        ],
        "added": None,
    }
    run = _body(_call(world, "GET", f"{RUNS}/{run_id}"))
    judgment = run["judgment"]
    assert isinstance(judgment, dict) and judgment["candidate_count"] == 1
    keyword = f"{RUNS}/{run_id}/candidates?style=keyword"
    assert _body(_call(world, "GET", keyword))["evaluation_candidates"] == []


def test_후보를_추가하는_요청의_거절은_코드와_상태로_온다(world: World) -> None:
    set_id, run_id, hit_id = _judged_run(world)
    path = f"{RUNS}/{run_id}/candidates/{hit_id}/evidence"

    missing = _call(world, "POST", path, {"kind": "document"})
    body: dict[str, object] = missing.json()
    assert _code(missing) == (422, "evidence_document_not_found")
    assert body["evidence_index"] == 0
    unreadable = _call(world, "POST", path, {"kind": "passage", "passage": "조각에 없는 글"})
    assert _code(unreadable) == (422, "validation_error")
    assert unreadable.json()["errors"][0]["loc"] == ["body", "passage"]
    wrongs: tuple[dict[str, object], ...] = (
        {"kind": "page"},
        {"kind": "document", "passage": "1월"},
        {},
    )
    for wrong in wrongs:
        assert _code(_call(world, "POST", path, wrong)) == (422, "validation_error")
    other = f"{RUNS}/{run_id}/candidates/{new_id()}/evidence"
    assert _code(_call(world, "POST", other, {"kind": "document"})) == (
        404,
        "evaluation_candidate_not_found",
    )
    nowhere = f"{RUNS}/{new_id()}/candidates/{hit_id}/evidence"
    assert _code(_call(world, "POST", nowhere, {"kind": "document"})) == (
        404,
        "evaluation_run_not_found",
    )
    assert _evidence_count(world, set_id) == 1


def test_같은_기대_근거가_있으면_성공으로_답하고_추가한_때와_사람을_적는다(world: World) -> None:
    set_id, run_id, hit_id = _judged_run(world)
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute("UPDATE eval_evidence SET document_key = 'b.md'")

    body = _body(
        _call(world, "POST", f"{RUNS}/{run_id}/candidates/{hit_id}/evidence", {"kind": "document"})
    )

    assert body["added"] == {
        "at": "2026-12-09T08:32:00Z",
        "by": {"kind": "account", "name": "bob"},
    }
    assert _evidence_count(world, set_id) == 1
