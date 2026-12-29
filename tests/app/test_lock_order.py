"""잠금 차례의 판정 장치가 일부러 어긴 작업 단위를 잡는지 본다(qdrant-search 09,
`tests/support/lock_order.py`)."""

from collections.abc import Awaitable, Callable
from uuid import UUID

import pytest
from tests.support.docx_files import docx_bytes
from tests.support.lock_order import require_lock_order
from tests.support.pipeline import Pipeline
from tests.support.reindex import ingest_and_index

from rag_engine.domain.entities import KnowledgeBase
from rag_engine.domain.ports import LockMode, Transaction

type Hold = Callable[[Pipeline, Transaction, UUID], Awaitable[None]]


async def _delete_chunks(pipeline: Pipeline, transaction: Transaction, document_id: UUID) -> None:
    await transaction.index.delete_chunks(document_id, None)


async def _update_version(pipeline: Pipeline, transaction: Transaction, document_id: UUID) -> None:
    await transaction.catalog.update_index_version_endpoint(
        pipeline.version.id, pipeline.version.embedding_endpoint
    )


async def _world(pipeline: Pipeline) -> tuple[UUID, KnowledgeBase]:
    """색인된 문서 하나와, 그 문서의 지식베이스가 아닌 지식베이스 하나."""
    document_id = await ingest_and_index(pipeline, docx_bytes("휴가", "연차휴가 안내."))
    other, _ = await pipeline.add_knowledge_base("인사", await pipeline.add_group("영업"))
    return document_id, other


@pytest.mark.parametrize("hold", [_delete_chunks, _update_version], ids=["조각 행", "버전 행"])
async def test_조각이나_버전_행을_잡은_뒤_새_지식베이스를_잠그면_잡는다(
    pipeline: Pipeline, lock_order_violations: list[str], hold: Hold
) -> None:
    document_id, other = await _world(pipeline)

    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.lock_knowledge_bases([pipeline.knowledge_base.id], LockMode.SHARE)
        await hold(pipeline, transaction, document_id)
        await transaction.catalog.lock_knowledge_bases([other.id], LockMode.SHARE)

    with pytest.raises(AssertionError, match=f"지식베이스 \\['{other.id}'\\] 행을 새로 잠갔다"):
        require_lock_order(lock_order_violations)
    lock_order_violations.clear()


async def test_먼저_잠근_지식베이스를_다시_잠그는_것은_잡지_않는다(
    pipeline: Pipeline, lock_order_violations: list[str]
) -> None:
    document_id, other = await _world(pipeline)

    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.lock_knowledge_bases(
            [pipeline.knowledge_base.id, other.id], LockMode.UPDATE
        )
        await transaction.index.delete_chunks(document_id, None)
        await transaction.catalog.lock_knowledge_bases([other.id], LockMode.UPDATE)

    assert lock_order_violations == []
