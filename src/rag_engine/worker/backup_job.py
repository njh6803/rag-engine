"""작업자가 꺼낸 `backup` 작업을 처리한다(backup-upgrade 명세 "한 번에 하나와 끊긴 백업", 스토리 16,
17, 18, 28, 41).

백업을 만드는 차례는 관리 명령과 같은 유스케이스(`create_backup`)다. 이 모듈은 그 유스케이스에
꺼낸 작업과 멈춤 표지를 넘기고 시작과 끝을 로그에 남긴다. 유스케이스가 기한 늘리기와 작업 행 닫기를
스스로 하므로 다른 작업처럼 `process_job`이 작업을 닫지 않는다. 디스크 입출력과 도구를 기다리는
일은 유스케이스가 스레드로 넘겨 이벤트 루프를 막지 않는다. 그래서 슬롯이 둘 이상이면 같은 작업자의
다른 슬롯이 검색과 수집의 색인 작업을 계속 처리한다(슬롯이 하나면 그 슬롯이 백업이 끝날 때까지
묶인다).

실패한 백업은 일시 실패든 아니든 다시 예약하지 않는다. 한 번 실패하면 실패 기록 하나를 남기고
끝낸다. 도구가 표준 오류에 낸 글은 버리고(`ToolStderr.DISCARD`) 로그에는 실패 코드, 도구의 이름,
도구의 종료 코드만 싣는다(원칙 V).
"""

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Final

from rag_engine.adapters.backup_log import log_result, log_started
from rag_engine.app.create_backup import BackupEnd, BackupResult, CreateBackupDeps, create_backup
from rag_engine.domain.backups import BackupJobOptions, BackupStem
from rag_engine.domain.entities import Job, JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import JobOutcome

logger = logging.getLogger(__name__)

_MS_PER_SECOND: Final = 1000.0


async def run_backup_job(
    deps: CreateBackupDeps, job: Job, options: BackupJobOptions, *, stop: asyncio.Event
) -> JobOutcome | None:
    """꺼낸 `backup` 작업의 백업을 만들고 작업 행을 닫는다. `stop`이 서면 기한을 기다리지 않고 그
    자리에서 멈춰 `interrupted`로 닫는다. 낸 값이 `None`이면 작업을 다른 쪽이 가져가 아무것도 쓰지
    않고 물러난 것이다."""
    began = time.monotonic()
    result = await create_backup(deps, job, options, stop=stop, started=_start_logger(job))
    log_result(
        logger,
        result,
        job_id=str(job.id),
        duration_ms=(time.monotonic() - began) * _MS_PER_SECOND,
    )
    return _outcome_of(result)


def _start_logger(job: Job) -> Callable[[BackupStem], None]:
    def started(stem: BackupStem) -> None:
        log_started(logger, name=stem.backup_name, job_id=str(job.id))

    return started


def _outcome_of(result: BackupResult) -> JobOutcome | None:
    if result.end is BackupEnd.LOST:
        return None
    if result.end is BackupEnd.FAILED and result.code is not None:
        return JobOutcome(JobStatus.FAILED, ErrorCode(result.code))
    return JobOutcome(JobStatus.SUCCEEDED, None)
