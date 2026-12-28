"""평가 세트의 질의 관리 API(eval-screen 티켓 04, 명세 "평가 세트", "관리 API").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 로그인한 관리자(`bob`)의 쿠키 요청을 쓰고
서버의 시계는 시험이 앞으로 돌린다. 토큰과 인증 없는 요청의 거부는
`tests/server/test_permission_table.py`가 오퍼레이션 전부를 훑어 본다. 지문은 밖에서 볼 길이 없어
데이터베이스의 칸을 읽고, 기대 근거가 가리키는 문서는 수집 없이 SQL로 넣는다. 문서에 없는 기대
근거의 거절과 확인은 `test_admin_evidence_check.py`가 본다.
"""

import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import httpx
import psycopg
import pytest
from pydantic import TypeAdapter
from tests.harness import LogCapture, RunningServer
from tests.support.claude_stub import JUDGE_API_KEY, JUDGE_MODEL
from tests.support.evaluation_documents import (
    mark_document_deleted,
    mark_source_deleted,
    purge_source,
    seed_content,
    seed_document,
)
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorTier

SETS: Final = "/api/v1/admin/evaluation-sets"
PREVIEW: Final = "/api/v1/admin/evaluation-query-style-preview"
OPTIONS: Final = "/api/v1/admin/evaluation-options"
JUDGE: Final = {
    "judge_url": "https://llm.example.org",
    "judge_model": JUDGE_MODEL,
    "judge_api_key": JUDGE_API_KEY,
}
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
SENTENCE: Final = "연차는 며칠인가요?"
KEYWORD: Final = "출장비 정산 방법"
_ITEMS: Final = TypeAdapter(list[dict[str, object]])


@dataclass(frozen=True, slots=True)
class QueryWorld:
    world: World
    set_id: str
    # 시험의 기대 근거가 가리키는, 원천 `docs`의 문서 셋의 ID를 키로 찾는다.
    document_ids: dict[str, str]

    @property
    def queries(self) -> str:
        return f"{SETS}/{self.set_id}/queries"


def _world(run_server: Callable[..., RunningServer], **settings: object) -> World:
    clock = FakeClock(STARTED)
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, **settings)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


def _with_set(world: World, name: str = "사내 규정 질의") -> QueryWorld:
    created = _call(world, "POST", SETS, {"name": name})
    assert created.status_code == 201, created.text
    return QueryWorld(world, created.json()["id"], _seed_documents(world))


def _seed_documents(world: World) -> dict[str, str]:
    """`_passage`, `_page`, `_document`가 기본으로 가리키는 문서를 넣는다. 이미 있으면 그대로
    둔다."""
    url = world.server.settings.database_url
    with psycopg.connect(url) as connection:
        found = dict(connection.execute("SELECT key, id::text FROM documents").fetchall())
    if found:
        return found
    texts = {"a.md": ("연차는 15일이다", None), "b.pdf": ("정산", 3), "c.md": ("한도", None)}
    for key, block in texts.items():
        document_id = seed_document(url, "docs", key, at=STARTED)
        seed_content(url, document_id, block, parsed_at=STARTED)
        found[key] = str(document_id)
    return found


@pytest.fixture
def sets(run_server: Callable[..., RunningServer]) -> QueryWorld:
    return _with_set(_world(run_server))


def _call(
    world: World,
    method: str,
    path: str,
    body: object = None,
    params: dict[str, str] | None = None,
) -> httpx.Response:
    return httpx.request(
        method,
        world.server.base_url + path,
        headers=logged_in_cookie(world, "bob"),
        json=body,
        params=params,
    )


def _passage(key: str = "a.md", passage: str = "연차는 15일이다") -> dict[str, object]:
    return {"kind": "passage", "source": "docs", "key": key, "passage": passage}


def _page(key: str = "b.pdf", page: int = 3) -> dict[str, object]:
    return {"kind": "page", "source": "docs", "key": key, "page": page}


def _document(key: str = "c.md", source: str = "docs") -> dict[str, object]:
    return {"kind": "document", "source": source, "key": key}


def _body(query: str = SENTENCE, **fields: object) -> dict[str, object]:
    return {"query": query, "evidence": [_passage()], **fields}


def _add(sets: QueryWorld, query: str = SENTENCE, **fields: object) -> httpx.Response:
    return _call(sets.world, "POST", sets.queries, _body(query, **fields))


def _added(sets: QueryWorld, query: str = SENTENCE, **fields: object) -> dict[str, object]:
    response = _add(sets, query, **fields)
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


def _put(
    sets: QueryWorld, query_id: object, query: str = SENTENCE, **fields: object
) -> httpx.Response:
    return _call(sets.world, "PUT", f"{sets.queries}/{query_id}", _body(query, **fields))


def _listed(sets: QueryWorld, **params: str) -> list[dict[str, object]]:
    response = _call(sets.world, "GET", sets.queries, params=params)
    assert response.status_code == 200, response.text
    body: list[dict[str, object]] = response.json()["evaluation_queries"]
    return body


def _texts(sets: QueryWorld, **params: str) -> list[object]:
    return [row["query"] for row in _listed(sets, **params)]


def _code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def _locs(response: httpx.Response) -> list[list[str | int]]:
    assert _code(response) == (422, "validation_error"), response.text
    return [issue["loc"] for issue in response.json()["errors"]]


def _scalar(sets: QueryWorld, statement: str, *params: object) -> object:
    with psycopg.connect(sets.world.server.settings.database_url) as connection:
        row = connection.execute(statement.encode(), params).fetchone()
    assert row is not None
    found: object = row[0]
    return found


def _fingerprint(sets: QueryWorld, query_id: object) -> object:
    return _scalar(sets, "SELECT fingerprint FROM eval_queries WHERE id = %s", UUID(str(query_id)))


def _modified_at(sets: QueryWorld) -> datetime:
    response = _call(sets.world, "GET", f"{SETS}/{sets.set_id}")
    return datetime.fromisoformat(response.json()["modified_at"])


def test_질의를_추가하면_201이고_글과_꼬리표를_다듬고_문체를_추정한다(sets: QueryWorld) -> None:
    response = _add(
        sets,
        "  " + SENTENCE + "\n",
        tags=[" 휴가 ", "휴가", "표"],
        evidence=[_passage(), _page(), _document(), _passage()],
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert UUID(body["id"])
    assert (body["query"], body["style"], body["style_auto"]) == (SENTENCE, "sentence", True)
    assert body["tags"] == ["휴가", "표"]
    assert body["evidence"] == [
        {**_passage(), "page": None, "document_id": sets.document_ids["a.md"], "problem": None},
        {**_page(), "passage": None, "document_id": sets.document_ids["b.pdf"], "problem": None},
        {
            **_document(),
            "passage": None,
            "page": None,
            "document_id": sets.document_ids["c.md"],
            "problem": None,
        },
    ]


def test_추가한_질의를_하나와_목록으로_읽는다(sets: QueryWorld) -> None:
    created = _added(sets, tags=["휴가"])

    got = _call(sets.world, "GET", f"{sets.queries}/{created['id']}")

    assert got.status_code == 200
    assert got.json() == created
    assert _listed(sets) == [created]


@pytest.mark.parametrize(
    ("query", "style"), [(SENTENCE, "sentence"), (KEYWORD, "keyword")], ids=["문장형", "키워드형"]
)
def test_비워_둔_문체는_글에_따라_자동으로_채운다(sets: QueryWorld, query: str, style: str) -> None:
    body = _added(sets, query)

    assert (body["style"], body["style_auto"]) == (style, True)


def test_사람이_고른_문체는_자동이_아니다(sets: QueryWorld) -> None:
    body = _added(sets, SENTENCE, style="keyword")

    assert (body["style"], body["style_auto"]) == ("keyword", False)


def test_자동인_문체는_저장할_때마다_다시_추정한다(sets: QueryWorld) -> None:
    created = _added(sets, SENTENCE)

    changed = _put(sets, created["id"], KEYWORD)

    assert changed.status_code == 200, changed.text
    assert (changed.json()["style"], changed.json()["style_auto"]) == ("keyword", True)


def test_사람이_고른_문체는_글을_고쳐_다시_저장해도_그대로다(sets: QueryWorld) -> None:
    created = _added(sets, SENTENCE, style="keyword")

    changed = _put(sets, created["id"], "연차는 언제 생기나요?", style="keyword")

    assert (changed.json()["style"], changed.json()["style_auto"]) == ("keyword", False)


def test_문체를_비우고_수정하면_고른_값도_다시_추정한다(sets: QueryWorld) -> None:
    created = _added(sets, SENTENCE, style="keyword")

    changed = _put(sets, created["id"], SENTENCE)

    assert (changed.json()["style"], changed.json()["style_auto"]) == ("sentence", True)


def test_수정은_글과_꼬리표와_기대_근거를_통째로_바꾼다(sets: QueryWorld) -> None:
    created = _added(sets, tags=["휴가"], evidence=[_passage(), _page()])

    changed = _put(sets, created["id"], KEYWORD, tags=["출장"], evidence=[_document()])

    assert changed.status_code == 200
    body = changed.json()
    assert (body["id"], body["query"], body["tags"]) == (created["id"], KEYWORD, ["출장"])
    assert [item["key"] for item in body["evidence"]] == ["c.md"]
    assert _listed(sets) == [body]
    assert _scalar(sets, "SELECT count(*) FROM eval_evidence") == 1


def test_삭제하면_204이고_기대_근거도_삭제된다(sets: QueryWorld) -> None:
    created = _added(sets)
    _added(sets, KEYWORD)

    response = _call(sets.world, "DELETE", f"{sets.queries}/{created['id']}")

    assert (response.status_code, response.content) == (204, b"")
    assert _texts(sets) == [KEYWORD]
    assert _scalar(sets, "SELECT count(*) FROM eval_evidence") == 1


def test_추가와_수정과_삭제는_세트의_수정한_때를_바꾼다(sets: QueryWorld) -> None:
    clock = sets.world.clock
    clock.advance(timedelta(hours=1))
    created = _added(sets)
    after_add = _modified_at(sets)
    clock.advance(timedelta(hours=1))
    _put(sets, created["id"], KEYWORD)
    after_update = _modified_at(sets)
    clock.advance(timedelta(hours=1))
    _call(sets.world, "DELETE", f"{sets.queries}/{created['id']}")

    assert after_add == STARTED + timedelta(hours=1)
    assert after_update == STARTED + timedelta(hours=2)
    assert _modified_at(sets) == STARTED + timedelta(hours=3)


def test_거절된_추가는_수정한_때를_바꾸지_않는다(sets: QueryWorld) -> None:
    sets.world.clock.advance(timedelta(hours=1))

    refused = _add(sets, "")

    assert _locs(refused) == [["body", "query"]]
    assert _modified_at(sets) == STARTED


def test_지문은_문체와_꼬리표를_바꿔도_같고_글과_기대_근거를_바꾸면_달라진다(
    sets: QueryWorld,
) -> None:
    created = _added(sets, tags=["휴가"], evidence=[_passage(), _page()])
    query_id = created["id"]
    first = _fingerprint(sets, query_id)
    assert isinstance(first, str)

    _put(sets, query_id, style="keyword", tags=["다른"], evidence=[_page(), _passage()])
    assert _fingerprint(sets, query_id) == first

    _put(sets, query_id, "다른 질의", evidence=[_passage(), _page()])
    other_text = _fingerprint(sets, query_id)
    _put(sets, query_id, evidence=[_passage()])
    other_evidence = _fingerprint(sets, query_id)

    assert len({first, other_text, other_evidence}) == 3


def test_같은_질의는_세트가_달라도_지문이_같다(sets: QueryWorld) -> None:
    other = _with_set(sets.world, "회계")
    one = _added(sets)
    two = _added(other)

    assert _fingerprint(sets, one["id"]) == _fingerprint(other, two["id"])


def test_목록은_세트_안의_차례이고_이어_읽는다(sets: QueryWorld) -> None:
    ids = [_added(sets, query)["id"] for query in ("가 질의", "나 질의", "다 질의")]

    assert _texts(sets) == ["가 질의", "나 질의", "다 질의"]
    assert _texts(sets, limit="2") == ["가 질의", "나 질의"]
    assert _texts(sets, limit="2", after=str(ids[1])) == ["다 질의"]


def test_이어_읽는_기준인_질의를_삭제해도_그_뒤를_읽는다(sets: QueryWorld) -> None:
    ids = [_added(sets, query)["id"] for query in ("가 질의", "나 질의", "다 질의")]
    _call(sets.world, "DELETE", f"{sets.queries}/{ids[1]}")

    assert _texts(sets, after=str(ids[1])) == ["다 질의"]


def test_맨_뒤를_삭제하고_추가해도_맨_뒤에_온다(sets: QueryWorld) -> None:
    _added(sets, "가 질의")
    last = _added(sets, "나 질의")
    _call(sets.world, "DELETE", f"{sets.queries}/{last['id']}")
    _added(sets, "다 질의")

    assert _texts(sets) == ["가 질의", "다 질의"]


def test_수정해도_차례는_그대로다(sets: QueryWorld) -> None:
    first = _added(sets, "가 질의")
    _added(sets, "나 질의")

    _put(sets, first["id"], "라 질의")

    assert _texts(sets) == ["라 질의", "나 질의"]


def test_다른_세트의_질의는_목록에_들지_않는다(sets: QueryWorld) -> None:
    other = _with_set(sets.world, "회계")
    _added(other, "회계 질의")

    assert _listed(sets) == []


def test_문체와_꼬리표와_기대_근거의_방식으로_거른다(sets: QueryWorld) -> None:
    _added(sets, SENTENCE, tags=["휴가", "표"], evidence=[_passage()])
    _added(sets, KEYWORD, tags=["출장"], evidence=[_page(), _document()])
    _added(sets, "법인카드 한도", evidence=[_document()])

    assert _texts(sets, style="sentence") == [SENTENCE]
    assert _texts(sets, style="keyword") == [KEYWORD, "법인카드 한도"]
    assert _texts(sets, tag="휴가") == [SENTENCE]
    assert _texts(sets, tag=" 표 ") == [SENTENCE]
    assert _texts(sets, tag="없는 꼬리표") == []
    assert _texts(sets, untagged="true") == ["법인카드 한도"]
    assert _texts(sets, evidence_kind="passage") == [SENTENCE]
    assert _texts(sets, evidence_kind="page") == [KEYWORD]
    assert _texts(sets, evidence_kind="document") == [KEYWORD, "법인카드 한도"]
    assert _texts(sets, evidence_kind="document", style="keyword", tag="출장") == [KEYWORD]


def test_거른_목록도_기대_근거는_모두_싣는다(sets: QueryWorld) -> None:
    _added(sets, KEYWORD, evidence=[_page(), _document()])

    [row] = _listed(sets, evidence_kind="document")

    assert len(_ITEMS.validate_python(row["evidence"])) == 2


@pytest.mark.parametrize("params", [{"tag": "\x00"}, {"limit": "0"}, {"limit": "201"}])
def test_목록의_틀린_질의_인자는_422다(sets: QueryWorld, params: dict[str, str]) -> None:
    response = _call(sets.world, "GET", sets.queries, params=params)

    assert _code(response) == (422, "validation_error")


def test_기대_근거마다_지금_있는_문서의_UUID를_싣는다(sets: QueryWorld) -> None:
    url = sets.world.server.settings.database_url
    deleted = seed_document(url, "docs", "deleted.md", at=STARTED)
    seed_document(url, "gone", "a.md", at=STARTED)
    seed_document(url, "purged", "a.md", at=STARTED)
    evidence = [
        _passage("a.md"),
        _document("deleted.md"),
        _document("a.md", "gone"),
        _document("a.md", "purged"),
    ]
    created = _added(sets, evidence=evidence)

    # 저장한 뒤에 문서와 원천을 지운다. 없는 문서는 저장하지 못한다.
    mark_document_deleted(url, deleted, at=STARTED)
    mark_source_deleted(url, "gone", at=STARTED)
    purge_source(url, "purged")

    body = _call(sets.world, "GET", f"{sets.queries}/{created['id']}").json()
    found = [
        (item["source"], item["key"], item["document_id"])
        for item in _ITEMS.validate_python(body["evidence"])
    ]
    assert found == [
        ("docs", "a.md", sets.document_ids["a.md"]),
        ("docs", "deleted.md", None),
        ("gone", "a.md", None),
        ("purged", "a.md", None),
    ]
    assert _listed(sets) == [body]


@pytest.mark.parametrize(
    ("fields", "loc"),
    [
        ({"query": ""}, ["body", "query"]),
        ({"query": "가" * 1001}, ["body", "query"]),
        ({"tags": ["표", "인사,복무"]}, ["body", "tags", 1]),
        ({"tags": [f"꼬리{n}" for n in range(21)]}, ["body", "tags"]),
        ({"evidence": []}, ["body", "evidence"]),
        ({"evidence": [_document(f"{n}.md") for n in range(21)]}, ["body", "evidence"]),
        ({"evidence": [_passage(passage="가" * 2001)]}, ["body", "evidence", 0, "passage"]),
        ({"evidence": [_passage(), _page(page=0)]}, ["body", "evidence", 1, "page"]),
        ({"evidence": [_document("")]}, ["body", "evidence", 0, "key"]),
    ],
    ids=[
        "빈 질의",
        "1001자",
        "쉼표 꼬리표",
        "꼬리표 21개",
        "근거 없음",
        "근거 21개",
        "글귀 2001자",
        "쪽 0",
        "빈 키",
    ],
)
def test_규칙에_어긋난_값은_추가할_때도_고칠_때도_422다(
    sets: QueryWorld, fields: dict[str, object], loc: list[str | int]
) -> None:
    created = _added(sets)
    body = {**_body(), **fields}

    refused = _call(sets.world, "POST", sets.queries, body)
    changed = _call(sets.world, "PUT", f"{sets.queries}/{created['id']}", body)

    assert _locs(refused) == [loc]
    assert _locs(changed) == [loc]
    assert _listed(sets) == [created]


@pytest.mark.parametrize(
    ("body", "loc"),
    [
        ({**_body(), "position": 1}, ["body", "position"]),
        ({**_body(), "style": "question"}, ["body", "style"]),
        (
            {"query": "질의", "evidence": [{"source": "docs", "key": "a.md"}]},
            ["body", "evidence", 0, "kind"],
        ),
        (
            {"query": "질의", "evidence": [{**_passage(), "page": 1}]},
            ["body", "evidence", 0, "passage", "page"],
        ),
        (
            {"query": "질의", "evidence": [{**_document(), "passage": "글"}]},
            ["body", "evidence", 0, "document", "passage"],
        ),
        (
            {"query": "질의", "evidence": [{"kind": "passage", "source": "docs", "key": "a.md"}]},
            ["body", "evidence", 0, "passage", "passage"],
        ),
        (
            {"query": "질의", "evidence": [{**_page(), "page": True}]},
            ["body", "evidence", 0, "page", "page"],
        ),
        (
            {"query": "질의", "evidence": [{**_page(), "page": "3"}]},
            ["body", "evidence", 0, "page", "page"],
        ),
        ({"query": "질의"}, ["body", "evidence"]),
        ({"evidence": [_passage()]}, ["body", "query"]),
    ],
    ids=[
        "모르는 칸",
        "모르는 문체",
        "방식 없음",
        "글귀와 쪽",
        "문서만과 글귀",
        "글귀 없음",
        "참인 쪽",
        "글자인 쪽",
        "근거 칸 없음",
        "글 칸 없음",
    ],
)
def test_모양이_틀린_본문은_422다(
    sets: QueryWorld, body: dict[str, object], loc: list[str | int]
) -> None:
    response = _call(sets.world, "POST", sets.queries, body)

    assert _locs(response) == [loc]
    assert _listed(sets) == []


@pytest.mark.parametrize(
    ("field", "loc"),
    [
        ("query", ["body", "query"]),
        ("tags", ["body", "tags", 0]),
        ("passage", ["body", "evidence", 0, "passage"]),
        ("key", ["body", "evidence", 0, "key"]),
    ],
)
def test_짝_없는_서로게이트를_보내면_500이_아니라_422다(
    sets: QueryWorld, field: str, loc: list[str | int]
) -> None:
    broken = chr(0xD800)
    evidence = _passage()
    body: dict[str, object] = {"query": "질의", "evidence": [evidence]}
    if field == "query":
        body["query"] = broken
    elif field == "tags":
        body["tags"] = [broken]
    else:
        evidence[field] = broken
    headers = {**logged_in_cookie(sets.world, "bob"), "content-type": "application/json"}

    # httpx의 `json=`은 서로게이트를 UTF-8로 바꾸다 실패하므로 `\ud800`으로 적은 본문을 보낸다.
    response = httpx.post(
        sets.world.server.base_url + sets.queries,
        headers=headers,
        content=json.dumps(body).encode(),
    )

    assert _locs(response) == [loc]


def test_검증_오류는_보낸_값을_되울리지_않는다(sets: QueryWorld) -> None:
    response = _add(sets, evidence=[_passage(passage="비밀" + "가" * 2001)])

    assert _locs(response) == [["body", "evidence", 0, "passage"]]
    assert "비밀" not in response.text


def test_질의_수가_상한을_넘으면_추가를_거절하고_상한과_넘은_수를_알린다(
    run_server: Callable[..., RunningServer],
) -> None:
    sets = _with_set(_world(run_server, evaluation_max_queries=2))
    _added(sets, "가 질의")
    _added(sets, "나 질의")
    sets.world.clock.advance(timedelta(hours=1))

    refused = _add(sets, "다 질의")

    assert _code(refused) == (422, "too_many_queries")
    assert (refused.json()["max_queries"], refused.json()["excess"]) == (2, 1)
    assert _texts(sets) == ["가 질의", "나 질의"]
    assert _modified_at(sets) == STARTED


def test_상한을_낮춘_뒤_더_많은_세트는_읽고_고치고_지우고_더하는_것만_막힌다(
    run_server: Callable[..., RunningServer],
) -> None:
    sets = _with_set(_world(run_server, evaluation_max_queries=1))
    # 상한이 더 높을 때 넣은 세트다. 그 상태는 API로 만들 수 없어 SQL로 넣는다.
    ids = [new_id() for _ in range(3)]
    with psycopg.connect(sets.world.server.settings.database_url) as connection:
        for position, query_id in enumerate(ids):
            connection.execute(
                "INSERT INTO eval_queries"
                " (id, eval_set_id, position, query, style, style_auto, fingerprint)"
                " VALUES (%s, %s, %s, %s, 'keyword', true, 'f')",
                (query_id, UUID(sets.set_id), position, f"{position}번 질의"),
            )

    assert len(_listed(sets)) == 3
    assert _put(sets, ids[0], "고친 질의").status_code == 200
    refused = _add(sets, "새 질의")
    assert (refused.json()["code"], refused.json()["excess"]) == ("too_many_queries", 3)
    assert _call(sets.world, "DELETE", f"{sets.queries}/{ids[1]}").status_code == 204
    assert _texts(sets) == ["고친 질의", "2번 질의"]


def test_동시에_추가해도_질의_수의_상한을_넘지_않는다(
    run_server: Callable[..., RunningServer],
) -> None:
    sets = _with_set(_world(run_server, evaluation_max_queries=1))
    url = sets.world.server.base_url + sets.queries
    cookie = logged_in_cookie(sets.world, "bob")

    def add(query: str) -> httpx.Response:
        return httpx.post(url, headers=cookie, json=_body(query), timeout=30)

    with (
        ThreadPoolExecutor(max_workers=2) as pool,
        psycopg.connect(sets.world.server.settings.database_url) as holder,
    ):
        # 세트의 행을 잡아 두면 두 요청이 모두 잠금에서 기다린다. 세트를 잠그지 않고 세면 둘 다
        # 0건을 보고 들어간다.
        holder.execute("SELECT 1 FROM eval_sets FOR UPDATE")
        futures = [pool.submit(add, query) for query in ("가 질의", "나 질의")]
        _wait_until_requests_wait_for_locks(sets, 2)
        holder.commit()
        responses = [future.result() for future in futures]

    assert sorted(response.status_code for response in responses) == [201, 422]
    assert len(_listed(sets)) == 1


def _wait_until_requests_wait_for_locks(sets: QueryWorld, count: int) -> None:
    with psycopg.connect(sets.world.server.settings.database_url, autocommit=True) as observer:
        for _ in range(400):
            waiting = observer.execute(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE wait_event_type = 'Lock' AND datname = current_database()"
            ).fetchone()
            if waiting is not None and waiting[0] >= count:
                return
            threading.Event().wait(0.025)
    pytest.fail("요청이 행 잠금에서 기다리지 않았다")


@pytest.mark.parametrize("method", ["GET", "POST", "GET_ONE", "PUT", "DELETE"])
def test_없는_세트면_404다(sets: QueryWorld, method: str) -> None:
    missing = f"{SETS}/{new_id()}/queries"
    one = f"{missing}/{new_id()}"
    calls = {
        "GET": ("GET", missing, None),
        "POST": ("POST", missing, _body()),
        "GET_ONE": ("GET", one, None),
        "PUT": ("PUT", one, _body()),
        "DELETE": ("DELETE", one, None),
    }

    response = _call(sets.world, *calls[method])

    assert _code(response) == (404, "evaluation_set_not_found")


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
def test_없는_질의나_다른_세트의_질의면_404다(sets: QueryWorld, method: str) -> None:
    other = _with_set(sets.world, "회계")
    foreign = _added(other)
    body = _body() if method == "PUT" else None

    for query_id in (new_id(), foreign["id"]):
        response = _call(sets.world, method, f"{sets.queries}/{query_id}", body)

        assert _code(response) == (404, "evaluation_query_not_found")
    assert len(_listed(other)) == 1


@pytest.mark.parametrize(
    ("query", "style"), [(SENTENCE, "sentence"), (KEYWORD, "keyword")], ids=["문장형", "키워드형"]
)
def test_문체_미리_보기는_추정만_한다(sets: QueryWorld, query: str, style: str) -> None:
    response = _call(sets.world, "POST", PREVIEW, {"query": query})

    assert response.status_code == 200, response.text
    assert response.json() == {"style": style}
    assert _scalar(sets, "SELECT count(*) FROM eval_queries") == 0


@pytest.mark.parametrize(
    "body",
    [{"query": "  "}, {"query": "가" * 1001}, {"query": "널\x00"}, {"query": "a", "style": "x"}],
    ids=["빈 글", "1001자", "널 문자", "모르는 칸"],
)
def test_문체_미리_보기의_글도_질의의_규칙을_따른다(
    sets: QueryWorld, body: dict[str, object]
) -> None:
    response = _call(sets.world, "POST", PREVIEW, body)

    assert _code(response) == (422, "validation_error")


def test_받은_글은_로그에_남지_않는다(
    log_capture: LogCapture, run_server: Callable[..., RunningServer]
) -> None:
    sets = _with_set(_world(run_server))
    marker = "표식글자열"
    a_md = UUID(sets.document_ids["a.md"])
    seed_content(sets.world.server.settings.database_url, a_md, (marker, None), parsed_at=STARTED)

    assert _call(sets.world, "POST", PREVIEW, {"query": f"{marker} 방법"}).status_code == 200
    assert _call(sets.world, "POST", PREVIEW, {"query": marker + "가" * 1001}).status_code == 422
    _added(sets, f"{marker} 질의", tags=[marker], evidence=[_passage(passage=marker)])
    assert _add(sets, marker + ",", tags=[f"{marker},"]).status_code == 422
    assert _call(sets.world, "GET", sets.queries, params={"tag": marker}).status_code == 200

    # 호출마다 로그인부터 하므로 요청은 세트 생성까지 여섯 번의 호출에 둘씩이다. 마지막 요청의
    # 로그까지 온 뒤에 본다.
    log_capture.events("http_request", count=12)
    assert marker not in log_capture.text()


def test_고를_수_있는_것과_한도는_설정의_값이다(
    run_server: Callable[..., RunningServer],
) -> None:
    # 시험의 기본 설정에는 리랭커 서버의 주소가 있다. 여기서는 없는 설치를 본다.
    world = _world(run_server, default_reranker_url=None)

    response = _call(world, "GET", OPTIONS)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "max_queries": 1000,
        "retention_days": 90,
        "reranker_installed": False,
        "running_evaluations": 0,
        "waiting_evaluations": 0,
        "judge_configured": False,
        "judge_model": None,
    }


def test_설정을_바꾸면_한도와_리랭커_여부가_따른다(
    run_server: Callable[..., RunningServer],
) -> None:
    world = _world(
        run_server,
        evaluation_max_queries=7,
        evaluation_retention_days=30,
        default_reranker_url="http://reranker.invalid",
    )

    response = _call(world, "GET", OPTIONS)

    assert response.json() == {
        "max_queries": 7,
        "retention_days": 30,
        "reranker_installed": True,
        "running_evaluations": 0,
        "waiting_evaluations": 0,
        "judge_configured": False,
        "judge_model": None,
    }


def test_판정기가_설정됐으면_모델의_이름을_내고_주소와_키는_내지_않는다(
    run_server: Callable[..., RunningServer],
) -> None:
    world = _world(run_server, **JUDGE)

    response = _call(world, "GET", OPTIONS)

    body = response.json()
    assert (body["judge_configured"], body["judge_model"]) == (True, JUDGE_MODEL)
    assert "llm.example.org" not in response.text
    assert JUDGE_API_KEY not in response.text


@pytest.mark.parametrize("missing", JUDGE)
def test_판정기의_설정이_하나라도_빠졌으면_설정되지_않은_것으로_내고_모델도_비운다(
    run_server: Callable[..., RunningServer], missing: str
) -> None:
    world = _world(run_server, **{name: value for name, value in JUDGE.items() if name != missing})

    response = _call(world, "GET", OPTIONS)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["judge_configured"], body["judge_model"]) == (False, None)
