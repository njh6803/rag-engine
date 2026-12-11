"""작업자 조립(`run_once_with_settings`, 티켓 07). 작업자는 서버 없이 따로 돌 수 있으므로 조립이
로깅을 직접 설정한다."""

import logging
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.settings import Settings
from rag_engine.app.request_backup import request_backup_now
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.assembly import run_once_with_settings

FAKE_TOOL = Path(__file__).parents[1] / "support" / "fake_pg_tool.py"
MARKER = "표지-글-도구가-낸-비밀"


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
