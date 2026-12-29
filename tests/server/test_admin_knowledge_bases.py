"""지식베이스 관리 API(명세 "관리 API", 스토리 33, 티켓 14).

`GET /api/v1/admin/knowledge-bases`와 `GET .../{knowledge_base_id}`는 "재색인 필요"와 만드는 중인
버전의 진행을 내고, `POST .../{knowledge_base_id}/reindex`는 새 버전을 만들어 202로 답한다. 주소의
지식베이스는 UUID만 받는다. 실제 uvicorn 서버와 실제 작업자(한 번
번 돌기)를 쓰고 임베딩 서버만 스텁이다. 오류 응답은 `application/problem+json`이다.
"""

from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from tests.harness import RunningServer
from tests.support.round_trip import RoundTrip, output

from rag_engine.server.admin_knowledge_base_models import (
    BuildProgressResponse,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
)

KNOWLEDGE_BASES = "/api/v1/admin/knowledge-bases"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = ("제2조 출장", "출장비는 실비로 정산한다.")
NEW_CHUNK_TOKENS = 64


def _headers(server: RunningServer, token: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {token or server.admin_token}"}


def _get(server: RunningServer, path: str) -> httpx.Response:
    return httpx.get(server.base_url + path, headers=_headers(server))


def _post(server: RunningServer, path: str, token: str | None = None) -> httpx.Response:
    return httpx.post(server.base_url + path, headers=_headers(server, token))


def _path(round_trip: RoundTrip, name: str = "default", tail: str = "") -> str:
    """지식베이스 하나의 주소. 서버는 UUID만 받아서 이름은 데이터베이스에서 UUID로 바꾼다."""
    return f"{KNOWLEDGE_BASES}/{round_trip.knowledge_base_id(name)}{tail}"


def _default(server: RunningServer) -> KnowledgeBaseResponse:
    response = _get(server, KNOWLEDGE_BASES)
    assert response.status_code == 200
    listed = KnowledgeBaseListResponse.model_validate(response.json())
    (default,) = (item for item in listed.knowledge_bases if item.name == "default")
    return default


async def test_목록은_UUID_이름_설명_문서_수_현재_버전_재색인_필요_진행을_낸다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    response = _get(round_trip.server, KNOWLEDGE_BASES)

    (raw,) = [item for item in response.json()["knowledge_bases"] if item["name"] == "default"]
    assert raw["id"] == str(round_trip.knowledge_base_id())
    assert raw["is_default"] is True
    assert set(raw) == {
        "id",
        "name",
        "is_default",
        "description",
        "document_count",
        "chunk_count",
        "current_index_version",
        "reindex_needed",
        "reindex_reasons",
        "building",
        "groups",
        "search_blocked",
        "llm_export_allowed",
        "last_reindex",
    }
    assert raw["reindex_reasons"] == []
    assert raw["llm_export_allowed"] is False
    assert set(raw["current_index_version"]) == {
        "id",
        "number",
        "status",
        "schema_version",
        "embedding_endpoint",
        "embedding_model",
        "embedding_dimensions",
        "chunking",
        "chunking_hash",
        "tokenizer_version",
        "created_at",
        "retired_at",
        "reindex_reasons",
        "changed_chunking",
        "finished_at",
        "outcome",
        "failed_searchable",
        "failed_missing",
        "top_failure_code",
    }
    default = _default(round_trip.server)
    assert (default.document_count, default.reindex_needed, default.building) == (1, False, None)
    assert default.current_index_version is not None
    assert default.current_index_version.status.value == "current"


async def test_지식베이스_설정이_현재_버전과_다르면_재색인_필요가_참이다(
    round_trip: RoundTrip,
) -> None:
    round_trip.change_settings(NEW_CHUNK_TOKENS)

    needed = _default(round_trip.server).reindex_needed
    assert needed is True, f"설정을 바꿨는데 재색인 필요가 {needed}로 나왔다"


async def test_상세는_목록의_칸에_설정과_모든_색인_버전을_더한다(round_trip: RoundTrip) -> None:
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    started = _post(round_trip.server, _path(round_trip, tail="/reindex"))
    assert started.status_code == 202

    response = _get(round_trip.server, _path(round_trip))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(round_trip.knowledge_base_id())
    assert body["settings"]["chunking"] == {
        "strategy": "structure_first",
        "max_tokens": NEW_CHUNK_TOKENS,
        "overlap_tokens": 8,
    }
    assert [version["status"] for version in body["index_versions"]] == ["current", "retired"]
    assert body["index_versions"][0]["id"] == started.json()["index_version_id"]
    assert body["reindex_needed"] is False


async def test_재색인을_시작하면_202와_새_버전_ID를_내고_진행을_센다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    assert _default(round_trip.server).reindex_needed is True

    response = _post(round_trip.server, _path(round_trip, tail="/reindex"))

    assert response.status_code == 202
    body = response.json()
    assert set(body) == {"index_version_id", "jobs_enqueued"}
    assert body["jobs_enqueued"] == 2
    building = _default(round_trip.server).building
    assert building is not None
    assert (str(building.index_version_id), building.total) == (body["index_version_id"], 2)
    # 만드는 중인 버전의 번호는 현재 버전(1) 다음이다. 화면이 "색인 버전 2를 만듭니다"로 보인다.
    assert building == BuildProgressResponse(
        index_version_id=building.index_version_id,
        number=2,
        total=2,
        pending=2,
        indexed=0,
        failed=0,
    )
    await round_trip.work()
    after = _default(round_trip.server)
    assert (after.building, after.reindex_needed) == (None, False)


async def test_만드는_중인_버전이_있으면_재색인은_409_reindex_in_progress다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    assert _post(round_trip.server, _path(round_trip, tail="/reindex")).status_code == 202

    response = _post(round_trip.server, _path(round_trip, tail="/reindex"))

    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "reindex_in_progress"


async def test_없는_지식베이스의_UUID는_404_knowledge_base_not_found다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    missing = uuid4()

    for response in (
        _get(server, f"{KNOWLEDGE_BASES}/{missing}"),
        _post(server, f"{KNOWLEDGE_BASES}/{missing}/reindex"),
    ):
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"] == "knowledge_base_not_found"


async def test_지식베이스를_이름으로_부르면_422_validation_error이고_재색인을_시작하지_않는다(
    round_trip: RoundTrip,
) -> None:
    server = round_trip.server
    round_trip.change_settings(NEW_CHUNK_TOKENS)

    for response in (
        _get(server, f"{KNOWLEDGE_BASES}/default"),
        _post(server, f"{KNOWLEDGE_BASES}/default/reindex"),
    ):
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "validation_error"
        assert [error["loc"] for error in body["errors"]] == [["path", "knowledge_base_id"]]
    assert _default(server).building is None


async def test_토큰이_없으면_401이고_reader_토큰은_403이다(round_trip: RoundTrip) -> None:
    server = round_trip.server
    reader = await round_trip.issue_reader("default")

    without = httpx.get(server.base_url + KNOWLEDGE_BASES)
    as_reader = httpx.get(server.base_url + KNOWLEDGE_BASES, headers=_headers(server, reader))
    reindex_as_reader = _post(server, _path(round_trip, tail="/reindex"), reader)

    assert without.status_code == 401
    assert as_reader.status_code == 403
    assert reindex_as_reader.status_code == 403


async def test_현재_버전의_조각_수와_색인_버전의_번호는_만든_차례로_1부터_센다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    first = _default(round_trip.server)
    assert first.current_index_version is not None
    assert (first.chunk_count, first.current_index_version.number) == (1, 1)
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    assert _post(round_trip.server, _path(round_trip, tail="/reindex")).status_code == 202
    await round_trip.work()

    detail = _get(round_trip.server, _path(round_trip)).json()

    # 물러난 버전의 줄은 지워지지 않아 번호가 당겨지지 않는다. 목록은 최근 순이다.
    assert [(version["number"], version["status"]) for version in detail["index_versions"]] == [
        (2, "current"),
        (1, "retired"),
    ]
    assert detail["current_index_version"]["number"] == 2
    assert detail["chunk_count"] == 1


# 재색인이 필요한 까닭(backup-upgrade 02, 명세 "업그레이드와 재색인 알림").


def _alter_current_version(server: RunningServer, **columns: object) -> None:
    """현재 버전의 칸을 직접 고쳐 "옛 릴리스가 만든 버전"을 흉내 낸다."""
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = %s").format(sql.Identifier(name)) for name in columns
    )
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            sql.SQL("UPDATE index_versions SET {} WHERE status = 'current'").format(assignments),
            list(columns.values()),
        )


def _reasons(server: RunningServer, name: str = "default") -> list[str]:
    response = _get(server, KNOWLEDGE_BASES)
    (item,) = [item for item in response.json()["knowledge_bases"] if item["name"] == name]
    reasons: list[str] = item["reindex_reasons"]
    return reasons


async def test_까닭이_없으면_빈_목록이다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    assert _reasons(round_trip.server) == []


async def test_임베딩_모델이나_차원이_현재_버전과_다르면_embedding_changed다(
    round_trip: RoundTrip,
) -> None:
    _alter_current_version(round_trip.server, embedding_model="org/old-model")
    assert _reasons(round_trip.server) == ["embedding_changed"]

    _alter_current_version(
        round_trip.server, embedding_model="BAAI/bge-m3", embedding_dimensions=768
    )
    assert _reasons(round_trip.server) == ["embedding_changed"]


async def test_조각_나누기_설정이_현재_버전과_다르면_chunking_settings_changed_하나뿐이다(
    round_trip: RoundTrip,
) -> None:
    round_trip.change_settings(NEW_CHUNK_TOKENS)

    # 설정이 달라지면 해시도 달라지지만 까닭은 설정 쪽 하나로 센다.
    assert _reasons(round_trip.server) == ["chunking_settings_changed"]


async def test_설정은_같고_조각_나누기_해시만_다르면_chunker_changed다(
    round_trip: RoundTrip,
) -> None:
    _alter_current_version(round_trip.server, chunking_hash="옛-해시")

    assert _reasons(round_trip.server) == ["chunker_changed"]


async def test_낱말_분석기의_버전이_다르면_tokenizer_changed다(round_trip: RoundTrip) -> None:
    _alter_current_version(round_trip.server, tokenizer_version="옛-분석기")

    assert _reasons(round_trip.server) == ["tokenizer_changed"]


async def test_색인_형식이_다르면_schema_changed다(round_trip: RoundTrip) -> None:
    _alter_current_version(round_trip.server, schema_version=0)

    assert _reasons(round_trip.server) == ["schema_changed"]


async def test_문장_분석기를_올리면_chunker_changed와_tokenizer_changed가_함께_난다(
    round_trip: RoundTrip,
) -> None:
    _alter_current_version(
        round_trip.server, chunking_hash="옛-해시", tokenizer_version="옛-분석기"
    )

    assert _reasons(round_trip.server) == ["chunker_changed", "tokenizer_changed"]


async def test_까닭이_여럿이면_문장의_차례대로_낸다(round_trip: RoundTrip) -> None:
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    _alter_current_version(
        round_trip.server,
        embedding_model="org/old-model",
        tokenizer_version="옛-분석기",
        schema_version=0,
    )

    assert _reasons(round_trip.server) == [
        "embedding_changed",
        "chunking_settings_changed",
        "tokenizer_changed",
        "schema_changed",
    ]


async def test_현재_버전이_없고_지워지지_않은_문서가_있으면_no_current_version이다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    round_trip.add_knowledge_base("late")
    await round_trip.link_group("default", "late")

    assert _reasons(round_trip.server, "late") == ["no_current_version"]


async def test_현재_버전이_없어도_문서가_없으면_까닭은_빈_목록이고_재색인_필요만_참이다(
    round_trip: RoundTrip,
) -> None:
    round_trip.add_knowledge_base("empty")

    response = _get(round_trip.server, _path(round_trip, "empty"))

    body = response.json()
    assert (body["reindex_reasons"], body["reindex_needed"]) == ([], True)


async def test_상세도_까닭을_낸다(round_trip: RoundTrip) -> None:
    _alter_current_version(round_trip.server, tokenizer_version="옛-분석기")

    body = _get(round_trip.server, _path(round_trip)).json()

    assert body["reindex_reasons"] == ["tokenizer_changed"]


async def test_까닭이_있는_동안에도_검색은_현재_버전으로_조각을_낸다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    _alter_current_version(
        round_trip.server, chunking_hash="옛-해시", tokenizer_version="옛-분석기"
    )
    assert _reasons(round_trip.server) == ["chunker_changed", "tokenizer_changed"]

    found = output(await round_trip.search("연차휴가"))

    assert [result.text for result in found.results] == [휴가[1]]


# 재색인 기록(qdrant-search 03, 명세 "관리 API").

RECORD_FIELDS = (
    "reindex_reasons",
    "changed_chunking",
    "finished_at",
    "outcome",
    "failed_searchable",
    "failed_missing",
    "top_failure_code",
)


def _record(version: dict[str, object]) -> dict[str, object]:
    return {name: version[name] for name in RECORD_FIELDS}


def _listed_last_reindex(server: RunningServer) -> object:
    response = _get(server, KNOWLEDGE_BASES)
    (item,) = [i for i in response.json()["knowledge_bases"] if i["name"] == "default"]
    return item["last_reindex"]


async def _reindex_and_work(round_trip: RoundTrip) -> None:
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    assert _post(round_trip.server, _path(round_trip, tail="/reindex")).status_code == 202
    await round_trip.work()


async def test_재색인한_적이_없으면_last_reindex는_null이고_첫_색인의_기록_칸은_비어_있다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    detail = _get(round_trip.server, _path(round_trip)).json()

    assert detail["last_reindex"] is None
    assert _listed_last_reindex(round_trip.server) is None
    (first,) = detail["index_versions"]
    assert _record(first) == dict.fromkeys(RECORD_FIELDS)


async def test_끝난_재색인은_목록과_상세의_last_reindex와_버전의_기록_칸에_나온다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    await _reindex_and_work(round_trip)

    detail = _get(round_trip.server, _path(round_trip)).json()

    latest, first = detail["index_versions"]
    assert latest["finished_at"] is not None
    assert detail["last_reindex"] == {
        "number": 2,
        "started_at": latest["created_at"],
        "finished_at": latest["finished_at"],
        "outcome": "switched",
        "failed_searchable": 0,
        "failed_missing": 0,
        "top_failure_code": None,
    }
    assert _listed_last_reindex(round_trip.server) == detail["last_reindex"]
    assert latest["reindex_reasons"] == ["chunking_settings_changed"]
    assert latest["changed_chunking"] == ["max_tokens", "overlap_tokens"]
    assert _record(first) == dict.fromkeys(RECORD_FIELDS)


async def test_도는_중인_재색인은_last_reindex에_들지_않는다(round_trip: RoundTrip) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    round_trip.change_settings(NEW_CHUNK_TOKENS)
    assert _post(round_trip.server, _path(round_trip, tail="/reindex")).status_code == 202

    detail = _get(round_trip.server, _path(round_trip)).json()

    assert detail["last_reindex"] is None
    assert detail["index_versions"][0]["reindex_reasons"] == ["chunking_settings_changed"]
    assert detail["index_versions"][0]["outcome"] is None


async def test_이_기능_전에_끝난_재색인은_번호와_시작한_때만_낸다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    await _reindex_and_work(round_trip)
    # 기록 칸을 비워 이 기능 전에 끝난 버전을 흉내 낸다.
    _alter_current_version(round_trip.server, **dict.fromkeys(RECORD_FIELDS))

    detail = _get(round_trip.server, _path(round_trip)).json()

    assert detail["last_reindex"] == {
        "number": 2,
        "started_at": detail["index_versions"][0]["created_at"],
        "finished_at": None,
        "outcome": None,
        "failed_searchable": None,
        "failed_missing": None,
        "top_failure_code": None,
    }


async def test_지식베이스_하나의_응답은_재색인에서_빠진_문서의_수를_낸다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    await _reindex_and_work(round_trip)

    detail = _get(round_trip.server, _path(round_trip)).json()

    assert detail["reindex_misses"] == {"searchable": 0, "missing": 0, "missing_by_model": 0}
    listed = _get(round_trip.server, KNOWLEDGE_BASES).json()["knowledge_bases"]
    assert all("reindex_misses" not in item for item in listed)


def _make_both_documents_miss(server: RunningServer) -> None:
    """두 문서를 지금 색인 버전에서 조각 없는 실패로 만들고 하나만 모델 때문이라고 적는다. 세 수가
    모두 달라(0, 2, 1) 응답의 칸이 서로 바뀌면 드러난다."""
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            "DELETE FROM chunks WHERE index_version_id ="
            " (SELECT id FROM index_versions WHERE status = 'current')"
        )
        connection.execute(
            "UPDATE document_index_states SET status = 'failed', chunk_count = 0,"
            " built_content_hash = NULL, error_code = 'embedding_rejected'"
            " WHERE index_version_id = (SELECT id FROM index_versions WHERE status = 'current')"
        )
        connection.execute(
            "INSERT INTO reindex_misses (document_id, index_version_id, content_hash, by_model)"
            " SELECT d.id, v.id, d.content_hash, row_number() OVER (ORDER BY d.id) = 1"
            " FROM documents d CROSS JOIN index_versions v WHERE v.status = 'current'"
        )


async def test_지식베이스_하나의_응답은_세_수를_저마다의_칸에_낸다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.ingest(*출장, filename="출장.docx")
    await round_trip.work()
    await _reindex_and_work(round_trip)
    _make_both_documents_miss(round_trip.server)

    detail = _get(round_trip.server, _path(round_trip)).json()

    assert detail["reindex_misses"] == {"searchable": 0, "missing": 2, "missing_by_model": 1}
