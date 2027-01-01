"""대시보드와 지식베이스 하나의 조회가 내는 검색 사본의 상태와 진행(qdrant-search 티켓 20, 명세
"관리 API", "Qdrant가 멈추거나 거절할 때").

실제 uvicorn 서버, 실제 테스트 PostgreSQL과 Qdrant 위에서 본다. 임베딩 서버만 스텁이다. Qdrant가
거절한 까닭은 작업자가 적는 자리(사본의 줄)에 직접 적어 만든다. 닿지 못함과 키가 다름은 서버의
설정으로 만든다. 관리 API의 어느 응답에도 Qdrant의 주소, 컬렉션의 이름, 키, Qdrant가 보낸 글이
없어야 한다.
"""

import os
from typing import Final, LiteralString
from uuid import UUID

import httpx
import psycopg
import pytest
from tests.support.round_trip import RoundTrip
from tools.run_checks import TEST_QDRANT_API_KEY_ENV

from rag_engine.adapters.postgres.database_url import database_name
from rag_engine.adapters.qdrant import collection_prefix
from rag_engine.worker.assembly import run_once_with_settings

DASHBOARD: Final = "/api/v1/admin/dashboard"
KNOWLEDGE_BASES: Final = "/api/v1/admin/knowledge-bases"
SEARCH: Final = "/api/v1/admin/search"
DOCUMENTS: Final = "/api/v1/admin/documents"

휴가: Final = ("휴가 규정", "연차휴가는 입사 일 년 뒤부터 발생한다.")

# 이름이 풀리지 않는 주소라 닿지 못한다. 응답에 이 글이 없는지도 본다.
_UNREACHABLE_URL: Final = "http://qdrant-sentinel.invalid:6333"
_WRONG_KEY: Final = "wrong-key-sentinel"


def _get(round_trip: RoundTrip, path: str) -> httpx.Response:
    return httpx.get(round_trip.server.base_url + path, headers=round_trip.auth(), timeout=30)


def _status(round_trip: RoundTrip) -> str:
    response = _get(round_trip, DASHBOARD)
    assert response.status_code == 200, response.text
    return response.json()["search_copy"]["status"]


def _detail_path(round_trip: RoundTrip) -> str:
    return f"{KNOWLEDGE_BASES}/{round_trip.knowledge_base_id()}"


# 작업자가 까닭을 적는 두 자리다. 컬렉션을 만들지 못하면 사본의 줄에, 문서를 반영하지 못하면 그
# 문서의 표시에 적는다.
_RECORD_ON_COPY = (
    "UPDATE search_copies SET collection_created_at = NULL, filled_at = NULL,"
    " rejection_code = %s, rejected_at = now()"
)
_RECORD_ON_MARK = (
    "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
    " left_by_chunk_change, first_marked_at, failure_code, failed_at)"
    " SELECT DISTINCT document_id, index_version_id, false, true, now(), %s, now() FROM chunks"
)


def _record(round_trip: RoundTrip, statement: LiteralString, code: str) -> None:
    with psycopg.connect(round_trip.server.settings.database_url, autocommit=True) as connection:
        updated = connection.execute(statement, [code])
        assert updated.rowcount > 0


def _copy_ids(round_trip: RoundTrip) -> list[UUID]:
    with psycopg.connect(round_trip.server.settings.database_url, autocommit=True) as connection:
        return [row[0] for row in connection.execute("SELECT copy_id FROM search_copies")]


async def test_다_채운_설치는_정상이고_채우는_지식베이스가_없다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    body = _get(round_trip, DASHBOARD).json()

    assert body["search_copy"] == {"status": "ok", "knowledge_bases": []}
    detail = _get(round_trip, _detail_path(round_trip)).json()
    assert detail["search_copy"] == {"state": "ready", "total_chunks": 1, "filled_chunks": 1}


async def test_채우기_전의_지식베이스를_이름과_모습과_조각_수와_함께_낸다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    # 작업만 돌리고 사본을 채우지 않는다.
    await run_once_with_settings(round_trip.server.settings)

    body = _get(round_trip, DASHBOARD).json()

    assert body["search_copy"] == {
        "status": "ok",
        "knowledge_bases": [
            {
                "id": str(round_trip.knowledge_base_id()),
                "name": "default",
                "state": "waiting",
                "total_chunks": 1,
                "filled_chunks": 0,
            }
        ],
    }
    detail = _get(round_trip, _detail_path(round_trip)).json()
    assert detail["search_copy"] == {"state": "waiting", "total_chunks": 1, "filled_chunks": 0}


@pytest.mark.parametrize(
    ("statement", "recorded", "status"),
    [
        (_RECORD_ON_MARK, "bad_key", "worker_bad_key"),
        (_RECORD_ON_COPY, "bad_key", "worker_bad_key"),
        (_RECORD_ON_MARK, "no_space", "no_space"),
        (_RECORD_ON_COPY, "rejected", "rejected"),
        (_RECORD_ON_MARK, "invalid", "rejected"),
        (_RECORD_ON_MARK, "unreachable", "ok"),
    ],
    ids=[
        "작업자의_키만_틀림_표시",
        "작업자의_키만_틀림_사본의_줄",
        "자리_없음",
        "거절",
        "값이_잘못됨",
        "지난번에_닿지_못함",
    ],
)
async def test_서버가_물은_결과가_정상이어도_적힌_까닭으로_상태를_고른다(
    round_trip: RoundTrip, statement: LiteralString, recorded: str, status: str
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    _record(round_trip, statement, recorded)

    assert _status(round_trip) == status


@pytest.mark.parametrize(
    "unready_round_trip",
    [{"qdrant_url": _UNREACHABLE_URL}],
    ids=["닿지_못함"],
    indirect=True,
)
async def test_Qdrant에_닿지_않아도_대시보드가_답하고_문서_올리기와_재색인_시작이_된다(
    unready_round_trip: RoundTrip,
) -> None:
    uploaded = await unready_round_trip.ingest(*휴가)
    assert uploaded.status_code == 202, uploaded.text
    await run_once_with_settings(unready_round_trip.server.settings)

    body = _get(unready_round_trip, DASHBOARD).json()

    assert body["search_copy"]["status"] == "unreachable"
    assert body["documents"]["total"] == 1
    assert [found["state"] for found in body["search_copy"]["knowledge_bases"]] == ["waiting"]
    unready_round_trip.change_settings(64)
    started = httpx.post(
        unready_round_trip.server.base_url + _detail_path(unready_round_trip) + "/reindex",
        headers=unready_round_trip.auth(),
    )
    assert started.status_code == 202, started.text


@pytest.mark.parametrize(
    ("unready_round_trip", "status"),
    [
        ({"qdrant_url": _UNREACHABLE_URL}, "unreachable"),
        ({"qdrant_api_key": _WRONG_KEY}, "bad_key"),
        ({}, "ok"),
    ],
    ids=["닿지_못함", "키가_다름", "정상"],
    indirect=["unready_round_trip"],
)
async def test_어느_응답에도_Qdrant의_주소와_컬렉션_이름과_키와_글이_없다(
    unready_round_trip: RoundTrip, status: str
) -> None:
    round_trip = unready_round_trip
    await round_trip.ingest(*휴가)
    # 키가 틀린 서버도 시험용 Qdrant에는 맞는 키로 채운다.
    await round_trip.work()

    responses = [
        _get(round_trip, DASHBOARD),
        _get(round_trip, KNOWLEDGE_BASES),
        _get(round_trip, _detail_path(round_trip)),
        _get(round_trip, DOCUMENTS),
        httpx.post(
            round_trip.server.base_url + SEARCH,
            headers=round_trip.auth(),
            json={"query": "연차휴가", "knowledge_base": str(round_trip.knowledge_base_id())},
            timeout=30,
        ),
    ]

    assert responses[0].json()["search_copy"]["status"] == status
    copy_ids = _copy_ids(round_trip)
    assert copy_ids
    settings = round_trip.server.settings
    secrets = (
        settings.qdrant_url,
        "qdrant-sentinel",
        _WRONG_KEY,
        os.environ[TEST_QDRANT_API_KEY_ENV],
        collection_prefix(database_name(settings.database_url)),
        *(copy_id.hex for copy_id in copy_ids),
        *(str(copy_id) for copy_id in copy_ids),
        # 틀린 키에 Qdrant가 보내는 글(`probes/refusals/refusals_out.txt`).
        "Invalid API key",
    )
    for response in responses:
        for secret in secrets:
            assert secret not in response.text, (response.url, secret)
