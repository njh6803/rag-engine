"""대시보드의 `failed_documents`(qdrant-search 티켓 06, 명세 "화면: 대시보드", 스토리 43, 44).

실패한 문서가 모두 몇 건이고 그 가운데 몇 건이 검색에서 빠졌는지, 까닭(오류 코드)마다 몇 건인지를
본다. 문서마다 색인 상태와 조각을 적고, 문서 하나의 조회가 내는 값(오류 코드, 한 줄)과 대시보드의
집계가 같은지 함께 본다. 실제 테스트 PostgreSQL 위에서 돈다. 실제 재색인이 적는 누락의 표는
`test_reindex_failures.py`가 함께 본다.
"""

from collections import Counter
from dataclasses import dataclass, replace
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import (
    NOW,
    make_document,
    make_index_version,
    make_knowledge_base,
    seed_source_and_group,
)

from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.admin_dashboard import (
    DashboardReport,
    FailedDocuments,
    FailureReason,
    read_dashboard,
)
from rag_engine.app.admin_queries import get_document_report, list_document_reports
from rag_engine.domain.entities import (
    BlockKind,
    Chunk,
    ChunkLocation,
    Document,
    DocumentNotice,
    DocumentStatus,
    Group,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    OverallStatus,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id

DIMENSIONS = 3
CURRENT = IndexVersionStatus.CURRENT
BUILDING = IndexVersionStatus.BUILDING


@dataclass(frozen=True)
class Doc:
    """문서 하나. `failed`는 버전의 이름(`k1`, `k2`, `k3+`)에 실패의 코드를 짝지은 것이고,
    `indexed`는 색인에 성공한 버전이며, `chunks`는 조각이 있는 버전이고, `by_model`은 모델 때문에
    빠졌다고 적힌 버전이다."""

    key: str
    group: str = "g1"
    failed: tuple[tuple[str, ErrorCode], ...] = ()
    indexed: tuple[str, ...] = ()
    chunks: tuple[str, ...] = ()
    by_model: tuple[str, ...] = ()
    read_error: ErrorCode | None = None
    deleted: bool = False


@dataclass(frozen=True)
class World:
    """g1은 k1에, g2는 k1과 k2에, g3은 현재 버전이 없는 k3에 들고 g4는 어디에도 들지 않는다."""

    unit_of_work: PostgresUnitOfWork
    engine: AsyncEngine
    ids: dict[str, UUID]


async def _world(engine: AsyncEngine, *docs: Doc) -> World:
    unit_of_work = PostgresUnitOfWork(engine)
    source, g1 = await seed_source_and_group(unit_of_work, "g1")
    groups = {"g1": g1}
    versions: dict[str, IndexVersion] = {}
    async with unit_of_work.begin() as transaction:
        for name in ("g2", "g3", "g4"):
            groups[name] = Group(new_id(), name, "")
            await transaction.catalog.add_group(groups[name])
        for name, members, status in (
            ("k1", ("g1", "g2"), CURRENT),
            ("k2", ("g2",), CURRENT),
            ("k3", ("g3",), BUILDING),
        ):
            knowledge_base = replace(make_knowledge_base(name), embedding_dimensions=DIMENSIONS)
            await transaction.catalog.add_knowledge_base(knowledge_base)
            for member in members:
                await transaction.catalog.add_group_to_knowledge_base(
                    knowledge_base.id, groups[member].id
                )
            version = replace(
                make_index_version(knowledge_base, status), embedding_dimensions=DIMENSIONS
            )
            await transaction.catalog.add_index_version(version)
            if status is CURRENT:
                await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
            versions[name if status is CURRENT else name + "+"] = version
    ids: dict[str, UUID] = {}
    misses: list[tuple[UUID, UUID, str]] = []
    for doc in docs:
        document = make_document(
            source,
            groups[doc.group],
            doc.key,
            status=DocumentStatus.PARSED if doc.read_error is None else DocumentStatus.FAILED,
            error_code=doc.read_error,
            deleted_at=NOW if doc.deleted else None,
        )
        ids[doc.key] = document.id
        async with unit_of_work.begin() as transaction:
            await transaction.documents.add(document)
            for name, code in doc.failed:
                await transaction.index.save_state(_state(document, versions[name], code))
            for name in doc.indexed:
                await transaction.index.save_state(_state(document, versions[name], None))
            for name in doc.chunks:
                await transaction.index.replace_chunks(
                    document.id, versions[name].id, [_chunk(document, versions[name])]
                )
        misses += [(document.id, versions[name].id, document.content_hash) for name in doc.by_model]
    async with engine.begin() as connection:
        for document_id, version_id, content_hash in misses:
            await connection.execute(
                sa.text(
                    "INSERT INTO reindex_misses (document_id, index_version_id, content_hash,"
                    " by_model) VALUES (:document, :version, :hash, true)"
                ),
                {"document": document_id, "version": version_id, "hash": content_hash},
            )
    return World(unit_of_work, engine, ids)


def _state(document: Document, version: IndexVersion, code: ErrorCode | None) -> IndexState:
    return IndexState(
        document_id=document.id,
        index_version_id=version.id,
        status=IndexStateStatus.INDEXED if code is None else IndexStateStatus.FAILED,
        chunk_count=0,
        built_content_hash=document.content_hash if code is None else None,
        error_code=code,
        updated_at=NOW,
    )


def _chunk(document: Document, version: IndexVersion) -> Chunk:
    return Chunk(
        id=new_id(),
        document_id=document.id,
        index_version_id=version.id,
        ordinal=0,
        text="글",
        token_count=1,
        location=ChunkLocation(
            page=None, section=(), block_kind=BlockKind.PARAGRAPH, block_range=(0, 0)
        ),
        embedding=(1.0, 2.0, 3.0),
        keyword_text="글",
        source_content_hash=document.content_hash,
        group_id=document.group_id,
        updated_at=NOW,
        effective_date=None,
        access_groups=(),
    )


async def _dashboard(world: World) -> DashboardReport:
    return await read_dashboard(world.unit_of_work, PostgresSearchTimingStore(world.engine), NOW)


async def _listed_as_failed(world: World) -> list[UUID]:
    page = await list_document_reports(
        world.unit_of_work,
        state=None,
        overall_statuses=(OverallStatus.FAILED,),
        group=None,
        source=None,
        key=None,
        limit=200,
        after=None,
    )
    return [report.document.id for report in page.reports]


EMBEDDING = ErrorCode.EMBEDDING_UNAVAILABLE
REJECTED = ErrorCode.EMBEDDING_REJECTED
PARSE = ErrorCode.PARSE_FAILED

MIXED = (
    Doc("남은 조각", failed=(("k1", EMBEDDING),), chunks=("k1",)),
    Doc("파일을 못 읽음", read_error=PARSE),
    Doc("파일을 못 읽었지만 조각 있음", read_error=PARSE, chunks=("k1",)),
    Doc("한쪽에서 빠짐", "g2", failed=(("k2", REJECTED),), indexed=("k1",), chunks=("k1",)),
    Doc(
        "두 쪽 다 실패",
        "g2",
        failed=(("k2", PARSE), ("k1", REJECTED)),
        chunks=("k1", "k2"),
    ),
    Doc("만드는 중인 버전만 있음", "g3", failed=(("k3+", REJECTED),), chunks=("k3+",)),
    Doc("지식베이스 없음", "g4", read_error=PARSE),
    Doc("성공", indexed=("k1",), chunks=("k1",)),
    Doc("지운 실패", read_error=PARSE, deleted=True),
)


async def test_문서는_한_번만_세고_두_수의_합이_실패_문서_수와_같다(engine: AsyncEngine) -> None:
    world = await _world(engine, *MIXED)

    report = await _dashboard(world)

    failed = report.failed_documents
    listed = await _listed_as_failed(world)
    assert (failed.searchable, failed.not_searchable) == (4, 3)
    assert failed.searchable + failed.not_searchable == len(listed) == report.documents.failed
    reports = [await get_document_report(world.unit_of_work, one) for one in listed]
    assert failed.not_searchable == sum(
        found.notice is DocumentNotice.NOT_SEARCHABLE for found in reports
    )
    # 까닭은 문서 화면이 보이는 코드와 같게 고른다. 두 쪽 다 실패한 문서는 지식베이스 이름이 앞선
    # k1의 코드다.
    assert {reason.error_code: reason.documents for reason in failed.reasons} == Counter(
        found.overall_error_code for found in reports
    )
    assert failed.reasons == (
        FailureReason(REJECTED, 3),
        FailureReason(PARSE, 3),
        FailureReason(EMBEDDING, 1),
    )
    assert (failed.other_reasons, failed.other_documents) == (0, 0)


async def test_실패가_없으면_모두_0이고_모델_때문이라고_하지_않는다(engine: AsyncEngine) -> None:
    world = await _world(engine, Doc("성공", indexed=("k1",), chunks=("k1",)))

    assert (await _dashboard(world)).failed_documents == FailedDocuments(
        searchable=0,
        not_searchable=0,
        not_searchable_all_by_model=False,
        reasons=(),
        other_reasons=0,
        other_documents=0,
    )


async def test_빠진_문서가_모두_모델_때문일_때만_모델_때문이라고_한다(engine: AsyncEngine) -> None:
    world = await _world(
        engine,
        Doc("모델 1", failed=(("k1", REJECTED),), by_model=("k1",)),
        Doc(
            "모델 2",
            "g2",
            failed=(("k2", REJECTED),),
            indexed=("k1",),
            chunks=("k1",),
            by_model=("k2",),
        ),
        # 검색되는 문서는 모델 때문인지를 따지지 않는다.
        Doc("남은 조각", failed=(("k1", EMBEDDING),), chunks=("k1",)),
    )

    assert (await _dashboard(world)).failed_documents.not_searchable_all_by_model

    async with engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE documents SET content_hash = 'b' WHERE key = '모델 1'")
        )
    assert not (await _dashboard(world)).failed_documents.not_searchable_all_by_model


async def test_빠진_곳_가운데_하나라도_모델_때문이_아니면_모델_때문이라고_하지_않는다(
    engine: AsyncEngine,
) -> None:
    world = await _world(
        engine,
        Doc(
            "한쪽만 모델",
            "g2",
            failed=(("k1", REJECTED), ("k2", REJECTED)),
            by_model=("k2",),
        ),
    )

    failed = (await _dashboard(world)).failed_documents

    assert (failed.not_searchable, failed.not_searchable_all_by_model) == (1, False)


async def test_까닭은_많은_것부터_다섯까지_내고_나머지는_가짓수와_문서_수로_묶는다(
    engine: AsyncEngine,
) -> None:
    counts = {
        ErrorCode.PARSE_FAILED: 1,
        ErrorCode.EMBEDDING_REJECTED: 3,
        ErrorCode.EMBEDDING_UNAVAILABLE: 4,
        ErrorCode.EMBEDDING_DIMENSION_MISMATCH: 2,
        ErrorCode.SOURCE_CHANGED: 2,
        ErrorCode.PARSE_TIMEOUT: 1,
        ErrorCode.INTERNAL_ERROR: 1,
    }
    world = await _world(
        engine,
        *(
            Doc(f"{code} {number}", read_error=code)
            for code, count in counts.items()
            for number in range(count)
        ),
    )

    failed = (await _dashboard(world)).failed_documents

    # 수가 같으면 코드 이름의 차례다.
    assert failed.reasons == (
        FailureReason(ErrorCode.EMBEDDING_UNAVAILABLE, 4),
        FailureReason(ErrorCode.EMBEDDING_REJECTED, 3),
        FailureReason(ErrorCode.EMBEDDING_DIMENSION_MISMATCH, 2),
        FailureReason(ErrorCode.SOURCE_CHANGED, 2),
        FailureReason(ErrorCode.INTERNAL_ERROR, 1),
    )
    assert (failed.other_reasons, failed.other_documents) == (2, 2)
