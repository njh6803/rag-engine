"""기대 근거의 확인을 싣는 관리 API(eval-screen 티켓 05, 명세 "기대 근거의 확인", "관리 API").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 로그인한 관리자(`bob`)의 쿠키 요청을 쓴다.
까닭 다섯을 가르는 규칙과 겹치는 요청은 `tests/app/test_evidence_check.py`와
`tests/app/test_evidence_check_crossings.py`가 보고, 여기서는 저장할 때의 거절과 응답의 모양을 본다.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID

import httpx
import psycopg
import pytest
from pydantic import TypeAdapter
from tests.harness import LogCapture, RunningServer
from tests.support.evaluation_documents import mark_document_deleted, seed_content, seed_document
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
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
_ITEMS: Final = TypeAdapter(list[dict[str, object]])


@dataclass(frozen=True, slots=True)
class EvidenceWorld:
    """원천 `docs`에 문서 `a.md`(2쪽에 "연차는 15일이다")와 `new.md`(아직 파싱되지 않음)가 있다."""

    world: World
    set_id: str
    a_md: UUID

    @property
    def database_url(self) -> str:
        return self.world.server.settings.database_url

    def call(
        self, method: str, path: str, body: object = None, params: dict[str, str] | None = None
    ) -> httpx.Response:
        return httpx.request(
            method,
            self.world.server.base_url + path,
            headers=logged_in_cookie(self.world, "bob"),
            json=body,
            params=params,
        )

    def add(self, *evidence: dict[str, object], query: str = "연차 며칠") -> httpx.Response:
        return self.call("POST", f"{SETS}/{self.set_id}/queries", _body(query, *evidence))

    def added(self, *evidence: dict[str, object], query: str = "연차 며칠") -> str:
        response = self.add(*evidence, query=query)
        assert response.status_code == 201, response.text
        found: str = response.json()["id"]
        return found

    def put(self, query_id: str, body: dict[str, object]) -> httpx.Response:
        return self.call("PUT", f"{SETS}/{self.set_id}/queries/{query_id}", body)

    def listed(self, **params: str) -> list[dict[str, object]]:
        response = self.call("GET", f"{SETS}/{self.set_id}/queries", params=params)
        assert response.status_code == 200, response.text
        return _ITEMS.validate_python(response.json()["evaluation_queries"])

    def texts(self, **params: str) -> list[object]:
        return [row["query"] for row in self.listed(**params)]

    def read_set(self) -> dict[str, object]:
        response = self.call("GET", f"{SETS}/{self.set_id}")
        assert response.status_code == 200, response.text
        return TypeAdapter(dict[str, object]).validate_python(response.json())

    def reparse(self, *blocks: tuple[str, int | None]) -> None:
        """`a.md`가 새로 파싱된 것으로 만든다."""
        seed_content(self.database_url, self.a_md, *blocks, parsed_at=datetime.now(UTC))


@pytest.fixture
def evidence_world(run_server: Callable[..., RunningServer]) -> EvidenceWorld:
    clock, hasher = FakeClock(STARTED), RecordingHasher()
    server = run_server(clock=clock, hasher=hasher)
    url = server.settings.database_url
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    a_md = seed_document(url, "docs", "a.md", at=STARTED)
    seed_content(url, a_md, ("휴가", 1), ("연차는 15일이다", 2), parsed_at=STARTED)
    seed_document(url, "docs", "new.md", at=STARTED)
    world = World(server, clock, hasher)
    created = httpx.post(
        server.base_url + SETS, headers=logged_in_cookie(world, "bob"), json={"name": "규정"}
    )
    assert created.status_code == 201, created.text
    return EvidenceWorld(world, created.json()["id"], a_md)


def _body(
    query: str, *evidence: dict[str, object], tags: tuple[str, ...] = ()
) -> dict[str, object]:
    return {"query": query, "evidence": list(evidence), "tags": list(tags)}


def _passage(passage: str = "연차는 15일이다", key: str = "a.md") -> dict[str, object]:
    return {"kind": "passage", "source": "docs", "key": key, "passage": passage}


def _page(page: int = 2, key: str = "a.md") -> dict[str, object]:
    return {"kind": "page", "source": "docs", "key": key, "page": page}


def _document(key: str = "a.md", source: str = "docs") -> dict[str, object]:
    return {"kind": "document", "source": source, "key": key}


def _problems(row: dict[str, object]) -> list[object]:
    return [item["problem"] for item in _ITEMS.validate_python(row["evidence"])]


def _refusal(response: httpx.Response) -> tuple[int, str, int]:
    body = response.json()
    return response.status_code, body["code"], body["evidence_index"]


def _put_run(world: EvidenceWorld) -> None:
    """기본 지식베이스로 평가를 끝낸 실행의 행을 넣는다. 시작하는 경로는 아직 없다."""
    with psycopg.connect(world.database_url) as connection:
        connection.execute(
            "INSERT INTO eval_runs (id, eval_set_id, knowledge_base_id, status, rerank,"
            " started_by_kind, started_by_name, requested_at, started_at)"
            " SELECT %s, %s, id, 'completed', false, 'account', 'bob', %s, %s FROM"
            " knowledge_bases"
            " WHERE is_default",
            (new_id(), UUID(world.set_id), STARTED, STARTED),
        )


REFUSED: Final = [
    pytest.param(_passage(key="없는.md"), "evidence_document_not_found", id="없는 키"),
    pytest.param(_document(source="없는 원천"), "evidence_document_not_found", id="없는 원천"),
    pytest.param(_document(key="deleted.md"), "evidence_document_not_found", id="삭제된 문서"),
    pytest.param(_passage("연차는 16일이다"), "passage_not_in_document", id="없는 글귀"),
    pytest.param(_page(3), "page_not_in_document", id="없는 쪽"),
]


@pytest.mark.parametrize(("evidence", "code"), REFUSED)
def test_문서에_맞지_않는_기대_근거를_적은_질의는_저장하지_않고_어느_것인지_알린다(
    evidence_world: EvidenceWorld, evidence: dict[str, object], code: str
) -> None:
    deleted = seed_document(evidence_world.database_url, "docs", "deleted.md", at=STARTED)
    mark_document_deleted(evidence_world.database_url, deleted, at=STARTED)
    evidence_world.world.clock.advance(timedelta(hours=1))

    response = evidence_world.add(_passage(), evidence)

    assert _refusal(response) == (422, code, 1)
    assert evidence_world.listed() == []
    modified_at = str(evidence_world.read_set()["modified_at"])
    assert datetime.fromisoformat(modified_at) == STARTED


def test_같은_기대_근거가_합쳐져도_요청에_적은_자리로_알린다(
    evidence_world: EvidenceWorld,
) -> None:
    response = evidence_world.add(_passage(), _passage(), _passage("없는 글귀"), _page(9))

    assert _refusal(response) == (422, "passage_not_in_document", 2)


def test_아직_파싱되지_않은_문서의_기대_근거는_저장된다(evidence_world: EvidenceWorld) -> None:
    response = evidence_world.add(_passage("아무 글귀", key="new.md"), _page(9, key="new.md"))

    assert response.status_code == 201, response.text
    assert _problems(response.json()) == [None, None]


def test_낡은_기대_근거를_그대로_두고_꼬리표를_고치면_저장된다(
    evidence_world: EvidenceWorld,
) -> None:
    query_id = evidence_world.added(_passage(), _page())
    evidence_world.reparse(("휴가를 고쳤다", 1))

    response = evidence_world.put(query_id, _body("연차 며칠", _passage(), _page(), tags=("휴가",)))

    assert response.status_code == 200, response.text
    assert response.json()["tags"] == ["휴가"]
    assert _problems(response.json()) == ["passage_not_in_document", "page_not_in_document"]
    assert evidence_world.listed() == [response.json()]


def test_고칠_때는_새로_적은_기대_근거만_확인한다(evidence_world: EvidenceWorld) -> None:
    query_id = evidence_world.added(_passage())
    evidence_world.reparse(("휴가를 고쳤다", 1))

    refused = evidence_world.put(query_id, _body("새 질의", _passage(), _page(5)))
    unchanged = evidence_world.texts()
    changed = evidence_world.put(query_id, _body("새 질의", _passage(), _page(1)))

    assert _refusal(refused) == (422, "page_not_in_document", 1)
    assert unchanged == ["연차 며칠"]
    assert changed.status_code == 200, changed.text
    assert _problems(changed.json()) == ["passage_not_in_document", None]


def test_다른_질의에_있는_낡은_기대_근거도_이_질의에_새로_적으면_거절된다(
    evidence_world: EvidenceWorld,
) -> None:
    evidence_world.added(_passage())
    other = evidence_world.added(_page(1), query="휴가")
    evidence_world.reparse(("휴가를 고쳤다", 1))

    response = evidence_world.put(other, _body("휴가", _page(1), _passage()))

    assert _refusal(response) == (422, "passage_not_in_document", 1)


def test_거절_응답과_로그에_적은_글귀가_남지_않는다(
    log_capture: LogCapture, evidence_world: EvidenceWorld
) -> None:
    marker = "표식글자열"

    response = evidence_world.add(_passage(marker), query=f"{marker} 질의")

    assert _refusal(response) == (422, "passage_not_in_document", 0)
    assert marker not in response.text
    # 로그는 응답 뒤에 찍히므로 거절한 요청의 줄이 올 때까지 기다린다. 줄의 개수로 세지 않는다.
    # 픽스처의 마지막 요청 줄이 준비 단계와 실행 단계 사이에 찍히면 capsys가 닫혀 있어 읽히지
    # 않는다(`.scratch/harness/probes/capsys_phase_gap/gap_plugin.py`).
    rejected_request_id = response.headers["x-request-id"]
    deadline = time.monotonic() + 10
    while rejected_request_id not in {
        line["request_id"] for line in log_capture.events("http_request", count=1)
    }:
        assert time.monotonic() < deadline, "거절한 요청의 http_request 줄이 오지 않았다"
        time.sleep(0.02)
    assert marker not in log_capture.text()


def test_세트_하나는_확인_필요의_수와_지식베이스마다의_문서_수를_낸다(
    evidence_world: EvidenceWorld,
) -> None:
    gone = seed_document(evidence_world.database_url, "docs", "gone.md", at=STARTED)
    evidence_world.added(_passage(), _page(), query="가 질의")
    evidence_world.added(_passage(), _document("gone.md"), query="나 질의")
    evidence_world.added(_document("new.md"), query="다 질의")
    clean = evidence_world.read_set()
    evidence_world.reparse(("휴가", 2))
    mark_document_deleted(evidence_world.database_url, gone, at=STARTED)
    _put_run(evidence_world)

    body = evidence_world.read_set()

    [line] = _ITEMS.validate_python(body["knowledge_bases"])
    assert clean["needs_check"] == {"query_count": 0, "problems": [], "knowledge_base": None}
    assert body["needs_check"] == {
        "query_count": 2,
        "problems": [
            {"problem": "document_deleted", "query_count": 1},
            {"problem": "passage_not_in_document", "query_count": 2},
        ],
        "knowledge_base": {"id": line["id"], "name": "default"},
    }
    # 문서는 a.md, gone.md, new.md 셋이고 gone.md는 삭제됐다.
    assert body["document_count"] == 3
    assert {key: value for key, value in line.items() if key != "id"} == {
        "name": "default",
        "current_version_number": 1,
        "reranker_enabled": True,
        "reindexing": False,
        "document_count": 2,
    }


def test_세트_목록은_세트마다_확인_필요의_수를_낸다(evidence_world: EvidenceWorld) -> None:
    evidence_world.call("POST", SETS, {"name": "빈 세트"})
    evidence_world.added(_passage(), query="가 질의")
    evidence_world.added(_passage(), _page(), query="나 질의")
    evidence_world.added(_document(), query="다 질의")
    evidence_world.reparse(("휴가", 1))

    response = evidence_world.call("GET", SETS)

    rows = _ITEMS.validate_python(response.json()["evaluation_sets"])
    assert [(row["name"], row["needs_check_count"]) for row in rows] == [
        ("빈 세트", 0),
        ("규정", 2),
    ]


def test_질의_목록을_확인_필요만으로_거르고_이어_읽는다(evidence_world: EvidenceWorld) -> None:
    ids = [
        evidence_world.added(_passage(), query="가 질의"),
        evidence_world.added(_document(), query="나 질의"),
        evidence_world.added(_passage(), _document(), query="다 질의"),
        evidence_world.added(_page(2), query="라 질의"),
    ]
    before = evidence_world.texts(needs_check="true")
    evidence_world.reparse(("휴가", 1))

    assert before == []
    assert evidence_world.texts(needs_check="true") == ["가 질의", "다 질의", "라 질의"]
    assert evidence_world.texts(needs_check="false") == evidence_world.texts()
    assert evidence_world.texts(needs_check="true", limit="1", after=ids[0]) == ["다 질의"]
    assert evidence_world.texts(needs_check="true", evidence_kind="document") == ["다 질의"]
    [row] = evidence_world.listed(needs_check="true", evidence_kind="document")
    assert _problems(row) == ["passage_not_in_document", None]


def test_없는_세트를_확인_필요만으로_거르면_404다(evidence_world: EvidenceWorld) -> None:
    response = evidence_world.call(
        "GET", f"{SETS}/{new_id()}/queries", params={"needs_check": "true"}
    )

    assert (response.status_code, response.json()["code"]) == (404, "evaluation_set_not_found")
