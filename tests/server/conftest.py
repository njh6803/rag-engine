"""서버 시험이 함께 쓰는 고정물(pytest의 fixture)."""

from collections.abc import Callable

import pytest
from tests.harness import RunningServer
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    seed_account,
)

from rag_engine.domain.operators import OperatorTier


@pytest.fixture
def world(run_server: Callable[..., RunningServer]) -> World:
    """가짜 시계와 가짜 해셔를 끼운 서버. `alice`는 시스템 관리자, `bob`은 관리자다."""
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)
