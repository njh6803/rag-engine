"""지식베이스 수정 관리 API(group-kb 명세 "관리 API", 스토리 25~30, 38, 57, 티켓 07).

`PATCH /api/v1/admin/knowledge-bases/{knowledge_base_id}`를 실제 uvicorn 서버로 부른다. 성공은 200과
고친 뒤의 전체 응답이고, 실패는 `application/problem+json`이다. 보낸 칸만 고쳐지는지, 청킹을 고치면
재색인이 필요해지고 옛 색인으로 검색이 계속되는지, 이름을 고쳐도 UUID가 그대로인지, 같은
지식베이스를 동시에 고쳐도 저장된 값이 온전한지, 리랭커 주소 없이 띄운 서버에서 규칙이 어떻게
걸리는지를 본다.
"""

from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from tests.harness import RunningServer
from tests.support.login_world import World, logged_in_cookie
from tests.support.round_trip import (
    RoundTrip,
    error_body,
    output,
    point_default_version_at,
    wire_stubs,
)

KNOWLEDGE_BASES = "/api/v1/admin/knowledge-bases"
DOCUMENTS = "/api/v1/admin/documents"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
MIN_SCORE = 0.3
NEW_CHUNKING = {"strategy": "structure_first", "max_tokens": 256, "overlap_tokens": 32}


def _headers(server: RunningServer, token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or server.admin_token}"}


def _patch(
    server: RunningServer,
    knowledge_base_id: object,
    body: Mapping[str, object],
    token: str | None = None,
) -> httpx.Response:
    return httpx.patch(
        f"{server.base_url}{KNOWLEDGE_BASES}/{knowledge_base_id}",
        json=body,
        headers=_headers(server, token),
    )


def _get(server: RunningServer, path: str) -> httpx.Response:
    return httpx.get(server.base_url + path, headers=_headers(server))


def _create(server: RunningServer, body: Mapping[str, object]) -> httpx.Response:
    response = httpx.post(server.base_url + KNOWLEDGE_BASES, json=body, headers=_headers(server))
    assert response.status_code == 201, response.text
    return response


def _detail(server: RunningServer, knowledge_base_id: object) -> httpx.Response:
    response = _get(server, f"{KNOWLEDGE_BASES}/{knowledge_base_id}")
    assert response.status_code == 200
    return response


def _problem_code(response: httpx.Response) -> str:
    assert response.headers["content-type"].startswith("application/problem+json")
    code: str = response.json()["code"]
    return code


def _default_id(server: RunningServer) -> str:
    listed = _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]
    default_id: str = next(item["id"] for item in listed if item["is_default"])
    return default_id


def test_수정은_200과_고친_뒤의_전체_응답을_내고_조회와_같다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사", "description": "휴가와 근태"}).json()

    response = _patch(server, created["id"], {"description": "휴가, 근태, 복지"})

    assert response.status_code == 200
    updated = response.json()
    assert set(updated) == set(created)
    assert updated["description"] == "휴가, 근태, 복지"
    assert updated == _detail(server, created["id"]).json()


def test_보낸_칸만_고치고_보내지_않은_칸은_그대로_둔다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(
        server, {"name": "인사", "description": "휴가와 근태", "min_score": MIN_SCORE}
    ).json()

    updated = _patch(server, created["id"], {"description": "바뀐 설명"}).json()

    assert (updated["name"], updated["description"]) == ("인사", "바뀐 설명")
    assert updated["settings"] == created["settings"]
    assert updated["index_versions"] == created["index_versions"]


def test_최소_점수는_null을_보내면_비우고_보내지_않으면_그대로_둔다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사", "min_score": MIN_SCORE}).json()

    kept = _patch(server, created["id"], {"description": "그대로"}).json()
    cleared = _patch(server, created["id"], {"min_score": None}).json()

    assert kept["settings"]["min_score"] == MIN_SCORE
    assert cleared["settings"]["min_score"] is None
    assert cleared["search_blocked"] is False


def test_이름을_고쳐도_UUID와_주소가_그대로이고_목록에_새_이름으로_보인다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()

    updated = _patch(server, created["id"], {"name": "  인사   규정 "}).json()

    assert updated["id"] == created["id"]
    assert updated["name"] == "인사 규정"
    listed = _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]
    assert {item["id"]: item["name"] for item in listed}[created["id"]] == "인사 규정"


def test_다른_지식베이스가_쓰는_이름이면_409이고_아무것도_고치지_않는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    _create(server, {"name": "인사"})
    other = _create(server, {"name": "개발", "description": "개발 문서"}).json()

    response = _patch(server, other["id"], {"name": "인사", "description": "바뀐 설명"})

    assert response.status_code == 409
    assert _problem_code(response) == "knowledge_base_name_taken"
    after = _detail(server, other["id"]).json()
    assert (after["name"], after["description"]) == ("개발", "개발 문서")


def test_없는_지식베이스는_404이고_UUID가_아니면_422다(round_trip: RoundTrip) -> None:
    server = round_trip.server

    missing = _patch(server, uuid4(), {"description": "x"})
    malformed = _patch(server, "default", {"description": "x"})

    assert missing.status_code == 404
    assert _problem_code(missing) == "knowledge_base_not_found"
    assert malformed.status_code == 422
    assert _problem_code(malformed) == "validation_error"


def test_범위를_벗어난_값은_422이고_그_칸을_가리킨다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()
    cases: list[tuple[dict[str, object], list[str | int]]] = [
        (
            {"chunking": {"strategy": "structure_first", "max_tokens": 63, "overlap_tokens": 0}},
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
        ({"name": "   "}, ["body", "name"]),
    ]
    for body, location in cases:
        response = _patch(server, created["id"], body)

        assert response.status_code == 422, body
        assert _problem_code(response) == "validation_error", body
        assert response.json()["errors"][0]["loc"] == location, body


def test_청킹을_고치면_재색인이_필요해지고_현재_버전은_그대로다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()

    updated = _patch(server, created["id"], {"chunking": NEW_CHUNKING}).json()

    assert updated["settings"]["chunking"] == NEW_CHUNKING
    assert updated["reindex_needed"] is True
    assert updated["reindex_reasons"] == ["chunking_settings_changed"]
    assert updated["current_index_version"] == created["current_index_version"]
    assert updated["building"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"name": "새 이름"},
        {"description": "새 설명"},
        {"min_score": MIN_SCORE},
        {"reranker_enabled": False},
        {"llm_export_allowed": True},
    ],
)
def test_청킹_밖의_칸을_고치면_재색인_없이_바로_반영된다(
    round_trip: RoundTrip, body: dict[str, object]
) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()

    updated = _patch(server, created["id"], body).json()

    assert updated["reindex_needed"] is False
    assert updated["current_index_version"] == created["current_index_version"]


async def test_청킹을_고친_뒤에도_재색인이_끝날_때까지_옛_색인으로_검색이_계속된다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    await round_trip.ingest(*휴가)
    await round_trip.work()
    default_id = _default_id(server)
    before = output(await round_trip.search("연차휴가"))

    updated = _patch(server, default_id, {"chunking": NEW_CHUNKING})

    assert updated.status_code == 200
    assert updated.json()["reindex_needed"] is True
    after = output(await round_trip.search("연차휴가"))
    assert [result.text for result in after.results] == [result.text for result in before.results]
    assert after.results != []


def test_리랭커를_끄면서_최소_점수를_비우는_한_요청은_받고_주소와_모델을_비운다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사", "min_score": MIN_SCORE}).json()

    updated = _patch(server, created["id"], {"reranker_enabled": False, "min_score": None})

    assert updated.status_code == 200
    settings = updated.json()["settings"]
    assert (settings["reranker_enabled"], settings["min_score"]) == (False, None)
    assert (settings["reranker_endpoint"], settings["reranker_model"]) == (None, None)


def test_최소_점수가_남았는데_리랭커만_끄면_422_min_score_requires_reranker다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사", "min_score": MIN_SCORE}).json()

    response = _patch(server, created["id"], {"reranker_enabled": False})

    assert response.status_code == 422
    assert _problem_code(response) == "min_score_requires_reranker"
    settings = _detail(server, created["id"]).json()["settings"]
    assert (settings["reranker_enabled"], settings["min_score"]) == (True, MIN_SCORE)


def test_리랭커를_다시_켜면_서버의_주소와_모델을_적는다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사", "reranker_enabled": False}).json()
    assert created["settings"]["reranker_endpoint"] is None

    settings = _patch(server, created["id"], {"reranker_enabled": True}).json()["settings"]

    assert settings["reranker_enabled"] is True
    assert settings["reranker_endpoint"] is not None
    assert settings["reranker_model"] == server.settings.default_reranker_model


def test_두_요청이_같은_지식베이스를_함께_고쳐도_둘_다_200이고_저장된_값이_온전하다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()
    first = {"description": "앞", "min_score": 0.2}
    second = {"description": "뒤", "min_score": 0.8}

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_patch, server, created["id"], body) for body in (first, second)]
        responses = [future.result() for future in futures]

    assert [response.status_code for response in responses] == [200, 200]
    settings = _detail(server, created["id"]).json()["settings"]
    stored = _detail(server, created["id"]).json()
    assert (stored["description"], settings["min_score"]) in {("앞", 0.2), ("뒤", 0.8)}


async def test_기본_지식베이스의_이름을_고쳐도_지식베이스를_적지_않은_검색이_기본으로_간다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    await round_trip.ingest(*휴가)
    await round_trip.work()
    default_id = _default_id(server)

    updated = _patch(server, default_id, {"name": "전사 공통"}).json()
    found = output(await round_trip.search("연차휴가"))

    assert (updated["id"], updated["name"], updated["is_default"]) == (
        default_id,
        "전사 공통",
        True,
    )
    assert (found.knowledge_base, str(found.knowledge_base_id)) == ("전사 공통", default_id)
    assert found.results != []


async def test_이름을_고친_뒤_문서_응답의_색인_줄이_같은_knowledge_base_id를_싣는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    ingested = (await round_trip.ingest(*휴가)).json()
    await round_trip.work()
    default_id = _default_id(server)

    _patch(server, default_id, {"name": "전사 공통"})

    body = _get(server, f"{DOCUMENTS}/{ingested['document_id']}").json()
    assert [(i["knowledge_base_id"], i["knowledge_base"]) for i in body["indexes"]] == [
        (default_id, "전사 공통")
    ]


def test_LLM으로_내보내기_허용을_켜면_목록과_상세에_보이고_다른_지식베이스는_그대로다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()

    allowed = _patch(server, created["id"], {"llm_export_allowed": True})
    kept = _patch(server, created["id"], {"description": "그대로"}).json()

    assert allowed.status_code == 200
    assert allowed.json() == created | {"llm_export_allowed": True}
    assert kept["llm_export_allowed"] is True
    listed = _get(server, KNOWLEDGE_BASES).json()["knowledge_bases"]
    assert {item["name"]: item["llm_export_allowed"] for item in listed} == {
        "default": False,
        "인사": True,
    }
    assert _detail(server, created["id"]).json()["llm_export_allowed"] is True


def test_LLM으로_내보내기_허용은_관리자와_시스템_관리자가_화면에서_바꿀_수_있다(
    world: World,
) -> None:
    default_id = _default_id(world.server)
    for name, wanted in (("bob", True), ("alice", False)):
        response = httpx.patch(
            f"{world.server.base_url}{KNOWLEDGE_BASES}/{default_id}",
            json={"llm_export_allowed": wanted},
            headers=logged_in_cookie(world, name),
        )

        assert response.status_code == 200, (name, response.text)
        assert response.json()["llm_export_allowed"] is wanted, name


def test_관리자가_아니면_거부한다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, {"name": "인사"}).json()

    without_token = httpx.patch(
        f"{server.base_url}{KNOWLEDGE_BASES}/{created['id']}", json={"description": "x"}
    )
    wrong_token = _patch(server, created["id"], {"description": "x"}, token="wrong-token")

    assert without_token.status_code == 401
    assert wrong_token.status_code == 401
    assert _detail(server, created["id"]).json()["description"] == ""


async def test_리더_토큰은_403이다(round_trip: RoundTrip) -> None:
    reader = await round_trip.issue_reader("default")

    response = _patch(round_trip.server, _default_id(round_trip.server), {"name": "x"}, reader)

    assert response.status_code == 403


class TestWithoutRerankerServer:
    """리랭커 주소 없이 띄운 서버. 서버가 읽는 설정에 리랭커 주소가 없는 설치다."""

    @pytest.fixture
    def server(self, run_server: Callable[..., RunningServer]) -> RunningServer:
        # 서버를 띄우는 길이 이벤트 루프를 돌리므로 동기 픽스처에서 띄운다.
        return run_server(default_reranker_url=None)

    def test_리랭커를_켜거나_최소_점수를_두거나_고치면_422_reranker_not_installed다(
        self, server: RunningServer
    ) -> None:
        created = _create(server, {"name": "인사"}).json()
        for body in (
            {"reranker_enabled": True},
            {"min_score": MIN_SCORE},
            {"reranker_enabled": True, "min_score": MIN_SCORE},
        ):
            response = _patch(server, created["id"], body)

            assert response.status_code == 422, body
            assert _problem_code(response) == "reranker_not_installed", body
        settings = _detail(server, created["id"]).json()["settings"]
        assert (settings["reranker_enabled"], settings["min_score"]) == (False, None)

    def test_값을_비우거나_이름만_고치는_요청은_받는다(self, server: RunningServer) -> None:
        created = _create(server, {"name": "인사"}).json()

        renamed = _patch(server, created["id"], {"name": "개발", "min_score": None})
        turned_off = _patch(server, created["id"], {"reranker_enabled": False})

        assert renamed.status_code == 200
        assert renamed.json()["name"] == "개발"
        assert turned_off.status_code == 200

    async def test_최소_점수가_남은_지식베이스는_값을_비우면_검색이_돌아온다(
        self, server: RunningServer
    ) -> None:
        with wire_stubs(server) as round_trip:
            created = _create(server, {"name": "인사"}).json()
            point_default_version_at(server, round_trip.embedding_endpoint)
            round_trip.point_knowledge_bases_at_stub()
            # 리랭커가 없는데 최소 점수가 남은 상태는 API로 만들 수 없어 데이터베이스에 직접 쓴다.
            with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
                connection.execute(
                    "UPDATE knowledge_bases SET min_score = %s WHERE id = %s",
                    [MIN_SCORE, UUID(str(created["id"]))],
                )
            blocked = error_body(await round_trip.search("연차휴가", knowledge_base=created["id"]))
            assert blocked["code"] == "search_unavailable"
            assert _detail(server, created["id"]).json()["search_blocked"] is True

            renamed = _patch(server, created["id"], {"name": "인사 규정"})
            cleared = _patch(server, created["id"], {"min_score": None})
            result = await round_trip.search("연차휴가", knowledge_base=created["id"])
            assert result.is_error is not True, result.content
            found = output(result)

        assert renamed.status_code == 200
        assert renamed.json()["search_blocked"] is True
        assert cleared.status_code == 200
        assert cleared.json()["search_blocked"] is False
        assert found.results == []
