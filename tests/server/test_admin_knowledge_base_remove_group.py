"""지식베이스에서 그룹을 빼는 관리 API(group-kb 명세 "관리 API", 스토리 22~24, 티켓 09).

`DELETE /api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}`를 실제 uvicorn 서버와
실제 작업자로 부른다. 뺀 직후(작업자가 돌기 전)에 그 그룹의 문서가 그 지식베이스의 검색에 나오지
않는지, 같은 그룹이 든 다른 지식베이스의 검색과 다른 그룹의 문서는 그대로인지, 지식베이스 화면의
수가 바로 줄었는지, 들지 않은 그룹을 빼도 204인지, 뺀 그룹을 다시 넣으면 검색이 바로 돌아오는지,
없는 지식베이스와 UUID 모양이 아닌 값, 인증 없는 요청(401)과 리더 토큰(403)의 거부를 본다.
"""

import httpx
from tests.harness import RunningServer
from tests.support.round_trip import RoundTrip, output, point_default_version_at

KNOWLEDGE_BASES = "/api/v1/admin/knowledge-bases"
GROUPS = "/api/v1/admin/groups"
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


def _put(server: RunningServer, knowledge_base_id: str, group_id: str) -> httpx.Response:
    return httpx.put(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}/groups/{group_id}",
        headers=_headers(server),
    )


def _delete(
    server: RunningServer, knowledge_base_id: str, group_id: str, token: str | None = None
) -> httpx.Response:
    return httpx.delete(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}/groups/{group_id}",
        headers=_headers(server, token),
    )


def _group_lines(server: RunningServer, knowledge_base_id: str) -> dict[str, tuple[int, int]]:
    """지식베이스 응답의 든 그룹마다 (문서 수, 조각 수)."""
    response = httpx.get(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}", headers=_headers(server)
    )
    assert response.status_code == 200
    return {
        line["id"]: (line["document_count"], line["chunk_count"])
        for line in response.json()["groups"]
    }


def _problem_code(response: httpx.Response) -> str:
    assert response.headers["content-type"].startswith("application/problem+json")
    code: str = response.json()["code"]
    return code


async def _prepare_knowledge_base(round_trip: RoundTrip, name: str, *groups: str) -> str:
    """새 지식베이스를 만들고 맞추기 작업이 벡터 색인을 만들게 한 뒤 그룹을 넣고 색인을 마친다."""
    knowledge_base_id = _create_knowledge_base(round_trip.server, name)
    point_default_version_at(round_trip.server, round_trip.embedding_endpoint)
    round_trip.point_knowledge_bases_at_stub()
    await round_trip.work()
    for group in groups:
        assert _put(round_trip.server, knowledge_base_id, group).status_code == 204
    await round_trip.work()
    return knowledge_base_id


async def test_빼면_204이고_작업자가_돌기_전에_그_문서가_검색에서_빠지고_수가_줄어든다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    removed = _add_group(server, "인사 규정")
    kept = _add_group(server, "출장 규정")
    await round_trip.ingest(*휴가, fields={"group": removed})
    await round_trip.ingest(*출장, filename="출장.docx", fields={"group": kept})
    await round_trip.work()
    knowledge_base_id = await _prepare_knowledge_base(round_trip, "사내", removed, kept)
    assert output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id)).results
    before = _group_lines(server, knowledge_base_id)
    assert before[removed][1] > 0

    response = _delete(server, knowledge_base_id, removed)

    # 작업자를 돌리지 않았다. 조각 행은 남아 있어도 검색에는 나오지 않는다.
    assert response.status_code == 204
    assert response.content == b""
    found = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))
    # 남은 그룹의 문서는 검색에 나오고, 뺀 그룹의 문서는 나오지 않는다.
    assert [result.text for result in found.results] == [출장[1]]
    after = _group_lines(server, knowledge_base_id)
    assert set(after) == {kept}
    assert after[kept] == before[kept]


async def test_뺀_그룹이_든_다른_지식베이스의_검색은_그대로다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    await round_trip.ingest(*휴가, fields={"group": group_id})
    await round_trip.work()
    first = await _prepare_knowledge_base(round_trip, "사내", group_id)
    second = await _prepare_knowledge_base(round_trip, "사외", group_id)

    assert _delete(server, first, group_id).status_code == 204
    await round_trip.work()

    gone = output(await round_trip.search("연차휴가", knowledge_base=first))
    stays = output(await round_trip.search("연차휴가", knowledge_base=second))
    assert [result.text for result in gone.results] == []
    assert [result.text for result in stays.results] == [휴가[1]]
    assert list(_group_lines(server, second)) == [group_id]


async def test_들지_않은_그룹이나_없는_그룹을_빼도_204이고_아무것도_바뀌지_않는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    member = _add_group(server, "인사 규정")
    stranger = _add_group(server, "출장 규정")
    await round_trip.ingest(*휴가, fields={"group": member})
    await round_trip.work()
    knowledge_base_id = await _prepare_knowledge_base(round_trip, "사내", member)
    before = _group_lines(server, knowledge_base_id)

    not_member = _delete(server, knowledge_base_id, stranger)
    no_such_group = _delete(server, knowledge_base_id, NO_SUCH_UUID)

    assert not_member.status_code == 204
    assert no_such_group.status_code == 204
    assert _group_lines(server, knowledge_base_id) == before
    found = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))
    assert [result.text for result in found.results] == [휴가[1]]


async def test_뺀_그룹을_다시_넣으면_자리를_비우기_전이든_뒤든_검색이_돌아온다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    await round_trip.ingest(*휴가, fields={"group": group_id})
    await round_trip.work()
    knowledge_base_id = await _prepare_knowledge_base(round_trip, "사내", group_id)

    assert _delete(server, knowledge_base_id, group_id).status_code == 204
    assert _put(server, knowledge_base_id, group_id).status_code == 204
    # 자리를 비우기 전에 다시 넣었으므로 남아 있던 조각이 바로 검색에 나온다.
    quick = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))
    assert [result.text for result in quick.results] == [휴가[1]]
    await round_trip.work()

    assert _delete(server, knowledge_base_id, group_id).status_code == 204
    await round_trip.work()
    assert _put(server, knowledge_base_id, group_id).status_code == 204
    await round_trip.work()
    late = output(await round_trip.search("연차휴가", knowledge_base=knowledge_base_id))
    assert [result.text for result in late.results] == [휴가[1]]


async def test_없는_지식베이스는_404이고_UUID_모양이_아닌_값은_422다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "사내")

    missing = _delete(server, NO_SUCH_UUID, group_id)
    bad_knowledge_base = _delete(server, "default", group_id)
    bad_group = _delete(server, knowledge_base_id, "인사 규정")

    assert missing.status_code == 404
    assert _problem_code(missing) == "knowledge_base_not_found"
    assert bad_knowledge_base.status_code == 422
    assert bad_group.status_code == 422


async def test_인증_없는_요청은_401이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "사내")
    assert _put(server, knowledge_base_id, group_id).status_code == 204

    response = httpx.delete(
        server.base_url + f"{KNOWLEDGE_BASES}/{knowledge_base_id}/groups/{group_id}"
    )

    assert response.status_code == 401
    assert list(_group_lines(server, knowledge_base_id)) == [group_id]


async def test_리더_토큰은_403이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    group_id = _add_group(server, "인사 규정")
    knowledge_base_id = _create_knowledge_base(server, "사내")
    assert _put(server, knowledge_base_id, group_id).status_code == 204
    reader = await round_trip.issue_reader("default")

    response = _delete(server, knowledge_base_id, group_id, token=reader)

    assert response.status_code == 403
    assert list(_group_lines(server, knowledge_base_id)) == [group_id]
