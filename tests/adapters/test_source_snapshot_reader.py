"""원천과 동기화 기록을 읽는 어댑터(diag-bundle 티켓 09, 명세 "사실 칸", "서버 시험과 계약 시험").

테스트 PostgreSQL에 원천과 동기화 기록을 넣고 `PostgresSourceSnapshotReader`가 읽은 것과 그것으로
지은 사실 칸 `sources`를 본다. 지운 원천을 빼는지, 이름 차례인지, 원천마다 최근 스무 건이 최근
것부터 나오는지, 묶음에 싣는 칸이 허용 목록뿐인지(설정, 제외 패턴의 글, 기록의 `options`, 작업과
기록의 ID가 없는지)를 가른다.
"""

import asyncio
import json
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import NOW

from rag_engine.adapters.connectors.registry import REQUEST_CALL_TIMEOUT_SECONDS
from rag_engine.adapters.postgres.source_snapshot import PostgresSourceSnapshotReader
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.diag_database_read import DatabaseReadTimedOutError, read_within_limit
from rag_engine.domain.diag_sources import (
    SOURCE_CHECK_LIMIT_SECONDS,
    SYNC_RECORDS_PER_SOURCE,
    sources_fact,
)
from rag_engine.domain.entities import (
    Group,
    Source,
    SourceKind,
    SyncRecord,
    SyncRecordStatus,
    SyncTrigger,
)
from rag_engine.domain.identifiers import new_id

MARKER = "표지-ZXQ-비밀"


def _pull(name: str, group: Group) -> Source:
    return Source(
        new_id(),
        name,
        SourceKind.PULL,
        NOW,
        connector="server_path",
        config={"folder": f"/docs/{MARKER}/{name}", "token": MARKER},
        group_id=group.id,
        schedule="0 3 * * *",
        next_run_at=NOW + timedelta(hours=1),
        paused=False,
        exclude_patterns=(f"{MARKER}/*", "*.tmp"),
    )


def _record(source_id: UUID, minutes: int, *, status: SyncRecordStatus) -> SyncRecord:
    return SyncRecord(
        id=new_id(),
        source_id=source_id,
        job_id=None,
        trigger=SyncTrigger.SCHEDULE,
        options={"reread": MARKER},
        status=status,
        failure_code="source_unreadable" if status is SyncRecordStatus.FAILED else None,
        created_at=NOW + timedelta(minutes=minutes),
        started_at=NOW + timedelta(minutes=minutes),
        finished_at=NOW + timedelta(minutes=minutes, seconds=3),
        listed=minutes,
        added=1,
        updated=0,
        deleted=0,
        unchanged=0,
        skipped={"encrypted": 1},
        not_accepted={},
        failed={},
    )


async def _seed(engine: AsyncEngine) -> tuple[Source, Source, Source]:
    """가져오는 원천 둘(`b-docs`, `a-docs`), 밀어 넣는 원천 하나, 지운 원천 하나를 넣는다."""
    unit_of_work = PostgresUnitOfWork(engine)
    group = Group(new_id(), "default", "")
    later = _pull("b-docs", group)
    earlier = _pull("a-docs", group)
    push = Source(new_id(), "push-docs", SourceKind.PUSH, NOW)
    gone = _pull("gone-docs", group)
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_group(group)
        for source in (later, earlier, push, gone):
            await transaction.catalog.add_source(source)
        await transaction.catalog.mark_source_deleted(gone.id, NOW)
        for minutes in range(SYNC_RECORDS_PER_SOURCE + 5):
            await transaction.sync_records.add(
                _record(later.id, minutes, status=SyncRecordStatus.SUCCEEDED)
            )
        await transaction.sync_records.add(_record(earlier.id, 1, status=SyncRecordStatus.FAILED))
        await transaction.sync_records.add(_record(gone.id, 1, status=SyncRecordStatus.SUCCEEDED))
    return later, earlier, push


async def test_지우지_않은_원천을_가져오는_것과_밀어_넣는_것_모두_이름_차례로_읽는다(
    engine: AsyncEngine,
) -> None:
    await _seed(engine)

    snapshots = await PostgresSourceSnapshotReader(lambda: engine).read_sources(
        SYNC_RECORDS_PER_SOURCE
    )

    assert [snapshot.source.name for snapshot in snapshots] == ["a-docs", "b-docs", "push-docs"]
    assert [snapshot.source.kind for snapshot in snapshots] == [
        SourceKind.PULL,
        SourceKind.PULL,
        SourceKind.PUSH,
    ]


async def test_원천마다_동기화_기록을_최근_것부터_스무_건까지만_읽는다(
    engine: AsyncEngine,
) -> None:
    later, earlier, push = await _seed(engine)

    snapshots = await PostgresSourceSnapshotReader(lambda: engine).read_sources(
        SYNC_RECORDS_PER_SOURCE
    )

    by_name = {snapshot.source.name: snapshot.records for snapshot in snapshots}
    assert len(by_name["b-docs"]) == SYNC_RECORDS_PER_SOURCE == 20
    # 기록의 ID는 시간 차례의 UUID라 ID가 큰 것이 최근 것이다. 25건을 넣었으니 24번째부터
    # 5번째까지다.
    assert [record.listed for record in by_name["b-docs"]] == list(range(24, 4, -1))
    assert [record.source_id for record in by_name["a-docs"]] == [earlier.id]
    assert by_name["push-docs"] == ()
    assert later.id != push.id


async def test_읽는_건수를_인자로_받는다(engine: AsyncEngine) -> None:
    await _seed(engine)

    snapshots = await PostgresSourceSnapshotReader(lambda: engine).read_sources(3)

    assert {snapshot.source.name: len(snapshot.records) for snapshot in snapshots} == {
        "a-docs": 1,
        "b-docs": 3,
        "push-docs": 0,
    }


async def test_원천이_없으면_빈_목록이다(engine: AsyncEngine) -> None:
    snapshots = await PostgresSourceSnapshotReader(lambda: engine).read_sources(20)

    assert snapshots == []


async def test_사실_칸은_허용_목록의_칸만_싣고_설정과_제외_패턴의_글과_옵션과_ID를_싣지_않는다(
    engine: AsyncEngine,
) -> None:
    later, earlier, _ = await _seed(engine)
    snapshots = await PostgresSourceSnapshotReader(lambda: engine).read_sources(
        SYNC_RECORDS_PER_SOURCE
    )

    fact = sources_fact(snapshots)

    assert isinstance(fact, list)
    assert [entry["name"] for entry in fact if isinstance(entry, dict)] == [
        "a-docs",
        "b-docs",
        "push-docs",
    ]
    first = fact[0]
    assert isinstance(first, dict)
    assert list(first) == [
        "name",
        "kind",
        "connector",
        "schedule",
        "next_run_at",
        "paused",
        "exclude_pattern_count",
        "sync_records",
    ]
    assert first["exclude_pattern_count"] == 2
    records = first["sync_records"]
    assert isinstance(records, list)
    record = records[0]
    assert isinstance(record, dict)
    assert list(record) == [
        "trigger",
        "status",
        "failure_code",
        "created_at",
        "started_at",
        "finished_at",
        "cancel_requested_at",
        "listed",
        "added",
        "updated",
        "deleted",
        "unchanged",
        "skipped",
        "not_accepted",
        "failed",
        "processed",
    ]
    text = json.dumps(fact, ensure_ascii=False)
    # 표지는 원천의 설정, 제외 패턴의 글, 기록의 옵션에 심었다. 폴더 경로와 ID도 싣지 않는다.
    assert MARKER not in text
    assert "/docs/" not in text
    for identifier in (later.id, earlier.id):
        assert str(identifier) not in text
    for snapshot in snapshots:
        for sync in snapshot.records:
            assert str(sync.id) not in text


def _checked_out(engine: AsyncEngine) -> int:
    """엔진 풀이 빌려 주고 돌려받지 못한 연결의 수."""
    pool = engine.pool
    checkedout = getattr(pool, "checkedout", None)
    assert callable(checkedout)
    count = checkedout()
    assert isinstance(count, int)
    return count


async def test_한도로_끊은_읽기는_연결을_쥔_채_남지_않고_같은_엔진으로_다시_읽을_수_있다(
    engine: AsyncEngine,
) -> None:
    await _seed(engine)
    reader = PostgresSourceSnapshotReader(lambda: engine)
    # 다른 연결이 원천 표를 잠가 읽기가 첫 질의에서 멈추게 한다.
    async with engine.connect() as locker:
        await locker.execute(sa.text("LOCK TABLE sources IN ACCESS EXCLUSIVE MODE"))
        for _ in range(3):
            started = asyncio.get_running_loop().time()
            with pytest.raises(DatabaseReadTimedOutError):
                await read_within_limit(lambda: reader.read_sources(SYNC_RECORDS_PER_SOURCE), 0.3)
            assert asyncio.get_running_loop().time() - started < 5.0
            # 잠근 연결 하나만 빌려 간 채이고, 끊은 읽기의 연결은 돌아왔다.
            assert _checked_out(engine) == 1
        await locker.rollback()

    snapshots = await reader.read_sources(SYNC_RECORDS_PER_SOURCE)

    assert len(snapshots) == 3


def test_원천_하나의_연결_확인_한도는_커넥터를_부르는_자리의_호출_한도와_같다() -> None:
    assert SOURCE_CHECK_LIMIT_SECONDS == REQUEST_CALL_TIMEOUT_SECONDS
