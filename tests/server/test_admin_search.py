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
from psycopg import sql
from tests.harness import LogCapture, RunningServer
from tests.support.round_trip import RoundTrip, output
from tools.run_checks import TEST_QDRANT_API_KEY_ENV

from rag_engine.adapters.postgres.database_url import database_name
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
    assert "access_groups" not in item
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


# 검색하지 못한 까닭을 화면이 가르는 `cause`(qdrant-search 티켓 21, 명세 "관리 API"). 값은 넷이고 그
# 밖의 까닭이면 칸이 없다.

_QDRANT_UNREACHABLE_DETAIL: Final = "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다"
_QDRANT_REFUSED_DETAIL: Final = "검색에 쓰는 Qdrant가 요청을 거절해 검색하지 못했다"
_FILLING_DETAIL: Final = "검색을 준비하는 중이다. 검색 사본을 다 채우면 검색된다"
_MODEL_CHANGED_DETAIL: Final = (
    "임베딩 모델이 바뀌어 지금 색인으로는 검색할 수 없다. 재색인이 끝나면 검색된다"
)
_NO_CAUSE: Final = "칸 없음"


def _set_knowledge_base(server: RunningServer, column: str, value: object) -> None:
    """설정이 바뀐 것처럼 지식베이스 행의 칸 하나를 고친다. 임베딩 모델과 차원은 `migrate`가 이
    행에 적는다."""
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("UPDATE knowledge_bases SET {} = %s").format(sql.Identifier(column)), [value]
        )


def _cause_and_detail(response: httpx.Response) -> tuple[object, object]:
    """503 `search_unavailable`의 `cause`와 `detail`. `cause`가 없으면 `_NO_CAUSE`다(`null`과
    가른다)."""
    assert response.status_code == 503, response.text
    body: dict[str, object] = response.json()
    assert body["code"] == "search_unavailable"
    return body.get("cause", _NO_CAUSE), body["detail"]


@pytest.mark.parametrize(
    ("unready_round_trip", "cause", "detail"),
    [
        ({"qdrant_url": "http://127.0.0.1:1"}, "qdrant_unreachable", _QDRANT_UNREACHABLE_DETAIL),
        ({"qdrant_api_key": "wrong-key-sentinel"}, "qdrant_refused", _QDRANT_REFUSED_DETAIL),
        ({}, "search_copy_filling", _FILLING_DETAIL),
    ],
    ids=["닿지_못함", "키가_다름", "채우는_중"],
    indirect=["unready_round_trip"],
)
async def test_검색_사본에_물을_수_없으면_cause가_까닭을_가른다(
    unready_round_trip: RoundTrip, cause: str, detail: str
) -> None:
    await unready_round_trip.ingest(*휴가)
    # 작업만 돌리고 사본을 채우지 않는다.
    await run_once_with_settings(unready_round_trip.server.settings)

    assert _cause_and_detail(_ask(unready_round_trip.server, "연차휴가")) == (cause, detail)


async def test_모델_이름이_바뀌어_임베딩하지_못하면_embedding_model_changed다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    round_trip.stub.model_id = "other/model"
    _set_knowledge_base(round_trip.server, "embedding_model", "other/model")

    answered = _cause_and_detail(_ask(round_trip.server, "연차휴가"))

    assert answered == ("embedding_model_changed", _MODEL_CHANGED_DETAIL)


async def test_차원이_바뀌고_받은_벡터의_길이가_다르면_embedding_model_changed다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    round_trip.stub.dimensions = 8
    _set_knowledge_base(round_trip.server, "embedding_dimensions", 8)

    answered = _cause_and_detail(_ask(round_trip.server, "연차휴가"))

    assert answered == ("embedding_model_changed", _MODEL_CHANGED_DETAIL)


@pytest.mark.parametrize("new_dimensions", [8, None], ids=["설치의_차원만_다름", "설정이_그대로"])
async def test_임베딩_서버가_멈춘_검색은_cause가_없고_지금의_글이다(
    round_trip: RoundTrip, new_dimensions: int | None
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    if new_dimensions is not None:
        _set_knowledge_base(round_trip.server, "embedding_dimensions", new_dimensions)
    round_trip.stub.fail("/v1/embeddings", 503)
    round_trip.stub.fail("/tokenize", 503)

    answered = _cause_and_detail(_ask(round_trip.server, "연차휴가"))

    assert answered == (_NO_CAUSE, "질의를 임베딩하지 못했다")


async def test_리랭커의_실패는_cause가_없다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    round_trip.reranker_stub.fail("/rerank", 500)

    answered = _cause_and_detail(_ask(round_trip.server, "연차휴가"))

    assert answered == (_NO_CAUSE, "후보를 리랭크하지 못했다")


async def test_리랭커가_없는데_최소_점수가_있는_지식베이스는_cause가_없다(
    round_trip: RoundTrip,
) -> None:
    round_trip.drop_reranker()
    _set_knowledge_base(round_trip.server, "min_score", 0.5)

    answered = _cause_and_detail(_ask(round_trip.server, "연차휴가"))

    assert answered == (
        _NO_CAUSE,
        "지식베이스에 최소 점수가 설정되어 있는데 리랭커가 없어 검색하지 못했다",
    )


@pytest.mark.parametrize(
    "unready_round_trip", [{"search_timeout_seconds": 1}], indirect=True, ids=["1초"]
)
async def test_시간_제한을_넘긴_검색은_cause가_없다(unready_round_trip: RoundTrip) -> None:
    await unready_round_trip.ingest(*휴가)
    await unready_round_trip.work()
    unready_round_trip.reranker_stub.rerank_delay_seconds = 3.0

    answered = _cause_and_detail(_ask(unready_round_trip.server, "연차휴가"))

    assert answered == (_NO_CAUSE, "검색이 시간 제한을 넘겼다")


async def test_데이터베이스에_닿지_못한_검색은_cause가_없다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    server = round_trip.server
    database_url = server.settings.database_url
    knowledge_base = _default_knowledge_base_id(server)
    name = database_name(database_url)
    admin_url = database_url.rsplit("/", 1)[0] + "/postgres"

    def allow_connections(*, allowed: bool) -> None:
        with psycopg.connect(admin_url, autocommit=True) as connection:
            connection.execute(
                sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS {}").format(
                    sql.Identifier(name), sql.Literal(allowed)
                )
            )
            if not allowed:
                connection.execute(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s",
                    [name],
                )

    # 인증과 지식베이스 읽기가 지난 뒤, 질의를 임베딩하는 동안 데이터베이스를 닫는다.
    round_trip.stub.on_embeddings = lambda _count: allow_connections(allowed=False)
    try:
        response = _post(server, {"query": "연차휴가", "knowledge_base": knowledge_base})
    finally:
        round_trip.stub.on_embeddings = None
        allow_connections(allowed=True)

    assert _cause_and_detail(response) == (_NO_CAUSE, "데이터베이스에 닿지 못해 검색하지 못했다")


async def test_색인_버전이_바뀌는_중인_검색은_cause가_없다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    database_url = round_trip.server.settings.database_url
    other = uuid4()
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT current_index_version_id FROM knowledge_bases WHERE is_default"
        ).fetchone()
        assert row is not None
        current: UUID = row[0]
        # 사본이 없는 살아 있는 버전 하나를 현재 버전의 값으로 만든다.
        connection.execute(
            "INSERT INTO index_versions SELECT (jsonb_populate_record(v,"
            " jsonb_build_object('id', %s::text, 'status', 'building'))).*"
            " FROM index_versions v WHERE v.id = %s",
            [str(other), current],
        )
    seen = round_trip.stub.count("/v1/embeddings")

    def switch(count: int) -> None:
        # 질의를 임베딩할 때마다 현재 버전이 바뀐다. 다시 찾아도 또 바뀐다.
        with psycopg.connect(database_url, autocommit=True) as connection:
            connection.execute(
                "UPDATE knowledge_bases SET current_index_version_id = %s WHERE is_default",
                [other if (count - seen) % 2 else current],
            )

    round_trip.stub.on_embeddings = switch

    answered = _cause_and_detail(_ask(round_trip.server, "연차휴가"))

    assert answered == (_NO_CAUSE, "색인 버전이 바뀌는 중이라 검색하지 못했다")
