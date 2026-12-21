"""문서 하나의 조각 목록과 파싱 결과(명세 "화면이 쓰는 조회", admin 티켓 16).

실제 uvicorn 서버와 실제 작업자(한 번 돌기)를 쓰고 임베딩 서버만 스텁이다. 색인된 문서의 조각이
차례대로 나오고 `total`이 맞는 것, 조각의 근거 위치가 가리키는 블록이 파싱 결과에 있는 것,
`knowledge_base`를 비우면 그 문서의 그룹이 든 지식베이스 가운데 이름순 첫째를 보는 것, 임시 삭제한
문서의 조각 목록이 비는 것, 요청 로그에 조각과 파싱 결과의 글이 실리지 않는 것을 HTTP 응답과 로그로
판정한다.
"""

import time
from uuid import UUID, uuid4

import httpx
from tests.harness import LogCapture, RunningServer
from tests.support.round_trip import RoundTrip

DOCUMENTS = "/api/v1/admin/documents"
문단들 = tuple(f"{번호}번째 문단이다. " + "가나다라마바사 " * 200 for 번호 in range(1, 13))


def _get(server: RunningServer, path: str, **params: str | int | UUID) -> httpx.Response:
    return httpx.get(
        server.base_url + path,
        headers={"Authorization": f"Bearer {server.admin_token}"},
        params={name: str(value) for name, value in params.items()},
    )


async def _indexed_document(round_trip: RoundTrip, *paragraphs: str) -> str:
    """문서를 올리고 작업자를 한 번 돌려 색인을 마친 뒤 그 문서의 ID를 낸다."""
    ingested = (await round_trip.ingest("점검 매뉴얼", *(paragraphs or 문단들))).json()
    assert await round_trip.work() == 1
    return str(ingested["document_id"])


async def test_색인된_문서의_조각이_차례대로_나오고_total이_맞는다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)

    response = _get(round_trip.server, f"{DOCUMENTS}/{document_id}/chunks")

    assert response.status_code == 200
    body = response.json()
    chunks = body["chunks"]
    assert body["knowledge_base"] == "default"
    assert body["index_version"] == 1
    assert body["total"] == len(chunks) > 0
    assert [chunk["ordinal"] for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk["text"] and chunk["token_count"] > 0 and chunk["id"] for chunk in chunks)
    assert set(chunks[0]["location"]) == {"page", "section", "block_kind", "block_range"}


async def test_조각의_근거_위치가_가리키는_블록이_파싱_결과에_있다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)
    chunks = _get(round_trip.server, f"{DOCUMENTS}/{document_id}/chunks").json()["chunks"]

    response = _get(round_trip.server, f"{DOCUMENTS}/{document_id}/content")

    assert response.status_code == 200
    content = response.json()
    blocks = content["blocks"]
    assert content["total"] == len(blocks) == len(문단들) + 1
    assert [block["ordinal"] for block in blocks] == list(range(len(blocks)))
    assert (blocks[0]["kind"], blocks[0]["level"], blocks[0]["text"]) == (
        "heading",
        1,
        "점검 매뉴얼",
    )
    assert set(blocks[1]) == {"ordinal", "kind", "text", "level", "page"}
    ordinals = {block["ordinal"] for block in blocks}
    for chunk in chunks:
        first, last = chunk["location"]["block_range"]
        assert first <= last
        assert {first, last} <= ordinals


async def test_한도와_커서로_조각을_나눠_읽고_total은_그대로다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)
    server = round_trip.server
    whole = _get(server, f"{DOCUMENTS}/{document_id}/chunks").json()
    assert whole["total"] >= 3

    first = _get(server, f"{DOCUMENTS}/{document_id}/chunks", limit=2).json()
    second = _get(
        server,
        f"{DOCUMENTS}/{document_id}/chunks",
        limit=2,
        after=first["chunks"][-1]["ordinal"],
    ).json()

    assert [chunk["ordinal"] for chunk in first["chunks"]] == [0, 1]
    assert second["chunks"][0]["ordinal"] == 2
    assert first["total"] == second["total"] == whole["total"]
    assert (
        first["chunks"] + second["chunks"]
        == whole["chunks"][: len(first["chunks"]) + len(second["chunks"])]
    )


async def test_knowledge_base를_비우면_그룹이_든_지식베이스_가운데_이름순_첫째를_본다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.add_group_with_knowledge_base("팀B", "a-kb")
    await round_trip.link_group("default", "a-kb")
    # 그룹 넣기가 맞추기 작업을 넣으므로 문서 수를 세기 전에 그 작업을 마친다.
    await round_trip.work()
    document_id = await _indexed_document(round_trip)
    server = round_trip.server

    unnamed = _get(server, f"{DOCUMENTS}/{document_id}/chunks").json()
    default = _get(
        server,
        f"{DOCUMENTS}/{document_id}/chunks",
        knowledge_base=round_trip.knowledge_base_id("default"),
    ).json()

    assert unnamed["knowledge_base"] == "a-kb"
    assert default["knowledge_base"] == "default"
    assert unnamed["total"] > 0 and default["total"] > 0


async def test_그_문서의_그룹이_들지_않은_지식베이스나_없는_지식베이스는_404다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.add_group_with_knowledge_base("팀B", "b")
    document_id = await _indexed_document(round_trip)
    server = round_trip.server

    other = _get(
        server,
        f"{DOCUMENTS}/{document_id}/chunks",
        knowledge_base=round_trip.knowledge_base_id("b"),
    )
    missing = _get(server, f"{DOCUMENTS}/{document_id}/chunks", knowledge_base=uuid4())

    assert (other.status_code, other.json()["code"]) == (404, "knowledge_base_not_found")
    assert (missing.status_code, missing.json()["code"]) == (404, "knowledge_base_not_found")


async def test_knowledge_base에_이름을_적으면_422_validation_error다(
    round_trip: RoundTrip,
) -> None:
    document_id = await _indexed_document(round_trip)

    response = _get(
        round_trip.server, f"{DOCUMENTS}/{document_id}/chunks", knowledge_base="default"
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert [issue["loc"] for issue in body["errors"]] == [["query", "knowledge_base"]]


async def test_임시_삭제한_문서의_조각_목록은_비어_있다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)
    server = round_trip.server
    assert _get(server, f"{DOCUMENTS}/{document_id}/chunks").json()["total"] > 0

    deleted = await round_trip.delete("규정.docx")
    assert deleted.status_code == 204
    response = _get(server, f"{DOCUMENTS}/{document_id}/chunks")

    assert response.status_code == 200
    body = response.json()
    assert (body["chunks"], body["total"]) == ([], 0)


async def test_색인하기_전의_문서는_조각이_없고_파싱_결과도_비어_있다(
    round_trip: RoundTrip,
) -> None:
    ingested = (await round_trip.ingest("점검 매뉴얼", *문단들)).json()
    server = round_trip.server

    chunks = _get(server, f"{DOCUMENTS}/{ingested['document_id']}/chunks")
    content = _get(server, f"{DOCUMENTS}/{ingested['document_id']}/content")

    assert chunks.status_code == 200
    assert (chunks.json()["chunks"], chunks.json()["total"]) == ([], 0)
    assert content.status_code == 200
    assert (content.json()["blocks"], content.json()["total"]) == ([], 0)


async def test_start와_limit으로_파싱_결과를_나눠_읽고_total은_그대로다(
    round_trip: RoundTrip,
) -> None:
    document_id = await _indexed_document(round_trip)
    server = round_trip.server

    middle = _get(server, f"{DOCUMENTS}/{document_id}/content", start=2, limit=3).json()

    assert [block["ordinal"] for block in middle["blocks"]] == [2, 3, 4]
    assert middle["total"] == len(문단들) + 1
    past_end = _get(server, f"{DOCUMENTS}/{document_id}/content", start=100).json()
    assert (past_end["blocks"], past_end["total"]) == ([], len(문단들) + 1)


def test_없는_문서는_두_경로_모두_404다(server: RunningServer) -> None:
    missing = "0192b3a0-0000-7000-8000-000000000000"

    for tail in ("chunks", "content"):
        response = _get(server, f"{DOCUMENTS}/{missing}/{tail}")
        assert (response.status_code, response.json()["code"]) == (404, "document_not_found")


async def test_reader_토큰은_두_경로_모두_403이다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)
    reader = await round_trip.issue_reader()

    for tail in ("chunks", "content"):
        response = httpx.get(
            round_trip.server.base_url + f"{DOCUMENTS}/{document_id}/{tail}",
            headers={"Authorization": f"Bearer {reader}"},
        )
        assert response.status_code == 403
        assert response.json()["code"] == "forbidden"


async def test_임시_삭제한_문서도_파싱_결과는_읽는다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)
    server = round_trip.server
    deleted = await round_trip.delete("규정.docx")
    assert deleted.status_code == 204

    response = _get(server, f"{DOCUMENTS}/{document_id}/content")

    assert response.status_code == 200
    assert response.json()["total"] == len(문단들) + 1


async def test_블록_limit은_1에서_1000까지만_받는다(round_trip: RoundTrip) -> None:
    document_id = await _indexed_document(round_trip)
    server = round_trip.server

    top = _get(server, f"{DOCUMENTS}/{document_id}/content", limit=1000)
    over = _get(server, f"{DOCUMENTS}/{document_id}/content", limit=1001)
    zero = _get(server, f"{DOCUMENTS}/{document_id}/content", limit=0)

    assert top.status_code == 200
    assert (over.status_code, over.json()["code"]) == (422, "validation_error")
    assert (zero.status_code, zero.json()["code"]) == (422, "validation_error")


async def test_요청_로그에_조각과_파싱_결과의_글이_없고_경로의_틀만_남는다(
    round_trip: RoundTrip, log_capture: LogCapture
) -> None:
    document_id = await _indexed_document(round_trip, "비밀스러운 문단이다.")

    for tail in ("chunks", "content"):
        assert _get(round_trip.server, f"{DOCUMENTS}/{document_id}/{tail}").status_code == 200

    wanted = {
        "/api/v1/admin/documents/{document_id}/chunks",
        "/api/v1/admin/documents/{document_id}/content",
    }
    deadline = time.monotonic() + 10
    while not wanted <= {event["path"] for event in log_capture.events("http_request", count=1)}:
        assert time.monotonic() < deadline, "경로의 틀이 든 요청 로그가 오지 않았다"
        time.sleep(0.02)
    text = log_capture.text()
    assert "비밀스러운 문단" not in text
