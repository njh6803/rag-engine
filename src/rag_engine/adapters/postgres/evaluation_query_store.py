"""`EvaluationQueryStore` 어댑터. 평가 세트의 질의와 기대 근거의 표(`eval_queries`,
`eval_evidence`)다(eval-screen 명세 "데이터 모델과 마이그레이션").

질의와 기대 근거는 한 문장으로 함께 읽는다. 문장을 나누면 그사이에 끝난 수정 때문에 앞 질의의
글에 뒤 질의의 근거가 붙을 수 있다.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.entities import DocumentStatus
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    EvidenceKind,
    ExpectedEvidence,
    QueryFilter,
    QueryStyle,
    TagPresence,
)
from rag_engine.domain.evidence_check import EvidenceDocument, LocationCheck, StoredEvidence
from rag_engine.domain.identifiers import new_id

_QUERIES: Final = tables.eval_queries.c
_EVIDENCE: Final = tables.eval_evidence.c


class PostgresEvaluationQueryStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def count(self, set_id: UUID) -> int:
        statement = (
            sa.select(sa.func.count())
            .select_from(tables.eval_queries)
            .where(_QUERIES.eval_set_id == set_id)
        )
        return (await self._connection.execute(statement)).scalar_one()

    async def list_tags(self, set_id: UUID) -> list[str]:
        tag = sa.func.unnest(_QUERIES.tags).label("tag")
        found = sa.select(tag).where(_QUERIES.eval_set_id == set_id).subquery()
        statement = sa.select(found.c.tag).distinct().order_by(found.c.tag)
        return list((await self._connection.execute(statement)).scalars())

    async def next_position(self, set_id: UUID) -> int:
        statement = sa.select(sa.func.coalesce(sa.func.max(_QUERIES.position), 0) + 1).where(
            _QUERIES.eval_set_id == set_id
        )
        return (await self._connection.execute(statement)).scalar_one()

    async def list_fingerprints(self, set_id: UUID) -> list[str]:
        statement = sa.select(_QUERIES.fingerprint).where(_QUERIES.eval_set_id == set_id)
        return list((await self._connection.execute(statement)).scalars())

    async def add(self, query: EvaluationQuery) -> None:
        await self.add_many([query])

    async def add_many(self, queries: Sequence[EvaluationQuery]) -> None:
        if not queries:
            return
        await self._connection.execute(
            sa.insert(tables.eval_queries),
            [
                {
                    "id": query.id,
                    "eval_set_id": query.eval_set_id,
                    "position": query.position,
                    "query": query.query,
                    "style": query.style.value,
                    "style_auto": query.style_auto,
                    "tags": list(query.tags),
                    "fingerprint": query.fingerprint,
                }
                for query in queries
            ],
        )
        await self._insert_evidence(queries)

    async def get(self, set_id: UUID, query_id: UUID) -> EvaluationQuery | None:
        page = sa.select(tables.eval_queries).where(
            _QUERIES.eval_set_id == set_id, _QUERIES.id == query_id
        )
        found = await self._read(page)
        return found[0] if found else None

    async def list_page(
        self, set_id: UUID, query_filter: QueryFilter, limit: int | None, after: UUID | None
    ) -> list[EvaluationQuery]:
        page = (
            sa.select(tables.eval_queries)
            .where(_QUERIES.eval_set_id == set_id, *_conditions(query_filter))
            .order_by(_QUERIES.position, _QUERIES.id)
            .limit(limit)
        )
        if after is not None:
            page = page.where(_after(set_id, after))
        return await self._read(page)

    async def list_matching(
        self, set_id: UUID, query_ids: Collection[UUID], texts: Collection[str]
    ) -> list[EvaluationQuery]:
        page = (
            sa.select(tables.eval_queries)
            .where(
                _QUERIES.eval_set_id == set_id,
                sa.or_(_QUERIES.id.in_(query_ids), _QUERIES.query.in_(texts)),
            )
            .order_by(_QUERIES.position, _QUERIES.id)
        )
        return await self._read(page)

    async def replace(self, query: EvaluationQuery) -> None:
        await self._connection.execute(
            sa.update(tables.eval_queries)
            .where(_QUERIES.id == query.id)
            .values(
                query=query.query,
                style=query.style.value,
                style_auto=query.style_auto,
                tags=list(query.tags),
                fingerprint=query.fingerprint,
            )
        )
        await self._connection.execute(
            sa.delete(tables.eval_evidence).where(_EVIDENCE.query_id == query.id)
        )
        await self._insert_evidence([query])

    async def delete(self, query_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.eval_queries).where(_QUERIES.id == query_id)
        )

    async def delete_all(self, set_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.eval_queries).where(_QUERIES.eval_set_id == set_id)
        )

    async def list_set_evidence(self, set_id: UUID) -> list[StoredEvidence]:
        return await self._stored(_QUERIES.eval_set_id == set_id)

    async def list_query_evidence(self, query_ids: Sequence[UUID]) -> list[StoredEvidence]:
        return await self._stored(_QUERIES.id == sa.any_(sa.cast(list(query_ids), ARRAY(sa.Uuid))))

    async def record_checks(self, checks: Mapping[UUID, LocationCheck]) -> None:
        ids = list(checks)
        await self._connection.execute(
            sa.select(_EVIDENCE.id)
            .where(_EVIDENCE.id == sa.any_(sa.cast(ids, ARRAY(sa.Uuid))))
            .order_by(_EVIDENCE.id)
            .with_for_update(key_share=True)
        )
        results = (
            sa.func.unnest(
                sa.cast(ids, ARRAY(sa.Uuid)),
                sa.cast([check.found for check in checks.values()], ARRAY(sa.Boolean)),
                sa.cast(
                    [check.parsed_at for check in checks.values()],
                    ARRAY(sa.DateTime(timezone=True)),
                ),
            )
            .table_valued("id", "found", "parsed_at", name="results")
            .render_derived()
        )
        await self._connection.execute(
            sa.update(tables.eval_evidence)
            .where(_EVIDENCE.id == results.c.id)
            .values(check_found=results.c.found, checked_parsed_at=results.c.parsed_at)
        )

    async def find_documents(
        self, locators: Iterable[tuple[str, str]]
    ) -> dict[tuple[str, str], EvidenceDocument]:
        wanted = list(set(locators))
        # 세트 하나의 기대 근거가 수만 건일 수 있어 짝마다 바인드 변수를 쓰지 않고 배열 둘로 넘긴다.
        pairs = (
            sa.func.unnest(
                sa.cast([source for source, _ in wanted], ARRAY(sa.Text)),
                sa.cast([key for _, key in wanted], ARRAY(sa.Text)),
            )
            .table_valued("source", "key", name="wanted")
            .render_derived()
        )
        sources, documents = tables.sources, tables.documents
        contents = tables.document_contents
        statement = sa.select(
            sources.c.name,
            documents.c.key,
            documents.c.id,
            documents.c.group_id,
            sa.or_(sources.c.deleted_at.is_not(None), documents.c.deleted_at.is_not(None)).label(
                "deleted"
            ),
            contents.c.parsed_at,
        ).select_from(
            pairs.join(sources, sources.c.name == pairs.c.source)
            .join(
                documents,
                sa.and_(documents.c.source_id == sources.c.id, documents.c.key == pairs.c.key),
            )
            # 기다리거나 실패했거나 건너뛴 문서에 남은 옛 파싱 결과는 지금 내용의 것이 아닐 수 있다.
            .outerjoin(
                contents,
                sa.and_(
                    contents.c.document_id == documents.c.id,
                    documents.c.status == DocumentStatus.PARSED.value,
                ),
            )
        )
        rows = await self._connection.execute(statement)
        return {
            (row["name"], row["key"]): EvidenceDocument(
                id=row["id"],
                group_id=row["group_id"],
                deleted=row["deleted"],
                parsed_at=row["parsed_at"],
            )
            for row in rows.mappings()
        }

    async def _stored(self, condition: sa.ColumnElement[bool]) -> list[StoredEvidence]:
        statement = (
            sa.select(tables.eval_evidence)
            .join(tables.eval_queries, _QUERIES.id == _EVIDENCE.query_id)
            .where(condition)
            .order_by(_QUERIES.position, _QUERIES.id, _EVIDENCE.position)
        )
        rows = await self._connection.execute(statement)
        return [
            StoredEvidence(row["id"], row["query_id"], _evidence(row), _check(row))
            for row in rows.mappings()
        ]

    async def _insert_evidence(self, queries: Sequence[EvaluationQuery]) -> None:
        await self._connection.execute(
            sa.insert(tables.eval_evidence),
            [
                {
                    "id": new_id(),
                    "query_id": query.id,
                    "position": position,
                    "source_name": evidence.source,
                    "document_key": evidence.key,
                    "kind": evidence.kind.value,
                    "passage": evidence.passage,
                    "page": evidence.page,
                }
                for query in queries
                for position, evidence in enumerate(query.evidence)
            ],
        )

    async def _read(self, page: sa.Select[tuple[object, ...]]) -> list[EvaluationQuery]:
        """`page`가 고른 질의를 차례대로, 기대 근거를 붙여 읽는다."""
        chosen = page.subquery()
        statement = (
            sa.select(
                chosen,
                _EVIDENCE.source_name,
                _EVIDENCE.document_key,
                _EVIDENCE.kind,
                _EVIDENCE.passage,
                _EVIDENCE.page,
            )
            .select_from(chosen.outerjoin(tables.eval_evidence, _EVIDENCE.query_id == chosen.c.id))
            .order_by(chosen.c.position, chosen.c.id, _EVIDENCE.position)
        )
        rows = (await self._connection.execute(statement)).mappings().all()
        headers: dict[UUID, sa.RowMapping] = {}
        evidence: dict[UUID, list[ExpectedEvidence]] = {}
        for row in rows:
            headers.setdefault(row["id"], row)
            found = evidence.setdefault(row["id"], [])
            # 근거가 없는 질의는 바깥 결합의 근거 칸이 모두 비어 온다.
            if row["kind"] is not None:
                found.append(_evidence(row))
        return [_query(row, evidence[query_id]) for query_id, row in headers.items()]


def _evidence(row: sa.RowMapping) -> ExpectedEvidence:
    return ExpectedEvidence(
        row["source_name"],
        row["document_key"],
        EvidenceKind(row["kind"]),
        passage=row["passage"],
        page=row["page"],
    )


def _check(row: sa.RowMapping) -> LocationCheck | None:
    if row["checked_parsed_at"] is None:
        return None
    return LocationCheck(row["check_found"], row["checked_parsed_at"])


def _query(row: sa.RowMapping, evidence: list[ExpectedEvidence]) -> EvaluationQuery:
    return EvaluationQuery(
        id=row["id"],
        eval_set_id=row["eval_set_id"],
        position=row["position"],
        query=row["query"],
        style=QueryStyle(row["style"]),
        style_auto=row["style_auto"],
        tags=tuple(row["tags"]),
        evidence=tuple(evidence),
        fingerprint=row["fingerprint"],
    )


def _conditions(query_filter: QueryFilter) -> list[sa.ColumnElement[bool]]:
    conditions: list[sa.ColumnElement[bool]] = []
    if query_filter.style is not None:
        conditions.append(_QUERIES.style == query_filter.style.value)
    if query_filter.tag is not None:
        conditions.append(sa.literal(query_filter.tag) == sa.any_(_QUERIES.tags))
    if query_filter.presence is TagPresence.UNTAGGED:
        conditions.append(sa.func.cardinality(_QUERIES.tags) == 0)
    if query_filter.evidence_kind is not None:
        conditions.append(
            sa.exists().where(
                _EVIDENCE.query_id == _QUERIES.id,
                _EVIDENCE.kind == query_filter.evidence_kind.value,
            )
        )
    return conditions


def _after(set_id: UUID, after: UUID) -> sa.ColumnElement[bool]:
    """`after`의 질의보다 뒤. 그 질의가 삭제됐으면 ID가 그보다 큰 것이다. ID는 시간 순(UUIDv7)이고
    세트를 잠근 채 만들어, 서버의 시계가 뒤로 가지 않는 동안 ID의 차례가 세트 안의 차례와 같다."""
    anchor = (
        sa.select(_QUERIES.position)
        .where(_QUERIES.eval_set_id == set_id, _QUERIES.id == after)
        .scalar_subquery()
    )
    return sa.or_(_QUERIES.position > anchor, sa.and_(anchor.is_(None), _QUERIES.id > after))
