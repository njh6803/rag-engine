"""그룹 관리 API(group-kb 명세 "관리 API", 스토리 2~14, 68, 티켓 05).

`GET/POST /api/v1/admin/groups`와 `GET/PATCH/DELETE .../{group_id}`를 실제 uvicorn 서버로 부른다.
성공은 201(생성), 200(조회와 수정), 204(삭제)이고 실패는 `application/problem+json`이다. 둘째 그룹은
이 API로 만든다.
"""

import unicodedata
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from tests.harness import RunningServer
from tests.support.round_trip import RoundTrip

GROUPS = "/api/v1/admin/groups"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")


def _headers(server: RunningServer, token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or server.admin_token}"}


def _create(server: RunningServer, name: str, description: str | None = None) -> httpx.Response:
    body = {"name": name} if description is None else {"name": name, "description": description}
    return httpx.post(server.base_url + GROUPS, json=body, headers=_headers(server))


def _get(server: RunningServer, group_id: object) -> httpx.Response:
    return httpx.get(f"{server.base_url}{GROUPS}/{group_id}", headers=_headers(server))


def _delete(server: RunningServer, group_id: object) -> httpx.Response:
    return httpx.delete(f"{server.base_url}{GROUPS}/{group_id}", headers=_headers(server))


def _listed(server: RunningServer) -> dict[str, dict[str, object]]:
    response = httpx.get(server.base_url + GROUPS, headers=_headers(server))
    assert response.status_code == 200
    return {item["name"]: item for item in response.json()["groups"]}


def test_생성은_201과_전체_응답을_내고_기본_그룹이_아니다(round_trip: RoundTrip) -> None:
    server = round_trip.server

    response = _create(server, "인사 규정", "휴가와 근태")

    assert response.status_code == 201
    created = response.json()
    assert set(created) == {
        "id",
        "name",
        "description",
        "is_default",
        "knowledge_bases",
        "document_count",
        "source_count",
        "deleted_document_count",
        "deleted_source_count",
        "retention_ends_at",
    }
    assert created["name"] == "인사 규정"
    assert created["description"] == "휴가와 근태"
    assert created["is_default"] is False
    assert created["knowledge_bases"] == []
    assert (created["document_count"], created["source_count"]) == (0, 0)
    assert created["retention_ends_at"] is None
    assert _get(server, created["id"]).json() == created


def test_설명을_적지_않으면_빈_글자다(round_trip: RoundTrip) -> None:
    created = _create(round_trip.server, "설명 없음").json()

    assert created["description"] == ""


def test_수정은_보낸_칸만_고치고_200과_전체_응답을_낸다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, "인사", "옛 설명").json()

    response = httpx.patch(
        f"{server.base_url}{GROUPS}/{created['id']}",
        json={"name": "인사 규정"},
        headers=_headers(server),
    )

    assert response.status_code == 200
    assert response.json() == {**created, "name": "인사 규정"}
    cleared = httpx.patch(
        f"{server.base_url}{GROUPS}/{created['id']}",
        json={"description": ""},
        headers=_headers(server),
    ).json()
    assert (cleared["name"], cleared["description"]) == ("인사 규정", "")


def test_기본_그룹은_이름을_고쳐도_기본_표시가_남고_그룹을_적지_않은_수집이_거기_든다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    default_id = round_trip.group_id()

    renamed = httpx.patch(
        f"{server.base_url}{GROUPS}/{default_id}",
        json={"name": "전사 공통"},
        headers=_headers(server),
    ).json()

    assert renamed["is_default"] is True
    assert _listed(server)["전사 공통"]["is_default"] is True


async def test_그룹을_적지_않은_수집은_이름을_고친_기본_그룹에_든다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    httpx.patch(
        f"{server.base_url}{GROUPS}/{round_trip.group_id()}",
        json={"name": "전사 공통"},
        headers=_headers(server),
    )

    assert (await round_trip.ingest(*휴가)).status_code == 202

    assert _listed(server)["전사 공통"]["document_count"] == 1


def test_이름이_겹치면_409_group_name_taken이고_풀어_쓴_한글도_같은_이름이다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    assert _create(server, "인사 규정").status_code == 201

    same = _create(server, "인사 규정")
    decomposed = _create(server, unicodedata.normalize("NFD", "인사 규정"))

    for response in (same, decomposed):
        assert response.status_code == 409
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"] == "group_name_taken"


def test_다른_그룹의_이름으로_수정해도_409다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    _create(server, "인사")
    other = _create(server, "개발").json()

    response = httpx.patch(
        f"{server.base_url}{GROUPS}/{other['id']}", json={"name": "인사"}, headers=_headers(server)
    )

    assert response.status_code == 409
    assert response.json()["code"] == "group_name_taken"


def test_이름_규칙에_어긋나면_422이고_어긋난_칸이_실린다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    for name in ("", "가" * 51, "줄\n바꿈", str(uuid4())):
        response = _create(server, name)

        assert response.status_code == 422, name
        problem = response.json()
        assert problem["code"] == "validation_error"
        assert problem["errors"][0]["loc"] == ["body", "name"]
    too_long = _create(server, "경계", "가" * 501)
    assert too_long.status_code == 422
    assert too_long.json()["errors"][0]["loc"] == ["body", "description"]


def test_수정의_이름_규칙_위반도_422다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, "인사").json()

    response = httpx.patch(
        f"{server.base_url}{GROUPS}/{created['id']}", json={"name": "  "}, headers=_headers(server)
    )

    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "name"]


def test_UUID가_아닌_주소와_없는_UUID는_422와_404다(round_trip: RoundTrip) -> None:
    server = round_trip.server

    assert _get(server, "default").status_code == 422
    missing = _get(server, uuid4())
    assert missing.status_code == 404
    assert missing.json()["code"] == "group_not_found"
    patched = httpx.patch(
        f"{server.base_url}{GROUPS}/{uuid4()}", json={"name": "가"}, headers=_headers(server)
    )
    assert patched.status_code == 404
    assert _delete(server, uuid4()).status_code == 404


def test_빈_그룹의_삭제는_204이고_목록에서_사라진다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    created = _create(server, "임시").json()

    response = _delete(server, created["id"])

    assert response.status_code == 204
    assert "임시" not in _listed(server)
    assert _get(server, created["id"]).status_code == 404


def test_기본_그룹의_삭제는_409_group_protected다(round_trip: RoundTrip) -> None:
    response = _delete(round_trip.server, round_trip.group_id())

    assert response.status_code == 409
    assert response.json()["code"] == "group_protected"


async def test_문서가_남은_그룹의_삭제는_409_group_not_empty이고_남은_것의_수를_싣는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    team = _create(server, "팀A").json()
    assert (await round_trip.ingest(*휴가, fields={"group": team["id"]})).status_code == 202

    response = _delete(server, team["id"])

    assert response.status_code == 409
    problem = response.json()
    assert problem["code"] == "group_not_empty"
    assert problem["document_count"] == 1
    assert (problem["deleted_document_count"], problem["source_count"]) == (0, 0)
    assert (problem["deleted_source_count"], problem["retention_ends_at"]) == (0, None)
    assert _get(server, team["id"]).status_code == 200


async def test_임시_삭제한_문서만_남아도_거부하고_보관_기간이_끝나는_때를_싣는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    team = _create(server, "팀A").json()
    await round_trip.ingest(*휴가, fields={"group": team["id"]})
    before = datetime.now(UTC)
    assert (await round_trip.delete("규정.docx")).status_code == 204

    detail = _get(server, team["id"]).json()
    refused = _delete(server, team["id"]).json()

    retention_days = round_trip.server.settings.deleted_retention_days
    for body in (detail, refused):
        assert body["deleted_document_count"] == 1
        ends = datetime.fromisoformat(body["retention_ends_at"])
        assert before + timedelta(days=retention_days) <= ends
        assert ends <= datetime.now(UTC) + timedelta(days=retention_days)
    assert refused["code"] == "group_not_empty"
    assert detail["document_count"] == 0


def test_목록은_든_지식베이스의_UUID와_이름을_싣는다(round_trip: RoundTrip) -> None:
    server = round_trip.server

    default = _listed(server)["default"]

    assert default["knowledge_bases"] == [
        {"id": str(round_trip.knowledge_base_id()), "name": "default"}
    ]
    assert default["is_default"] is True


async def test_로그인하지_않은_요청은_401이고_읽기_토큰은_403이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    anonymous = httpx.post(server.base_url + GROUPS, json={"name": "가"})
    assert anonymous.status_code == 401

    reader = await round_trip.issue_reader()
    for response in (
        httpx.get(server.base_url + GROUPS, headers=_headers(server, reader)),
        httpx.post(server.base_url + GROUPS, json={"name": "가"}, headers=_headers(server, reader)),
        httpx.delete(f"{server.base_url}{GROUPS}/{uuid4()}", headers=_headers(server, reader)),
    ):
        assert response.status_code == 403


async def test_문서_목록은_그룹_UUID로_거르고_문서마다_group_id를_싣는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    team = _create(server, "팀A").json()
    await round_trip.ingest(*휴가, filename="a.docx", fields={"group": team["id"]})
    await round_trip.ingest("제2조 출장", "출장비는 실비로 정산한다.", filename="b.docx")

    filtered = httpx.get(
        server.base_url + "/api/v1/admin/documents",
        params={"group": team["id"]},
        headers=_headers(server),
    ).json()
    unfiltered = httpx.get(
        server.base_url + "/api/v1/admin/documents", headers=_headers(server)
    ).json()

    assert [(item["key"], item["group_id"], item["group"]) for item in filtered["documents"]] == [
        ("a.docx", team["id"], "팀A")
    ]
    assert filtered["total"] == 1
    assert unfiltered["total"] == 2
