"""끊긴 백업 닫기를 부르는 쪽(backup-upgrade 티켓 05, 스토리 27, 28).

작업자의 일정 확인이 닫기를 한 번 부르고 한 일마다 한 줄씩 로그를 남기는지, 닫기가 실패해도 일정
확인이 이어지고 예외가 밖으로 나가지 않는지 본다. 실제 테스트 PostgreSQL과 실제 임시 폴더 위에서
돈다.
"""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.support.backup_world import (
    CLOSER,
    LATER,
    LEASE_SECONDS,
    STARTED,
    BackupWorld,
)
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.domain.backups import BackupStem
from rag_engine.domain.entities import JobStatus
from rag_engine.domain.errors import ErrorCode, TransientFailure
from rag_engine.domain.ports import Transaction
from rag_engine.worker.schedule_loop import ScheduleDeps, check_once

LOGGER = "rag_engine.worker.schedule_loop"
STEM = BackupStem(STARTED, "now")


@pytest.fixture
def world(engine: AsyncEngine, tmp_path: Path) -> BackupWorld:
    root = tmp_path / "backups"
    root.mkdir()
    return BackupWorld(engine, PostgresUnitOfWork(engine), root, LocalBackupFolder(root))


def _deps(world: BackupWorld) -> BackupClosingDeps:
    return BackupClosingDeps(world.folder, CLOSER, LEASE_SECONDS)


def _events(caplog: pytest.LogCaptureFixture, event: str) -> list[dict[str, object]]:
    parsed = [
        json.loads(JsonLinesFormatter().format(record))
        for record in caplog.records
        if record.name == LOGGER
    ]
    return [line for line in parsed if line["event"] == event]


class _BrokenUnitOfWork:
    """열 때마다 정해 둔 예외를 내는 작업 단위."""

    def __init__(self, error: BaseException) -> None:
        self._error = error

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[Transaction]:
        raise self._error
        yield  # 생성기로 만들려고 둔 줄이고 닿지 않는다


def _clock() -> datetime:
    return LATER


async def test_일정_확인이_끊긴_백업을_닫고_한_일마다_한_줄을_남긴다(
    world: BackupWorld, caplog: pytest.LogCaptureFixture
) -> None:
    job_id = await world.add_job(stem=STEM)
    (world.root / STEM.partial_name).write_bytes(b"half")
    schedules = ScheduleDeps(
        world.unit_of_work, SEOUL_CALCULATOR, _clock, _deps(world), reranker_installed=False
    )

    with caplog.at_level(logging.INFO, logger=LOGGER):
        await check_once(schedules)

    job = await world.job(job_id)
    assert (job.status, job.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
    [line] = _events(caplog, "backup_closed")
    assert line["kind"] == "failed"
    assert line["backup"] == STEM.backup_name
    assert line["job_id"] == str(job_id)
    assert line["error_code"] == "interrupted"
    # 공통 칸 말고 싣는 것은 파일 이름, 작업 ID, 오류 코드뿐이다(원칙 V).
    common = {"event", "level", "logger", "time", "request_id", "duration_ms"}
    assert set(line) - common == {"kind", "backup", "job_id", "error_code"}


async def test_닫을_것이_없는_주기는_조용하다(
    world: BackupWorld, caplog: pytest.LogCaptureFixture
) -> None:
    schedules = ScheduleDeps(
        world.unit_of_work, SEOUL_CALCULATOR, _clock, _deps(world), reranker_installed=False
    )

    with caplog.at_level(logging.INFO, logger=LOGGER):
        await check_once(schedules)

    assert _events(caplog, "backup_closed") == []
    assert _events(caplog, "backup_closing_failed") == []


async def test_닫기가_실패해도_예외를_내지_않고_로그_한_줄을_남긴다(
    world: BackupWorld, caplog: pytest.LogCaptureFixture
) -> None:
    broken = _BrokenUnitOfWork(RuntimeError("작업 단위를 열 수 없다"))

    with caplog.at_level(logging.INFO, logger=LOGGER):
        await close_and_log(logging.getLogger(LOGGER), broken, _deps(world), LATER)

    [line] = _events(caplog, "backup_closing_failed")
    assert line["level"] == "error"


async def test_일시_실패는_오류_코드와_함께_경고_한_줄로_남기고_예외를_내지_않는다(
    world: BackupWorld, caplog: pytest.LogCaptureFixture
) -> None:
    broken = _BrokenUnitOfWork(TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "닿지 못했다"))

    with caplog.at_level(logging.INFO, logger=LOGGER):
        await close_and_log(logging.getLogger(LOGGER), broken, _deps(world), LATER)

    [line] = _events(caplog, "backup_closing_failed")
    assert (line["level"], line["error_code"]) == ("warning", "database_unavailable")


async def test_작업_취소는_삼키지_않고_그대로_올라간다(world: BackupWorld) -> None:
    broken = _BrokenUnitOfWork(asyncio.CancelledError())

    with pytest.raises(asyncio.CancelledError):
        await close_and_log(logging.getLogger(LOGGER), broken, _deps(world), LATER)
