"""작업자가 `backup` 작업을 꺼내 백업을 만든다(backup-upgrade 티켓 09, 명세 "한 번에 하나와 끊긴
백업", "백업을 만드는 차례", 스토리 16, 17, 18, 28, 41).

실제 테스트 PostgreSQL 위에서 '지금 백업'이 넣은 작업을 실제 `process_job`과 실제 `serve`로
처리한다. 백업을 만드는 유스케이스 자체의 갈래(남은 자리, 쓰기 실패, 기록 쓰기 실패)는
`test_create_backup.py`가 본다. 여기서는 작업자가 그 유스케이스를 올바른 인자(꺼낸 작업, 멈춤 표지,
짧은 기한)로 부르고 작업을 다시 예약하지 않으며 다른 슬롯을 막지 않는 것을 본다. 도구는 기본이 가짜
도구이고 한 시험만 테스트 데이터베이스 컨테이너 안의 진짜 도구다.
"""

import asyncio
import json
import logging
import time
import zipfile
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from tests.support.backup_maker import BackupMaker, until
from tests.support.backup_schedule_world import add_backup_schedule, put_scheduled_backup
from tests.support.backup_world import STARTED
from tests.support.copy_world import CopyWorld, reflect
from tests.support.database_snapshot import CONTAINER_PREFIX
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.pg_tools import PgTools
from rag_engine.app.backup_schedules import BackupSchedules
from rag_engine.app.close_interrupted_backups import ClosingKind, close_interrupted_backups
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.app.request_backup import request_backup_now
from rag_engine.app.schedule_check import check_backup_schedules
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.domain.backups import BackupJobOptions, BackupStem, BackupTrigger
from rag_engine.domain.entities import Job, JobStatus
from rag_engine.domain.errors import ErrorCode, TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction
from rag_engine.worker.processing import process_job
from rag_engine.worker.service import WorkerConfig, serve

NOW_STEM = BackupStem(STARTED, "now")
DOC = "11111111-1111-1111-1111-111111111111"
BLOB = f"blobs/{DOC}/aaaaaaaa-0000-0000-0000-000000000001"
휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
SHORT_LEASE_SECONDS = 0.3
WAIT_SECONDS = 60.0
MARKER = "표지-글-도구가-낸-비밀"


class _SilentListener:
    """듣기는 서지만 알림은 한 번도 보내지 않는 듣기. 슬롯은 폴링으로 돈다."""

    async def run(self, on_notify: Callable[[], None], ready: asyncio.Event) -> None:
        ready.set()
        await asyncio.Event().wait()


class _Refusal:
    async def __aenter__(self) -> Transaction:
        raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "데이터베이스를 잠시 쓸 수 없다")

    async def __aexit__(self, *exception: object) -> None:
        return None


class _UnreachableDatabase:
    """어느 작업 단위도 열지 못하는, 데이터베이스에 닿지 못하는 때."""

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return _Refusal()


class _Running:
    """띄운 작업자. 시험이 멈추게 하고 끝나기를 기다린다."""

    def __init__(self, task: asyncio.Task[None], stop: asyncio.Event) -> None:
        self.task = task
        self.stop = stop

    async def finish(self) -> None:
        self.stop.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await self.task


@dataclass(slots=True)
class World:
    pipeline: Pipeline
    maker: BackupMaker
    deps: IndexDocumentDeps
    started: list[_Running]

    def with_lease(self, lease_seconds: float) -> None:
        """기한 늘리기의 주기를 줄인 백업 꾸러미로 바꾼다."""
        self.maker.lease_seconds = lease_seconds
        self.deps = replace(self.deps, backup=self.maker.deps())

    async def enqueue(self) -> Job:
        """관리 API가 하는 대로 '지금 백업'의 작업을 대기열에 넣는다."""
        return await request_backup_now(
            self.pipeline.unit_of_work, request_id=new_id(), now=STARTED
        )

    async def claim(self, lease_seconds: float = LEASE_SECONDS, *, now: datetime = STARTED) -> Job:
        async with self.pipeline.unit_of_work.begin() as transaction:
            job = await transaction.jobs.claim("작업자-시험", now, lease_seconds)
        assert job is not None
        return job

    def start_worker(self, *, concurrency: int = 1) -> _Running:
        stop = asyncio.Event()
        config = WorkerConfig(
            worker_id="작업자-시험",
            lease_seconds=self.maker.lease_seconds,
            concurrency=concurrency,
            poll_seconds=0.05,
        )
        task = asyncio.create_task(
            serve(
                self.deps,
                config,
                stop=stop,
                listener=_SilentListener(),
                schedules=self.pipeline.schedules(),
            )
        )
        running = _Running(task, stop)
        self.started.append(running)
        return running

    def partial_exists(self) -> bool:
        return any(path.suffix == ".partial" for path in self.maker.root.iterdir())

    def failure_record(self) -> dict[str, object]:
        return json.loads((self.maker.root / NOW_STEM.failure_name).read_bytes())


@pytest.fixture
async def world(pipeline: Pipeline, tmp_path: Path) -> AsyncIterator[World]:
    pipeline.clock[0] = STARTED
    root = tmp_path / "backups"
    root.mkdir()
    maker = BackupMaker(pipeline.engine, pipeline.unit_of_work, root, tmp_path)
    built = World(pipeline, maker, replace(pipeline.deps(), backup=maker.deps()), [])
    yield built
    for running in built.started:
        running.stop.set()
        await asyncio.gather(running.task, return_exceptions=True)


@pytest.fixture
def gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """문 파일이 생길 때까지 덤프가 끝나지 않게 하는 가짜 도구의 문."""
    path = tmp_path / "dump-gate"
    monkeypatch.setenv("FAKE_PG_DUMP_GATE", str(path))
    return path


def _events(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    formatter = JsonLinesFormatter()
    return [json.loads(formatter.format(record)) for record in caplog.records]


async def test_지금_백업의_작업을_꺼내_꼬리가_now이고_줄기가_작업_행에_적힌_백업을_만든다(
    world: World,
) -> None:
    world.maker.put_blob(BLOB, b"original")
    queued = await world.enqueue()
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    assert job.id == queued.id
    row = await world.maker.row(job)
    assert (row.status, row.last_error_code, row.leased_until) == (JobStatus.SUCCEEDED, None, None)
    assert row.options == BackupJobOptions(BackupTrigger.NOW, stem=NOW_STEM.text).to_mapping()
    assert world.maker.names() == [NOW_STEM.backup_name]
    header = world.maker.folder.read_header(NOW_STEM)
    assert header is not None
    assert (header.trigger, header.job_id) == (BackupTrigger.NOW, job.id)
    with zipfile.ZipFile(world.maker.root / NOW_STEM.backup_name) as archive:
        assert BLOB in archive.namelist()


async def test_진짜_도구로도_작업자가_다_된_백업을_만든다(
    world: World, empty_database_url: str
) -> None:
    real = PgTools(empty_database_url, prefix=CONTAINER_PREFIX)
    world.deps = replace(world.deps, backup=replace(world.maker.deps(), tools=real))
    await world.enqueue()
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    assert (await world.maker.row(job)).status is JobStatus.SUCCEEDED
    assert world.maker.names() == [NOW_STEM.backup_name]
    with zipfile.ZipFile(world.maker.root / NOW_STEM.backup_name) as archive:
        assert archive.read("database.pgdump").startswith(b"PGDMP")


async def test_만드는_파일을_놓기_전에_줄기를_작업_행에_적는다(world: World, gate: Path) -> None:
    await world.enqueue()
    job = await world.claim()
    running = asyncio.create_task(process_job(world.deps, job, lease_seconds=LEASE_SECONDS))

    await until(world.partial_exists)
    row = await world.maker.row(job)
    gate.write_bytes(b"open")
    await asyncio.wait_for(running, WAIT_SECONDS)

    assert row.options == BackupJobOptions(BackupTrigger.NOW, stem=NOW_STEM.text).to_mapping()
    assert row.status is JobStatus.RUNNING


async def test_기한보다_오래_도는_백업도_끊긴_것으로_닫히지_않고_다_된다(
    world: World, gate: Path
) -> None:
    started = time.monotonic()

    def clock() -> datetime:
        return STARTED + timedelta(seconds=time.monotonic() - started)

    world.with_lease(SHORT_LEASE_SECONDS)
    world.deps = replace(world.deps, backup=replace(world.maker.deps(), clock=clock), now=clock)
    await world.enqueue()
    # 꺼내는 시각도 흐르는 시계로 준다. 고정된 시각으로 꺼내면 대기열 등록과 꺼내기가 느릴 때
    # 첫 기한 늘리기 전에 이미 기한이 지난 것으로 보여 정상 구현에서도 가져가진다.
    job = await world.claim(SHORT_LEASE_SECONDS, now=clock())
    running = asyncio.create_task(process_job(world.deps, job, lease_seconds=SHORT_LEASE_SECONDS))
    await until(world.partial_exists)

    # 기한의 네 배가 지나는 동안 끊긴 백업을 닫는 쪽이 가져가려 해 보아도 기한이 늘어나 가져가지
    # 못한다(기한이 지난 도는 백업 작업은 `claim`이 아니라 이 길로만 가져간다).
    deadline = time.monotonic() + 4 * SHORT_LEASE_SECONDS
    while time.monotonic() < deadline:
        async with world.pipeline.unit_of_work.begin() as transaction:
            stolen = await transaction.jobs.claim_expired_backup(
                "다른-작업자", clock(), SHORT_LEASE_SECONDS
            )
        assert stolen is None
        await asyncio.sleep(0.05)
    gate.write_bytes(b"open")
    await asyncio.wait_for(running, WAIT_SECONDS)

    row = await world.maker.row(job)
    assert (row.status, row.worker_id, row.attempts) == (JobStatus.SUCCEEDED, "작업자-시험", 1)
    assert len(world.maker.names()) == 1
    assert world.maker.names()[0].endswith("-now.backup")


async def test_실패한_백업은_실패_기록_하나를_남기고_다시_예약하지_않는다(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    await world.enqueue()
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    row = await world.maker.row(job)
    assert (row.status, row.last_error_code, row.attempts) == (
        JobStatus.FAILED,
        ErrorCode.DUMP_FAILED,
        1,
    )
    assert world.maker.names() == [NOW_STEM.failure_name]
    assert world.failure_record()["code"] == "dump_failed"
    async with world.pipeline.unit_of_work.begin() as transaction:
        later = await transaction.jobs.claim("다른-작업자", STARTED + timedelta(days=1), 60.0)
    assert later is None


async def test_데이터베이스에_닿지_못해_시작하지_못한_백업도_다시_예약하지_않는다(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    await world.enqueue()
    job = await world.claim()
    unreachable = replace(world.maker.deps(), unit_of_work=_UnreachableDatabase())
    deps = replace(world.deps, backup=unreachable)

    await process_job(deps, job, lease_seconds=LEASE_SECONDS)

    row = await world.maker.row(job)
    assert (row.status, row.attempts) == (JobStatus.RUNNING, 1)
    assert world.maker.names() == []
    assert "backup_job_abandoned" in [event["event"] for event in _events(caplog)]


async def test_닫는_쪽이_작업을_가져가면_만들던_쪽은_이름을_바꾸지_않고_기록도_남기지_않는다(
    world: World, gate: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    await world.enqueue()
    job = await world.claim()
    running = asyncio.create_task(process_job(world.deps, job, lease_seconds=LEASE_SECONDS))
    await until(world.partial_exists)
    await world.maker.take_over(job)

    gate.write_bytes(b"open")
    await asyncio.wait_for(running, WAIT_SECONDS)

    assert world.maker.names() == []
    row = await world.maker.row(job)
    assert (row.status, row.worker_id) == (JobStatus.RUNNING, "가져간-쪽")
    finished = [event for event in _events(caplog) if event["event"] == "job_finished"]
    assert [event["result"] for event in finished] == ["lost"]


async def test_진짜_닫는_쪽이_기한이_지난_작업을_닫으면_만들던_쪽은_완성_파일을_남기지_않는다(
    world: World, gate: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    await world.enqueue()
    job = await world.claim()
    running = asyncio.create_task(process_job(world.deps, job, lease_seconds=LEASE_SECONDS))
    await until(world.partial_exists)

    closings = await close_interrupted_backups(
        world.pipeline.unit_of_work,
        world.maker.folder,
        closer_id="닫는-쪽",
        now=STARTED + timedelta(hours=1),
        lease_seconds=LEASE_SECONDS,
    )
    gate.write_bytes(b"open")
    await asyncio.wait_for(running, WAIT_SECONDS)

    # 도구가 `.partial`을 열어 둔 윈도에서는 닫는 쪽이 그 파일을 지우지 못해 멈추고(`STOPPED`),
    # 리눅스에서는 지우고 작업을 닫는다(`FAILED`). 어느 쪽이든 닫는 쪽이 작업을 쥐고 만들던 쪽은
    # 완성 파일을 남기지 않는다.
    row = await world.maker.row(job)
    assert [closing.kind for closing in closings][0] in {ClosingKind.FAILED, ClosingKind.STOPPED}
    assert (row.worker_id, row.status is JobStatus.SUCCEEDED) == ("닫는-쪽", False)
    assert [name for name in world.maker.names() if name.endswith(".backup")] == []
    finished = [event for event in _events(caplog) if event["event"] == "job_finished"]
    assert [event["result"] for event in finished] == ["lost"]


async def test_기한_늘리기가_작업을_잃었다고_알려_그만둔_백업은_실패_기록을_남기지_않는다(
    world: World, gate: Path
) -> None:
    world.with_lease(SHORT_LEASE_SECONDS)
    await world.enqueue()
    job = await world.claim()
    running = asyncio.create_task(process_job(world.deps, job, lease_seconds=SHORT_LEASE_SECONDS))
    await until(world.partial_exists)
    await world.maker.take_over(job)

    await asyncio.wait_for(running, WAIT_SECONDS)  # 문을 열지 않아도 멈춘다.

    assert world.maker.names() == []
    row = await world.maker.row(job)
    assert (row.status, row.worker_id) == (JobStatus.RUNNING, "가져간-쪽")


async def test_작업자가_멈추라는_신호를_받으면_도는_백업을_기한을_기다리지_않고_끊긴_것으로_닫는다(
    world: World, gate: Path
) -> None:
    await world.enqueue()
    worker = world.start_worker()
    await until(world.partial_exists)

    began = time.monotonic()
    await worker.finish()

    assert time.monotonic() - began < LEASE_SECONDS
    row = (await _backup_jobs(world))[0]
    assert (row.status, row.last_error_code) == (JobStatus.FAILED, ErrorCode.INTERRUPTED)
    assert world.maker.names() == [NOW_STEM.failure_name]
    assert world.failure_record()["code"] == "interrupted"


async def test_백업이_도는_동안에도_다른_슬롯이_수집한_문서를_색인하고_검색도_된다(
    world: World, gate: Path, copy_world: CopyWorld
) -> None:
    await world.enqueue()
    worker = world.start_worker(concurrency=2)
    await until(world.partial_exists)

    ingested = await world.pipeline.ingest(휴가)
    async with asyncio.timeout(WAIT_SECONDS):
        while await world.pipeline.job_statuses(ingested.document_id) != ["succeeded"]:
            await asyncio.sleep(0.05)
    await reflect(world.pipeline)
    found = await search_documents(
        SearchDeps(
            unit_of_work=world.pipeline.unit_of_work,
            embedder_for=lambda _version: world.pipeline.pool(world.pipeline.version),
            reranker_for=lambda _knowledge_base: None,
            tokenize_keywords=world.deps.tokenize_keywords,
            search_copy=world.pipeline.search_copy,
            candidates=20,
            max_top_k=8,
            timeout_seconds=30.0,
        ),
        SearchRequest(
            query="연차휴가", top_k=5, knowledge_base=None, allowed_knowledge_base_ids=()
        ),
    )

    assert world.partial_exists()  # 그동안 백업은 아직 돈다.
    assert [hit.document_id for hit in found.hits] == [ingested.document_id]
    gate.write_bytes(b"open")
    await until(lambda: world.maker.names() == [NOW_STEM.backup_name])
    await worker.finish()
    assert (await _backup_jobs(world))[0].status is JobStatus.SUCCEEDED


async def test_백업의_시작과_끝을_이름과_크기와_걸린_시간과_함께_로그에_남긴다(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    await world.enqueue()
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    events = {event["event"]: event for event in _events(caplog)}
    assert events["backup_started"]["backup"] == NOW_STEM.backup_name
    finished = events["backup_finished"]
    assert finished["backup"] == NOW_STEM.backup_name
    # 크기는 쓴 멤버의 바이트 수를 더한 값이라 파일 크기(zip의 목차를 더한 값)를 넘지 않는다.
    size = finished["size_bytes"]
    assert isinstance(size, int)
    assert 0 < size <= (world.maker.root / NOW_STEM.backup_name).stat().st_size
    assert isinstance(finished["duration_ms"], float)
    assert finished["job_id"] == str(job.id)


async def test_때가_된_예약의_작업으로_백업을_만들고_지운_옛_백업의_이름을_로그에_남긴다(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    unit_of_work = world.pipeline.unit_of_work
    nightly = await add_backup_schedule(unit_of_work, "nightly", retention=2, next_run_at=STARTED)
    old = [
        put_scheduled_backup(
            world.maker.folder, world.maker.root, nightly, STARTED - timedelta(days=n)
        )
        for n in (1, 2, 3)
    ]
    await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=STARTED)
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    new = BackupStem(STARTED, "nightly")
    assert (await world.maker.row(job)).status is JobStatus.SUCCEEDED
    assert world.maker.names() == sorted([new.backup_name, old[0].backup_name])
    deleted = [
        event["backup"] for event in _events(caplog) if event["event"] == "backup_retention_deleted"
    ]
    assert sorted(str(name) for name in deleted) == sorted(stem.backup_name for stem in old[1:])


async def test_꺼진_예약의_작업은_백업_없이_닫고_이상이_아니라_건너뜀으로_로그에_남긴다(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    unit_of_work = world.pipeline.unit_of_work
    await add_backup_schedule(unit_of_work, "nightly", next_run_at=STARTED)
    await check_backup_schedules(unit_of_work, SEOUL_CALCULATOR, now=STARTED)
    async with unit_of_work.begin() as transaction:
        schedules = await transaction.backup_schedules.list_all()
    await BackupSchedules(unit_of_work, SEOUL_CALCULATOR).disable(schedules[0].name, now=STARTED)
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    row = await world.maker.row(job)
    assert (row.status, row.last_error_code) == (JobStatus.SUCCEEDED, None)
    assert world.maker.names() == []
    names = [event["event"] for event in _events(caplog)]
    assert "backup_skipped" in names
    assert "backup_withdrawn" not in names
    assert "backup_failed" not in names


async def test_도구가_표준_오류에_낸_글은_로그와_실패_기록과_작업_행_어디에도_남지_않는다(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "3")
    monkeypatch.setenv("FAKE_PG_STDERR", MARKER)
    await world.enqueue()
    job = await world.claim()

    await process_job(world.deps, job, lease_seconds=LEASE_SECONDS)

    formatter = JsonLinesFormatter()
    logged = "\n".join(formatter.format(record) for record in caplog.records)
    failed = next(event for event in _events(caplog) if event["event"] == "backup_failed")
    assert (failed["error_code"], failed["tool"], failed["tool_exit_code"]) == (
        "dump_failed",
        "pg_dump",
        3,
    )
    assert MARKER not in logged
    assert MARKER not in (world.maker.root / NOW_STEM.failure_name).read_text(encoding="utf-8")
    assert MARKER not in repr(await world.maker.row(job))


async def _backup_jobs(world: World) -> list[Job]:
    async with world.pipeline.engine.connect() as connection:
        rows = await connection.execute(text("SELECT id FROM jobs WHERE kind = 'backup'"))
        ids = [row[0] for row in rows]
    jobs: list[Job] = []
    async with world.pipeline.unit_of_work.begin() as transaction:
        for job_id in ids:
            found = await transaction.jobs.get(job_id)
            assert found is not None
            jobs.append(found)
    return jobs
