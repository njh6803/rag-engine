"""작업자 조립(`run_once_with_settings`, 티켓 07). 작업자는 서버 없이 따로 돌 수 있으므로 조립이
로깅을 직접 설정한다. 판정기는 설정 셋이 모두 있을 때만 조립하고 끝날 때 닫는다(티켓 eval-screen
22). 가짜 끝점만 부른다."""

import json
import logging
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.claude_server import serve_claude_stub
from tests.support.claude_stub import JUDGE_API_KEY, JUDGE_MODEL, ClaudeStub

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.settings import Settings
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.app.request_backup import request_backup_now
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.errors import TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import RelevanceJudge
from rag_engine.worker.assembly import run_once_with_settings

FAKE_TOOL = Path(__file__).parents[1] / "support" / "fake_pg_tool.py"
MARKER = "표지-글-도구가-낸-비밀"
JUDGE = {
    "judge_url": "http://127.0.0.1:9",
    "judge_model": JUDGE_MODEL,
    "judge_api_key": JUDGE_API_KEY,
}


PAIR = ("연차는 며칠인가요", "연차는 15일이다")


async def _judges_while_running(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> list[RelevanceJudge]:
    """작업자를 한 번 돌리고, 작업을 처리하는 자리에 조립되어 있던 판정기를 한 번 부른 뒤 낸다.
    판정기가 없으면 빈 목록이다. 판정기를 쓰는 작업은 아직 없어(티켓 23), 작업을 꺼내는 함수를 바꿔
    끼워 유스케이스가 받을 것과 같은 묶음을 본다."""
    judges: list[RelevanceJudge] = []

    async def judge_once(deps: IndexDocumentDeps, *, worker_id: str, lease_seconds: float) -> int:
        del worker_id, lease_seconds
        if deps.judge is not None:
            assert await deps.judge.judge(*PAIR)
            judges.append(deps.judge)
        return 0

    monkeypatch.setattr("rag_engine.worker.assembly.run_once", judge_once)
    assert await run_once_with_settings(settings) == 0
    return judges


async def test_조립이_설정의_형식으로_로깅을_설정한다(
    seeded_database_url: str, make_settings: Callable[..., Settings]
) -> None:
    root = logging.getLogger()
    root.handlers[:] = []

    processed = await run_once_with_settings(make_settings(seeded_database_url))

    assert [processed, [type(h.formatter) for h in root.handlers]] == [0, [JsonLinesFormatter]]


async def test_조립한_작업자가_넣어_둔_지금_백업을_만들고_도구가_낸_글은_밖으로_내지_않는다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    settings = make_settings(seeded_database_url, pg_tools_prefix=[sys.executable, str(FAKE_TOOL)])
    settings.backup_dir.mkdir()
    engine = create_engine(seeded_database_url)
    try:
        queued = await request_backup_now(
            PostgresUnitOfWork(engine), request_id=new_id(), now=datetime.now(UTC)
        )
    finally:
        await engine.dispose()
    monkeypatch.setenv("FAKE_PG_STDERR", MARKER)

    processed = await run_once_with_settings(settings)

    engine = create_engine(seeded_database_url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            finished = await transaction.jobs.get(queued.id)
    finally:
        await engine.dispose()
    names = [path.name for path in settings.backup_dir.iterdir()]
    assert processed == 1
    assert [name.endswith("-now.backup") for name in names] == [True]
    assert finished is not None
    assert [finished.status, MARKER in repr(finished)] == [JobStatus.SUCCEEDED, False]
    assert MARKER not in capfd.readouterr().err


async def test_판정기의_설정_셋이_모두_있으면_그_주소와_모델과_키로_판정기를_조립한다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    stub = ClaudeStub(relevant_when=lambda query, passage: "연차" in query and "15일" in passage)
    with serve_claude_stub(stub) as url:
        settings = make_settings(seeded_database_url, **{**JUDGE, "judge_url": url})
        judges = await _judges_while_running(settings, monkeypatch)

    assert len(judges) == 1
    (request,) = stub.requests
    assert request.headers["authorization"] == f"Bearer {JUDGE_API_KEY}"
    assert request.body["model"] == JUDGE_MODEL
    logged = "".join(capfd.readouterr())
    assert "judge_settings_incomplete" not in logged
    assert JUDGE_API_KEY not in logged


async def test_판정기의_설정이_하나도_없으면_판정기_없이_돌고_로그를_남기지_않는다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    judges = await _judges_while_running(make_settings(seeded_database_url), monkeypatch)

    assert judges == []
    assert "judge_settings_incomplete" not in "".join(capfd.readouterr())


@pytest.mark.parametrize("missing", JUDGE)
async def test_판정기의_설정이_하나라도_빠지면_판정기_없이_돌고_빠진_이름만_한_줄_남긴다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    missing: str,
) -> None:
    given = {name: value for name, value in JUDGE.items() if name != missing}

    judges = await _judges_while_running(make_settings(seeded_database_url, **given), monkeypatch)

    logged = "".join(capfd.readouterr())
    lines = [json.loads(line) for line in logged.splitlines() if line.startswith("{")]
    assert judges == []
    assert [line["missing"] for line in lines if line["event"] == "judge_settings_incomplete"] == [
        f"RAG_{missing.upper()}"
    ]
    assert all(value not in logged for value in given.values())


async def test_판정기의_주소가_주소로_읽히지_않으면_판정기_없이_돌고_이름만_한_줄_남긴다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    given = {**JUDGE, "judge_url": "https://judge:SECRET-PASSWORD/x@llm.example.org"}

    judges = await _judges_while_running(make_settings(seeded_database_url, **given), monkeypatch)

    logged = "".join(capfd.readouterr())
    lines = [json.loads(line) for line in logged.splitlines() if line.startswith("{")]
    assert judges == []
    assert [line["invalid"] for line in lines if line["event"] == "judge_settings_invalid"] == [
        "RAG_JUDGE_URL"
    ]
    assert "SECRET-PASSWORD" not in logged
    assert JUDGE_API_KEY not in logged


async def test_작업자가_끝나면_조립한_판정기를_닫아_더는_요청을_보내지_않는다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stub = ClaudeStub(relevant_when=lambda query, passage: "15일" in passage)
    with serve_claude_stub(stub) as url:
        settings = make_settings(seeded_database_url, **{**JUDGE, "judge_url": url})
        (judge,) = await _judges_while_running(settings, monkeypatch)

        with pytest.raises(TransientFailure):
            await judge.judge(*PAIR)

    assert len(stub.requests) == 1


async def test_작업자는_사본_잠금과_반영_반복의_몫까지_데이터베이스_연결을_연다(
    seeded_database_url: str,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """기본 설정(동시에 도는 작업 둘)에서 작업마다 셋, 일정 확인 하나, 반영 반복 아홉이다."""
    asked: list[int] = []

    def record(database_url: str, *, at_least_connections: int = 0) -> AsyncEngine:
        asked.append(at_least_connections)
        return create_engine(database_url, at_least_connections=at_least_connections)

    monkeypatch.setattr("rag_engine.worker.assembly.create_engine", record)

    await run_once_with_settings(make_settings(seeded_database_url))

    assert asked == [16]
