"""수집 유스케이스의 교차 시험(명세 "수집 API"의 동시 수집, "수집 파이프라인과 작업"의 원본 정리).

실제 테스트 PostgreSQL 위에서, 같은 키를 넣는 다른 요청이 지는 쪽의 사이에 끼어드는 순간을 정해 두고
돌린다. 끼어듦은 한 번이다. 진 쪽은 원본을 이긴 문서의 UUID 아래로 옮기고 갱신으로 다시 처리한다.
"""

import hashlib
import json
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import psycopg
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from tests.records import (
    NOW,
    insert_chunk,
    make_index_version,
    make_knowledge_base,
    seed_source_and_group,
)
from tests.support.backup_jobs import add_backup_job
from tests.support.interleaving import InterruptingBlobStore

from rag_engine.adapters.blob_store import LocalBlobStore
from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.postgres.document_store import PostgresDocumentStore
from rag_engine.adapters.postgres.job_queue import PostgresJobQueue
from rag_engine.adapters.postgres.unit_of_work import PostgresTransaction, PostgresUnitOfWork
from rag_engine.app.ingest import IngestRequest, IngestResult, ingest_document
from rag_engine.domain.entities import Document, IndexVersionStatus, IngestAction, Job, JobStatus
from rag_engine.domain.errors import (
    DocumentAlreadyExistsError,
    ErrorCode,
    InvalidInput,
    TransientFailure,
)
from rag_engine.domain.identifiers import new_id

PDF = b"%PDF-1.7 first"
OTHER_PDF = b"%PDF-1.7 second"
MAX_UPLOAD_BYTES = 1024 * 1024
KEY = "규정.pdf"


async def _nothing() -> None:
    return None


def _blobs(root: Path) -> list[Path]:
    return sorted(path for path in (root / "blobs").rglob("*") if path.is_file())


def _request(
    data: bytes,
    *,
    filename: str | None = KEY,
    key: str | None = None,
    updated_at: datetime | None = None,
) -> IngestRequest:
    return IngestRequest(
        filename=filename, data=data, key=key, group=None, metadata={}, updated_at=updated_at
    )


async def _ingest_request(
    unit_of_work: PostgresUnitOfWork, blob_store: LocalBlobStore, request: IngestRequest
) -> IngestResult:
    return await ingest_document(
        unit_of_work,
        blob_store,
        request,
        request_id=new_id(),
        now=NOW,
        max_upload_bytes=MAX_UPLOAD_BYTES,
    )


async def _ingest(
    unit_of_work: PostgresUnitOfWork, blob_store: LocalBlobStore, data: bytes
) -> IngestResult:
    return await _ingest_request(unit_of_work, blob_store, _request(data))


class _CustomizedUnitOfWork(PostgresUnitOfWork):
    """시험이 어댑터 하나를 바꿔 끼울 수 있게 하는 작업 단위. 하위 클래스가 `customize`를 채운다."""

    def __init__(self, engine: AsyncEngine) -> None:
        super().__init__(engine)
        self._test_engine = engine

    def customize(self, transaction: PostgresTransaction, connection: AsyncConnection) -> None:
        raise NotImplementedError

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[PostgresTransaction]:
        async with self._test_engine.connect() as connection, connection.begin():
            transaction = PostgresTransaction(connection)
            self.customize(transaction, connection)
            yield transaction


class _RacingDocumentStore(PostgresDocumentStore):
    """처음 `add`를 부르기 직전에 다른 수집이 끼어들어 먼저 커밋하게 한다."""

    def __init__(
        self, connection: AsyncConnection, interloper: Callable[[], Awaitable[None]]
    ) -> None:
        super().__init__(connection)
        self._interloper = interloper

    async def add(self, document: Document) -> None:
        interloper, self._interloper = self._interloper, _nothing
        await interloper()
        await super().add(document)


class _RacingUnitOfWork(_CustomizedUnitOfWork):
    def __init__(self, engine: AsyncEngine, interloper: Callable[[], Awaitable[None]]) -> None:
        super().__init__(engine)
        self._interloper = interloper

    def customize(self, transaction: PostgresTransaction, connection: AsyncConnection) -> None:
        transaction.documents = _RacingDocumentStore(connection, self._interloper)


class _RacingBlobStore(LocalBlobStore):
    """처음 쓰기가 끝난 직후에 다른 수집이 끼어들어 먼저 커밋하게 한다."""

    def __init__(self, root: Path, interloper: Callable[[], Awaitable[None]]) -> None:
        super().__init__(root)
        self._interloper = interloper

    async def write(self, key: str, data: bytes) -> None:
        await super().write(key, data)
        interloper, self._interloper = self._interloper, _nothing
        await interloper()


async def test_같은_키가_동시에_들어와_지면_이긴_문서로_갱신하고_원본을_그_문서_아래로_옮긴다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    winner: list[IngestResult] = []

    async def winner_ingests() -> None:
        winner.append(await _ingest(plain, store, PDF))

    loser = await _ingest(_RacingUnitOfWork(engine, winner_ingests), store, OTHER_PDF)

    (won,) = winner
    assert won.action is IngestAction.CREATED
    assert loser.action is IngestAction.UPDATED
    assert loser.document_id == won.document_id
    assert loser.job_id == won.job_id
    (blob,) = _blobs(tmp_path)
    assert blob.parent.name == str(won.document_id)
    assert blob.read_bytes() == OTHER_PDF
    async with plain.begin() as transaction:
        document = await transaction.documents.get(won.document_id)
    assert document is not None
    assert document.generation == 2
    assert document.blob_path == f"blobs/{won.document_id}/{blob.name}"


async def test_같은_내용이_동시에_들어와_지면_건너뛰고_진_쪽의_원본은_남기지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    winner: list[IngestResult] = []

    async def winner_ingests() -> None:
        winner.append(await _ingest(plain, store, PDF))

    loser = await _ingest(_RacingUnitOfWork(engine, winner_ingests), store, PDF)

    (won,) = winner
    assert (loser.action, loser.document_id, loser.job_id) == (
        IngestAction.UNCHANGED,
        won.document_id,
        None,
    )
    (blob,) = _blobs(tmp_path)
    assert blob.parent.name == str(won.document_id)
    assert blob.read_bytes() == PDF


async def test_원본을_쓴_뒤_같은_키의_문서가_먼저_커밋되면_원본을_그_문서_아래로_옮긴다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    winner: list[IngestResult] = []

    async def winner_ingests() -> None:
        winner.append(await _ingest(plain, LocalBlobStore(tmp_path), PDF))

    store = _RacingBlobStore(tmp_path, winner_ingests)

    loser = await _ingest(plain, store, OTHER_PDF)

    (won,) = winner
    assert loser.action is IngestAction.UPDATED
    assert loser.document_id == won.document_id
    (blob,) = _blobs(tmp_path)
    assert blob.parent.name == str(won.document_id)
    assert blob.read_bytes() == OTHER_PDF


class _FailingJobQueue(PostgresJobQueue):
    async def enqueue(self, document_id: UUID, request_id: UUID, now: datetime) -> Job:
        raise RuntimeError("작업을 넣다가 실패한다")


class _FailingJobUnitOfWork(_CustomizedUnitOfWork):
    def customize(self, transaction: PostgresTransaction, connection: AsyncConnection) -> None:
        transaction.jobs = _FailingJobQueue(connection)


async def test_작업_단위가_롤백되면_새로_쓴_원본을_지우고_문서도_남기지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)

    with pytest.raises(RuntimeError, match="작업을 넣다가"):
        await _ingest(_FailingJobUnitOfWork(engine), LocalBlobStore(tmp_path), PDF)

    assert _blobs(tmp_path) == []
    async with plain.begin() as transaction:
        source = await transaction.catalog.get_source("default")
        assert source is not None
        assert await transaction.documents.get_by_key(source.id, KEY) is None


class _CommitThenFailUnitOfWork(PostgresUnitOfWork):
    """두 번째 블록(쓰기)은 커밋한 뒤 나가며 예외를 낸다. 커밋 응답을 받지 못한 연결이다."""

    def __init__(self, engine: AsyncEngine) -> None:
        super().__init__(engine)
        self._blocks = 0

    @asynccontextmanager
    async def begin(self) -> AsyncGenerator[PostgresTransaction]:
        self._blocks += 1
        async with super().begin() as transaction:
            yield transaction
        if self._blocks == 2:
            raise ConnectionError("커밋 응답을 받지 못했다")


async def test_커밋이_됐는지_모르는_실패_뒤에는_문서_행이_가리키는_원본을_지우지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)

    with pytest.raises(ConnectionError, match="커밋 응답"):
        await _ingest(_CommitThenFailUnitOfWork(engine), store, PDF)

    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == PDF
    retried = await _ingest(plain, store, PDF)
    assert retried.action is IngestAction.UNCHANGED
    (kept,) = _blobs(tmp_path)
    assert kept == blob


class _StubbornBlobStore(LocalBlobStore):
    """지우지 못하는 파일 저장소(Windows에서 열린 파일 등)."""

    async def delete(self, key: str) -> None:
        raise TransientFailure(ErrorCode.BLOB_STORE_ERROR, "원본을 지우지 못했다")


async def test_커밋_뒤_옛_원본을_지우지_못해도_수집은_성공하고_고아_원본을_로그에_남긴다(
    engine: AsyncEngine, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = _StubbornBlobStore(tmp_path)
    await _ingest(plain, store, PDF)

    with caplog.at_level(logging.WARNING, logger="rag_engine.app.ingest"):
        result = await _ingest(plain, store, OTHER_PDF)

    assert result.action is IngestAction.UPDATED
    assert len(_blobs(tmp_path)) == 2
    (record,) = caplog.records
    line = JsonLinesFormatter().format(record)
    payload = json.loads(line)
    assert payload["event"] == "orphan_blob_left"
    assert payload["exception"]["type"] == "rag_engine.domain.errors.TransientFailure"
    assert payload["exception"]["message"] == "원본을 지우지 못했다"
    assert "blobs/" not in line


class _SecondWriteFailsBlobStore(LocalBlobStore):
    """첫 쓰기는 하고 두 번째 쓰기부터 실패하는 파일 저장소."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self._writes = 0

    async def write(self, key: str, data: bytes) -> None:
        self._writes += 1
        if self._writes > 1:
            raise TransientFailure(ErrorCode.BLOB_STORE_ERROR, "다시 쓰지 못했다")
        await super().write(key, data)


async def test_이긴_문서_아래로_옮기다_쓰기가_실패하면_처음_쓴_원본을_지우고_오류를_올린다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    winner: list[IngestResult] = []

    async def winner_ingests() -> None:
        winner.append(await _ingest(plain, LocalBlobStore(tmp_path), PDF))

    loser_store = _SecondWriteFailsBlobStore(tmp_path)

    with pytest.raises(TransientFailure, match="다시 쓰지 못했다"):
        await _ingest(_RacingUnitOfWork(engine, winner_ingests), loser_store, OTHER_PDF)

    (won,) = winner
    (blob,) = _blobs(tmp_path)
    assert blob.parent.name == str(won.document_id)
    assert blob.read_bytes() == PDF


async def test_같은_새_내용의_두_수집_중_한쪽이_롤백되어도_커밋된_쪽의_원본을_지우지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    first = await _ingest(plain, LocalBlobStore(tmp_path), PDF)

    async def rolled_back_ingest() -> None:
        with pytest.raises(RuntimeError, match="작업을 넣다가"):
            await _ingest(_FailingJobUnitOfWork(engine), LocalBlobStore(tmp_path), OTHER_PDF)

    committed = await _ingest(
        plain, InterruptingBlobStore(tmp_path, after_write=rolled_back_ingest), OTHER_PDF
    )

    assert committed.action is IngestAction.UPDATED
    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == OTHER_PDF
    async with plain.begin() as transaction:
        document = await transaction.documents.get(first.document_id)
    assert document is not None
    assert document.blob_path == f"blobs/{first.document_id}/{blob.name}"


async def test_옛_원본을_지우는_동안_옛_내용으로_되돌리는_수집이_와도_커밋된_원본이_남는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    first = await _ingest(plain, LocalBlobStore(tmp_path), PDF)
    reverted: list[IngestResult] = []

    async def revert_to_old_content() -> None:
        reverted.append(await _ingest(plain, LocalBlobStore(tmp_path), PDF))

    changed = await _ingest(
        plain, InterruptingBlobStore(tmp_path, before_delete=revert_to_old_content), OTHER_PDF
    )

    assert changed.action is IngestAction.UPDATED
    (back,) = reverted
    assert back.action is IngestAction.UPDATED
    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == PDF
    async with plain.begin() as transaction:
        document = await transaction.documents.get(first.document_id)
    assert document is not None
    assert document.blob_path == f"blobs/{first.document_id}/{blob.name}"
    assert document.content_hash == hashlib.sha256(PDF).hexdigest()


async def test_키도_파일_이름도_없으면_거부하고_원본도_작업도_남기지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)

    with pytest.raises(InvalidInput) as raised:
        await _ingest_request(plain, LocalBlobStore(tmp_path), _request(PDF, filename=None))

    assert raised.value.loc == ("key",)
    assert _blobs(tmp_path) == []


async def test_파일_이름에_NUL이_있으면_거부하고_원본도_작업도_남기지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)

    with pytest.raises(InvalidInput) as raised:
        await _ingest_request(
            plain, LocalBlobStore(tmp_path), _request(PDF, filename="규정\x00.pdf", key="정책.pdf")
        )

    assert raised.value.loc == ("file",)
    assert _blobs(tmp_path) == []


async def test_파일_이름이_없어도_키가_있으면_키가_문서의_키이고_제목의_바탕이_된다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    source, _ = await seed_source_and_group(plain)

    result = await _ingest_request(
        plain, LocalBlobStore(tmp_path), _request(PDF, filename=None, key="정책.pdf")
    )

    assert result.action is IngestAction.CREATED
    async with plain.begin() as transaction:
        document = await transaction.documents.get_by_key(source.id, "정책.pdf")
    assert document is not None
    assert (document.id, document.title) == (result.document_id, "정책")


async def test_같은_내용을_갱신일만_바꿔_넣으면_조각의_복사_칸의_갱신일이_따라간다(
    engine: AsyncEngine, empty_database_url: str, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    _, group = await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    first = await _ingest(plain, store, PDF)
    knowledge_base = make_knowledge_base()
    version = make_index_version(knowledge_base, IndexVersionStatus.BUILDING)
    async with plain.begin() as transaction:
        await transaction.catalog.add_knowledge_base(knowledge_base)
        await transaction.catalog.add_index_version(version)
    insert_chunk(empty_database_url, first.document_id, version.id, group.id)
    newer = datetime(2026, 12, 1, tzinfo=UTC)

    result = await _ingest_request(plain, store, _request(PDF, updated_at=newer))

    assert result.action is IngestAction.UNCHANGED
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        ((updated_at,),) = connection.execute("SELECT updated_at FROM chunks").fetchall()
    assert updated_at.date().isoformat() == "2026-12-01"


# 원본 지우기 미루기(backup-upgrade 명세 "원본 지우기 미루기", 티켓 04) -------------------------


async def test_도는_백업_작업이_있으면_갱신한_옛_원본을_지우지_않는다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    first = await _ingest(plain, store, PDF)
    await add_backup_job(engine, JobStatus.RUNNING)

    result = await _ingest(plain, store, OTHER_PDF)

    assert result.action is IngestAction.UPDATED
    assert sorted(blob.read_bytes() for blob in _blobs(tmp_path)) == sorted([PDF, OTHER_PDF])
    async with plain.begin() as transaction:
        document = await transaction.documents.get(first.document_id)
    assert document is not None
    assert (tmp_path / str(document.blob_path)).read_bytes() == OTHER_PDF


async def test_기한이_지난_도는_백업_작업도_옛_원본을_미룬다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    await _ingest(plain, store, PDF)
    await add_backup_job(engine, JobStatus.RUNNING, leased_until=NOW - timedelta(hours=1))

    await _ingest(plain, store, OTHER_PDF)

    assert len(_blobs(tmp_path)) == 2


async def test_대기_중인_백업_작업만_있으면_옛_원본을_지운다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    await _ingest(plain, store, PDF)
    await add_backup_job(engine, JobStatus.QUEUED)

    await _ingest(plain, store, OTHER_PDF)

    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == OTHER_PDF


class _BackupCheckFailsJobQueue(PostgresJobQueue):
    async def has_running_backup(self) -> bool:
        raise ConnectionError("작업 표를 읽지 못했다")


class _BackupCheckFailsUnitOfWork(_CustomizedUnitOfWork):
    def customize(self, transaction: PostgresTransaction, connection: AsyncConnection) -> None:
        transaction.jobs = _BackupCheckFailsJobQueue(connection)


async def test_도는_백업_작업이_있는지_읽지_못하면_옛_원본을_지우지_않고_고아로_남긴다(
    engine: AsyncEngine, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    await _ingest(plain, store, PDF)

    with caplog.at_level(logging.WARNING, logger="rag_engine.app.ingest"):
        result = await _ingest(_BackupCheckFailsUnitOfWork(engine), store, OTHER_PDF)

    assert result.action is IngestAction.UPDATED
    remaining = len(_blobs(tmp_path))
    assert remaining == 2, f"조회가 실패한 뒤 남은 원본이 {remaining}개다"
    (record,) = caplog.records
    assert json.loads(JsonLinesFormatter().format(record))["event"] == "orphan_blob_left"


class _BackupStartsDuringRecordJobQueue(PostgresJobQueue):
    """수집이 문서 행을 쓰는 작업 단위 안에서(커밋 전) 백업 작업이 다른 연결로 도는 상태가 된다."""

    def __init__(
        self, connection: AsyncConnection, start_backup: Callable[[], Awaitable[None]]
    ) -> None:
        super().__init__(connection)
        self._start_backup = start_backup

    async def enqueue(self, document_id: UUID, request_id: UUID, now: datetime) -> Job:
        await self._start_backup()
        return await super().enqueue(document_id, request_id, now)


class _BackupStartsDuringRecordUnitOfWork(_CustomizedUnitOfWork):
    def __init__(self, engine: AsyncEngine) -> None:
        super().__init__(engine)
        self._engine = engine

    def customize(self, transaction: PostgresTransaction, connection: AsyncConnection) -> None:
        async def start_backup() -> None:
            await add_backup_job(self._engine, JobStatus.RUNNING)

        transaction.jobs = _BackupStartsDuringRecordJobQueue(connection, start_backup)


async def test_백업이_수집의_커밋_전에_도는_상태가_되어도_커밋_뒤_조회가_보고_옛_원본을_미룬다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    await _ingest(plain, store, PDF)

    result = await _ingest(_BackupStartsDuringRecordUnitOfWork(engine), store, OTHER_PDF)

    assert result.action is IngestAction.UPDATED
    assert len(_blobs(tmp_path)) == 2


async def test_도는_백업_작업이_있으면_롤백된_수집의_새_원본_뒷정리도_미룬다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    await add_backup_job(engine, JobStatus.RUNNING)

    with pytest.raises(RuntimeError, match="작업을 넣다가"):
        await _ingest(_FailingJobUnitOfWork(engine), LocalBlobStore(tmp_path), PDF)

    # 이 뒷정리는 커밋됐는지 모르는 실패 뒤의 것이라, 문서 행이 가리킨 적이 없다고 잘라 말하지 못해
    # 미룬다.
    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == PDF


async def test_도는_백업_작업이_있어도_지고_옮겨_간_쪽의_처음_원본은_지운다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    winner: list[IngestResult] = []

    async def winner_ingests() -> None:
        winner.append(await _ingest(plain, store, PDF))

    await add_backup_job(engine, JobStatus.RUNNING)

    loser = await _ingest(_RacingUnitOfWork(engine, winner_ingests), store, OTHER_PDF)

    (won,) = winner
    assert loser.action is IngestAction.UPDATED
    # 이긴 문서 아래에는 이긴 쪽의 옛 원본(갱신이라 미룬다)과 진 쪽이 옮겨 쓴 새 원본만 있다.
    # 진 쪽이 처음 쓴 다른 문서 아래의 원본은 도는 백업이 있어도 지운다.
    blobs = _blobs(tmp_path)
    assert {blob.parent.name for blob in blobs} == {str(won.document_id)}
    assert sorted(blob.read_bytes() for blob in blobs) == sorted([PDF, OTHER_PDF])


async def test_도는_백업_작업이_있어도_옮기다_실패한_쪽의_처음_원본은_지운다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    winner: list[IngestResult] = []

    async def winner_ingests() -> None:
        winner.append(await _ingest(plain, LocalBlobStore(tmp_path), PDF))

    await add_backup_job(engine, JobStatus.RUNNING)

    with pytest.raises(TransientFailure, match="다시 쓰지 못했다"):
        await _ingest(
            _RacingUnitOfWork(engine, winner_ingests),
            _SecondWriteFailsBlobStore(tmp_path),
            OTHER_PDF,
        )

    (won,) = winner
    (blob,) = _blobs(tmp_path)
    assert blob.parent.name == str(won.document_id)
    assert blob.read_bytes() == PDF


async def test_도는_백업_작업이_있어도_문서_행이_가리킨_적이_없는_새_원본은_바로_지운다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    await _ingest(plain, store, PDF)
    await add_backup_job(engine, JobStatus.RUNNING)

    result = await _ingest(plain, store, PDF)

    assert result.action is IngestAction.UNCHANGED
    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == PDF


class _AlwaysLosingDocumentStore(PostgresDocumentStore):
    """처음 부른 `get_by_key`에는 문서가 없다고 답하고, 그 뒤로는 부를 때마다 다른 ID의 문서를 낸다.
    같은 키의 문서를 다른 요청이 계속 먼저 만드는 모양이다."""

    def __init__(self, connection: AsyncConnection, calls: list[int], template: Document) -> None:
        super().__init__(connection)
        self._calls = calls
        self._template = template

    async def get_by_key(self, source_id: UUID, key: str) -> Document | None:
        self._calls[0] += 1
        if self._calls[0] == 1:
            return None
        return replace(self._template, id=new_id())


class _AlwaysLosingUnitOfWork(_CustomizedUnitOfWork):
    def __init__(self, engine: AsyncEngine, template: Document) -> None:
        super().__init__(engine)
        self._calls = [0]
        self._template = template

    def customize(self, transaction: PostgresTransaction, connection: AsyncConnection) -> None:
        transaction.documents = _AlwaysLosingDocumentStore(connection, self._calls, self._template)


async def test_도는_백업_작업이_있어도_시도를_다_쓴_쪽의_원본은_지운다(
    engine: AsyncEngine, tmp_path: Path
) -> None:
    plain = PostgresUnitOfWork(engine)
    source, _ = await seed_source_and_group(plain)
    store = LocalBlobStore(tmp_path)
    await _ingest(plain, store, PDF)
    async with plain.begin() as transaction:
        existing = await transaction.documents.get_by_key(source.id, KEY)
    assert existing is not None
    await add_backup_job(engine, JobStatus.RUNNING)

    with pytest.raises(DocumentAlreadyExistsError, match="같은 키의 문서가 생겼다"):
        await _ingest(_AlwaysLosingUnitOfWork(engine, existing), store, OTHER_PDF)

    (blob,) = _blobs(tmp_path)
    assert blob.read_bytes() == PDF
