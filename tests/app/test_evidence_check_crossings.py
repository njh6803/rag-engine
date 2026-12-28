"""기대 근거의 확인과 다른 요청이 겹칠 때(eval-screen 티켓 05, 명세 "기대 근거의 확인").

실제 테스트 PostgreSQL 위에서 돈다. 확인 결과를 적는 작업 단위를 원하는 자리에서 멈춰 세우고
(`tests/support/interleaving.py`) 그 사이에 다른 요청을 돌린다. 서로 기다리다 멈추면 끝나지 않으므로
기다리는 자리마다 기한을 둔다.
"""

import asyncio
from collections.abc import Coroutine
from typing import Final
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.evidence_world import (
    BODY,
    edit_evidence,
    paragraphs,
    passage,
    problems,
    put_document,
    put_set,
    recorded_checks,
)
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import Pipeline

from rag_engine.app.evaluation_sets import delete_evaluation_set
from rag_engine.domain.errors import ErrorCode, EvidenceRefusedError
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.domain.identifiers import new_id

WAIT_SECONDS: Final = 30.0
# 처음 읽는 요청의 작업 단위는 차례로 질의 읽기, 문서 읽기, 본문 읽기, 결과 적기다. 본문 읽기에서
# 멈추면 결과를 계산하기 전이고 세트를 잡지 않은 채다. 결과 적기에서 멈추면 세트 행을 함께 읽는
# 잠금으로 잡고 기대 근거 행을 고친 채다.
READING_TEXTS: Final = 3
RECORDING: Final = 4
# 고치는 도우미의 작업 단위는 차례로 질의 찾기, 고치기 전의 질의 읽기, 문서 읽기다.
EDIT_READING_DOCUMENTS: Final = 3
MISSING: Final = "문서에 없는 글귀"


async def _in_time[T](work: Coroutine[object, object, T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await work


async def _wait_until_blocked(pipeline: Pipeline) -> str:
    """행 잠금을 기다리는 연결이 하나 생길 때까지 기다리고, 그 연결이 돌리던 문장을 낸다."""
    async with asyncio.timeout(WAIT_SECONDS):
        while True:
            async with pipeline.engine.connect() as connection:
                waiting = await connection.scalar(
                    sa.text(
                        "SELECT query FROM pg_stat_activity"
                        " WHERE wait_event_type = 'Lock' AND datname = current_database()"
                    )
                )
            if waiting:
                return waiting
            await asyncio.sleep(0.02)


async def _set_is_locked(pipeline: Pipeline, set_id: UUID) -> bool:
    async with pipeline.engine.connect() as connection:
        free = await connection.scalar(
            sa.text("SELECT id FROM eval_sets WHERE id = :id FOR UPDATE SKIP LOCKED"),
            {"id": set_id},
        )
    return free is None


async def test_계산하기_전에_질의를_고치면_옛_글귀의_결과를_적지_않는다(
    pipeline: Pipeline,
) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage(MISSING)])
    pausing = PausingUnitOfWork(pipeline.unit_of_work, READING_TEXTS)
    reading = asyncio.create_task(problems(pipeline, set_id, pausing))
    await _in_time(pausing.paused.wait())
    assert not await _set_is_locked(pipeline, set_id)

    await _in_time(edit_evidence(pipeline.unit_of_work, set_id, passage()))
    pausing.release.set()

    # 먼저 읽기 시작한 요청은 고치기 전의 질의를 낸다.
    assert await _in_time(_result(reading)) == [[EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT]]
    assert await recorded_checks(pipeline) == [None]
    assert await problems(pipeline, set_id) == [[None]]


async def test_결과를_적는_사이에_질의를_고치면_고치는_요청이_기다리고_옛_결과가_남지_않는다(
    pipeline: Pipeline,
) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage(MISSING)])
    pausing = PausingUnitOfWork(pipeline.unit_of_work, RECORDING)
    reading = asyncio.create_task(problems(pipeline, set_id, pausing))
    await _in_time(pausing.paused.wait())
    assert await _set_is_locked(pipeline, set_id)

    editing = asyncio.create_task(edit_evidence(pipeline.unit_of_work, set_id, passage()))
    await _wait_until_blocked(pipeline)
    assert not editing.done()
    pausing.release.set()

    assert await _in_time(_result(reading)) == [[EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT]]
    await _in_time(_result(editing))
    assert await recorded_checks(pipeline) == [None]
    assert await problems(pipeline, set_id) == [[None]]


async def test_고치는_사이에_남이_바로잡은_낡은_글귀는_되살아나지_않는다(
    pipeline: Pipeline,
) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage(MISSING)])
    pausing = PausingUnitOfWork(pipeline.unit_of_work, EDIT_READING_DOCUMENTS)
    # 낡은 글귀를 손대지 않고 저장하는 요청이 확인하는 사이에 다른 요청이 그 글귀를 고친다.
    keeping = asyncio.create_task(edit_evidence(pausing, set_id, passage(MISSING)))
    await _in_time(pausing.paused.wait())
    await _in_time(edit_evidence(pipeline.unit_of_work, set_id, passage()))
    pausing.release.set()

    with pytest.raises(EvidenceRefusedError) as refused:
        await _in_time(_result(keeping))

    assert refused.value.code is ErrorCode.PASSAGE_NOT_IN_DOCUMENT
    assert await problems(pipeline, set_id) == [[None]]


async def test_두_요청이_같은_세트를_함께_읽어도_둘_다_끝난다(pipeline: Pipeline) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage(), passage(MISSING)], [passage("휴가는 15일")])
    pausing = PausingUnitOfWork(pipeline.unit_of_work, RECORDING)
    first = asyncio.create_task(problems(pipeline, set_id, pausing))
    await _in_time(pausing.paused.wait())

    # 뒤 요청은 세트 행을 함께 잡고, 앞 요청이 고친 기대 근거 행에서만 기다린다.
    second = asyncio.create_task(problems(pipeline, set_id))
    waiting = await _wait_until_blocked(pipeline)
    pausing.release.set()

    expected = [[None, EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT], [None]]
    assert await _in_time(_result(first)) == expected
    assert await _in_time(_result(second)) == expected
    assert "FROM eval_evidence" in waiting
    assert await recorded_checks(pipeline) == [True, False, True]


async def test_기대_근거_행을_ID_순으로_잡는다(pipeline: Pipeline) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage(), passage(MISSING), passage("휴가는 15일")])
    ids = await _give_ids_against_storage_order(pipeline)

    async with pipeline.engine.connect() as holder:
        await holder.execute(
            sa.text("SELECT id FROM eval_evidence WHERE id = :id FOR UPDATE"), {"id": ids[1]}
        )
        reading = asyncio.create_task(problems(pipeline, set_id))
        await _wait_until_blocked(pipeline)
        async with pipeline.engine.connect() as observer:
            rows = await observer.execute(
                sa.text("SELECT id FROM eval_evidence FOR UPDATE SKIP LOCKED")
            )
            free = [row[0] for row in rows]
        await holder.rollback()

    await _in_time(_result(reading))
    # 가운데 행에서 기다리는 동안 작은 ID의 행은 이미 잡았고 큰 ID의 행은 아직 잡지 않았다.
    assert free == [ids[2]]


async def test_읽는_사이에_세트가_삭제되어도_읽기는_끝난다(pipeline: Pipeline) -> None:
    await put_document(pipeline, blocks=paragraphs(BODY))
    set_id = await put_set(pipeline, [passage()])
    pausing = PausingUnitOfWork(pipeline.unit_of_work, READING_TEXTS)
    reading = asyncio.create_task(problems(pipeline, set_id, pausing))
    await _in_time(pausing.paused.wait())

    await _in_time(delete_evaluation_set(pipeline.unit_of_work, set_id))
    pausing.release.set()

    assert await _in_time(_result(reading)) == [[None]]
    assert await recorded_checks(pipeline) == []


async def _result[T](task: asyncio.Task[T]) -> T:
    return await task


async def _give_ids_against_storage_order(pipeline: Pipeline) -> list[UUID]:
    """기대 근거의 행이 표에 놓인 차례와 ID의 차례를 거꾸로 만들고, ID를 작은 것부터 낸다. 두 차례가
    같으면 ID 순으로 잡지 않아도 ID 순으로 보인다."""
    async with pipeline.engine.begin() as connection:
        rows = await connection.execute(sa.text("SELECT id FROM eval_evidence ORDER BY position"))
        old = [row[0] for row in rows]
        fresh = [new_id() for _ in old]
        for before, after in zip(old, reversed(fresh), strict=True):
            await connection.execute(
                sa.text("UPDATE eval_evidence SET id = :after WHERE id = :before"),
                {"after": after, "before": before},
            )
    return fresh
