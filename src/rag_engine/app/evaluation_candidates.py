"""빠진 정답 후보를 읽고 기대 근거에 추가하는 유스케이스(eval-screen 티켓 25, 명세 "빠진 정답
후보", "일이 겹칠 때").

후보는 판정이 끝남인 실행에서만 낸다. 끝까지 돌지 않은 실행은 `evaluation_not_completed`로
거절하고, 끝났는데 판정이 끝남이 아닌 실행은 목록이 비어 있다.

추가할 질의는 `query_for_addition`이 가린다. 더할 기대 근거는 그 조각의 글과 지금의 문서에 모두
맞아야 한다. 같은 기대 근거가 질의에 이미 있으면 세트를 바꾸지 않고 성공이다. 어느 쪽이든 조각의
줄에 추가한 때와 사람을 적는다. 실행의 지표는 바뀌지 않는다.

추가는 세트 행을 잠근 뒤 실행 행을 잠근다. 세트를 고치는 다른 요청과는 세트 행에서, 판정을 새로
걸거나 문서를 완전히 지우는 일과는 실행 행에서 차례가 선다. 문서의 본문을 읽는 확인은 잠금을 쥐기
전에 끝낸다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from rag_engine.app.eval_metrics import passage_reaches
from rag_engine.app.evaluation_comparison import RUN_NOT_FOUND, completed_run
from rag_engine.app.evaluation_runs import current_documents
from rag_engine.app.evidence_check import assess_evidence
from rag_engine.domain.errors import ErrorCode, EvidenceRefusedError, InvalidInput, RequestError
from rag_engine.domain.evaluation_judgments import JudgmentStatus
from rag_engine.domain.evaluation_queries import (
    MAX_EVIDENCE,
    EvaluationQuery,
    EvidenceKind,
    ExpectedEvidence,
    InvalidQueryValue,
    checked_evidence,
    query_fingerprint,
    tidy_filter_tag,
)
from rag_engine.domain.evaluation_runs import (
    EvaluationRun,
    EvidenceAddition,
    MissingCandidate,
    RunHit,
    RunQueryFilter,
    Starter,
    query_for_addition,
)
from rag_engine.domain.ports import Transaction, UnitOfWork


@dataclass(frozen=True, slots=True)
class CandidateView:
    """후보 하나와, 지금 추가하면 기대 근거가 더해질 세트의 질의(`target`. 찾지 못하면 `None`),
    후보의 조각과 그 질의의 기대 근거가 가리키는 문서 가운데 지금 있는 것의 UUID."""

    candidate: MissingCandidate
    target: EvaluationQuery | None
    document_ids: Mapping[tuple[str, str], UUID]

    def document_id_of(self, source: str, key: str) -> UUID | None:
        """그 원천의 그 키의 문서가 지금 있으면 그 UUID."""
        return self.document_ids.get((source, key))

    @property
    def document_id(self) -> UUID | None:
        """후보 조각의 문서가 지금도 있으면 그 UUID. 지워졌거나 같은 키의 다른 문서가 됐으면
        `None`이다."""
        hit = self.candidate.hit
        current = self.document_id_of(hit.source, hit.key)
        return current if current == hit.document_id else None


async def list_evaluation_candidates(
    unit_of_work: UnitOfWork,
    run_id: UUID,
    query_filter: RunQueryFilter,
    limit: int,
    after: UUID | None,
) -> list[CandidateView]:
    """순위가 위인 것부터 낸다. 부르는 쪽은 거르는 조건 가운데 문체와 꼬리표의 칸만 채운다."""
    if query_filter.tag is not None:
        query_filter = replace(query_filter, tag=tidy_filter_tag(query_filter.tag))
    async with unit_of_work.begin() as transaction:
        run = await completed_run(transaction, run_id)
        if run.judgment.status is not JudgmentStatus.COMPLETED:
            return []
        found = await transaction.evaluation_runs.list_candidates(
            run_id, query_filter, limit, after
        )
        return await _views(transaction, run, found)


async def add_candidate_evidence(
    unit_of_work: UnitOfWork,
    run_id: UUID,
    hit_id: UUID,
    *,
    kind: EvidenceKind,
    passage: str | None,
    added_by: Starter,
    now: datetime,
) -> CandidateView:
    """후보의 조각을 글귀(`passage`)나 문서만으로 그 질의의 기대 근거에 더하고 그 후보를 낸다."""
    async with unit_of_work.begin() as transaction:
        run = await completed_run(transaction, run_id)
        candidate = await _candidate(transaction, run, hit_id)
    evidence = _evidence_of(candidate.hit, kind, passage)
    assessment = await assess_evidence(unit_of_work, [evidence], {})
    async with unit_of_work.begin() as transaction:
        # 세트를 지우면 실행도 지워지므로, 세트가 없으면 실행이 없는 것이다.
        if await transaction.evaluation_sets.lock(run.eval_set_id) is None:
            raise RequestError(ErrorCode.EVALUATION_RUN_NOT_FOUND, RUN_NOT_FOUND)
        locked = await transaction.evaluation_runs.lock(run_id)
        if locked is None:
            raise RequestError(ErrorCode.EVALUATION_RUN_NOT_FOUND, RUN_NOT_FOUND)
        candidate = await _candidate(transaction, locked, hit_id)
        # 확인하는 사이에 문서를 완전히 지웠을 수 있다.
        evidence = _evidence_of(candidate.hit, kind, passage)
        target = (await _targets(transaction, run.eval_set_id, [candidate]))[candidate.hit_id]
        if target is None:
            raise RequestError(
                ErrorCode.EVALUATION_QUERY_CHANGED,
                "평가 세트에서 이 질의를 찾지 못했거나 그 글이 바뀌었다",
            )
        if evidence not in target.evidence:
            problem = assessment.problem_of(evidence, None)
            if problem is not None:
                if evidence.kind is EvidenceKind.PASSAGE and assessment.live_document_of(evidence):
                    raise EvidenceRefusedError(
                        ErrorCode.PASSAGE_NOT_IN_DOCUMENT,
                        "글귀가 지금의 문서에 없다",
                        evidence_index=0,
                    )
                raise EvidenceRefusedError(
                    ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND,
                    "문서가 없거나 삭제됐다",
                    evidence_index=0,
                )
            await _append(transaction, target, evidence, now)
        await transaction.evaluation_runs.mark_evidence_added(
            hit_id, EvidenceAddition(now, added_by)
        )
        added = await _candidate(transaction, locked, hit_id)
        [view] = await _views(transaction, locked, [added])
    return view


def _evidence_of(hit: RunHit, kind: EvidenceKind, passage: str | None) -> ExpectedEvidence:
    """후보의 조각으로 만든 기대 근거. 완전히 삭제해 글이 빈 조각은 어느 방식으로도 더하지 않는다.
    글귀는 채점과 같은 방식으로 그 조각의 글에 들어야 한다."""
    if hit.text is None:
        raise EvidenceRefusedError(
            ErrorCode.EVIDENCE_DOCUMENT_NOT_FOUND,
            "문서가 완전히 삭제되어 조각의 글이 없다",
            evidence_index=0,
        )
    try:
        evidence = checked_evidence(ExpectedEvidence(hit.source, hit.key, kind, passage=passage))
    except InvalidQueryValue as error:
        raise InvalidInput(error.loc, "invalid_value", str(error)) from None
    if evidence.passage is not None and not passage_reaches(evidence.passage, hit.text):
        raise InvalidInput(("passage",), "invalid_value", "글귀가 조각의 글에 없다")
    return evidence


async def _append(
    transaction: Transaction,
    target: EvaluationQuery,
    evidence: ExpectedEvidence,
    now: datetime,
) -> None:
    """잠근 세트의 질의에 기대 근거 하나를 더하고 세트의 "수정한 때"를 바꾼다. 글은 그대로라
    문체는 다시 추정하지 않는다."""
    if len(target.evidence) >= MAX_EVIDENCE:
        raise RequestError(
            ErrorCode.TOO_MANY_EVIDENCE, f"기대 근거는 질의 하나에 {MAX_EVIDENCE}개까지다"
        )
    combined = (*target.evidence, evidence)
    await transaction.evaluation_queries.replace(
        replace(target, evidence=combined, fingerprint=query_fingerprint(target.query, combined))
    )
    await transaction.evaluation_sets.touch(target.eval_set_id, now)


async def _candidate(
    transaction: Transaction, run: EvaluationRun, hit_id: UUID
) -> MissingCandidate:
    if run.judgment.status is JudgmentStatus.COMPLETED:
        found = await transaction.evaluation_runs.get_candidate(run.id, hit_id)
        if found is not None:
            return found
    raise RequestError(
        ErrorCode.EVALUATION_CANDIDATE_NOT_FOUND, "이 실행에 그런 빠진 정답 후보가 없다"
    )


async def _targets(
    transaction: Transaction, set_id: UUID, candidates: Sequence[MissingCandidate]
) -> dict[UUID, EvaluationQuery | None]:
    """후보마다 지금 추가하면 더해질 질의. 열쇠는 조각 줄의 UUID다."""
    found = await transaction.evaluation_queries.list_matching(
        set_id,
        {item.query.query_id for item in candidates},
        {item.query.query for item in candidates},
    )
    return {item.hit_id: query_for_addition(item.query, found) for item in candidates}


async def _views(
    transaction: Transaction, run: EvaluationRun, candidates: Sequence[MissingCandidate]
) -> list[CandidateView]:
    if not candidates:
        return []
    targets = await _targets(transaction, run.eval_set_id, candidates)
    current = await current_documents(
        transaction,
        {(item.hit.source, item.hit.key) for item in candidates}
        | {
            (evidence.source, evidence.key)
            for target in targets.values()
            if target is not None
            for evidence in target.evidence
        },
    )
    return [CandidateView(item, targets[item.hit_id], current) for item in candidates]
