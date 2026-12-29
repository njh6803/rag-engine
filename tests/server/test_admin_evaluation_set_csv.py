"""평가 세트를 CSV로 올리고 내려받는 관리 API(eval-screen 티켓 06, 명세 "CSV", "관리 API").

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. 로그인한 관리자(`bob`)의 쿠키 요청을 쓴다.
CSV의 규칙 표는 `tests/domain/test_evaluation_csv.py`가 보고, 여기서는 올린 결과와 저장, 거절,
응답의 모양을 본다.
"""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final

import httpx
import psycopg
import pytest
from pydantic import TypeAdapter
from tests.harness import LogCapture, RunningServer
from tests.support.evaluation_documents import seed_content, seed_document
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.domain.evaluation_csv import CSV_MAX_BYTES
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorTier

SETS: Final = "/api/v1/admin/evaluation-sets"
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)
HEADER: Final = "query,group,style,tags,source,key,passage,page"
_ITEMS: Final = TypeAdapter(list[dict[str, object]])


@dataclass(frozen=True, slots=True)
class CsvWorld:
    """원천 `docs`에 1쪽이 "휴가", 2쪽이 "연차는 15일이다"인 문서 `a.md`가 있다."""

    world: World

    @property
    def database_url(self) -> str:
        return self.world.server.settings.database_url

    def url(self, path: str) -> str:
        return self.world.server.base_url + path

    def get(self, path: str) -> httpx.Response:
        return httpx.get(self.url(path), headers=logged_in_cookie(self.world, "bob"))

    def upload(self, path: str, data: bytes, **fields: str) -> httpx.Response:
        return httpx.post(
            self.url(path),
            headers=logged_in_cookie(self.world, "bob"),
            files={"file": ("questions.csv", data, "text/csv")},
            data=fields,
            timeout=60,
        )

    def create(self, data: bytes, name: str = "규정") -> httpx.Response:
        return self.upload(f"{SETS}/imports", data, name=name)

    def created(self, data: bytes, name: str = "규정") -> str:
        response = self.create(data, name)
        assert response.status_code == 201, response.text
        found: str = response.json()["evaluation_set"]["id"]
        return found

    def add_to(self, set_id: str, data: bytes, mode: str) -> httpx.Response:
        return self.upload(f"{SETS}/{set_id}/imports", data, mode=mode)

    def queries(self, set_id: str) -> list[dict[str, object]]:
        response = self.get(f"{SETS}/{set_id}/queries")
        assert response.status_code == 200, response.text
        return _ITEMS.validate_python(response.json()["evaluation_queries"])

    def texts(self, set_id: str) -> list[object]:
        return [row["query"] for row in self.queries(set_id)]

    def modified_at(self, set_id: str) -> datetime:
        return datetime.fromisoformat(self.get(f"{SETS}/{set_id}").json()["modified_at"])

    def set_names(self) -> list[object]:
        response = self.get(SETS)
        assert response.status_code == 200, response.text
        return [row["name"] for row in response.json()["evaluation_sets"]]


def _world(run_server: Callable[..., RunningServer], **settings: object) -> CsvWorld:
    clock, hasher = FakeClock(STARTED), RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, **settings)
    url = server.settings.database_url
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    a_md = seed_document(url, "docs", "a.md", at=STARTED)
    seed_content(url, a_md, ("휴가", 1), ("연차는 15일이다", 2), parsed_at=STARTED)
    return CsvWorld(World(server, clock, hasher))


@pytest.fixture
def csv_world(run_server: Callable[..., RunningServer]) -> CsvWorld:
    return _world(run_server)


def _csv(*lines: str) -> bytes:
    return ("\r\n".join((HEADER, *lines)) + "\r\n").encode()


def _plain(*queries: str) -> bytes:
    """질의마다 문서만 적은 기대 근거 하나."""
    return _csv(*(f"{query},,,,docs,a.md,," for query in queries))


def _code(response: httpx.Response) -> tuple[int, str | None]:
    """거절을 기대한 요청이 성공하면 `code`가 없다. 그때도 단언의 실패 설명이 찍히게 None을 준다."""
    return response.status_code, response.json().get("code")


def _content(rows: list[dict[str, object]]) -> list[tuple[object, ...]]:
    return [
        (
            row["query"],
            row["style"],
            row["tags"],
            [
                (item["kind"], item["source"], item["key"], item["passage"], item["page"])
                for item in _ITEMS.validate_python(row["evidence"])
            ],
        )
        for row in rows
    ]


def test_CSV로_새_세트를_만들면_올린_수와_확인_필요를_낸다(csv_world: CsvWorld) -> None:
    data = _csv(
        "연차는 며칠인가요?,,,휴가,docs,a.md,연차는 15일이다,",
        "출장비 정산 방법,,,,docs,a.md,,2",
        "근거 둘,g,문장형,,docs,a.md,,",
        ",g,,,docs,missing.md,,",
        "없는 글귀,,키워드형,,docs,a.md,없는 글귀다,",
    )

    response = csv_world.create(data)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["evaluation_set"]["name"] == "규정"
    assert {
        key: body[key]
        for key in (
            "received_line_count",
            "query_count",
            "evidence_count",
            "document_only_evidence_count",
            "estimated_style_count",
        )
    } == {
        "received_line_count": 5,
        "query_count": 4,
        "evidence_count": 5,
        "document_only_evidence_count": 2,
        "estimated_style_count": 2,
    }
    assert body["needs_check"]["query_count"] == 2
    assert {item["problem"]: item["query_count"] for item in body["needs_check"]["problems"]} == {
        "document_not_found": 1,
        "passage_not_in_document": 1,
    }
    assert body["needs_check"]["knowledge_base"] is None
    rows = csv_world.queries(body["evaluation_set"]["id"])
    assert [(row["query"], row["style"], row["style_auto"]) for row in rows] == [
        ("연차는 며칠인가요?", "sentence", True),
        ("출장비 정산 방법", "keyword", True),
        ("근거 둘", "sentence", False),
        ("없는 글귀", "keyword", False),
    ]


def test_설명과_함께_만들고_만든_때가_수정한_때다(csv_world: CsvWorld) -> None:
    response = csv_world.upload(
        f"{SETS}/imports", _plain("질문"), name="  규정  질의 ", description="설명"
    )

    created = response.json()["evaluation_set"]
    assert (created["name"], created["description"]) == ("규정 질의", "설명")
    assert datetime.fromisoformat(created["modified_at"]) == STARTED


def test_CP949로_저장한_파일을_읽는다(csv_world: CsvWorld) -> None:
    data = _plain("연차 며칠").decode().encode("cp949")

    set_id = csv_world.created(data)

    assert csv_world.texts(set_id) == ["연차 며칠"]


def test_틀린_줄이_있으면_틀린_곳을_알리고_아무것도_저장하지_않는다(
    log_capture: LogCapture, csv_world: CsvWorld
) -> None:
    marker = "표식글자열"
    data = _csv(
        f"{marker} 하나,,문장,,docs,,{marker} 글귀,",
        f"{marker} 둘,,,,docs,a.md,{marker} 글귀,1",
    )

    response = csv_world.create(data)

    assert _code(response) == (422, "csv_invalid")
    body = response.json()
    assert body["line_errors"] == [
        {"line": 2, "column": "style", "reason": "style_unknown", "value": "문장", "cells": None},
        {"line": 2, "column": "key", "reason": "required", "value": None, "cells": None},
        {
            "line": 3,
            "column": "passage",
            "reason": "passage_and_page",
            "value": None,
            "cells": None,
        },
    ]
    assert (body["error_count"], body["bad_line_count"]) == (3, 2)
    assert marker not in response.text
    assert csv_world.set_names() == []
    log_capture.events("http_request", count=4)
    assert marker not in log_capture.text()


def test_틀린_곳은_긴_값을_50자까지만_싣고_긴_질의는_싣지_않는다(csv_world: CsvWorld) -> None:
    style, query = "가" * 200, "나" * 3000

    response = csv_world.create(_csv(f"{query},,{style},,docs,a.md,,"))

    assert _code(response) == (422, "csv_invalid")
    values = [item["value"] for item in response.json()["line_errors"]]
    assert values == [None, style[:50]]
    assert "나" * 100 not in response.text


def test_머리_줄만_있는_파일로_모두_바꾸면_질의가_남지_않는다(csv_world: CsvWorld) -> None:
    set_id = csv_world.created(_plain("가", "나"))

    response = csv_world.add_to(set_id, _csv(), "replace")

    assert response.status_code == 200, response.text
    assert response.json()["query_count"] == 0
    assert csv_world.texts(set_id) == []


def test_UTF8도_CP949도_아닌_파일은_거절한다(csv_world: CsvWorld) -> None:
    response = csv_world.create(b"\xff\xff\xff")

    assert _code(response) == (422, "csv_not_decodable")
    assert csv_world.set_names() == []


def test_10MiB를_넘는_파일은_413이다(csv_world: CsvWorld) -> None:
    data = _plain("질문").ljust(CSV_MAX_BYTES + 1, b"\n")

    response = csv_world.create(data)

    assert _code(response) == (413, "upload_too_large")
    assert csv_world.set_names() == []


def test_10MiB까지는_받는다(csv_world: CsvWorld) -> None:
    data = _plain("질문").ljust(CSV_MAX_BYTES, b"\n")

    assert csv_world.create(data).status_code == 201


def test_새_세트의_질의가_상한을_넘으면_세트를_만들지_않는다(
    run_server: Callable[..., RunningServer],
) -> None:
    world = _world(run_server, evaluation_max_queries=2)

    response = world.create(_plain("가", "나", "다"))

    assert _code(response) == (422, "too_many_queries")
    assert (response.json()["max_queries"], response.json()["excess"]) == (2, 1)
    assert world.set_names() == []


def test_덧붙이기는_지금_있는_수를_더해_상한을_본다(
    run_server: Callable[..., RunningServer],
) -> None:
    world = _world(run_server, evaluation_max_queries=3)
    set_id = world.created(_plain("가", "나"))
    world.world.clock.advance(timedelta(hours=1))

    refused = world.add_to(set_id, _plain("다", "라"), "append")

    assert _code(refused) == (422, "too_many_queries"), f"덧붙이기 응답 {refused.status_code}"
    assert (refused.json()["max_queries"], refused.json()["excess"]) == (3, 1)
    assert world.texts(set_id) == ["가", "나"]
    assert world.modified_at(set_id) == STARTED
    replaced = world.add_to(set_id, _plain("다", "라", "마"), "replace")
    assert replaced.status_code == 200, replaced.text


def test_덧붙이기는_뒤에_더하고_같은_질의를_합치지_않는다(csv_world: CsvWorld) -> None:
    set_id = csv_world.created(_plain("가", "나"))
    csv_world.world.clock.advance(timedelta(hours=1))

    response = csv_world.add_to(set_id, _plain("나", "다"), "append")

    assert response.status_code == 200, response.text
    assert response.json()["query_count"] == 2
    assert csv_world.texts(set_id) == ["가", "나", "나", "다"]
    modified_after = csv_world.modified_at(set_id) - STARTED
    assert modified_after == timedelta(hours=1), f"수정한 때가 만든 때에서 {modified_after} 지났다"
    assert datetime.fromisoformat(
        response.json()["evaluation_set"]["modified_at"]
    ) == STARTED + timedelta(hours=1)


def test_모두_바꾸기는_파일의_질의만_남긴다(csv_world: CsvWorld) -> None:
    set_id = csv_world.created(_plain("가", "나"))
    csv_world.world.clock.advance(timedelta(hours=1))

    response = csv_world.add_to(set_id, _plain("다"), "replace")

    assert response.status_code == 200, response.text
    assert csv_world.texts(set_id) == ["다"]
    assert csv_world.modified_at(set_id) == STARTED + timedelta(hours=1)


@pytest.mark.parametrize("mode", ["replace", "append"])
def test_틀린_줄이_든_파일은_있는_세트를_바꾸지_않는다(mode: str, csv_world: CsvWorld) -> None:
    set_id = csv_world.created(_plain("가", "나"))
    csv_world.world.clock.advance(timedelta(hours=1))

    response = csv_world.add_to(set_id, _csv("다,,,,docs,,,"), mode)

    assert _code(response) == (422, "csv_invalid")
    assert csv_world.texts(set_id) == ["가", "나"]
    assert csv_world.modified_at(set_id) == STARTED


def test_같은_이름의_세트가_있으면_409이고_새로_만들지_않는다(csv_world: CsvWorld) -> None:
    set_id = csv_world.created(_plain("가"))

    response = csv_world.create(_plain("나"))

    assert _code(response) == (409, "evaluation_set_name_taken")
    assert csv_world.set_names() == ["규정"]
    assert csv_world.texts(set_id) == ["가"]


def test_이름이_규칙에_어긋나면_422다(csv_world: CsvWorld) -> None:
    response = csv_world.create(_plain("가"), name="   ")

    assert _code(response) == (422, "validation_error")
    assert csv_world.set_names() == []


def test_없는_세트에는_올리지도_내려받지도_못한다(csv_world: CsvWorld) -> None:
    missing = str(new_id())

    assert _code(csv_world.add_to(missing, _plain("가"), "append")) == (
        404,
        "evaluation_set_not_found",
    )
    assert _code(csv_world.get(f"{SETS}/{missing}/export")) == (404, "evaluation_set_not_found")


def test_내려받은_파일을_모두_바꾸기로_올리면_같고_자동_표시만_사라진다(
    csv_world: CsvWorld,
) -> None:
    set_id = csv_world.created(
        _csv(
            '=합계는 몇인가요?,,,"계약, -5",docs,a.md,연차는 15일이다,',
            "근거 둘,g,,,docs,a.md,,2",
            ",g,,,docs,missing.md,,",
        ),
        name="내려받기/세트",
    )
    before = csv_world.queries(set_id)

    exported = csv_world.get(f"{SETS}/{set_id}/export")

    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("text/csv")
    assert exported.headers["cache-control"] == "private, no-store"
    disposition = exported.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "%EB%82%B4%EB%A0%A4%EB%B0%9B%EA%B8%B0_%EC%84%B8%ED%8A%B8.csv" in disposition
    assert exported.content.startswith(chr(0xFEFF).encode())
    assert "'=합계는" in exported.content.decode()
    assert csv_world.add_to(set_id, exported.content, "replace").status_code == 200
    after = csv_world.queries(set_id)
    assert _content(after) == _content(before)
    assert any(row["style_auto"] for row in before)
    assert not any(row["style_auto"] for row in after)


def test_질의가_없는_세트는_머리_줄만_내려받는다(csv_world: CsvWorld) -> None:
    created = httpx.post(
        csv_world.url(SETS),
        headers=logged_in_cookie(csv_world.world, "bob"),
        json={"name": "빈 세트"},
    )

    exported = csv_world.get(f"{SETS}/{created.json()['id']}/export")

    assert exported.content.decode("utf-8-sig") == HEADER + "\r\n"


def test_동시에_덧붙여도_질의_수의_상한을_넘지_않는다(
    run_server: Callable[..., RunningServer],
) -> None:
    world = _world(run_server, evaluation_max_queries=1)
    created = httpx.post(
        world.url(SETS), headers=logged_in_cookie(world.world, "bob"), json={"name": "빈 세트"}
    )
    set_id: str = created.json()["id"]
    cookie = logged_in_cookie(world.world, "bob")

    def append(query: str) -> httpx.Response:
        return httpx.post(
            world.url(f"{SETS}/{set_id}/imports"),
            headers=cookie,
            files={"file": ("q.csv", _plain(query), "text/csv")},
            data={"mode": "append"},
            timeout=30,
        )

    with (
        ThreadPoolExecutor(max_workers=2) as pool,
        psycopg.connect(world.database_url) as holder,
    ):
        # 세트의 행을 잡아 두면 두 요청이 모두 잠금에서 기다린다. 잠근 뒤에 다시 세지 않으면 둘 다
        # 0건을 보고 들어간다.
        holder.execute("SELECT 1 FROM eval_sets FOR UPDATE")
        futures = [pool.submit(append, query) for query in ("가", "나")]
        _wait_until_requests_wait_for_locks(world, 2)
        holder.commit()
        responses = [future.result() for future in futures]

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [200, 422], f"동시 덧붙이기 상태 {statuses}"
    refused = next(response for response in responses if response.status_code == 422)
    assert _code(refused) == (422, "too_many_queries")
    assert len(world.queries(set_id)) == 1


def _wait_until_requests_wait_for_locks(world: CsvWorld, count: int) -> None:
    with psycopg.connect(world.database_url, autocommit=True) as observer:
        for _ in range(400):
            waiting = observer.execute(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE wait_event_type = 'Lock' AND datname = current_database()"
            ).fetchone()
            if waiting is not None and waiting[0] >= count:
                return
            threading.Event().wait(0.025)
    pytest.fail("요청이 행 잠금에서 기다리지 않았다")
