"""`tests/conftest.py` 가 시험 프로세스의 환경에서 벗기는 변수와 시험에 주는 이벤트 루프를 본다."""

import asyncio
import os

import pytest
from tests.harness import SelectorLoop


def test_바깥_커밋의_SKIP_은_시험_환경에_남지_않는다() -> None:
    """`SKIP=<훅> git commit` 의 `SKIP` 이 pre-commit, 검사 러너, pytest 로 이어지면, 임시
    저장소에서 pre-commit 을 띄우는 시험이 그 훅을 `SKIP` 으로 건너뛰어 출력이 달라진다."""
    assert "SKIP" not in os.environ


@pytest.fixture
async def running_loop() -> asyncio.AbstractEventLoop:
    return asyncio.get_running_loop()


def test_보통_함수_시험에_붙은_비동기_픽스처도_시험의_루프에서_돈다(
    running_loop: asyncio.AbstractEventLoop,
) -> None:
    """pytest-asyncio 는 `pytest_asyncio_loop_factories` 가 준 루프를 `async def` 시험에만 넣는다.
    여기에 닿지 않으면 데이터베이스에 붙는 픽스처가 Windows 의 기본 루프에서 돌아 연결을
    거부당한다."""
    assert type(running_loop) is SelectorLoop
