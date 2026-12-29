"""`Catalog` 어댑터. 원천, 그룹, 지식베이스(그룹과의 다대다 포함), 색인 버전 레코드를 맡는다(명세
"포트 열셋과 그 값"). 작업 단위가 연 연결 위에서 돈다."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

import psycopg.errors
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.entities import (
    ChunkingConfig,
    ChunkingField,
    FailureTotals,
    Group,
    GroupUsage,
    IndexVersion,
    IndexVersionStatus,
    JsonValue,
    KnowledgeBase,
    KnowledgeBaseRef,
    ReindexOutcome,
    ReindexReason,
    ReindexResult,
    Source,
    SourceKind,
)
from rag_engine.domain.errors import (
    ErrorCode,
    GroupNameTakenError,
    KnowledgeBaseNameTakenError,
    SourceAlreadyExistsError,
)
from rag_engine.domain.ports import LockMode

_LIVE_STATUSES: Final = (IndexVersionStatus.CURRENT.value, IndexVersionStatus.BUILDING.value)
# 폴더를 정하는 요청끼리 차례로 지나게 하는 자문 잠금의 열쇠. 이 저장소가 쓰는 임의의 고정 정수다.
_SOURCE_FOLDERS_LOCK_KEY: Final = 0x52414701
# 지식베이스의 설정을 설치의 값으로 맞추는 작업 단위끼리 차례로 지나게 하는 자문 잠금의 열쇠다.
KNOWLEDGE_BASE_SETTINGS_LOCK_KEY: Final = 0x52414702


def _source(row: sa.RowMapping) -> Source:
    config: Mapping[str, JsonValue] | None = row["config"]
    return Source(
        id=row["id"],
        name=row["name"],
        kind=SourceKind(row["kind"]),
        created_at=row["created_at"],
        deleted_at=row["deleted_at"],
        connector=row["connector"],
        config=config,
        group_id=row["group_id"],
        schedule=row["schedule"],
        next_run_at=row["next_run_at"],
        paused=row["paused"],
        exclude_patterns=tuple(row["exclude_patterns"]),
    )


def _source_values(source: Source) -> dict[str, object]:
    return {
        "id": source.id,
        "name": source.name,
        "kind": source.kind.value,
        "created_at": source.created_at,
        "deleted_at": source.deleted_at,
        "connector": source.connector,
        # 파이썬의 `None`은 JSON의 `null`로 들어가므로 비운 칸은 SQL의 NULL로 따로 적는다.
        "config": sa.null() if source.config is None else source.config,
        "group_id": source.group_id,
        "schedule": source.schedule,
        "next_run_at": source.next_run_at,
        "paused": source.paused,
        "exclude_patterns": list(source.exclude_patterns),
    }


@dataclass(frozen=True, slots=True)
class _Numbers:
    """그룹 하나에 걸린 문서나 원천의 수. `live`는 지워지지 않은 것, `deleted`는 지운 뒤 보관 중인
    것이고 `last_deleted_at`은 보관 중인 것을 지운 때 가운데 가장 늦은 때다."""

    live: int
    deleted: int
    last_deleted_at: datetime | None


_NO_NUMBERS: Final = _Numbers(0, 0, None)


def _latest(first: datetime | None, second: datetime | None) -> datetime | None:
    if first is None or second is None:
        return first or second
    return max(first, second)


def _name_taken_or_raise(error: IntegrityError) -> Exception:
    """유일 제약의 위반이면 `GroupNameTakenError`, 그 밖이면 받은 오류를 그대로 낸다."""
    if isinstance(error.orig, psycopg.errors.UniqueViolation):
        return GroupNameTakenError("같은 이름의 그룹이 이미 있다")
    return error


def _group(row: sa.RowMapping) -> Group:
    return Group(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        is_default=row["is_default"],
    )


def _knowledge_base(row: sa.RowMapping) -> KnowledgeBase:
    return KnowledgeBase(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        embedding_endpoint=row["embedding_endpoint"],
        embedding_model=row["embedding_model"],
        embedding_dimensions=row["embedding_dimensions"],
        reranker_endpoint=row["reranker_endpoint"],
        reranker_model=row["reranker_model"],
        chunking=ChunkingConfig(
            strategy=row["chunking_strategy"],
            max_tokens=row["chunk_tokens"],
            overlap_tokens=row["chunk_overlap_tokens"],
        ),
        current_index_version_id=row["current_index_version_id"],
        is_default=row["is_default"],
        min_score=row["min_score"],
        reranker_enabled=row["reranker_enabled"],
        llm_export_allowed=row["llm_export_allowed"],
    )


def _knowledge_base_values(knowledge_base: KnowledgeBase) -> dict[str, object]:
    """이름과 현재 버전 참조를 뺀 칸. 이름은 만들 때와 `update_knowledge_base`가 따로 쓰고, 현재
    버전 참조는 버전 전환이 쓴다."""
    return {
        "description": knowledge_base.description,
        "embedding_endpoint": knowledge_base.embedding_endpoint,
        "embedding_model": knowledge_base.embedding_model,
        "embedding_dimensions": knowledge_base.embedding_dimensions,
        "reranker_endpoint": knowledge_base.reranker_endpoint,
        "reranker_model": knowledge_base.reranker_model,
        "chunking_strategy": knowledge_base.chunking.strategy,
        "chunk_tokens": knowledge_base.chunking.max_tokens,
        "chunk_overlap_tokens": knowledge_base.chunking.overlap_tokens,
        "is_default": knowledge_base.is_default,
        "min_score": knowledge_base.min_score,
        "reranker_enabled": knowledge_base.reranker_enabled,
        "llm_export_allowed": knowledge_base.llm_export_allowed,
    }


def _texts(values: Sequence[StrEnum] | None) -> list[str] | None:
    """열거형 목록을 글 배열 칸의 값으로 바꾼다. 빈 목록과 `None`은 다른 값이라 그대로 둔다."""
    return None if values is None else [value.value for value in values]


def _chunking_config(chunking: ChunkingConfig) -> dict[str, object]:
    return {
        "strategy": chunking.strategy,
        "max_tokens": chunking.max_tokens,
        "overlap_tokens": chunking.overlap_tokens,
    }


def index_version_of(row: sa.RowMapping) -> IndexVersion:
    config: Mapping[str, object] = row["chunking_config"]
    strategy, max_tokens, overlap_tokens = (
        config["strategy"],
        config["max_tokens"],
        config["overlap_tokens"],
    )
    if (
        not isinstance(strategy, str)
        or not isinstance(max_tokens, int)
        or not isinstance(overlap_tokens, int)
    ):
        raise RuntimeError("색인 버전의 청킹 설정 모양이 어긋난다")
    reasons: Sequence[str] | None = row["reindex_reasons"]
    changed: Sequence[str] | None = row["changed_chunking"]
    return IndexVersion(
        id=row["id"],
        knowledge_base_id=row["knowledge_base_id"],
        schema_version=row["schema_version"],
        embedding_endpoint=row["embedding_endpoint"],
        embedding_model=row["embedding_model"],
        embedding_dimensions=row["embedding_dimensions"],
        chunking=ChunkingConfig(strategy, max_tokens, overlap_tokens),
        chunking_hash=row["chunking_hash"],
        tokenizer_version=row["tokenizer_version"],
        status=IndexVersionStatus(row["status"]),
        created_at=row["created_at"],
        retired_at=row["retired_at"],
        reindex_reasons=None if reasons is None else tuple(map(ReindexReason, reasons)),
        changed_chunking=None if changed is None else tuple(map(ChunkingField, changed)),
        reindex_result=_reindex_result_of(row),
    )


def _reindex_result_of(row: sa.RowMapping) -> ReindexResult | None:
    """끝난 때가 비면 결과를 적은 적이 없는 버전이다(만드는 중, 지식베이스를 만들 때의 첫 색인,
    기록이 생기기 전에 끝난 버전 등). 결과와 두 수는 끝난 때와 한 번에 적는다."""
    if row["finished_at"] is None:
        return None
    code: str | None = row["top_failure_code"]
    return ReindexResult(
        finished_at=row["finished_at"],
        outcome=ReindexOutcome(row["outcome"]),
        failed_searchable=row["failed_searchable"],
        failed_missing=row["failed_missing"],
        top_failure_code=None if code is None else ErrorCode(code),
    )


class PostgresCatalog:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add_source(self, source: Source) -> None:
        await self._connection.execute(
            insert(tables.sources)
            .values(**_source_values(source))
            .on_conflict_do_nothing(index_elements=["name"])
        )

    async def create_source(self, source: Source) -> None:
        try:
            await self._connection.execute(
                sa.insert(tables.sources).values(**_source_values(source))
            )
        except IntegrityError as error:
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise SourceAlreadyExistsError("같은 이름의 원천이 이미 있다") from None
            raise

    async def lock_source_folders(self) -> None:
        await self._connection.execute(
            sa.select(sa.func.pg_advisory_xact_lock(_SOURCE_FOLDERS_LOCK_KEY))
        )

    async def update_pull_source(
        self,
        source_id: UUID,
        *,
        config: Mapping[str, JsonValue] | None,
        exclude_patterns: Sequence[str] | None,
    ) -> None:
        values: dict[str, object] = {}
        if config is not None:
            values["config"] = config
        if exclude_patterns is not None:
            values["exclude_patterns"] = list(exclude_patterns)
        if not values:
            return
        await self._connection.execute(
            sa.update(tables.sources).where(tables.sources.c.id == source_id).values(**values)
        )

    async def set_source_group(self, source_id: UUID, group_id: UUID) -> None:
        await self._connection.execute(
            sa.update(tables.sources)
            .where(tables.sources.c.id == source_id)
            .values(group_id=group_id)
        )

    async def set_source_paused(self, source_id: UUID, *, paused: bool) -> None:
        await self._connection.execute(
            sa.update(tables.sources).where(tables.sources.c.id == source_id).values(paused=paused)
        )

    async def set_source_schedule(self, source_id: UUID, schedule: str | None) -> None:
        await self._connection.execute(
            sa.update(tables.sources)
            .where(tables.sources.c.id == source_id)
            .values(schedule=schedule)
        )

    async def set_next_run_at(self, source_id: UUID, next_run_at: datetime | None) -> None:
        await self._connection.execute(
            sa.update(tables.sources)
            .where(tables.sources.c.id == source_id)
            .values(next_run_at=next_run_at)
        )

    async def lock_source(self, source_id: UUID) -> Source | None:
        result = await self._connection.execute(
            sa.select(tables.sources)
            .where(tables.sources.c.id == source_id)
            .with_for_update(key_share=True)
        )
        row = result.mappings().one_or_none()
        return None if row is None else _source(row)

    async def lock_source_shared(self, source_id: UUID) -> Source | None:
        result = await self._connection.execute(
            sa.select(tables.sources)
            .where(tables.sources.c.id == source_id)
            .with_for_update(read=True)
        )
        row = result.mappings().one_or_none()
        return None if row is None else _source(row)

    async def mark_source_deleted(self, source_id: UUID, deleted_at: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.sources)
            .where(tables.sources.c.id == source_id)
            .values(deleted_at=deleted_at, next_run_at=None)
        )

    async def mark_source_restored(self, source_id: UUID, next_run_at: datetime | None) -> None:
        await self._connection.execute(
            sa.update(tables.sources)
            .where(tables.sources.c.id == source_id)
            .values(deleted_at=None, next_run_at=next_run_at)
        )

    async def lock_due_sources(self, now: datetime) -> list[Source]:
        sources = tables.sources
        result = await self._connection.execute(
            sa.select(sources)
            .where(
                sources.c.kind == SourceKind.PULL.value,
                sources.c.next_run_at <= now,
                sources.c.paused.is_(False),
                sources.c.deleted_at.is_(None),
            )
            .order_by(sources.c.next_run_at, sources.c.id)
            .with_for_update(key_share=True, skip_locked=True)
        )
        return [_source(row) for row in result.mappings().all()]

    async def get_source(self, name: str) -> Source | None:
        result = await self._connection.execute(
            sa.select(tables.sources).where(tables.sources.c.name == name)
        )
        row = result.mappings().one_or_none()
        return None if row is None else _source(row)

    async def list_sources(self) -> list[Source]:
        sources = tables.sources
        result = await self._connection.execute(
            sa.select(sources).order_by(sources.c.created_at, sources.c.id)
        )
        return [_source(row) for row in result.mappings().all()]

    async def list_purgeable_source_ids(self, deleted_before: datetime, limit: int) -> list[UUID]:
        sources = tables.sources
        rows = await self._connection.scalars(
            sa.select(sources.c.id)
            .where(sources.c.deleted_at.is_not(None), sources.c.deleted_at <= deleted_before)
            .order_by(sources.c.id)
            .limit(limit)
        )
        return list(rows)

    async def delete_source(self, source_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.sources).where(tables.sources.c.id == source_id)
        )

    async def add_group(self, group: Group) -> None:
        await self._connection.execute(
            insert(tables.groups)
            .values(
                id=group.id,
                name=group.name,
                description=group.description,
                is_default=group.is_default,
            )
            .on_conflict_do_nothing(index_elements=["name"])
        )

    async def get_group(self, name: str) -> Group | None:
        return await self._group_where(tables.groups.c.name == name)

    async def get_default_group(self) -> Group | None:
        return await self._group_where(tables.groups.c.is_default)

    async def create_group(self, group: Group) -> None:
        try:
            await self._connection.execute(
                sa.insert(tables.groups).values(
                    id=group.id,
                    name=group.name,
                    description=group.description,
                    is_default=group.is_default,
                )
            )
        except IntegrityError as error:
            raise _name_taken_or_raise(error) from None

    async def update_group(self, group_id: UUID, name: str, description: str) -> None:
        try:
            await self._connection.execute(
                sa.update(tables.groups)
                .where(tables.groups.c.id == group_id)
                .values(name=name, description=description)
            )
        except IntegrityError as error:
            raise _name_taken_or_raise(error) from None

    async def lock_group(self, group_id: UUID, mode: LockMode) -> Group | None:
        result = await self._connection.execute(
            sa.select(tables.groups)
            .where(tables.groups.c.id == group_id)
            .with_for_update(read=mode is LockMode.SHARE)
        )
        row = result.mappings().one_or_none()
        return None if row is None else _group(row)

    async def delete_group(self, group_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.knowledge_base_groups).where(
                tables.knowledge_base_groups.c.group_id == group_id
            )
        )
        await self._connection.execute(
            sa.delete(tables.groups).where(tables.groups.c.id == group_id)
        )

    async def list_group_usages(self) -> list[GroupUsage]:
        return await self._group_usages(None)

    async def get_group_usage(self, group_id: UUID) -> GroupUsage | None:
        found = await self._group_usages(group_id)
        return found[0] if found else None

    async def _group_usages(self, group_id: UUID | None) -> list[GroupUsage]:
        """그룹마다 든 지식베이스와 문서·원천의 수를 모아 이름 순으로 낸다. 쿼리는 넷(그룹,
        지식베이스 소속, 문서, 원천)이고 그룹 수가 아니라 표의 수만큼 돈다."""
        groups_query = sa.select(tables.groups).order_by(tables.groups.c.name)
        if group_id is not None:
            groups_query = groups_query.where(tables.groups.c.id == group_id)
        groups = [_group(row) for row in (await self._connection.execute(groups_query)).mappings()]
        members = await self._group_members(group_id)
        document_numbers = await self._document_numbers(group_id)
        source_numbers = await self._source_numbers(group_id)
        usages: list[GroupUsage] = []
        for group in groups:
            documents = document_numbers.get(group.id, _NO_NUMBERS)
            sources = source_numbers.get(group.id, _NO_NUMBERS)
            usages.append(
                GroupUsage(
                    group=group,
                    knowledge_bases=tuple(members.get(group.id, ())),
                    document_count=documents.live,
                    source_count=sources.live,
                    deleted_document_count=documents.deleted,
                    deleted_source_count=sources.deleted,
                    last_deleted_at=_latest(documents.last_deleted_at, sources.last_deleted_at),
                )
            )
        return usages

    async def _group_members(self, group_id: UUID | None) -> dict[UUID, list[KnowledgeBaseRef]]:
        query = (
            sa.select(
                tables.knowledge_base_groups.c.group_id,
                tables.knowledge_bases.c.id,
                tables.knowledge_bases.c.name,
            )
            .join(
                tables.knowledge_bases,
                tables.knowledge_bases.c.id == tables.knowledge_base_groups.c.knowledge_base_id,
            )
            .order_by(tables.knowledge_bases.c.name)
        )
        if group_id is not None:
            query = query.where(tables.knowledge_base_groups.c.group_id == group_id)
        members: dict[UUID, list[KnowledgeBaseRef]] = {}
        for row in await self._connection.execute(query):
            members.setdefault(row[0], []).append(KnowledgeBaseRef(row[1], row[2]))
        return members

    async def _document_numbers(self, group_id: UUID | None) -> dict[UUID, "_Numbers"]:
        documents = tables.documents
        deleted = sa.and_(documents.c.deleted_at.is_not(None), documents.c.purged_at.is_(None))
        query = sa.select(
            documents.c.group_id,
            sa.func.count().filter(documents.c.deleted_at.is_(None)),
            sa.func.count().filter(deleted),
            sa.func.max(documents.c.deleted_at).filter(deleted),
        ).group_by(documents.c.group_id)
        if group_id is not None:
            query = query.where(documents.c.group_id == group_id)
        return {
            row[0]: _Numbers(row[1], row[2], row[3])
            for row in await self._connection.execute(query)
        }

    async def _source_numbers(self, group_id: UUID | None) -> dict[UUID, "_Numbers"]:
        sources = tables.sources
        query = (
            sa.select(
                sources.c.group_id,
                sa.func.count().filter(sources.c.deleted_at.is_(None)),
                sa.func.count().filter(sources.c.deleted_at.is_not(None)),
                sa.func.max(sources.c.deleted_at),
            )
            .where(sources.c.group_id.is_not(None))
            .group_by(sources.c.group_id)
        )
        if group_id is not None:
            query = query.where(sources.c.group_id == group_id)
        return {
            row[0]: _Numbers(row[1], row[2], row[3])
            for row in await self._connection.execute(query)
        }

    async def get_source_by_id(self, source_id: UUID) -> Source | None:
        result = await self._connection.execute(
            sa.select(tables.sources).where(tables.sources.c.id == source_id)
        )
        row = result.mappings().one_or_none()
        return None if row is None else _source(row)

    async def get_group_by_id(self, group_id: UUID) -> Group | None:
        return await self._group_where(tables.groups.c.id == group_id)

    async def _group_where(self, condition: sa.ColumnElement[bool]) -> Group | None:
        result = await self._connection.execute(sa.select(tables.groups).where(condition))
        row = result.mappings().one_or_none()
        return None if row is None else _group(row)

    async def add_knowledge_base(self, knowledge_base: KnowledgeBase) -> None:
        await self._connection.execute(
            insert(tables.knowledge_bases)
            .values(
                id=knowledge_base.id,
                name=knowledge_base.name,
                **_knowledge_base_values(knowledge_base),
            )
            .on_conflict_do_nothing(index_elements=["name"])
        )

    async def create_knowledge_base(self, knowledge_base: KnowledgeBase) -> None:
        try:
            await self._connection.execute(
                sa.insert(tables.knowledge_bases).values(
                    id=knowledge_base.id,
                    name=knowledge_base.name,
                    **_knowledge_base_values(knowledge_base),
                )
            )
        except IntegrityError as error:
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise KnowledgeBaseNameTakenError("같은 이름의 지식베이스가 이미 있다") from None
            raise

    async def update_knowledge_base(self, knowledge_base: KnowledgeBase) -> None:
        try:
            await self._connection.execute(
                sa.update(tables.knowledge_bases)
                .where(tables.knowledge_bases.c.id == knowledge_base.id)
                .values(name=knowledge_base.name, **_knowledge_base_values(knowledge_base))
            )
        except IntegrityError as error:
            if isinstance(error.orig, psycopg.errors.UniqueViolation):
                raise KnowledgeBaseNameTakenError("같은 이름의 지식베이스가 이미 있다") from None
            raise

    async def add_group_to_knowledge_base(self, knowledge_base_id: UUID, group_id: UUID) -> None:
        await self._connection.execute(
            insert(tables.knowledge_base_groups)
            .values(knowledge_base_id=knowledge_base_id, group_id=group_id)
            .on_conflict_do_nothing()
        )

    async def remove_group_from_knowledge_base(
        self, knowledge_base_id: UUID, group_id: UUID
    ) -> None:
        member = tables.knowledge_base_groups
        await self._connection.execute(
            sa.delete(member).where(
                member.c.knowledge_base_id == knowledge_base_id, member.c.group_id == group_id
            )
        )

    async def delete_knowledge_base(self, knowledge_base_id: UUID, now: datetime) -> None:
        member = tables.knowledge_base_groups
        await self._connection.execute(
            sa.delete(member).where(member.c.knowledge_base_id == knowledge_base_id)
        )
        versions = tables.index_versions
        misses = tables.reindex_misses
        await self._connection.execute(
            sa.delete(misses).where(
                misses.c.index_version_id.in_(
                    sa.select(versions.c.id).where(
                        versions.c.knowledge_base_id == knowledge_base_id
                    )
                )
            )
        )
        retired = await self._connection.execute(
            sa.update(versions)
            .where(versions.c.knowledge_base_id == knowledge_base_id)
            .values(
                knowledge_base_id=None,
                status=IndexVersionStatus.RETIRED.value,
                retired_at=sa.func.coalesce(versions.c.retired_at, now),
            )
            .returning(versions.c.id)
        )
        await self._delete_copy_marks(list(retired.scalars()))
        await self._connection.execute(
            sa.delete(tables.knowledge_bases).where(
                tables.knowledge_bases.c.id == knowledge_base_id
            )
        )

    async def has_ownerless_index_version(self) -> bool:
        versions = tables.index_versions
        ownerless = sa.select(versions.c.id).where(versions.c.knowledge_base_id.is_(None)).exists()
        return bool(await self._connection.scalar(sa.select(ownerless)))

    async def get_knowledge_base(self, name: str) -> KnowledgeBase | None:
        return await self._knowledge_base_where(tables.knowledge_bases.c.name == name)

    async def get_default_knowledge_base(self) -> KnowledgeBase | None:
        return await self._knowledge_base_where(tables.knowledge_bases.c.is_default)

    async def lock_knowledge_base_settings(self) -> None:
        await self._connection.execute(
            sa.select(sa.func.pg_advisory_xact_lock(KNOWLEDGE_BASE_SETTINGS_LOCK_KEY))
        )

    async def get_knowledge_base_by_id(self, knowledge_base_id: UUID) -> KnowledgeBase | None:
        return await self._knowledge_base_where(tables.knowledge_bases.c.id == knowledge_base_id)

    async def _knowledge_base_where(
        self, condition: sa.ColumnElement[bool]
    ) -> KnowledgeBase | None:
        result = await self._connection.execute(sa.select(tables.knowledge_bases).where(condition))
        row = result.mappings().one_or_none()
        return None if row is None else _knowledge_base(row)

    async def list_groups_of_knowledge_base(self, knowledge_base_id: UUID) -> list[Group]:
        result = await self._connection.execute(
            sa.select(tables.groups)
            .join(
                tables.knowledge_base_groups,
                tables.knowledge_base_groups.c.group_id == tables.groups.c.id,
            )
            .where(tables.knowledge_base_groups.c.knowledge_base_id == knowledge_base_id)
            .order_by(tables.groups.c.name)
        )
        return [_group(row) for row in result.mappings()]

    async def list_knowledge_bases(self) -> list[KnowledgeBase]:
        result = await self._connection.execute(
            sa.select(tables.knowledge_bases).order_by(tables.knowledge_bases.c.name)
        )
        return [_knowledge_base(row) for row in result.mappings()]

    async def list_knowledge_bases_of_group(self, group_id: UUID) -> list[KnowledgeBase]:
        result = await self._connection.execute(
            sa.select(tables.knowledge_bases)
            .join(
                tables.knowledge_base_groups,
                tables.knowledge_base_groups.c.knowledge_base_id == tables.knowledge_bases.c.id,
            )
            .where(tables.knowledge_base_groups.c.group_id == group_id)
            .order_by(tables.knowledge_bases.c.name)
        )
        return [_knowledge_base(row) for row in result.mappings()]

    async def lock_knowledge_bases(
        self, knowledge_base_ids: Sequence[UUID], mode: LockMode
    ) -> list[KnowledgeBase]:
        result = await self._connection.execute(
            sa.select(tables.knowledge_bases)
            .where(tables.knowledge_bases.c.id.in_(knowledge_base_ids))
            .order_by(tables.knowledge_bases.c.id)
            .with_for_update(read=mode is LockMode.SHARE)
        )
        return [_knowledge_base(row) for row in result.mappings()]

    async def lock_live_index_versions(
        self, knowledge_base_ids: Sequence[UUID], *, chunks_of: Sequence[UUID] = ()
    ) -> None:
        # `key_share`는 `FOR NO KEY UPDATE`다. 조각을 넣는 외래 키 검사(`FOR KEY SHARE`)는 막지
        # 않고, 조각을 보관함으로 옮기는 `FOR SHARE`와 버전을 고치는 문장은 막는다.
        versions = tables.index_versions
        targets: list[sa.ColumnElement[bool]] = []
        if knowledge_base_ids:
            targets.append(
                sa.and_(
                    versions.c.knowledge_base_id.in_(knowledge_base_ids),
                    versions.c.status.in_(_LIVE_STATUSES),
                )
            )
        if chunks_of:
            pointed = sa.select(tables.chunks.c.index_version_id).where(
                tables.chunks.c.document_id.in_(chunks_of)
            )
            targets.append(versions.c.id.in_(pointed))
        if targets:
            await self._lock_index_versions(sa.or_(*targets))

    async def lock_all_index_versions(self, knowledge_base_id: UUID) -> None:
        versions = tables.index_versions
        owned = sa.select(versions.c.id).where(versions.c.knowledge_base_id == knowledge_base_id)
        await self._lock_index_versions(versions.c.knowledge_base_id == knowledge_base_id)
        # 부르는 쪽(지식베이스 삭제)은 이 뒤에 평가의 행을 잡는다. 명세의 잠금 차례에서 평가의 행은
        # 사본의 상태와 표시의 뒤라, 물리면서 지울 두 표의 행도 여기서 함께 잡는다.
        await self._lock_search_copies(owned)
        marks = tables.search_copy_marks
        locked = (
            sa.select(marks.c.document_id)
            .where(marks.c.index_version_id.in_(owned))
            .order_by(marks.c.document_id, marks.c.index_version_id)
            .with_for_update()
            .subquery()
        )
        # 표시는 지식베이스의 (문서, 버전)마다 있어 많을 수 있다. 잠그기만 하고 행은 받아 오지
        # 않는다.
        await self._connection.execute(sa.select(sa.func.count()).select_from(locked))

    async def _lock_index_versions(self, *conditions: sa.ColumnElement[bool]) -> None:
        await self._connection.execute(
            sa.select(tables.index_versions.c.id)
            .where(*conditions)
            .order_by(tables.index_versions.c.id)
            .with_for_update(key_share=True)
        )

    async def list_live_index_versions(self, knowledge_base_id: UUID) -> list[IndexVersion]:
        result = await self._connection.execute(
            sa.select(tables.index_versions)
            .where(
                tables.index_versions.c.knowledge_base_id == knowledge_base_id,
                tables.index_versions.c.status.in_(_LIVE_STATUSES),
            )
            .order_by(tables.index_versions.c.id)
        )
        return [index_version_of(row) for row in result.mappings()]

    async def get_index_version(self, version_id: UUID) -> IndexVersion | None:
        result = await self._connection.execute(
            sa.select(tables.index_versions).where(tables.index_versions.c.id == version_id)
        )
        row = result.mappings().one_or_none()
        return None if row is None else index_version_of(row)

    async def list_index_versions(self, knowledge_base_id: UUID) -> list[IndexVersion]:
        result = await self._connection.execute(
            sa.select(tables.index_versions)
            .where(tables.index_versions.c.knowledge_base_id == knowledge_base_id)
            .order_by(tables.index_versions.c.id.desc())
        )
        return [index_version_of(row) for row in result.mappings()]

    async def add_index_version(self, version: IndexVersion) -> None:
        await self._connection.execute(
            sa.insert(tables.index_versions).values(
                id=version.id,
                knowledge_base_id=version.knowledge_base_id,
                schema_version=version.schema_version,
                embedding_endpoint=version.embedding_endpoint,
                embedding_model=version.embedding_model,
                embedding_dimensions=version.embedding_dimensions,
                chunking_config=_chunking_config(version.chunking),
                chunking_hash=version.chunking_hash,
                tokenizer_version=version.tokenizer_version,
                status=version.status.value,
                created_at=version.created_at,
                retired_at=version.retired_at,
                # 결과의 칸은 끝날 때 `record_reindex_result`가 적는다.
                reindex_reasons=_texts(version.reindex_reasons),
                changed_chunking=_texts(version.changed_chunking),
            )
        )

    async def record_reindex_result(
        self, version_id: UUID, outcome: ReindexOutcome, totals: FailureTotals
    ) -> None:
        await self._connection.execute(
            sa.update(tables.index_versions)
            .where(tables.index_versions.c.id == version_id)
            .values(
                finished_at=sa.func.now(),
                outcome=outcome.value,
                failed_searchable=totals.searchable,
                failed_missing=totals.missing,
                top_failure_code=None if totals.top_code is None else totals.top_code.value,
            )
        )

    async def update_index_version_endpoint(self, version_id: UUID, endpoint: str) -> None:
        await self._connection.execute(
            sa.update(tables.index_versions)
            .where(tables.index_versions.c.id == version_id)
            .values(embedding_endpoint=endpoint)
        )

    async def retire_index_version(self, version_id: UUID) -> None:
        await self._connection.execute(
            sa.update(tables.index_versions)
            .where(tables.index_versions.c.id == version_id)
            .values(status=IndexVersionStatus.RETIRED.value, retired_at=sa.func.now())
        )
        await self._connection.execute(
            sa.delete(tables.reindex_misses).where(
                tables.reindex_misses.c.index_version_id == version_id
            )
        )
        await self._delete_copy_marks([version_id])

    async def _lock_search_copies(
        self, version_ids: Sequence[UUID] | sa.Select[tuple[UUID]]
    ) -> None:
        copies = tables.search_copies
        await self._connection.execute(
            sa.select(copies.c.index_version_id)
            .where(copies.c.index_version_id.in_(version_ids))
            .order_by(copies.c.index_version_id)
            .with_for_update(key_share=True)
        )

    async def _delete_copy_marks(self, version_ids: Sequence[UUID]) -> None:
        """물러난 버전의 반영 대기 표시를 지운다. 버전 행을 고친 뒤에 부른다. 표시를 지우는 작업
        단위는 그 버전의 사본 상태 줄을 먼저 고치는 잠금으로 잡는다(qdrant-search 명세 "반영 대기
        표시"). 표시를 남기는 문장이 버전 행을 함께 읽는 잠금으로 잡으므로, 버전 행을 고친 뒤에
        지우면 물러난 버전에 표시가 남지 않는다."""
        if not version_ids:
            return
        await self._lock_search_copies(version_ids)
        marks = tables.search_copy_marks
        await self._connection.execute(
            sa.delete(marks).where(marks.c.index_version_id.in_(version_ids))
        )

    async def switch_current_version(self, knowledge_base_id: UUID, new_version_id: UUID) -> None:
        old = await self._connection.scalar(
            sa.select(tables.knowledge_bases.c.current_index_version_id).where(
                tables.knowledge_bases.c.id == knowledge_base_id
            )
        )
        if old is not None and old != new_version_id:
            await self.retire_index_version(old)
        await self._connection.execute(
            sa.update(tables.index_versions)
            .where(tables.index_versions.c.id == new_version_id)
            .values(status=IndexVersionStatus.CURRENT.value)
        )
        await self._connection.execute(
            sa.update(tables.knowledge_bases)
            .where(tables.knowledge_bases.c.id == knowledge_base_id)
            .values(current_index_version_id=new_version_id)
        )
