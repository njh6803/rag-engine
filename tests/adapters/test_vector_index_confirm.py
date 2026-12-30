"""`VectorIndex`의 확인하는 SQL과 질의의 낱말 쪼개기(qdrant-search 티켓 15, 명세 "검색 한 번의
차례").

검색 저장소에서 받은 조각의 UUID를 주면, 지금도 내도 되는 조각만 글까지 읽어 낸다. 실제 테스트
PostgreSQL에 붙인다.
"""

from dataclasses import replace
from datetime import timedelta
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

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.domain.entities import (
    BlockKind,
    Chunk,
    ChunkCheck,
    ChunkLocation,
    ConfirmedChunks,
    Document,
    Group,
    IndexVersion,
    IndexVersionStatus,
    SearchFilter,
    Source,
)
from rag_engine.domain.identifiers import new_id

DIMENSIONS = 3
# 확인이 그 버전의 조각을 모두 읽지 않는지 보는 시험의 조각 수(티켓 15, 장면 "확인하는 SQL").
MANY_CHUNKS = 20_000


class _World:
    def __init__(
        self,
        engine: AsyncEngine,
        source: Source,
        group: Group,
        version: IndexVersion,
    ) -> None:
        self.engine = engine
        self.unit_of_work = PostgresUnitOfWork(engine)
        self.source = source
        self.group = group
        self.version = version

    @property
    def knowledge_base_id(self) -> UUID:
        assert self.version.knowledge_base_id is not None
        return self.version.knowledge_base_id

    async def document(self, key: str = "규정.docx", **overrides: object) -> Document:
        document = make_document(self.source, self.group, key=key, **overrides)
        async with self.unit_of_work.begin() as transaction:
            await transaction.documents.add(document)
        return document

    async def write(
        self, document: Document, *texts: str, version: IndexVersion | None = None
    ) -> list[UUID]:
        target = (version or self.version).id
        chunks = [
            Chunk(
                id=new_id(),
                document_id=document.id,
                index_version_id=target,
                ordinal=ordinal,
                text=text,
                token_count=3,
                location=ChunkLocation(
                    page=2, section=("제1조",), block_kind=BlockKind.PARAGRAPH, block_range=(0, 1)
                ),
                embedding=(1.0, 0.0, 0.0),
                keyword_text=text,
                source_content_hash=document.content_hash,
                group_id=document.group_id,
                updated_at=document.updated_at,
                effective_date=None,
                access_groups=("인사팀",),
            )
            for ordinal, text in enumerate(texts)
        ]
        async with self.unit_of_work.begin() as transaction:
            await transaction.index.replace_chunks(document.id, target, chunks)
        return [chunk.id for chunk in chunks]

    async def confirm(
        self, *chunk_ids: UUID, search_filter: SearchFilter | None = None
    ) -> ConfirmedChunks:
        async with self.unit_of_work.begin() as transaction:
            return await transaction.index.list_confirmed_chunks(
                self.check(*chunk_ids, search_filter=search_filter)
            )

    def check(self, *chunk_ids: UUID, search_filter: SearchFilter | None = None) -> ChunkCheck:
        return ChunkCheck(
            knowledge_base_id=self.knowledge_base_id,
            index_version_id=self.version.id,
            chunk_ids=chunk_ids,
            filter=search_filter or SearchFilter(),
        )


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
        await transaction.index.create_version_index(version)
        await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
    return _World(engine, source, group, version)


async def _add_group(world: _World, name: str) -> Group:
    group = Group(new_id(), name, "")
    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group(group)
    return group


def _ids(found: ConfirmedChunks) -> set[UUID]:
    return {chunk.chunk_id for chunk in found.chunks}


async def test_확인을_지난_조각은_글과_근거_위치와_그룹_이름과_순번까지_읽힌다(
    engine: AsyncEngine,
) -> None:
    world = await _world(engine)
    document = await world.document("휴가.docx", title="휴가 규정", effective_date=NOW.date())
    first, second = await world.write(document, "첫 조각", "둘째 조각")

    found = await world.confirm(second, first)

    assert found.is_current
    by_id = {chunk.chunk_id: chunk for chunk in found.chunks}
    chunk = by_id[second]
    assert (chunk.document_id, chunk.source, chunk.key) == (document.id, "default", "휴가.docx")
    assert (chunk.title, chunk.text, chunk.ordinal) == ("휴가 규정", "둘째 조각", 1)
    assert chunk.location.page == 2
    assert chunk.location.section == ("제1조",)
    assert (chunk.group_id, chunk.group) == (world.group.id, "default")
    assert chunk.access_groups == ("인사팀",)
    assert chunk.metadata == {"부서": "기획팀"}
    assert chunk.updated_at == NOW
    assert by_id[first].ordinal == 0


async def test_받은_조각만_낸다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    first, _ = await world.write(await world.document(), "첫 조각", "둘째 조각")

    assert _ids(await world.confirm(first)) == {first}


async def test_조각_표에_없는_조각과_다른_버전의_조각은_지나지_못한다(
    engine: AsyncEngine,
) -> None:
    world = await _world(engine)
    other = replace(
        make_index_version(
            replace(make_knowledge_base(), id=world.knowledge_base_id), IndexVersionStatus.BUILDING
        ),
        embedding_dimensions=DIMENSIONS,
    )
    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(other)
        await transaction.index.create_version_index(other)
    document = await world.document()
    (mine,) = await world.write(document, "지금 버전")
    (theirs,) = await world.write(document, "만드는 중인 버전", version=other)

    assert _ids(await world.confirm(mine, theirs, new_id())) == {mine}


async def test_지식베이스에_지금_들지_않은_그룹의_조각은_지나지_못한다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    outside = await _add_group(world, "밖")
    (mine,) = await world.write(await world.document(), "안")
    (theirs,) = await world.write(await world.document("밖.docx", group_id=outside.id), "밖의 조각")

    assert _ids(await world.confirm(mine, theirs)) == {mine}

    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.remove_group_from_knowledge_base(
            world.knowledge_base_id, world.group.id
        )

    assert _ids(await world.confirm(mine, theirs)) == set()


async def test_원천이_지워진_조각은_지나지_못한다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    (chunk,) = await world.write(await world.document(), "조각")
    async with engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE sources SET deleted_at = :now WHERE id = :source"),
            {"now": NOW, "source": world.source.id},
        )

    found = await world.confirm(chunk)

    assert found.chunks == ()
    assert found.is_current


async def test_고른_그룹에_들지_않는_조각은_지나지_못하고_빈_그룹_필터는_아무것도_지나지_않는다(
    engine: AsyncEngine,
) -> None:
    world = await _world(engine)
    second_group = await _add_group(world, "총무")
    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.add_group_to_knowledge_base(
            world.knowledge_base_id, second_group.id
        )
    (first,) = await world.write(await world.document(), "첫 그룹")
    (second,) = await world.write(
        await world.document("총무.docx", group_id=second_group.id), "총무 그룹"
    )

    chosen = await world.confirm(
        first, second, search_filter=SearchFilter(group_ids=(second_group.id,))
    )
    empty = await world.confirm(first, second, search_filter=SearchFilter(group_ids=()))

    assert _ids(chosen) == {second}
    assert empty.chunks == ()


async def test_갱신일_기간은_시작을_포함하고_끝을_제외한다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    (old,) = await world.write(
        await world.document(),
        "옛",
    )
    (new,) = await world.write(
        await world.document("새.docx", updated_at=NOW + timedelta(days=1)), "새"
    )

    async def confirmed(search_filter: SearchFilter) -> set[UUID]:
        return _ids(await world.confirm(old, new, search_filter=search_filter))

    assert await confirmed(SearchFilter(updated_after=NOW)) == {old, new}
    assert await confirmed(SearchFilter(updated_after=NOW + timedelta(days=1))) == {new}
    assert await confirmed(SearchFilter(updated_before=NOW + timedelta(days=1))) == {old}
    assert await confirmed(SearchFilter(updated_before=NOW)) == set()


async def test_확인한_버전이_전환되면_받은_조각이_없어도_현재가_아니라고_읽는다(
    engine: AsyncEngine,
) -> None:
    world = await _world(engine)
    other = replace(
        make_index_version(
            replace(make_knowledge_base(), id=world.knowledge_base_id), IndexVersionStatus.BUILDING
        ),
        embedding_dimensions=DIMENSIONS,
    )
    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(other)
        await transaction.index.create_version_index(other)
    (chunk,) = await world.write(await world.document(), "조각")

    assert (await world.confirm()).is_current
    assert (await world.confirm(chunk)).is_current

    async with world.unit_of_work.begin() as transaction:
        await transaction.catalog.switch_current_version(world.knowledge_base_id, other.id)

    assert not (await world.confirm()).is_current
    assert not (await world.confirm(chunk)).is_current


async def test_조각이_많고_통계가_없어도_받은_조각만_열쇠로_찾는다(engine: AsyncEngine) -> None:
    world = await _world(engine)
    document = await world.document()
    async with engine.begin() as connection:
        # 자동 통계가 도는 것을 막아 계획을 고를 통계가 없는 상태를 지킨다.
        await connection.execute(sa.text("ALTER TABLE chunks SET (autovacuum_enabled = false)"))
    (wanted,) = await world.write(document, "찾는 조각")
    async with engine.begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
                " location, embedding, keywords, source_content_hash, group_id, updated_at,"
                " access_groups)"
                " SELECT gen_random_uuid(), document_id, index_version_id, n, text, token_count,"
                " location, embedding, keywords, source_content_hash, group_id, updated_at,"
                " access_groups FROM chunks, generate_series(1, :count) AS n WHERE id = :template"
            ),
            {"count": MANY_CHUNKS, "template": wanted},
        )
        analyzed = await connection.scalar(
            sa.text("SELECT count(*) FROM pg_stats WHERE tablename = 'chunks'")
        )
    assert analyzed == 0, "통계가 생겼으면 이 시험이 보려던 상태가 아니다"

    async with engine.connect() as connection:
        index = PostgresVectorIndex(connection)
        plans = [
            await index.explain_confirmed_chunks(world.check(wanted)),
            await index.explain_confirmed_chunks_generic(world.check(wanted)),
        ]

    for plan in plans:
        reads = [line for line in plan.splitlines() if " on chunks" in line]
        assert reads, plan
        assert all("Index Scan using pk_chunks on chunks" in line for line in reads), plan
    assert _ids(await world.confirm(wanted)) == {wanted}


async def test_질의의_낱말은_조각의_키워드_칸과_같이_쪼개고_한_번씩만_낸다(
    engine: AsyncEngine,
) -> None:
    world = await _world(engine)
    async with world.unit_of_work.begin() as transaction:
        words = await transaction.index.split_query_words(["2026-12-24", "휴가", "휴가"])
        nothing = await transaction.index.split_query_words([])
    document = await world.document()
    (chunk,) = await world.write(document, "2026-12-24 휴가 휴가")
    async with world.unit_of_work.begin() as transaction:
        (copied,) = await transaction.index.list_copy_chunks(document.id, world.version.id)

    assert copied.chunk_id == chunk
    assert sorted(words) == sorted(copied.words)
    assert len(words) == len(set(words))
    assert "2026-12-24" not in words
    assert nothing == []
