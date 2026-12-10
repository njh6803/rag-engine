"""백업의 시작과 끝을 로그에 남기는 도우미(backup-upgrade 명세 "오류 코드와 로그").

관리 명령(`backup create`)과 작업자가 같은 이벤트를 같은 칸으로 남기게 한다. 둘은 서로를 import하지
않는 형제라서 어댑터 층에 둔다. 싣는 칸은 백업의 이름, 작업 ID, 크기, 걸린 시간, 실패 코드, 도구의
이름과 도구의 종료 코드뿐이다. 도구가 표준 오류에 낸 글은 이 모듈이 받지 않는다(원칙 V).
"""

import logging

from rag_engine.adapters.log_format import log_event
from rag_engine.app.create_backup import BackupEnd, BackupResult


def log_started(logger: logging.Logger, *, name: str, job_id: str) -> None:
    """백업을 만들기 시작한 것을 남긴다."""
    log_event(logger, "backup_started", backup=name, job_id=job_id)


def log_result(
    logger: logging.Logger, result: BackupResult, *, job_id: str, duration_ms: float
) -> None:
    """백업이 끝난 모양을 남긴다. 성공은 `backup_finished`(이름, 크기, 걸린 시간), 실패는
    `backup_failed`(실패 코드, 도구의 이름과 종료 코드), 작업을 다른 쪽이 가져가 물러났으면
    `backup_withdrawn`이다. `create_backup`이 꺼졌거나 지워진 예약의 작업을 백업 없이 닫았으면
    이상이 아니라 `backup_skipped`다(`backup create` 명령이 대기 작업을 맡아 바로 닫는 길은
    이 함수를 거치지 않고 표준 오류에 한 줄을 적는다). 성공한 예약의 백업이 보관 정리로 지운 파일은
    이름마다 `backup_retention_deleted`로 남긴다."""
    if result.end is BackupEnd.SUCCEEDED and result.name is not None:
        log_event(
            logger,
            "backup_finished",
            duration_ms=duration_ms,
            backup=result.name,
            job_id=job_id,
            size_bytes=result.size_bytes,
        )
        for name in result.deleted:
            log_event(logger, "backup_retention_deleted", backup=name, job_id=job_id)
    elif result.end is BackupEnd.FAILED and result.code is not None:
        log_event(
            logger,
            "backup_failed",
            level=logging.ERROR,
            duration_ms=duration_ms,
            backup=result.name,
            job_id=job_id,
            error_code=result.code,
            tool=result.tool,
            tool_exit_code=result.tool_exit_code,
        )
    elif result.end is BackupEnd.SKIPPED:
        log_event(logger, "backup_skipped", duration_ms=duration_ms, job_id=job_id)
    else:
        log_event(
            logger,
            "backup_withdrawn",
            level=logging.WARNING,
            duration_ms=duration_ms,
            backup=result.name,
            job_id=job_id,
            outcome=result.end.value,
        )
