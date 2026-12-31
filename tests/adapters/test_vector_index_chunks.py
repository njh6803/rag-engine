"""`VectorIndex`와 `DocumentStore`의 07 몫(명세 "데이터 모델과 스키마", "검색 흐름").

조각 쓰기는 그 (문서, 버전)의 옛 조각을 지우고 새 조각을 넣는다. 색인 상태와 파싱 결과는 덮어쓴다.
조각을 삭제 보관함으로 옮기고 되돌리는 것과 검색 사본에 넣을 조각을 읽는 것도 여기서 본다.
"""

from dataclasses import replace
from datetime import timedelta
from uuid import UUID

import psycopg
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
    Block,
    BlockKind,
    Chunk,
    ChunkLocation,
    Document,
    DocumentContent,
    Group,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    Source,
)
from rag_engine.domain.identifiers import new_id

DIMENSIONS = 3


class _World:
    def __init__(
        self,
        unit_of_work: PostgresUnitOfWork,
        source: Source,
        group: Group,
        version: IndexVersion,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.source = source
        self.group = group
        self.version = version

    async def document(self, key: str = "규정.docx", **overrides: object) -> Document:
        document = make_document(self.source, self.group, key=key, **overrides)
        async with self.unit_of_work.begin() as transaction:
            await transaction.documents.add(document)
        return document

    def chunk(
        self,
        document: Document,
        ordinal: int,
        text: str,
        vector: tuple[float, ...],
        keywords: str,
        *,
        version: IndexVersion | None = None,
    ) -> Chunk:
        return Chunk(
            id=new_id(),
            document_id=document.id,
            index_version_id=(version or self.version).id,
            ordinal=ordinal,
            text=text,
            token_count=3,
            location=ChunkLocation(
                page=None, section=("제1조",), block_kind=BlockKind.PARAGRAPH, block_range=(0, 0)
            ),
            embedding=vector,
            keyword_text=keywords,
            source_content_hash=document.content_hash,
            group_id=document.group_id,
            updated_at=document.updated_at,
            effective_date=None,
            access_groups=(),
        )

    async def write(self, document: Document, *chunks: Chunk) -> None:
        async with self.unit_of_work.begin() as transaction:
            await transaction.index.replace_chunks(document.id, self.version.id, chunks)


async def _world(engine: AsyncEngine) -> _World:
    unit_of_work = PostgresUnitOfWork(engine)
    source, group = await seed_source_and_group(unit_of_work)
    knowledge_base = replace(make_knowledge_base(), embedding_dimensions=DIMENSIONS)
    version = replace(
        make_index_version(knowledge_base, IndexVersionStatus.CURRENT),
        embedding_dimensions=DIMENSIONS,
    )
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_knowledge_base(knowledge_base)
        await transaction.catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
        await transaction.catalog.add_index_version(version)
        await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
    return _World(unit_of_work, source, group, version)


def _count(database_url: str, document_id: UUID) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT count(*) FROM chunks WHERE document_id = %s", [document_id]
        ).fetchone()
    assert row is not None
    return row[0]


def _texts(database_url: str, document_id: UUID) -> list[str]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT text FROM chunks WHERE document_id = %s ORDER BY text", [document_id]
        ).fetchall()
    return [text for (text,) in rows]


async def test_조각을_쓰면_옛_조각이_지워지고_새_조각만_남는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    document = await world.document()
    await world.write(
        document,
        world.chunk(document, 0, "옛 글", (1.0, 0.0, 0.0), "옛"),
        world.chunk(document, 1, "옛 글 둘", (0.0, 1.0, 0.0), "옛"),
    )

    await world.write(document, world.chunk(document, 0, "새 글", (0.0, 0.0, 1.0), "새"))

    assert _texts(empty_database_url, document.id) == ["새 글"]


async def test_버전을_정해_지우면_그_버전의_조각만_지우고_정하지_않으면_모든_버전의_조각을_지운다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    building = replace(world.version, id=new_id(), status=IndexVersionStatus.BUILDING)
    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(building)
    document = await world.document()
    async with world.unit_of_work.begin() as transaction:
        await transaction.index.replace_chunks(
            document.id,
            world.version.id,
            [world.chunk(document, 0, "현재 글", (1.0, 0.0, 0.0), "현재")],
        )
        await transaction.index.replace_chunks(
            document.id,
            building.id,
            [world.chunk(document, 0, "건설 글", (0.0, 1.0, 0.0), "건설", version=building)],
        )

    async with world.unit_of_work.begin() as transaction:
        await transaction.index.delete_chunks(document.id, building.id)
    after_one_version = _count(empty_database_url, document.id)
    async with world.unit_of_work.begin() as transaction:
        await transaction.index.delete_chunks(document.id, None)

    assert [after_one_version, _count(empty_database_url, document.id)] == [1, 0]


async def test_다른_문서의_조각은_건드리지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    first = await world.document("가.docx")
    second = await world.document("나.docx")
    await world.write(first, world.chunk(first, 0, "가 글", (1.0, 0.0, 0.0), "가"))

    await world.write(second, world.chunk(second, 0, "나 글", (0.0, 1.0, 0.0), "나"))

    assert (_count(empty_database_url, first.id), _count(empty_database_url, second.id)) == (1, 1)


async def test_바인딩_매개변수_상한을_넘는_수의_조각도_한_번에_바꾼다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    # 조각 하나가 바인딩 값을 열넷쯤 쓰고 한 문장은 65535개까지만 받는다. 그 수를 넘는 조각이다.
    world = await _world(engine)
    document = await world.document()
    chunks = [
        world.chunk(document, n, f"글 {n}", (1.0, float(n % 7), 0.0), "공통") for n in range(5000)
    ]

    await world.write(document, *chunks)

    assert _count(empty_database_url, document.id) == 5000


async def test_색인_상태를_쓰면_다시_읽히고_다시_쓰면_덮는다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    document = await world.document()
    pending = IndexState(
        document.id, world.version.id, IndexStateStatus.PENDING, 0, None, None, NOW
    )
    indexed = replace(
        pending,
        status=IndexStateStatus.INDEXED,
        chunk_count=2,
        built_content_hash=document.content_hash,
        updated_at=NOW + timedelta(seconds=5),
    )

    async with world.unit_of_work.begin() as transaction:
        await transaction.index.save_state(pending)
        first = await transaction.index.get_state(document.id, world.version.id)
        await transaction.index.save_state(indexed)
        second = await transaction.index.get_state(document.id, world.version.id)
        missing = await transaction.index.get_state(document.id, new_id())

    assert (first, second, missing) == (pending, indexed, None)


async def test_파싱_결과를_저장하면_다시_읽히고_다시_저장하면_덮는다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    document = await world.document()
    content = DocumentContent(
        document_id=document.id,
        parser_name="docx",
        parser_interface_version="1.0.0",
        parser_library_version="1.2.0",
        blocks=(
            Block(BlockKind.HEADING, "제1조", level=1, page=None, ordinal=0),
            Block(BlockKind.PARAGRAPH, "본문", level=None, page=3, ordinal=1),
        ),
        parsed_content_hash="b" * 64,
        text_hash="c" * 64,
        parsed_at=NOW,
    )
    newer = replace(content, blocks=content.blocks[:1], text_hash="d" * 64)

    async with world.unit_of_work.begin() as transaction:
        before = await transaction.documents.get_content(document.id)
        await transaction.documents.save_content(content)
        first = await transaction.documents.get_content(document.id)
        await transaction.documents.save_content(newer)
        second = await transaction.documents.get_content(document.id)

    assert (before, first, second) == (None, content, newer)


async def _with_building_version(world: _World) -> IndexVersion:
    building = replace(world.version, id=new_id(), status=IndexVersionStatus.BUILDING)
    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(building)
    return building


def _archived(database_url: str, document_id: UUID) -> list[tuple[str, object]]:
    """삭제 보관함의 (글, 보관 시각)."""
    with psycopg.connect(database_url, autocommit=True) as connection:
        return connection.execute(
            "SELECT text, archived_at FROM archived_chunks WHERE document_id = %s ORDER BY text",
            [document_id],
        ).fetchall()


async def test_조각을_보관하면_모든_버전의_조각이_검색_표에서_삭제_보관함으로_옮겨진다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    building = await _with_building_version(world)
    document = await world.document()
    other = await world.document("다른.docx")
    async with world.unit_of_work.begin() as transaction:
        await transaction.index.replace_chunks(
            document.id,
            world.version.id,
            [world.chunk(document, 0, "현재 글", (1.0, 0.0, 0.0), "현재")],
        )
        await transaction.index.replace_chunks(
            document.id,
            building.id,
            [world.chunk(document, 0, "건설 글", (0.0, 1.0, 0.0), "건설", version=building)],
        )
        await transaction.index.replace_chunks(
            other.id, world.version.id, [world.chunk(other, 0, "남는 글", (0.0, 0.0, 1.0), "남는")]
        )

    later = NOW + timedelta(hours=1)
    async with world.unit_of_work.begin() as transaction:
        await transaction.index.archive_chunks(document.id, later)

    assert _count(empty_database_url, document.id) == 0
    assert _archived(empty_database_url, document.id) == [("건설 글", later), ("현재 글", later)]
    assert _count(empty_database_url, other.id) == 1
    assert _archived(empty_database_url, other.id) == []
    assert _texts(empty_database_url, other.id) == ["남는 글"]


async def test_보관_조각을_되돌리면_대상_버전의_같은_내용_조각만_문서의_지금_복사_칸으로_돌아온다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    building = await _with_building_version(world)
    document = await world.document()
    stale = replace(
        world.chunk(document, 1, "옛 내용 글", (0.0, 1.0, 0.0), "옛"), source_content_hash="b" * 64
    )
    async with world.unit_of_work.begin() as transaction:
        await transaction.index.replace_chunks(
            document.id,
            world.version.id,
            [world.chunk(document, 0, "되돌릴 글", (1.0, 0.0, 0.0), "되돌릴"), stale],
        )
        await transaction.index.replace_chunks(
            document.id,
            building.id,
            [world.chunk(document, 0, "건설 글", (0.0, 0.0, 1.0), "건설", version=building)],
        )
        await transaction.index.archive_chunks(document.id, NOW)
    revived = replace(
        document, updated_at=NOW + timedelta(days=3), access_groups=("교육팀",), deleted_at=None
    )

    async with world.unit_of_work.begin() as transaction:
        restored = await transaction.index.restore_archived_chunks(revived, [world.version.id])

    assert restored == {world.version.id: 1}
    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT text, index_version_id, group_id, updated_at, access_groups FROM chunks"
            " WHERE document_id = %s",
            [document.id],
        ).fetchall()
    assert rows == [
        ("되돌릴 글", world.version.id, world.group.id, NOW + timedelta(days=3), ["교육팀"])
    ]
    # 검색 사본은 이 둘을 읽어 가므로, 되돌린 조각도 벡터와 낱말을 그대로 지녀야 찾힌다.
    async with world.unit_of_work.begin() as transaction:
        read = await transaction.index.list_copy_chunks(document.id, world.version.id)
    assert [(chunk.vector, chunk.words) for chunk in read] == [((1.0, 0.0, 0.0), {"되돌릴": 1})]


async def test_보관_조각을_지우면_그_문서의_보관_조각만_사라진다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    document = await world.document()
    other = await world.document("다른.docx")
    async with world.unit_of_work.begin() as transaction:
        for target, text in ((document, "지울 글"), (other, "남는 글")):
            await transaction.index.replace_chunks(
                target.id, world.version.id, [world.chunk(target, 0, text, (1.0, 0.0, 0.0), text)]
            )
            await transaction.index.archive_chunks(target.id, NOW)

    async with world.unit_of_work.begin() as transaction:
        await transaction.index.delete_archived_chunks(document.id)

    assert _archived(empty_database_url, document.id) == []
    assert _archived(empty_database_url, other.id) == [("남는 글", NOW)]


async def test_색인_상태를_모두_지우면_버전과_상관없이_그_문서의_상태_행이_사라진다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    world = await _world(engine)
    building = await _with_building_version(world)
    document = await world.document()
    other = await world.document("다른.docx")
    async with world.unit_of_work.begin() as transaction:
        for target in (document, other):
            for version in (world.version, building):
                await transaction.index.save_state(
                    IndexState(
                        document_id=target.id,
                        index_version_id=version.id,
                        status=IndexStateStatus.PENDING,
                        chunk_count=0,
                        built_content_hash=None,
                        error_code=None,
                        updated_at=NOW,
                    )
                )

    async with world.unit_of_work.begin() as transaction:
        await transaction.index.delete_states(document.id)

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT document_id FROM document_index_states ORDER BY index_version_id"
        ).fetchall()
    assert rows == [(other.id,), (other.id,)]


async def test_검색_사본에_넣을_조각은_키워드_칸의_낱말과_나온_횟수를_싣는다(
    engine: AsyncEngine,
) -> None:
    world = await _world(engine)
    document = await world.document()
    other = await world.document("다른.docx")
    # 날짜는 `to_tsvector`가 셋으로 나눠 담는다. 형태소 분석을 다시 하지 않고 칸에 담긴 그대로
    # 읽는다.
    second = world.chunk(document, 1, "둘", (0.0, 1.0, 0.0), "")
    first = world.chunk(document, 0, "하나", (1.0, 0.0, 0.0), "휴가 휴가 규정 2026-12-24")
    await world.write(document, second, first)
    await world.write(other, world.chunk(other, 0, "남", (1.0, 0.0, 0.0), "휴가"))

    async with world.unit_of_work.begin() as transaction:
        read = await transaction.index.list_copy_chunks(document.id, world.version.id)

    assert [chunk.chunk_id for chunk in read] == [first.id, second.id]
    assert read[0].words == {"휴가": 2, "규정": 1, "2026": 1, "-12": 1, "-24": 1}
    assert read[1].words == {}
    assert (read[0].document_id, read[0].group_id, read[0].updated_at, read[0].vector) == (
        document.id,
        document.group_id,
        document.updated_at,
        (1.0, 0.0, 0.0),
    )
