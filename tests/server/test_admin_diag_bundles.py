"""진단 묶음의 관리 API 경로 넷(diag-bundle 티켓 12, 명세 "관리 API", "묶음 폴더와 묶음의 생애",
"묶음 폴더가 없거나 쓸 수 없을 때", "권한", "오류 코드와 로그", "서버 시험과 계약 시험", 스토리 3,
12, 13, 16, 22, 23, 25, 31).

실제 uvicorn 서버와 실제 테스트 PostgreSQL, 서버 설정이 가리키는 실제 폴더 위에서 돈다. 로그인한
쿠키 요청만 쓴다(`alice`는 시스템 관리자, `bob`은 관리자). 서버가 닿아 보는 포트에는 가짜를 끼워
데이터베이스에 닿는 일을 시험이 정한다. 서버가 작업자 없이 도므로 생성이 201인 것이 곧 대기열을
거치지 않는 증거이고, 작업 표에 줄이 늘지 않은 것도 함께 본다.
"""

import asyncio
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import httpx
import psycopg
import pytest
from tests.harness import LogCapture, RunningServer
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.adapters.diag_bundle_folder import LocalDiagBundleFolder
from rag_engine.domain.diag_bundles import DiagBundleName, DiagFolderError
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.operators import OperatorTier
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

BASE: Final = "/api/v1/admin/diagnostic-bundles"
ADMIN_PAGE_URL: Final = "http://admin:3000"
OLD: Final = "rag-engine-diag-20261201T000000Z-screen.json"
MIDDLE: Final = "rag-engine-diag-20261202T030405Z-command.json"
NEW: Final = "rag-engine-diag-20261203T120000Z-screen.json"
NAME_PATTERN: Final = r"^rag-engine-diag-\d{8}T\d{6}Z-screen\.json$"
MARKER: Final = "표지-ZXQ-예외의-글"
SECRET: Final = "SECRET-PASSWORD"
UNAVAILABLE_CODE: Final = "diagnostic_folder_unavailable"


class FakeReach:
    """닿아 보는 포트의 가짜. 서버와 시험이 한 프로세스라 시험이 스레드 신호로 멈추고 푼다."""

    def __init__(self) -> None:
        self.result = ReachResult(reason=None, host="postgres", port=5432)
        self.error: BaseException | None = None
        self.hold = False
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = 0
        self.http_urls: list[str] = []

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        """임베딩 서버와 리랭커의 건강 확인(티켓 08)이 부른다. 닿은 것으로 답하고 주소를 적는다."""
        self.http_urls.append(url)
        parts = urlsplit(url)
        return ReachResult(None, parts.hostname or "", parts.port or 80, 200)

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        self.calls += 1
        self.entered.set()
        if self.error is not None:
            raise self.error
        # 시험이 풀 때까지 이벤트 루프를 막지 않고 기다린다. 끊겨 취소되면 여기서 끝난다.
        while self.hold and not self.release.is_set():
            await asyncio.sleep(0.01)
        return self.result


@pytest.fixture
def reach() -> FakeReach:
    return FakeReach()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    path = tmp_path / "diag"
    path.mkdir()
    return path


@pytest.fixture
def world(
    run_server: Callable[..., RunningServer],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    folder: Path,
    reach: FakeReach,
) -> World:
    sources = tmp_path / "sources"
    sources.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(sources))
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(
        clock=clock,
        hasher=hasher,
        diag_dir=folder,
        admin_page_url=ADMIN_PAGE_URL,
        service_reach=reach,
    )
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


def _url(world: World, suffix: str = "") -> str:
    return world.server.base_url + BASE + suffix


def _check(
    name: str = "database",
    status: str = "ok",
    code: JsonValue = "ok",
    message: JsonValue = "데이터베이스에 연결됩니다.",
) -> dict[str, JsonValue]:
    return {
        "name": name,
        "status": status,
        "code": code,
        "message": message,
        "details": {"host": "postgres", "port": 5432, "stage": None},
    }


def _put(folder: Path, name: str, *checks: dict[str, JsonValue], **top: JsonValue) -> Path:
    """묶음 파일 하나를 폴더에 직접 둔다(명령이 쓴 파일이나 앞 릴리스의 파일을 흉내 낸다)."""
    document: dict[str, JsonValue] = {
        "format": 1,
        "created_at": "2026-12-01T00:00:00Z",
        "created_via": "screen",
        "checks": list(checks),
        "release": ["rag-engine 0.1.0"],
    }
    path = folder / name
    path.write_bytes(
        (json.dumps({**document, **top}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return path


def _jobs(world: World) -> int:
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute(b"SELECT count(*) FROM jobs").fetchone()
    assert row is not None
    count = row[0]
    assert isinstance(count, int)
    return count


# ---------------------------------------------------------------- 생성


def test_생성은_201로_새_묶음의_이름과_점검_결과를_답하고_폴더에_파일이_생긴다(
    world: World, folder: Path, reach: FakeReach
) -> None:
    jobs_before = _jobs(world)

    response = httpx.post(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 201, response.text
    body = response.json()
    assert list(body) == ["name", "created_at", "created_via", "size_bytes", "checks"]
    assert body["created_via"] == "screen"
    # 점검은 데이터베이스, 마이그레이션, Qdrant, 색인, 임베딩, 리랭커, 원천 폴더, 관리자 페이지
    # 여덟이다(티켓 06~09, 11, qdrant-search 23). 서버가 가진 엔진으로 시험 DB의 모양 번호,
    # 지식베이스 보고, 지식베이스에 적힌 주소, 원천을 읽는다. 기본 지식베이스에 문서가 없어 색인
    # 점검이 문제이고, 임베딩 서버와 리랭커는 가짜가 닿은 것으로 답한다.
    assert [(check["name"], check["status"], check["code"]) for check in body["checks"]] == [
        ("database", "ok", "ok"),
        ("migration", "ok", "ok"),
        ("qdrant", "ok", "ok"),
        ("index", "problem", "no_documents"),
        ("embedding", "ok", "ok"),
        ("reranker", "ok", "ok"),
        ("sources", "ok", "ok"),
        ("admin_page", "ok", "ok"),
    ]
    assert len(reach.http_urls) >= 2, "임베딩 서버와 리랭커의 건강 확인에 닿아 봤다"
    assert f"{ADMIN_PAGE_URL}/login" in reach.http_urls, "서버가 설정의 관리자 페이지 주소로 닿았다"
    assert all(set(check) == {"name", "status", "code", "message"} for check in body["checks"])
    assert all(check["message"] != "" for check in body["checks"])
    written = folder / body["name"]
    assert written.is_file(), f"묶음 파일이 폴더에 없다: {sorted(p.name for p in folder.iterdir())}"
    assert written.stat().st_size == body["size_bytes"]
    assert [path.name for path in folder.iterdir()] == [body["name"]], "임시 파일이 남지 않는다"
    assert _jobs(world) == jobs_before, "작업 대기열에 줄을 넣지 않는다"
    # 사실 칸 settings는 서버가 읽은 설정을 분류해 싣는다(티켓 11의 배선).
    document = json.loads(written.read_text(encoding="utf-8"))
    values = {entry["name"]: entry["value"] for entry in document["settings"]["values"]}
    assert values["RAG_ADMIN_PAGE_URL"] == "admin:3000"
    assert "RAG_DATABASE_URL" in document["settings"]["withheld"]
    # 서버는 이 키를 Qdrant에 실어 보냈다(점검이 정상이다). 묶음에는 남지 않는다.
    assert world.server.settings.qdrant_api_key not in written.read_text(encoding="utf-8")


def test_작업자를_띄우지_않은_서버도_생성에_바로_201이다(world: World, reach: FakeReach) -> None:
    response = httpx.post(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 201
    assert reach.calls == 1, "요청을 받은 서버가 그 자리에서 점검했다"


def test_점검에_문제가_있어도_묶음을_썼으면_201이다(
    world: World, reach: FakeReach, folder: Path
) -> None:
    reach.result = ReachResult(reason=UnreachableReason.REFUSED, host="postgres", port=5432)

    response = httpx.post(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 201
    check = response.json()["checks"][0]
    assert (check["status"], check["code"]) == ("problem", "database_unreachable")
    assert len(list(folder.iterdir())) == 1


def test_생성의_점검마다_로그와_묶음_로그가_남고_원인_문장은_없다(
    log_capture: LogCapture, world: World
) -> None:
    response = httpx.post(_url(world), headers=logged_in_cookie(world))
    body = response.json()

    finished = log_capture.events("diag_check_finished", count=1)
    created = log_capture.events("diag_bundle_created", count=1)

    assert (finished[0]["check"], finished[0]["status"], finished[0]["code"]) == (
        "database",
        "ok",
        "ok",
    )
    assert created[0]["bundle"] == body["name"]
    assert created[0]["via"] == "screen"
    assert created[0]["size_bytes"] == body["size_bytes"]
    assert isinstance(created[0]["duration_ms"], int | float)
    cause = body["checks"][0]["message"]
    assert cause not in log_capture.text(), f"원인 문장이 로그에 실렸다: {cause!r}"


# ---------------------------------------------------------------- 생성의 잠금


def test_앞선_생성이_끝나기_전에_온_생성은_409로_바로_답하고_끝난_뒤에는_201이다(
    world: World, reach: FakeReach, folder: Path
) -> None:
    reach.hold = True
    headers = logged_in_cookie(world)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(httpx.post, _url(world), headers=headers, timeout=30)
        assert reach.entered.wait(10), "첫 요청이 점검에 들어가지 않았다"

        started = time.monotonic()
        second = httpx.post(_url(world), headers=headers)
        waited = time.monotonic() - started

        assert second.status_code == 409, second.text
        assert second.json()["code"] == "diagnostic_bundle_in_progress"
        assert waited < 5, f"409를 바로 답하지 않았다({waited:.1f}초)"
        assert list(folder.iterdir()) == [], "붙잡힌 동안 둘째 요청이 묶음을 쓰지 않는다"
        reach.release.set()
        assert first.result(timeout=30).status_code == 201

    third = httpx.post(_url(world), headers=headers)
    assert third.status_code == 201
    assert reach.calls == 2, "409로 답한 요청은 점검하지 않았다"


def test_첫_요청이_끊긴_뒤에도_처리가_끝나면_다음_요청이_201이다(
    world: World, reach: FakeReach
) -> None:
    reach.hold = True
    headers = logged_in_cookie(world)
    with pytest.raises(httpx.TimeoutException):
        httpx.post(_url(world), headers=headers, timeout=0.5)
    assert reach.entered.wait(10)
    reach.release.set()

    deadline = time.monotonic() + 10
    while True:
        response = httpx.post(_url(world), headers=headers)
        if response.status_code == 201:
            break
        assert response.status_code == 409, response.text
        assert time.monotonic() < deadline, "끊긴 요청의 잠금이 풀리지 않았다"
        time.sleep(0.05)


# ---------------------------------------------------------------- 쓰기 실패와 비밀


def test_폴더를_확인한_뒤_쓰기가_실패하면_503_write_failed이고_점검_로그가_남는다(
    log_capture: LogCapture, world: World, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object, **__: object) -> None:
        raise DiagFolderError("진단 묶음 폴더에 쓰지 못했다")

    monkeypatch.setattr(LocalDiagBundleFolder, "write", fail)

    response = httpx.post(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 503
    assert response.json()["code"] == "diagnostic_bundle_write_failed"
    assert list(folder.iterdir()) == []
    assert log_capture.events("diag_check_finished", count=1)[0]["check"] == "database"
    failed = log_capture.events("diag_bundle_failed", count=1)
    assert failed[0]["via"] == "screen"
    assert "diag_bundle_created" not in log_capture.text()


def test_표지를_넣은_예외가_나도_응답과_로그에_표지가_없고_점검은_internal_error다(
    log_capture: LogCapture, world: World, reach: FakeReach, folder: Path
) -> None:
    reach.error = RuntimeError(f"접속 실패 {MARKER} postgresql://rag:{SECRET}@db/rag")

    response = httpx.post(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 201
    check = response.json()["checks"][0]
    assert (check["status"], check["code"]) == ("unchecked", "internal_error")
    failed = log_capture.events("diag_check_failed", count=1)
    assert (failed[0]["check"], failed[0]["error_class"]) == ("database", "RuntimeError")
    log_capture.events("diag_bundle_created", count=1)
    bundle = next(folder.iterdir()).read_text(encoding="utf-8")
    for text in (response.text, log_capture.text(), bundle):
        assert MARKER not in text
        assert SECRET not in text


# ---------------------------------------------------------------- 목록


def test_묶음이_없으면_diagnostic_bundles가_비고_latest는_null이다(world: World) -> None:
    response = httpx.get(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 200
    assert response.json() == {
        "diagnostic_bundles": [],
        "retention": 10,
        "timezone": world.server.settings.schedule_timezone,
        "latest": None,
    }


def test_목록은_최근_것부터_명령이_쓴_묶음도_함께_내고_가장_최근_묶음의_점검_결과를_낸다(
    world: World, folder: Path
) -> None:
    _put(folder, OLD, _check())
    _put(folder, MIDDLE, _check(status="problem", code="database_unreachable", message="닿지 못함"))
    newest = _put(
        folder,
        NEW,
        _check(message="연결됩니다."),
        _check(name="알수없는점검", status="이상", code=7, message=None),
    )
    (folder / (OLD + ".partial")).write_bytes(b"x")
    (folder / "notes.txt").write_bytes(b"x")
    (folder / "rag-engine-diag-20261204T000000Z-screen.json.bak").write_bytes(b"x")
    (folder / "sub").mkdir()

    response = httpx.get(_url(world), headers=logged_in_cookie(world))

    assert response.status_code == 200, response.text
    body = response.json()
    assert list(body) == ["diagnostic_bundles", "retention", "timezone", "latest"]
    assert [item["name"] for item in body["diagnostic_bundles"]] == [NEW, MIDDLE, OLD]
    assert [item["created_via"] for item in body["diagnostic_bundles"]] == [
        "screen",
        "command",
        "screen",
    ]
    assert body["diagnostic_bundles"][0] == {
        "name": NEW,
        "created_at": "2026-12-03T12:00:00Z",
        "created_via": "screen",
        "size_bytes": newest.stat().st_size,
    }
    assert body["diagnostic_bundles"][1]["created_at"] == "2026-12-02T03:04:05Z"
    assert body["retention"] == 10
    assert body["timezone"] == world.server.settings.schedule_timezone
    latest = body["latest"]
    assert list(latest) == ["name", "created_at", "checks"]
    assert (latest["name"], latest["created_at"]) == (NEW, "2026-12-03T12:00:00Z")
    assert latest["checks"] == [
        {"name": "database", "status": "ok", "code": "ok", "message": "연결됩니다."}
    ], "이름을 모르는 점검은 넘기고 details는 싣지 않는다"


def test_모르는_칸과_모르는_결과_코드가_든_가장_최근_묶음도_읽는다(
    world: World, folder: Path
) -> None:
    _put(
        folder,
        NEW,
        _check(code="다음-릴리스의-코드", message="새 문장", status="unused"),
        future={"새": "칸"},
    )

    latest = httpx.get(_url(world), headers=logged_in_cookie(world)).json()["latest"]

    assert latest["checks"] == [
        {
            "name": "database",
            "status": "unused",
            "code": "다음-릴리스의-코드",
            "message": "새 문장",
        }
    ]


def test_이름을_아는_점검이_빠진_묶음은_남은_점검으로_읽는다(world: World, folder: Path) -> None:
    _put(folder, NEW)

    latest = httpx.get(_url(world), headers=logged_in_cookie(world)).json()["latest"]

    assert latest["checks"] == []


@pytest.mark.parametrize(
    "content",
    [
        pytest.param("{ json이 아니다".encode(), id="json이아님"),
        pytest.param(json.dumps({"format": 2, "checks": []}).encode(), id="format2"),
        pytest.param(json.dumps({"format": 1, "checks": "없음"}).encode(), id="checks가목록아님"),
        pytest.param(
            json.dumps({"format": 1, "checks": [{**_check(), "status": "fine"}]}).encode(),
            id="status가넷밖",
        ),
        pytest.param(
            json.dumps({"format": 1, "checks": [{**_check(), "code": 7}]}).encode(),
            id="code가글아님",
        ),
        pytest.param(
            json.dumps({"format": 1, "checks": [{**_check(), "message": "\ud800"}]}).encode(),
            id="message에짝없는서로게이트",
        ),
    ],
)
def test_깨진_파일이_가장_최근이면_checks만_null이고_목록은_그대로다(
    world: World, folder: Path, content: bytes
) -> None:
    _put(folder, OLD, _check())
    (folder / NEW).write_bytes(content)

    body = httpx.get(_url(world), headers=logged_in_cookie(world)).json()

    assert [item["name"] for item in body["diagnostic_bundles"]] == [NEW, OLD]
    assert body["latest"]["name"] == NEW
    assert body["latest"]["checks"] is None


def test_가장_최근이_아닌_묶음이_깨져_있어도_가장_최근의_점검_결과는_읽는다(
    world: World, folder: Path
) -> None:
    (folder / OLD).write_bytes("{ 깨졌다".encode())
    _put(folder, NEW, _check())

    latest = httpx.get(_url(world), headers=logged_in_cookie(world)).json()["latest"]

    assert latest["name"] == NEW
    assert latest["checks"] is not None


# ---------------------------------------------------------------- 내려받기


def test_내려받기는_파일의_바이트를_그대로_답하고_응답_머리_넷이_맞다(
    world: World, folder: Path
) -> None:
    path = _put(folder, MIDDLE, _check())

    response = httpx.get(_url(world, "/" + MIDDLE), headers=logged_in_cookie(world))

    assert response.status_code == 200, response.text
    assert response.content == path.read_bytes()
    assert response.headers["content-type"] == "application/json"
    assert response.headers["content-disposition"] == f'attachment; filename="{MIDDLE}"'
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"


def test_방금_만든_묶음을_내려받을_수_있다(world: World) -> None:
    headers = logged_in_cookie(world)
    created = httpx.post(_url(world), headers=headers).json()

    response = httpx.get(_url(world, "/" + created["name"]), headers=headers)

    assert response.status_code == 200
    assert len(response.content) == created["size_bytes"]
    assert json.loads(response.content)["created_via"] == "screen"


def test_없는_묶음을_내려받으면_404_diagnostic_bundle_not_found다(world: World) -> None:
    response = httpx.get(_url(world, "/" + OLD), headers=logged_in_cookie(world))

    assert response.status_code == 404
    assert response.json()["code"] == "diagnostic_bundle_not_found"


# ---------------------------------------------------------------- 삭제


def test_삭제는_204이고_그_묶음만_사라지며_이름을_로그에_남긴다(
    log_capture: LogCapture, world: World, folder: Path
) -> None:
    _put(folder, OLD, _check())
    _put(folder, NEW, _check())

    response = httpx.delete(_url(world, "/" + OLD), headers=logged_in_cookie(world))

    assert response.status_code == 204
    assert response.content == b""
    assert [path.name for path in folder.iterdir()] == [NEW]
    deleted = log_capture.events("diag_bundle_deleted", count=1)
    assert deleted[0]["name"] == OLD


def test_없는_묶음을_삭제하면_404이고_두_번째_삭제도_404다(world: World, folder: Path) -> None:
    _put(folder, OLD, _check())
    headers = logged_in_cookie(world)

    assert httpx.delete(_url(world, "/" + OLD), headers=headers).status_code == 204
    again = httpx.delete(_url(world, "/" + OLD), headers=headers)

    assert again.status_code == 404
    assert again.json()["code"] == "diagnostic_bundle_not_found"


# ---------------------------------------------------------------- 이름의 꼴


BAD_NAMES: Final = [
    pytest.param("notes.json", id="다른이름"),
    pytest.param("rag-engine-diag-20261201T000000Z-other.json", id="모르는길"),
    pytest.param("rag-engine-diag-20261340T000000Z-screen.json", id="없는날짜"),
    pytest.param(OLD + "%0A", id="끝에줄바꿈"),
    pytest.param(OLD + ".partial", id="임시파일"),
    pytest.param(OLD.upper(), id="대문자"),
    pytest.param(OLD.replace("20261201", "２０２６１２０１"), id="유니코드숫자"),
    pytest.param("%5C..%5Csecret.json", id="역슬래시"),
]


@pytest.mark.parametrize("name", BAD_NAMES)
def test_꼴이_틀린_이름은_폴더를_보기_전에_422이고_아무것도_건드리지_않는다(
    world: World, folder: Path, name: str
) -> None:
    _put(folder, OLD, _check())
    headers = logged_in_cookie(world)

    for response in (
        httpx.get(_url(world, "/" + name), headers=headers),
        httpx.delete(_url(world, "/" + name), headers=headers),
    ):
        assert response.status_code == 422, f"{name}: {response.status_code} {response.text}"
        assert response.json()["code"] == "validation_error"
    assert [path.name for path in folder.iterdir()] == [OLD]


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("..%2Fsecret.json", id="상위폴더"),
        pytest.param("%2E%2E%2Fsecret.json", id="인코딩한점"),
        pytest.param("%2Fetc%2Fpasswd", id="절대경로"),
    ],
)
def test_묶음_폴더_밖을_가리키는_이름은_파일을_내지도_지우지도_못한다(
    world: World, folder: Path, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = folder.parent / "secret.json"
    outside.write_text("바깥 파일의 내용", encoding="utf-8")
    headers = logged_in_cookie(world)
    reached: list[str] = []
    original_read = LocalDiagBundleFolder.read
    original_delete = LocalDiagBundleFolder.delete

    def spy_read(self: LocalDiagBundleFolder, target: DiagBundleName) -> bytes:
        reached.append(f"read {target.text}")
        return original_read(self, target)

    def spy_delete(self: LocalDiagBundleFolder, target: DiagBundleName) -> None:
        reached.append(f"delete {target.text}")
        original_delete(self, target)

    monkeypatch.setattr(LocalDiagBundleFolder, "read", spy_read)
    monkeypatch.setattr(LocalDiagBundleFolder, "delete", spy_delete)

    downloaded = httpx.get(_url(world, "/" + name), headers=headers)
    deleted = httpx.delete(_url(world, "/" + name), headers=headers)

    assert downloaded.status_code in (404, 422), downloaded.status_code
    assert deleted.status_code in (404, 405, 422), deleted.status_code
    assert reached == [], f"폴더 밖을 가리키는 이름이 폴더까지 갔다: {reached}"
    assert "바깥 파일의 내용" not in downloaded.text
    assert outside.read_text(encoding="utf-8") == "바깥 파일의 내용"


# ---------------------------------------------------------------- 묶음 폴더를 쓸 수 없을 때


@pytest.fixture(params=["설정없음", "경로없음", "폴더아님"])
def unavailable_world(
    request: pytest.FixtureRequest,
    run_server: Callable[..., RunningServer],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    reach: FakeReach,
) -> World:
    sources = tmp_path / "sources"
    sources.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(sources))
    overrides: dict[str, object] = {}
    if request.param == "경로없음":
        overrides["diag_dir"] = tmp_path / "없는-폴더"
    elif request.param == "폴더아님":
        not_folder = tmp_path / "파일"
        not_folder.write_bytes(b"x")
        overrides["diag_dir"] = not_folder
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, service_reach=reach, **overrides)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


def test_묶음_폴더를_쓸_수_없으면_네_경로_모두_503_diagnostic_folder_unavailable이다(
    unavailable_world: World, reach: FakeReach
) -> None:
    headers = logged_in_cookie(unavailable_world)

    responses = [
        httpx.get(_url(unavailable_world), headers=headers),
        httpx.post(_url(unavailable_world), headers=headers),
        httpx.get(_url(unavailable_world, "/" + OLD), headers=headers),
        httpx.delete(_url(unavailable_world, "/" + OLD), headers=headers),
    ]

    for response in responses:
        assert response.status_code == 503, response.text
        assert response.json()["code"] == UNAVAILABLE_CODE
    assert reach.calls == 0, "폴더를 확인하기 전에 점검하지 않는다"


def test_폴더를_쓸_수_없어도_꼴이_틀린_이름은_폴더를_보기_전에_422다(
    unavailable_world: World,
) -> None:
    headers = logged_in_cookie(unavailable_world)

    absent_date = "rag-engine-diag-20261340T000000Z-screen.json"

    response = httpx.get(_url(unavailable_world, "/" + absent_date), headers=headers)

    assert response.status_code == 422, f"폴더를 먼저 봤다: {response.status_code}"


def test_폴더를_쓸_수_없어도_릴리스_정보는_그대로_답한다(unavailable_world: World) -> None:
    response = httpx.get(
        unavailable_world.server.base_url + "/api/v1/admin/release",
        headers=logged_in_cookie(unavailable_world),
    )

    assert response.status_code == 200


# ---------------------------------------------------------------- 권한


@pytest.mark.parametrize(
    ("method", "suffix"),
    [
        pytest.param("GET", "", id="목록"),
        pytest.param("POST", "", id="생성"),
        pytest.param("GET", "/" + OLD, id="내려받기"),
        pytest.param("DELETE", "/" + OLD, id="삭제"),
    ],
)
def test_네_경로_모두_관리자의_쿠키와_인증_토큰은_403이고_로그인하지_않은_요청은_401이다(
    world: World, reach: FakeReach, folder: Path, method: str, suffix: str
) -> None:
    _put(folder, OLD, _check())

    bob = httpx.request(method, _url(world, suffix), headers=logged_in_cookie(world, "bob"))
    token = httpx.request(
        method,
        _url(world, suffix),
        headers={"Authorization": f"Bearer {world.server.admin_token}"},
    )
    anonymous = httpx.request(method, _url(world, suffix))

    assert bob.status_code == 403, f"관리자의 쿠키가 열었다: {bob.status_code}"
    assert token.status_code == 403, f"인증 토큰이 열었다: {token.status_code}"
    assert anonymous.status_code == 401
    assert reach.calls == 0, "거절한 요청이 점검을 돌렸다"
    assert [path.name for path in folder.iterdir()] == [OLD], "거절한 요청이 폴더를 바꿨다"
