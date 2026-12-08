"""대시보드를 읽을 때 끊긴 백업을 닫는다(backup-upgrade 티켓 05, 스토리 27, 28).

실제 uvicorn 서버와 실제 테스트 PostgreSQL, 서버 설정이 가리키는 실제 폴더 위에서 돈다. 도는
`backup` 작업 행을 기한이 지난 채로 놓고 대시보드를 읽는다. 닫는 일이 멈춰도 대시보드는 200으로
답해야 한다.
"""

from datetime import UTC, datetime
from typing import Final

import httpx
import psycopg
from psycopg.types.json import Jsonb
from tests.harness import RunningServer

from rag_engine.domain.backups import BackupStem
from rag_engine.domain.identifiers import new_id

DASHBOARD: Final = "/api/v1/admin/dashboard"
# 서버의 시계는 실제 시각이라 시작과 기한은 한참 지난 때로 놓는다.
STARTED: Final = "2026-12-06T17:00:00+00:00"
LEASE_ENDS: Final = "2026-12-06T17:10:00+00:00"
STEM: Final = BackupStem(datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC), "now")


def _read(server: RunningServer) -> httpx.Response:
    return httpx.get(
        server.base_url + DASHBOARD, headers={"Authorization": f"Bearer {server.admin_token}"}
    )


def _add_dead_backup(server: RunningServer, stem: BackupStem) -> str:
    job_id = str(new_id())
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            (
                "INSERT INTO jobs (id, kind, options, status, attempts, run_after, leased_until,"
                " worker_id, request_id, created_at, started_at)"
                " VALUES (%s, 'backup', %s, 'running', 1, %s, %s, '만들던-작업자', %s, %s, %s)"
            ).encode(),
            (
                job_id,
                Jsonb({"trigger": "now", "stem": stem.text}),
                STARTED,
                LEASE_ENDS,
                str(new_id()),
                STARTED,
                STARTED,
            ),
        )
    return job_id


def _job(server: RunningServer, job_id: str) -> tuple[str, str | None, dict[str, object]]:
    with psycopg.connect(server.settings.database_url) as connection:
        row = connection.execute(
            b"SELECT status, last_error_code, options FROM jobs WHERE id = %s", (job_id,)
        ).fetchone()
    assert row is not None
    return row[0], row[1], row[2]


def test_대시보드를_읽으면_끊긴_백업을_닫는다(server: RunningServer) -> None:
    folder = server.settings.backup_dir
    folder.mkdir()
    job_id = _add_dead_backup(server, STEM)
    (folder / STEM.partial_name).write_bytes(b"half")

    response = _read(server)

    assert response.status_code == 200
    assert _job(server, job_id)[:2] == ("failed", "interrupted")
    assert sorted(path.name for path in folder.iterdir()) == [STEM.failure_name]


def test_partial을_지우지_못해_닫기가_멈춰도_대시보드는_200으로_답한다(
    server: RunningServer,
) -> None:
    folder = server.settings.backup_dir
    folder.mkdir()
    job_id = _add_dead_backup(server, STEM)
    (folder / STEM.partial_name).mkdir()

    response = _read(server)

    assert response.status_code == 200
    status, code, options = _job(server, job_id)
    assert (status, code) == ("running", None)
    assert options["close_stopped"] is True


def test_백업_폴더가_없어도_대시보드는_200으로_답한다(server: RunningServer) -> None:
    response = _read(server)

    assert response.status_code == 200
