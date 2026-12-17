"""진단 묶음의 생성을 로그에 남기는 도우미(diag-bundle 명세 "오류 코드와 로그").

관리 명령(`diag create`)과 서버의 생성 경로가 같은 이벤트를 같은 칸으로 남기게 한다. 서버 층이
어댑터 층을 import하므로 두 길이 함께 쓰는 도우미는 어댑터 층에 둔다. 싣는 칸은 묶음의 이름, 만든
길, 크기, 걸린 시간, 점검의 이름과 상태와 결과 코드, 예상하지 못한 오류로 끝난 점검의 이름과 예외의
클래스 이름뿐이다. 원인 문장, 점검의 `details`, 예외의 글은 이 모듈이 받지 않는다(원칙 V). 남길
개수로 지운 묶음과 치운 임시 파일의 이름은 묶음 폴더의 어댑터가 남긴다.
"""

import logging
from collections.abc import Sequence

from rag_engine.adapters.log_format import log_event
from rag_engine.app.create_diag_bundle import (
    CheckFailure,
    DiagBundleCreated,
    DiagBundleNotWrittenError,
)
from rag_engine.domain.diag_bundles import DiagBundleVia, DiagFolderError
from rag_engine.domain.diag_checks import CheckResult


def log_created(
    logger: logging.Logger, created: DiagBundleCreated, *, via: DiagBundleVia, duration_ms: float
) -> None:
    """묶음을 쓴 것을 남긴다. 점검마다 이벤트 하나(`diag_check_finished`), 예상하지 못한 오류로 끝난
    점검마다 이벤트 하나(`diag_check_failed`, 예외의 클래스 이름만), 끝에 묶음 하나의 이벤트
    (`diag_bundle_created`)다."""
    _log_checks(
        logger,
        checks=created.checks,
        failures=created.failures,
        partial_cleanup_failed=created.partial_cleanup_failed,
    )
    log_event(
        logger,
        "diag_bundle_created",
        duration_ms=duration_ms,
        bundle=created.written.name.text,
        via=via.value,
        size_bytes=created.size_bytes,
    )


def log_write_failed(
    logger: logging.Logger, *, via: DiagBundleVia, duration_ms: float, error: DiagFolderError
) -> None:
    """묶음을 쓰지 못한 것을 남긴다. 오류가 점검 결과를 실었으면(`DiagBundleNotWrittenError`) 쓴
    묶음과 같은 점검별 로그와 낡은 임시 파일을 치우지 못한 로그를 앞에 남기고, 끝에
    `diag_bundle_failed`를 남긴다. 폴더 오류의 글은 싣지 않는다."""
    if isinstance(error, DiagBundleNotWrittenError):
        _log_checks(
            logger,
            checks=error.checks,
            failures=error.failures,
            partial_cleanup_failed=error.partial_cleanup_failed,
        )
    log_event(
        logger, "diag_bundle_failed", level=logging.ERROR, duration_ms=duration_ms, via=via.value
    )


def _log_checks(
    logger: logging.Logger,
    *,
    checks: Sequence[CheckResult],
    failures: Sequence[CheckFailure],
    partial_cleanup_failed: bool,
) -> None:
    """낡은 임시 파일을 치우지 못한 일, 예상하지 못한 오류로 끝난 점검, 점검마다의 결과를 남긴다."""
    if partial_cleanup_failed:
        log_event(logger, "diag_partial_cleanup_failed", level=logging.WARNING)
    for failure in failures:
        log_event(
            logger,
            "diag_check_failed",
            level=logging.WARNING,
            check=failure.name.value,
            error_class=failure.error_class,
        )
    for check in checks:
        log_event(
            logger,
            "diag_check_finished",
            check=check.name.value,
            status=check.status.value,
            code=check.code.value,
        )
