"""문서 하나 다시 수집의 왕복(admin 티켓 17, 명세 "Testing Decisions"의 ① 표 다시 수집 세 줄).

실제 uvicorn 서버와 실제 작업자(한 번 돌기), 실제 `server_path` 커넥터와 임시 폴더
(`RAG_SOURCES_DIR`)를 쓰고 임베딩 서버만 스텁이다. 실패한 문서와 건너뛴 문서는 202와 곧바로
`waiting`이고 작업자를 돌리면 상태가 바뀐다. 성공한 문서와 임시 삭제한 문서는 409
`document_not_retryable`이다. 가져온 문서의 파일을 지운 뒤에는 문서가 지워지지 않고
`source_changed`로 끝나고, 넣은 뒤 작업자가 돌기 전에 지운 문서는 작업이 끝난 뒤에도 지워진 채다.
"""

import time
from pathlib import Path

import httpx
import pytest
from tests.harness import LogCapture, RunningServer
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pull_source_http import SOURCES, create_pull, request
from tests.support.round_trip import RoundTrip

DOCUMENTS = "/api/v1/admin/documents"
JOBS = "/api/v1/admin/jobs"
FOLDER = "규정집"
KEY = "암호.pdf"
REMAINING = "남는.pdf"
깨진_DOCX = "docx가 아닌 바이트".encode()
암호_PDF = pdf_bytes([PdfPage(text_block("제1조 휴가"))], user_password="secret")
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")


def _reingest(server: RunningServer, document_id: object) -> httpx.Response:
    return request(server, "POST", f"{DOCUMENTS}/{document_id}/reingest")


def _document(server: RunningServer, document_id: object) -> dict[str, object]:
    response = request(server, "GET", f"{DOCUMENTS}/{document_id}")
    assert response.status_code == 200
    body: dict[str, object] = response.json()
    return body


def _job(server: RunningServer, job_id: object) -> dict[str, object]:
    response = request(server, "GET", f"{JOBS}/{job_id}")
    assert response.status_code == 200
    body: dict[str, object] = response.json()["job"]
    return body


async def _broken(round_trip: RoundTrip) -> str:
    """파싱이 영구 실패해 화면이 `failed`로 보이는 문서를 만들고 그 ID를 낸다."""
    ingested = await round_trip.ingest_bytes(깨진_DOCX, "깨진.docx")
    assert ingested.status_code == 202
    await round_trip.work()
    document_id: str = ingested.json()["document_id"]
    assert _document(round_trip.server, document_id)["overall_status"] == "failed"
    return document_id


@pytest.fixture
def parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "sources"
    (path / FOLDER).mkdir(parents=True)
    (path / FOLDER / KEY).write_bytes(암호_PDF)
    monkeypatch.setenv("RAG_SOURCES_DIR", str(path))
    return path


async def test_실패한_문서는_202와_함께_곧바로_대기이고_작업자를_돌리면_상태가_바뀐다(
    round_trip: RoundTrip,
) -> None:
    document_id = await _broken(round_trip)

    accepted = _reingest(round_trip.server, document_id)

    assert accepted.status_code == 202
    body = accepted.json()
    assert body["document"]["id"] == document_id
    assert (body["document"]["status"], body["document"]["overall_status"]) == (
        "received",
        "waiting",
    )
    assert (body["document"]["error_code"], body["document"]["overall_error_code"]) == (None, None)
    job = _job(round_trip.server, body["job_id"])
    assert (job["kind"], job["status"], job["document_id"]) == (
        "index_document",
        "queued",
        document_id,
    )
    assert await round_trip.work() == 1
    again = _job(round_trip.server, body["job_id"])
    assert (again["status"], again["last_error_code"]) == ("failed", "parse_failed")
    assert _document(round_trip.server, document_id)["overall_status"] == "failed"


async def test_건너뛴_문서는_202와_함께_곧바로_대기이고_작업자를_돌리면_다시_건너뛴다(
    round_trip: RoundTrip,
) -> None:
    ingested = await round_trip.ingest_bytes(암호_PDF, "암호.pdf")
    document_id = ingested.json()["document_id"]
    await round_trip.work()
    skipped = _document(round_trip.server, document_id)
    assert (skipped["overall_status"], skipped["skip_reason"]) == ("skipped", "encrypted")

    accepted = _reingest(round_trip.server, document_id)

    assert accepted.status_code == 202
    document = accepted.json()["document"]
    assert (document["overall_status"], document["skip_reason"]) == ("waiting", None)
    assert await round_trip.work() == 1
    after = _document(round_trip.server, document_id)
    assert (after["overall_status"], after["skip_reason"]) == ("skipped", "encrypted")
    assert _job(round_trip.server, accepted.json()["job_id"])["status"] == "succeeded"


async def test_성공한_문서는_409_document_not_retryable이다(round_trip: RoundTrip) -> None:
    ingested = await round_trip.ingest(*휴가)
    document_id = ingested.json()["document_id"]
    await round_trip.work()
    assert _document(round_trip.server, document_id)["overall_status"] == "indexed"

    refused = _reingest(round_trip.server, document_id)

    assert (refused.status_code, refused.json()["code"]) == (409, "document_not_retryable")
    assert refused.headers["content-type"].startswith("application/problem+json")
    assert _document(round_trip.server, document_id)["overall_status"] == "indexed"


async def test_임시_삭제한_문서는_409_document_not_retryable이다(round_trip: RoundTrip) -> None:
    document_id = await _broken(round_trip)
    assert (await round_trip.delete("깨진.docx")).status_code == 204

    refused = _reingest(round_trip.server, document_id)

    assert (refused.status_code, refused.json()["code"]) == (409, "document_not_retryable")


async def test_대기_중인_문서는_409_document_not_retryable이다(round_trip: RoundTrip) -> None:
    ingested = await round_trip.ingest(*휴가)

    refused = _reingest(round_trip.server, ingested.json()["document_id"])

    assert (refused.status_code, refused.json()["code"]) == (409, "document_not_retryable")


async def test_없는_식별자는_404_document_not_found다(round_trip: RoundTrip) -> None:
    refused = _reingest(round_trip.server, "00000000-0000-7000-8000-000000000000")

    assert (refused.status_code, refused.json()["code"]) == (404, "document_not_found")


async def test_지운_원천의_문서는_409_source_deleted다(round_trip: RoundTrip) -> None:
    created = request(round_trip.server, "POST", SOURCES, name="wiki", kind="push")
    assert created.status_code == 201
    ingested = await round_trip.ingest_bytes(깨진_DOCX, "깨진.docx", {"source": "wiki"})
    await round_trip.work()
    document_id = ingested.json()["document_id"]
    assert request(round_trip.server, "DELETE", f"{SOURCES}/wiki").status_code == 202

    refused = _reingest(round_trip.server, document_id)

    assert (refused.status_code, refused.json()["code"]) == (409, "source_deleted")


async def test_가져온_문서의_파일을_지운_뒤_다시_수집하면_문서가_남고_source_changed로_끝난다(
    parent: Path, round_trip: RoundTrip
) -> None:
    # "빈 목록도 반영"을 켜지 않은 동기화는 후보가 0건이면 지우지 않고 실패로 끝난다(`sync_source`의
    # `_guard_empty_list`). 지우기가 보호에 막히지 않도록 남는 파일을 하나 둔다.
    (parent / FOLDER / REMAINING).write_bytes(암호_PDF)
    assert create_pull(round_trip.server, "wiki", FOLDER).status_code == 201
    accepted = request(round_trip.server, "POST", f"{SOURCES}/wiki/sync")
    assert accepted.status_code == 202
    await round_trip.work()
    documents = request(round_trip.server, "GET", f"{DOCUMENTS}?source=wiki").json()["documents"]
    (listed,) = [document for document in documents if document["key"] == KEY]
    assert listed["overall_status"] == "skipped"
    (parent / FOLDER / KEY).unlink()

    reingested = _reingest(round_trip.server, listed["id"])

    assert reingested.status_code == 202
    assert reingested.json()["document"]["overall_status"] == "waiting"
    assert await round_trip.work() == 1
    job = _job(round_trip.server, reingested.json()["job_id"])
    assert (job["status"], job["last_error_code"]) == ("failed", "source_changed")
    after = _document(round_trip.server, listed["id"])
    assert (after["overall_status"], after["overall_error_code"]) == ("failed", "source_changed")
    assert after["deleted_at"] is None

    # 다음 동기화가 원천에서 사라진 그 문서를 지운다(명세 "다시 수집"의 표).
    assert request(round_trip.server, "POST", f"{SOURCES}/wiki/sync").status_code == 202
    await round_trip.work()
    swept = _document(round_trip.server, listed["id"])
    assert (swept["overall_status"], swept["deleted_at"] is not None) == ("deleted", True)


@pytest.mark.usefixtures("parent")
async def test_일시_중지한_원천의_문서도_받는다(round_trip: RoundTrip) -> None:
    assert create_pull(round_trip.server, "wiki", FOLDER).status_code == 201
    request(round_trip.server, "POST", f"{SOURCES}/wiki/sync")
    await round_trip.work()
    (listed,) = request(round_trip.server, "GET", f"{DOCUMENTS}?source=wiki").json()["documents"]
    assert request(round_trip.server, "POST", f"{SOURCES}/wiki/pause").status_code == 200

    accepted = _reingest(round_trip.server, listed["id"])

    assert accepted.status_code == 202
    assert accepted.json()["document"]["overall_status"] == "waiting"


async def test_넣은_뒤_작업자가_돌기_전에_지운_문서는_작업이_끝난_뒤에도_지워진_채다(
    round_trip: RoundTrip,
) -> None:
    document_id = await _broken(round_trip)
    accepted = _reingest(round_trip.server, document_id)
    assert accepted.status_code == 202
    assert (await round_trip.delete("깨진.docx")).status_code == 204

    # 삭제가 대기 중인 작업을 지우므로 돌 작업이 없다. 작업이 지워진 문서를 만나 아무것도 쓰지 않고
    # 끝나는 동작은 앱 시험(`test_reingest_document.py`)이 작업을 먼저 꺼내 고정한다.
    assert await round_trip.work() == 0

    after = _document(round_trip.server, document_id)
    assert (after["status"], after["overall_status"]) == ("deleted", "deleted")
    assert after["deleted_at"] is not None


async def test_reader_토큰은_403이다(round_trip: RoundTrip) -> None:
    document_id = await _broken(round_trip)
    token = await round_trip.issue_reader("default")

    refused = httpx.post(
        round_trip.server.base_url + f"{DOCUMENTS}/{document_id}/reingest",
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )

    assert refused.status_code == 403
    assert _document(round_trip.server, document_id)["overall_status"] == "failed"


async def test_요청_로그에_경로의_틀만_남고_문서_식별자는_남지_않는다(
    round_trip: RoundTrip, log_capture: LogCapture
) -> None:
    document_id = await _broken(round_trip)

    assert _reingest(round_trip.server, document_id).status_code == 202

    wanted = "/api/v1/admin/documents/{document_id}/reingest"
    deadline = time.monotonic() + 10
    while wanted not in {event["path"] for event in log_capture.events("http_request", count=1)}:
        assert time.monotonic() < deadline, "경로의 틀이 든 요청 로그가 오지 않았다"
        time.sleep(0.02)
    paths = [str(event["path"]) for event in log_capture.events("http_request", count=1)]
    assert not [path for path in paths if path.endswith("/reingest") and document_id in path]
