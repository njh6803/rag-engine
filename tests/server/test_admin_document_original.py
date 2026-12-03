"""문서의 원본을 내는 관리 API(admin 티켓 18, 명세 "원본 내기"와 Testing Decisions ①).

실제 uvicorn 서버와 실제 `server_path` 커넥터, 실제 작업자(한 번 돌기)를 쓰고 임베딩 서버만
스텁이다. 원본은 쿠키 요청만 받으므로 운영자 계정으로 로그인한 쿠키로 부른다. 올린 PDF와 형식을 속인
HTML, 가져온 PDF가 넣은 그대로 나오는 것, 머리 셋과 `Content-Type`, 키의 마지막 토막에 따옴표와
세미콜론과 한글이 든 파일 이름, 가져온 문서의 파일이 바뀌거나 사라지거나 폴더로 바뀐 때의 409, 임시
삭제한 문서와 지운 원천의 문서, 돌아오지 않는 읽기의 503과 그 기억, 로그에 원본의 내용이 없는 것을
판정한다.
"""

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

import httpx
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
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pull_source_http import SOURCES, create_pull, request
from tests.support.round_trip import RoundTrip, wire_stubs
from tests.support.stuck_folders import STUCK, Gate, install_gate

from rag_engine.app import original as original_use_case

DOCUMENTS = "/api/v1/admin/documents"
FOLDER = "규정집"
READ_TIMEOUT_SECONDS = 1.0
# 기다리지 않고 답해야 하는 요청의 상한. 홀로 돌리면 0.1초 안쪽이다. 기다렸다면 한도(위)에 닿는다.
PROMPT_SECONDS = 0.9 * READ_TIMEOUT_SECONDS + 2.0
SECRET = "비밀-원본-표지-9317"


@dataclass(frozen=True, slots=True)
class Scene:
    trip: RoundTrip
    cookie: dict[str, str]
    parent: Path
    gate: Gate

    @property
    def server(self) -> RunningServer:
        return self.trip.server

    def original(
        self, document_id: str, *, headers: dict[str, str] | None = None
    ) -> httpx.Response:
        return httpx.get(
            f"{self.server.base_url}{DOCUMENTS}/{document_id}/original",
            headers=self.cookie if headers is None else headers,
            timeout=60,
        )

    def document_id(self, source: str, key: str) -> str:
        found = request(self.server, "GET", f"{DOCUMENTS}?source={source}&key={key}").json()
        (document,) = found["documents"]
        return str(document["id"])

    async def sync(self, source: str) -> None:
        accepted = request(self.server, "POST", f"{SOURCES}/{source}/sync")
        assert accepted.status_code == 202
        await self.trip.work()


@pytest.fixture
def scene(
    run_server: Callable[..., RunningServer], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Scene]:
    parent = tmp_path / "sources"
    for folder in (FOLDER, STUCK):
        (parent / folder).mkdir(parents=True)
    monkeypatch.setenv("RAG_SOURCES_DIR", str(parent))
    monkeypatch.setattr(original_use_case, "READ_TIMEOUT_SECONDS", READ_TIMEOUT_SECONDS)
    gate = install_gate(monkeypatch)
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher)
    seed_account(server.settings, "bob", STRONG_PASSWORD)
    with wire_stubs(server) as trip:
        yield Scene(trip, logged_in_cookie(World(server, clock, hasher), "bob"), parent, gate)
    gate.release()


def _pdf(text: str = "제1조 휴가") -> bytes:
    return pdf_bytes([PdfPage(text_block(text, "연차휴가는 있다."))])


async def _pushed(scene: Scene, data: bytes, filename: str, *, key: str | None = None) -> str:
    """수집 API로 올린다. `key`를 주면 그 글이 문서의 키다(폼 전송이 파일 이름의 따옴표를
    바꾼다)."""
    fields = None if key is None else {"key": key}
    response = await scene.trip.ingest_bytes(data, filename, fields)
    assert response.status_code == 202, response.text
    return str(response.json()["document_id"])


def _disposition(response: httpx.Response) -> tuple[str, str]:
    """`Content-Disposition`에서 (`filename=`의 값, `filename*=`를 푼 이름)을 낸다."""
    value = response.headers["content-disposition"]
    assert "\n" not in value
    assert value.startswith('attachment; filename="')
    plain_part, _, extended_part = value.partition("\"; filename*=UTF-8''")
    assert extended_part
    return plain_part.removeprefix('attachment; filename="'), unquote(extended_part)


async def test_올린_PDF의_원본은_넣은_그대로_나오고_머리가_닫혀_있다(scene: Scene) -> None:
    data = _pdf()
    document_id = await _pushed(scene, data, "하위/규정.pdf")

    response = scene.original(document_id)

    assert response.status_code == 200
    assert response.content == data
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"
    assert _disposition(response) == ("__.pdf", "규정.pdf")


async def test_형식을_속인_HTML도_attachment와_nosniff로_나가고_본문은_그대로다(
    scene: Scene,
) -> None:
    html = b"<!doctype html><script>alert(document.cookie)</script>"
    document_id = await _pushed(scene, html, "속임.pdf")

    response = scene.original(document_id)

    assert response.status_code == 200
    assert response.content == html
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"


async def test_PDF가_아닌_형식은_octet_stream으로_나간다(scene: Scene) -> None:
    response = await scene.trip.ingest("매뉴얼", "첫 문단이다.", filename="매뉴얼.docx")
    document_id = str(response.json()["document_id"])

    original = scene.original(document_id)

    assert original.status_code == 200
    assert original.headers["content-type"] == "application/octet-stream"
    assert original.headers["x-content-type-options"] == "nosniff"
    assert _disposition(original)[1] == "매뉴얼.docx"


async def test_키의_마지막_토막에_따옴표와_세미콜론과_한글이_들어도_머리는_한_줄이다(
    scene: Scene,
) -> None:
    name = '보고서 "최종";v2.pdf'
    document_id = await _pushed(scene, _pdf(), "a.pdf", key=f"하위/{name}")

    response = scene.original(document_id)

    assert response.status_code == 200
    plain, extended = _disposition(response)
    assert extended == name
    assert '"' not in plain
    assert plain.isascii()
    assert plain.endswith(";v2.pdf")


async def test_가져온_PDF의_원본은_폴더의_파일과_같다(scene: Scene) -> None:
    data = _pdf()
    (scene.parent / FOLDER / "규정.pdf").write_bytes(data)
    assert create_pull(scene.server, "wiki", FOLDER).status_code == 201
    await scene.sync("wiki")

    response = scene.original(scene.document_id("wiki", "규정.pdf"))

    assert response.status_code == 200
    assert response.content == data
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize("change", ["고침", "지움", "폴더로 바꿈", "링크로 바꿈"])
async def test_동기화_뒤에_파일이_바뀌면_409_original_changed다(scene: Scene, change: str) -> None:
    path = scene.parent / FOLDER / "규정.pdf"
    path.write_bytes(_pdf())
    assert create_pull(scene.server, "wiki", FOLDER).status_code == 201
    await scene.sync("wiki")
    document_id = scene.document_id("wiki", "규정.pdf")
    if change == "고침":
        path.write_bytes(_pdf("제1조 휴가 개정"))
    else:
        path.unlink()
        if change == "폴더로 바꿈":
            path.mkdir()
        if change == "링크로 바꿈":
            outside = scene.parent / "바깥.pdf"
            outside.write_bytes(_pdf())
            path.symlink_to(outside)

    response = scene.original(document_id)

    assert response.status_code == 409
    assert response.json()["code"] == "original_changed"


async def test_임시_삭제한_가져온_문서의_원본은_409_original_unavailable이다(scene: Scene) -> None:
    folder = scene.parent / FOLDER
    (folder / "남김.pdf").write_bytes(_pdf())
    (folder / "지움.pdf").write_bytes(_pdf("제2조 휴가"))
    assert create_pull(scene.server, "wiki", FOLDER).status_code == 201
    await scene.sync("wiki")
    document_id = scene.document_id("wiki", "지움.pdf")
    (folder / "지움.pdf").unlink()
    await scene.sync("wiki")

    response = scene.original(document_id)

    assert response.status_code == 409
    assert response.json()["code"] == "original_unavailable"


async def test_임시_삭제한_밀어_넣은_문서의_원본은_보관한_채_나온다(scene: Scene) -> None:
    data = _pdf()
    document_id = await _pushed(scene, data, "규정.pdf")
    assert (await scene.trip.delete("규정.pdf")).status_code == 204

    response = scene.original(document_id)

    assert response.status_code == 200
    assert response.content == data


async def test_지운_원천의_문서는_409_source_deleted다(scene: Scene) -> None:
    (scene.parent / FOLDER / "규정.pdf").write_bytes(_pdf())
    assert create_pull(scene.server, "wiki", FOLDER).status_code == 201
    await scene.sync("wiki")
    document_id = scene.document_id("wiki", "규정.pdf")
    assert request(scene.server, "DELETE", f"{SOURCES}/wiki").status_code == 202

    response = scene.original(document_id)

    assert response.status_code == 409
    assert response.json()["code"] == "source_deleted"


async def test_없는_문서는_404_document_not_found다(scene: Scene) -> None:
    response = scene.original(str(uuid4()))

    assert response.status_code == 404
    assert response.json()["code"] == "document_not_found"


async def test_관리_토큰과_로그인하지_않은_요청은_원본을_받지_못한다(scene: Scene) -> None:
    document_id = await _pushed(scene, _pdf(), "규정.pdf")
    token = {"Authorization": f"Bearer {scene.server.admin_token}"}

    assert scene.original(document_id, headers=token).status_code == 403
    assert scene.original(document_id, headers={}).status_code == 401


async def test_돌아오지_않는_읽기는_한도_뒤_503이고_이어진_요청은_기다리지_않는다(
    scene: Scene,
) -> None:
    (scene.parent / STUCK / "규정.pdf").write_bytes(_pdf())
    assert create_pull(scene.server, "wiki", STUCK).status_code == 201
    await scene.sync("wiki")
    document_id = scene.document_id("wiki", "규정.pdf")
    scene.gate.arm()

    started = time.monotonic()
    first = scene.original(document_id)
    first_elapsed = time.monotonic() - started
    started = time.monotonic()
    again = scene.original(document_id)
    again_elapsed = time.monotonic() - started

    assert first.status_code == again.status_code == 503
    assert first.json()["code"] == again.json()["code"] == "source_unreadable"
    assert first_elapsed >= READ_TIMEOUT_SECONDS
    assert again_elapsed < PROMPT_SECONDS
    assert len(scene.gate.threads) == 1, "남은 호출이 있는 동안 폴더를 다시 읽었다"


async def test_부분_요청은_받지_않고_언제나_전체를_낸다(scene: Scene) -> None:
    data = _pdf()
    document_id = await _pushed(scene, data, "규정.pdf")

    response = scene.original(document_id, headers={**scene.cookie, "Range": "bytes=0-9"})

    assert response.status_code == 200
    assert response.content == data
    assert "content-range" not in response.headers


async def test_원천의_폴더가_통째로_사라지면_503_source_unreadable이다(
    scene: Scene, tmp_path: Path
) -> None:
    folder = scene.parent / FOLDER
    (folder / "규정.pdf").write_bytes(_pdf())
    assert create_pull(scene.server, "wiki", FOLDER).status_code == 201
    await scene.sync("wiki")
    document_id = scene.document_id("wiki", "규정.pdf")
    (folder / "규정.pdf").rename(tmp_path / "치움.pdf")
    folder.rmdir()

    response = scene.original(document_id)

    assert response.status_code == 503
    assert response.json()["code"] == "source_unreadable"


async def test_원본의_내용은_요청_로그에_남지_않는다(scene: Scene, log_capture: LogCapture) -> None:
    document_id = await _pushed(scene, f"%PDF-1.4 {SECRET}".encode(), "규정.pdf")

    response = scene.original(document_id)

    assert response.status_code == 200
    assert SECRET.encode() in response.content
    # 로그는 응답 뒤에 찍히고, 앞선 로그인·수집 요청의 이벤트가 이미 개수를 채우므로 개수가 아니라
    # 이 요청의 경로가 나타날 때까지 기다린다.
    path = "/api/v1/admin/documents/{document_id}/original"
    deadline = time.monotonic() + 10.0
    while True:
        paths = {event["path"] for event in log_capture.events("http_request", count=1)}
        if path in paths or time.monotonic() > deadline:
            break
        time.sleep(0.02)
    assert path in paths
    assert SECRET not in log_capture.text()
