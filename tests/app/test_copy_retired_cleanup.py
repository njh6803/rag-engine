"""물러난 버전의 컬렉션을 조각보다 먼저 지우는지 본다(qdrant-search 12, 명세 "버전 전환과 물러난
버전 정리", "Testing Decisions"의 장면 "물러난 버전 정리").

실제 테스트 PostgreSQL과 Qdrant 위에서 재색인으로 버전을 물리고 정리를 돌린다. 지우지 못하거나 답이
없는 때는 `FaultySearchCopy`가 만든다.
"""

import asyncio
import json
import logging
import time
from collections.abc import Coroutine
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld, copy_state
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS
from tests.support.reindex import (
    chunk_count,
    index_all_queued,
    set_chunk_tokens,
    start,
    version_of,
    versions_of,
)
from tests.support.search_copy import FaultySearchCopy, Operation

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.adapters.postgres.vector_index import version_index_name
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.reindex import ReindexStarted, start_reindex
from rag_engine.app.retire_cleanup import CleanedVersion, clean_retired_versions
from rag_engine.domain.entities import IndexVersion, IndexVersionStatus
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import SearchCopy
from rag_engine.worker.processing import run_once

PROCESSING_LOGGER = "rag_engine.worker.processing"


async def _copy_id(copy_world: CopyWorld, version: IndexVersion) -> UUID:
    state = await copy_state(copy_world.pipeline.engine, version.id)
    assert state is not None, "사본의 줄이 없다"
    return state.copy_id


async def _retire_current(
    copy_world: CopyWorld, chunk_tokens: int, *, cleaning: SearchCopy | None = None
) -> tuple[IndexVersion, UUID]:
    """지금의 현재 버전에 사본을 채우고, 재색인해 물린다. 물러난 버전과 그 사본의 UUID를 낸다."""
    pipeline = copy_world.pipeline
    await copy_world.drain()
    current = await version_of(pipeline, IndexVersionStatus.CURRENT)
    assert current is not None
    copy_id = await _copy_id(copy_world, current)
    await set_chunk_tokens(pipeline, chunk_tokens)
    await _reindex(copy_world, cleaning or copy_world.qdrant)
    await index_all_queued(pipeline)
    await copy_world.drain()
    retired = {version.id: version for version in await versions_of(pipeline)}[current.id]
    assert retired.status is IndexVersionStatus.RETIRED
    return retired, copy_id


async def _reindex(copy_world: CopyWorld, search_copy: SearchCopy) -> ReindexStarted:
    return await start_reindex(
        copy_world.pipeline.unit_of_work,
        PostgresIndexMaintenance(copy_world.pipeline.engine),
        search_copy,
        compute_index_elements,
        copy_world.pipeline.knowledge_base.id,
        request_id=new_id(),
        now=copy_world.pipeline.clock[0],
    )


async def _two_retired(copy_world: CopyWorld) -> list[tuple[IndexVersion, UUID]]:
    """사본이 남은 물러난 버전 둘. 첫째는 둘째 재색인이 시작할 때의 정리에서 컬렉션을 지우지 못해
    남는다."""
    await copy_world.index("규정.docx")
    first = await _retire_current(copy_world, 64)
    broken = FaultySearchCopy(copy_world.qdrant)
    broken.fail(CopyFailureReason.REJECTED, Operation.DELETE_COLLECTION)
    second = await _retire_current(copy_world, 96, cleaning=broken)
    return [first, second]


def _clean(
    copy_world: CopyWorld, search_copy: SearchCopy | None = None
) -> Coroutine[object, object, list[CleanedVersion]]:
    return clean_retired_versions(
        PostgresIndexMaintenance(copy_world.pipeline.engine), search_copy or copy_world.faulty
    )


async def test_컬렉션과_조각과_사본의_줄을_지운다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    retired, copy_id = await _retire_current(copy_world, 64)

    cleaned = await _clean(copy_world)

    assert cleaned == [CleanedVersion(retired.id, copy_world.pipeline.knowledge_base.id, 1)]
    assert copy_id not in await copy_world.qdrant.list_collections()
    assert await chunk_count(copy_world.pipeline, retired) == 0
    assert await copy_state(copy_world.pipeline.engine, retired.id) is None
    assert await _clean(copy_world) == []


async def test_컬렉션을_지우기_전에는_조각을_지우지_않는다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    retired, _ = await _retire_current(copy_world, 64)
    hold = copy_world.faulty.hold(Operation.DELETE_COLLECTION)
    cleaning = asyncio.create_task(_clean(copy_world))
    await hold.entered.wait()

    assert await chunk_count(copy_world.pipeline, retired) == 1

    hold.release.set()
    await cleaning
    assert await chunk_count(copy_world.pipeline, retired) == 0


async def test_컬렉션을_지우지_못하면_조각을_두고_다음번에_둘_다_지운다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    retired, copy_id = await _retire_current(copy_world, 64)
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.DELETE_COLLECTION)
    undeleted: list[tuple[UUID, CopyFailureReason]] = []

    cleaned = await clean_retired_versions(
        PostgresIndexMaintenance(copy_world.pipeline.engine),
        copy_world.faulty,
        on_undeleted=lambda version_id, reason: undeleted.append((version_id, reason)),
    )

    assert cleaned == []
    assert undeleted == [(retired.id, CopyFailureReason.UNREACHABLE)]
    assert await chunk_count(copy_world.pipeline, retired) == 1
    assert await copy_state(copy_world.pipeline.engine, retired.id) is not None
    assert copy_id in await copy_world.qdrant.list_collections()

    copy_world.faulty.recover()
    cleaned = await _clean(copy_world)

    assert [version.index_version_id for version in cleaned] == [retired.id]
    assert copy_id not in await copy_world.qdrant.list_collections()
    assert await chunk_count(copy_world.pipeline, retired) == 0


async def test_조각도_색인도_없이_사본의_줄만_남은_버전의_컬렉션도_지운다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    retired, copy_id = await _retire_current(copy_world, 64)
    async with copy_world.pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("DELETE FROM chunks WHERE index_version_id = :version"),
            {"version": retired.id},
        )
        await connection.execute(sa.text(f'DROP INDEX "{version_index_name(retired.id)}"'))

    cleaned = await _clean(copy_world)

    assert [version.index_version_id for version in cleaned] == [retired.id]
    assert copy_id not in await copy_world.qdrant.list_collections()
    assert await copy_state(copy_world.pipeline.engine, retired.id) is None


async def test_삭제한_지식베이스의_버전도_컬렉션을_먼저_지운다(copy_world: CopyWorld) -> None:
    group = await copy_world.pipeline.add_group("영업")
    knowledge_base, version = await copy_world.pipeline.add_knowledge_base("영업", group)
    await copy_world.index("영업.docx", "영업 규정은 따로 둔다.", group=group.id)
    await copy_world.drain()
    copy_id = await _copy_id(copy_world, version)
    await delete_knowledge_base(
        copy_world.pipeline.unit_of_work,
        knowledge_base.id,
        request_id=new_id(),
        now=copy_world.pipeline.clock[0],
    )
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE, Operation.DELETE_COLLECTION)

    assert await _clean(copy_world) == []
    assert await chunk_count(copy_world.pipeline, version) == 1

    copy_world.faulty.recover()
    cleaned = await _clean(copy_world)

    assert [found.index_version_id for found in cleaned] == [version.id]
    assert copy_id not in await copy_world.qdrant.list_collections()
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        assert await transaction.catalog.get_index_version(version.id) is None


async def test_작업자의_정리는_한_버전을_지우지_못하면_그_차례를_끝낸다(
    copy_world: CopyWorld,
) -> None:
    (first, _), (second, _) = await _two_retired(copy_world)
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.DELETE_COLLECTION)

    assert await _clean(copy_world) == []

    assert copy_world.faulty.attempts.count(Operation.DELETE_COLLECTION) == 1
    assert await chunk_count(copy_world.pipeline, first) == 1
    assert await chunk_count(copy_world.pipeline, second) > 0


async def test_재색인_시작의_정리는_지우지_못한_버전을_두고_다음_버전을_본다(
    copy_world: CopyWorld,
) -> None:
    (first, _), (second, _) = await _two_retired(copy_world)
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.DELETE_COLLECTION)
    await set_chunk_tokens(copy_world.pipeline, 128)

    await _reindex(copy_world, copy_world.faulty)

    assert copy_world.faulty.attempts.count(Operation.DELETE_COLLECTION) == 2
    assert await version_of(copy_world.pipeline, IndexVersionStatus.BUILDING) is not None
    assert await chunk_count(copy_world.pipeline, first) == 1
    assert await chunk_count(copy_world.pipeline, second) > 0


class _SilentDeletes(FaultySearchCopy):
    """컬렉션 지우기에 답이 없는 사본."""

    async def delete_collection(self, copy_id: UUID) -> None:
        self.attempts.append(Operation.DELETE_COLLECTION)
        await asyncio.Event().wait()


async def test_컬렉션_지우기에_답이_없어도_모두_합쳐_정한_시간만_쓰고_재색인이_시작된다(
    copy_world: CopyWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    (first, _), _ = await _two_retired(copy_world)
    await set_chunk_tokens(copy_world.pipeline, 128)
    monkeypatch.setattr("rag_engine.app.reindex.COLLECTION_DELETE_SECONDS", 0.5)
    silent = _SilentDeletes(copy_world.qdrant)
    began = time.monotonic()

    async with asyncio.timeout(30):
        await _reindex(copy_world, silent)

    assert time.monotonic() - began < 15
    # 첫 버전에서 한도를 다 써 둘째는 부르지 않는다.
    assert silent.attempts == [Operation.DELETE_COLLECTION]
    assert await version_of(copy_world.pipeline, IndexVersionStatus.BUILDING) is not None
    assert await chunk_count(copy_world.pipeline, first) == 1


async def test_재색인이_끝난_뒤_작업자가_옛_색인의_컬렉션을_지운다(copy_world: CopyWorld) -> None:
    await copy_world.index("규정.docx")
    await copy_world.drain()
    old = copy_world.pipeline.version
    copy_id = await _copy_id(copy_world, old)
    await set_chunk_tokens(copy_world.pipeline, 64)
    await start(copy_world.pipeline)
    await copy_world.drain()

    await copy_world.work()

    assert copy_id not in await copy_world.qdrant.list_collections()
    assert await chunk_count(copy_world.pipeline, old) == 0


async def test_작업을_마친_뒤의_정리가_컬렉션을_지우지_못하면_버전과_까닭을_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    await copy_world.index("규정.docx")
    retired, _ = await _retire_current(copy_world, 64)
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.DELETE_COLLECTION)
    await copy_world.pipeline.ingest(docx_bytes("휴가", "휴가 규정이다."), "휴가.docx")

    with caplog.at_level(logging.INFO, logger=PROCESSING_LOGGER):
        await run_once(
            copy_world.pipeline.deps(),
            worker_id="worker-retired",
            lease_seconds=LEASE_SECONDS,
        )

    formatter = JsonLinesFormatter()
    failed: list[dict[str, object]] = [
        json.loads(formatter.format(record))
        for record in caplog.records
        if record.name == PROCESSING_LOGGER and record.getMessage() == "copy_failed"
    ]
    assert {(line["index_version_id"], line["reason"]) for line in failed} == {
        (str(retired.id), "rejected")
    }
    assert await chunk_count(copy_world.pipeline, retired) == 1


def test_재색인_시작이_컬렉션을_지우는_데_쓰는_시간은_5초다() -> None:
    from rag_engine.app.reindex import COLLECTION_DELETE_SECONDS

    assert COLLECTION_DELETE_SECONDS == 5.0
