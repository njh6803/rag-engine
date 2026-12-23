"""맞추기 작업이 쓰는 세 질의(group-kb 티켓 04).

- `DocumentStore.list_document_ids_missing_state`: 그 지식베이스에 든 그룹의 지워지지 않은 문서
  가운데 살아 있는 버전(현재, 만드는 중) 어딘가에 색인 상태가 없는 문서의 ID를 ID 차례로 낸다. 색인
  상태가 `failed`로 적힌 문서는 상태가 있으므로 내지 않는다.
- `VectorIndex.has_version_index`: 그 버전의 벡터 색인이 만들어져 있는지 본다.
- `VectorIndex.delete_chunks_outside_groups`: 주어진 버전의 조각 가운데 그룹이 그 지식베이스에 들어
  있지 않은 것을 묶음씩 지운다. 다른 작업 단위가 잠근 조각은 건너뛴다.
"""

from dataclasses import replace
from uuid import UUID

import sqlalchemy as sa
from tests.records import NOW, make_index_version
from tests.support.pipeline import DIMENSIONS, Pipeline
from tests.support.reconcile_world import (
    add_document,
    chunk_count,
    save_state,
    write_chunks,
)

from rag_engine.domain.entities import IndexStateStatus, IndexVersionStatus


async def _missing(
    pipeline: Pipeline, *, after: UUID | None = None, limit: int = 100
) -> list[UUID]:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.documents.list_document_ids_missing_state(
            pipeline.knowledge_base.id, after, limit
        )


# list_document_ids_missing_state --------------------------------------------------------


async def test_색인_상태가_없는_문서의_ID를_차례로_낸다(pipeline: Pipeline) -> None:
    waiting = await add_document(pipeline, pipeline.group, "가.docx")
    built = await add_document(pipeline, pipeline.group, "나.docx")
    await save_state(pipeline, built, pipeline.version, IndexStateStatus.INDEXED)
    other = await add_document(pipeline, pipeline.group, "다.docx")

    assert await _missing(pipeline) == sorted([waiting.id, other.id])


async def test_색인_상태가_실패인_문서는_내지_않는다(pipeline: Pipeline) -> None:
    failed = await add_document(pipeline, pipeline.group, "실패.docx")
    await save_state(pipeline, failed, pipeline.version, IndexStateStatus.FAILED)
    pending = await add_document(pipeline, pipeline.group, "대기.docx")
    await save_state(pipeline, pending, pipeline.version, IndexStateStatus.PENDING)

    assert await _missing(pipeline) == []


async def test_지식베이스에_들지_않은_그룹과_지운_문서는_내지_않는다(pipeline: Pipeline) -> None:
    outside = await pipeline.add_group("밖")
    await add_document(pipeline, outside, "밖.docx")
    await add_document(pipeline, pipeline.group, "지움.docx", deleted_at=NOW)
    kept = await add_document(pipeline, pipeline.group, "남음.docx")

    assert await _missing(pipeline) == [kept.id]


async def test_다른_지식베이스의_문서는_내지_않는다(pipeline: Pipeline) -> None:
    other_group = await pipeline.add_group("다른 지식베이스의 그룹")
    await pipeline.add_knowledge_base("다른", other_group)
    await add_document(pipeline, other_group, "다른.docx")

    assert await _missing(pipeline) == []


async def test_살아_있는_버전_어딘가에_상태가_없으면_낸다(pipeline: Pipeline) -> None:
    document = await add_document(pipeline, pipeline.group, "가.docx")
    building = await pipeline.add_building_version()
    await save_state(pipeline, document, pipeline.version, IndexStateStatus.INDEXED)

    # 현재 버전에는 상태가 있어도 만드는 중인 버전에 없으면 아직 맞춰지지 않은 문서다.
    assert await _missing(pipeline) == [document.id]

    await save_state(pipeline, document, building, IndexStateStatus.INDEXED)

    assert await _missing(pipeline) == []


async def test_물러난_버전의_상태는_세지_않는다(pipeline: Pipeline) -> None:
    document = await add_document(pipeline, pipeline.group, "가.docx")
    retired = replace(
        make_index_version(pipeline.knowledge_base, IndexVersionStatus.RETIRED),
        embedding_dimensions=DIMENSIONS,
    )
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(retired)
    await save_state(pipeline, document, retired, IndexStateStatus.INDEXED)

    assert await _missing(pipeline) == [document.id]


async def test_커서와_개수로_나눠_낸다(pipeline: Pipeline) -> None:
    documents = [await add_document(pipeline, pipeline.group, f"{n}.docx") for n in range(5)]
    expected = sorted(document.id for document in documents)

    first = await _missing(pipeline, limit=2)
    second = await _missing(pipeline, after=first[-1], limit=2)
    third = await _missing(pipeline, after=second[-1], limit=2)

    assert [first, second, third] == [expected[:2], expected[2:4], expected[4:]]
    assert await _missing(pipeline, after=expected[-1], limit=2) == []


# has_version_index ----------------------------------------------------------------------


async def test_벡터_색인이_만들어진_버전만_있다고_답한다(pipeline: Pipeline) -> None:
    fresh = replace(
        make_index_version(pipeline.knowledge_base, IndexVersionStatus.BUILDING),
        embedding_dimensions=DIMENSIONS,
    )
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(fresh)
        before = await transaction.index.has_version_index(fresh.id)
        await transaction.index.create_version_index(fresh)
        after = await transaction.index.has_version_index(fresh.id)
        existing = await transaction.index.has_version_index(pipeline.version.id)

    assert (before, after, existing) == (False, True, True)


# delete_chunks_outside_groups -----------------------------------------------------------


async def test_지식베이스에_들지_않은_그룹의_조각만_지운다(pipeline: Pipeline) -> None:
    outside = await pipeline.add_group("밖")
    member_document = await add_document(pipeline, pipeline.group, "안.docx")
    outside_document = await add_document(pipeline, outside, "밖.docx")
    await write_chunks(pipeline, member_document, pipeline.version, 3)
    await write_chunks(pipeline, outside_document, pipeline.version, 4)

    async with pipeline.unit_of_work.begin() as transaction:
        deleted = await transaction.index.delete_chunks_outside_groups(
            pipeline.knowledge_base.id, [pipeline.version.id], 100
        )

    assert deleted == 4
    assert await chunk_count(pipeline, member_document) == 3
    assert await chunk_count(pipeline, outside_document) == 0


async def test_한_번에_묶음_크기까지만_지운다(pipeline: Pipeline) -> None:
    outside = await pipeline.add_group("밖")
    outside_document = await add_document(pipeline, outside, "밖.docx")
    await write_chunks(pipeline, outside_document, pipeline.version, 5)

    async with pipeline.unit_of_work.begin() as transaction:
        first = await transaction.index.delete_chunks_outside_groups(
            pipeline.knowledge_base.id, [pipeline.version.id], 2
        )

    assert first == 2
    assert await chunk_count(pipeline, outside_document) == 3


async def test_주어진_버전이_아닌_버전의_조각은_지우지_않는다(pipeline: Pipeline) -> None:
    outside = await pipeline.add_group("밖")
    outside_document = await add_document(pipeline, outside, "밖.docx")
    building = await pipeline.add_building_version()
    await write_chunks(pipeline, outside_document, building, 2)

    async with pipeline.unit_of_work.begin() as transaction:
        deleted = await transaction.index.delete_chunks_outside_groups(
            pipeline.knowledge_base.id, [pipeline.version.id], 100
        )

    assert deleted == 0
    assert await chunk_count(pipeline, outside_document) == 2


async def test_다른_작업_단위가_잠근_조각은_건너뛴다(pipeline: Pipeline) -> None:
    outside = await pipeline.add_group("밖")
    outside_document = await add_document(pipeline, outside, "밖.docx")
    await write_chunks(pipeline, outside_document, pipeline.version, 3)

    async with pipeline.engine.begin() as locker:
        # 조각 하나를 다른 트랜잭션이 잠가 둔다.
        await locker.execute(
            sa.text(
                "SELECT id FROM chunks WHERE document_id = :document AND ordinal = 0 FOR UPDATE"
            ),
            {"document": outside_document.id},
        )
        async with pipeline.unit_of_work.begin() as transaction:
            deleted = await transaction.index.delete_chunks_outside_groups(
                pipeline.knowledge_base.id, [pipeline.version.id], 100
            )

    assert deleted == 2
    assert await chunk_count(pipeline, outside_document) == 1
