"""평가 세트를 만들고 보고 이름과 설명을 고치고 삭제하는 유스케이스(eval-screen 명세 "평가 세트",
"관리 API").

이름과 설명의 규칙에 어긋나면 422 `validation_error`, 이름이 겹치면 409
`evaluation_set_name_taken`, 없는 세트면 404 `evaluation_set_not_found`다. 이름과 설명만 고치면
세트의 "수정한 때"는 그대로다. 삭제는 세트 행을 잠그고 한다. 대기 중이거나 도는 평가가 있으면 409
`evaluation_in_progress`로 거절하고, 끝난 실행은 세트와 함께 삭제된다.

세트를 읽으면 질의의 수와, 기대 근거가 지금 문서와 맞지 않는 질의의 수를 센다. 목록은 평가를 돌린
지식베이스를, 세트 하나는 쓰인 꼬리표와 세트의 문서가 지식베이스마다 몇 건 들어 있는지를 더 낸다
(명세 "관리 API"의 화면이 쓰는 값). 읽으면서 확인 결과를 적는다.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.admin_knowledge_bases import version_numbers
from rag_engine.app.evidence_check import (
    CheckTarget,
    check_and_record_evidence,
    read_check_target,
)
from rag_engine.app.knowledge_base_checks import checked_description
from rag_engine.domain.entities import IndexVersionStatus
from rag_engine.domain.errors import (
    ErrorCode,
    EvaluationInProgressError,
    EvaluationSetNameTakenError,
    InvalidInput,
    RequestError,
)
from rag_engine.domain.evaluation_queries import ExpectedEvidence
from rag_engine.domain.evaluation_runs import DeletionImpact, RunOwner
from rag_engine.domain.evaluation_sets import EvaluationSet, normalize_evaluation_set_name
from rag_engine.domain.evidence_check import (
    EvidenceAssessment,
    EvidenceProblem,
    StoredEvidence,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork
from rag_engine.domain.resource_names import InvalidResourceName

_NAME_KIND: Final = "invalid_name"


@dataclass(frozen=True, slots=True)
class EvidenceAttention:
    """기대 근거가 지금 문서와 맞지 않는 질의의 수. `counts`는 까닭마다 그 까닭이 있는 질의의 수이고
    없는 까닭은 들지 않는다. 한 질의에 까닭이 여럿이면 까닭마다 한 번씩 센다. `target`은
    지식베이스에 없는 문서를 가릴 때 댄 지식베이스다."""

    query_count: int
    counts: Mapping[EvidenceProblem, int]
    target: CheckTarget | None


@dataclass(frozen=True, slots=True)
class KnowledgeBaseCoverage:
    """지식베이스 하나의 지금 상태와, 세트의 문서 가운데 거기 든 것의 수. 현재 색인 버전이
    없으면 `current_version_number`가 `None`이다."""

    id: UUID
    name: str
    current_version_number: int | None
    reranker_enabled: bool
    reindexing: bool
    document_count: int


@dataclass(frozen=True, slots=True)
class EvaluationSetReport:
    """`document_count`는 세트의 기대 근거가 가리키는 서로 다른 문서의 수다. 없거나 삭제된 문서도
    센다. `tags`는 세트의 질의에 붙은 꼬리표를 한 번씩, 글자 순으로 든다.
    `deletion`은 삭제 확인 창이 쓰는 것이다."""

    evaluation_set: EvaluationSet
    query_count: int
    tags: tuple[str, ...]
    document_count: int
    attention: EvidenceAttention
    knowledge_bases: tuple[KnowledgeBaseCoverage, ...]
    deletion: DeletionImpact


@dataclass(frozen=True, slots=True)
class EvaluatedKnowledgeBase:
    id: UUID
    name: str


@dataclass(frozen=True, slots=True)
class EvaluationSetSummary:
    """세트의 목록 한 줄. `needs_check_count`는 확인이 필요한 질의의 수이고,
    `evaluated_knowledge_bases`는 평가를 돌렸거나 돌리려고 대기 중인 지식베이스를 이름순으로
    든다."""

    evaluation_set: EvaluationSet
    query_count: int
    needs_check_count: int
    evaluated_knowledge_bases: tuple[EvaluatedKnowledgeBase, ...]


@dataclass(frozen=True, slots=True)
class EvaluationSetList:
    """목록의 한 쪽. `total`은 쪽과 무관한 세트의 전체 수다."""

    total: int
    summaries: tuple[EvaluationSetSummary, ...]


@dataclass(frozen=True, slots=True)
class _CheckedSet:
    stored: Sequence[StoredEvidence]
    assessment: EvidenceAssessment
    attention: EvidenceAttention


def set_not_found() -> RequestError:
    return RequestError(ErrorCode.EVALUATION_SET_NOT_FOUND, "그런 평가 세트가 없다")


def name_taken() -> RequestError:
    return RequestError(ErrorCode.EVALUATION_SET_NAME_TAKEN, "같은 이름의 평가 세트가 이미 있다")


def _checked_name(name: str) -> str:
    try:
        return normalize_evaluation_set_name(name)
    except InvalidResourceName as error:
        raise InvalidInput(("name",), _NAME_KIND, str(error)) from None


def new_evaluation_set(name: str, description: str, now: datetime) -> EvaluationSet:
    """저장하기 전의 새 세트. 이름과 설명이 규칙에 어긋나면 422 `validation_error`다."""
    return EvaluationSet(
        id=new_id(),
        name=_checked_name(name),
        description=checked_description(description),
        modified_at=now,
        created_at=now,
    )


async def create_evaluation_set(
    unit_of_work: UnitOfWork, name: str, description: str, now: datetime
) -> EvaluationSet:
    """질의가 없는 평가 세트를 만든다. "수정한 때"는 만든 때에서 시작한다."""
    created = new_evaluation_set(name, description, now)
    try:
        async with unit_of_work.begin() as transaction:
            await transaction.evaluation_sets.add(created)
    except EvaluationSetNameTakenError:
        raise name_taken() from None
    return created


async def list_evaluation_sets(
    unit_of_work: UnitOfWork, limit: int, after: UUID | None
) -> EvaluationSetList:
    async with unit_of_work.begin() as transaction:
        total = await transaction.evaluation_sets.count()
        found = await transaction.evaluation_sets.list_recent(limit, after)
        knowledge_bases = await transaction.catalog.list_knowledge_bases()
    names = {knowledge_base.id: knowledge_base.name for knowledge_base in knowledge_bases}
    # 세트마다 따로 확인한다. 세트 둘의 행을 한 작업 단위에서 잡으면 잠금의 차례를 정해야 한다.
    summaries = [await _summary(unit_of_work, item, names) for item in found]
    return EvaluationSetList(total=total, summaries=tuple(summaries))


async def _summary(
    unit_of_work: UnitOfWork, item: EvaluationSet, names: Mapping[UUID, str]
) -> EvaluationSetSummary:
    checked = await _check_set(unit_of_work, item.id)
    async with unit_of_work.begin() as transaction:
        query_count = await transaction.evaluation_queries.count(item.id)
        evaluated = await transaction.evaluation_sets.list_evaluated_knowledge_bases(item.id)
    # 목록을 읽은 뒤에 만든 지식베이스는 이름이 없어 이번 응답에서 빠진다.
    lines = [
        EvaluatedKnowledgeBase(knowledge_base_id, names[knowledge_base_id])
        for knowledge_base_id in evaluated
        if knowledge_base_id in names
    ]
    return EvaluationSetSummary(
        evaluation_set=item,
        query_count=query_count,
        needs_check_count=checked.attention.query_count,
        evaluated_knowledge_bases=tuple(sorted(lines, key=lambda line: line.name)),
    )


async def get_evaluation_set(unit_of_work: UnitOfWork, set_id: UUID) -> EvaluationSetReport:
    async with unit_of_work.begin() as transaction:
        found = await transaction.evaluation_sets.get(set_id)
    if found is None:
        raise set_not_found()
    checked = await _check_set(unit_of_work, set_id)
    async with unit_of_work.begin() as transaction:
        query_count = await transaction.evaluation_queries.count(set_id)
        tags = await transaction.evaluation_queries.list_tags(set_id)
        knowledge_bases = await _coverage(transaction, checked.assessment)
        deletion = await transaction.evaluation_runs.deletion_impact(RunOwner(eval_set_id=set_id))
    return EvaluationSetReport(
        evaluation_set=found,
        query_count=query_count,
        tags=tuple(tags),
        document_count=len({(row.evidence.source, row.evidence.key) for row in checked.stored}),
        attention=checked.attention,
        knowledge_bases=knowledge_bases,
        deletion=deletion,
    )


async def update_evaluation_set(
    unit_of_work: UnitOfWork, set_id: UUID, *, name: str | None, description: str | None
) -> EvaluationSet:
    """보낸 칸만 고친다. "수정한 때"는 바꾸지 않는다."""
    new_name = None if name is None else _checked_name(name)
    new_description = None if description is None else checked_description(description)
    try:
        async with unit_of_work.begin() as transaction:
            current = await _locked(transaction, set_id)
            changed = replace(
                current,
                name=current.name if new_name is None else new_name,
                description=current.description if new_description is None else new_description,
            )
            await transaction.evaluation_sets.update(changed)
    except EvaluationSetNameTakenError:
        raise name_taken() from None
    return changed


async def delete_evaluation_set(unit_of_work: UnitOfWork, set_id: UUID) -> None:
    async with unit_of_work.begin() as transaction:
        await _locked(transaction, set_id)
        # 일정과 실행의 행은 지우기 전에 잠근다. 대기 중이거나 도는 평가가 있으면 거절한다.
        blocking = await transaction.evaluation_runs.lock_for_deletion(RunOwner(eval_set_id=set_id))
        if blocking:
            raise EvaluationInProgressError(tuple(run.id for run in blocking))
        await transaction.evaluation_sets.delete(set_id)


async def _check_set(unit_of_work: UnitOfWork, set_id: UUID) -> _CheckedSet:
    async with unit_of_work.begin() as transaction:
        stored = await transaction.evaluation_queries.list_set_evidence(set_id)
        target = await read_check_target(transaction, set_id)
    assessment = await check_and_record_evidence(
        unit_of_work, set_id, [row.evidence for row in stored], stored
    )
    rows = [(row.query_id, row.evidence) for row in stored]
    return _CheckedSet(stored, assessment, evidence_attention(rows, assessment, target))


def evidence_attention(
    rows: Sequence[tuple[UUID, ExpectedEvidence]],
    assessment: EvidenceAssessment,
    target: CheckTarget | None,
) -> EvidenceAttention:
    """(질의 ID, 기대 근거)의 `rows` 가운데 맞지 않는 것이 있는 질의를 센다."""
    group_ids = None if target is None else target.group_ids
    found = {
        (query_id, problem)
        for query_id, evidence in rows
        if (problem := assessment.problem_of(evidence, group_ids)) is not None
    }
    counts = Counter(problem for _, problem in found)
    return EvidenceAttention(
        query_count=len({query_id for query_id, _ in found}),
        counts={problem: counts[problem] for problem in EvidenceProblem if counts[problem] > 0},
        target=target,
    )


async def _coverage(
    transaction: Transaction, assessment: EvidenceAssessment
) -> tuple[KnowledgeBaseCoverage, ...]:
    documents_by_group = Counter(
        document.group_id for document in assessment.documents.values() if not document.deleted
    )
    lines: list[KnowledgeBaseCoverage] = []
    for knowledge_base in await transaction.catalog.list_knowledge_bases():
        versions = await transaction.catalog.list_index_versions(knowledge_base.id)
        groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base.id)
        numbers = version_numbers(versions)
        current = next((v for v in versions if v.status is IndexVersionStatus.CURRENT), None)
        lines.append(
            KnowledgeBaseCoverage(
                id=knowledge_base.id,
                name=knowledge_base.name,
                current_version_number=None if current is None else numbers[current.id],
                reranker_enabled=knowledge_base.reranker_enabled,
                reindexing=any(v.status is IndexVersionStatus.BUILDING for v in versions),
                document_count=sum(documents_by_group[group.id] for group in groups),
            )
        )
    return tuple(lines)


async def _locked(transaction: Transaction, set_id: UUID) -> EvaluationSet:
    found = await transaction.evaluation_sets.lock(set_id)
    if found is None:
        raise set_not_found()
    return found
