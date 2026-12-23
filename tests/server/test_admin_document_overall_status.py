"""화면이 보이는 문서 상태와 문서 목록의 거르기(명세 "화면이 쓰는 조회", admin 티켓 08).

실제 uvicorn 서버와 실제 작업자(한 번 돌기)를 쓰고 임베딩 서버만 스텁이다. 문서를 올리고 작업자를
단계마다 멈춰 가며 `overall_status`가 바뀌는 것, 그 상태와 `q`로 거른 목록과 `total`, 실패한 버전의
오류 코드, 재색인으로 만드는 중인 버전이 상태를 바꾸지 않는 것, 요청 로그에 `q`의 값이 실리지 않는
것을 HTTP 응답과 로그로 판정한다.
"""

import httpx
from tests.harness import LogCapture, RunningServer
from tests.support.round_trip import RoundTrip

DOCUMENTS = "/api/v1/admin/documents"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = ("제2조 출장", "출장비는 실비로 정산한다.")


type Param = str | int | list[str]


def _get(server: RunningServer, path: str, **params: Param) -> httpx.Response:
    """`list`인 값은 같은 이름을 여러 번 적는다."""
    query = {
        name: [str(item) for item in (value if isinstance(value, list) else [value])]
        for name, value in params.items()
    }
    return httpx.get(
        server.base_url + path,
        headers={"Authorization": f"Bearer {server.admin_token}"},
        params=query,
    )


def _status_of(server: RunningServer, document_id: str) -> tuple[str, str | None]:
    body = _get(server, f"{DOCUMENTS}/{document_id}").json()
    return body["overall_status"], body["overall_error_code"]


def _listed(server: RunningServer, **params: Param) -> tuple[list[str], int]:
    """거른 목록의 키(최근 순)와 `total`."""
    response = _get(server, DOCUMENTS, **params)
    assert response.status_code == 200
    body = response.json()
    return [item["key"] for item in body["documents"]], body["total"]


async def test_작업자를_단계마다_멈추면_대기_수집_중_성공으로_바뀌고_목록이_따른다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    ingested = (await round_trip.ingest(*휴가)).json()
    document_id = ingested["document_id"]
    during: list[tuple[str, str | None]] = []
    during_list: list[tuple[list[str], int]] = []

    def while_embedding(_count: int) -> None:
        """작업자가 그 문서의 작업을 실행하는 동안(임베딩 요청을 받는 순간) 읽는다."""
        during.append(_status_of(server, document_id))
        during_list.append(_listed(server, overall_status="ingesting"))

    waiting = _status_of(server, document_id)
    waiting_list = _listed(server, overall_status="waiting")
    not_waiting = _listed(server, overall_status=["ingesting", "indexed"])
    round_trip.stub.on_embeddings = while_embedding
    assert await round_trip.work() == 1
    indexed = _status_of(server, document_id)

    assert waiting == ("waiting", None)
    assert waiting_list == (["규정.docx"], 1)
    assert not_waiting == ([], 0)
    assert during and set(during) == {("ingesting", None)}
    assert during_list[0] == (["규정.docx"], 1)
    assert indexed == ("indexed", None)
    assert _listed(server, overall_status="indexed") == (["규정.docx"], 1)
    assert _listed(server, overall_status=["waiting", "ingesting"]) == ([], 0)


async def test_상태를_여러_번_적으면_그_가운데_하나인_문서를_낸다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가, filename="휴가.docx")
    await round_trip.work()
    await round_trip.ingest(*출장, filename="출장.docx")

    both = _listed(round_trip.server, overall_status=["waiting", "indexed"])
    only_indexed = _listed(round_trip.server, overall_status="indexed")

    assert both == (["출장.docx", "휴가.docx"], 2)
    assert only_indexed == (["휴가.docx"], 1)


async def test_q는_제목이나_키의_일부로_대소문자를_가르지_않고_찾는다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가, filename="HR/Leave.docx")
    await round_trip.ingest(*출장, filename="총무/출장.docx")
    server = round_trip.server

    assert _listed(server, q="leave") == (["HR/Leave.docx"], 1)
    assert _listed(server, q="총무/") == (["총무/출장.docx"], 1)
    assert _listed(server, q="없는 글") == ([], 0)
    assert _listed(server, q="출장", overall_status="waiting") == (["총무/출장.docx"], 1)
    assert _listed(server, q="출장", overall_status="indexed") == ([], 0)


async def test_total은_한도와_커서를_보지_않고_걸러진_문서의_전체_수다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가, filename="휴가.docx")
    await round_trip.ingest(*출장, filename="출장.docx")
    server = round_trip.server

    first = _listed(server, limit=1)
    after = _get(server, DOCUMENTS, limit=1).json()["documents"][0]["id"]
    second = _listed(server, limit=1, after=after)

    assert first == (["출장.docx"], 2)
    assert second == (["휴가.docx"], 2)


async def test_색인이_실패한_버전이_있는_문서의_사유는_그_버전의_오류_코드다(
    round_trip: RoundTrip,
) -> None:
    ingested = (await round_trip.ingest(*휴가)).json()
    round_trip.stub.fail("/v1/embeddings", 400)
    await round_trip.work()

    document = _get(round_trip.server, f"{DOCUMENTS}/{ingested['document_id']}").json()

    (index,) = document["indexes"]
    assert index["status"] == "failed"
    assert document["overall_status"] == "failed"
    assert document["overall_error_code"] == index["error_code"]
    assert document["overall_error_code"] is not None
    assert _listed(round_trip.server, overall_status="failed") == (["규정.docx"], 1)


async def test_재색인으로_만드는_중인_버전이_있어도_성공한_문서의_상태는_그대로다(
    round_trip: RoundTrip,
) -> None:
    ingested = (await round_trip.ingest(*휴가)).json()
    await round_trip.work()
    round_trip.change_settings()
    started = await round_trip.reindex()
    assert started.status_code == 202

    document = _get(round_trip.server, f"{DOCUMENTS}/{ingested['document_id']}").json()

    assert {index["index_version"] for index in document["indexes"]} >= {"current", "building"}
    assert (document["overall_status"], document["overall_error_code"]) == ("indexed", None)
    assert _listed(round_trip.server, overall_status="indexed") == (["규정.docx"], 1)


async def test_그룹이_어느_지식베이스에도_들지_않은_문서는_지식베이스_없음이고_목록이_따른다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.add_group("무소속")
    group = str(round_trip.group_id("무소속"))
    ungrouped = (
        await round_trip.ingest(*휴가, filename="휴가.docx", fields={"group": group})
    ).json()
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()
    server = round_trip.server

    assert _status_of(server, ungrouped["document_id"]) == ("no_knowledge_base", None)
    assert _listed(server, overall_status="no_knowledge_base") == (["휴가.docx"], 1)
    assert _listed(server, overall_status="indexed") == (["출장.docx"], 1)
    assert _listed(server, overall_status=["no_knowledge_base", "indexed"])[1] == 2


def test_요청_로그에_q의_값이_없다(server: RunningServer, log_capture: LogCapture) -> None:
    response = _get(server, DOCUMENTS, q="비밀 검색어")

    assert response.status_code == 200
    log_capture.events("http_request", count=1)
    text = log_capture.text()
    for secret in ("비밀 검색어", "%EB%B9%84%EB%B0%80", server.admin_token):
        assert secret not in text
