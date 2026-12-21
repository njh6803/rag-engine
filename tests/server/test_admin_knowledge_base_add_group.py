"""지식베이스에 그룹을 넣는 관리 API(group-kb 명세 "관리 API", 스토리 19~21, 티켓 08).

`PUT /api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}`를 실제 uvicorn 서버와
실제 작업자로 부른다. 넣은 직후 그 그룹의 문서가 "수집 중"이고 작업자가 돈 뒤 "성공"이며 새
지식베이스의 검색에 나오는지, 이미 든 그룹을 다시 넣어도 결과가 같은지, 없는 지식베이스와 없는
그룹과 UUID 모양이 아닌 값, 인증 없는 요청(401)과 리더 토큰(403)의 거부를 본다.
"""

import httpx
from tests.harness import RunningServer
from tests.support.round_trip import RoundTrip, output, point_default_version_at

KNOWLEDGE_BASES = "/api/v1/admin/knowledge-bases"
GROUPS = "/api/v1/admin/groups"
DOCUMENTS = "/api/v1/admin/documents"
NO_SUCH_UUID = "018f0000-0000-7000-8000-000000000000"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = ("제2조 출장", "출장비는 실비로 정산한다.")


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


def _put(
    server: RunningServer, knowledge_base_id: str, group_id: str, token: str | None = None
) -> httpx.Response:
    return httpx.put(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}/groups/{group_id}",
        headers=_headers(server, token),
    )


def _group_ids(server: RunningServer, knowledge_base_id: str) -> list[str]:
    response = httpx.get(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}", headers=_headers(server)
    )
    assert response.status_code == 200
    return [line["id"] for line in response.json()["groups"]]


def _status_of(server: RunningServer, document_id: str) -> str:
    response = httpx.get(server.base_url + f"{DOCUMENTS}/{document_id}", headers=_headers(server))
    status: str = response.json()["overall_status"]
    return status


def _problem_code(response: httpx.Response) -> str:
    assert response.headers["content-type"].startswith("application/problem+json")
    code: str = response.json()["code"]
    return code


async def _prepare_new_knowledge_base(round_trip: RoundTrip, name: str) -> str:
    """새 지식베이스를 만들고 맞추기 작업이 벡터 색인을 만들게 한다."""
    knowledge_base_id = _create_knowledge_base(round_trip.server, name)
    point_default_version_at(round_trip.server, round_trip.embedding_endpoint)
    round_trip.point_knowledge_bases_at_stub()
    await round_trip.work()
    return knowledge_base_id


async def test_넣으면_204이고_문서는_수집_중으로_보이다가_작업자가_돈_뒤_성공이_되어_검색에_나온다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    ingested = (await round_trip.ingest(*휴가, fields={"group": group_id})).json()
    await round_trip.work()
    document_id = ingested["document_id"]
    knowledge_base_id = await _prepare_new_knowledge_base(round_trip, "인사")

    response = _put(server, knowledge_base_id, group_id)

    assert response.status_code == 204
    assert response.content == b""
    assert _group_ids(server, knowledge_base_id) == [group_id]
    assert _status_of(server, document_id) == "ingesting"
    await round_trip.work()
    assert _status_of(server, document_id) == "indexed"
    found = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))
    assert [result.text for result in found.results] == [휴가[1]]


async def test_넣어도_다른_그룹의_문서와_기본_지식베이스의_검색은_그대로다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    await round_trip.ingest(*휴가)
    await round_trip.work()
    group_id = _add_group(server, "출장 규정")
    ingested = (
        await round_trip.ingest(*출장, filename="출장.docx", fields={"group": group_id})
    ).json()
    await round_trip.work()
    knowledge_base_id = await _prepare_new_knowledge_base(round_trip, "출장")
    before = output(await round_trip.search("연차휴가"))

    assert _put(server, knowledge_base_id, group_id).status_code == 204
    await round_trip.work()

    after = output(await round_trip.search("연차휴가"))
    assert [result.text for result in before.results] == [휴가[1]]
    assert [result.text for result in after.results] == [result.text for result in before.results]
    assert _status_of(server, ingested["document_id"]) == "indexed"


async def test_이미_든_그룹을_다시_넣어도_204이고_소속도_검색_결과도_같다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    await round_trip.ingest(*휴가, fields={"group": group_id})
    await round_trip.work()
    knowledge_base_id = await _prepare_new_knowledge_base(round_trip, "인사")
    assert _put(server, knowledge_base_id, group_id).status_code == 204
    await round_trip.work()
    first = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))

    again = _put(server, knowledge_base_id, group_id)
    await round_trip.work()

    assert again.status_code == 204
    assert _group_ids(server, knowledge_base_id) == [group_id]
    second = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))
    assert [result.text for result in second.results] == [result.text for result in first.results]


async def test_없는_지식베이스는_404이고_없는_그룹도_404다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "인사")

    no_knowledge_base = _put(server, NO_SUCH_UUID, group_id)
    no_group = _put(server, knowledge_base_id, NO_SUCH_UUID)

    assert no_knowledge_base.status_code == 404
    assert _problem_code(no_knowledge_base) == "knowledge_base_not_found"
    assert no_group.status_code == 404
    assert _problem_code(no_group) == "group_not_found"
    assert _group_ids(server, knowledge_base_id) == []


async def test_UUID_모양이_아닌_값은_422다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "인사")

    bad_knowledge_base = _put(server, "default", group_id)
    bad_group = _put(server, knowledge_base_id, "인사 규정")

    assert bad_knowledge_base.status_code == 422
    assert bad_group.status_code == 422
    assert _group_ids(server, knowledge_base_id) == []


async def test_인증_없는_요청은_401이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "인사")

    response = httpx.put(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}/groups/{group_id}"
    )

    assert response.status_code == 401
    assert _group_ids(server, knowledge_base_id) == []


async def test_리더_토큰은_403이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "인사")
    reader = await round_trip.issue_reader("default")

    response = _put(server, knowledge_base_id, group_id, token=reader)

    assert response.status_code == 403
    assert _group_ids(server, knowledge_base_id) == []
