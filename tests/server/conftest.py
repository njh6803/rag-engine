"""서버 시험이 함께 쓰는 고정물(pytest의 fixture)."""

from collections.abc import Callable
from pathlib import Path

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
def world(
    run_server: Callable[..., RunningServer], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> World:
    """가짜 시계와 가짜 해셔를 끼운 서버. `alice`는 시스템 관리자, `bob`은 관리자다. 서버 폴더의
    부모 폴더(`RAG_SOURCES_DIR`)는 빈 임시 폴더다. 기본값 `/sources`가 없는 기계에서도 폴더 목록이
    503(읽을 수 없음)이 아니라 열린 길로 끝나게 한다. 진단 묶음 폴더도 같은 까닭으로 빈 임시
    폴더를 준다(진단 묶음 경로는 폴더를 먼저 보고, 설정이 없으면 503이다)."""
    sources = tmp_path / "sources"
    sources.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(sources))
    diag = tmp_path / "diag"
    diag.mkdir()
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, diag_dir=diag)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)
