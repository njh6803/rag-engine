"""'지금 백업' 요청(backup-upgrade 명세 "관리 API"의 `create_backup`, "한 번에 하나와 끊긴 백업").

대기 중인 `backup` 작업 하나를 넣는다. 만드는 일은 이 요청이 아니라 작업자가 그 작업을 꺼내 한다.
작업의 옵션 칸에는 `trigger`만 적고 줄기는 적지 않는다(작업자가 꺼낸 뒤 적는다). 대기 중이거나 도는
백업 작업이 이미 있으면 작업 표의 유일 색인이 넣기를 막아 `backup_in_progress`로 거절한다. 새 장치를
짓지 않는다. 작업자가 꺼져 있으면 그 작업은 대기 중으로 남고, 그동안의 '지금 백업'은 거절된다.
"""

from datetime import datetime
from uuid import UUID

from rag_engine.domain.backups import BackupJobOptions, BackupTrigger
from rag_engine.domain.entities import Job
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import UnitOfWork


async def request_backup_now(unit_of_work: UnitOfWork, *, request_id: UUID, now: datetime) -> Job:
    """'지금 백업' 작업을 대기열에 넣어 그 작업을 낸다. 대기 중이거나 도는 백업 작업이 있으면
    `backup_in_progress`다(`RequestError`)."""
    options = BackupJobOptions(BackupTrigger.NOW)
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.enqueue_backup(options.to_mapping(), request_id, now)
    if job is None:
        raise RequestError(
            ErrorCode.BACKUP_IN_PROGRESS,
            "대기 중이거나 도는 백업이 있어 지금 백업을 시작할 수 없다",
        )
    return job
