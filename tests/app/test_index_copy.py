"""색인 작업이 새 조각을 사본에 먼저 넣고, 조각 표를 바꾼 뒤 옛 조각을 지우는 것을 본다
(qdrant-search 13, 명세 "색인 작업이 사본에 반영하는 차례", 장면 "넣고 찾기", "도중에 죽음",
"넣는 사이에 바뀜", "새 조각이 없는 버전", "닿지 않음", "나눠 보내다 거절당함").

실제 테스트 PostgreSQL과 Qdrant 위에서 작업을 돌린다. 반영 반복은 시험이 `drain`으로 부를 때만
돈다.
"""

import json
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import pytest
from tests.support.copy_world import CopiedValues, CopyWorld
from tests.support.docx_files import docx_bytes, docx_outline
from tests.support.interleaving import rejecting_embedder_for
from tests.support.pipeline import LEASE_SECONDS
from tests.support.search_copy import Operation
from tests.support.search_copy_marks import all_marks

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.app import index_copy
from rag_engine.app.fill_copies import start_fill
from rag_engine.app.index_document import index_document
from rag_engine.domain.entities import IndexVersionStatus
from rag_engine.domain.errors import CopyFailureReason, ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import CopyLocks, LockMode
from rag_engine.worker import copy_loop
from rag_engine.worker.processing import process_job, run_once

NAME = "규정.docx"
OLD_TEXT = "연차휴가는 입사 일 년 뒤부터 발생한다."
NEW_TEXT = "출장비는 영수증을 낸 뒤에 지급한다."


async def _add(world: CopyWorld, text: str = OLD_TEXT) -> UUID:
    """문서를 넣고 색인까지 마친다. 색인 작업이 사본을 함께 고친다."""
    result = await world.pipeline.ingest(docx_bytes(NAME, text), NAME)
    await world.work()
    return result.document_id


async def _indexed(world: CopyWorld, text: str = OLD_TEXT) -> UUID:
    """사본을 만든 뒤 문서 하나를 넣고 색인한다."""
    await world.drain()
    return await _add(world, text)


async def _replace_content(world: CopyWorld, text: str = NEW_TEXT) -> None:
    await world.pipeline.ingest(docx_bytes(NAME, text), NAME)


async def _mark_codes(world: CopyWorld) -> dict[tuple[UUID, UUID], str | None]:
    return {
        (mark.document_id, mark.index_version_id): mark.failure_code
        for mark in await all_marks(world.pipeline.engine)
    }


async def _assert_copy_matches(world: CopyWorld) -> None:
    assert await world.stored() == await world.expected()


async def _job_rows(world: CopyWorld, document_id: UUID) -> list[tuple[str, int]]:
    return [(row.status, row.attempts) for row in await world.pipeline.job_rows(document_id)]


async def test_작업이_끝나면_반영_반복을_돌리지_않아도_사본에_있고_표시가_없다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()

    await _add(copy_world)

    assert await copy_world.stored()
    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_내용을_고친_작업이_끝나면_사본에는_새_조각만_있다(copy_world: CopyWorld) -> None:
    await _indexed(copy_world)
    old = set(await copy_world.stored())

    await _replace_content(copy_world)
    await copy_world.work()

    assert not old & set(await copy_world.stored())
    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_새_조각을_먼저_넣고_옛_조각은_조각_표를_바꾼_뒤에_지운다(
    copy_world: CopyWorld,
) -> None:
    await _indexed(copy_world)
    old = await copy_world.stored()
    seen: dict[str, tuple[CopiedValues, CopiedValues]] = {}

    def look(label: str) -> Callable[[], Awaitable[None]]:
        async def inner() -> None:
            seen[label] = (await copy_world.stored(), await copy_world.expected())

        return inner

    copy_world.faulty.before(Operation.UPSERT_CHUNKS, look("before_upsert"))
    copy_world.faulty.after(Operation.UPSERT_CHUNKS, look("after_upsert"))
    copy_world.faulty.before(Operation.DELETE_OTHER_CHUNKS, look("before_delete"))
    await _replace_content(copy_world)

    await copy_world.work()

    new = await copy_world.expected()
    assert seen["before_upsert"] == (old, old)
    # 새 조각을 넣은 때에도 조각 표는 옛 것이라 사본에는 옛 조각과 새 조각이 함께 있다.
    assert seen["after_upsert"] == (old | new, old)
    # 옛 조각을 지우기 직전에는 조각 표가 이미 새 것이다.
    assert seen["before_delete"] == (old | new, new)


async def test_이미_맞아_건너뛴_버전은_사본에_묻지_않는다(copy_world: CopyWorld) -> None:
    document = await _indexed(copy_world)
    stored = await copy_world.stored()
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document, new_id(), copy_world.pipeline.clock[0])
    copy_world.faulty.attempts.clear()

    await copy_world.work()

    assert copy_world.faulty.attempts == []
    assert await copy_world.stored() == stored
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_임베딩이_거절돼_조각이_남은_버전에는_새_조각을_넣지도_지우지도_않는다(
    copy_world: CopyWorld,
) -> None:
    document = await _indexed(copy_world)
    stored = await copy_world.stored()
    # 파서의 버전이 바뀐 것처럼 저장해 둔 파싱 결과를 버리게 해 이미 맞는 버전이 아니게 한다.
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        content = await transaction.documents.get_content(document)
        assert content is not None
        await transaction.documents.save_content(
            replace(content, parser_library_version="older-library")
        )
        await transaction.jobs.enqueue(document, new_id(), copy_world.pipeline.clock[0])
    copy_world.faulty.attempts.clear()
    deps = copy_world.pipeline.deps(
        embedder_for=rejecting_embedder_for(
            copy_world.pipeline.pool,
            {copy_world.pipeline.version.id},
            ErrorCode.EMBEDDING_REJECTED,
        )
    )

    await run_once(deps, worker_id="worker-copy", lease_seconds=LEASE_SECONDS)

    assert copy_world.faulty.attempts == []
    assert await copy_world.stored() == stored
    await _assert_copy_matches(copy_world)


async def test_조각이_남은_버전에_앞서_남은_표시가_있어도_사본의_조각을_지우지_않는다(
    copy_world: CopyWorld,
) -> None:
    document = await _indexed(copy_world)
    stored = await copy_world.stored()
    # 갱신일만 바뀐 수집은 작업 없이 조각 표를 바꾸고 표시를 남긴다.
    await copy_world.pipeline.ingest(
        docx_bytes(NAME, OLD_TEXT),
        NAME,
        updated_at=copy_world.pipeline.clock[0] + timedelta(days=1),
    )
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        content = await transaction.documents.get_content(document)
        assert content is not None
        await transaction.documents.save_content(
            replace(content, parser_library_version="older-library")
        )
        await transaction.jobs.enqueue(document, new_id(), copy_world.pipeline.clock[0])
    copy_world.faulty.attempts.clear()
    deps = copy_world.pipeline.deps(
        embedder_for=rejecting_embedder_for(
            copy_world.pipeline.pool,
            {copy_world.pipeline.version.id},
            ErrorCode.EMBEDDING_REJECTED,
        )
    )

    await run_once(deps, worker_id="worker-copy", lease_seconds=LEASE_SECONDS)

    assert copy_world.faulty.attempts == []
    assert await copy_world.stored() == stored
    await copy_world.drain()
    await _assert_copy_matches(copy_world)


async def test_새_조각을_넣은_뒤_대상에서_빠진_버전은_반영_반복이_조각_표에_맞춘다(
    copy_world: CopyWorld,
) -> None:
    await _indexed(copy_world)
    old = await copy_world.stored()

    async def leave_group() -> None:
        async with copy_world.pipeline.unit_of_work.begin() as transaction:
            await transaction.catalog.lock_knowledge_bases(
                [copy_world.pipeline.knowledge_base.id], LockMode.UPDATE
            )
            await transaction.catalog.remove_group_from_knowledge_base(
                copy_world.pipeline.knowledge_base.id, copy_world.pipeline.group.id
            )

    copy_world.faulty.after(Operation.UPSERT_CHUNKS, leave_group)
    await _replace_content(copy_world)
    copy_world.faulty.attempts.clear()

    await copy_world.work()

    # ⑥을 하지 않는다. 옛 조각은 조각 표에 남아 있어 지우면 안 된다.
    assert Operation.DELETE_OTHER_CHUNKS not in copy_world.faulty.attempts
    assert old.keys() <= (await copy_world.stored()).keys()

    await copy_world.drain()

    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


@pytest.mark.parametrize("change", ["group", "updated_at", "content"])
async def test_새_조각을_넣는_사이에_바뀌면_반영_반복까지_돈_뒤_조각_표와_같다(
    copy_world: CopyWorld, change: str
) -> None:
    await _indexed(copy_world)
    other = await copy_world.pipeline.add_group("다른 그룹")
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(
            copy_world.pipeline.knowledge_base.id, other.id
        )
    pipeline = copy_world.pipeline

    async def interrupt() -> None:
        if change == "group":
            await pipeline.ingest(docx_bytes(NAME, NEW_TEXT), NAME, group=other.id)
        elif change == "updated_at":
            await pipeline.ingest(
                docx_bytes(NAME, NEW_TEXT), NAME, updated_at=pipeline.clock[0] + timedelta(days=1)
            )
        else:
            await pipeline.ingest(docx_bytes(NAME, "세 번째 글이다."), NAME)

    copy_world.faulty.after(Operation.UPSERT_CHUNKS, interrupt)
    await _replace_content(copy_world)

    await copy_world.work()
    await copy_world.drain()

    assert await copy_world.stored()
    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


class _Died(BaseException):
    """작업자가 죽은 것처럼 어느 처리도 거치지 않고 올라가는 예외다."""


class _DiesBeforeLock:
    """사본 잠금을 잡기 직전에 죽는다."""

    def __init__(self, inner: CopyLocks) -> None:
        self._inner = inner

    def try_hold(self, document_id: UUID) -> AbstractAsyncContextManager[bool]:
        return self._inner.try_hold(document_id)

    @asynccontextmanager
    async def hold(self, document_id: UUID) -> AsyncGenerator[None]:
        raise _Died
        yield


class _DiesAfterLock(_DiesBeforeLock):
    """사본 잠금을 잡은 직후에 죽는다."""

    @asynccontextmanager
    async def hold(self, document_id: UUID) -> AsyncGenerator[None]:
        async with self._inner.hold(document_id):
            raise _Died
            yield


async def _die() -> None:
    raise _Died


# 일곱 단계 사이의 여섯 곳. 값은 그 자리에서 작업을 끊는 법이다.
_DEATHS = (
    "after_embedding",
    "after_lock",
    "after_marks",
    "after_insert",
    "after_table",
    "after_delete",
)


@pytest.mark.parametrize("where", _DEATHS)
async def test_일곱_단계_사이에서_작업이_끊겨도_반영_반복을_돌리면_조각_표와_같다(
    copy_world: CopyWorld, where: str
) -> None:
    await _indexed(copy_world)
    await _replace_content(copy_world)
    deps = copy_world.pipeline.deps()
    dying_locks = {"after_embedding": _DiesBeforeLock, "after_lock": _DiesAfterLock}
    if where in dying_locks:
        deps = replace(deps, copy_locks=dying_locks[where](deps.copy_locks))
    hooks = {
        "after_marks": (copy_world.faulty.before, Operation.UPSERT_CHUNKS),
        "after_insert": (copy_world.faulty.after, Operation.UPSERT_CHUNKS),
        "after_table": (copy_world.faulty.before, Operation.DELETE_OTHER_CHUNKS),
        "after_delete": (copy_world.faulty.after, Operation.DELETE_OTHER_CHUNKS),
    }
    if where in hooks:
        register, operation = hooks[where]
        register(operation, _die)
    job = await copy_world.pipeline.claim()

    with pytest.raises(_Died):
        await index_document(deps, job)
    await copy_world.drain()

    assert await copy_world.stored()
    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_Qdrant에_닿지_못해도_작업은_성공하고_조각_표를_바꾸며_까닭을_표시에_적는다(
    copy_world: CopyWorld,
) -> None:
    document = await _indexed(copy_world)
    old = await copy_world.stored()
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    await _replace_content(copy_world)

    await copy_world.work()

    assert (await _job_rows(copy_world, document))[-1] == ("succeeded", 1)
    assert await copy_world.expected() != old
    assert await _mark_codes(copy_world) == {
        (document, copy_world.pipeline.version.id): "unreachable"
    }

    copy_world.faulty.recover()
    await copy_world.drain()

    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_사본이_아직_없으면_조각_표만_바꾸고_까닭을_비워_둔다(
    copy_world: CopyWorld,
) -> None:
    document = await _add(copy_world)

    assert copy_world.faulty.attempts == []
    assert await _mark_codes(copy_world) == {(document, copy_world.pipeline.version.id): None}
    assert (await _job_rows(copy_world, document))[-1] == ("succeeded", 1)


async def test_컬렉션을_만들기_전의_사본에는_넣지_않는다(copy_world: CopyWorld) -> None:
    """채우기를 막 시작해 컬렉션이 아직 없다. 여기에 넣으면 404를 받아 사본을 잃은 것으로 본다."""
    await copy_world.drain()
    before = await copy_world.state()
    assert before is not None
    version = copy_world.pipeline.version.id
    await start_fill(copy_world.deps, version, replaces=before.copy_id)
    started = await copy_world.state()
    assert started is not None
    copy_world.faulty.attempts.clear()

    document = await _add(copy_world)

    assert copy_world.faulty.attempts == []
    after = await copy_world.state()
    assert after is not None
    assert after.copy_id == started.copy_id
    assert await _mark_codes(copy_world) == {(document, version): None}


@pytest.mark.parametrize("operation", [Operation.UPSERT_CHUNKS, Operation.DELETE_OTHER_CHUNKS])
async def test_넣기나_지우기가_404면_사본을_새로_채우고_작업은_성공한다(
    copy_world: CopyWorld, operation: Operation
) -> None:
    document = await _indexed(copy_world)
    state = await copy_world.state()
    assert state is not None
    copy_world.faulty.fail(CopyFailureReason.MISSING, operation)
    await _replace_content(copy_world)

    await copy_world.work()

    after = await copy_world.state()
    assert after is not None
    assert after.copy_id != state.copy_id
    assert (await _job_rows(copy_world, document))[-1] == ("succeeded", 1)
    copy_world.faulty.recover()
    await copy_world.drain()
    await _assert_copy_matches(copy_world)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_넣다가_값이_잘못됐다고_거절당하면_새_조각만_지우고_옛_조각은_둔다(
    copy_world: CopyWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = await _indexed(copy_world)
    old = await copy_world.stored()
    # 요청 하나에 조각 하나만 실어, 조각 둘짜리 문서의 둘째 요청만 거절당하게 한다.
    monkeypatch.setattr(index_copy, "CHUNKS_PER_REQUEST", 1)
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID, after=1)
    await copy_world.pipeline.ingest(_two_sections(), NAME)
    seen: list[CopiedValues] = []

    async def look() -> None:
        seen.append(await copy_world.stored())

    copy_world.faulty.after(Operation.DELETE_OTHER_CHUNKS, look)

    await copy_world.work()

    assert len(await copy_world.expected()) == 2
    # 지운 직후에는 옛 조각만 있다. 첫 요청으로 들어간 새 조각도 지워졌다.
    assert seen == [old]
    assert await _mark_codes(copy_world) == {(document, copy_world.pipeline.version.id): "invalid"}


async def test_한_버전의_사본이_받지_못해도_나머지_버전은_끝까지_반영한다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    _, second = await copy_world.pipeline.add_knowledge_base("둘째", copy_world.pipeline.group)
    await copy_world.drain()
    refused = await copy_world.state()
    assert refused is not None
    copy_world.faulty.fail_copy(refused.copy_id, CopyFailureReason.REJECTED)

    document = await _add(copy_world)

    assert await copy_world.stored(second) == await copy_world.expected(second)
    assert await _mark_codes(copy_world) == {(document, copy_world.pipeline.version.id): "rejected"}


async def test_글이_없어진_문서는_사본에서_조각을_지우고_표시를_남기지_않는다(
    copy_world: CopyWorld,
) -> None:
    await _indexed(copy_world)

    await copy_world.pipeline.ingest(docx_outline("   "), NAME)
    await copy_world.work()

    assert await copy_world.expected() == {}
    assert await copy_world.stored() == {}
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_만드는_중인_버전에_넣은_새_조각도_사본에_있다(copy_world: CopyWorld) -> None:
    await copy_world.drain()
    building = await copy_world.pipeline.add_building_version()
    await copy_world.pipeline.keep_pending(building)
    await copy_world.drain()

    await _add(copy_world)

    assert building.status is IndexVersionStatus.BUILDING
    assert await copy_world.stored(building)
    assert await copy_world.stored(building) == await copy_world.expected(building)
    assert await all_marks(copy_world.pipeline.engine) == []


async def test_옛_조각을_지우다_난_예기치_않은_예외는_작업을_다시_돌게_하지_않는다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    document = await _indexed(copy_world)

    async def explode() -> None:
        raise RuntimeError("시험용 예외")

    copy_world.faulty.before(Operation.DELETE_OTHER_CHUNKS, explode)
    await _replace_content(copy_world)
    job = await copy_world.pipeline.claim()

    with caplog.at_level(logging.INFO, logger=copy_loop.__name__):
        await process_job(copy_world.pipeline.deps(), job, lease_seconds=LEASE_SECONDS)

    events = [record.getMessage() for record in caplog.records if record.name == copy_loop.__name__]
    assert events == ["job_copy_failed"]
    assert (await _job_rows(copy_world, document))[-1] == ("succeeded", 1)
    assert await _mark_codes(copy_world) == {(document, copy_world.pipeline.version.id): None}


async def test_404로_새로_채우기를_시작한_작업은_그것을_로그에_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    await _indexed(copy_world)
    copy_world.faulty.fail(CopyFailureReason.MISSING, Operation.UPSERT_CHUNKS)
    await _replace_content(copy_world)
    job = await copy_world.pipeline.claim()

    with caplog.at_level(logging.INFO, logger=copy_loop.__name__):
        await process_job(copy_world.pipeline.deps(), job, lease_seconds=LEASE_SECONDS)

    formatter = JsonLinesFormatter()
    lines = [
        json.loads(formatter.format(record))
        for record in caplog.records
        if record.name == copy_loop.__name__
    ]
    assert [line["event"] for line in lines] == ["copy_fill_started", "copy_failed"]
    assert lines[1]["reason"] == "missing"
    assert NEW_TEXT not in caplog.text


def _two_sections() -> bytes:
    """제목이 둘이라 조각이 둘이 되는 DOCX."""
    return docx_outline((1, "출장"), NEW_TEXT, (1, "휴가"), OLD_TEXT)
