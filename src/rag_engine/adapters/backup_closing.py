"""끊긴 백업 닫기를 부르고 그 결과를 로그에 남기는 도우미(backup-upgrade 명세 스토리 27, 28).

작업자의 일정 확인과 서버의 대시보드 경로가 같이 쓴다. 둘은 서로를 import하지 않는 형제라서 어댑터
층에 둔다(로그 형식 `log_format`이 어댑터 층에 있고, 이 도우미는 포트를 구현하지 않고 유스케이스를
부르는 조립의 일부다). 닫는 일이 실패해도 `Exception`까지는 밖으로 내지 않는다. 일정 확인이나
대시보드 조회가 이 일 때문에 실패하면 안 되기 때문이다. 작업을 취소하는 `CancelledError`는
`BaseException`이라 그대로 통과한다. 삼키면 서버 종료와 요청 취소가 멈춘다. 로그에는 백업 파일
이름, 작업 ID, 오류 코드만 싣는다(원칙 V).
"""

import logging
from datetime import datetime

from rag_engine.adapters.log_format import log_event
from rag_engine.app.close_interrupted_backups import (
    BackupClosing,
    BackupClosingDeps,
    ClosingKind,
    close_interrupted_backups,
)
from rag_engine.domain.errors import TransientFailure
from rag_engine.domain.ports import UnitOfWork


async def close_and_log(
    logger: logging.Logger, unit_of_work: UnitOfWork, deps: BackupClosingDeps, now: datetime
) -> None:
    """끊긴 백업을 닫고 한 일마다 한 줄씩 로그를 남긴다. 실패는 로그로만 남기고 밖으로 내지
    않는다."""
    try:
        closings = await close_interrupted_backups(
            unit_of_work,
            deps.folder,
            closer_id=deps.closer_id,
            now=now,
            lease_seconds=deps.lease_seconds,
        )
    except TransientFailure as failure:
        log_event(
            logger,
            "backup_closing_failed",
            level=logging.WARNING,
            error_code=failure.code.value,
        )
        return
    except Exception as error:
        # 닫는 일이 죽어도 부른 쪽은 하던 일을 이어 가야 한다. 예외의 종류는 가리지 않는다.
        log_event(logger, "backup_closing_failed", level=logging.ERROR, exception=error)
        return
    for closing in closings:
        _log_closing(logger, closing)


def _log_closing(logger: logging.Logger, closing: BackupClosing) -> None:
    level = logging.WARNING if closing.kind in _WARNED else logging.INFO
    log_event(
        logger,
        "backup_closed",
        level=level,
        kind=closing.kind.value,
        backup=closing.name,
        job_id=None if closing.job_id is None else str(closing.job_id),
        error_code=closing.code,
    )


_WARNED = frozenset({ClosingKind.FAILED, ClosingKind.STOPPED, ClosingKind.PARTIAL_REMOVED})
