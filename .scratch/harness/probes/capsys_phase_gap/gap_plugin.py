"""pytest의 준비 단계와 실행 단계 사이에 찍힌 로그를 `capsys`가 읽지 못하는 것을 늘 나게 한다.

pytest는 단계가 끝날 때 `capsys`를 닫고 다음 단계에서 다시 연다(`_pytest/capture.py`의
`CaptureManager.item_capture`). 서버는 응답을 보낸 뒤에 `http_request` 줄을 찍으므로, 준비
픽스처의 마지막 요청 줄이 그 틈에 찍히면 시험이 읽지 못한다. 환경 변수 셋을 읽고, 없으면 아무것도
바꾸지 않는다.

- `LATE_LOG_MS`: 평가 세트 생성(`POST /api/v1/admin/evaluation-sets`)의 `http_request` 줄만
  그만큼 늦게 찍는다.
- `PHASE_GAP_MS`: 준비 단계가 끝나고 실행 단계의 `capsys`가 열리기 전에 그만큼 쉰다.
- `REPEAT`: 고른 시험마다 한 프로세스에서 그 횟수만큼 반복한다.

제품 코드와 시험 코드는 고치지 않는다. 저장소 루트에서 테스트 PostgreSQL을 띄우고 친다.

    LATE_LOG_MS=50 PHASE_GAP_MS=200 PYTHONPATH=.scratch/harness/probes/capsys_phase_gap \
        uv run pytest -p gap_plugin tests/server/test_admin_evidence_check.py -k 남지_않는다
"""

import logging
import os
import time
from collections.abc import Generator

import pytest

from rag_engine.adapters import log_format

_LATE_SECONDS = float(os.environ.get("LATE_LOG_MS", "0")) / 1000
_GAP_SECONDS = float(os.environ.get("PHASE_GAP_MS", "0")) / 1000
_REPEAT = int(os.environ.get("REPEAT", "0"))
_SLOWED_REQUEST = ("POST", "/api/v1/admin/evaluation-sets")


class _Late(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        fields: object = getattr(record, log_format._FIELDS_ATTRIBUTE, None)
        if (
            log_format._is_field_map(fields)
            and (fields.get("method"), fields.get("path")) == _SLOWED_REQUEST
        ):
            time.sleep(_LATE_SECONDS)
        return True


logging.getLogger("rag_engine.server.http").addFilter(_Late())


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if _REPEAT:
        metafunc.fixturenames.append("_repeat")
        metafunc.parametrize("_repeat", range(_REPEAT))


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_call() -> Generator[None]:
    time.sleep(_GAP_SECONDS)
    return (yield)
