"""가져오는 원천의 그룹 바꾸기와 문서를 새 그룹으로 옮기는 작업(group-kb 티켓 11).

실제 테스트 PostgreSQL, 실제 작업자 루프(`run_once`), 실제 파서 자식 프로세스와 청커 위에서 돈다.
임베딩 서버만 `TeiStub`이고, 원천의 폴더는 대본대로 움직이는 가짜다. 작업 대기열은 색인 작업이 아닌
작업을 먼저 꺼내므로, `pipeline.claim()`은 옮기기 작업이 넣어져 있으면 그것을 먼저 낸다.
"""

import asyncio
from dataclasses import dataclass
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.app.test_cleanup import run_cleanup_at
from tests.records import NOW
from tests.support.copy_world import CopyWorld, reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import PausingUnitOfWork, interrupting_embedder_for
from tests.support.pipeline import LEASE_SECONDS, MAX_UPLOAD_BYTES, Pipeline
from tests.support.reindex import (
    MOMENT_SECONDS,
    ingest_and_index,
    set_chunk_tokens,
    start,
    versions_of,
    wait_for_lock_waiter,
)
from tests.support.schedule_sources import SEOUL_CALCULATOR
from tests.support.scripted_connectors import ScriptedFolder, ScriptedRegistry
from tests.support.sync_world import make_pull_source, run_sync

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app import group_move
from rag_engine.app.add_knowledge_base_group import add_knowledge_base_group
from rag_engine.app.admin_sources import SourceChange, SourceReport, source_report
from rag_engine.app.delete_document import delete_document
from rag_engine.app.delete_source import request_source_deletion
from rag_engine.app.index_document import index_document
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.app.pull_sources import PullSources
from rag_engine.app.reindex import start_reindex
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.app.sync_requests import request_sync
from rag_engine.domain.entities import (
    Document,
    Group,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    JobKind,
    JobStatus,
    KnowledgeBase,
    Source,
)
from rag_engine.domain.errors import (
    ErrorCode,
    InvalidInput,
    RequestError,
    TransientFailure,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome, UnitOfWork
from rag_engine.worker.processing import process_job, run_once

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")


def _docx(title: str, text: str = "본문이다.") -> bytes:
    return docx_bytes(title, text)


async def _document(pipeline: Pipeline, source: Source, key: str) -> Document:
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get_by_key(source.id, key)
    assert document is not None
    return document


async def _source(pipeline: Pipeline, source: Source) -> Source:
    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.catalog.get_source_by_id(source.id)
    assert found is not None
    return found


async def _report(pipeline: Pipeline, source: Source) -> SourceReport:
    async with pipeline.unit_of_work.begin() as transaction:
        current = await transaction.catalog.get_source_by_id(source.id)
        assert current is not None
        return await source_report(transaction, current)


async def _chunk_groups(pipeline: Pipeline, document_id: UUID) -> dict[UUID, set[UUID]]:
    """색인 버전마다 그 문서의 조각에 적힌 그룹."""
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT index_version_id, group_id FROM chunks WHERE document_id = :id"),
            {"id": document_id},
        )
        found: dict[UUID, set[UUID]] = {}
        for row in rows:
            found.setdefault(row.index_version_id, set()).add(row.group_id)
        return found


async def _archived_groups(pipeline: Pipeline, document_id: UUID) -> list[UUID]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT DISTINCT group_id FROM archived_chunks WHERE document_id = :id"),
            {"id": document_id},
        )
        return [row.group_id for row in rows]


async def _job_statuses(pipeline: Pipeline, kind: JobKind) -> list[str]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT status FROM jobs WHERE kind = :kind ORDER BY id"), {"kind": kind.value}
        )
        return [row.status for row in rows]


async def _set_source_group(pipeline: Pipeline, source: Source, group_id: UUID) -> None:
    """원천 행의 그룹만 바꾼다. 그룹을 바꾸는 요청이 남기는 첫 상태이고, 문서를 옮기는 작업은 넣지
    않는다. 동기화가 뒤에 쓰는 문서가 어느 그룹에 드는지만 보려는 것이다."""
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE sources SET group_id = :group WHERE id = :id"),
            {"group": group_id, "id": source.id},
        )


async def _change_group(pipeline: Pipeline, source: Source, group_id: UUID) -> SourceReport:
    pulls = PullSources(pipeline.unit_of_work, ScriptedRegistry(ScriptedFolder()), SEOUL_CALCULATOR)
    return await pulls.update(
        source.name,
        config=None,
        exclude_patterns=None,
        schedule=None,
        group=group_id,
        request_id=new_id(),
        now=pipeline.clock[0],
    )


async def _work(pipeline: Pipeline, folder: ScriptedFolder) -> None:
    while (
        await run_once(
            pipeline.deps(connectors=ScriptedRegistry(folder)),
            worker_id="worker-move",
            lease_seconds=LEASE_SECONDS,
        )
        > 0
    ):
        pass


@dataclass(frozen=True, slots=True)
class _World:
    """원천의 그룹(`old`)만 든 지식베이스는 파이프라인의 것이고, 새 그룹(`new`)만 든 것과 두 그룹이
    함께 든 것을 하나씩 더한다."""

    source: Source
    folder: ScriptedFolder
    old: Group
    new: Group
    old_only: IndexVersion
    new_only: tuple[KnowledgeBase, IndexVersion]
    shared: IndexVersion


async def _make_world(pipeline: Pipeline, *keys: str) -> _World:
    new = await pipeline.add_group("팀B")
    new_only = await pipeline.add_knowledge_base("새 그룹만", new)
    _, shared = await pipeline.add_knowledge_base("둘 다", pipeline.group, new)
    source = await make_pull_source(pipeline)
    folder = ScriptedFolder()
    for key in keys:
        folder.put(key, _docx(key), "m1")
    await run_sync(pipeline, source, ScriptedRegistry(folder))
    return _World(source, folder, pipeline.group, new, pipeline.version, new_only, shared)


async def test_그룹을_바꾸기_전에_시작한_동기화가_뒤에_쓰는_문서는_새_그룹에_든다(
    pipeline: Pipeline,
) -> None:
    source = await make_pull_source(pipeline)
    folder = ScriptedFolder()
    folder.put("기존.docx", _docx("기존"), "m1")
    await run_sync(pipeline, source, ScriptedRegistry(folder))
    moved = await pipeline.add_group("팀B")
    folder.put("기존.docx", _docx("기존", "바뀐 본문이다."), "m2")
    folder.put("새것.docx", _docx("새것"), "m1")

    async def change_group_once(_key: str) -> None:
        folder.before_fetch = None
        await _set_source_group(pipeline, source, moved.id)

    folder.before_fetch = change_group_once
    await run_sync(pipeline, source, ScriptedRegistry(folder))

    added = await _document(pipeline, source, "새것.docx")
    assert added.group_id == moved.id, f"{added.key} 파일이 옛 그룹에 들었다"
    assert (await _document(pipeline, source, "기존.docx")).group_id == moved.id


async def test_그룹을_바꾸면_원천의_문서를_묶음으로_새_그룹에_옮긴다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = ("a.docx", "b.docx", "c.docx")
    world = await _make_world(pipeline, *keys)
    monkeypatch.setattr(group_move, "BATCH_SIZE", 2)

    report = await _change_group(pipeline, world.source, world.new.id)

    assert (report.source.group_id, report.group) == (world.new.id, "팀B")
    assert report.change is not None
    assert report.change == SourceChange(
        JobKind.MOVE_SOURCE_GROUP, report.change.job_id, JobStatus.QUEUED, 3
    )
    await _work(pipeline, world.folder)
    assert await _job_statuses(pipeline, JobKind.MOVE_SOURCE_GROUP) == ["succeeded"]
    assert (await _report(pipeline, world.source)).change is None
    for key in keys:
        document = await _document(pipeline, world.source, key)
        assert document.group_id == world.new.id
        groups = await _chunk_groups(pipeline, document.id)
        # 옛 그룹만 든 지식베이스에서는 빠지고, 새 그룹만 든 것에는 색인되고, 둘 다 든 것은 남는다.
        assert groups == {world.new_only[1].id: {world.new.id}, world.shared.id: {world.new.id}}


async def _chunk_ids(pipeline: Pipeline, document_id: UUID, version: IndexVersion) -> set[UUID]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT id FROM chunks WHERE document_id = :document"
                " AND index_version_id = :version"
            ),
            {"document": document_id, "version": version.id},
        )
        return {row.id for row in rows}


async def _make_shared_world(
    pipeline: Pipeline, key: str
) -> tuple[Source, ScriptedFolder, Group, KnowledgeBase, IndexVersion]:
    """원천의 그룹만 든 지식베이스(파이프라인의 것)와 두 그룹이 함께 든 것만 있고, 새 그룹만 든
    것은 없다. 옮겨도 조각을 새로 만들 곳이 없다."""
    new = await pipeline.add_group("팀B")
    shared, version = await pipeline.add_knowledge_base("둘 다", pipeline.group, new)
    source = await make_pull_source(pipeline)
    folder = ScriptedFolder()
    folder.put(key, _docx(key), "m1")
    await run_sync(pipeline, source, ScriptedRegistry(folder))
    return source, folder, new, shared, version


async def test_새_그룹만_든_지식베이스가_없으면_색인_작업_없이_조각이_그대로고_검색된다(
    pipeline: Pipeline, copy_world: CopyWorld
) -> None:
    source, folder, new, shared, version = await _make_shared_world(pipeline, "a.docx")
    document = await _document(pipeline, source, "a.docx")
    chunks = await _chunk_ids(pipeline, document.id, version)
    indexing = await _job_statuses(pipeline, JobKind.INDEX_DOCUMENT)

    await _change_group(pipeline, source, new.id)
    await _work(pipeline, folder)

    assert await _job_statuses(pipeline, JobKind.INDEX_DOCUMENT) == indexing
    assert chunks
    assert await _chunk_ids(pipeline, document.id, version) == chunks
    assert await _chunk_groups(pipeline, document.id) == {version.id: {new.id}}
    await reflect(pipeline)
    deps = SearchDeps(
        unit_of_work=pipeline.unit_of_work,
        embedder_for=pipeline.deps().embedder_for,
        reranker_for=lambda _knowledge_base: None,
        tokenize_keywords=tokenize_keywords,
        search_copy=pipeline.search_copy,
        candidates=20,
        max_top_k=20,
        timeout_seconds=30.0,
    )
    found = await search_documents(deps, SearchRequest("본문", 5, shared.id, (), groups=(new.id,)))
    assert {hit.document_id for hit in found.hits} == {document.id}


async def test_새_그룹만_든_곳이_없어도_돌던_색인_작업이_있으면_다시_넣어_새_내용을_색인한다(
    pipeline: Pipeline,
) -> None:
    source, folder, new, _, version = await _make_shared_world(pipeline, "a.docx")
    folder.put("a.docx", _docx("a.docx", "바뀐 본문이다."), "m2")
    await request_sync(
        pipeline.unit_of_work,
        source.name,
        apply_empty=False,
        reread=False,
        request_id=new_id(),
        now=NOW,
    )
    deps = pipeline.deps(connectors=ScriptedRegistry(folder))
    await process_job(deps, await pipeline.claim("worker-sync"))
    indexing = await pipeline.claim()
    assert indexing.kind is JobKind.INDEX_DOCUMENT
    moved: list[bool] = []

    async def move() -> None:
        if moved:
            return
        moved.append(True)
        await _change_group(pipeline, source, new.id)
        move_job = await pipeline.claim("worker-move")
        await group_move.move_source_documents(pipeline.unit_of_work, move_job, lambda: NOW)

    interrupted = pipeline.deps(
        connectors=ScriptedRegistry(folder),
        embedder_for=interrupting_embedder_for(pipeline.pool, move),
    )
    await index_document(interrupted, indexing)
    await _work(pipeline, folder)

    document = await _document(pipeline, source, "a.docx")
    texts = await pipeline.chunk_texts(document.id, version)
    assert any("바뀐 본문" in text for text in texts), f"색인된 글: {texts}"
    assert await _chunk_groups(pipeline, document.id) == {version.id: {new.id}}


async def test_임시_삭제_문서도_옮기고_보관_조각의_그룹도_바꾼다(pipeline: Pipeline) -> None:
    world = await _make_world(pipeline, "남김.docx", "지움.docx")
    del world.folder.files["지움.docx"]
    await run_sync(pipeline, world.source, ScriptedRegistry(world.folder))
    gone = await _document(pipeline, world.source, "지움.docx")
    assert gone.deleted_at is not None
    assert await _archived_groups(pipeline, gone.id) == [world.old.id]

    await _change_group(pipeline, world.source, world.new.id)
    await _work(pipeline, world.folder)

    moved = await _document(pipeline, world.source, "지움.docx")
    assert (moved.group_id, moved.deleted_at) == (world.new.id, gone.deleted_at)
    archived = await _archived_groups(pipeline, gone.id)
    assert archived == [world.new.id], f"{gone.key} 문서의 보관 조각이 옛 그룹에 남았다"
    assert await _chunk_groups(pipeline, gone.id) == {}


async def test_옮기기가_끝나기_전의_그룹_변경과_삭제는_409이고_동기화는_막지_않는다(
    pipeline: Pipeline,
) -> None:
    world = await _make_world(pipeline, "a.docx")
    third = await pipeline.add_group("팀C")
    await _change_group(pipeline, world.source, world.new.id)

    # 같은 그룹을 다시 보내는 것은 아무것도 하지 않는다.
    await _change_group(pipeline, world.source, world.new.id)
    with pytest.raises(RequestError) as changed:
        await _change_group(pipeline, world.source, third.id)
    with pytest.raises(RequestError) as deleted:
        await request_source_deletion(
            pipeline.unit_of_work, world.source.name, request_id=new_id(), now=NOW
        )
    await request_sync(
        pipeline.unit_of_work,
        world.source.name,
        apply_empty=False,
        reread=False,
        request_id=new_id(),
        now=NOW,
    )

    assert changed.value.code is ErrorCode.SOURCE_CHANGE_IN_PROGRESS
    assert deleted.value.code is ErrorCode.SOURCE_CHANGE_IN_PROGRESS
    assert (await _source(pipeline, world.source)).group_id == world.new.id
    assert await _job_statuses(pipeline, JobKind.MOVE_SOURCE_GROUP) == ["queued"]


async def test_같은_그룹으로_바꾸면_작업을_넣지_않는다(pipeline: Pipeline) -> None:
    world = await _make_world(pipeline, "a.docx")

    report = await _change_group(pipeline, world.source, world.old.id)

    assert report.change is None
    assert await _job_statuses(pipeline, JobKind.MOVE_SOURCE_GROUP) == []


async def test_없는_그룹은_거절하고_아무것도_바꾸지_않는다(pipeline: Pipeline) -> None:
    world = await _make_world(pipeline, "a.docx")

    with pytest.raises(RequestError) as raised:
        await _change_group(pipeline, world.source, new_id())

    assert raised.value.code is ErrorCode.GROUP_NOT_FOUND
    assert (await _source(pipeline, world.source)).group_id == world.old.id
    assert await _job_statuses(pipeline, JobKind.MOVE_SOURCE_GROUP) == []


async def test_밀어_넣는_원천에는_그룹을_줄_수_없다(pipeline: Pipeline) -> None:
    moved = await pipeline.add_group("팀B")

    with pytest.raises(InvalidInput) as raised:
        await _change_group(pipeline, pipeline.source, moved.id)

    assert (raised.value.loc, raised.value.kind) == (("group",), "invalid")


async def test_옮기는_동안_돌던_색인_작업은_옛_그룹의_지식베이스에_조각을_남기지_않는다(
    pipeline: Pipeline,
) -> None:
    world = await _make_world(pipeline, "a.docx")
    world.folder.put("a.docx", _docx("a.docx", "바뀐 본문이다."), "m2")
    await request_sync(
        pipeline.unit_of_work,
        world.source.name,
        apply_empty=False,
        reread=False,
        request_id=new_id(),
        now=NOW,
    )
    deps = pipeline.deps(connectors=ScriptedRegistry(world.folder))
    # 동기화 작업만 돌려 새 내용의 색인 작업을 대기열에 남긴다.
    await process_job(deps, await pipeline.claim("worker-sync"))
    indexing = await pipeline.claim()
    assert indexing.kind is JobKind.INDEX_DOCUMENT

    moved: list[bool] = []

    async def move() -> None:
        # 끼어들기 도우미는 색인 버전마다 임베더를 새로 만들어, 버전이 둘이면 두 번 부른다.
        if moved:
            return
        moved.append(True)
        await _change_group(pipeline, world.source, world.new.id)
        move_job = await pipeline.claim("worker-move")
        assert move_job.kind is JobKind.MOVE_SOURCE_GROUP
        await group_move.move_source_documents(pipeline.unit_of_work, move_job, lambda: NOW)

    interrupted = pipeline.deps(
        connectors=ScriptedRegistry(world.folder),
        embedder_for=interrupting_embedder_for(pipeline.pool, move),
    )
    await index_document(interrupted, indexing)

    document = await _document(pipeline, world.source, "a.docx")
    groups = await _chunk_groups(pipeline, document.id)
    assert world.old_only.id not in groups, f"조각이 든 색인 버전 {len(groups)}개"


async def test_옛_그룹만_든_지식베이스가_재색인_중이면_두_판에서_빼고_전환한다(
    pipeline: Pipeline,
) -> None:
    world = await _make_world(pipeline, "a.docx")
    await set_chunk_tokens(pipeline)
    await _change_group(pipeline, world.source, world.new.id)
    await start(pipeline)
    building = next(
        v for v in await versions_of(pipeline) if v.status is IndexVersionStatus.BUILDING
    )
    move_job = await pipeline.claim("worker-move")
    assert move_job.kind is JobKind.MOVE_SOURCE_GROUP

    await group_move.move_source_documents(pipeline.unit_of_work, move_job, lambda: NOW)

    document = await _document(pipeline, world.source, "a.docx")
    groups = await _chunk_groups(pipeline, document.id)
    assert world.old_only.id not in groups
    assert building.id not in groups
    statuses = {v.id: v.status for v in await versions_of(pipeline)}
    assert statuses[building.id] is IndexVersionStatus.CURRENT


async def test_새_그룹만_든_지식베이스가_재색인_중이면_두_판을_채운다(pipeline: Pipeline) -> None:
    world = await _make_world(pipeline, "a.docx")
    knowledge_base, current = world.new_only
    # 만드는 중인 버전에 `pending`이 하나 남아야 재색인이 바로 끝나지 않는다.
    await pipeline.ingest(_docx("이미 있음"), "이미.docx", group=world.new.id)
    await _work(pipeline, world.folder)
    await set_chunk_tokens(pipeline)
    await _change_group(pipeline, world.source, world.new.id)
    await start_reindex(
        pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        knowledge_base.id,
        request_id=new_id(),
        now=NOW,
    )
    move_job = await pipeline.claim("worker-move")
    await group_move.move_source_documents(pipeline.unit_of_work, move_job, lambda: NOW)
    reindexing = await pipeline.claim()
    moving = await pipeline.claim()
    document = await _document(pipeline, world.source, "a.docx")
    assert (reindexing.document_id, moving.document_id) != (document.id, document.id)
    first, second = (
        (moving, reindexing) if moving.document_id == document.id else (reindexing, moving)
    )
    deps = pipeline.deps(connectors=ScriptedRegistry(world.folder))

    await index_document(deps, first)
    await index_document(deps, second)
    await reflect(pipeline)

    async with pipeline.unit_of_work.begin() as transaction:
        versions = await transaction.catalog.list_index_versions(knowledge_base.id)
    built = next(v for v in versions if v.status is IndexVersionStatus.CURRENT)
    assert built.id != current.id
    assert {current.id, built.id} <= set(await _chunk_groups(pipeline, document.id))


async def test_재시도를_다_쓰고_멈춘_옮기기_작업을_정리_작업이_다시_넣는다(
    pipeline: Pipeline,
) -> None:
    world = await _make_world(pipeline, "a.docx")
    await _change_group(pipeline, world.source, world.new.id)
    stalled = await pipeline.claim("worker-move")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.finish(
            stalled, JobOutcome(JobStatus.FAILED, ErrorCode.WORKER_LOST), pipeline.clock[0]
        )

    first = await run_cleanup_at(pipeline)

    assert first.jobs_requeued == 1, f"다시 넣은 작업 {first.jobs_requeued}개"
    await _work(pipeline, world.folder)
    assert (await _document(pipeline, world.source, "a.docx")).group_id == world.new.id
    assert (await run_cleanup_at(pipeline)).jobs_requeued == 0


async def _status_and_state(
    pipeline: Pipeline, knowledge_base_id: UUID, building_id: UUID, document_id: UUID
) -> tuple[IndexVersionStatus, IndexStateStatus | None]:
    """재색인이 만든 버전의 상태와 그 버전에 남은 문서의 색인 상태."""
    async with pipeline.unit_of_work.begin() as transaction:
        version = await transaction.catalog.get_index_version(building_id)
        state = await transaction.index.get_state(document_id, building_id)
    assert version is not None
    assert version.knowledge_base_id == knowledge_base_id
    return version.status, None if state is None else state.status


async def _reindex(
    pipeline: Pipeline, knowledge_base_id: UUID, unit_of_work: UnitOfWork | None = None
) -> UUID:
    started = await start_reindex(
        unit_of_work or pipeline.unit_of_work,
        PostgresIndexMaintenance(pipeline.engine),
        pipeline.search_copy,
        compute_index_elements,
        knowledge_base_id,
        request_id=new_id(),
        now=NOW,
    )
    return started.index_version_id


async def _join(unit_of_work: UnitOfWork, knowledge_base_id: UUID, group_id: UUID) -> None:
    await add_knowledge_base_group(
        unit_of_work, knowledge_base_id, group_id, request_id=new_id(), now=NOW
    )


async def test_옮기는_중에_이전_그룹을_넣고_재색인해도_옮겨진_문서가_전환을_막지_않는다(
    pipeline: Pipeline,
) -> None:
    source, folder, new, _, _ = await _make_shared_world(pipeline, "a.docx")
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    document = await _document(pipeline, source, "a.docx")
    await _change_group(pipeline, source, new.id)
    move_job = await pipeline.claim("worker-move")
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    moving = asyncio.create_task(group_move.move_source_documents(pausing, move_job, lambda: NOW))
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    # 옮기는 쪽은 "인사"를 잠그지 않았고, 재색인은 커밋 전의 문서를 옛 그룹으로 읽는다.
    await _join(pipeline.unit_of_work, joining.id, pipeline.group.id)
    starting = asyncio.create_task(_reindex(pipeline, joining.id))
    # 재색인 시작은 `pending`을 쓴 뒤 색인을 만들면서 옮기는 쪽의 커밋을 기다린다.
    await wait_for_lock_waiter(pipeline, starting)
    pausing.release.set()
    await asyncio.wait_for(moving, timeout=MOMENT_SECONDS)
    building_id = await asyncio.wait_for(starting, timeout=MOMENT_SECONDS)
    assert await _status_and_state(pipeline, joining.id, building_id, document.id) == (
        IndexVersionStatus.BUILDING,
        IndexStateStatus.PENDING,
    )
    await _work(pipeline, folder)

    assert await _status_and_state(pipeline, joining.id, building_id, document.id) == (
        IndexVersionStatus.CURRENT,
        None,
    )


@dataclass(frozen=True, slots=True)
class _Stranded:
    """그룹이 바뀐 문서가, 이전 그룹을 그사이 새로 든 지식베이스의 만드는 중인 버전에 `pending`으로
    남은 자리."""

    document_id: UUID
    new: Group
    knowledge_base_id: UUID
    building_id: UUID


async def _reupload_while_reindexing(
    pipeline: Pipeline, reindex_unit_of_work: UnitOfWork | None = None
) -> tuple[UUID, Group, UUID, "asyncio.Task[UUID]"]:
    """밀어 넣은 문서를 다른 그룹으로 다시 올리는 작업 단위가 커밋하기 직전에, 이전 그룹을
    지식베이스 "인사"에 넣고 재색인을 시작한다. 다시 올리기는 커밋된 채로, 문서 ID, 새 그룹,
    "인사"의 ID, 재색인 시작의 태스크를 낸다."""
    data = _docx("휴가")
    document_id = await ingest_and_index(pipeline, data, "휴가.docx")
    new = await pipeline.add_group("팀B")
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=2)
    reupload = asyncio.create_task(
        ingest_document(
            pausing,
            pipeline.blob_store,
            IngestRequest(
                filename="휴가.docx",
                data=data,
                key=None,
                group=new.id,
                metadata={},
                updated_at=None,
            ),
            request_id=new_id(),
            now=NOW,
            max_upload_bytes=MAX_UPLOAD_BYTES,
        )
    )
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    await _join(pipeline.unit_of_work, joining.id, pipeline.group.id)
    starting = asyncio.create_task(_reindex(pipeline, joining.id, reindex_unit_of_work))
    # 다시 올리는 쪽이 같은 문서의 색인 작업을 넣어 두어, 재색인 시작은 그 커밋을 기다린다.
    await wait_for_lock_waiter(pipeline, starting)
    pausing.release.set()
    await asyncio.wait_for(reupload, timeout=MOMENT_SECONDS)
    return document_id, new, joining.id, starting


async def _strand_by_reupload(pipeline: Pipeline) -> _Stranded:
    document_id, new, joining_id, starting = await _reupload_while_reindexing(pipeline)
    building_id = await asyncio.wait_for(starting, timeout=MOMENT_SECONDS)
    assert await _status_and_state(pipeline, joining_id, building_id, document_id) == (
        IndexVersionStatus.BUILDING,
        IndexStateStatus.PENDING,
    )
    return _Stranded(document_id, new, joining_id, building_id)


async def test_그룹을_바꿔_다시_올리는_중에_이전_그룹을_넣고_재색인해도_전환을_막지_않는다(
    pipeline: Pipeline,
) -> None:
    stranded = await _strand_by_reupload(pipeline)

    await _work(pipeline, ScriptedFolder())

    assert await _status_and_state(
        pipeline, stranded.knowledge_base_id, stranded.building_id, stranded.document_id
    ) == (IndexVersionStatus.CURRENT, None)


async def test_전환을_막고_남은_문서를_색인_전에_삭제해도_재색인이_전환한다(
    pipeline: Pipeline,
) -> None:
    stranded = await _strand_by_reupload(pipeline)

    await pipeline.delete("휴가.docx")
    await _work(pipeline, ScriptedFolder())

    assert await _status_and_state(
        pipeline, stranded.knowledge_base_id, stranded.building_id, stranded.document_id
    ) == (IndexVersionStatus.CURRENT, None)


async def test_커밋_전의_재색인이_쓴_대기는_삭제가_남긴_색인_작업이_걷어_그_재색인이_전환한다(
    pipeline: Pipeline,
) -> None:
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=2)
    document_id, _, joining_id, starting = await _reupload_while_reindexing(pipeline, pausing)
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    # 삭제는 커밋 전의 `pending`을 보지 못하고, 조각을 지우면서 재색인의 커밋을 기다린다.
    deleting = asyncio.create_task(pipeline.delete("휴가.docx"))
    await wait_for_lock_waiter(pipeline, deleting)
    pausing.release.set()
    building_id = await asyncio.wait_for(starting, timeout=MOMENT_SECONDS)
    await asyncio.wait_for(deleting, timeout=MOMENT_SECONDS)
    # 삭제는 잠그지 않은 지식베이스의 `pending`을 지우지 않고 색인 작업을 남긴다.
    await _work(pipeline, ScriptedFolder())

    assert await _status_and_state(pipeline, joining_id, building_id, document_id) == (
        IndexVersionStatus.CURRENT,
        None,
    )


async def test_삭제가_커밋하기_전에_재색인이_쓴_대기를_색인_작업이_걷는다(
    pipeline: Pipeline,
) -> None:
    document_id = await ingest_and_index(pipeline, _docx("휴가"), "휴가.docx")
    other = await pipeline.add_group("영업")
    joining, _ = await pipeline.add_knowledge_base("인사", other)
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    deleting = asyncio.create_task(delete_document(pausing, "휴가.docx", source_name=None, now=NOW))
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)

    # 삭제는 "인사"를 잠그지 않았고, 재색인은 커밋 전의 문서를 살아 있는 것으로 읽는다.
    await _join(pipeline.unit_of_work, joining.id, pipeline.group.id)
    starting = asyncio.create_task(_reindex(pipeline, joining.id))
    await wait_for_lock_waiter(pipeline, starting)
    pausing.release.set()
    await asyncio.wait_for(deleting, timeout=MOMENT_SECONDS)
    building_id = await asyncio.wait_for(starting, timeout=MOMENT_SECONDS)
    assert await _status_and_state(pipeline, joining.id, building_id, document_id) == (
        IndexVersionStatus.BUILDING,
        IndexStateStatus.PENDING,
    )
    await _work(pipeline, ScriptedFolder())

    assert await _status_and_state(pipeline, joining.id, building_id, document_id) == (
        IndexVersionStatus.CURRENT,
        None,
    )


async def _embedding_unavailable() -> None:
    raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "시험용 일시 실패")


async def test_색인_작업은_문서의_그룹이_든_지식베이스의_대기를_남긴다(
    pipeline: Pipeline,
) -> None:
    await pipeline.ingest(_docx("휴가"), "휴가.docx")
    indexing = await pipeline.claim()
    building_id = await _reindex(pipeline, pipeline.knowledge_base.id)
    failing = pipeline.deps(
        embedder_for=interrupting_embedder_for(pipeline.pool, _embedding_unavailable)
    )

    with pytest.raises(TransientFailure, match="시험용 일시 실패"):
        await index_document(failing, indexing)

    assert await _status_and_state(
        pipeline, pipeline.knowledge_base.id, building_id, indexing.index_document_id
    ) == (IndexVersionStatus.BUILDING, IndexStateStatus.PENDING)


async def test_남은_대기를_치우려는_사이에_문서의_그룹이_들어오면_대기를_남긴다(
    pipeline: Pipeline,
) -> None:
    stranded = await _strand_by_reupload(pipeline)
    reconciling = await pipeline.claim()
    assert reconciling.kind is JobKind.RECONCILE_KNOWLEDGE_BASE
    await process_job(pipeline.deps(), reconciling)
    indexing = await pipeline.claim()
    assert indexing.index_document_id == stranded.document_id
    pausing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    joining = asyncio.create_task(_join(pausing, stranded.knowledge_base_id, stranded.new.id))
    await asyncio.wait_for(pausing.paused.wait(), timeout=MOMENT_SECONDS)
    failing = pipeline.deps(
        embedder_for=interrupting_embedder_for(pipeline.pool, _embedding_unavailable)
    )

    running = asyncio.create_task(index_document(failing, indexing))
    await wait_for_lock_waiter(pipeline, running)
    pausing.release.set()
    await asyncio.wait_for(joining, timeout=MOMENT_SECONDS)
    with pytest.raises(TransientFailure, match="시험용 일시 실패"):
        await asyncio.wait_for(running, timeout=MOMENT_SECONDS)

    assert await _status_and_state(
        pipeline, stranded.knowledge_base_id, stranded.building_id, stranded.document_id
    ) == (IndexVersionStatus.BUILDING, IndexStateStatus.PENDING)
