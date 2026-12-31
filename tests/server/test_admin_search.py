"""검색 시험 `POST /api/v1/admin/search`(admin 티켓 14, 명세 "검색 시험", 스토리 56~58).

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 같은 질문을 검색 시험과 MCP `search`로 부르고
견준다. 임베딩 서버와 리랭커만 스텁이다.
"""

import os
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from tests.harness import LogCapture, RunningServer
from tests.support.round_trip import RoundTrip, output
from tools.run_checks import TEST_QDRANT_API_KEY_ENV

from rag_engine.server.admin_dashboard_api import DashboardResponse
from rag_engine.server.admin_search_api import SearchTestResult
from rag_engine.server.tool_models import SearchResult
from rag_engine.worker.assembly import run_once_with_settings

SEARCH: Final = "/api/v1/admin/search"
DASHBOARD: Final = "/api/v1/admin/dashboard"
KNOWLEDGE_BASES: Final = "/api/v1/admin/knowledge-bases"
SOME_ID: Final = str(UUID(int=1))
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = ("제2조 출장", "출장비는 실비로 정산한다.")
_WAIT_SECONDS: Final = 10.0


def _post(
    server: RunningServer, body: Mapping[str, object], token: str | None = None
) -> httpx.Response:
    return httpx.post(
        server.base_url + SEARCH,
        json=body,
        headers={"Authorization": f"Bearer {token or server.admin_token}"},
    )


def _default_knowledge_base_id(server: RunningServer) -> str:
    """기본 지식베이스의 UUID. 검색 시험은 지식베이스를 UUID로만 받는다."""
    response = httpx.get(
        server.base_url + KNOWLEDGE_BASES, headers={"Authorization": f"Bearer {server.admin_token}"}
    )
    (found,) = [item["id"] for item in response.json()["knowledge_bases"] if item["is_default"]]
    identifier: str = found
    return identifier


def _ask(server: RunningServer, query: str, **fields: object) -> httpx.Response:
    return _post(
        server, {"query": query, "knowledge_base": _default_knowledge_base_id(server), **fields}
    )


def _wait_for_request_lines(
    log_capture: LogCapture, responses: Sequence[httpx.Response], seconds: float
) -> None:
    """응답마다 `X-Request-Id`가 같은 `http_request` 줄이 남을 때까지 기다린다."""
    wanted = {response.headers["x-request-id"] for response in responses}
    deadline = time.monotonic() + seconds
    while True:
        seen = {line["request_id"] for line in log_capture.events("http_request", count=1)}
        if wanted <= seen:
            return
        assert time.monotonic() < deadline, f"요청 줄이 모자란다: {sorted(wanted - seen)}"
        time.sleep(0.02)


def _results(response: httpx.Response) -> list[SearchTestResult]:
    assert response.status_code == 200, response.text
    return [SearchTestResult.model_validate(item) for item in response.json()["results"]]


def _without_group(item: SearchTestResult) -> dict[str, object]:
    """MCP 결과 항목과 견주려고 검색 시험이 더한 두 칸을 뺀다."""
    return item.model_dump(exclude={"group_id", "group"})


async def test_같은_질문의_결과가_MCP_검색_도구와_차례와_점수까지_같다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()

    tried = _results(_ask(round_trip.server, "연차휴가"))
    searched = output(await round_trip.search("연차휴가")).results

    assert tried != []
    assert [_without_group(item) for item in tried] == [item.model_dump() for item in searched]


async def test_응답은_지식베이스의_UUID와_이름과_결과와_걸린_시간만_싣고_형식_버전은_싣지_않는다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    response = _ask(round_trip.server, "연차휴가")

    body = response.json()
    assert set(body) == {"knowledge_base_id", "knowledge_base", "results", "took_ms"}
    assert body["knowledge_base_id"] == str(round_trip.knowledge_base_id())
    assert body["knowledge_base"] == "default"
    assert body["took_ms"] > 0
    assert body["results"] != []
    assert all("format_version" not in item for item in body["results"])


async def test_결과_항목은_MCP_결과_항목의_칸에_그룹의_UUID와_이름을_더해_싣는다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.add_group("인사", "default")
    인사 = str(round_trip.group_id("인사"))
    await round_trip.ingest(*휴가, fields={"group": 인사})
    await round_trip.work()

    (item,) = _ask(round_trip.server, "연차휴가").json()["results"]

    assert set(item) == set(SearchResult.model_fields) | {"group_id", "group"}
    assert (item["group_id"], item["group"]) == (인사, "인사")
    # MCP 검색 도구의 결과에는 그룹을 싣지 않는다.
    (mcp_item,) = output(await round_trip.search("연차휴가")).results
    assert not {"group_id", "group"} & set(mcp_item.model_dump())


async def test_그룹을_주면_그_그룹의_문서에서만_찾고_결과마다_그_그룹을_싣는다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.add_group("인사", "default")
    인사 = str(round_trip.group_id("인사"))
    기본 = str(round_trip.group_id())
    await round_trip.ingest(*휴가, filename="휴가.docx", fields={"group": 인사})
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()

    everywhere = _results(_ask(round_trip.server, "연차휴가 출장"))
    only_personnel = _results(_ask(round_trip.server, "연차휴가 출장", groups=[인사]))
    only_default = _results(_ask(round_trip.server, "연차휴가 출장", groups=[기본]))
    both = _results(_ask(round_trip.server, "연차휴가 출장", groups=[인사, 기본]))

    assert {(str(item.group_id), item.group) for item in everywhere} == {
        (인사, "인사"),
        (기본, "default"),
    }
    assert {(str(item.group_id), item.group) for item in only_personnel} == {(인사, "인사")}
    assert {(str(item.group_id), item.group) for item in only_default} == {(기본, "default")}
    assert {item.chunk_id for item in both} == {item.chunk_id for item in everywhere}
    # 없는 UUID가 섞여도 있는 그룹의 결과는 그대로 나온다.
    with_unknown = _results(_ask(round_trip.server, "연차휴가 출장", groups=[인사, str(uuid4())]))
    assert {item.chunk_id for item in with_unknown} == {item.chunk_id for item in only_personnel}


async def test_그룹을_비우거나_안_주면_그_지식베이스의_모든_그룹에서_찾는다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.add_group("인사", "default")
    인사 = str(round_trip.group_id("인사"))
    await round_trip.ingest(*휴가, filename="휴가.docx", fields={"group": 인사})
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()

    unfiltered = _results(_ask(round_trip.server, "연차휴가 출장"))

    assert len(unfiltered) == 2
    assert _results(_ask(round_trip.server, "연차휴가 출장", groups=[])) == unfiltered
    assert _results(_ask(round_trip.server, "연차휴가 출장", groups=None)) == unfiltered


async def test_없는_그룹의_UUID는_오류_없이_빈_결과다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    assert _results(_ask(round_trip.server, "연차휴가", groups=[str(uuid4())])) == []


async def test_그룹을_UUID가_아닌_글로_주면_422이고_그_칸을_가리킨다(round_trip: RoundTrip) -> None:
    response = _ask(round_trip.server, "연차휴가", groups=["인사"])

    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "validation_error"
    assert [issue["loc"][:2] for issue in problem["errors"]] == [["body", "groups"]]


async def test_결과_수를_주면_그만큼만_낸다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()

    assert len(_results(_ask(round_trip.server, "연차휴가 출장", top_k=2))) == 2
    assert len(_results(_ask(round_trip.server, "연차휴가 출장", top_k=1))) == 1


async def test_갱신일_범위_밖의_문서는_결과에서_빠진다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    yesterday = (datetime.now(UTC) - timedelta(days=1)).isoformat()

    assert _results(_ask(round_trip.server, "연차휴가", updated_after=tomorrow)) == []
    assert _results(_ask(round_trip.server, "연차휴가", updated_before=yesterday)) == []
    assert _results(_ask(round_trip.server, "연차휴가", updated_after=yesterday)) != []


async def test_최소_점수보다_낮은_결과는_빠진다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    first = _results(_ask(round_trip.server, "연차휴가"))[0]

    kept = _results(_ask(round_trip.server, "연차휴가", min_score=first.score))
    dropped = _results(_ask(round_trip.server, "연차휴가", min_score=1.0))

    assert [item.chunk_id for item in kept] == [first.chunk_id]
    assert first.score < 1.0
    assert dropped == []


async def test_현재_버전이_없는_지식베이스는_빈_결과이고_목록의_현재_버전_칸이_비어_있다(
    round_trip: RoundTrip,
) -> None:
    round_trip.add_knowledge_base("새것")
    # 도우미가 적은 청킹 전략 이름은 목록이 버전의 요소를 계산할 때 모르는 이름이라 알려진 이름으로
    # 고친다.
    with psycopg.connect(round_trip.server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE knowledge_bases SET chunking_strategy = 'structure_first' WHERE name = '새것'"
        )

    new_id = str(round_trip.knowledge_base_id("새것"))

    response = _post(round_trip.server, {"query": "연차휴가", "knowledge_base": new_id})

    assert response.status_code == 200
    assert (response.json()["knowledge_base_id"], response.json()["knowledge_base"]) == (
        new_id,
        "새것",
    )
    assert response.json()["results"] == []
    listed = httpx.get(
        round_trip.server.base_url + "/api/v1/admin/knowledge-bases",
        headers=round_trip.auth(),
    ).json()["knowledge_bases"]
    assert {item["name"]: item["current_index_version"] is None for item in listed}["새것"]


async def test_없는_지식베이스의_UUID는_404_knowledge_base_not_found다(
    round_trip: RoundTrip,
) -> None:
    response = _post(round_trip.server, {"query": "연차휴가", "knowledge_base": str(uuid4())})

    assert response.status_code == 404
    assert response.json()["code"] == "knowledge_base_not_found"


async def test_지식베이스를_이름으로_적으면_422_validation_error이고_검색하지_않는다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    embedding_calls = round_trip.stub.count("/v1/embeddings")

    response = _post(round_trip.server, {"query": "연차휴가", "knowledge_base": "default"})

    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "validation_error"
    assert [issue["loc"] for issue in problem["errors"]] == [["body", "knowledge_base"]]
    assert round_trip.stub.count("/v1/embeddings") == embedding_calls


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"query": "", "knowledge_base": SOME_ID}, "query"),
        ({"query": "   ", "knowledge_base": SOME_ID}, "query"),
        ({"knowledge_base": SOME_ID}, "query"),
        ({"query": "연차휴가", "knowledge_base": ""}, "knowledge_base"),
        ({"query": "연차휴가", "knowledge_base": "default"}, "knowledge_base"),
        ({"query": "연차휴가"}, "knowledge_base"),
        ({"query": "연차휴가", "knowledge_base": SOME_ID, "top_k": 0}, "top_k"),
        ({"query": "연차휴가", "knowledge_base": SOME_ID, "top_k": 51}, "top_k"),
        ({"query": "연차휴가", "knowledge_base": SOME_ID, "min_score": 1.5}, "min_score"),
        ({"query": "연차휴가", "knowledge_base": SOME_ID, "min_score": -0.1}, "min_score"),
        (
            {"query": "연차휴가", "knowledge_base": SOME_ID, "updated_after": "2026-01-01T00:00"},
            "updated_after",
        ),
        (
            {"query": "연차휴가", "knowledge_base": SOME_ID, "updated_before": "어제"},
            "updated_before",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_틀린_칸은_422_validation_error이고_틀린_칸을_가리킨다(
    server: RunningServer, body: Mapping[str, object], field: str
) -> None:
    response = _post(server, body)

    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "validation_error"
    assert [issue["loc"][-1] for issue in problem["errors"]] == [field]


async def test_리랭커가_없는_지식베이스에_최소_점수를_주면_422다(round_trip: RoundTrip) -> None:
    round_trip.drop_reranker()

    response = _ask(round_trip.server, "연차휴가", min_score=0.5)

    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"][-1] == "min_score"


async def test_임베딩_서버에_닿지_못하면_503_search_unavailable이다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    round_trip.stub.fail("/v1/embeddings", 503)
    round_trip.stub.fail("/tokenize", 503)

    response = _ask(round_trip.server, "연차휴가")

    assert response.status_code == 503
    assert response.json()["code"] == "search_unavailable"


async def test_질의는_로그에도_오류_본문에도_남지_않고_지연만_남는다(
    round_trip: RoundTrip, log_capture: LogCapture
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    found = _ask(round_trip.server, "연차휴가")
    rejected = _ask(round_trip.server, "연차휴가", top_k=0)
    missing = _post(round_trip.server, {"query": "연차휴가", "knowledge_base": SOME_ID})
    # 질문 칸이 틀린 형식이면 검증 오류가 입력값을 되울릴 수 있다. 그 자리에도 질문이 없어야 한다.
    malformed = _post(round_trip.server, {"query": ["연차휴가"], "knowledge_base": SOME_ID})
    round_trip.stub.fail("/v1/embeddings", 503)
    round_trip.stub.fail("/tokenize", 503)
    unavailable = _ask(round_trip.server, "연차휴가")

    (searched,) = log_capture.events("search", count=1)
    assert {"embedding_ms", "sql_ms", "duration_ms"} <= set(searched)
    # 로그는 응답을 보낸 뒤에 찍힌다. 요청 다섯의 줄이 모두 남은 뒤에 본다(수로 기다리면 앞서
    # 문서를 올린 요청의 줄이 모자란 몫을 채워, 마지막 요청의 줄이 빠진 채 읽는다).
    _wait_for_request_lines(
        log_capture, (found, rejected, missing, malformed, unavailable), _WAIT_SECONDS
    )
    text = log_capture.text()
    for secret in ("연차휴가", "규정.docx", "제1조 휴가"):
        assert secret not in text
    # 성공한 응답은 결과 조각의 글을 싣는다. 거절하거나 실패한 응답 넷은 질의를 되울리지 않는다.
    assert found.status_code == 200
    assert [response.status_code for response in (rejected, missing, malformed, unavailable)] == [
        422,
        404,
        422,
        503,
    ]
    for response in (rejected, missing, malformed, unavailable):
        assert "연차휴가" not in response.text


async def test_검색_시험의_검색도_걸린_시간의_표에_적힌다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    assert _results(_ask(round_trip.server, "연차휴가")) != []

    deadline = time.monotonic() + _WAIT_SECONDS
    while True:
        body = DashboardResponse.model_validate(
            httpx.get(round_trip.server.base_url + DASHBOARD, headers=round_trip.auth()).json()
        )
        if body.search_latency.count == 1 or time.monotonic() > deadline:
            break
        time.sleep(0.05)
    assert body.search_latency.count == 1


async def test_읽기_토큰은_403이고_토큰_없는_요청은_401이다(round_trip: RoundTrip) -> None:
    reader = await round_trip.issue_reader()
    body = {"query": "연차휴가", "knowledge_base": str(round_trip.knowledge_base_id())}

    assert _post(round_trip.server, body, reader).status_code == 403
    assert httpx.post(round_trip.server.base_url + SEARCH, json=body).status_code == 401


@pytest.mark.parametrize(
    ("unready_round_trip", "detail"),
    [
        (
            {"qdrant_url": "http://127.0.0.1:1"},
            "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다",
        ),
        (
            {"qdrant_api_key": "wrong-key-sentinel"},
            "검색에 쓰는 Qdrant가 요청을 거절해 검색하지 못했다",
        ),
        ({}, "검색을 준비하는 중이다. 검색 사본을 다 채우면 검색된다"),
    ],
    ids=["닿지_못함", "키가_다름", "채우는_중"],
    indirect=["unready_round_trip"],
)
async def test_검색할_수_없는_까닭의_글은_주소와_키_없이_detail에만_실린다(
    unready_round_trip: RoundTrip, detail: str
) -> None:
    await unready_round_trip.ingest(*휴가)
    # 작업만 돌리고 사본을 채우지 않는다.
    await run_once_with_settings(unready_round_trip.server.settings)

    response = _ask(unready_round_trip.server, "연차휴가")

    assert response.status_code == 503
    assert (response.json()["code"], response.json()["detail"]) == ("search_unavailable", detail)
    settings = unready_round_trip.server.settings
    for secret in (
        settings.qdrant_url,
        "127.0.0.1",
        "wrong-key-sentinel",
        os.environ[TEST_QDRANT_API_KEY_ENV],
    ):
        assert secret not in response.text
