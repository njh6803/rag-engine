"""그룹 삭제와 그 그룹으로 들어오는 수집이 겹칠 때 그룹 행의 잠금이 차례를 정하는지 본다(group-kb
명세 "그룹", "일이 겹칠 때", 티켓 05).

실제 테스트 PostgreSQL 위에서 작업 단위를 원하는 자리에서 멈춰 세운다. 삭제가 먼저 끝나면 뒤의
수집은 `group_not_found`를 받고, 수집이 먼저 끝나면 삭제가 `group_not_empty`를 받는다. 그룹을 읽은
뒤 쓰기 전에 삭제가 끝난 경우도 `group_not_found`다(외래 키 오류로 새지 않는다).
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from uuid import UUID

import pytest
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import MAX_UPLOAD_BYTES, Pipeline

from rag_engine.app.admin_groups import delete_group
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.domain.errors import ErrorCode, GroupNotEmptyError, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
WAIT_SECONDS = 0.5
RETENTION_DAYS = 30


class RunBeforeBegin:
    """`on`번째 `begin()`을 열기 직전에 `hook`을 끝까지 돌린다. 앞 단계와 뒤 단계 사이에 다른 요청이
    끼어드는 순간을 만든다."""

    def __init__(self, inner: UnitOfWork, on: int, hook: Callable[[], Awaitable[None]]) -> None:
        self._inner = inner
        self._on = on
        self._hook = hook
        self._begun = 0

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        self._begun += 1
        if self._begun == self._on:
            await self._hook()
        async with self._inner.begin() as transaction:
            yield transaction


def _request(group_id: UUID) -> IngestRequest:
    return IngestRequest(
        filename="규정.docx", data=휴가, key=None, group=group_id, metadata={}, updated_at=None
    )


async def _ingest(pipeline: Pipeline, unit_of_work: UnitOfWork, group_id: UUID) -> None:
    await ingest_document(
        unit_of_work,
        pipeline.blob_store,
        _request(group_id),
        request_id=new_id(),
        now=pipeline.clock[0],
        max_upload_bytes=MAX_UPLOAD_BYTES,
    )


async def test_삭제가_끝나기_전에_들어온_수집은_삭제가_끝난_뒤_group_not_found를_받는다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")
    deleting = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    delete_task = asyncio.create_task(
        delete_group(deleting, team.id, retention_days=RETENTION_DAYS)
    )
    await deleting.paused.wait()

    ingest_task = asyncio.create_task(_ingest(pipeline, pipeline.unit_of_work, team.id))
    await asyncio.sleep(WAIT_SECONDS)
    assert not ingest_task.done()
    deleting.release.set()
    await delete_task

    with pytest.raises(RequestError) as caught:
        await ingest_task
    assert caught.value.code is ErrorCode.GROUP_NOT_FOUND


async def test_수집이_끝나기_전에_들어온_삭제는_수집이_끝난_뒤_group_not_empty를_받는다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")
    ingesting = PausingUnitOfWork(pipeline.unit_of_work, pause_on=2)
    ingest_task = asyncio.create_task(_ingest(pipeline, ingesting, team.id))
    await ingesting.paused.wait()

    delete_task = asyncio.create_task(
        delete_group(pipeline.unit_of_work, team.id, retention_days=RETENTION_DAYS)
    )
    await asyncio.sleep(WAIT_SECONDS)
    assert not delete_task.done()
    ingesting.release.set()
    await ingest_task

    with pytest.raises(GroupNotEmptyError) as caught:
        await delete_task
    assert caught.value.document_count == 1


async def test_그룹을_읽은_뒤_쓰기_전에_삭제가_끝나도_수집은_group_not_found를_받는다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")

    async def delete_between_steps() -> None:
        await delete_group(pipeline.unit_of_work, team.id, retention_days=RETENTION_DAYS)

    between = RunBeforeBegin(pipeline.unit_of_work, on=2, hook=delete_between_steps)

    with pytest.raises(RequestError) as caught:
        await _ingest(pipeline, between, team.id)

    assert caught.value.code is ErrorCode.GROUP_NOT_FOUND
