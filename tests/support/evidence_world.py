"""기대 근거의 확인을 보는 시험 세계(eval-screen 티켓 05). `pipeline` 픽스처가 세운 원천, 그룹,
지식베이스 위에 문서와 파싱 결과, 평가 세트, 평가 실행의 행을 넣는다.

파싱 결과는 파서를 돌리지 않고 저장소로 직접 넣고, 질의는 저장할 때의 확인을 거치지 않게 저장소로
넣는다. 평가를 시작하는 경로는 아직 없어 실행의 행은 SQL로 넣는다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from tests.records import NOW, make_document
from tests.support.pipeline import Pipeline

from rag_engine.app.evaluation_queries import (
    QueryDraft,
    list_evaluation_queries,
    update_evaluation_query,
)
from rag_engine.app.evaluation_sets import create_evaluation_set
from rag_engine.domain.entities import (
    Block,
    BlockKind,
    Document,
    DocumentContent,
    DocumentStatus,
    Group,
    KnowledgeBase,
    Source,
)
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    EvidenceKind,
    ExpectedEvidence,
    QueryFilter,
    QueryStyle,
)
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork

BODY: Final = "연차휴가는 15일이다."
KEY: Final = "규정.pdf"


def passage(text: str = BODY, key: str = KEY, source: str = "default") -> ExpectedEvidence:
    return ExpectedEvidence(source, key, EvidenceKind.PASSAGE, passage=text)


def page(number: int, key: str = KEY) -> ExpectedEvidence:
    return ExpectedEvidence("default", key, EvidenceKind.PAGE, page=number)


def document_only(key: str = KEY, source: str = "default") -> ExpectedEvidence:
    return ExpectedEvidence(source, key, EvidenceKind.DOCUMENT)


def paragraphs(*texts: str, page: int | None = None) -> list[Block]:
    return [Block(BlockKind.PARAGRAPH, text, None, page, 0) for text in texts]


async def save_content(
    pipeline: Pipeline, document_id: UUID, blocks: Sequence[Block], parsed_at: datetime
) -> None:
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.documents.save_content(
            DocumentContent(
                document_id=document_id,
                parser_name="시험",
                parser_interface_version="1",
                parser_library_version="1",
                blocks=tuple(replace(block, ordinal=n) for n, block in enumerate(blocks)),
                parsed_content_hash="a" * 64,
                text_hash="b" * 64,
                parsed_at=parsed_at,
            )
        )


async def put_document(
    pipeline: Pipeline,
    key: str = KEY,
    blocks: Sequence[Block] | None = None,
    *,
    source: Source | None = None,
    group: Group | None = None,
    fields: Mapping[str, object] | None = None,
) -> Document:
    """문서를 넣고, `blocks`를 주면 `NOW`에 파싱을 마친 문서로 만든다. `fields`는 문서의 칸을
    덮는다."""
    status = DocumentStatus.RECEIVED if blocks is None else DocumentStatus.PARSED
    document = make_document(
        source or pipeline.source,
        group or pipeline.group,
        key,
        **{"status": status, **(fields or {})},
    )
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.documents.add(document)
    if blocks is not None:
        await save_content(pipeline, document.id, blocks, NOW)
    return document


async def put_set(pipeline: Pipeline, *queries: Sequence[ExpectedEvidence]) -> UUID:
    """질의마다 기대 근거의 목록을 받아 세트를 만들고 세트의 ID를 낸다."""
    created = await create_evaluation_set(pipeline.unit_of_work, f"세트 {new_id()}", "", NOW)
    async with pipeline.unit_of_work.begin() as transaction:
        for position, evidence in enumerate(queries):
            await transaction.evaluation_queries.add(
                EvaluationQuery(
                    id=new_id(),
                    eval_set_id=created.id,
                    position=position,
                    query=f"{position}번 질의",
                    style=QueryStyle.KEYWORD,
                    style_auto=False,
                    tags=(),
                    evidence=tuple(evidence),
                    fingerprint="f",
                )
            )
    return created.id


async def put_run(
    pipeline: Pipeline,
    set_id: UUID,
    knowledge_base: KnowledgeBase,
    *,
    at: datetime = NOW,
    status: str = "completed",
) -> None:
    """`at`에 요청한 실행의 행을 넣는다. 돌고 있거나 끝난 실행에만 돌기 시작한 때를 적는다."""
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO eval_runs (id, eval_set_id, knowledge_base_id, status, rerank,"
                " started_by_kind, started_by_name, requested_at, started_at)"
                " VALUES (:id, :set_id, :knowledge_base_id, :status, false, 'account', 'bob', :at,"
                " :started_at)"
            ),
            {
                "id": new_id(),
                "set_id": set_id,
                "knowledge_base_id": knowledge_base.id,
                "status": status,
                "at": at,
                "started_at": at if status in ("running", "completed") else None,
            },
        )


async def problems(
    pipeline: Pipeline, set_id: UUID, unit_of_work: UnitOfWork | None = None
) -> list[list[EvidenceProblem | None]]:
    """세트의 질의 목록을 읽어, 질의마다 기대 근거의 까닭을 적은 차례로 낸다."""
    found = await list_evaluation_queries(
        unit_of_work or pipeline.unit_of_work, set_id, QueryFilter(), 200, None
    )
    return [[item.problem_of(evidence) for evidence in item.query.evidence] for item in found]


async def edit_evidence(
    unit_of_work: UnitOfWork, set_id: UUID, *evidence: ExpectedEvidence
) -> None:
    """세트의 첫 질의를 이 기대 근거로 고친다."""
    async with unit_of_work.begin() as transaction:
        [first] = await transaction.evaluation_queries.list_page(set_id, QueryFilter(), 1, None)
    draft = QueryDraft("고친 질의", QueryStyle.KEYWORD, (), evidence)
    await update_evaluation_query(
        unit_of_work, lambda _text: QueryStyle.KEYWORD, set_id, first.id, draft, now=NOW
    )


async def recorded_checks(pipeline: Pipeline) -> list[bool | None]:
    """기대 근거의 행에 적힌 확인 결과를 ID 순으로 낸다."""
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT check_found FROM eval_evidence ORDER BY id")
        )
        return [row[0] for row in rows]
