"""문서의 상태 아래 한 줄(`notice`)과 지식베이스마다의 `old_settings`
(qdrant-search 티켓 05, 명세 "문서의 상태와 한 줄", "화면: 문서 목록과 문서 화면").

문서마다 색인 상태와 조각(지금 설정의 것, 옛 설정의 것)을 적고, 문서 하나의 조회와 상태로 거른
문서 목록이 같은 상태와 같은 한 줄을 내는지 한 표로 본다. 선례는 `test_overall_status.py`다. 티켓
17이 이 표에 표시와 까닭이 든 줄을 더한다. 색인 상태의 조각 수는 모두 0으로 적어, 조각이 있는지와
옛 설정의 것인지를 조각 표에서 읽는지를 함께 본다. 실제 테스트 PostgreSQL 위에서 돈다.

`missing_by_model`과, 다시 수집이 성공하면 한 줄이 사라지는 것은 재색인을 실제로 돌리는
`test_reindex_misses.py`(검색되지 않던 문서)와 `test_reindex_failures.py`(옛 설정의 문서)가 본다.
"""

from dataclasses import dataclass, replace
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import (
    NOW,
    make_document,
    make_index_version,
    make_knowledge_base,
    seed_source_and_group,
)

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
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
    SkipReason,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id

DIMENSIONS = 3
INDEXED = IndexStateStatus.INDEXED
PENDING = IndexStateStatus.PENDING
FAILED = IndexStateStatus.FAILED
NEW = False
OLD = True


@dataclass(frozen=True)
class Case:
    """문서 하나. `states`는 버전의 이름(`k1`, `k1+`, `k2`)에 색인 상태를, `chunks`는 버전의 이름에
    옛 설정의 조각인지를 짝지은 것이다. `k1+`는 첫째 지식베이스의 만드는 중인 버전이다."""

    key: str
    group: str
    expected: OverallStatus
    notice: DocumentNotice | None
    status: DocumentStatus = DocumentStatus.PARSED
    states: tuple[tuple[str, IndexStateStatus], ...] = ()
    chunks: tuple[tuple[str, bool], ...] = ()
    deleted: bool = False


CASES = (
    Case(
        "성공", "g1", OverallStatus.INDEXED, None, states=(("k1", INDEXED),), chunks=(("k1", NEW),)
    ),
    Case(
        "성공인데 옛 설정의 조각",
        "g1",
        OverallStatus.INDEXED,
        DocumentNotice.OLD_SETTINGS,
        states=(("k1", INDEXED),),
        chunks=(("k1", OLD),),
    ),
    # 실패한 문서의 다시 수집을 맡으면 앞의 색인 상태가 지워진다. 조각 표의 옛 설정 조각은 남는다.
    Case(
        "다시 수집 대기 옛 설정",
        "g1",
        OverallStatus.WAITING,
        DocumentNotice.OLD_SETTINGS,
        status=DocumentStatus.RECEIVED,
        chunks=(("k1", OLD),),
    ),
    Case(
        "수집 중 옛 설정",
        "g1",
        OverallStatus.INGESTING,
        DocumentNotice.OLD_SETTINGS,
        states=(("k1", PENDING),),
        chunks=(("k1", OLD),),
    ),
    Case(
        "수집 중 지금 설정",
        "g1",
        OverallStatus.INGESTING,
        None,
        states=(("k1", PENDING),),
        chunks=(("k1", NEW),),
    ),
    Case("조각 없는 대기", "g1", OverallStatus.WAITING, None, status=DocumentStatus.RECEIVED),
    Case(
        "실패 옛 설정",
        "g1",
        OverallStatus.FAILED,
        DocumentNotice.OLD_SETTINGS,
        states=(("k1", FAILED),),
        chunks=(("k1", OLD),),
    ),
    Case(
        "실패 지금 설정의 조각",
        "g1",
        OverallStatus.FAILED,
        DocumentNotice.STILL_SEARCHABLE,
        states=(("k1", FAILED),),
        chunks=(("k1", NEW),),
    ),
    Case(
        "실패 조각 없음",
        "g1",
        OverallStatus.FAILED,
        DocumentNotice.NOT_SEARCHABLE,
        states=(("k1", FAILED),),
    ),
    Case(
        "한쪽에서만 빠짐",
        "g2",
        OverallStatus.FAILED,
        DocumentNotice.NOT_SEARCHABLE,
        states=(("k1", INDEXED), ("k2", FAILED)),
        chunks=(("k1", NEW),),
    ),
    Case(
        "한쪽은 옛 설정이고 한쪽은 빠짐",
        "g2",
        OverallStatus.FAILED,
        DocumentNotice.NOT_SEARCHABLE,
        states=(("k1", FAILED), ("k2", FAILED)),
        chunks=(("k1", OLD),),
    ),
    Case(
        "두 쪽 다 남고 한쪽이 옛 설정",
        "g2",
        OverallStatus.FAILED,
        DocumentNotice.OLD_SETTINGS,
        states=(("k1", FAILED), ("k2", FAILED)),
        chunks=(("k1", NEW), ("k2", OLD)),
    ),
    Case(
        "두 쪽 다 지금 조각이 남은 실패",
        "g2",
        OverallStatus.FAILED,
        DocumentNotice.STILL_SEARCHABLE,
        states=(("k1", FAILED), ("k2", FAILED)),
        chunks=(("k1", NEW), ("k2", NEW)),
    ),
    Case(
        "파일을 못 읽었지만 조각이 남음",
        "g1",
        OverallStatus.FAILED,
        DocumentNotice.STILL_SEARCHABLE,
        status=DocumentStatus.FAILED,
        chunks=(("k1", NEW),),
    ),
    Case(
        "파일을 못 읽고 조각 없음",
        "g1",
        OverallStatus.FAILED,
        DocumentNotice.NOT_SEARCHABLE,
        status=DocumentStatus.FAILED,
    ),
    Case(
        "지식베이스 없는 실패",
        "g4",
        OverallStatus.FAILED,
        DocumentNotice.NOT_SEARCHABLE,
        status=DocumentStatus.FAILED,
    ),
    Case("지식베이스 없음", "g4", OverallStatus.NO_KNOWLEDGE_BASE, None),
    # 만드는 중인 버전의 조각은 검색이 보지 않는다.
    Case(
        "만드는 중인 버전만 옛 설정",
        "g1",
        OverallStatus.INDEXED,
        None,
        states=(("k1", INDEXED), ("k1+", FAILED)),
        chunks=(("k1", NEW), ("k1+", OLD)),
    ),
    Case(
        "만드는 중인 버전만 조각 없음",
        "g1",
        OverallStatus.INDEXED,
        None,
        states=(("k1", INDEXED), ("k1+", FAILED)),
        chunks=(("k1", NEW),),
    ),
    Case("건너뜀", "g1", OverallStatus.SKIPPED, None, status=DocumentStatus.SKIPPED),
    Case("지움", "g1", OverallStatus.DELETED, None, deleted=True),
)


async def _seed(engine: AsyncEngine) -> tuple[PostgresUnitOfWork, dict[str, UUID]]:
    unit_of_work = PostgresUnitOfWork(engine)
    source, g1 = await seed_source_and_group(unit_of_work, "g1")
    groups = {"g1": g1}
    versions: dict[str, IndexVersion] = {}
    async with unit_of_work.begin() as transaction:
        for name in ("g2", "g4"):
            groups[name] = Group(new_id(), name, "")
            await transaction.catalog.add_group(groups[name])
        # k1: g1과 g2, 현재 버전과 만드는 중인 버전. k2: g2, 현재 버전. g4는 어느 것에도 없다.
        for name, members, live in (
            ("k1", ("g1", "g2"), (IndexVersionStatus.CURRENT, IndexVersionStatus.BUILDING)),
            ("k2", ("g2",), (IndexVersionStatus.CURRENT,)),
        ):
            knowledge_base = replace(make_knowledge_base(name), embedding_dimensions=DIMENSIONS)
            await transaction.catalog.add_knowledge_base(knowledge_base)
            for member in members:
                await transaction.catalog.add_group_to_knowledge_base(
                    knowledge_base.id, groups[member].id
                )
            for status in live:
                version = replace(
                    make_index_version(knowledge_base, status), embedding_dimensions=DIMENSIONS
                )
                await transaction.catalog.add_index_version(version)
                if status is IndexVersionStatus.CURRENT:
                    await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
                versions[name if status is IndexVersionStatus.CURRENT else name + "+"] = version
    ids: dict[str, UUID] = {}
    old_chunks: list[tuple[UUID, UUID]] = []
    for case in CASES:
        document = make_document(
            source,
            groups[case.group],
            case.key,
            status=case.status,
            error_code=ErrorCode.PARSE_FAILED if case.status is DocumentStatus.FAILED else None,
            deleted_at=NOW if case.deleted else None,
            skip_reason=SkipReason.NO_TEXT if case.status is DocumentStatus.SKIPPED else None,
        )
        ids[case.key] = document.id
        async with unit_of_work.begin() as transaction:
            await transaction.documents.add(document)
            for name, state in case.states:
                await transaction.index.save_state(_state(document, versions[name], state))
            for name, old in case.chunks:
                version = versions[name]
                await transaction.index.replace_chunks(
                    document.id, version.id, [_chunk(document, version)]
                )
                if old:
                    old_chunks.append((document.id, version.id))
    async with engine.begin() as connection:
        for document_id, version_id in old_chunks:
            await connection.execute(
                sa.text(
                    "UPDATE chunks SET old_settings = true"
                    " WHERE document_id = :document AND index_version_id = :version"
                ),
                {"document": document_id, "version": version_id},
            )
    return unit_of_work, ids


def _state(document: Document, version: IndexVersion, status: IndexStateStatus) -> IndexState:
    return IndexState(
        document_id=document.id,
        index_version_id=version.id,
        status=status,
        chunk_count=0,
        built_content_hash=document.content_hash if status is INDEXED else None,
        error_code=ErrorCode.EMBEDDING_UNAVAILABLE if status is FAILED else None,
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


async def test_문서_조회는_표의_상태와_한_줄을_낸다(engine: AsyncEngine) -> None:
    unit_of_work, ids = await _seed(engine)

    reports = {case.key: await get_document_report(unit_of_work, ids[case.key]) for case in CASES}

    assert {key: (report.overall_status, report.notice) for key, report in reports.items()} == {
        case.key: (case.expected, case.notice) for case in CASES
    }


@pytest.mark.parametrize("status", list(OverallStatus))
async def test_상태로_거른_목록은_문서마다_같은_한_줄을_낸다(
    engine: AsyncEngine, status: OverallStatus
) -> None:
    unit_of_work, _ = await _seed(engine)

    page = await list_document_reports(
        unit_of_work,
        state=None,
        overall_statuses=(status,),
        group=None,
        source=None,
        key=None,
        limit=50,
        after=None,
    )

    assert {report.document.key: report.notice for report in page.reports} == {
        case.key: case.notice for case in CASES if case.expected is status
    }


async def test_지식베이스마다_옛_설정의_조각인지를_낸다(engine: AsyncEngine) -> None:
    unit_of_work, ids = await _seed(engine)

    report = await get_document_report(unit_of_work, ids["두 쪽 다 남고 한쪽이 옛 설정"])

    assert [
        (index.knowledge_base, index.version, index.chunk_count, index.old_settings)
        for index in report.indexes
    ] == [
        ("k1", IndexVersionStatus.CURRENT, 1, False),
        ("k1", IndexVersionStatus.BUILDING, 0, False),
        ("k2", IndexVersionStatus.CURRENT, 1, True),
    ]


# 첫째 지식베이스의 모델만 바뀌면 그 현재 버전은 질의를 임베딩하지 못할 수 있다. 그 지식베이스에
# 기대는 "검색 중", "검색은 그대로"는 빠지고, 조각이 없어 "검색되지 않습니다"인 것은 남는다. 여기
# 없는 문서는 `CASES`의 한 줄 그대로다.
NOTICE_AFTER_K1_MODEL_CHANGE: dict[str, DocumentNotice | None] = {
    "성공인데 옛 설정의 조각": None,
    "다시 수집 대기 옛 설정": None,
    "수집 중 옛 설정": None,
    "실패 옛 설정": None,
    "실패 지금 설정의 조각": None,
    "두 쪽 다 지금 조각이 남은 실패": None,
    "파일을 못 읽었지만 조각이 남음": None,
}


@pytest.mark.parametrize("change", ["embedding_model = 'other-model'", "embedding_dimensions = 4"])
async def test_모델이_바뀐_지식베이스에_기대는_검색된다는_한_줄은_내지_않는다(
    engine: AsyncEngine, change: str
) -> None:
    unit_of_work, ids = await _seed(engine)
    async with engine.begin() as connection:
        await connection.execute(sa.text(f"UPDATE knowledge_bases SET {change} WHERE name = 'k1'"))

    reports = {case.key: await get_document_report(unit_of_work, ids[case.key]) for case in CASES}

    assert {key: report.notice for key, report in reports.items()} == {
        case.key: NOTICE_AFTER_K1_MODEL_CHANGE.get(case.key, case.notice) for case in CASES
    }
    # 한쪽 지식베이스만 바뀌었고, 만드는 중인 버전은 검색이 보지 않으므로 표시하지 않는다.
    assert [
        (index.knowledge_base, index.version, index.model_changed)
        for index in reports["두 쪽 다 남고 한쪽이 옛 설정"].indexes
    ] == [
        ("k1", IndexVersionStatus.CURRENT, True),
        ("k1", IndexVersionStatus.BUILDING, False),
        ("k2", IndexVersionStatus.CURRENT, False),
    ]
