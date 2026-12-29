"""작업자가 평가 작업 하나를 돌리는 유스케이스(eval-screen 티켓 09, 명세 "평가 실행", "일이 겹칠
때").

처음 꺼낸 시도가 색인 버전과 지식베이스 설정을 실행에 적고, 질의를 하나씩 재며 결과를 저장한다.
다시 꺼낸 시도는 결과가 없는 질의부터 잇는다. 그때의 리랭커 모델과 후보 수가 적힌 것과 다르면
더 재지 않고 `evaluation_settings_changed`로 실패로 닫고, 최소 점수는 견주지 않고 적힌 값을 쓴다.
결과를 저장하거나 실행을 닫는 작업 단위는
모두 실행 행을 먼저 잠그고 마지막에 작업 행을 잠가, 작업 담당 기록을 잃은 시도가 쓰지 못하게 한다.
저장할 때마다 지식베이스의 현재 색인 버전이 적힌 것과 같은지 보고, 다르면 `index_version_changed`로
실패로 닫는다. 작업 행도 이 유스케이스가 끝낸다.

임베딩과 리랭크의 실패는 그대로 올려 작업자가 다시 예약하거나 끝낸다. 리랭커의 실패는 평가의 코드
(`reranker_unavailable`, `reranker_rejected`)로 바꾼다. 작업 행을 실패로 닫는 쪽이 실행도 닫는다
(`evaluation_run_failure`).

검색에는 요청자가 없어 지식베이스의 모든 문서를 대상으로 한다.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.admin_knowledge_bases import version_numbers
from rag_engine.app.eval_metrics import aggregate
from rag_engine.app.eval_run import (
    EvalRunDeps,
    Evaluator,
    IndexVersionChanged,
    Measurement,
    open_evaluator,
)
from rag_engine.app.eval_stages import Stage
from rag_engine.app.evaluation_run_failure import EvaluationProgress, closed_outcome
from rag_engine.app.evaluation_tools import EvaluationTools
from rag_engine.app.evidence_check import assess_evidence
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.app.job_attempt import hold_attempt
from rag_engine.domain.entities import IndexVersion, Job, JobStatus, KnowledgeBase
from rag_engine.domain.errors import ErrorCode, PermanentFailure, TransientFailure
from rag_engine.domain.eval_set import (
    DocumentEvidence,
    EvalQuery,
    EvidenceItem,
    Expectation,
    PageEvidence,
    PassageEvidence,
)
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence, QueryStyle
from rag_engine.domain.evaluation_runs import (
    ACTIVE_RUN_STATUSES,
    EvaluationRun,
    QueryResult,
    RunMetrics,
    RunOutcome,
    RunQuery,
    RunSettings,
    UnevaluableEvidence,
)
from rag_engine.domain.evaluation_scores import StageMetrics
from rag_engine.domain.evidence_check import EvidenceAssessment
from rag_engine.domain.ports import JobOutcome, Reranker, Transaction

# `Evaluator.measure`가 받는 질의 목록의 이름. 명령줄 도구의 보고서만 쓰고 실행에는 남지 않는다.
_QUERY_LIST: Final = "screen"


@dataclass(frozen=True, slots=True)
class _Claimed:
    """돌기를 시작한 실행과 이 시도가 쓰는 설정."""

    run: EvaluationRun
    settings: RunSettings
    knowledge_base: KnowledgeBase
    version: IndexVersion
    group_ids: frozenset[UUID]


@dataclass(frozen=True, slots=True)
class _Attempt:
    """결과를 저장하는 작업 단위가 쓰는 것."""

    deps: IndexDocumentDeps
    job: Job
    run_id: UUID
    version_id: UUID


async def run_evaluation(
    deps: IndexDocumentDeps, job: Job, progress: EvaluationProgress
) -> JobOutcome:
    """평가 작업 하나를 끝까지 돌리고 작업 행을 닫은 상태를 낸다. 작업 담당 기록을 잃었으면
    `AttemptLostError`, 임베딩이나 리랭커의 일시 실패면 `TransientFailure`를 올린다. 실행을
    잡을 때 저장돼 있던 결과의 수를 `progress`에 적는다."""
    tools = deps.evaluation
    if tools is None:
        raise RuntimeError("이 작업자는 평가를 돌릴 수단을 받지 못했다")
    claimed = await _claim(deps, job, tools, progress)
    if isinstance(claimed, JobOutcome):
        return claimed
    reranker = _reranker(claimed, tools) if claimed.run.rerank else None
    attempt = _Attempt(deps, job, claimed.run.id, claimed.version.id)

    pending, assessment = await _pending_queries(attempt, claimed)
    closed = await _save(attempt, _unevaluable(pending, assessment, claimed.group_ids))
    if closed is not None:
        return closed
    measurable = [query for query in pending if not _problems(query, assessment, claimed.group_ids)]
    if measurable:
        closed = await _measure_all(attempt, claimed, reranker, measurable, assessment)
        if closed is not None:
            return closed
    return await _complete(attempt)


async def _claim(
    deps: IndexDocumentDeps, job: Job, tools: EvaluationTools, progress: EvaluationProgress
) -> _Claimed | JobOutcome:
    """실행 행을 잠그고 돌기 시작한다. 처음이면 설정을 적고, 다시 꺼낸 시도면 적힌 설정을 쓴다.
    더 돌 것이 없으면 작업을 닫고 그 상태를 낸다."""
    run_id = job.evaluation_run_id
    async with deps.unit_of_work.begin() as transaction:
        run = await transaction.evaluation_runs.lock(run_id)
        if run is None or run.status not in ACTIVE_RUN_STATUSES:
            closed = await closed_outcome(transaction, job, run)
            return await _finish(transaction, job, closed, deps.now())
        await hold_attempt(transaction, job)
        progress.measured_at_claim = run.measured_count
        if run.rerank and tools.reranker_url is None:
            return await _fail(
                transaction, job, run_id, ErrorCode.RERANKER_NOT_INSTALLED, deps.now()
            )
        catalog = transaction.catalog
        knowledge_base = await catalog.get_knowledge_base_by_id(run.knowledge_base_id)
        if knowledge_base is None:
            raise RuntimeError("평가 실행이 가리키는 지식베이스가 없다")
        current_id = knowledge_base.current_index_version_id
        settings = run.settings
        if current_id is None or (settings is not None and settings.index_version_id != current_id):
            return await _fail_changed(transaction, job, run_id, knowledge_base, deps.now())
        version = await catalog.get_index_version(current_id)
        if version is None:
            raise RuntimeError("지식베이스의 현재 색인 버전이 없다")
        if settings is not None and _settings_changed(run, settings, knowledge_base, tools):
            return await _fail(
                transaction, job, run_id, ErrorCode.EVALUATION_SETTINGS_CHANGED, deps.now()
            )
        if settings is None:
            settings = await _settings(transaction, run, knowledge_base, version, tools)
            evaluation_set = await transaction.evaluation_sets.get(run.eval_set_id)
            if evaluation_set is None:
                raise RuntimeError("평가 실행이 가리키는 평가 세트가 없다")
            await transaction.evaluation_runs.record_start(
                run_id,
                settings,
                deps.now(),
                eval_set_name=evaluation_set.name,
                knowledge_base_name=knowledge_base.name,
            )
    group_ids = await _group_ids(deps, knowledge_base.id)
    return _Claimed(run, settings, knowledge_base, version, group_ids)


async def _group_ids(deps: IndexDocumentDeps, knowledge_base_id: UUID) -> frozenset[UUID]:
    async with deps.unit_of_work.begin() as transaction:
        groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base_id)
    return frozenset(group.id for group in groups)


async def _settings(
    transaction: Transaction,
    run: EvaluationRun,
    knowledge_base: KnowledgeBase,
    version: IndexVersion,
    tools: EvaluationTools,
) -> RunSettings:
    """돌기 시작할 때의 색인 버전과 설정."""
    numbers = version_numbers(await transaction.catalog.list_index_versions(knowledge_base.id))
    return RunSettings(
        index_version_id=version.id,
        index_version_number=numbers[version.id],
        chunking=asdict(version.chunking),
        embedding_model=version.embedding_model,
        reranker_enabled=knowledge_base.reranker_enabled,
        reranker_model=_reranker_model(run, knowledge_base, tools),
        min_score=knowledge_base.min_score,
        candidates=tools.candidates,
    )


def _reranker_model(
    run: EvaluationRun, knowledge_base: KnowledgeBase, tools: EvaluationTools
) -> str | None:
    """실행에 적는 리랭커 모델. 리랭크를 잰 실행은 실제로 쓰는 모델이다."""
    if run.rerank:
        return knowledge_base.reranker_model or tools.reranker_model
    return knowledge_base.reranker_model if knowledge_base.reranker_enabled else None


def _settings_changed(
    run: EvaluationRun,
    recorded: RunSettings,
    knowledge_base: KnowledgeBase,
    tools: EvaluationTools,
) -> bool:
    """이어 도는 시도의 리랭커 모델이나 후보 수가 실행에 적힌 것과 다른가. 리랭크를 재는 실행에서
    다르면 앞의 질의와 뒤의 질의가 다른 값으로 재져 한 숫자로 합쳐진다. 재지 않는 실행도 명세대로
    똑같이 견준다. 최소 점수는 이미 잰 순위에서 줄을 거르는 데만 쓰여 견주지 않는다."""
    return (recorded.reranker_model, recorded.candidates) != (
        _reranker_model(run, knowledge_base, tools),
        tools.candidates,
    )


class _EvaluationReranker:
    """리랭커의 실패를 평가의 코드로 바꾼다. 검색이 쓰는 코드는 그대로 둔다."""

    def __init__(self, reranker: Reranker) -> None:
        self._reranker = reranker

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]:
        try:
            return await self._reranker.rerank(query, texts)
        except TransientFailure as failure:
            raise TransientFailure(
                ErrorCode.RERANKER_UNAVAILABLE, "리랭커 서버가 답하지 않는다"
            ) from failure
        except PermanentFailure as failure:
            raise PermanentFailure(
                ErrorCode.RERANKER_REJECTED, "리랭커 서버가 요청을 거절했다"
            ) from failure


def _reranker(claimed: _Claimed, tools: EvaluationTools) -> Reranker:
    """실행에 적힌 모델의 리랭커. 리랭커를 켜지 않은 지식베이스도 설치의 서버로 잰다. 조각의 토큰
    상한은 재는 색인 버전의 것이다."""
    knowledge_base = claimed.knowledge_base
    reranker = tools.reranker_for(
        replace(
            knowledge_base,
            reranker_endpoint=knowledge_base.reranker_endpoint or tools.reranker_url,
            reranker_model=claimed.settings.reranker_model,
            chunking=claimed.version.chunking,
        )
    )
    if reranker is None:
        raise RuntimeError("리랭커를 만들지 못했다")
    return _EvaluationReranker(reranker)


async def _pending_queries(
    attempt: _Attempt, claimed: _Claimed
) -> tuple[list[RunQuery], EvidenceAssessment]:
    """결과가 없는 질의와, 그 기대 근거를 지금 문서에 대어 본 결과."""
    async with attempt.deps.unit_of_work.begin() as transaction:
        queries = await transaction.evaluation_runs.list_queries(claimed.run.id)
    pending = [query for query in queries if query.result is None]
    assessment = await assess_evidence(
        attempt.deps.unit_of_work,
        [evidence for query in pending for evidence in query.evidence],
        {},
    )
    return pending, assessment


def _problems(
    query: RunQuery, assessment: EvidenceAssessment, group_ids: frozenset[UUID]
) -> tuple[UnevaluableEvidence, ...]:
    return tuple(
        UnevaluableEvidence(index, problem)
        for index, evidence in enumerate(query.evidence)
        if (problem := assessment.problem_of(evidence, group_ids)) is not None
    )


def _unevaluable(
    queries: Sequence[RunQuery], assessment: EvidenceAssessment, group_ids: frozenset[UUID]
) -> dict[UUID, QueryResult]:
    return {
        query.id: QueryResult(RunOutcome.UNEVALUABLE, unevaluable=problems)
        for query in queries
        if (problems := _problems(query, assessment, group_ids))
    }


async def _measure_all(
    attempt: _Attempt,
    claimed: _Claimed,
    reranker: Reranker | None,
    queries: Sequence[RunQuery],
    assessment: EvidenceAssessment,
) -> JobOutcome | None:
    """질의를 하나씩 재고 저장한다. 실행을 닫았으면 작업이 놓인 상태를 낸다."""
    deps = attempt.deps
    evaluator = await open_evaluator(
        EvalRunDeps(deps.unit_of_work, deps.embedder_for, deps.tokenize_keywords),
        claimed.knowledge_base.id,
        candidates=claimed.settings.candidates,
        reranker=reranker,
    )
    if evaluator.index.version.id != attempt.version_id:
        return await _close_changed(attempt)
    for query in queries:
        try:
            measurement = await _measure(evaluator, query)
        except IndexVersionChanged:
            return await _close_changed(attempt)
        # 저장할 때의 문서와 지식베이스의 그룹에 기대 근거를 다시 대어 본다. 재는 사이에 맞지 않게
        # 됐으면 놓친 것으로 세지 않고 평가할 수 없음이다.
        again = await assess_evidence(deps.unit_of_work, query.evidence, assessment.checks)
        problems = _problems(query, again, await _group_ids(deps, claimed.knowledge_base.id))
        result = (
            QueryResult(RunOutcome.UNEVALUABLE, unevaluable=problems)
            if problems
            else _result(measurement)
        )
        closed = await _save(attempt, {query.id: result})
        if closed is not None:
            return closed
    return None


async def _measure(evaluator: Evaluator, query: RunQuery) -> Measurement:
    item = EvidenceItem(
        id=str(query.id),
        evidence=tuple(_expectation(evidence) for evidence in query.evidence),
        tags=query.tags,
    )
    return await evaluator.measure(
        _QUERY_LIST, item, EvalQuery(evidence_id=item.id, query=query.query, filter=None)
    )


def _expectation(evidence: ExpectedEvidence) -> Expectation:
    if evidence.kind is EvidenceKind.PASSAGE and evidence.passage is not None:
        return PassageEvidence(evidence.source, evidence.key, evidence.passage)
    if evidence.kind is EvidenceKind.PAGE and evidence.page is not None:
        return PageEvidence(evidence.source, evidence.key, evidence.page)
    return DocumentEvidence(evidence.source, evidence.key)


def _result(measurement: Measurement) -> QueryResult:
    miss = measurement.outcome.miss
    return QueryResult(
        outcome=RunOutcome.FOUND if miss is None else RunOutcome.MISSED,
        miss_cause=None if miss is None else miss.cause,
        scores={
            stage.value: measurement.outcome.score(stage) for stage in measurement.ranked.rankings
        },
    )


async def _save(attempt: _Attempt, results: Mapping[UUID, QueryResult]) -> JobOutcome | None:
    """결과를 저장한다. 실행을 닫아야 했으면 저장하지 않고 작업이 놓인 상태를 낸다."""
    async with attempt.deps.unit_of_work.begin() as transaction:
        closed = await _hold_run(transaction, attempt)
        if closed is not None:
            return closed
        await transaction.evaluation_runs.save_results(results)
    return None


async def _complete(attempt: _Attempt) -> JobOutcome:
    deps = attempt.deps
    async with deps.unit_of_work.begin() as transaction:
        closed = await _hold_run(transaction, attempt)
        if closed is not None:
            return closed
        queries = await transaction.evaluation_runs.list_queries(attempt.run_id)
        await transaction.evaluation_runs.complete(attempt.run_id, _metrics(queries), deps.now())
        return await _finish(
            transaction, attempt.job, JobOutcome(JobStatus.SUCCEEDED, None), deps.now()
        )


async def _hold_run(transaction: Transaction, attempt: _Attempt) -> JobOutcome | None:
    """실행 행과 작업 행을 이 순서로 잠근다. 실행이 끝났거나 색인 버전이 바뀌었으면 작업을 닫고 그
    상태를 낸다."""
    now = attempt.deps.now()
    run = await transaction.evaluation_runs.lock(attempt.run_id)
    if run is None or run.status not in ACTIVE_RUN_STATUSES:
        closed = await closed_outcome(transaction, attempt.job, run)
        return await _finish(transaction, attempt.job, closed, now)
    await hold_attempt(transaction, attempt.job)
    knowledge_base = await transaction.catalog.get_knowledge_base_by_id(run.knowledge_base_id)
    if knowledge_base is None:
        raise RuntimeError("평가 실행이 가리키는 지식베이스가 없다")
    if knowledge_base.current_index_version_id != attempt.version_id:
        return await _fail_changed(transaction, attempt.job, run.id, knowledge_base, now)
    return None


async def _close_changed(attempt: _Attempt) -> JobOutcome:
    """재는 중에 색인 버전이 바뀐 것을 본 실행을 닫는다."""
    async with attempt.deps.unit_of_work.begin() as transaction:
        closed = await _hold_run(transaction, attempt)
    if closed is None:
        raise RuntimeError("색인 버전이 바뀌었다는데 현재 버전이 그대로다")
    return closed


async def _fail_changed(
    transaction: Transaction,
    job: Job,
    run_id: UUID,
    knowledge_base: KnowledgeBase,
    now: datetime,
) -> JobOutcome:
    """색인 버전이 바뀐 실행을 바뀐 버전의 번호와 함께 닫는다."""
    current_id = knowledge_base.current_index_version_id
    numbers = version_numbers(await transaction.catalog.list_index_versions(knowledge_base.id))
    return await _fail(
        transaction,
        job,
        run_id,
        ErrorCode.INDEX_VERSION_CHANGED,
        now,
        changed_to=None if current_id is None else numbers.get(current_id),
    )


async def _fail(
    transaction: Transaction,
    job: Job,
    run_id: UUID,
    code: ErrorCode,
    now: datetime,
    *,
    changed_to: int | None = None,
) -> JobOutcome:
    await transaction.evaluation_runs.fail(
        run_id, code, now, changed_index_version_number=changed_to
    )
    return await _finish(transaction, job, JobOutcome(JobStatus.FAILED, code), now)


async def _finish(
    transaction: Transaction, job: Job, outcome: JobOutcome, now: datetime
) -> JobOutcome:
    """작업 행을 닫는다. 작업 담당 기록을 잃은 시도는 `finish`가 거절한다."""
    await transaction.jobs.finish(job, outcome, now)
    return outcome


def _metrics(queries: Sequence[RunQuery]) -> RunMetrics:
    """잰 질의의 단계별 지표를 전체, 문체마다, 꼬리표마다 낸다. 평가할 수 없는 질의는 세지
    않는다."""
    measured = [
        (query, query.result)
        for query in queries
        if query.result is not None and query.result.outcome is not RunOutcome.UNEVALUABLE
    ]

    def per_stage(chosen: Sequence[QueryResult]) -> dict[str, StageMetrics]:
        found: dict[str, StageMetrics] = {}
        for stage in Stage:
            metrics = aggregate(
                [result.scores[stage.value] for result in chosen if stage.value in result.scores]
            )
            if metrics is not None:
                found[stage.value] = metrics
        return found

    by_style = {
        style.value: per_stage([result for query, result in measured if query.style is style])
        for style in QueryStyle
    }
    # 꼬리표는 질의 수의 몇 배까지 될 수 있어, 꼬리표마다 모든 질의를 훑지 않고 한 번에 묶는다.
    tagged: defaultdict[str, list[QueryResult]] = defaultdict(list)
    for query, result in measured:
        for tag in set(query.tags):
            tagged[tag].append(result)
    return RunMetrics(
        stages=per_stage([result for _, result in measured]),
        styles={style: stages for style, stages in by_style.items() if stages},
        tags={tag: per_stage(tagged[tag]) for tag in sorted(tagged)},
    )
