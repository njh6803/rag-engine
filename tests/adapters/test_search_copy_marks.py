"""조각을 고치는 메서드가 반영 대기 표시를 남기는지 본다(qdrant-search 10).

명세의 장면 "표시를 남기는 메서드"다.

실제 테스트 PostgreSQL 위에서 수집과 색인까지 마친 문서에 메서드를 하나씩 직접 부른다. 겹쳐 돌리는
장면은 `tests/app/test_lock_order_overlaps.py`가 본다.
"""

import inspect
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from tests.records import NOW
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.search_copy_marks import all_marks, clear_marks, marked

from rag_engine import adapters
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.domain.entities import Chunk, Document, IndexVersion
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import IndexMaintenance, Transaction, VectorIndex
from rag_engine.worker.processing import run_once

LATER: Final = NOW + timedelta(days=1)
STALE_HASH: Final = "지금 내용의 해시가 아닌 값"


@dataclass(frozen=True, slots=True)
class _World:
    pipeline: Pipeline
    document: Document
    building: IndexVersion

    @property
    def current(self) -> IndexVersion:
        return self.pipeline.version


async def _index(pipeline: Pipeline, key: str) -> UUID:
    result = await pipeline.ingest(docx_bytes(key, "연차휴가는 입사 일 년 뒤부터 발생한다."), key)
    while await run_once(pipeline.deps(), worker_id="worker-mark", lease_seconds=LEASE_SECONDS) > 0:
        pass
    return result.document_id


async def _world(pipeline: Pipeline) -> _World:
    """현재 버전에 조각이 있는 문서 하나와, 조각이 없는 만드는 중인 버전. 표시는 비워 둔다."""
    document_id = await _index(pipeline, "규정.docx")
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
    assert document is not None
    building = await pipeline.add_building_version()
    await clear_marks(pipeline.engine)
    return _World(pipeline, document, building)


async def _execute(pipeline: Pipeline, statement: str, **parameters: object) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(sa.text(statement), parameters)


async def _leave_group(world: _World) -> None:
    """지식베이스에서 문서의 그룹을 뺀다. 조각은 남아 지식베이스에 들지 않은 그룹의 것이 된다."""
    await _execute(
        world.pipeline,
        "DELETE FROM knowledge_base_groups WHERE knowledge_base_id = :knowledge_base",
        knowledge_base=world.pipeline.knowledge_base.id,
    )


async def _archive(world: _World) -> None:
    async with world.pipeline.unit_of_work.begin() as transaction:
        await transaction.index.archive_chunks(world.document.id, NOW)
    await clear_marks(world.pipeline.engine)


type _Call = Callable[[Transaction, _World], Awaitable[object]]


@dataclass(frozen=True, slots=True)
class _Change:
    """조각을 고치는 메서드를 한 번 부르는 법. `before`는 부르기 전의 준비다."""

    call: _Call
    version: Callable[[_World], IndexVersion] = lambda world: world.current
    before: Callable[[_World], Awaitable[None]] | None = None


async def _replace_current(transaction: Transaction, world: _World) -> None:
    await transaction.index.replace_chunks(world.document.id, world.current.id, [])


async def _update_copies(transaction: Transaction, world: _World) -> None:
    await transaction.index.update_chunk_copies(replace(world.document, updated_at=LATER))


async def _delete(transaction: Transaction, world: _World) -> None:
    await transaction.index.delete_chunks(world.document.id, None)


async def _move_to_archive(transaction: Transaction, world: _World) -> None:
    await transaction.index.archive_chunks(world.document.id, NOW)


async def _restore(transaction: Transaction, world: _World) -> None:
    await transaction.index.restore_archived_chunks(world.document, [world.current.id])


async def _delete_outside(transaction: Transaction, world: _World) -> None:
    await transaction.index.delete_chunks_outside_groups(
        world.pipeline.knowledge_base.id, [world.current.id], 100
    )


async def _carry_over(transaction: Transaction, world: _World) -> None:
    await transaction.index.copy_chunks_as_old_settings(
        world.document.id, world.current.id, world.building.id, world.document.content_hash
    )


async def _delete_stale(transaction: Transaction, world: _World) -> None:
    await transaction.index.delete_stale_chunks(world.document.id, world.current.id, STALE_HASH)


# 표시를 남기는 메서드 여덟과, 저마다 조각을 실제로 고치는 부름이다.
CHANGES: Final[Mapping[str, _Change]] = {
    "replace_chunks": _Change(_replace_current),
    "update_chunk_copies": _Change(_update_copies),
    "delete_chunks": _Change(_delete),
    "archive_chunks": _Change(_move_to_archive),
    "restore_archived_chunks": _Change(_restore, before=_archive),
    "delete_chunks_outside_groups": _Change(_delete_outside, before=_leave_group),
    "copy_chunks_as_old_settings": _Change(_carry_over, version=lambda world: world.building),
    "delete_stale_chunks": _Change(_delete_stale),
}


@pytest.mark.parametrize("method", sorted(CHANGES))
async def test_조각을_고치는_메서드는_고친_문서와_버전에_표시를_남긴다(
    pipeline: Pipeline, method: str
) -> None:
    world = await _world(pipeline)
    change = CHANGES[method]
    if change.before is not None:
        await change.before(world)

    async with pipeline.unit_of_work.begin() as transaction:
        await change.call(transaction, world)

    assert await marked(pipeline.engine) == {(world.document.id, change.version(world).id)}
    (mark,) = await all_marks(pipeline.engine)
    assert (mark.left_by_filling, mark.left_by_chunk_change) == (False, True)
    assert (mark.failure_code, mark.failed_at) == (None, None)


async def _replace_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.replace_chunks(world.document.id, world.building.id, [])


async def _update_copies_of_no_chunks(transaction: Transaction, world: _World) -> None:
    await transaction.index.update_chunk_copies(replace(world.document, id=new_id()))


async def _delete_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.delete_chunks(world.document.id, world.building.id)


async def _archive_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.archive_chunks(new_id(), NOW)


async def _restore_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.restore_archived_chunks(world.document, [world.current.id])


async def _delete_outside_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.delete_chunks_outside_groups(
        world.pipeline.knowledge_base.id, [world.current.id], 100
    )


async def _carry_over_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.copy_chunks_as_old_settings(
        world.document.id, world.current.id, world.building.id, STALE_HASH
    )


async def _delete_stale_nothing(transaction: Transaction, world: _World) -> None:
    await transaction.index.delete_stale_chunks(
        world.document.id, world.current.id, world.document.content_hash
    )


NOTHING_TO_CHANGE: Final[Mapping[str, _Call]] = {
    "replace_chunks": _replace_nothing,
    "update_chunk_copies": _update_copies_of_no_chunks,
    "delete_chunks": _delete_nothing,
    "archive_chunks": _archive_nothing,
    "restore_archived_chunks": _restore_nothing,
    "delete_chunks_outside_groups": _delete_outside_nothing,
    "copy_chunks_as_old_settings": _carry_over_nothing,
    "delete_stale_chunks": _delete_stale_nothing,
}


@pytest.mark.parametrize("method", sorted(NOTHING_TO_CHANGE))
async def test_고친_조각이_없으면_표시를_남기지_않는다(pipeline: Pipeline, method: str) -> None:
    world = await _world(pipeline)

    async with pipeline.unit_of_work.begin() as transaction:
        await NOTHING_TO_CHANGE[method](transaction, world)

    assert await marked(pipeline.engine) == set()


async def test_새_조각만_넣어도_표시를_남긴다(pipeline: Pipeline) -> None:
    world = await _world(pipeline)
    async with pipeline.unit_of_work.begin() as transaction:
        (stored, *_) = await transaction.index.list_chunks(world.document.id, world.current.id)
        chunk = Chunk(
            id=new_id(),
            document_id=world.document.id,
            index_version_id=world.building.id,
            ordinal=0,
            text=stored.text,
            token_count=stored.token_count,
            location=stored.location,
            embedding=stored.embedding,
            keyword_text="연차",
            source_content_hash=world.document.content_hash,
            group_id=world.document.group_id,
            updated_at=world.document.updated_at,
            effective_date=None,
            access_groups=(),
        )

        await transaction.index.replace_chunks(world.document.id, world.building.id, [chunk])

    assert await marked(pipeline.engine) == {(world.document.id, world.building.id)}


async def test_다시_남기면_번호만_새로_매기고_조각이_바뀐_표시로_적는다(
    pipeline: Pipeline,
) -> None:
    world = await _world(pipeline)
    await _execute(
        pipeline,
        "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
        " left_by_chunk_change, first_marked_at, failure_code, failed_at)"
        " VALUES (:document, :version, true, false, :marked_at, 'unreachable', :failed_at)",
        document=world.document.id,
        version=world.current.id,
        marked_at=NOW - timedelta(days=3),
        failed_at=NOW - timedelta(days=2),
    )
    (before,) = await all_marks(pipeline.engine)

    async with pipeline.unit_of_work.begin() as transaction:
        await _update_copies(transaction, world)

    (after,) = await all_marks(pipeline.engine)
    assert after.number > before.number
    assert after == replace(before, number=after.number, left_by_chunk_change=True)


async def test_넣기_전에_새로_남기는_표시는_채우기도_조각_변경도_아니라고_적는다(
    pipeline: Pipeline,
) -> None:
    world = await _world(pipeline)

    async with pipeline.unit_of_work.begin() as transaction:
        numbers = await transaction.index.leave_marks_before_copy_insert(
            world.document.id, [world.current.id]
        )

    (mark,) = await all_marks(pipeline.engine)
    assert numbers == {world.current.id: mark.number}
    assert (mark.left_by_filling, mark.left_by_chunk_change) == (False, False)


@pytest.mark.parametrize("by_chunk_change", ["false", "true"])
async def test_넣기_전에_이미_있는_표시는_번호만_새로_매긴다(
    pipeline: Pipeline, by_chunk_change: str
) -> None:
    world = await _world(pipeline)
    await _execute(
        pipeline,
        "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
        " left_by_chunk_change, first_marked_at, failure_code, failed_at)"
        " VALUES (:document, :version, true, CAST(:by_chunk_change AS boolean),"
        " :marked_at, 'unreachable',"
        " :failed_at)",
        document=world.document.id,
        version=world.current.id,
        by_chunk_change=by_chunk_change,
        marked_at=NOW - timedelta(days=3),
        failed_at=NOW - timedelta(days=2),
    )
    (before,) = await all_marks(pipeline.engine)

    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.leave_marks_before_copy_insert(
            world.document.id, [world.current.id]
        )

    (after,) = await all_marks(pipeline.engine)
    assert after.number > before.number
    assert after == replace(before, number=after.number)


async def _retire_with_chunks(world: _World) -> None:
    """만드는 중인 버전에 문서의 조각을 옮겨 담고 그 버전을 물린다."""
    async with world.pipeline.unit_of_work.begin() as transaction:
        await _carry_over(transaction, world)
    async with world.pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.retire_index_version(world.building.id)


async def test_버전이_물러나면_그_버전의_표시는_지우고_다른_버전의_표시는_둔다(
    pipeline: Pipeline,
) -> None:
    world = await _world(pipeline)
    async with pipeline.unit_of_work.begin() as transaction:
        await _carry_over(transaction, world)
        await _update_copies(transaction, world)
    assert await marked(pipeline.engine) == {
        (world.document.id, world.current.id),
        (world.document.id, world.building.id),
    }

    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.retire_index_version(world.building.id)

    assert await marked(pipeline.engine) == {(world.document.id, world.current.id)}


async def test_물러난_버전의_조각을_고쳐도_그_버전에는_표시가_남지_않는다(
    pipeline: Pipeline,
) -> None:
    world = await _world(pipeline)
    await _retire_with_chunks(world)

    async with pipeline.unit_of_work.begin() as transaction:
        await _update_copies(transaction, world)

    assert await marked(pipeline.engine) == {(world.document.id, world.current.id)}

    await clear_marks(pipeline.engine)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.delete_chunks(world.document.id, world.building.id)

    assert await marked(pipeline.engine) == set()


async def test_물러난_버전을_비우는_메서드는_표시를_남기지_않는다(pipeline: Pipeline) -> None:
    world = await _world(pipeline)
    await _retire_with_chunks(world)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.archive_chunks(world.document.id, NOW)
    await clear_marks(pipeline.engine)
    maintenance = PostgresIndexMaintenance(pipeline.engine)

    await maintenance.delete_version_archived_chunks(world.building.id, 100)
    await maintenance.delete_version_chunks(world.building.id, 100)

    assert await marked(pipeline.engine) == set()


# 두 포트의 메서드는 셋 가운데 하나에 든다. 어느 쪽에도 없는 이름이 생기면 시험이 실패해, 조각을
# 고치는 새 메서드를 더한 사람이 표시를 남길지 정하게 한다.
LEAVES_MARKS: Final = frozenset(CHANGES)
EMPTIES_RETIRED: Final = frozenset(
    {"delete_version_chunks", "delete_version_archived_chunks", "delete_ownerless_version"}
)
DOES_NOT_TOUCH_CHUNKS: Final = frozenset(
    {
        "copy_failures",
        "count_chunks",
        "count_copy_marks",
        "count_progress_states",
        "count_reindex_misses",
        "count_states",
        "count_unbuilt_failures",
        "count_words",
        "create_pending_states",
        "create_version_index",
        "delete_archived_chunks",
        "delete_mark",
        "delete_reindex_miss",
        "delete_state",
        "delete_states",
        "delete_states_of_group",
        "delete_states_of_version",
        "delete_version_copy",
        "diagnose_candidates",
        "drop_version_index",
        "get_state",
        "get_mark_number",
        "get_version_copy",
        "has_newly_built_chunks",
        "has_searchable_chunks",
        "has_version_index",
        "list_confirmed_chunks",
        "is_copy_ready_to_switch",
        "is_missing_by_model",
        "leave_drift_marks",
        "leave_marks_before_copy_insert",
        "count_fill_chunks",
        "list_chunk_page",
        "list_chunk_values",
        "list_chunks",
        "list_copy_chunks",
        "list_copy_failure_reasons",
        "list_copy_ids",
        "list_copy_targets",
        "list_document_marks",
        "list_marked_documents",
        "list_pending_versions",
        "list_reflectable_marks",
        "list_versions_to_clean",
        "record_collection_created",
        "record_collection_failure",
        "record_failure_on_all_marks",
        "record_mark_failure",
        "record_reindex_misses",
        "clear_mark_failures",
        "try_mark_copy_filled",
        "try_start_copy_fill",
        "save_state",
        "search_candidates",
        "split_query_words",
        "set_archived_chunk_group",
        "sum_chunks_by_group",
        "summarize_chunks",
        "tally_failed_documents",
    }
)


def _methods(port: type) -> set[str]:
    return {
        name
        for name, value in vars(port).items()
        if inspect.isfunction(value) and not name.startswith("_")
    }


def test_두_포트의_메서드는_모두_세_목록_가운데_하나에_든다() -> None:
    lists = (LEAVES_MARKS, EMPTIES_RETIRED, DOES_NOT_TOUCH_CHUNKS)
    listed = LEAVES_MARKS | EMPTIES_RETIRED | DOES_NOT_TOUCH_CHUNKS

    assert len(listed) == sum(len(each) for each in lists), "두 목록에 함께 든 이름이 있다"
    assert _methods(VectorIndex) | _methods(IndexMaintenance) == listed
    assert set(NOTHING_TO_CHANGE) == LEAVES_MARKS
    assert len(LEAVES_MARKS) == 8


ADAPTERS: Final = Path(adapters.__file__).parent
# 조각 표를 SQLAlchemy의 표 객체로 부르거나 SQL 글에 이름으로 적는 곳이다.
_CHUNK_TABLE: Final = re.compile(
    r"tables\.chunks\b"
    r"|tables\[[\"']chunks[\"']\]"
    r"|\b(?:FROM|JOIN|INTO|UPDATE|ON|TRUNCATE|TABLE|COPY)\s+(?:ONLY\s+)?(?:public\.)?chunks\b"
    # 고치는 문장은 소문자로 써도 본다. `from`만으로는 보지 않는다(`yield from chunks`가 걸린다).
    r"|(?i:\b(?:delete\s+from|insert\s+into|update|truncate)\s+(?:only\s+)?(?:public\.)?chunks\b)"
    # 한 줄의 `import`와 괄호로 여러 줄에 쓴 `import`를 모두 본다.
    r"|tables\s+import\s+(?:\([^)]*\bchunks\b|[^\n(]*\bchunks\b)"
)
# 두 포트의 구현이다.
_PORT_IMPLEMENTATIONS: Final = {"postgres/vector_index.py", "postgres/index_maintenance.py"}
# 버전 행을 잡을 문서를 찾느라 조각의 칸을 읽기만 한다(`lock_live_index_versions`의 `chunks_of`).
_READS_ONLY: Final = {"postgres/catalog.py"}


def _adapter_sources() -> dict[str, str]:
    """어댑터의 소스. 표를 정의하는 파일과 표의 모양을 만드는 마이그레이션은 뺀다."""
    found: dict[str, str] = {}
    for path in sorted(ADAPTERS.rglob("*.py")):
        name = path.relative_to(ADAPTERS).as_posix()
        if name != "postgres/tables.py" and not name.startswith("postgres/migrations/"):
            found[name] = path.read_text(encoding="utf-8")
    return found


def test_조각_표를_이름으로_부르는_어댑터는_두_포트의_구현과_읽기만_하는_카탈로그뿐이다() -> None:
    sources = _adapter_sources()
    naming = {name for name, text in sources.items() if _CHUNK_TABLE.search(text)}

    assert naming == _PORT_IMPLEMENTATIONS | _READS_ONLY
    for name in _READS_ONLY:
        uses = _CHUNK_TABLE.findall(sources[name])
        columns = re.findall(r"tables\.chunks\.c\.", sources[name])
        assert uses == ["tables.chunks"] * len(columns), f"{name}이 칸 읽기 말고도 조각 표를 부른다"


@pytest.mark.parametrize(
    "source",
    [
        "sa.delete(tables.chunks)",
        'metadata.tables["chunks"]',
        "DELETE FROM chunks WHERE id = 1",
        "DELETE FROM ONLY public.chunks",
        "TRUNCATE chunks",
        "delete from chunks where id = 1",
        "update public.chunks set group_id = 1",
        "COPY chunks FROM STDIN",
        "from rag_engine.adapters.postgres.tables import chunks",
        "from rag_engine.adapters.postgres.tables import (\n    archived_chunks,\n    chunks,\n)",
    ],
)
def test_조각_표를_부르는_글을_잡는다(source: str) -> None:
    assert _CHUNK_TABLE.search(source)


@pytest.mark.parametrize(
    "source",
    [
        "DELETE FROM archived_chunks",
        "yield from chunks",
        "await index.list_chunks(document_id, version_id)",
        "from rag_engine.adapters.postgres.tables import (\n    archived_chunks,\n)\nchunks = []",
    ],
)
def test_조각_표가_아닌_글은_잡지_않는다(source: str) -> None:
    assert not _CHUNK_TABLE.search(source)


async def test_지식베이스_삭제는_평가의_행보다_사본의_상태와_표시를_먼저_잠근다(
    pipeline: Pipeline,
) -> None:
    knowledge_base, _ = await pipeline.add_knowledge_base("인사", await pipeline.add_group("영업"))
    statements: list[str] = []

    def record(
        connection: object,
        cursor: object,
        statement: str,
        parameters: object,
        context: object,
        executemany: object,
    ) -> None:
        statements.append(" ".join(statement.split()))

    event.listen(pipeline.engine.sync_engine, "after_cursor_execute", record)
    try:
        await delete_knowledge_base(
            pipeline.unit_of_work, knowledge_base.id, request_id=new_id(), now=NOW
        )
    finally:
        event.remove(pipeline.engine.sync_engine, "after_cursor_execute", record)

    def first_lock(table: str) -> int:
        return next(
            i
            for i, statement in enumerate(statements)
            if f"FROM {table} " in statement and " FOR " in statement
        )

    evaluation = first_lock("eval_schedules")
    assert first_lock("search_copies") < evaluation
    assert first_lock("search_copy_marks") < evaluation
