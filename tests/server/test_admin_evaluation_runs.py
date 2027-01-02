"""평가 실행의 관리 API와 삭제 확인 창의 칸(eval-screen 티켓 09, 명세 "관리 API", "일이 겹칠 때").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 작업자는 띄우지 않아 시작한 평가는 대기에
남고, 작업자가 도는 것은 `tests/app/test_run_evaluation.py`가 본다. 질의는 SQL로 직접 넣는다. 토큰과
인증 없는 요청의 거부는 `tests/server/test_permission_table.py`가 오퍼레이션 전부를 훑어 본다.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import httpx
import psycopg
import pytest
from tests.harness import LogCapture, RunningServer
from tests.support.evaluation_documents import seed_content, seed_document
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


def _body(response: httpx.Response, status: int = 200) -> dict[str, object]:
    assert response.status_code == status, response.text
    body: dict[str, object] = response.json()
    return body


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _set(world: World, name: str = "사내 규정 질의", *, queries: int = 1) -> str:
    created = _body(_call(world, "POST", SETS, {"name": name}), 201)
    set_id = str(created["id"])
    with psycopg.connect(world.server.settings.database_url) as connection:
        for position in range(queries):
            query_id = new_id()
            connection.execute(
                "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
                " fingerprint) VALUES (%s, %s, %s, '질의', 'sentence', false, %s)",
                (query_id, UUID(set_id), position, f"지문{position}"),
            )
            connection.execute(
                "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key,"
                " kind) VALUES (%s, %s, 0, 'docs', 'a.md', 'document')",
                (new_id(), query_id),
            )
    return set_id


def _default_knowledge_base(world: World) -> str:
    response = _call(world, "GET", f"{ADMIN}/knowledge-bases")
    assert response.status_code == 200, response.text
    listed: dict[str, list[dict[str, str]]] = response.json()
    [knowledge_base] = listed["knowledge_bases"]
    return knowledge_base["id"]


def _start(world: World, set_id: str, knowledge_base_id: str, **fields: object) -> httpx.Response:
    return _call(
        world,
        "POST",
        RUNS,
        {"evaluation_set_id": set_id, "knowledge_base_id": knowledge_base_id, **fields},
    )


def test_평가를_시작하면_202이고_대기_중인_실행과_앞선_수를_낸다(world: World) -> None:
    set_id = _set(world, queries=2)
    knowledge_base_id = _default_knowledge_base(world)

    first = _body(_start(world, set_id, knowledge_base_id), 202)
    second = _body(_start(world, set_id, knowledge_base_id), 202)

    assert first["status"] == "queued"
    assert first["progress"] == {"measured": 0, "total": 2}
    assert first["started_by"] == {"kind": "account", "name": "bob"}
    assert first["requested_at"] == "2026-12-09T08:32:00Z"
    assert (first["started_at"], first["settings"], first["metrics"]) == (None, None, None)
    assert first["has_document_only_evidence"] is True
    assert first["document_only_evidence_count"] == 2
    assert first["queue"] == {"waiting_ahead": 0, "running": []}
    assert second["queue"] == {"waiting_ahead": 1, "running": []}
    assert _body(_call(world, "GET", f"{RUNS}/{first['id']}")) == first


def test_관리_토큰으로_시작하면_토큰_이름이_남고_토큰을_삭제해도_그대로다(world: World) -> None:
    set_id = _set(world)
    knowledge_base_id = _default_knowledge_base(world)
    created = _body(
        _call(world, "POST", f"{ADMIN}/tokens", {"name": "야간-작업", "role": "admin"}), 201
    )
    response = httpx.post(
        world.server.base_url + RUNS,
        headers={"Authorization": f"Bearer {created['token']}"},
        json={"evaluation_set_id": set_id, "knowledge_base_id": knowledge_base_id},
    )
    run = _body(response, 202)
    assert run["started_by"] == {"kind": "token", "name": "야간-작업"}

    assert _call(world, "DELETE", f"{ADMIN}/tokens/{created['id']}").status_code == 204

    assert _body(_call(world, "GET", f"{RUNS}/{run['id']}"))["started_by"] == {
        "kind": "token",
        "name": "야간-작업",
    }


def test_계정이_없어져도_시작한_사람의_이름이_남는다(world: World) -> None:
    set_id = _set(world)
    run = _body(_start(world, set_id, _default_knowledge_base(world)), 202)

    # 계정을 삭제하는 API는 없어 행을 직접 삭제한다.
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute("DELETE FROM login_sessions WHERE account_name = 'bob'")
        connection.execute("DELETE FROM password_links WHERE account_name = 'bob'")
        connection.execute("DELETE FROM operator_accounts WHERE name = 'bob'")

    response = httpx.get(
        f"{world.server.base_url}{RUNS}/{run['id']}",
        headers={"Authorization": f"Bearer {world.server.admin_token}"},
    )
    assert _body(response)["started_by"] == {"kind": "account", "name": "bob"}


def test_목록은_최근_것부터_내고_세트와_상태로_거른다(world: World) -> None:
    knowledge_base_id = _default_knowledge_base(world)
    first_set = _set(world, "첫째")
    second_set = _set(world, "둘째")
    first = _body(_start(world, first_set, knowledge_base_id), 202)["id"]
    second = _body(_start(world, second_set, knowledge_base_id), 202)["id"]
    third = _body(_start(world, first_set, knowledge_base_id), 202)["id"]

    def listed(query: str = "") -> list[str]:
        response = _call(world, "GET", RUNS + query)
        assert response.status_code == 200, response.text
        body: dict[str, list[dict[str, object]]] = response.json()
        return [str(run["id"]) for run in body["evaluation_runs"]]

    assert listed() == [third, second, first]
    assert listed("?limit=2") == [third, second]
    assert listed(f"?limit=2&after={second}") == [first]
    assert listed(f"?evaluation_set_id={first_set}") == [third, first]
    assert listed(f"?knowledge_base_id={knowledge_base_id}&status=queued") == [third, second, first]
    assert listed("?status=completed") == []
    assert listed(f"?knowledge_base_id={new_id()}") == []


def test_시작_요청의_거절과_없는_실행(world: World) -> None:
    knowledge_base_id = _default_knowledge_base(world)
    set_id = _set(world)
    empty = _set(world, "빈 세트", queries=0)

    assert _code(_start(world, empty, knowledge_base_id)) == (409, "evaluation_set_empty")
    assert _code(_start(world, str(new_id()), knowledge_base_id)) == (
        404,
        "evaluation_set_not_found",
    )
    assert _code(_start(world, set_id, str(new_id()))) == (404, "knowledge_base_not_found")
    assert _code(_start(world, set_id, knowledge_base_id, judge="yes")) == (
        422,
        "validation_error",
    )
    assert _code(_call(world, "GET", f"{RUNS}/{new_id()}")) == (404, "evaluation_run_not_found")


def test_리랭커_서버가_없는_설치에서_리랭크를_재려_하면_422다(
    run_server: Callable[..., RunningServer],
) -> None:
    clock = FakeClock(STARTED)
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, default_reranker_url=None)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    world = World(server, clock, hasher)

    refused = _start(world, _set(world), _default_knowledge_base(world), rerank=True)

    assert _code(refused) == (422, "reranker_not_installed")


def test_대기_중인_평가가_있으면_삭제를_거절하고_삭제_확인_칸에_보인다(world: World) -> None:
    set_id = _set(world, queries=3)
    created = _body(
        _call(world, "POST", f"{ADMIN}/knowledge-bases", {"name": "둘째", "groups": []}), 201
    )
    knowledge_base_id = str(created["id"])
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE knowledge_bases SET current_index_version_id = (SELECT id FROM index_versions"
            " WHERE knowledge_base_id = %s LIMIT 1) WHERE id = %s",
            (UUID(knowledge_base_id), UUID(knowledge_base_id)),
        )
    run_id = _body(_start(world, set_id, knowledge_base_id), 202)["id"]

    set_body = _body(_call(world, "GET", f"{SETS}/{set_id}"))
    knowledge_base = _body(_call(world, "GET", f"{ADMIN}/knowledge-bases/{knowledge_base_id}"))
    for body in (set_body, knowledge_base):
        assert body["evaluation_runs_to_delete"] == {
            "count": 1,
            "baseline_count": 0,
            "baseline_started_at": None,
        }
        assert body["evaluation_schedules_to_delete"] == {"count": 0, "schedule": None}
        assert body["evaluation_blockers"] == [
            {
                "run_id": run_id,
                "kind": "evaluation",
                "evaluation_set_name": set_body["name"],
                "status": "queued",
                "started_at": None,
                "progress": {"measured": 0, "total": 3},
            }
        ]
    for path in (f"{SETS}/{set_id}", f"{ADMIN}/knowledge-bases/{knowledge_base_id}"):
        refused = _call(world, "DELETE", path)
        assert _code(refused) == (409, "evaluation_in_progress")
        assert refused.json()["run_ids"] == [run_id]

    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute("UPDATE eval_runs SET status = 'failed' WHERE id = %s", (run_id,))
    assert _call(world, "DELETE", f"{SETS}/{set_id}").status_code == 204
    assert _call(world, "DELETE", f"{ADMIN}/knowledge-bases/{knowledge_base_id}").status_code == 204
    assert _code(_call(world, "GET", f"{RUNS}/{run_id}")) == (404, "evaluation_run_not_found")


def test_평가_작업은_작업_목록과_작업_하나에서_문서_없는_작업으로_보인다(world: World) -> None:
    _body(_start(world, _set(world), _default_knowledge_base(world)), 202)

    response = _call(world, "GET", f"{ADMIN}/jobs")
    assert response.status_code == 200, response.text
    listed: dict[str, list[dict[str, object]]] = response.json()
    [job] = [row for row in listed["jobs"] if row["kind"] == "run_evaluation"]
    assert (job["status"], job["document_id"], job["source"]) == ("queued", None, None)
    assert _call(world, "GET", f"{ADMIN}/jobs/{job['id']}").status_code == 200
    assert _call(world, "GET", f"{ADMIN}/dashboard").status_code == 200


def test_평가_설정은_도는_수와_기다리는_수를_낸다(world: World) -> None:
    set_id = _set(world)
    knowledge_base_id = _default_knowledge_base(world)
    running = _body(_start(world, set_id, knowledge_base_id), 202)["id"]
    _body(_start(world, set_id, knowledge_base_id), 202)
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute("UPDATE eval_runs SET status = 'running' WHERE id = %s", (running,))

    options = _body(_call(world, "GET", f"{ADMIN}/evaluation-options"))

    assert (options["running_evaluations"], options["waiting_evaluations"]) == (1, 1)


def _queued_run(world: World) -> tuple[str, str]:
    """기본 지식베이스에서 시작해 대기에 남은 실행의 UUID와 그 지식베이스의 UUID."""
    set_id = _set(world, queries=2)
    created = _body(
        _call(world, "POST", f"{ADMIN}/knowledge-bases", {"name": "둘째", "groups": []}), 201
    )
    knowledge_base_id = str(created["id"])
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE knowledge_bases SET current_index_version_id = (SELECT id FROM index_versions"
            " WHERE knowledge_base_id = %s LIMIT 1) WHERE id = %s",
            (UUID(knowledge_base_id), UUID(knowledge_base_id)),
        )
    run = _body(_start(world, set_id, knowledge_base_id), 202)
    return str(run["id"]), knowledge_base_id


def test_대기_중인_평가를_취소하면_누가_언제를_내고_지표는_없다(world: World) -> None:
    run_id, _ = _queued_run(world)

    cancelled = _body(_call(world, "POST", f"{RUNS}/{run_id}/cancel"))

    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelled_by"] == {"kind": "account", "name": "bob"}
    assert cancelled["cancelled_at"] == cancelled["finished_at"] is not None
    assert cancelled["progress"] == {"measured": 0, "total": 2}
    assert (cancelled["metrics"], cancelled["queue"]) == (None, None)
    assert _body(_call(world, "GET", f"{RUNS}/{run_id}")) == cancelled
    assert _code(_call(world, "POST", f"{RUNS}/{run_id}/cancel")) == (
        409,
        "evaluation_not_running",
    )


def test_평가를_취소하면_삭제할_수_있고_지식베이스도_삭제할_수_있다(world: World) -> None:
    run_id, knowledge_base_id = _queued_run(world)
    refused = _call(world, "DELETE", f"{RUNS}/{run_id}")
    assert _code(refused) == (409, "evaluation_in_progress")
    assert refused.json()["run_ids"] == [run_id]
    _body(_call(world, "POST", f"{RUNS}/{run_id}/cancel"))

    assert _call(world, "DELETE", f"{ADMIN}/knowledge-bases/{knowledge_base_id}").status_code == 204

    assert _code(_call(world, "GET", f"{RUNS}/{run_id}")) == (404, "evaluation_run_not_found")


def test_끝난_실행을_삭제하면_204이고_다시_찾을_수_없다(world: World) -> None:
    run_id, _ = _queued_run(world)
    _body(_call(world, "POST", f"{RUNS}/{run_id}/cancel"))

    assert _call(world, "DELETE", f"{RUNS}/{run_id}").status_code == 204

    for method, path in (("GET", run_id), ("DELETE", run_id), ("POST", f"{run_id}/cancel")):
        assert _code(_call(world, method, f"{RUNS}/{path}")) == (404, "evaluation_run_not_found")


def test_관리_토큰으로_취소하면_토큰_이름이_남는다(world: World) -> None:
    run_id, _ = _queued_run(world)
    token = _body(
        _call(world, "POST", f"{ADMIN}/tokens", {"name": "야간-작업", "role": "admin"}), 201
    )

    response = httpx.post(
        f"{world.server.base_url}{RUNS}/{run_id}/cancel",
        headers={"Authorization": f"Bearer {token['token']}"},
    )

    assert _body(response)["cancelled_by"] == {"kind": "token", "name": "야간-작업"}


def _completed_run(world: World, name: str = "끝난 세트") -> str:
    """질의 둘의 실행을 끝까지 돈 모양으로 만든다. 작업자 대신 결과와 조각의 줄을 SQL로 적는다."""
    set_id = _set(world, name, queries=2)
    run_id = str(_body(_start(world, set_id, _default_knowledge_base(world)), 202)["id"])
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE eval_runs SET status = 'completed', finished_at = %s WHERE id = %s",
            (STARTED, UUID(run_id)),
        )
        connection.execute(
            "UPDATE eval_run_queries SET outcome = 'found' WHERE run_id = %s AND position = 0",
            (UUID(run_id),),
        )
        connection.execute(
            "UPDATE eval_run_queries SET outcome = 'missed', miss_cause = 'lost_in_fusion'"
            " WHERE run_id = %s AND position = 1",
            (UUID(run_id),),
        )
        connection.execute(
            "INSERT INTO eval_run_hits (id, run_query_id, document_id, source_name, document_key,"
            " document_name, section_path, content, fused_rank, fused_score, matched_evidence)"
            " SELECT %s, id, %s, 'docs', 'a.md', '안내', ARRAY['1장'], '조각의 글', 1, 0.5,"
            " ARRAY[0] FROM eval_run_queries WHERE run_id = %s AND position = 0",
            (new_id(), new_id(), UUID(run_id)),
        )
    return run_id


def _seed_candidate(world: World, run_id: str) -> str:
    """그 실행을 판정 끝남으로 적고 둘째 질의에 빠진 정답 후보를 하나 넣어 그 ID를 낸다."""
    hit_id = new_id()
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "UPDATE eval_runs SET judgment_status = 'completed', rerank = false WHERE id = %s",
            (UUID(run_id),),
        )
        connection.execute(
            "INSERT INTO eval_run_hits (id, run_query_id, document_id, source_name, document_key,"
            " document_name, section_path, content, fused_rank, fused_score, relevant)"
            " SELECT %s, id, %s, 'docs', 'a.md', '안내', ARRAY['1장'], '조각의 글', 1, 0.5, true"
            " FROM eval_run_queries WHERE run_id = %s AND position = 1",
            (hit_id, new_id(), UUID(run_id)),
        )
    return str(hit_id)


def _queries(world: World, run_id: str, query: str = "") -> list[dict[str, object]]:
    response = _call(world, "GET", f"{RUNS}/{run_id}/queries{query}")
    assert response.status_code == 200, response.text
    body: dict[str, list[dict[str, object]]] = response.json()
    return body["evaluation_run_queries"]


def test_끝난_실행의_질의를_세트_차례로_내고_조각의_글은_싣지_않는다(world: World) -> None:
    run_id = _completed_run(world)

    response = _call(world, "GET", f"{RUNS}/{run_id}/queries")
    first, second = _queries(world, run_id)

    assert "조각의 글" not in response.text
    assert (first["outcome"], first["miss_cause"]) == ("found", None)
    assert (second["outcome"], second["miss_cause"]) == ("missed", "lost_in_fusion")
    assert first["evidence"] == [
        {
            "kind": "document",
            "source": "docs",
            "key": "a.md",
            "passage": None,
            "page": None,
            "document_id": None,
            "problem": None,
        }
    ]


def test_질의_목록을_결과와_떨어진_곳으로_거르고_이어_읽는다(world: World) -> None:
    run_id = _completed_run(world)
    first, second = _queries(world, run_id)

    assert _queries(world, run_id, "?outcome=missed") == [second]
    assert _queries(world, run_id, "?miss_cause=lost_in_fusion") == [second]
    assert _queries(world, run_id, "?miss_cause=lost_in_rerank") == []
    assert _queries(world, run_id, "?style=sentence&untagged=true") == [first, second]
    assert _queries(world, run_id, "?style=keyword") == []
    assert _queries(world, run_id, "?tag=휴가") == []
    assert _queries(world, run_id, "?limit=1") == [first]
    assert _queries(world, run_id, f"?limit=1&after={first['id']}") == [second]


def test_질의_하나는_단계별_순위와_조각의_글을_낸다(world: World) -> None:
    run_id = _completed_run(world)
    first, second = _queries(world, run_id)

    detail = _body(_call(world, "GET", f"{RUNS}/{run_id}/queries/{first['id']}"))
    empty = _body(_call(world, "GET", f"{RUNS}/{run_id}/queries/{second['id']}"))

    assert detail["hits"] == [
        {
            "source": "docs",
            "key": "a.md",
            "document_name": "안내",
            "section": ["1장"],
            "text": "조각의 글",
            "document_id": None,
            "stages": {"fused": {"rank": 1, "score": 0.5}},
            "matched_evidence": [0],
        }
    ]
    # 조각의 줄이 없는 질의는 오류 없이 빈 목록이다(이 기능 전에 끝난 실행).
    assert empty["hits"] == []


def test_끝까지_돌지_않은_실행의_질의는_읽을_수_없고_없는_것은_404다(world: World) -> None:
    # `_queued_run`이 지식베이스를 하나 더 만들어, 끝난 실행을 먼저 만든다.
    finished = _completed_run(world)
    run_id, _ = _queued_run(world)
    missing = new_id()

    assert _code(_call(world, "GET", f"{RUNS}/{run_id}/queries")) == (
        409,
        "evaluation_not_completed",
    )
    assert _code(_call(world, "GET", f"{RUNS}/{run_id}/queries/{missing}")) == (
        409,
        "evaluation_not_completed",
    )
    assert _code(_call(world, "GET", f"{RUNS}/{missing}/queries")) == (
        404,
        "evaluation_run_not_found",
    )
    assert _code(_call(world, "GET", f"{RUNS}/{finished}/queries/{missing}")) == (
        404,
        "evaluation_query_not_found",
    )


def test_실행의_질의를_읽고_거절되는_글귀와_CSV를_보내도_그_글은_서버_로그에_남지_않는다(
    log_capture: LogCapture, world: World
) -> None:
    run_id = _completed_run(world)
    first, _ = _queries(world, run_id)
    detail = _body(_call(world, "GET", f"{RUNS}/{run_id}/queries/{first['id']}"))
    url = world.server.settings.database_url
    document_id = seed_document(url, "docs", "a.md", at=STARTED)
    seed_content(url, document_id, ("연차는 15일이다", None), parsed_at=STARTED)
    created = _body(_call(world, "POST", SETS, {"name": "거절 세트"}), 201)
    evidence = {"kind": "passage", "source": "docs", "key": "a.md", "passage": "표식글귀나 문장"}
    refused = _call(
        world,
        "POST",
        f"{SETS}/{created['id']}/queries",
        {"query": "표식질의가 몇 일인가", "style": "sentence", "evidence": [evidence]},
    )

    assert _code(refused) == (422, "passage_not_in_document")
    header = "query,group,style,tags,source,key,passage,page"
    rows = f"{header}\r\n표식질의가 둘,,문장,,docs,a.md,표식글귀나,\r\n"
    refused_csv = httpx.post(
        f"{world.server.base_url}{SETS}/imports",
        headers=logged_in_cookie(world, "bob"),
        files={"file": ("questions.csv", rows.encode(), "text/csv")},
        data={"name": "거절 CSV"},
    )
    assert _code(refused_csv) == (422, "csv_invalid")
    hit_id = _seed_candidate(world, run_id)
    add = f"{RUNS}/{run_id}/candidates/{hit_id}/evidence"
    # 조각의 글에 없는 글귀와, 조각에는 있고 지금의 문서에는 없는 글귀다.
    unread = _call(world, "POST", add, {"kind": "passage", "passage": "표식글귀나"})
    gone = _call(world, "POST", add, {"kind": "passage", "passage": "조각의 글"})
    assert _code(unread) == (422, "validation_error")
    assert _code(gone) == (422, "passage_not_in_document")
    log_capture.events("http_request", count=20)  # 호출 열, 호출마다 로그인까지 둘이다.
    assert "조각의 글" in str(detail)
    for mark in ("조각의 글", "표식질의가", "표식글귀나"):
        assert mark not in log_capture.text()
