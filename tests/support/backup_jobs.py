"""시험이 `backup` 작업 행을 테스트 데이터베이스에 직접 넣는 도구.

원본 지우기 미루기(backup-upgrade 티켓 04)의 시험은 도는 상태나 대기 중인 `backup` 작업 행을 이
도구로 넣는다. 작업 행의 상태를 마음대로 정해야 해서, 작업을 넣는 실제 길(`request_backup_now`)을
거치지 않는다.
"""

from datetime import datetime, timedelta

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW

from rag_engine.domain.entities import JobStatus
from rag_engine.domain.identifiers import new_id


async def add_backup_job(
    engine: AsyncEngine, status: JobStatus, *, leased_until: datetime | None = None
) -> None:
    """`backup` 작업 행 하나를 넣는다. 도는 상태면 기한(`leased_until`)을 주지 않을 때 `NOW`의
    한 시간 뒤로 둔다. 기한이 지난 도는 작업을 만들려면 지난 시각을 준다."""
    running = status is JobStatus.RUNNING
    lease = (leased_until or NOW + timedelta(hours=1)) if running else None
    async with engine.begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO jobs (id, kind, status, attempts, run_after, leased_until, worker_id,"
                " request_id, created_at, started_at)"
                " VALUES (:id, 'backup', :status, :attempts, :now, :leased_until, :worker_id,"
                " :request_id, :now, :started_at)"
            ),
            {
                "id": new_id(),
                "status": status.value,
                "attempts": 1 if running else 0,
                "now": NOW,
                "leased_until": lease,
                "worker_id": "worker-backup" if running else None,
                "request_id": new_id(),
                "started_at": NOW if running else None,
            },
        )


async def finish_backup_jobs(engine: AsyncEngine, status: JobStatus) -> None:
    """들어 있는 `backup` 작업을 모두 끝난 상태(`succeeded`나 `failed`)로 닫는다."""
    async with engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE jobs SET status = :status, finished_at = :now WHERE kind = 'backup'"),
            {"status": status.value, "now": NOW},
        )
