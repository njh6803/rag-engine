"""백업을 만드는 차례의 시험이 쓰는 세계(backup-upgrade 티켓 06).

실제 테스트 PostgreSQL 위에 `backup` 작업 행을 도는 상태로 넣고, 실제 임시 폴더에 쓰고, 도구는 가짜
도구(`fake_pg_tool.py`)를 앞머리에 끼워 띄운다. 가짜를 끼우는 자리는 시계, 도구의 앞머리, 남은
자리를 읽는 함수 셋이다. 시험이 따로 부르는 꾸러미(`deps`)를 고쳐 쓰는 일은 `replace`로 한다.
"""

import asyncio
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import LEASE_SECONDS, STARTED

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.blob_store import LocalBlobSource
from rag_engine.adapters.pg_tools import PgTools
from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.create_backup import BackupResult, CreateBackupDeps, create_backup
from rag_engine.domain.backups import BackupJobOptions, BackupStem, BackupTrigger
from rag_engine.domain.entities import Job
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import ToolStderr

FAKE_TOOL = Path(__file__).parent / "fake_pg_tool.py"
FAKE_DATABASE_URL = "postgresql://user:secret@127.0.0.1:5432/db"
WORKER = "만드는-쪽"
# 시험이 만드는 백업의 줄기. 시각은 시험의 시계가 가리키는 때다.
STEM = BackupStem(STARTED, "command")


def never_stops() -> asyncio.Event:
    return asyncio.Event()


@dataclass(slots=True)
class BackupMaker:
    engine: AsyncEngine
    unit_of_work: PostgresUnitOfWork
    root: Path
    data_dir: Path
    free_space: Callable[[Path], int] = field(default=lambda _folder: 1 << 60)
    # 기한 늘리기를 도는 주기의 바탕. 작게 두면 늘리기가 시험 안에서 몇 번 돈다.
    lease_seconds: float = LEASE_SECONDS

    @property
    def folder(self) -> LocalBackupFolder:
        return LocalBackupFolder(self.root, self.free_space)

    def deps(self, *, stderr: ToolStderr = ToolStderr.DISCARD) -> CreateBackupDeps:
        return CreateBackupDeps(
            unit_of_work=self.unit_of_work,
            folder=self.folder,
            tools=PgTools(FAKE_DATABASE_URL, prefix=[sys.executable, str(FAKE_TOOL)]),
            blobs=LocalBlobSource(self.data_dir),
            release="1.2.0",
            schema_revision="0007",
            tool_stderr=stderr,
            lease_seconds=self.lease_seconds,
            clock=lambda: STARTED,
        )

    def put_blob(self, key: str, data: bytes) -> None:
        path = self.data_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    async def start(
        self,
        stem: BackupStem | None = STEM,
        *,
        trigger: BackupTrigger = BackupTrigger.COMMAND,
        worker: str = WORKER,
        schedule_id: UUID | None = None,
    ) -> tuple[Job, BackupJobOptions]:
        """도는 `backup` 작업 행을 하나 넣는다. 줄기를 주지 않으면 옵션 칸에 줄기를 적지 않는다.
        예약이 시킨 작업이면 `trigger`와 함께 예약의 ID를 준다."""
        options = BackupJobOptions(
            trigger, schedule_id=schedule_id, stem=None if stem is None else stem.text
        )
        async with self.unit_of_work.begin() as transaction:
            job = await transaction.jobs.start_backup_job(
                options.to_mapping(), worker, new_id(), STARTED, self.lease_seconds
            )
        assert job is not None
        return job, options

    async def run(
        self,
        job: Job,
        options: BackupJobOptions,
        *,
        deps: CreateBackupDeps | None = None,
        stop: asyncio.Event | None = None,
    ) -> BackupResult:
        return await create_backup(
            deps if deps is not None else self.deps(),
            job,
            options,
            stop=stop if stop is not None else never_stops(),
        )

    async def row(self, job: Job) -> Job:
        async with self.unit_of_work.begin() as transaction:
            found = await transaction.jobs.get(job.id)
        assert found is not None
        return found

    async def take_over(self, job: Job, *, at: datetime = STARTED) -> None:
        """다른 쪽이 그 작업을 끊긴 것으로 보고 가져간 것처럼 담당과 시도 횟수를 바꾼다."""
        async with self.engine.begin() as connection:
            await connection.execute(
                sa.update(tables.jobs)
                .where(tables.jobs.c.id == job.id)
                .values(worker_id="가져간-쪽", attempts=tables.jobs.c.attempts + 1, leased_until=at)
            )

    def names(self) -> list[str]:
        return sorted(path.name for path in self.root.iterdir())


async def until(condition: Callable[[], bool], *, timeout: float = 30.0) -> None:
    """조건이 참이 될 때까지 이벤트 루프를 놓아 주며 기다린다. 시간이 지나면 실패한다."""
    waited = 0.0
    while not condition():
        assert waited < timeout, "기다린 조건이 시간 안에 참이 되지 않았다"
        await asyncio.sleep(0.02)
        waited += 0.02
