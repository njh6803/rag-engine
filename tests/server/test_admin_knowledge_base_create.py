"""지식베이스 생성 관리 API(group-kb 명세 "관리 API", 스토리 15~22, 티켓 06).

`POST /api/v1/admin/knowledge-bases`를 실제 uvicorn 서버로 부른다. 성공은 201과 지식베이스 하나의
전체 응답이고, 실패는 `application/problem+json`이다. 지식베이스 응답이 그룹마다의 문서 수와 조각
수, `installation`의 값을 맞게 내는지, 리랭커 주소 없이 띄운 서버에서 생성이 어떻게 거부되는지도
본다.
"""

from collections.abc import Callable, Mapping
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from tests.harness import RunningServer
from tests.support.round_trip import (
    RoundTrip,
    error_body,
    output,
    point_default_version_at,
    wire_stubs,
)

KNOWLEDGE_BASES = "/api/v1/admin/knowledge-bases"
GROUPS = "/api/v1/admin/groups"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = ("제2조 출장", "출장비는 실비로 정산한다.")
MIN_SCORE = 0.3


def _headers(server: RunningServer, token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or server.admin_token}"}


def _create(
    server: RunningServer, body: Mapping[str, object], token: str | None = None
) -> httpx.Response:
    return httpx.post(server.base_url + KNOWLEDGE_BASES, json=body, headers=_headers(server, token))


def _get(server: RunningServer, path: str) -> httpx.Response:
    return httpx.get(server.base_url + path, headers=_headers(server))


def _add_group(server: RunningServer, name: str) -> str:
    response = httpx.post(server.base_url + GROUPS, json={"name": name}, headers=_headers(server))
    assert response.status_code == 201
    group_id: str = response.json()["id"]
    return group_id


def _problem_code(response: httpx.Response) -> str:
    assert response.headers["content-type"].startswith("application/problem+json")
    code: str = response.json()["code"]
    return code


def test_생성은_201과_전체_응답을_내고_조회와_같다(round_trip: RoundTrip) -> None:
    server = round_trip.server

    response = _create(server, {"name": "인사", "description": "휴가와 근태"})

    assert response.status_code == 201
    created = response.json()
    assert set(created) == {
        "id",
        "name",
        "is_default",
        "description",
        "document_count",
        "chunk_count",
        "current_index_version",
        "reindex_needed",
        "reindex_reasons",
        "building",
        "groups",
        "search_blocked",
        "llm_export_allowed",
        "last_reindex",
        "settings",
        "index_versions",
        "installation",
        "reader_token_count",
        "evaluation_runs_to_delete",
        "reindex_misses",
        "evaluation_schedules_to_delete",
        "evaluation_blockers",
        "search_copy",
    }
    assert (created["name"], created["description"], created["is_default"]) == (
        "인사",
        "휴가와 근태",
        False,
    )
    assert (created["document_count"], created["chunk_count"]) == (0, 0)
    assert (created["groups"], created["search_blocked"], created["building"]) == ([], False, None)
    assert created["llm_export_allowed"] is False
    assert created["last_reindex"] is None
    assert created["current_index_version"]["status"] == "current"
    assert _get(server, f"{KNOWLEDGE_BASES}/{created['id']}").json() == created


def test_적지_않은_칸은_제품의_기본값이고_임베딩_값은_기본_지식베이스에서_베낀다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server

    created = _create(server, {"name": "인사"}).json()

    settings = created["settings"]
    assert settings["chunking"] == {
        "strategy": "structure_first",
        "max_tokens": 512,
        "overlap_tokens": 64,
    }
    assert (settings["reranker_enabled"], settings["min_score"]) == (True, None)
    assert settings["reranker_endpoint"] is not None
    assert settings["reranker_model"] is not None
    default = next(
        item
        for item in _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]
        if item["is_default"]
    )
    default_settings = _get(server, f"{KNOWLEDGE_BASES}/{default['id']}").json()["settings"]
    for key in ("embedding_endpoint", "embedding_model", "embedding_dimensions"):
        assert settings[key] == default_settings[key]


def test_적은_청킹과_최소_점수를_그대로_저장한다(round_trip: RoundTrip) -> None:
    body = {
        "name": "인사",
        "chunking": {"strategy": "structure_first", "max_tokens": 256, "overlap_tokens": 32},
        "min_score": MIN_SCORE,
    }

    created = _create(round_trip.server, body).json()

    settings = created["settings"]
    assert settings["chunking"] == body["chunking"]
    assert (settings["reranker_enabled"], settings["min_score"]) == (True, MIN_SCORE)
    assert created["search_blocked"] is False


async def test_그룹을_적어_만들면_작업자가_돈_뒤_그룹마다_문서_수와_조각_수를_낸다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    created = _create(server, {"name": "인사", "groups": [group_id], "reranker_enabled": False})
    assert created.status_code == 201
    point_default_version_at(server, round_trip.embedding_endpoint)
    round_trip.point_knowledge_bases_at_stub()
    await round_trip.ingest(*휴가, fields={"group": group_id})
    await round_trip.ingest(*출장, filename="출장.docx", fields={"group": group_id})
    await round_trip.work()

    detail = _get(server, f"{KNOWLEDGE_BASES}/{created.json()['id']}").json()

    (line,) = detail["groups"]
    assert set(line) == {"id", "name", "is_default", "document_count", "chunk_count"}
    assert (line["id"], line["name"], line["is_default"]) == (group_id, "인사 규정", False)
    assert line["document_count"] == 2
    assert line["chunk_count"] >= 2
    assert detail["document_count"] == 2
    assert detail["chunk_count"] == line["chunk_count"]
    # 색인 상태에 적힌 조각 수의 합이 조각 표의 행 수와 같다.
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT count(*) FROM chunks WHERE index_version_id = %s",
            [detail["current_index_version"]["id"]],
        ).fetchone()
    assert row is not None
    assert row[0] == line["chunk_count"]


async def test_생성_때_이미_문서가_든_그룹의_문서가_작업자가_돈_뒤_새_지식베이스의_검색에_나온다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    ingested = await round_trip.ingest(*휴가, fields={"group": group_id})
    assert ingested.status_code == 202
    await round_trip.work()
    created = _create(server, {"name": "인사", "groups": [group_id], "reranker_enabled": False})
    assert created.status_code == 201
    point_default_version_at(server, round_trip.embedding_endpoint)
    round_trip.point_knowledge_bases_at_stub()
    await round_trip.work()

    found = output(await round_trip.search("연차휴가", knowledge_base=created.json()["id"]))

    assert [result.text for result in found.results] == [휴가[1]]


def test_installation은_임베딩_값과_리랭커_서버와_청킹의_처음_값과_전략을_낸다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server

    listed = _get(server, KNOWLEDGE_BASES).json()

    installation = listed["installation"]
    assert set(installation) == {
        "embedding_model",
        "embedding_dimensions",
        "reranker_installed",
        "reranker_model",
        "default_chunking",
        "chunking_strategies",
    }
    assert installation["reranker_installed"] is True
    assert installation["reranker_model"] == server.settings.default_reranker_model
    assert installation["default_chunking"] == {
        "strategy": "structure_first",
        "max_tokens": 512,
        "overlap_tokens": 64,
    }
    assert installation["chunking_strategies"] == ["structure_first"]
    created = _create(server, {"name": "인사"}).json()
    assert created["installation"] == installation


def test_같은_이름이면_409_knowledge_base_name_taken이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    assert _create(server, {"name": "인사"}).status_code == 201

    taken = _create(server, {"name": "인사"})

    assert taken.status_code == 409
    assert _problem_code(taken) == "knowledge_base_name_taken"


def test_없는_그룹을_적으면_404_group_not_found이고_지식베이스가_남지_않는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server

    response = _create(server, {"name": "인사", "groups": [str(uuid4())]})

    assert response.status_code == 404
    assert _problem_code(response) == "group_not_found"
    names = [item["name"] for item in _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]]
    assert "인사" not in names


def test_범위를_벗어난_값은_422이고_그_칸을_가리킨다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    cases: list[tuple[dict[str, object], list[str | int]]] = [
        (
            {"chunking": {"strategy": "structure_first", "max_tokens": 63, "overlap_tokens": 0}},
            ["body", "chunking", "max_tokens"],
        ),
        (
            {"chunking": {"strategy": "structure_first", "max_tokens": 8193, "overlap_tokens": 0}},
            ["body", "chunking", "max_tokens"],
        ),
        (
            {"chunking": {"strategy": "structure_first", "max_tokens": 64, "overlap_tokens": 33}},
            ["body", "chunking", "overlap_tokens"],
        ),
        (
            {"chunking": {"strategy": "fixed", "max_tokens": 512, "overlap_tokens": 64}},
            ["body", "chunking", "strategy"],
        ),
        ({"min_score": 1.1}, ["body", "min_score"]),
        ({"min_score": -0.1}, ["body", "min_score"]),
        ({"name": "   "}, ["body", "name"]),
    ]
    for extra, location in cases:
        response = _create(server, {"name": "인사", **extra})

        assert response.status_code == 422, extra
        assert _problem_code(response) == "validation_error", extra
        assert response.json()["errors"][0]["loc"] == location, extra


def test_LLM으로_내보내기_허용은_만드는_요청이_받지_않고_지식베이스가_생기지_않는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server

    response = _create(server, {"name": "인사", "llm_export_allowed": True})

    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "llm_export_allowed"]
    listed = _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]
    assert [item["name"] for item in listed] == ["default"]


def test_최소_점수를_적고_리랭커를_끄면_422_min_score_requires_reranker다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server

    body = {"name": "인사", "min_score": MIN_SCORE, "reranker_enabled": False}

    response = _create(server, body)

    assert response.status_code == 422
    assert _problem_code(response) == "min_score_requires_reranker"
    names = [item["name"] for item in _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]]
    assert "인사" not in names


def test_관리자가_아니면_거부한다(round_trip: RoundTrip) -> None:
    server = round_trip.server

    without_token = httpx.post(server.base_url + KNOWLEDGE_BASES, json={"name": "인사"})
    wrong_token = _create(server, {"name": "인사"}, token="wrong-token")

    assert without_token.status_code == 401
    assert wrong_token.status_code == 401


async def test_리더_토큰은_403이다(round_trip: RoundTrip) -> None:
    reader = await round_trip.issue_reader("default")

    response = _create(round_trip.server, {"name": "인사"}, token=reader)

    assert response.status_code == 403


class TestWithoutRerankerServer:
    """리랭커 주소 없이 띄운 서버. 서버가 읽는 설정에 리랭커 주소가 없는 설치다."""

    @pytest.fixture
    def server(self, run_server: Callable[..., RunningServer]) -> RunningServer:
        # 서버를 띄우는 길이 이벤트 루프를 돌리므로 동기 픽스처에서 띄운다.
        return run_server(default_reranker_url=None)

    def test_installation이_리랭커_서버가_없다고_알린다(self, server: RunningServer) -> None:
        installation = _get(server, KNOWLEDGE_BASES).json()["installation"]

        assert installation["reranker_installed"] is False
        assert installation["reranker_model"] is None

    def test_리랭커를_적지_않으면_끄고_만든다(self, server: RunningServer) -> None:
        created = _create(server, {"name": "인사"})

        assert created.status_code == 201
        settings = created.json()["settings"]
        assert (settings["reranker_enabled"], settings["reranker_endpoint"]) == (False, None)
        assert settings["reranker_model"] is None

    def test_리랭커를_켜거나_최소_점수를_적으면_422_reranker_not_installed다(
        self, server: RunningServer
    ) -> None:
        for body in (
            {"name": "인사", "reranker_enabled": True},
            {"name": "인사", "min_score": MIN_SCORE},
            {"name": "인사", "reranker_enabled": True, "min_score": MIN_SCORE},
        ):
            response = _create(server, body)

            assert response.status_code == 422, body
            assert _problem_code(response) == "reranker_not_installed", body
        names = [item["name"] for item in _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]]
        assert "인사" not in names

    async def test_최소_점수가_남은_지식베이스는_검색이_거부되고_search_blocked가_참이다(
        self, server: RunningServer
    ) -> None:
        with wire_stubs(server) as round_trip:
            created = _create(server, {"name": "인사"}).json()
            round_trip.point_knowledge_bases_at_stub()
            # 리랭커가 없는데 최소 점수가 남은 상태는 API로 만들 수 없어 데이터베이스에 직접 쓴다.
            with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
                connection.execute(
                    "UPDATE knowledge_bases SET min_score = %s WHERE id = %s",
                    [MIN_SCORE, UUID(created["id"])],
                )

            detail = _get(server, f"{KNOWLEDGE_BASES}/{created['id']}").json()
            body = error_body(await round_trip.search("연차휴가", knowledge_base=created["id"]))

        assert detail["search_blocked"] is True
        assert detail["settings"]["min_score"] == MIN_SCORE
        assert (body["code"], body["status"]) == ("search_unavailable", 503)
        listed = _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]
        assert {item["name"]: item["search_blocked"] for item in listed}["인사"] is True
