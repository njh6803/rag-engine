"""맞추기 작업 시험이 함께 쓰는 보조 함수(group-kb 티켓 04).

`Pipeline` 세계 위에 색인을 거치지 않고 문서, 색인 상태, 조각을 직접 써 넣는다. 맞추기 작업이 보는
모양(색인 상태가 없는 문서, 소속 밖 그룹의 조각)을 파서와 임베딩 없이 바로 만들기 위해서다.
"""

from dataclasses import replace
from uuid import UUID

import sqlalchemy as sa
from tests.records import NOW, make_document, make_index_version
from tests.support.pipeline import DIMENSIONS, Pipeline

from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app.reconcile_knowledge_base import ReconcileDeps
from rag_engine.domain.entities import (
    BlockKind,
    Chunk,
    ChunkLocation,
    Document,
    Group,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    Job,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork


async def add_document(pipeline: Pipeline, group: Group, key: str, **overrides: object) -> Document:
    """색인 상태도 작업도 없는 문서 하나를 넣는다."""
    document = make_document(pipeline.source, group, key=key, **overrides)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
    return document


async def save_state(
    pipeline: Pipeline, document: Document, version: IndexVersion, status: IndexStateStatus
) -> None:
    failed = status is IndexStateStatus.FAILED
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.save_state(
            IndexState(
                document_id=document.id,
                index_version_id=version.id,
                status=status,
                chunk_count=0,
                built_content_hash=None,
                error_code=ErrorCode.PARSE_FAILED if failed else None,
                updated_at=NOW,
            )
        )


def _chunk(document: Document, version: IndexVersion, ordinal: int) -> Chunk:
    return Chunk(
        id=new_id(),
        document_id=document.id,
        index_version_id=version.id,
        ordinal=ordinal,
        text=f"조각 {ordinal}",
        token_count=3,
        location=ChunkLocation(
            page=None, section=("제1조",), block_kind=BlockKind.PARAGRAPH, block_range=(0, 0)
        ),
        embedding=tuple(0.5 for _ in range(version.embedding_dimensions)),
        keyword_text="조각",
        source_content_hash=document.content_hash,
        group_id=document.group_id,
        updated_at=document.updated_at,
        effective_date=None,
        access_groups=(),
    )


async def write_chunks(
    pipeline: Pipeline, document: Document, version: IndexVersion, count: int
) -> None:
    """그 (문서, 버전)의 조각을 `count`개로 바꿔 쓴다. 조각의 그룹은 문서의 그룹이다."""
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.index.replace_chunks(
            document.id, version.id, [_chunk(document, version, n) for n in range(count)]
        )


async def chunk_count(pipeline: Pipeline, document: Document) -> int:
    async with pipeline.engine.connect() as connection:
        count = await connection.scalar(
            sa.text("SELECT count(*) FROM chunks WHERE document_id = :document"),
            {"document": document.id},
        )
    return int(count or 0)


def reconcile_deps(
    pipeline: Pipeline,
    *,
    unit_of_work: UnitOfWork | None = None,
    document_batch: int = 500,
    chunk_batch: int = 1000,
) -> ReconcileDeps:
    """맞추기 작업이 부르는 포트 묶음. 묶음 크기를 작게 넣어 묶음이 여럿 도는 모양을 만든다."""
    return ReconcileDeps(
        unit_of_work=unit_of_work or pipeline.unit_of_work,
        maintenance=PostgresIndexMaintenance(pipeline.engine),
        search_copy=pipeline.search_copy,
        now=lambda: pipeline.clock[0],
        document_batch=document_batch,
        chunk_batch=chunk_batch,
    )


async def claim_reconcile(pipeline: Pipeline, knowledge_base_id: UUID | None) -> Job:
    """맞추기 작업을 하나 넣고 꺼낸 모양(`running`)으로 낸다. 다른 대기 작업은 두지 않는다. 이미
    도는 맞추기 작업이 있어도 새로 넣은 대기 작업을 꺼낸다."""
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue_reconcile(knowledge_base_id, new_id(), pipeline.clock[0])
    return await pipeline.claim()


async def version_without_index(pipeline: Pipeline, status: IndexVersionStatus) -> IndexVersion:
    """그 지식베이스의 버전 하나를 벡터 색인 없이 더한다."""
    version = replace(
        make_index_version(pipeline.knowledge_base, status), embedding_dimensions=DIMENSIONS
    )
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_index_version(version)
    return version


async def has_index(pipeline: Pipeline, version: IndexVersion) -> bool:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.index.has_version_index(version.id)


async def queued_index_job_documents(pipeline: Pipeline) -> list[UUID]:
    """대기 중인 색인 작업이 맡은 문서 ID를 ID 차례로 낸다."""
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT document_id FROM jobs WHERE kind = 'index_document' AND status = 'queued'"
                " ORDER BY document_id"
            )
        )
        return [row.document_id for row in rows]
