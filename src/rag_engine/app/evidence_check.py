"""기대 근거를 지금 문서에 대어 본다(eval-screen 명세 "기대 근거의 확인").

문서가 있는지, 삭제됐는지, 지식베이스에 드는지는 부를 때마다 문서 표에서 읽는다. 글귀와 쪽은 문서의
파싱 결과가 지난 확인 뒤에 다시 만들어졌을 때만 본문을 읽어 찾고, 그 결과를 기대 근거 행에 적는다.
글귀는 평가의 채점과 같은 방식(NFC, 공백을 모두 지운 부분 문자열)으로 찾는다.

본문에서 찾는 계산은 다른 스레드에서, 어떤 행도 잠그지 않은 채 한다. 결과를 적는 작업 단위만 세트
행을 함께 읽는 잠금으로 잡는다. 그사이에 질의가 수정됐으면 그 행이 없어져 옛 글귀의 결과는 적히지
않는다.
"""

import asyncio
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched
from typing import Final
from uuid import UUID

from rag_engine.app.eval_passages import normalize_text
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence
from rag_engine.domain.evidence_check import (
    DocumentText,
    EvidenceAssessment,
    EvidenceDocument,
    LocationCheck,
    StoredEvidence,
)
from rag_engine.domain.ports import Transaction, UnitOfWork

# 본문을 한 번에 읽는 문서의 수. 큰 문서가 많은 세트에서 본문을 모두 메모리에 올리지 않는다.
_TEXT_BATCH: Final = 20


@dataclass(frozen=True, slots=True)
class CheckTarget:
    """지식베이스에 없는 문서를 가릴 때 대어 볼 지식베이스와 거기 든 그룹들."""

    id: UUID
    name: str
    group_ids: frozenset[UUID]


async def read_check_target(transaction: Transaction, set_id: UUID) -> CheckTarget | None:
    """그 세트로 가장 최근에 평가를 시작한 지식베이스. 평가를 돌린 적이 없으면 `None`이다."""
    knowledge_base_id = await transaction.evaluation_sets.find_last_evaluated_knowledge_base(set_id)
    if knowledge_base_id is None:
        return None
    knowledge_base = await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id)
    if knowledge_base is None:
        return None
    groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base_id)
    return CheckTarget(
        knowledge_base.id, knowledge_base.name, frozenset(group.id for group in groups)
    )


async def check_and_record_evidence(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    evidence: Collection[ExpectedEvidence],
    stored: Sequence[StoredEvidence],
) -> EvidenceAssessment:
    """한 세트의 기대 근거를 대어 보고, 새로 찾은 결과를 `stored`의 행에 적는다."""
    assessment = await assess_evidence(unit_of_work, evidence, known_checks(stored))
    await _record(unit_of_work, set_id, stored, assessment)
    return assessment


async def assess_evidence(
    unit_of_work: UnitOfWork,
    evidence: Collection[ExpectedEvidence],
    known: Mapping[ExpectedEvidence, LocationCheck],
) -> EvidenceAssessment:
    """기대 근거들을 지금 문서에 대어 본다. `known`은 지난 확인의 결과이고, 문서의 파싱 결과가
    그대로면 본문을 다시 읽지 않고 그 결과를 쓴다. 아무것도 적지 않는다."""
    if not evidence:
        return EvidenceAssessment({}, {})
    async with unit_of_work.begin() as transaction:
        documents = await transaction.evaluation_queries.find_documents(
            (item.source, item.key) for item in evidence
        )
    checks: dict[ExpectedEvidence, LocationCheck] = {}
    outdated: defaultdict[UUID, list[ExpectedEvidence]] = defaultdict(list)
    for item in dict.fromkeys(evidence):
        document = documents.get((item.source, item.key))
        if document is None or not _has_location(item, document):
            continue
        check = known.get(item)
        if check is not None and check.parsed_at == document.parsed_at:
            checks[item] = check
        else:
            outdated[document.id].append(item)
    return EvidenceAssessment(documents, checks | await _locate(unit_of_work, outdated))


def known_checks(stored: Sequence[StoredEvidence]) -> dict[ExpectedEvidence, LocationCheck]:
    """저장된 확인 결과. 같은 기대 근거가 여러 질의에 있으면 가장 나중에 파싱한 것의 결과다."""
    known: dict[ExpectedEvidence, LocationCheck] = {}
    for row in stored:
        if row.check is None:
            continue
        other = known.get(row.evidence)
        if other is None or other.parsed_at < row.check.parsed_at:
            known[row.evidence] = row.check
    return known


def _has_location(evidence: ExpectedEvidence, document: EvidenceDocument) -> bool:
    """본문에 대어 볼 것이 있는지. 삭제된 문서와 파싱을 마치지 않은 문서는 보지 않는다."""
    return (
        evidence.kind is not EvidenceKind.DOCUMENT
        and not document.deleted
        and document.parsed_at is not None
    )


async def _locate(
    unit_of_work: UnitOfWork, wanted: Mapping[UUID, Sequence[ExpectedEvidence]]
) -> dict[ExpectedEvidence, LocationCheck]:
    checks: dict[ExpectedEvidence, LocationCheck] = {}
    for document_ids in batched(wanted, _TEXT_BATCH):
        async with unit_of_work.begin() as transaction:
            texts = await transaction.documents.read_texts(document_ids)
        checks |= await asyncio.to_thread(_find_in_texts, texts, wanted)
    return checks


def _find_in_texts(
    texts: Mapping[UUID, DocumentText], wanted: Mapping[UUID, Sequence[ExpectedEvidence]]
) -> dict[ExpectedEvidence, LocationCheck]:
    checks: dict[ExpectedEvidence, LocationCheck] = {}
    for document_id, text in texts.items():
        body = normalize_text(text.text)
        for item in wanted[document_id]:
            found = (
                item.page in text.pages
                if item.passage is None
                else normalize_text(item.passage) in body
            )
            checks[item] = LocationCheck(found, text.parsed_at)
    return checks


async def _record(
    unit_of_work: UnitOfWork,
    set_id: UUID,
    stored: Sequence[StoredEvidence],
    assessment: EvidenceAssessment,
) -> None:
    changed: dict[UUID, LocationCheck] = {}
    for row in stored:
        check = assessment.checks.get(row.evidence)
        if check is not None and check != row.check:
            changed[row.id] = check
    if not changed:
        return
    async with unit_of_work.begin() as transaction:
        # 읽는 사이에 세트가 삭제됐으면 적을 행도 없어 아무것도 적히지 않는다.
        await transaction.evaluation_sets.lock_shared(set_id)
        await transaction.evaluation_queries.record_checks(changed)
