"""진단 묶음의 생성 로그 도우미(diag-bundle 티켓 12, 05 티켓 Comments 6번이 넘긴 일).

묶음을 쓰지 못한 생성에도 점검별 로그와 낡은 임시 파일을 치우지 못한 로그가 남는다. 서버의 생성
경로와 관리 명령이 이 도우미 하나로 남긴다.
"""

import logging

import pytest

from rag_engine.adapters.diag_bundle_log import log_write_failed
from rag_engine.app.create_diag_bundle import CheckFailure, DiagBundleNotWrittenError
from rag_engine.domain.diag_bundles import DiagBundleVia, DiagFolderError
from rag_engine.domain.diag_checks import (
    CheckName,
    CheckResult,
    CheckStatus,
    ResultCode,
)

LOGGER = logging.getLogger("tests.diag_bundle_log")


def _result(code: ResultCode, status: CheckStatus) -> CheckResult:
    return CheckResult(
        name=CheckName.DATABASE, status=status, code=code, message="원인 문장", details={}
    )


def _events(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == LOGGER.name]


def test_점검_결과를_실은_오류면_점검별_로그와_치우지_못한_로그를_남기고_마지막에_실패를_남긴다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    error = DiagBundleNotWrittenError(
        checks=(_result(ResultCode.INTERNAL_ERROR, CheckStatus.UNCHECKED),),
        failures=(CheckFailure(CheckName.DATABASE, "RuntimeError"),),
        removed_partials=(),
        partial_cleanup_failed=True,
    )

    with caplog.at_level(logging.DEBUG):
        log_write_failed(LOGGER, via=DiagBundleVia.SCREEN, duration_ms=12.5, error=error)

    assert _events(caplog) == [
        "diag_partial_cleanup_failed",
        "diag_check_failed",
        "diag_check_finished",
        "diag_bundle_failed",
    ]


def test_점검_결과가_없는_폴더_오류면_실패만_남긴다(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        log_write_failed(
            LOGGER,
            via=DiagBundleVia.COMMAND,
            duration_ms=1.0,
            error=DiagFolderError("진단 묶음 폴더에 쓰지 못했다"),
        )

    assert _events(caplog) == ["diag_bundle_failed"]


def test_실패_로그는_예외의_글과_원인_문장을_싣지_않는다(caplog: pytest.LogCaptureFixture) -> None:
    error = DiagBundleNotWrittenError(
        checks=(_result(ResultCode.OK, CheckStatus.OK),),
        failures=(),
        removed_partials=(),
        partial_cleanup_failed=False,
    )

    with caplog.at_level(logging.DEBUG):
        log_write_failed(LOGGER, via=DiagBundleVia.SCREEN, duration_ms=3.0, error=error)

    text = " ".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    assert "원인 문장" not in text
    assert "진단 묶음을 쓰지 못했다" not in text
