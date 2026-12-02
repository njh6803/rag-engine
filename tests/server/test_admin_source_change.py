"""원천 응답의 `change`(admin 명세 "원천 삭제와 복구의 진행", 티켓 19).

실제 uvicorn 서버와 실제 작업자(한 번 돌기)를 쓴다. 원천을 지우거나 복구한 직후 작업자가 돌기
전에는 `change`에 종류와 작업 식별자와 남은 문서 수가 있고, 작업자가 돈 뒤에는 null이다.
"""

import httpx
import psycopg
from tests.harness import RunningServer
from tests.support.round_trip import RoundTrip

SOURCES = "/api/v1/admin/sources"
휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")


def _admin(server: RunningServer, method: str, path: str, **body: object) -> httpx.Response:
    return httpx.request(
        method,
        server.base_url + path,
        headers={"Authorization": f"Bearer {server.admin_token}"},
        json=body if body else None,
        timeout=60,
    )


def _source(server: RunningServer, name: str) -> dict[str, object]:
    response = _admin(server, "GET", f"{SOURCES}/{name}")
    assert response.status_code == 200
    found: dict[str, object] = response.json()
    return found


def _listed(server: RunningServer, name: str) -> dict[str, object]:
    response = _admin(server, "GET", f"{SOURCES}?include_deleted=true")
    assert response.status_code == 200
    return next(found for found in response.json()["sources"] if found["name"] == name)


async def _seed(round_trip: RoundTrip) -> None:
    """원천 `wiki`에 문서 둘을 넣고 색인까지 끝낸다."""
    created = _admin(round_trip.server, "POST", SOURCES, name="wiki", kind="push")
    assert created.status_code == 201
    for key in ("a.docx", "b.docx"):
        response = await round_trip.ingest(*휴가, fields={"key": key, "source": "wiki"})
        assert response.status_code == 202
    await round_trip.work()


async def test_작업이_없는_원천의_change는_null이다(round_trip: RoundTrip) -> None:
    await _seed(round_trip)

    assert _source(round_trip.server, "wiki")["change"] is None
    assert _listed(round_trip.server, "wiki")["change"] is None


async def test_원천을_지운_뒤_작업자가_돌기_전에는_지우는_중과_남은_문서_수를_낸다(
    round_trip: RoundTrip,
) -> None:
    await _seed(round_trip)

    deleted = _admin(round_trip.server, "DELETE", f"{SOURCES}/wiki")

    assert deleted.status_code == 202
    expected = {
        "kind": "delete",
        "job_id": deleted.json()["job_id"],
        "status": "queued",
        "remaining_documents": 2,
    }
    # 지우기를 요청하면 지운 표시는 그 자리에서 붙고 문서는 작업자가 뒤에서 옮긴다.
    assert _source(round_trip.server, "wiki")["deleted_at"] is not None
    assert _source(round_trip.server, "wiki")["change"] == expected
    assert _listed(round_trip.server, "wiki")["change"] == expected
    await round_trip.work()
    assert _source(round_trip.server, "wiki")["change"] is None
    assert _listed(round_trip.server, "wiki")["change"] is None


async def test_원천을_복구한_뒤_작업자가_돌기_전에는_복구하는_중과_남은_문서_수를_낸다(
    round_trip: RoundTrip,
) -> None:
    await _seed(round_trip)
    separate = await round_trip.delete("a.docx", source="wiki")
    assert separate.status_code == 204
    assert _admin(round_trip.server, "DELETE", f"{SOURCES}/wiki").status_code == 202
    await round_trip.work()

    restored = _admin(round_trip.server, "POST", f"{SOURCES}/wiki/restore")

    assert restored.status_code == 202
    # 원천을 지우기 전에 따로 지운 a.docx는 복구 대상이 아니라서 b.docx 하나만 센다.
    expected = {
        "kind": "restore",
        "job_id": restored.json()["job_id"],
        "status": "queued",
        "remaining_documents": 1,
    }
    # 복구를 요청하면 지운 표시는 그 자리에서 걷히고 문서는 작업자가 뒤에서 되살린다.
    assert _source(round_trip.server, "wiki")["deleted_at"] is None
    assert _source(round_trip.server, "wiki")["change"] == expected
    await round_trip.work()
    assert _source(round_trip.server, "wiki")["change"] is None


def _set_job_status(server: RunningServer, status: str) -> None:
    """원천 삭제 작업의 상태를 DB에서 바꿔 도는 중이나 재시도를 다 쓰고 멈춘 모양을 만든다."""
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE jobs SET status = %s, finished_at = CASE WHEN %s = 'failed' THEN now() END"
            " WHERE kind = 'delete_source'",
            [status, status],
        )


async def test_작업이_돌고_있어도_change를_낸다(
    round_trip: RoundTrip,
) -> None:
    await _seed(round_trip)
    deleted = _admin(round_trip.server, "DELETE", f"{SOURCES}/wiki")
    assert deleted.status_code == 202

    _set_job_status(round_trip.server, "running")

    change = _source(round_trip.server, "wiki")["change"]
    assert change == {
        "kind": "delete",
        "job_id": deleted.json()["job_id"],
        "status": "running",
        "remaining_documents": 2,
    }


async def test_재시도를_다_쓰고_멈춘_지우기_작업이면_change는_null이다(
    round_trip: RoundTrip,
) -> None:
    await _seed(round_trip)
    assert _admin(round_trip.server, "DELETE", f"{SOURCES}/wiki").status_code == 202

    _set_job_status(round_trip.server, "failed")

    assert _source(round_trip.server, "wiki")["change"] is None
    assert _listed(round_trip.server, "wiki")["change"] is None
