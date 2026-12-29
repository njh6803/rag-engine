"""'모두 다시 수집'의 왕복(qdrant-search 티켓 06, 명세 "관리 API"와 "실패한 문서를 한꺼번에 다시
수집하기").

실제 uvicorn 서버와 실제 작업자(한 번 돌기), 실제 테스트 PostgreSQL을 쓰고 임베딩 서버만 스텁이다.
대시보드의 `failed_documents`를 읽고, 요청 하나를 보내고, 다시 읽는다. `reader` 토큰은 403이다.
"""

from typing import Final

import httpx
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pull_source_http import request
from tests.support.round_trip import RoundTrip

DOCUMENTS: Final = "/api/v1/admin/documents"
REINGEST_FAILED: Final = "/api/v1/admin/documents/reingest-failed"
DASHBOARD: Final = "/api/v1/admin/dashboard"
깨진_DOCX: Final = "docx가 아닌 바이트".encode()
암호_PDF: Final = pdf_bytes([PdfPage(text_block("제1조 휴가"))], user_password="secret")


def _get(round_trip: RoundTrip, path: str) -> dict[str, object]:
    response = request(round_trip.server, "GET", path)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


async def test_대시보드의_실패_수를_보고_한_번에_모두_다시_수집한다(
    round_trip: RoundTrip,
) -> None:
    broken = [
        (await round_trip.ingest_bytes(깨진_DOCX, name)).json()["document_id"]
        for name in ("가.docx", "나.docx")
    ]
    skipped = (await round_trip.ingest_bytes(암호_PDF, "암호.pdf")).json()["document_id"]
    await round_trip.work()
    assert _get(round_trip, DASHBOARD)["failed_documents"] == {
        "searchable": 0,
        "not_searchable": 2,
        "not_searchable_all_by_model": False,
        "reasons": [{"error_code": "parse_failed", "documents": 2}],
        "other_reason_count": 0,
        "other_document_count": 0,
    }

    accepted = request(round_trip.server, "POST", REINGEST_FAILED)

    assert (accepted.status_code, accepted.json()) == (202, {"reingested": 2, "remaining": 0})
    for document_id in broken:
        assert _get(round_trip, f"{DOCUMENTS}/{document_id}")["overall_status"] == "waiting"
    assert _get(round_trip, f"{DOCUMENTS}/{skipped}")["overall_status"] == "skipped"
    after = _get(round_trip, DASHBOARD)["failed_documents"]
    assert after == {
        "searchable": 0,
        "not_searchable": 0,
        "not_searchable_all_by_model": False,
        "reasons": [],
        "other_reason_count": 0,
        "other_document_count": 0,
    }
    again = request(round_trip.server, "POST", REINGEST_FAILED)
    assert (again.status_code, again.json()) == (202, {"reingested": 0, "remaining": 0})


async def test_reader_토큰은_403이고_실패_문서는_그대로다(round_trip: RoundTrip) -> None:
    broken = (await round_trip.ingest_bytes(깨진_DOCX, "가.docx")).json()["document_id"]
    await round_trip.work()
    token = await round_trip.issue_reader("default")

    refused = httpx.post(
        round_trip.server.base_url + REINGEST_FAILED,
        headers={"Authorization": f"Bearer {token}"},
        timeout=60,
    )

    assert refused.status_code == 403
    assert _get(round_trip, f"{DOCUMENTS}/{broken}")["overall_status"] == "failed"
