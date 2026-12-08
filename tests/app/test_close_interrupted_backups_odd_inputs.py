"""끊긴 백업 닫기가 이상한 입력을 만났을 때(backup-upgrade 티켓 05 셀프 리뷰 명세 축).

사람이 둔 실패 기록, 꼴이 어긋난 파일, 이름이 꼴에 맞지 않는 예약처럼 닫는 쪽이 정하지 않은 입력이
닫기를 죽여 작업을 영영 도는 상태로 남기면, 그 기한이 지날 때마다 같은 자리에서 또 죽어 다음
백업이 영영 막힌다. 어떤 입력에서도 작업은 닫혀야 한다.
"""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import STARTED, BackupWorld

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.close_interrupted_backups import BackupClosing, ClosingKind
from rag_engine.domain.backups import BackupFailureRecord, BackupStem, BackupTrigger
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.errors import ErrorCode

STEM = BackupStem(STARTED, "now")


@pytest.fixture
def world(engine: AsyncEngine, tmp_path: Path) -> BackupWorld:
    root = tmp_path / "backups"
    root.mkdir()
    return BackupWorld(engine, PostgresUnitOfWork(engine), root, LocalBackupFolder(root))


def _put_record(world: BackupWorld, code: str) -> None:
    record = BackupFailureRecord(
        name=STEM.backup_name,
        started_at=STARTED,
        finished_at=STARTED,
        trigger=BackupTrigger.NOW,
        schedule_id=None,
        schedule_name=None,
        job_id=None,
        code=code,
    )
    world.folder.put_failure(STEM, record)


async def test_작업_코드가_아닌_코드가_적힌_기록은_내부_오류로_닫는다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    _put_record(world, "document_not_found")

    closings = await world.close()

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)
    assert closings == [
        BackupClosing(ClosingKind.FAILED, STEM.backup_name, job_id, "internal_error")
    ]


async def test_너무_깊게_겹친_기록도_내부_오류로_닫는다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.failure_name).write_bytes(b"[" * 200_000)

    await world.close()

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)


async def test_너무_큰_기록도_내부_오류로_닫는다(world: BackupWorld) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.failure_name).write_bytes(b'{"code": "interrupted"}' + b" " * 1_000_000)

    await world.close()

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)


async def test_이름이_꼬리_꼴에_맞지_않는_예약의_작업은_내부_오류로_닫는다(
    world: BackupWorld,
) -> None:
    schedule_id = await world.add_schedule("Daily Backup")
    job_id = await world.add_job(trigger=BackupTrigger.SCHEDULE, schedule_id=schedule_id)

    closings = await world.close()

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERNAL_ERROR)
    assert closings == [BackupClosing(ClosingKind.FAILED, None, job_id, "internal_error")]
    assert world.names() == []
