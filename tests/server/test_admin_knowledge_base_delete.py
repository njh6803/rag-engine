"""지식베이스를 삭제하는 관리 API와 지식베이스 하나의 `reader_token_count`(group-kb 명세 "지식베이스
삭제"와 "관리 API", 티켓 10).

`DELETE /api/v1/admin/knowledge-bases/{knowledge_base_id}`를 실제 uvicorn 서버와 실제 작업자로
부른다. 삭제 직후(작업자가 돌기 전)에 조회와 검색이 `knowledge_base_not_found`이고 목록에서
사라지는지, 같은 이름으로 다시 만들 수 있는지, 기본 지식베이스와 없는 UUID와 UUID 모양이 아닌 값과
인증 없는 요청(401)과 리더 토큰(403)의 거부를 본다. 삭제한 지식베이스만 범위에 적은 토큰은 항목이
이름 없이 남고, 그 토큰의 지식베이스 목록 도구는 아무것도 내지 않고 검색은 거부되는지(삭제가 권한을
넓히지 않는다)도 본다.
"""

import httpx
from tests.harness import RunningServer
from tests.support.round_trip import (
    RoundTrip,
    error_body,
    knowledge_bases_output,
    output,
    point_default_version_at,
)

KNOWLEDGE_BASES = "/api/v1/admin/knowledge-bases"
GROUPS = "/api/v1/admin/groups"
TOKENS = "/api/v1/admin/tokens"
NO_SUCH_UUID = "018f0000-0000-7000-8000-000000000000"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")


def _headers(server: RunningServer, token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or server.admin_token}"}


def _add_group(server: RunningServer, name: str) -> str:
    response = httpx.post(server.base_url + GROUPS, json={"name": name}, headers=_headers(server))
    assert response.status_code == 201
    group_id: str = response.json()["id"]
    return group_id


def _create_knowledge_base(server: RunningServer, name: str) -> str:
    response = httpx.post(
        server.base_url + KNOWLEDGE_BASES,
        json={"name": name, "reranker_enabled": False},
        headers=_headers(server),
    )
    assert response.status_code == 201
    knowledge_base_id: str = response.json()["id"]
    return knowledge_base_id


def _delete(
    server: RunningServer, knowledge_base_id: str, token: str | None = None
) -> httpx.Response:
    return httpx.delete(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}",
        headers=_headers(server, token),
    )


def _get(server: RunningServer, knowledge_base_id: str) -> httpx.Response:
    return httpx.get(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}", headers=_headers(server)
    )


def _names(server: RunningServer) -> list[str]:
    response = httpx.get(server.base_url + KNOWLEDGE_BASES, headers=_headers(server))
    assert response.status_code == 200
    return [line["name"] for line in response.json()["knowledge_bases"]]


def _problem_code(response: httpx.Response) -> str:
    assert response.headers["content-type"].startswith("application/problem+json")
    code: str = response.json()["code"]
    return code


async def _prepare_knowledge_base(round_trip: RoundTrip, name: str, group_id: str) -> str:
    """새 지식베이스를 만들어 그룹을 넣고 색인을 마친다."""
    knowledge_base_id = _create_knowledge_base(round_trip.server, name)
    point_default_version_at(round_trip.server, round_trip.embedding_endpoint)
    round_trip.point_knowledge_bases_at_stub()
    await round_trip.work()
    response = httpx.put(
        round_trip.server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}/groups/{group_id}",
        headers=_headers(round_trip.server),
    )
    assert response.status_code == 204
    await round_trip.work()
    return knowledge_base_id


async def test_삭제하면_204이고_작업자가_돌기_전부터_조회와_검색이_못_찾고_목록에서_사라진다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    await round_trip.ingest(*휴가, fields={"group": group_id})
    await round_trip.work()
    knowledge_base_id = await _prepare_knowledge_base(round_trip, "사내", group_id)
    assert output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id)).results

    response = _delete(server, knowledge_base_id)

    assert response.status_code == 204
    assert response.content == b""
    missing = _get(server, knowledge_base_id)
    assert missing.status_code == 404
    assert _problem_code(missing) == "knowledge_base_not_found"
    gone = await round_trip.search("연차휴가", knowledge_base=knowledge_base_id)
    assert error_body(gone)["code"] == "knowledge_base_not_found"
    assert "사내" not in _names(server)
    # 같은 이름으로 바로 다시 만든다.
    assert _create_knowledge_base(server, "사내") != knowledge_base_id
    await round_trip.work()
    # 다른 지식베이스(기본)는 그대로다.
    assert "default" in _names(server)


async def test_기본_지식베이스는_409이고_남는다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    default_id = str(round_trip.knowledge_base_id())

    response = _delete(server, default_id)

    assert response.status_code == 409
    assert _problem_code(response) == "knowledge_base_protected"
    assert _get(server, default_id).status_code == 200


async def test_없는_지식베이스는_404이고_UUID_모양이_아닌_값은_422다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    knowledge_base_id = _create_knowledge_base(server, "사내")
    assert _delete(server, knowledge_base_id).status_code == 204

    again = _delete(server, knowledge_base_id)
    missing = _delete(server, NO_SUCH_UUID)
    bad = _delete(server, "default")

    assert again.status_code == 404
    assert _problem_code(again) == "knowledge_base_not_found"
    assert missing.status_code == 404
    assert _problem_code(missing) == "knowledge_base_not_found"
    assert bad.status_code == 422


async def test_인증_없는_요청은_401이고_리더_토큰은_403이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    knowledge_base_id = _create_knowledge_base(server, "사내")
    reader = await round_trip.issue_reader()

    anonymous = httpx.delete(server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}")
    forbidden = _delete(server, knowledge_base_id, reader)

    assert anonymous.status_code == 401
    assert forbidden.status_code == 403
    assert _get(server, knowledge_base_id).status_code == 200


def _reader_token_count(server: RunningServer, knowledge_base_id: str) -> int:
    response = _get(server, knowledge_base_id)
    assert response.status_code == 200
    count: int = response.json()["reader_token_count"]
    return count


async def test_지식베이스_하나의_응답은_범위에_적은_회수되지_않은_읽기_토큰의_수를_낸다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    knowledge_base_id = _create_knowledge_base(server, "사내")
    _create_knowledge_base(server, "사외")
    assert _reader_token_count(server, knowledge_base_id) == 0

    await round_trip.issue_reader("사내")
    await round_trip.issue_reader("사내", "사외")
    await round_trip.issue_reader("사외")
    await round_trip.issue_reader()  # 범위를 적지 않은 토큰은 세지 않는다.
    assert _reader_token_count(server, knowledge_base_id) == 2

    tokens = httpx.get(server.base_url + TOKENS, headers=_headers(server)).json()["tokens"]
    scoped = next(
        token for token in tokens if [base["name"] for base in token["knowledge_bases"]] == ["사내"]
    )
    revoked = httpx.delete(server.base_url + f"{TOKENS}/{scoped['id']}", headers=_headers(server))
    assert revoked.status_code == 204
    left = _reader_token_count(server, knowledge_base_id)
    assert left == 1, f"회수한 토큰을 뺀 수가 아니다({left})"


async def test_삭제한_지식베이스만_적은_토큰은_범위를_넓히지_않고_이름_없이_남는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    await round_trip.ingest(*휴가, fields={"group": group_id})
    await round_trip.work()
    knowledge_base_id = await _prepare_knowledge_base(round_trip, "사내", group_id)
    reader = await round_trip.issue_reader("사내")

    assert _delete(server, knowledge_base_id).status_code == 204
    await round_trip.work()

    tokens = httpx.get(server.base_url + TOKENS, headers=_headers(server)).json()["tokens"]
    scopes = [token["knowledge_bases"] for token in tokens if token["knowledge_bases"]]
    assert scopes == [[{"id": knowledge_base_id, "name": None}]]
    listed = knowledge_bases_output(await round_trip.list_knowledge_bases(token=reader))
    assert listed.knowledge_bases == []
    for arguments in ({}, {"knowledge_base": knowledge_base_id}):
        refused = await round_trip.search("연차휴가", token=reader, **arguments)
        assert error_body(refused)["code"] == "knowledge_base_not_found"
