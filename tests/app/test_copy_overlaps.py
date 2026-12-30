"""사본을 채우고 반영하는 일이 다른 일과 겹칠 때를 본다(qdrant-search 11, 명세 "반영 대기 표시",
장면 "마지막 표시 둘", "서로를 기다리지 않음").

실제 테스트 PostgreSQL과 Qdrant 위에서 작업 단위 하나를 커밋 직전에 멈춰 놓고 다른 쪽을 돌린다.
"""

import asyncio
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import replace
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from tests.support.copy_world import CopyWorld
from tests.support.interleaving import PausingUnitOfWork
from tests.support.search_copy import Operation
from tests.support.search_copy_marks import all_marks, marks_on_retired

from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyDeps, CopyReport
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.fill_copies import start_fill
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import CopyLocks, LockMode

WAIT_SECONDS = 30.0
# 막혀야 하는 쪽이 끝나지 않았다고 보기 전에 기다리는 시간.
BLOCKED_SECONDS = 1.0
# 컬렉션을 이미 만든 사본에서 반영 한 번이 표시를 지우는 작업 단위의 차례다. 앞의 셋은 사본의
# 상태 읽기, 표시가 있는 문서 찾기, 표시와 조각 읽기다.
_DELETING_UNIT = 4


class _OnlyDocument:
    """한 문서만 잡아 주는 사본 잠금. 나머지 문서는 다른 작업자가 쥔 것처럼 거짓이다."""

    def __init__(self, inner: CopyLocks, document_id: UUID) -> None:
        self._inner = inner
        self._document_id = document_id

    def try_hold(self, document_id: UUID) -> AbstractAsyncContextManager[bool]:
        if document_id == self._document_id:
            return self._inner.try_hold(document_id)
        return nullcontext(enter_result=False)


async def _cycle(deps: CopyDeps) -> CopyReport:
    return await run_copy_cycle(deps, comparison=Comparison.NOT_DUE, stopping=lambda: False)


async def _filling(copy_world: CopyWorld, *names: str) -> list[UUID]:
    """컬렉션은 만들었고 채우기가 남긴 표시가 그대로인 사본."""
    documents = [await copy_world.index(name, f"{name}의 글이다.") for name in names]
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.UPSERT_CHUNKS)
    await _cycle(copy_world.deps)
    copy_world.faulty.recover()
    state = await copy_world.state()
    assert state is not None
    assert state.collection_created_at is not None
    assert len(await all_marks(copy_world.pipeline.engine)) == len(names)
    return documents


def _paused_at(
    copy_world: CopyWorld, unit: int, document_id: UUID
) -> tuple[CopyDeps, PausingUnitOfWork]:
    """`document_id`만 반영하고 `unit`번째 작업 단위를 커밋하기 직전에 멈추는 반영."""
    pausing = PausingUnitOfWork(copy_world.pipeline.unit_of_work, pause_on=unit)
    deps = copy_world.deps
    return (
        replace(deps, unit_of_work=pausing, locks=_OnlyDocument(deps.locks, document_id)),
        pausing,
    )


async def _still_running(task: asyncio.Task[object]) -> bool:
    done, _ = await asyncio.wait([task], timeout=BLOCKED_SECONDS)
    return not done


async def test_채우기가_남긴_마지막_표시_둘을_함께_지워도_다_채운_때가_적힌다(
    copy_world: CopyWorld,
) -> None:
    (first, second) = await _filling(copy_world, "규정.docx", "휴가.docx")
    paused, pausing = _paused_at(copy_world, _DELETING_UNIT, first)
    other = replace(copy_world.deps, locks=_OnlyDocument(copy_world.deps.locks, second))

    async with asyncio.timeout(WAIT_SECONDS):
        one = asyncio.create_task(_cycle(paused))
        await pausing.paused.wait()
        two = asyncio.create_task(_cycle(other))
        blocked = await _still_running(two)
        pausing.release.set()
        reports = await asyncio.gather(one, two)

    assert blocked
    assert [report.errors for report in reports] == [(), ()]
    state = await copy_world.state()
    assert state is not None
    assert state.filled_at is not None
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_표시를_지우는_사이에_채우기를_새로_시작해도_서로를_기다리지_않는다(
    copy_world: CopyWorld,
) -> None:
    (document,) = await _filling(copy_world, "규정.docx")
    before = await copy_world.state()
    assert before is not None
    paused, pausing = _paused_at(copy_world, _DELETING_UNIT, document)

    async with asyncio.timeout(WAIT_SECONDS):
        deleting = asyncio.create_task(_cycle(paused))
        await pausing.paused.wait()
        starting = asyncio.create_task(
            start_fill(copy_world.deps, copy_world.pipeline.version.id, replaces=before.copy_id)
        )
        blocked = await _still_running(starting)
        pausing.release.set()
        deleted, started = await asyncio.gather(deleting, starting)

    assert blocked
    assert deleted.errors == ()
    assert [fill.documents for fill in started.started] == [1]
    assert [mark.document_id for mark in await all_marks(copy_world.pipeline.engine)] == [document]


async def test_채우기를_새로_시작하는_사이에_표시를_지우려_하면_옛_사본의_표시는_두고_간다(
    copy_world: CopyWorld,
) -> None:
    (document,) = await _filling(copy_world, "규정.docx")
    before = await copy_world.state()
    assert before is not None
    pausing = PausingUnitOfWork(copy_world.pipeline.unit_of_work, pause_on=1)
    hold = copy_world.faulty.hold(Operation.DELETE_OTHER_CHUNKS)

    async with asyncio.timeout(WAIT_SECONDS):
        deleting = asyncio.create_task(_cycle(copy_world.deps))
        await hold.entered.wait()
        starting = asyncio.create_task(
            start_fill(
                replace(copy_world.deps, unit_of_work=pausing),
                copy_world.pipeline.version.id,
                replaces=before.copy_id,
            )
        )
        await pausing.paused.wait()
        hold.release.set()
        blocked = await _still_running(deleting)
        pausing.release.set()
        deleted, _ = await asyncio.gather(deleting, starting)

    assert blocked
    assert deleted.errors == ()
    assert deleted.reflected == ()
    assert [mark.document_id for mark in await all_marks(copy_world.pipeline.engine)] == [document]


async def test_표시를_잡은_작업_단위가_있으면_남은_표시에_까닭을_적는_일은_건너뛰고_간다(
    copy_world: CopyWorld,
) -> None:
    """원천의 그룹을 옮기는 작업은 문서 여럿의 표시를 한 작업 단위에서 잡는다."""
    (moving, other) = [await copy_world.index(name) for name in ("규정.docx", "휴가.docx")]
    pipeline = copy_world.pipeline
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async def move() -> None:
        async with pausing.begin() as transaction:
            await transaction.catalog.lock_knowledge_bases(
                [pipeline.knowledge_base.id], LockMode.SHARE
            )
            document = await transaction.documents.get(moving)
            assert document is not None
            await transaction.index.update_chunk_copies(document)

    async with asyncio.timeout(WAIT_SECONDS):
        moving_task = asyncio.create_task(move())
        await pausing.paused.wait()
        async with pipeline.unit_of_work.begin() as transaction:
            await transaction.index.record_failure_on_all_marks(
                CopyFailureReason.UNREACHABLE, pipeline.clock[0]
            )
        pausing.release.set()
        await moving_task

    codes = {mark.document_id: mark.failure_code for mark in await all_marks(pipeline.engine)}
    assert codes == {moving: None, other: CopyFailureReason.UNREACHABLE.value}


async def test_채우기를_시작하는_사이에_버전이_물러나도_물러난_버전에_표시가_남지_않는다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    group = await pipeline.add_group("인사")
    knowledge_base, version = await pipeline.add_knowledge_base("인사", group)
    await copy_world.index("규정.docx", group=group.id)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async with asyncio.timeout(WAIT_SECONDS):
        starting = asyncio.create_task(
            start_fill(replace(copy_world.deps, unit_of_work=pausing), version.id, replaces=None)
        )
        await pausing.paused.wait()
        deleting = asyncio.create_task(
            delete_knowledge_base(
                pipeline.unit_of_work,
                knowledge_base.id,
                request_id=new_id(),
                now=pipeline.clock[0],
            )
        )
        blocked = await _still_running(deleting)
        pausing.release.set()
        await asyncio.gather(starting, deleting)

    assert blocked
    assert await marks_on_retired(pipeline.engine) == set()


async def test_버전이_물러나는_중에_채우기를_시작하면_기다렸다가_시작하지_않는다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    group = await pipeline.add_group("인사")
    knowledge_base, version = await pipeline.add_knowledge_base("인사", group)
    await copy_world.index("규정.docx", group=group.id)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)

    async with asyncio.timeout(WAIT_SECONDS):
        deleting = asyncio.create_task(
            delete_knowledge_base(
                pausing, knowledge_base.id, request_id=new_id(), now=pipeline.clock[0]
            )
        )
        await pausing.paused.wait()
        starting = asyncio.create_task(start_fill(copy_world.deps, version.id, replaces=None))
        blocked = await _still_running(starting)
        pausing.release.set()
        report, _ = await asyncio.gather(starting, deleting)

    assert blocked
    assert report.started == ()
    assert await marks_on_retired(pipeline.engine) == set()


async def test_표시를_지우는_사이에_버전이_물러나도_서로를_기다리지_않는다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    group = await pipeline.add_group("인사")
    knowledge_base, version = await pipeline.add_knowledge_base("인사", group)
    document = await copy_world.index("규정.docx", group=group.id)
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.UPSERT_CHUNKS)
    await _cycle(copy_world.deps)
    copy_world.faulty.recover()
    # 조각이 없는 기본 지식베이스에는 표시가 없어, 반영은 이 문서의 표시 하나만 지운다.
    paused, pausing = _paused_at(copy_world, _DELETING_UNIT, document)

    async with asyncio.timeout(WAIT_SECONDS):
        deleting_mark = asyncio.create_task(_cycle(paused))
        await pausing.paused.wait()
        retiring = asyncio.create_task(
            delete_knowledge_base(
                pipeline.unit_of_work,
                knowledge_base.id,
                request_id=new_id(),
                now=pipeline.clock[0],
            )
        )
        blocked = await _still_running(retiring)
        pausing.release.set()
        report, _ = await asyncio.gather(deleting_mark, retiring)

    assert blocked
    assert report.errors == ()
    assert await marks_on_retired(pipeline.engine) == set()
    assert version.id in {done for _, done in report.reflected}


async def test_버전이_물러나는_작업_단위는_사본의_상태_줄을_잠근다(copy_world: CopyWorld) -> None:
    await copy_world.drain()
    version = copy_world.pipeline.version.id
    pausing = PausingUnitOfWork(copy_world.pipeline.unit_of_work, pause_on=1)

    async def retire() -> None:
        async with pausing.begin() as transaction:
            await transaction.catalog.retire_index_version(version)

    async with asyncio.timeout(WAIT_SECONDS):
        retiring = asyncio.create_task(retire())
        await pausing.paused.wait()
        with pytest.raises(DBAPIError, match="could not obtain lock"):
            async with copy_world.pipeline.engine.begin() as connection:
                await connection.execute(
                    sa.text(
                        "SELECT 1 FROM search_copies WHERE index_version_id = :version"
                        " FOR NO KEY UPDATE NOWAIT"
                    ),
                    {"version": version},
                )
        pausing.release.set()
        await retiring
