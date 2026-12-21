"""읽기 도구가 쓰는 조회(티켓 09): 지식베이스의 문서 수, 문서의 판별 조각 수, 원천과 그룹의
식별자 조회."""

from dataclasses import replace

from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import (
    NOW,
    make_document,
    make_index_version,
    make_knowledge_base,
    seed_source_and_group,
)

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.entities import (
    BlockKind,
    Chunk,
    ChunkLocation,
    Document,
    DocumentStatus,
    Group,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
    Source,
    SourceKind,
)
from rag_engine.domain.identifiers import new_id

DIMENSIONS = 3


async def _knowledge_base(
    unit_of_work: PostgresUnitOfWork, name: str, *groups: Group
) -> tuple[KnowledgeBase, IndexVersion]:
    knowledge_base = replace(make_knowledge_base(name), embedding_dimensions=DIMENSIONS)
    version = replace(
        make_index_version(knowledge_base, IndexVersionStatus.CURRENT),
        embedding_dimensions=DIMENSIONS,
    )
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_knowledge_base(knowledge_base)
        for group in groups:
            await transaction.catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
        await transaction.catalog.add_index_version(version)
        await transaction.index.create_version_index(version)
    return knowledge_base, version


async def _add(
    unit_of_work: PostgresUnitOfWork, source: Source, group: Group, key: str, **overrides: object
) -> Document:
    document = make_document(source, group, key=key, **overrides)
    async with unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
    return document


async def test_지식베이스의_문서_수는_그_그룹_집합의_지워지지_않은_문서만_센다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    other = Group(new_id(), "다른", "")
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_group(other)
    knowledge_base, _ = await _knowledge_base(unit_of_work, "한쪽", group)
    empty, _ = await _knowledge_base(unit_of_work, "빈", other)
    await _add(unit_of_work, source, group, "하나.docx")
    await _add(unit_of_work, source, group, "둘.docx", status=DocumentStatus.PARSED)
    await _add(unit_of_work, source, group, "지움.docx", deleted_at=NOW)
    await _add(unit_of_work, source, other, "다른.docx")

    async with unit_of_work.begin() as transaction:
        counts = [
            await transaction.documents.count_live_documents(knowledge_base.id),
            await transaction.documents.count_live_documents(empty.id),
        ]

    assert counts == [2, 1]


async def test_문서의_조각_수는_버전마다_센다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    _, first = await _knowledge_base(unit_of_work, "첫째", group)
    _, second = await _knowledge_base(unit_of_work, "둘째", group)
    document = await _add(unit_of_work, source, group, "규정.docx")

    def chunk(version: IndexVersion, ordinal: int) -> Chunk:
        return Chunk(
            id=new_id(),
            document_id=document.id,
            index_version_id=version.id,
            ordinal=ordinal,
            text="글",
            token_count=1,
            location=ChunkLocation(None, (), BlockKind.PARAGRAPH, (0, 0)),
            embedding=(1.0, 0.0, 0.0),
            keyword_text="글",
            source_content_hash=document.content_hash,
            group_id=group.id,
            updated_at=NOW,
            effective_date=None,
            access_groups=(),
        )

    async with unit_of_work.begin() as transaction:
        await transaction.index.replace_chunks(
            document.id, first.id, [chunk(first, 0), chunk(first, 1), chunk(first, 2)]
        )
        await transaction.index.replace_chunks(document.id, second.id, [chunk(second, 0)])

    async with unit_of_work.begin() as transaction:
        counts = [
            await transaction.index.count_chunks(document.id, first.id),
            await transaction.index.count_chunks(document.id, second.id),
            await transaction.index.count_chunks(document.id, new_id()),
        ]

    assert counts == [3, 1, 0]


async def test_그룹마다_지워지지_않은_문서_수를_센다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    other = Group(new_id(), "다른", "")
    empty = Group(new_id(), "빈", "")
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_group(other)
        await transaction.catalog.add_group(empty)
    await _add(unit_of_work, source, group, "하나.docx")
    await _add(unit_of_work, source, group, "둘.docx")
    await _add(unit_of_work, source, group, "지움.docx", deleted_at=NOW)
    await _add(unit_of_work, source, other, "다른.docx")

    async with unit_of_work.begin() as transaction:
        counts = await transaction.documents.count_live_documents_by_group(
            [group.id, other.id, empty.id]
        )
        none = await transaction.documents.count_live_documents_by_group([])

    assert counts == {group.id: 2, other.id: 1}
    assert none == {}


async def test_그룹마다_조각_수는_색인_상태에_적힌_수를_더한다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    other = Group(new_id(), "다른", "")
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_group(other)
    _, version = await _knowledge_base(unit_of_work, "합산", group, other)
    _, elsewhere = await _knowledge_base(unit_of_work, "딴곳", group)
    first = await _add(unit_of_work, source, group, "하나.docx")
    second = await _add(unit_of_work, source, group, "둘.docx")
    deleted = await _add(unit_of_work, source, group, "지움.docx", deleted_at=NOW)
    third = await _add(unit_of_work, source, other, "다른.docx")

    def indexed(document: Document, index_version: IndexVersion, chunks: int) -> IndexState:
        return IndexState(
            document.id, index_version.id, IndexStateStatus.INDEXED, chunks, None, None, NOW
        )

    async with unit_of_work.begin() as transaction:
        for state in (
            indexed(first, version, 3),
            indexed(second, version, 4),
            indexed(deleted, version, 9),
            indexed(third, version, 5),
            indexed(first, elsewhere, 7),
        ):
            await transaction.index.save_state(state)

    async with unit_of_work.begin() as transaction:
        sums = await transaction.index.sum_chunks_by_group(version.id, [group.id, other.id])
        only_group = await transaction.index.sum_chunks_by_group(version.id, [group.id])
        none = await transaction.index.sum_chunks_by_group(version.id, [])

    assert sums == {group.id: 7, other.id: 5}
    assert only_group == {group.id: 7}
    assert none == {}


async def _deleted_source(unit_of_work: PostgresUnitOfWork) -> Source:
    """지움 표시가 선 원천. 그 원천의 문서 행은 그대로(`deleted_at`이 비어 있다) 남아 있다."""
    source = Source(new_id(), "지운 원천", SourceKind.PUSH, NOW)
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_source(source)
        await transaction.catalog.mark_source_deleted(source.id, NOW)
    return source


async def test_삭제된_원천의_문서는_지식베이스의_문서_수에_들지_않는다(
    engine: AsyncEngine,
) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    knowledge_base, _ = await _knowledge_base(unit_of_work, "원천", group)
    gone = await _deleted_source(unit_of_work)
    await _add(unit_of_work, source, group, "살아있다.docx")
    await _add(unit_of_work, gone, group, "원천이_지워졌다.docx")

    async with unit_of_work.begin() as transaction:
        count = await transaction.documents.count_live_documents(knowledge_base.id)

    assert count == 1, f"원천이 지워진 문서가 지식베이스의 문서 수에 들었다({count})"


async def test_삭제된_원천의_문서는_그룹의_문서_수에_들지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    gone = await _deleted_source(unit_of_work)
    await _add(unit_of_work, source, group, "살아있다.docx")
    await _add(unit_of_work, gone, group, "원천이_지워졌다.docx")

    async with unit_of_work.begin() as transaction:
        counts = await transaction.documents.count_live_documents_by_group([group.id])

    assert counts == {group.id: 1}, f"원천이 지워진 문서가 그룹의 수에 들었다({counts})"


async def test_삭제된_원천의_문서는_그룹의_조각_수에_들지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    _, version = await _knowledge_base(unit_of_work, "조각", group)
    gone = await _deleted_source(unit_of_work)
    alive = await _add(unit_of_work, source, group, "살아있다.docx")
    orphan = await _add(unit_of_work, gone, group, "원천이_지워졌다.docx")

    async with unit_of_work.begin() as transaction:
        for document, chunks in ((alive, 3), (orphan, 8)):
            await transaction.index.save_state(
                IndexState(
                    document.id, version.id, IndexStateStatus.INDEXED, chunks, None, None, NOW
                )
            )

    async with unit_of_work.begin() as transaction:
        sums = await transaction.index.sum_chunks_by_group(version.id, [group.id])

    assert sums == {group.id: 3}, f"원천이 지워진 문서의 조각이 그룹의 조각 수에 들었다({sums})"


async def test_조각이_하나도_없는_그룹은_조각_수의_합계에_들지_않는다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    other = Group(new_id(), "다른", "")
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_group(other)
    _, version = await _knowledge_base(unit_of_work, "빈 그룹", group, other)
    empty = await _add(unit_of_work, source, group, "비었다.docx")
    filled = await _add(unit_of_work, source, other, "있다.docx")

    async with unit_of_work.begin() as transaction:
        for document, chunks in ((empty, 0), (filled, 2)):
            await transaction.index.save_state(
                IndexState(
                    document.id, version.id, IndexStateStatus.INDEXED, chunks, None, None, NOW
                )
            )

    async with unit_of_work.begin() as transaction:
        sums = await transaction.index.sum_chunks_by_group(version.id, [group.id, other.id])

    # 포트는 조각이 없는 그룹을 맵에서 뺀다고 정한다. 문서가 있어도 조각이 0이면 0으로 담지 않는다.
    assert sums == {other.id: 2}, f"조각이 0 인 그룹이 합계에 들었다({sums})"


async def test_원천과_그룹을_식별자로_찾고_없으면_None이다(engine: AsyncEngine) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work, "인사")

    async with unit_of_work.begin() as transaction:
        found = (
            await transaction.catalog.get_source_by_id(source.id),
            await transaction.catalog.get_group_by_id(group.id),
        )
        missing = (
            await transaction.catalog.get_source_by_id(new_id()),
            await transaction.catalog.get_group_by_id(new_id()),
        )

    assert (found, missing) == ((source, group), (None, None))
