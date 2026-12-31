"""정리 작업이 평가의 글과 오래된 평가 실행을 지운다(eval-screen 티켓 11, 명세 "결과와 보관", "일이
겹칠 때").

실제 테스트 PostgreSQL 위에서 평가를 작업자 길로 돌리고 정리 작업을 한 번씩 돌린다. 겹치는 일은
작업 단위 하나를 커밋 직전에 멈춰 두고 다른 쪽을 돌려 차례를 정한다.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import psycopg
import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import (
    RETENTION_DAYS,
    delete_source_and_drain,
    ingest_into,
    push_source,
    run_cleanup_at,
)
from tests.records import NOW
from tests.support.evaluation_run_world import (
    LEAVE_KEY,
    STARTER,
    TRAVEL,
    TRAVEL_KEY,
    FakeReranker,
    Query,
    Rerank,
    Reranking,
    document_only,
    index_both,
    make_set,
    passage,
    process,
    read_queries,
    read_run,
    run_queued,
    start,
    worker_deps,
)
from tests.support.evaluation_seed import Seeded, seed_run
from tests.support.pipeline import Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.postgres.document_store import PostgresDocumentStore
from rag_engine.adapters.postgres.evaluation_run_store import PostgresEvaluationRunStore
from rag_engine.adapters.postgres.restore_touch import PostgresRestoreTouch
from rag_engine.app.evaluation_runs import (
    cancel_evaluation,
    delete_evaluation_run,
    get_evaluation_run_query,
)
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.app.evaluation_sets import delete_evaluation_set
from rag_engine.app.index_document import index_document
from rag_engine.app.schedule_check import check_evaluation_schedules
from rag_engine.domain.entities import EVALUATION_JOB_KINDS, Document
from rag_engine.domain.errors import ErrorCode, PermanentFailure
from rag_engine.domain.evaluation_runs import EvaluationRun, RunHit, RunOwner, RunStatus
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.identifiers import new_id

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

EVALUATION_RETENTION = 90
_BOTH = Query("연차 휴가는 며칠 생기나", (passage(), passage(TRAVEL, TRAVEL_KEY)))


async def _finished_run(
    pipeline: Pipeline, set_id: UUID, *, at: datetime = NOW, rerank: Rerank = Rerank.OFF
) -> UUID:
    pipeline.clock[0] = at
    run_id = await start(pipeline, set_id, rerank=rerank, at=at)
    await run_queued(pipeline)
    return run_id


async def _run_ids(pipeline: Pipeline) -> set[UUID]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(sa.text("SELECT id FROM eval_runs"))
        return {row[0] for row in rows}


async def _count(pipeline: Pipeline, query: str) -> int:
    async with pipeline.engine.connect() as connection:
        return (await connection.execute(sa.text(query))).scalar_one()


async def _hits(pipeline: Pipeline, run_id: UUID) -> dict[str, RunHit]:
    query = (await read_queries(pipeline, run_id))[0]
    detail = await get_evaluation_run_query(pipeline.unit_of_work, run_id, query.id)
    return {hit.key: hit for hit in detail.hits}


def _later(days: float) -> datetime:
    return NOW + timedelta(days=days)


def _erased(hit: RunHit) -> bool:
    return hit.text is None and hit.section is None


async def test_완전히_지운_문서의_줄은_글과_절_경로만_비운다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    run_id = await _finished_run(pipeline, await make_set(pipeline, _BOTH), rerank=Rerank.ON)
    before = await _hits(pipeline, run_id)
    await pipeline.delete(LEAVE_KEY)

    await run_cleanup_at(pipeline, days_later=RETENTION_DAYS + 1)

    hits = await _hits(pipeline, run_id)
    leave, travel = hits[LEAVE_KEY], hits[TRAVEL_KEY]
    assert _erased(leave)
    assert (leave.places, leave.document_name, leave.matched_evidence) == (
        before[LEAVE_KEY].places,
        "휴가",
        (0,),
    )
    assert travel == before[TRAVEL_KEY]


async def test_보관_기간이_남은_지운_문서의_글은_남는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    run_id = await _finished_run(pipeline, await make_set(pipeline, _BOTH))
    await pipeline.delete(LEAVE_KEY)

    await run_cleanup_at(pipeline, days_later=RETENTION_DAYS - 1)

    assert not _erased((await _hits(pipeline, run_id))[LEAVE_KEY])


async def test_지운_원천의_문서_행이_없어져도_줄의_글은_비워진다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    source = await push_source(pipeline, "wiki")
    await ingest_into(pipeline, source, "안내.docx")
    await index_document(pipeline.deps(), await pipeline.claim(excluding=EVALUATION_JOB_KINDS))
    run_id = await _finished_run(pipeline, await make_set(pipeline, _BOTH))
    await delete_source_and_drain(pipeline, source)

    await run_cleanup_at(pipeline, days_later=RETENTION_DAYS + 1)

    assert await _count(pipeline, "SELECT count(*) FROM documents") == 2
    hits = await _hits(pipeline, run_id)
    assert _erased(hits["안내.docx"])
    assert not _erased(hits[LEAVE_KEY])


async def _delete_and_purge(pipeline: Pipeline, key: str) -> None:
    """지금 시각에 문서를 지우고 보관 기간 뒤의 정리 작업을 돌린 다음 시계를 되돌린다."""
    now = pipeline.clock[0]
    await pipeline.delete(key)
    await run_cleanup_at(pipeline, at=now + timedelta(days=RETENTION_DAYS + 1))
    pipeline.clock[0] = now


async def test_재는_사이에_완전히_지운_문서의_글은_싣지_않는다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    # 기대 근거는 출장 문서뿐이고 휴가 문서는 위쪽에 든 다른 조각이다.
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),)))
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    reranker = FakeReranker(act=lambda: _delete_and_purge(pipeline, LEAVE_KEY))

    await run_queued(pipeline, Reranking(reranker))

    assert (await read_run(pipeline, run_id)).status is RunStatus.COMPLETED
    hits = await _hits(pipeline, run_id)
    assert _erased(hits[LEAVE_KEY]) and not _erased(hits[TRAVEL_KEY])


async def test_재는_사이에_원천의_정리로_문서_행이_없어지면_글을_싣지_않는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    source = await push_source(pipeline, "wiki")
    await ingest_into(pipeline, source, "안내.docx")
    await index_document(pipeline.deps(), await pipeline.claim(excluding=EVALUATION_JOB_KINDS))
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),)))
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)

    async def purge_source() -> None:
        now = pipeline.clock[0]
        await delete_source_and_drain(pipeline, source)
        await run_cleanup_at(pipeline, at=now + timedelta(days=RETENTION_DAYS + 1))
        pipeline.clock[0] = now

    await run_queued(pipeline, Reranking(FakeReranker(act=purge_source)))

    assert await _count(pipeline, "SELECT count(*) FROM documents") == 2
    assert _erased((await _hits(pipeline, run_id))["안내.docx"])


class _Gate:
    """저장소 메서드 하나를 부른 뒤 `release`가 설 때까지 그 작업 단위를 열어 둔다."""

    def __init__(self) -> None:
        self.paused = asyncio.Event()
        self.release = asyncio.Event()

    async def wait(self) -> None:
        self.paused.set()
        await self.release.wait()


def _gate_purge(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresDocumentStore.purge

    async def purge(store: PostgresDocumentStore, document: Document, purged_at: datetime) -> None:
        await original(store, document, purged_at)
        await gate.wait()

    monkeypatch.setattr(PostgresDocumentStore, "purge", purge)
    return gate


def _gate_add_hits(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresEvaluationRunStore.add_hits

    async def add_hits(
        store: PostgresEvaluationRunStore, run_query_id: UUID, hits: Sequence[RunHit]
    ) -> None:
        await original(store, run_query_id, hits)
        await gate.wait()

    monkeypatch.setattr(PostgresEvaluationRunStore, "add_hits", add_hits)
    return gate


def _gate_erase(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresEvaluationRunStore.erase_hit_texts

    async def erase(store: PostgresEvaluationRunStore, document_ids: Sequence[UUID]) -> None:
        await original(store, document_ids)
        await gate.wait()

    monkeypatch.setattr(PostgresEvaluationRunStore, "erase_hit_texts", erase)
    return gate


def _gate_run_lock(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresEvaluationRunStore.lock

    async def lock(store: PostgresEvaluationRunStore, run_id: UUID) -> EvaluationRun | None:
        run = await original(store, run_id)
        await gate.wait()
        return run

    monkeypatch.setattr(PostgresEvaluationRunStore, "lock", lock)
    return gate


async def _overlap(
    gate: _Gate,
    first: Callable[[], Awaitable[object]],
    second: Callable[[], Awaitable[object]],
) -> None:
    """`first`가 `gate`에서 멈춘 채로 `second`를 시작해, `second`가 기다리는지 본 뒤 둘을 끝낸다."""
    async with asyncio.timeout(60):
        holding = asyncio.ensure_future(first())
        await gate.paused.wait()
        waiting = asyncio.ensure_future(second())
        done, _ = await asyncio.wait({waiting}, timeout=0.5)
        assert not done
        gate.release.set()
        await asyncio.gather(holding, waiting)


@pytest.mark.parametrize("first", ["완전_삭제", "결과_저장"])
async def test_결과의_저장과_문서의_완전_삭제가_겹쳐도_글이_남지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, first: str
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(TRAVEL, TRAVEL_KEY),)))
    run_id = await start(pipeline, set_id, rerank=Rerank.ON)
    measured = _Gate()
    reranker = FakeReranker(act=measured.wait)
    deps = worker_deps(pipeline, Reranking(reranker))
    job = await pipeline.claim()
    async with asyncio.timeout(60):
        worker = asyncio.ensure_future(process(deps, job))
        await measured.paused.wait()
        # 재는 일은 끝났고 저장만 남았다. 이제 문서를 지운다.
        await pipeline.delete(LEAVE_KEY)
        purge_at = NOW + timedelta(days=RETENTION_DAYS + 1)
        if first == "완전_삭제":
            gate = _gate_purge(monkeypatch)
            purging = asyncio.ensure_future(run_cleanup_at(pipeline, at=purge_at))
            await gate.paused.wait()
            pipeline.clock[0] = NOW
            measured.release.set()
            done, _ = await asyncio.wait({worker}, timeout=0.5)
            assert not done
        else:
            gate = _gate_add_hits(monkeypatch)
            measured.release.set()
            await gate.paused.wait()
            purging = asyncio.ensure_future(run_cleanup_at(pipeline, at=purge_at))
            done, _ = await asyncio.wait({purging}, timeout=0.5)
            assert not done
        gate.release.set()
        await asyncio.gather(worker, purging)

    hits = await _hits(pipeline, run_id)
    assert _erased(hits[LEAVE_KEY]) and not _erased(hits[TRAVEL_KEY])


@pytest.mark.parametrize("first", ["글_비움", "실행_삭제"])
async def test_글을_비우는_일과_실행의_삭제가_겹쳐도_멈추지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, first: str
) -> None:
    await index_both(pipeline)
    run_id = await _finished_run(pipeline, await make_set(pipeline, _BOTH))
    await pipeline.delete(LEAVE_KEY)

    def erase() -> Awaitable[object]:
        return run_cleanup_at(pipeline, days_later=RETENTION_DAYS + 1)

    def delete() -> Awaitable[object]:
        return delete_evaluation_run(pipeline.unit_of_work, run_id)

    # 글을 비우는 쪽이 실행 행을 먼저 잠그므로, 어느 쪽이 먼저여도 뒤의 쪽은 실행 행에서
    # 기다린다. 줄만 잠그면 두 쪽이 여러 실행의 줄을 서로 다른 차례로 잡을 수 있다.
    if first == "글_비움":
        await _overlap(_gate_erase(monkeypatch), erase, delete)
    else:
        await _overlap(_gate_run_lock(monkeypatch), delete, erase)

    assert await _run_ids(pipeline) == set()


async def test_두_실행의_글을_비우는_일과_날수_정리가_겹쳐도_멈추지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    await _finished_run(pipeline, set_id)
    second = await _finished_run(pipeline, set_id, at=_later(1))
    for key in (LEAVE_KEY, TRAVEL_KEY):
        await pipeline.delete(key)
    gate = _gate_erase(monkeypatch)
    cutoff = _later(EVALUATION_RETENTION + 2)

    async def expire() -> None:
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.evaluation_runs.delete_expired(cutoff, 50)

    await _overlap(gate, lambda: run_cleanup_at(pipeline, days_later=RETENTION_DAYS + 1), expire)

    # 가장 최근에 끝까지 돈 실행만 남고 그 글은 비워져 있다.
    assert await _run_ids(pipeline) == {second}
    assert all(_erased(hit) for hit in (await _hits(pipeline, second)).values())


def _gate_expire(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresEvaluationRunStore.delete_expired

    async def delete_expired(
        store: PostgresEvaluationRunStore, finished_before: datetime, limit: int
    ) -> int:
        deleted = await original(store, finished_before, limit)
        await gate.wait()
        return deleted

    monkeypatch.setattr(PostgresEvaluationRunStore, "delete_expired", delete_expired)
    return gate


def _gate_set_delete(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    """세트 삭제가 실행 행을 잠근 채 멈춘다."""
    gate = _Gate()
    original = PostgresEvaluationRunStore.lock_for_deletion

    async def lock_for_deletion(
        store: PostgresEvaluationRunStore, owner: RunOwner
    ) -> list[EvaluationRun]:
        blocking = await original(store, owner)
        await gate.wait()
        return blocking

    monkeypatch.setattr(PostgresEvaluationRunStore, "lock_for_deletion", lock_for_deletion)
    return gate


@pytest.mark.parametrize("first", ["날수_정리", "세트_삭제"])
async def test_날수_정리와_세트의_삭제가_겹쳐도_멈추지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, first: str
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    await _finished_run(pipeline, set_id)
    await _finished_run(pipeline, set_id, at=_later(1))

    def expire() -> Awaitable[object]:
        return run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 2)

    def delete() -> Awaitable[object]:
        return delete_evaluation_set(pipeline.unit_of_work, set_id)

    if first == "날수_정리":
        await _overlap(_gate_expire(monkeypatch), expire, delete)
    else:
        await _overlap(_gate_set_delete(monkeypatch), delete, expire)

    assert await _run_ids(pipeline) == set()


async def test_날수가_지난_실행을_지우고_기준_실행과_짝의_최근_실행은_남긴다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    other_set = await make_set(pipeline, _BOTH)
    baseline = await _finished_run(pipeline, set_id)
    old = await _finished_run(pipeline, set_id, at=_later(1))
    latest = await _finished_run(pipeline, set_id, at=_later(2))
    await _finished_run(pipeline, other_set, at=_later(3))
    recent = await _finished_run(pipeline, other_set, at=_later(60))
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE eval_runs SET is_baseline = true WHERE id = :id"), {"id": baseline}
        )

    counts = await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 10)

    # `latest`는 첫 짝의 가장 최근 실행이고, 둘째 짝의 옛 실행은 `recent`가 더 최근이라 지운다.
    assert await _run_ids(pipeline) == {baseline, latest, recent}
    assert counts.evaluation_runs_deleted == 2
    assert old not in await _run_ids(pipeline)
    assert await _count(pipeline, "SELECT count(*) FROM eval_run_hits") == 6


async def test_취소됐거나_실패한_실행이_더_최근이어도_끝까지_돈_것이_남는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    completed = await _finished_run(pipeline, set_id)

    # 대기 중에 취소
    pipeline.clock[0] = _later(1)
    queued = await start(pipeline, set_id, at=_later(1))
    await cancel_evaluation(pipeline.unit_of_work, queued, cancelled_by=STARTER, now=_later(1))
    await run_queued(pipeline)
    # 도는 중에 취소
    pipeline.clock[0] = _later(2)
    running = await start(pipeline, set_id, rerank=Rerank.ON, at=_later(2))

    async def cancel() -> None:
        await cancel_evaluation(pipeline.unit_of_work, running, cancelled_by=STARTER, now=_later(2))

    await run_queued(pipeline, Reranking(FakeReranker(act=cancel)))
    # 작업자가 닫은 실패
    pipeline.clock[0] = _later(3)
    failed = await start(pipeline, set_id, rerank=Rerank.ON, at=_later(3))
    rejecting = FakeReranker(fail=PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "거절"))
    await run_queued(pipeline, Reranking(rejecting))
    statuses = [(await read_run(pipeline, run_id)).status for run_id in (queued, running, failed)]
    assert statuses == [RunStatus.CANCELLED, RunStatus.CANCELLED, RunStatus.FAILED]

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 10)

    assert await _run_ids(pipeline) == {completed}


async def test_복원이_닫은_실패의_실행도_날수가_지나면_지운다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    closed = await start(pipeline, set_id)
    dsn = pipeline.engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    async with await psycopg.AsyncConnection.connect(dsn) as connection:
        for statement in PostgresRestoreTouch().statements(new_id()):
            await connection.execute(statement.encode())
    assert (await read_run(pipeline, closed)).status is RunStatus.FAILED

    # 복원은 데이터베이스의 지금 시각으로 끝난 때를 적는다.
    await run_cleanup_at(pipeline, at=datetime.now(UTC) + timedelta(days=EVALUATION_RETENTION + 1))

    assert await _run_ids(pipeline) == set()


async def test_마지막으로_쓰인_지_날수가_지난_리랭크_점수의_기록을_지운다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    await _finished_run(pipeline, set_id, rerank=Rerank.ON)
    await _finished_run(
        pipeline,
        await make_set(pipeline, Query("출장 숙박비", (document_only(TRAVEL_KEY),))),
        at=_later(60),
        rerank=Rerank.ON,
    )

    counts = await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 1)

    assert counts.rerank_scores_deleted == 2
    assert await _count(pipeline, "SELECT count(*) FROM eval_rerank_scores") == 2


async def test_다시_쓴_리랭크_점수의_기록은_쓰인_때가_새로_적혀_남는다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, _BOTH)
    await _finished_run(pipeline, set_id, rerank=Rerank.ON)
    await _finished_run(pipeline, set_id, at=_later(60), rerank=Rerank.ON)

    counts = await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 1)

    assert counts.rerank_scores_deleted == 0


def _schedules(pipeline: Pipeline) -> EvaluationSchedules:
    return EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR)


async def _daily(pipeline: Pipeline, set_id: UUID) -> EvaluationSchedule:
    return await _schedules(pipeline).create(
        set_id,
        pipeline.knowledge_base.id,
        schedule="0 4 * * *",
        rerank=Rerank.OFF,
        drop_threshold=Decimal("0.02"),
        now=NOW,
    )


async def _round(pipeline: Pipeline, at: datetime) -> UUID:
    """`at`에 때가 된 일정 하나의 회차를 넣고 그 실행의 UUID를 낸다."""
    rounds = check_evaluation_schedules(
        pipeline.unit_of_work, SEOUL_CALCULATOR, reranker_installed=False, now=at
    )
    [handled] = [item async for item in rounds]
    return handled.run_id


async def _completed(
    pipeline: Pipeline, set_id: UUID, day: int, *, schedule: EvaluationSchedule | None = None
) -> UUID:
    """`NOW`에서 `day`일 뒤에 끝난 실행. `schedule`을 주면 그 일정으로 돈 것이다."""
    return await seed_run(
        pipeline,
        set_id,
        (Seeded("가", 1),),
        at=_later(day),
        schedule_id=None if schedule is None else schedule.id,
    )


async def test_켜진_일정의_짝에서는_표시가_근거로_삼는_실행_둘을_더_남긴다(
    pipeline: Pipeline,
) -> None:
    # 질의가 없는 세트라 회차는 실패한 실행을 남긴다.
    set_id = await make_set(pipeline)
    schedule = await _daily(pipeline, set_id)
    await _completed(pipeline, set_id, 0, schedule=schedule)
    last_completed = await _completed(pipeline, set_id, 1, schedule=schedule)
    failed = await _round(pipeline, _later(2))
    manual = await _completed(pipeline, set_id, 3)

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 10)

    assert await _run_ids(pipeline) == {last_completed, failed, manual}

    await _schedules(pipeline).update(schedule.id, enabled=Switch.OFF, now=pipeline.clock[0])
    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 11)

    assert await _run_ids(pipeline) == {manual}


async def test_켜진_일정의_가장_최근_회차가_끝까지_돌았으면_그것_하나가_두_근거다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    schedule = await _daily(pipeline, set_id)
    await _completed(pipeline, set_id, 0, schedule=schedule)
    last = await _completed(pipeline, set_id, 1, schedule=schedule)
    manual = await _completed(pipeline, set_id, 2)

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 10)

    assert await _run_ids(pipeline) == {last, manual}


async def test_시작하지_않음의_실행은_기록한_때부터_날수를_세어_지운다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    await _daily(pipeline, set_id)
    queued = await seed_run(pipeline, set_id, (Seeded("가", 1),), status=RunStatus.QUEUED)
    skipped = await _round(pipeline, _later(1))

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 0.5)
    assert await _run_ids(pipeline) == {queued, skipped}

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 1.5)

    assert await _run_ids(pipeline) == {queued}


async def test_확인에_걸려_실패한_회차의_실행도_일정이_꺼지면_날수가_지나_지워진다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    schedule = await _daily(pipeline, set_id)
    failed = await _round(pipeline, _later(1))

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 2)
    assert await _run_ids(pipeline) == {failed}

    await _schedules(pipeline).delete(schedule.id)
    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 3)

    assert await _run_ids(pipeline) == set()


@pytest.mark.parametrize("first", ["일정_삭제", "날수_정리"])
async def test_일정의_삭제와_날수_정리가_겹쳐도_서로_기다리다_멈추지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, first: str
) -> None:
    set_id = await make_set(pipeline)
    schedule = await _daily(pipeline, set_id)
    runs = [await _completed(pipeline, set_id, day, schedule=schedule) for day in (0, 1, 2)]

    def delete() -> Awaitable[object]:
        return _schedules(pipeline).delete(schedule.id)

    def cleanup() -> Awaitable[object]:
        return run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 10)

    if first == "일정_삭제":
        await _overlap(_gate_method(monkeypatch, "lock_by_schedule"), delete, cleanup)
    else:
        await _overlap(_gate_method(monkeypatch, "delete_expired"), cleanup, delete)

    # 일정이 지워진 뒤든 앞이든 남는 것은 짝의 가장 최근 끝난 실행이다.
    remaining = await _run_ids(pipeline)
    assert runs[-1] in remaining


def _gate_method(monkeypatch: pytest.MonkeyPatch, name: str) -> _Gate:
    """평가 실행 저장소의 `name`을 부른 뒤 `release`가 설 때까지 그 작업 단위를 열어 둔다."""
    gate = _Gate()
    original = getattr(PostgresEvaluationRunStore, name)

    async def held(store: PostgresEvaluationRunStore, *args: object) -> object:
        found = await original(store, *args)
        await gate.wait()
        return found

    monkeypatch.setattr(PostgresEvaluationRunStore, name, held)
    return gate


async def test_껐다_켠_일정은_켜기_전에_끝난_실행을_근거로_남기지_않는다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline)
    schedule = await _daily(pipeline, set_id)
    await _completed(pipeline, set_id, 1, schedule=schedule)
    manual = await _completed(pipeline, set_id, 2)
    await _schedules(pipeline).update(schedule.id, enabled=Switch.OFF, now=_later(3))
    await _schedules(pipeline).update(schedule.id, enabled=Switch.ON, now=_later(4))

    await run_cleanup_at(pipeline, days_later=EVALUATION_RETENTION + 10)

    assert await _run_ids(pipeline) == {manual}
