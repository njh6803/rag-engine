"""`DocumentStore` 어댑터. 문서 행을 맡는다(명세 "포트 열셋과 그 값", 잠금 규칙).

문서 행은 `FOR NO KEY UPDATE`로 잠근다. `FOR UPDATE`는 재색인 시작이 색인 상태·작업 행을 넣으며
문서 행에 거는 `FOR KEY SHARE`를 막아 교착을 만든다(명세 "수집 파이프라인과 작업"의 잠금 규칙).
같은 (원천, 키)를 동시에 넣으면 두 번째 `INSERT`가 먼저 넣은 쪽의 커밋을 기다린 뒤 유일 제약
위반을 내고, 그것을 `DocumentAlreadyExistsError`로 바꿔 올린다.

파싱 결과(문서마다 한 행)는 `save_content`가 덮어쓰고 `get_content`가 읽는다.
"""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Final
from uuid import UUID

import psycopg.errors
import sqlalchemy as sa
from pydantic import BaseModel, TypeAdapter
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.overall_status import (
    of_deleted_source,
    overall_statuses_condition,
)
from rag_engine.domain.entities import (
    Block,
    BlockKind,
    Document,
    DocumentContent,
    DocumentCounts,
    DocumentQuery,
    DocumentState,
    DocumentStatus,
    IndexStateStatus,
    IndexVersionStatus,
    JobStatus,
    OverallStatus,
    SkipReason,
)
from rag_engine.domain.errors import DocumentAlreadyExistsError, ErrorCode
from rag_engine.domain.evidence_check import DocumentText


class _BlockJson(BaseModel):
    """`document_contents.blocks`(jsonb)의 블록 하나. 블록을 저장하고 되돌려 읽는 길이 쓴다.
    `read_texts`는 글과 쪽만 SQL로 모은다."""

    kind: BlockKind
    text: str
    level: int | None
    page: int | None
    ordinal: int

    @staticmethod
    def of(block: Block) -> "_BlockJson":
        return _BlockJson(
            kind=block.kind,
            text=block.text,
            level=block.level,
            page=block.page,
            ordinal=block.ordinal,
        )

    def to_block(self) -> Block:
        return Block(self.kind, self.text, self.level, self.page, self.ordinal)


_BLOCK_LIST: Final = TypeAdapter(list[_BlockJson])
# 한 문장의 `IN` 목록에 싣는 원본 경로의 수. psycopg는 바인드 파라미터를 65535개까지만 받는다.
_PATH_BATCH: Final = 10_000


def _document(row: sa.RowMapping) -> Document:
    error_code: str | None = row["error_code"]
    skip_reason: str | None = row["skip_reason"]
    return Document(
        id=row["id"],
        source_id=row["source_id"],
        key=row["key"],
        group_id=row["group_id"],
        title=row["title"],
        mime=row["mime"],
        size_bytes=row["size_bytes"],
        content_hash=row["content_hash"],
        blob_path=row["blob_path"],
        metadata=row["metadata"],
        updated_at=row["updated_at"],
        effective_date=row["effective_date"],
        access_groups=tuple(row["access_groups"]),
        status=DocumentStatus(row["status"]),
        error_code=None if error_code is None else ErrorCode(error_code),
        generation=row["generation"],
        deleted_at=row["deleted_at"],
        purged_at=row["purged_at"],
        created_at=row["created_at"],
        modified_at=row["modified_at"],
        skip_reason=None if skip_reason is None else SkipReason(skip_reason),
        change_marker=row["change_marker"],
        deleted_with_source=row["deleted_with_source"],
    )


def _mutable_values(document: Document) -> dict[str, object]:
    """고칠 수 있는 칸. 식별자, 원천 참조, 키, 만든 시각은 바뀌지 않는다."""
    return {
        "group_id": document.group_id,
        "title": document.title,
        "mime": document.mime,
        "size_bytes": document.size_bytes,
        "content_hash": document.content_hash,
        "blob_path": document.blob_path,
        "metadata": dict(document.metadata),
        "updated_at": document.updated_at,
        "effective_date": document.effective_date,
        "access_groups": list(document.access_groups),
        "status": document.status.value,
        "error_code": None if document.error_code is None else document.error_code.value,
        "skip_reason": None if document.skip_reason is None else document.skip_reason.value,
        "change_marker": document.change_marker,
        "generation": document.generation,
        "deleted_at": document.deleted_at,
        "purged_at": document.purged_at,
        "modified_at": document.modified_at,
        "deleted_with_source": document.deleted_with_source,
    }


def _outside_group(source_id: UUID, group_id: UUID) -> list[sa.ColumnElement[bool]]:
    """원천의 문서 가운데 그룹이 `group_id`가 아닌 것(삭제 기록 행은 뺀다)."""
    documents = tables.documents
    return [
        documents.c.source_id == source_id,
        documents.c.group_id != group_id,
        documents.c.purged_at.is_(None),
    ]


class PostgresDocumentStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def get(self, document_id: UUID) -> Document | None:
        return await self._select_one(tables.documents.c.id == document_id)

    async def get_by_key(self, source_id: UUID, key: str) -> Document | None:
        return await self._select_one(
            tables.documents.c.source_id == source_id, tables.documents.c.key == key
        )

    async def lock(self, document_id: UUID) -> Document | None:
        return await self._select_one(tables.documents.c.id == document_id, lock=True)

    async def add(self, document: Document) -> None:
        values = {
            "id": document.id,
            "source_id": document.source_id,
            "key": document.key,
            "created_at": document.created_at,
            **_mutable_values(document),
        }
        try:
            await self._connection.execute(sa.insert(tables.documents).values(**values))
        except IntegrityError as error:
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise DocumentAlreadyExistsError("같은 원천과 키의 문서가 이미 있다") from None
            raise

    async def update(self, document: Document) -> None:
        await self._connection.execute(
            sa.update(tables.documents)
            .where(tables.documents.c.id == document.id)
            .values(**_mutable_values(document))
        )

    async def get_content(self, document_id: UUID) -> DocumentContent | None:
        contents = tables.document_contents
        row = (
            (
                await self._connection.execute(
                    sa.select(contents).where(contents.c.document_id == document_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        blocks = tuple(_BLOCK_LIST.validate_python(row["blocks"]))
        return DocumentContent(
            document_id=row["document_id"],
            parser_name=row["parser_name"],
            parser_interface_version=row["parser_interface_version"],
            parser_library_version=row["parser_library_version"],
            blocks=tuple(block.to_block() for block in blocks),
            parsed_content_hash=row["parsed_content_hash"],
            text_hash=row["text_hash"],
            parsed_at=row["parsed_at"],
        )

    async def get_parsed_at(self, document_id: UUID) -> datetime | None:
        contents = tables.document_contents
        statement = sa.select(contents.c.parsed_at).where(contents.c.document_id == document_id)
        found: datetime | None = await self._connection.scalar(statement)
        return found

    async def read_texts(self, document_ids: Sequence[UUID]) -> dict[UUID, DocumentText]:
        contents = tables.document_contents
        # 블록을 모델로 하나씩 읽지 않고 글과 쪽만 데이터베이스에서 모은다. 쪽이 많은 문서는 블록이
        # 수만 개다.
        block = (
            sa.func.jsonb_array_elements(contents.c.blocks)
            .table_valued(sa.column("value", JSONB), with_ordinality="n", name="block")
            .render_derived()
        )
        text = block.c.value["text"].astext
        page = block.c.value["page"].astext.cast(sa.Integer)
        statement = (
            sa.select(
                contents.c.document_id,
                contents.c.parsed_at,
                sa.func.string_agg(text, aggregate_order_by(sa.literal("\n"), block.c.n)).label(
                    "text"
                ),
                sa.func.array_agg(sa.distinct(page)).label("pages"),
            )
            .select_from(contents.outerjoin(block, sa.true()))
            .where(contents.c.document_id.in_(document_ids))
            .group_by(contents.c.document_id)
        )
        rows = await self._connection.execute(statement)
        return {
            row["document_id"]: DocumentText(
                text=row["text"] or "",
                pages=frozenset(page for page in row["pages"] if page is not None),
                parsed_at=row["parsed_at"],
            )
            for row in rows.mappings()
        }

    async def save_content(self, content: DocumentContent) -> None:
        values = {
            "parser_name": content.parser_name,
            "parser_interface_version": content.parser_interface_version,
            "parser_library_version": content.parser_library_version,
            "blocks": [_BlockJson.of(block).model_dump(mode="json") for block in content.blocks],
            "parsed_content_hash": content.parsed_content_hash,
            "text_hash": content.text_hash,
            "parsed_at": content.parsed_at,
        }
        insertion = insert(tables.document_contents).values(
            document_id=content.document_id, **values
        )
        await self._connection.execute(
            insertion.on_conflict_do_update(index_elements=["document_id"], set_=values)
        )

    @staticmethod
    def _live_in(knowledge_base_id: UUID) -> list[sa.ColumnElement[bool]]:
        """그 지식베이스의 그룹 집합에 드는 그룹의, 지워지지 않은 문서를 고르는 조건. 문서의 원천에
        지움 표시가 서 있으면 문서 행이 그대로여도 지워진 문서로 본다(`of_deleted_source`)."""
        documents = tables.documents
        groups_of_knowledge_base = sa.select(tables.knowledge_base_groups.c.group_id).where(
            tables.knowledge_base_groups.c.knowledge_base_id == knowledge_base_id
        )
        return [
            documents.c.deleted_at.is_(None),
            ~of_deleted_source(),
            documents.c.group_id.in_(groups_of_knowledge_base),
        ]

    async def count_live_documents(self, knowledge_base_id: UUID) -> int:
        count = await self._connection.scalar(
            sa.select(sa.func.count())
            .select_from(tables.documents)
            .where(*self._live_in(knowledge_base_id))
        )
        return 0 if count is None else count

    async def count_live_documents_by_group(self, group_ids: Sequence[UUID]) -> dict[UUID, int]:
        documents = tables.documents
        rows = await self._connection.execute(
            sa.select(documents.c.group_id, sa.func.count())
            .where(
                documents.c.deleted_at.is_(None),
                ~of_deleted_source(),
                documents.c.group_id.in_(group_ids),
            )
            .group_by(documents.c.group_id)
        )
        return {row[0]: row[1] for row in rows}

    async def list_document_ids_missing_state(
        self, knowledge_base_id: UUID, after: UUID | None, limit: int
    ) -> list[UUID]:
        documents = tables.documents
        versions = tables.index_versions
        states = tables.document_index_states
        has_state = (
            sa.select(sa.literal(1))
            .where(
                states.c.document_id == documents.c.id, states.c.index_version_id == versions.c.id
            )
            # 문서는 바깥 질의에서, 버전은 바로 바깥의 서브쿼리에서 받는다. 한 단계 건너 문서를
            # 자동으로 받지 못해 명시하지 않으면 모든 문서를 훑는 곱집합이 되어 어느 한 문서의
            # 상태가 모든 문서에 있는 것으로 읽힌다.
            .correlate(documents, versions)
            .exists()
        )
        lacks_state_in_a_live_version = (
            sa.select(sa.literal(1))
            .select_from(versions)
            .correlate(documents)
            .where(
                versions.c.knowledge_base_id == knowledge_base_id,
                versions.c.status.in_(
                    [IndexVersionStatus.CURRENT.value, IndexVersionStatus.BUILDING.value]
                ),
                ~has_state,
            )
            .exists()
        )
        query = (
            sa.select(documents.c.id)
            .where(*self._live_in(knowledge_base_id), lacks_state_in_a_live_version)
            .order_by(documents.c.id)
            .limit(limit)
        )
        if after is not None:
            query = query.where(documents.c.id > after)
        return list(await self._connection.scalars(query))

    async def list_live_document_ids(self, knowledge_base_id: UUID) -> list[UUID]:
        rows = await self._connection.scalars(
            sa.select(tables.documents.c.id)
            .where(*self._live_in(knowledge_base_id))
            .order_by(tables.documents.c.id)
        )
        return list(rows)

    @staticmethod
    def _query_conditions(query: DocumentQuery) -> list[sa.ColumnElement[bool]]:
        """`limit`과 `after`를 뺀, 목록과 전체 수가 함께 쓰는 조건. 지움 표시가 선 원천의 문서는
        문서 행이 아직 그대로여도 지워진 문서로 읽힌다."""
        documents = tables.documents
        conditions: list[sa.ColumnElement[bool]] = []
        if query.state is DocumentState.DELETED:
            conditions.append(sa.or_(documents.c.deleted_at.is_not(None), of_deleted_source()))
        elif query.state is not None:
            conditions += [
                documents.c.deleted_at.is_(None),
                ~of_deleted_source(),
                documents.c.status == query.state.value,
            ]
        if query.overall_statuses:
            conditions.append(overall_statuses_condition(query.overall_statuses))
        if query.text is not None:
            conditions.append(
                sa.or_(
                    documents.c.title.icontains(query.text, autoescape=True),
                    documents.c.key.icontains(query.text, autoescape=True),
                )
            )
        if query.group_id is not None:
            conditions.append(documents.c.group_id == query.group_id)
        if query.source_id is not None:
            conditions.append(documents.c.source_id == query.source_id)
        if query.key is not None:
            conditions.append(documents.c.key == query.key)
        return conditions

    async def list_documents(self, query: DocumentQuery) -> list[Document]:
        documents = tables.documents
        statement = (
            sa.select(documents)
            .where(*self._query_conditions(query))
            .order_by(documents.c.id.desc())
            .limit(query.limit)
        )
        if query.after is not None:
            statement = statement.where(documents.c.id < query.after)
        rows = (await self._connection.execute(statement)).mappings().all()
        return [_document(row) for row in rows]

    async def count_documents(self, query: DocumentQuery) -> int:
        count = await self._connection.scalar(
            sa.select(sa.func.count())
            .select_from(tables.documents)
            .where(*self._query_conditions(query))
        )
        return 0 if count is None else count

    async def list_ids_with_overall_status(self, status: OverallStatus) -> list[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(overall_statuses_condition((status,)))
            .order_by(documents.c.modified_at, documents.c.id)
        )
        return list(rows)

    async def list_undeleted_ids_of_source(self, source_id: UUID, limit: int) -> list[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(documents.c.source_id == source_id, documents.c.deleted_at.is_(None))
            .order_by(documents.c.id)
            .limit(limit)
        )
        return list(rows)

    async def list_ids_of_source_outside_group(
        self, source_id: UUID, group_id: UUID, limit: int
    ) -> list[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(*_outside_group(source_id, group_id))
            .order_by(documents.c.id)
            .limit(limit)
        )
        return list(rows)

    async def count_of_source_outside_group(self, source_id: UUID, group_id: UUID) -> int:
        count = await self._connection.scalar(
            sa.select(sa.func.count())
            .select_from(tables.documents)
            .where(*_outside_group(source_id, group_id))
        )
        return 0 if count is None else count

    async def list_held_keys_of_source(self, source_id: UUID) -> dict[str, UUID]:
        documents = tables.documents
        rows = await self._connection.execute(
            sa.select(documents.c.key, documents.c.id).where(
                documents.c.source_id == source_id,
                documents.c.purged_at.is_(None),
                sa.or_(documents.c.deleted_at.is_(None), documents.c.deleted_with_source.is_(True)),
            )
        )
        return {row.key: row.id for row in rows}

    async def list_ids_deleted_with_source(self, source_id: UUID, limit: int) -> list[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(
                documents.c.source_id == source_id,
                documents.c.purged_at.is_(None),
                documents.c.deleted_with_source.is_(True),
            )
            .order_by(documents.c.id)
            .limit(limit)
        )
        return list(rows)

    async def list_stalled_ids_of_source(self, source_id: UUID, limit: int) -> list[UUID]:
        documents = tables.documents
        versions = tables.index_versions
        member = tables.knowledge_base_groups
        states = tables.document_index_states
        settled = (
            sa.exists()
            .where(
                states.c.document_id == documents.c.id,
                states.c.index_version_id == versions.c.id,
                sa.or_(
                    states.c.status == IndexStateStatus.FAILED.value,
                    sa.and_(
                        states.c.status == IndexStateStatus.INDEXED.value,
                        states.c.built_content_hash == documents.c.content_hash,
                    ),
                ),
            )
            .correlate(documents, versions)
        )
        unsettled_version = (
            sa.exists()
            .where(
                member.c.group_id == documents.c.group_id,
                versions.c.knowledge_base_id == member.c.knowledge_base_id,
                versions.c.status.in_(
                    [IndexVersionStatus.CURRENT.value, IndexVersionStatus.BUILDING.value]
                ),
                ~settled,
            )
            .correlate(documents)
        )
        working = sa.exists().where(
            tables.jobs.c.document_id == documents.c.id,
            tables.jobs.c.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
        )
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(
                documents.c.source_id == source_id,
                documents.c.deleted_at.is_(None),
                unsettled_version,
                ~working,
            )
            .order_by(documents.c.id)
            .limit(limit)
        )
        return list(rows)

    async def has_documents_held_by_source(self, source_id: UUID) -> bool:
        documents = tables.documents
        held = sa.and_(
            documents.c.source_id == source_id,
            documents.c.purged_at.is_(None),
            sa.or_(documents.c.deleted_at.is_(None), documents.c.deleted_with_source.is_(True)),
        )
        return bool(await self._connection.scalar(sa.select(sa.exists().where(held))))

    async def count_deleted_with_source(self, source_id: UUID) -> int:
        documents = tables.documents
        count = await self._connection.scalar(
            sa.select(sa.func.count()).where(
                documents.c.source_id == source_id,
                documents.c.purged_at.is_(None),
                documents.c.deleted_with_source.is_(True),
            )
        )
        return 0 if count is None else count

    async def has_documents_deleted_with_source(self, source_id: UUID) -> bool:
        documents = tables.documents
        marked = sa.and_(
            documents.c.source_id == source_id,
            documents.c.purged_at.is_(None),
            documents.c.deleted_with_source.is_(True),
        )
        return bool(await self._connection.scalar(sa.select(sa.exists().where(marked))))

    async def has_undeleted_documents(self, source_id: UUID) -> bool:
        documents = tables.documents
        alive = sa.and_(documents.c.source_id == source_id, documents.c.deleted_at.is_(None))
        return bool(await self._connection.scalar(sa.select(sa.exists().where(alive))))

    async def list_purgeable_ids(self, deleted_before: datetime, limit: int) -> list[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(
                documents.c.deleted_at.is_not(None),
                documents.c.deleted_at <= deleted_before,
                documents.c.purged_at.is_(None),
                documents.c.deleted_with_source.is_(False),
            )
            .order_by(documents.c.id)
            .limit(limit)
        )
        return list(rows)

    async def lock_unpurged_shared(self, document_ids: Collection[UUID]) -> set[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(documents.c.id.in_(document_ids), documents.c.purged_at.is_(None))
            .order_by(documents.c.id)
            .with_for_update(read=True)
        )
        return set(rows)

    async def purge(self, document: Document, purged_at: datetime) -> None:
        contents = tables.document_contents
        await self._connection.execute(
            sa.delete(contents).where(contents.c.document_id == document.id)
        )
        await self.update(replace(document, blob_path=None, purged_at=purged_at))

    async def move_purged_documents(self, from_group_id: UUID, to_group_id: UUID) -> int:
        documents = tables.documents
        result = await self._connection.execute(
            sa.update(documents)
            .where(documents.c.group_id == from_group_id, documents.c.purged_at.is_not(None))
            .values(group_id=to_group_id)
        )
        return result.rowcount

    async def list_ids_of_source(self, source_id: UUID, limit: int) -> list[UUID]:
        documents = tables.documents
        rows = await self._connection.scalars(
            sa.select(documents.c.id)
            .where(documents.c.source_id == source_id)
            .order_by(documents.c.id)
            .limit(limit)
        )
        return list(rows)

    async def delete_documents(self, document_ids: Sequence[UUID]) -> None:
        contents = tables.document_contents
        await self._connection.execute(
            sa.delete(contents).where(contents.c.document_id.in_(document_ids))
        )
        await self._connection.execute(
            sa.delete(tables.documents).where(tables.documents.c.id.in_(document_ids))
        )

    async def referenced_blob_paths(self, paths: Sequence[str]) -> set[str]:
        documents = tables.documents
        found: set[str] = set()
        for start in range(0, len(paths), _PATH_BATCH):
            rows = await self._connection.scalars(
                sa.select(documents.c.blob_path).where(
                    documents.c.blob_path.in_(paths[start : start + _PATH_BATCH])
                )
            )
            found.update(path for path in rows if path is not None)
        return found

    async def count_documents_of_source(self, source_id: UUID) -> DocumentCounts:
        documents = tables.documents
        row = (
            (
                await self._connection.execute(
                    sa.select(
                        sa.func.count().label("total"),
                        sa.func.count()
                        .filter(documents.c.status == DocumentState.FAILED.value)
                        .label("failed"),
                        sa.func.count()
                        .filter(documents.c.status == DocumentState.SKIPPED.value)
                        .label("skipped"),
                    ).where(documents.c.source_id == source_id, documents.c.deleted_at.is_(None))
                )
            )
            .mappings()
            .one()
        )
        return DocumentCounts(total=row["total"], failed=row["failed"], skipped=row["skipped"])

    async def _select_one(
        self, *conditions: sa.ColumnElement[bool], lock: bool = False
    ) -> Document | None:
        query = sa.select(tables.documents).where(*conditions)
        if lock:
            query = query.with_for_update(key_share=True)
        row = (await self._connection.execute(query)).mappings().one_or_none()
        return None if row is None else _document(row)
