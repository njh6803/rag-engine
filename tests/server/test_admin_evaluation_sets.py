"""평가 세트의 관리 API(eval-screen 티켓 03, 명세 "평가 세트", "관리 API").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 로그인한 관리자(`bob`)의 쿠키 요청을 쓰고,
서버의 시계는 시험이 앞으로 돌린다. 토큰과 인증 없는 요청의 거부는
`tests/server/test_permission_table.py`가 오퍼레이션 전부를 훑어 본다. 질의를 넣는 API는 아직 없어,
세트에 딸린 행은 SQL로 직접 넣는다.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import httpx
import psycopg
import pytest
from psycopg import sql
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

SETS: Final = "/api/v1/admin/evaluation-sets"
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


def _create(world: World, name: str = "사내 규정 질의", **fields: object) -> httpx.Response:
    return _call(world, "POST", SETS, {"name": name, **fields})


def _created(world: World, name: str, **fields: object) -> dict[str, str]:
    response = _create(world, name, **fields)
    assert response.status_code == 201, response.text
    body: dict[str, str] = response.json()
    return body


def _names(world: World, query: str = "") -> list[str]:
    response = _call(world, "GET", SETS + query)
    assert response.status_code == 200, response.text
    return [row["name"] for row in response.json()["evaluation_sets"]]


def _time(value: str) -> datetime:
    assert value.endswith("Z"), value
    return datetime.fromisoformat(value)


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _count(world: World, table: str) -> int:
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
        ).fetchone()
    assert row is not None
    found: int = row[0]
    return found


def _add_query(world: World, set_id: str) -> None:
    query_id = new_id()
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
            " fingerprint) VALUES (%s, %s, 0, '질의', 'sentence', false, '지문')",
            (query_id, UUID(set_id)),
        )
        connection.execute(
            "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key, kind)"
            " VALUES (%s, %s, 0, 'docs', 'a.md', 'document')",
            (new_id(), query_id),
        )


def test_세트를_만들면_201이고_수정한_때가_만든_때다(world: World) -> None:
    response = _create(world, description="인사와 복무 규정")

    assert response.status_code == 201
    body = response.json()
    assert UUID(body["id"])
    assert (body["name"], body["description"]) == ("사내 규정 질의", "인사와 복무 규정")
    assert _time(body["created_at"]) == STARTED
    assert _time(body["modified_at"]) == STARTED


def test_설명을_적지_않으면_빈_설명이다(world: World) -> None:
    assert _created(world, "규정")["description"] == ""


def test_만든_세트를_하나로_읽는다(world: World) -> None:
    created = _created(world, "규정", description="설명")

    response = _call(world, "GET", f"{SETS}/{created['id']}")

    assert response.status_code == 200
    body = response.json()
    # 하나로 읽은 응답은 확인 필요와 지식베이스의 칸을 더 싣는다(`test_admin_evidence_check.py`).
    assert {key: body[key] for key in created} == created


def test_목록은_최근에_만든_것부터이고_이어_읽는다(world: World) -> None:
    ids = [_created(world, name)["id"] for name in ("가", "나", "다")]

    assert _names(world) == ["다", "나", "가"]
    assert _names(world, "?limit=2") == ["다", "나"]
    assert _names(world, f"?limit=2&after={ids[1]}") == ["가"]


def test_이어_읽는_기준인_세트를_삭제해도_그_뒤를_읽는다(world: World) -> None:
    ids = [_created(world, name)["id"] for name in ("가", "나", "다")]
    _call(world, "DELETE", f"{SETS}/{ids[1]}")

    assert _names(world, f"?after={ids[1]}") == ["가"]


def test_이름과_설명을_고쳐도_수정한_때는_그대로다(world: World) -> None:
    created = _created(world, "규정", description="옛 설명")
    world.clock.advance(timedelta(hours=1))

    response = _call(
        world, "PATCH", f"{SETS}/{created['id']}", {"name": "새 규정", "description": "새 설명"}
    )

    assert response.status_code == 200
    assert response.json() == {**created, "name": "새 규정", "description": "새 설명"}


def test_보낸_칸만_고친다(world: World) -> None:
    created = _created(world, "규정", description="설명")
    path = f"{SETS}/{created['id']}"

    renamed = _call(world, "PATCH", path, {"name": "새 규정"}).json()
    emptied = _call(world, "PATCH", path, {"description": ""}).json()

    assert (renamed["name"], renamed["description"]) == ("새 규정", "설명")
    assert (emptied["name"], emptied["description"]) == ("새 규정", "")


def test_같은_이름으로_만들거나_바꾸면_409다(world: World) -> None:
    _created(world, "규정")
    other = _created(world, "회계")

    created = _create(world, "규정")
    renamed = _call(world, "PATCH", f"{SETS}/{other['id']}", {"name": "규정"})

    assert _code(created) == (409, "evaluation_set_name_taken")
    assert _code(renamed) == (409, "evaluation_set_name_taken")
    assert _names(world) == ["회계", "규정"]


def test_다듬으면_같아지는_이름도_겹친_것이다(world: World) -> None:
    _created(world, "사내 규정")

    response = _create(world, "  사내   규정 ")

    assert _code(response) == (409, "evaluation_set_name_taken")


def test_자기_이름을_그대로_적어_고치면_겹친_것이_아니다(world: World) -> None:
    created = _created(world, "규정")

    response = _call(world, "PATCH", f"{SETS}/{created['id']}", {"name": "규정"})

    assert response.status_code == 200


@pytest.mark.parametrize(
    "name", ["", "   ", "가" * 101, "줄\n바꿈"], ids=["빈 글", "공백", "101자", "줄 바꿈"]
)
def test_규칙에_어긋난_이름은_만들_때도_고칠_때도_422다(world: World, name: str) -> None:
    created = _created(world, "규정")

    refused = _create(world, name)
    renamed = _call(world, "PATCH", f"{SETS}/{created['id']}", {"name": name})

    assert _code(refused) == (422, "validation_error")
    assert _code(renamed) == (422, "validation_error")
    assert _names(world) == ["규정"]


def test_이름은_100자까지_설명은_500자까지_받는다(world: World) -> None:
    body = _created(world, "가" * 100, description="나" * 500)

    assert (len(body["name"]), len(body["description"])) == (100, 500)


@pytest.mark.parametrize("description", ["가" * 501, "널\x00"], ids=["501자", "널 문자"])
def test_규칙에_어긋난_설명은_422다(world: World, description: str) -> None:
    created = _created(world, "규정")

    refused = _create(world, "회계", description=description)
    changed = _call(world, "PATCH", f"{SETS}/{created['id']}", {"description": description})

    assert _code(refused) == (422, "validation_error")
    assert _code(changed) == (422, "validation_error")
    assert _names(world) == ["규정"]


@pytest.mark.parametrize("field", ["name", "description"])
def test_짝_없는_서로게이트를_보내면_500이_아니라_422다(world: World, field: str) -> None:
    created = _created(world, "규정")
    # httpx의 `json=`은 서로게이트를 UTF-8로 바꾸다 실패하므로 `\ud800`으로 적은 본문을 보낸다.
    body = json.dumps({"name": "회계", field: chr(0xD800)}).encode()
    headers = {**logged_in_cookie(world, "bob"), "content-type": "application/json"}
    url = world.server.base_url + SETS

    refused = httpx.post(url, headers=headers, content=body)
    changed = httpx.patch(f"{url}/{created['id']}", headers=headers, content=body)

    assert _code(refused) == (422, "validation_error")
    assert _code(changed) == (422, "validation_error")
    assert _names(world) == ["규정"]


def test_모르는_칸을_보내면_422다(world: World) -> None:
    response = _create(world, "규정", queries=[])

    assert _code(response) == (422, "validation_error")


@pytest.mark.parametrize("method", ["GET", "PATCH", "DELETE"])
def test_없는_세트는_404다(world: World, method: str) -> None:
    body: dict[str, object] | None = {"name": "규정"} if method == "PATCH" else None

    response = _call(world, method, f"{SETS}/{new_id()}", body)

    assert _code(response) == (404, "evaluation_set_not_found")


def test_삭제하면_204이고_딸린_질의와_기대_근거도_삭제된다(world: World) -> None:
    created = _created(world, "규정")
    _created(world, "회계")
    _add_query(world, created["id"])

    response = _call(world, "DELETE", f"{SETS}/{created['id']}")

    assert (response.status_code, response.content) == (204, b"")
    assert _names(world) == ["회계"]
    assert (_count(world, "eval_queries"), _count(world, "eval_evidence")) == (0, 0)


def test_삭제한_세트의_이름은_다시_쓸_수_있다(world: World) -> None:
    created = _created(world, "규정")
    _call(world, "DELETE", f"{SETS}/{created['id']}")

    assert _create(world, "규정").status_code == 201


def _add_tagged_query(world: World, set_id: str, position: int, *tags: str) -> None:
    query_id = new_id()
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto, tags,"
            " fingerprint) VALUES (%s, %s, %s, '질의', 'sentence', false, %s, '지문')",
            (query_id, UUID(set_id), position, list(tags)),
        )
        connection.execute(
            "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key, kind)"
            " VALUES (%s, %s, 0, 'docs', 'a.md', 'document')",
            (new_id(), query_id),
        )


def _add_run(world: World, set_id: str, knowledge_base: str, status: str) -> None:
    """실행의 행을 넣는다. 평가를 시작하는 경로는 아직 없다. 대기 중이거나 시작하지 않은 실행에는
    돌기 시작한 때가 없다."""
    started_at = None if status in ("queued", "not_started") else STARTED
    with psycopg.connect(world.server.settings.database_url) as connection:
        connection.execute(
            "INSERT INTO eval_runs (id, eval_set_id, knowledge_base_id, status, rerank,"
            " started_by_kind, started_by_name, requested_at, started_at)"
            " SELECT %s, %s, id, %s, false, 'account', 'bob', %s, %s FROM knowledge_bases"
            " WHERE name = %s",
            (new_id(), UUID(set_id), status, STARTED, started_at, knowledge_base),
        )


def _listing(world: World, query: str = "") -> dict[str, object]:
    response = _call(world, "GET", SETS + query)
    assert response.status_code == 200, response.text
    return TypeAdapter(dict[str, object]).validate_python(response.json())


def _rows(world: World) -> list[dict[str, object]]:
    return TypeAdapter(list[dict[str, object]]).validate_python(_listing(world)["evaluation_sets"])


def _detail(world: World, set_id: str) -> dict[str, object]:
    response = _call(world, "GET", f"{SETS}/{set_id}")
    assert response.status_code == 200, response.text
    return TypeAdapter(dict[str, object]).validate_python(response.json())


def test_목록은_쪽과_무관하게_세트의_전체_수를_싣는다(world: World) -> None:
    for name in ("가", "나", "다"):
        _created(world, name)

    assert _listing(world)["total"] == 3
    assert _listing(world, "?limit=1")["total"] == 3


def test_목록의_줄과_세트_하나에_질의의_수가_있다(world: World) -> None:
    created = _created(world, "규정")
    _created(world, "빈 세트")
    _add_tagged_query(world, created["id"], 1)
    _add_tagged_query(world, created["id"], 2)

    assert {row["name"]: row["query_count"] for row in _rows(world)} == {"규정": 2, "빈 세트": 0}
    assert _detail(world, created["id"])["query_count"] == 2


def test_세트_하나에_그_세트에_쓰인_꼬리표가_한_번씩_이름순으로_있다(world: World) -> None:
    created = _created(world, "규정")
    other = _created(world, "다른 세트")
    _add_tagged_query(world, created["id"], 1, "휴가", "계약")
    _add_tagged_query(world, created["id"], 2, "계약")
    _add_tagged_query(world, other["id"], 1, "표")

    assert _detail(world, created["id"])["tags"] == ["계약", "휴가"]


def test_목록의_줄은_평가를_돌린_지식베이스를_이름순으로_싣는다(world: World) -> None:
    created = _created(world, "규정")
    for name in ("영업 지원", "개발 문서", "대기만", "시작 못 함"):
        response = _call(world, "POST", "/api/v1/admin/knowledge-bases", {"name": name})
        assert response.status_code == 201, response.text
    _add_run(world, created["id"], "영업 지원", "completed")
    _add_run(world, created["id"], "영업 지원", "failed")
    _add_run(world, created["id"], "개발 문서", "cancelled")
    _add_run(world, created["id"], "대기만", "queued")
    _add_run(world, created["id"], "시작 못 함", "not_started")

    [row] = _rows(world)

    found = TypeAdapter(list[dict[str, str]]).validate_python(row["evaluated_knowledge_bases"])
    assert [item["name"] for item in found] == ["개발 문서", "대기만", "영업 지원"]
    assert all(UUID(item["id"]) for item in found)


def test_평가를_돌린_적이_없으면_돌린_지식베이스가_없다(world: World) -> None:
    _created(world, "규정")

    [row] = _rows(world)

    assert row["evaluated_knowledge_bases"] == []
