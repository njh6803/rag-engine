"""끊긴 백업을 닫는 시험이 쓰는 세계(backup-upgrade 티켓 05).

실제 테스트 PostgreSQL 위에 도는 `backup` 작업 행을 직접 놓고(백업을 만드는 길은 아직 없다), 실제
임시 폴더를 백업 폴더로 쓴다. 시계는 시험이 정한 시각이다.
"""

import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.close_interrupted_backups import BackupClosing, close_interrupted_backups
from rag_engine.domain.backups import BackupHeader, BackupStem, BackupTrigger
from rag_engine.domain.entities import Job, JobKind, JobStatus, JsonValue
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import BackupFolder

LEASE_SECONDS = 600.0
CLOSER = "닫는-쪽"
# 시험의 백업이 시작한 때. 작업 담당 기록의 기한은 그 십 분 뒤이고, 닫는 쪽은 한 시간 뒤에 본다.
STARTED = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
LEASE_ENDS = STARTED + timedelta(seconds=LEASE_SECONDS)
LATER = STARTED + timedelta(hours=1)


def write_backup(path: Path, header: bytes, *, extra: int = 0) -> None:
    """머리 정보를 첫 멤버로 담은 작은 zip(압축하지 않는다)을 쓴다. `extra`는 뒤에 붙일 멤버의
    크기다."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("manifest.json", header)
        archive.writestr("database.pgdump", b"d" * extra)


def header_of(job_id: UUID, stem: BackupStem) -> BackupHeader:
    return BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=job_id,
    )


@dataclass(slots=True)
class BackupWorld:
    engine: AsyncEngine
    unit_of_work: PostgresUnitOfWork
    root: Path
    folder: LocalBackupFolder

    async def add_job(
        self,
        *,
        trigger: BackupTrigger = BackupTrigger.NOW,
        schedule_id: UUID | None = None,
        stem: BackupStem | None = None,
        options: dict[str, JsonValue] | None = None,
        status: JobStatus = JobStatus.RUNNING,
        leased_until: datetime | None = LEASE_ENDS,
        started_at: datetime = STARTED,
    ) -> UUID:
        """도는 `backup` 작업 행 하나를 놓는다. `options`를 주면 옵션 칸을 그대로 쓴다."""
        written: dict[str, JsonValue] = {"trigger": trigger.value}
        if schedule_id is not None:
            written["schedule_id"] = str(schedule_id)
        if stem is not None:
            written["stem"] = stem.text
        if options is not None:
            written = options
        job_id = new_id()
        async with self.engine.begin() as connection:
            await connection.execute(
                sa.insert(tables.jobs).values(
                    id=job_id,
                    kind=JobKind.BACKUP.value,
                    options=written,
                    status=status.value,
                    attempts=1 if status is JobStatus.RUNNING else 0,
                    run_after=started_at,
                    leased_until=leased_until,
                    worker_id="만들던-작업자" if status is JobStatus.RUNNING else None,
                    request_id=new_id(),
                    created_at=started_at,
                    started_at=started_at if status is JobStatus.RUNNING else None,
                )
            )
        return job_id

    async def add_schedule(self, name: str) -> UUID:
        schedule_id = new_id()
        async with self.engine.begin() as connection:
            await connection.execute(
                sa.insert(tables.backup_schedules).values(
                    id=schedule_id,
                    name=name,
                    schedule="0 2 * * *",
                    retention=7,
                    enabled=True,
                    next_run_at=LATER,
                    created_at=STARTED,
                    updated_at=STARTED,
                )
            )
        return schedule_id

    async def job(self, job_id: UUID) -> Job:
        async with self.unit_of_work.begin() as transaction:
            found = await transaction.jobs.get(job_id)
        assert found is not None
        return found

    async def close(
        self,
        *,
        now: datetime = LATER,
        closer: str = CLOSER,
        folder: BackupFolder | None = None,
    ) -> list[BackupClosing]:
        return await close_interrupted_backups(
            self.unit_of_work,
            folder if folder is not None else self.folder,
            closer_id=closer,
            now=now,
            lease_seconds=LEASE_SECONDS,
        )

    def names(self) -> list[str]:
        """백업 폴더 바로 아래의 이름을 정렬해 낸다."""
        return sorted(path.name for path in self.root.iterdir())
