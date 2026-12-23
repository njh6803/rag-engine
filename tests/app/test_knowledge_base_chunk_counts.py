"""조각 수를 색인 상태에 적힌 수의 합으로 센다(group-kb 명세 "관리 API"의 끝, 티켓 06).

지식베이스의 `chunk_count`, 그룹마다의 `chunk_count`, 대시보드의 `chunks`가 모두 "현재 버전에서 그
지식베이스에 든 그룹의 문서가 가진 조각 수의 합"이다. 조각 표를 세지 않으므로, 그룹을 지식베이스에서
빼 낸 직후 아직 비우지 못한 조각이 수에 섞이지 않는다. 실제 테스트 PostgreSQL 위에서 돈다.
"""

from dataclasses import replace
from datetime import timedelta

import sqlalchemy as sa
from tests.records import NOW, make_document, make_index_version
from tests.support.pipeline import Pipeline
from tests.support.reconcile_world import write_chunks

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.app.admin_dashboard import read_dashboard
from rag_engine.app.admin_knowledge_bases import (
    KnowledgeBaseReport,
    get_knowledge_base_detail,
    list_knowledge_base_reports,
)
from rag_engine.domain.entities import (
    Group,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
)


async def _indexed_document(
    pipeline: Pipeline, group: Group, key: str, version: IndexVersion, chunks: int
) -> None:
    """색인을 마친 문서 하나. 색인 상태의 조각 수와 조각 표의 행 수를 같게 쓴다."""
    document = replace(make_document(pipeline.source, group, key=key))
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
        await transaction.index.save_state(
            IndexState(
                document_id=document.id,
                index_version_id=version.id,
                status=IndexStateStatus.INDEXED,
                chunk_count=chunks,
                built_content_hash=document.content_hash,
                error_code=None,
                updated_at=NOW,
            )
        )
    await write_chunks(pipeline, document, version, chunks)


async def _report(pipeline: Pipeline, name: str) -> KnowledgeBaseReport:
    reports = await list_knowledge_base_reports(pipeline.unit_of_work, compute_index_elements)
    (found,) = (report for report in reports if report.knowledge_base.name == name)
    return found


async def _chunk_rows(pipeline: Pipeline, version: IndexVersion) -> int:
    async with pipeline.engine.connect() as connection:
        count = await connection.scalar(
            sa.text("SELECT count(*) FROM chunks WHERE index_version_id = :version"),
            {"version": version.id},
        )
    return int(count or 0)


async def test_조각_수는_색인_상태에_적힌_수의_합이고_조각_표의_행_수와_같다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")
    _, version = await pipeline.add_knowledge_base("a", team)
    await _indexed_document(pipeline, team, "하나.docx", version, 3)
    await _indexed_document(pipeline, team, "둘.docx", version, 4)

    report = await _report(pipeline, "a")

    assert report.chunk_count == 7
    assert report.chunk_count == await _chunk_rows(pipeline, version)


async def test_그룹마다_문서_수와_조각_수를_낸다(pipeline: Pipeline) -> None:
    first = await pipeline.add_group("팀A")
    second = await pipeline.add_group("팀B")
    _, version = await pipeline.add_knowledge_base("a", first, second)
    await _indexed_document(pipeline, first, "하나.docx", version, 3)
    await _indexed_document(pipeline, second, "둘.docx", version, 5)
    await _indexed_document(pipeline, second, "셋.docx", version, 2)

    report = await _report(pipeline, "a")

    lines = {line.group.name: (line.document_count, line.chunk_count) for line in report.groups}
    assert lines == {"팀A": (1, 3), "팀B": (2, 7)}
    assert report.chunk_count == 10


async def test_그룹을_뺀_직후에는_아직_비우지_못한_조각이_수에_섞이지_않는다(
    pipeline: Pipeline,
) -> None:
    kept = await pipeline.add_group("남는 그룹")
    removed = await pipeline.add_group("빠진 그룹")
    knowledge_base, version = await pipeline.add_knowledge_base("a", kept, removed)
    await _indexed_document(pipeline, kept, "하나.docx", version, 3)
    await _indexed_document(pipeline, removed, "둘.docx", version, 5)
    async with pipeline.engine.begin() as connection:
        # 소속은 이미 빠졌고 맞추기 작업이 조각을 비우기 전의 모양이다.
        await connection.execute(
            sa.text(
                "DELETE FROM knowledge_base_groups"
                " WHERE knowledge_base_id = :knowledge_base AND group_id = :group"
            ),
            {"knowledge_base": knowledge_base.id, "group": removed.id},
        )

    report = await _report(pipeline, "a")

    assert [line.group.name for line in report.groups] == ["남는 그룹"]
    assert report.chunk_count == 3
    assert await _chunk_rows(pipeline, version) == 8


async def test_지운_문서의_조각은_수에_세지_않는다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    _, version = await pipeline.add_knowledge_base("a", team)
    await _indexed_document(pipeline, team, "하나.docx", version, 3)
    await _indexed_document(pipeline, team, "둘.docx", version, 4)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE documents SET deleted_at = :now WHERE key = :key"),
            {"now": NOW + timedelta(days=1), "key": "둘.docx"},
        )

    report = await _report(pipeline, "a")

    assert report.chunk_count == 3
    (line,) = report.groups
    assert (line.document_count, line.chunk_count) == (1, 3)


async def test_만드는_중인_버전의_조각은_세지_않는다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    knowledge_base, version = await pipeline.add_knowledge_base("a", team)
    await _indexed_document(pipeline, team, "하나.docx", version, 3)
    building = make_index_version(knowledge_base, IndexVersionStatus.BUILDING)
    building = replace(building, embedding_dimensions=version.embedding_dimensions)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(building)
        await transaction.index.create_version_index(building)
    await _indexed_document(pipeline, team, "둘.docx", building, 9)

    report = await _report(pipeline, "a")

    assert report.chunk_count == 3


async def test_지식베이스_하나의_상세도_같은_수를_낸다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    knowledge_base, version = await pipeline.add_knowledge_base("a", team)
    await _indexed_document(pipeline, team, "하나.docx", version, 6)

    detail = await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, knowledge_base.id
    )

    assert detail.report.chunk_count == 6
    (line,) = detail.report.groups
    assert (line.document_count, line.chunk_count) == (1, 6)


async def test_대시보드의_조각_수는_지식베이스마다의_조각_수를_더한_값이다(
    pipeline: Pipeline,
) -> None:
    first = await pipeline.add_group("팀A")
    second = await pipeline.add_group("팀B")
    _, first_version = await pipeline.add_knowledge_base("a", first)
    _, second_version = await pipeline.add_knowledge_base("b", second)
    await _indexed_document(pipeline, first, "하나.docx", first_version, 3)
    await _indexed_document(pipeline, second, "둘.docx", second_version, 5)

    dashboard = await read_dashboard(
        pipeline.unit_of_work, PostgresSearchTimingStore(pipeline.engine), NOW
    )

    assert dashboard.chunks == 8
