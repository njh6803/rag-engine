"""평가를 시작하고 평가 실행을 읽고 취소하고 삭제하고 기준 실행으로 정하는 유스케이스(eval-screen
티켓 09, 10, 12, 명세 "평가 실행", "일이 겹칠 때", "취소", "비교").

시작은 지식베이스 행과 세트 행을 함께 읽는 잠금으로 잡은 채 한 작업 단위로 확인하고, 세트의 사본을
뜨고, 평가 작업을 넣는다. 그래서 사본은 고치기 전이나 고친 뒤의 세트 가운데 하나이고 반쯤 고친
세트가 아니다. 같은 잠금 때문에 세트나 지식베이스의 삭제와 겹치면 차례가 선다.

일정의 회차(`schedule_check`)도 같은 확인(`start_problem`)과 같은 사본(`enqueue_run`)을 쓴다.

취소와 삭제는 실행 행을 잠근 채 상태를 보고 바꾼다. 도는 작업자도 결과를 쓰기 전에 같은 행을
잠그므로, 취소한 뒤에는 결과가 더 쌓이지 않는다. 작업 행은 작업자가 도는 중이면 작업자가 닫고,
대기 중이면 취소하는 작업 단위가 닫는다.

판정을 걸고 취소하는 요청(티켓 23)도 실행 행을 잠근 채 판정의 상태를 보고 바꾼다. 대기 중이거나
도는 판정이 있는 실행은 삭제하지 못한다.

기준으로 정하는 요청은 그 짝의 실행 행을 ID 순으로 잠근 채 표시를 옮긴다. 그래서 요청 둘이 겹쳐도
기준은 하나이고, 날수 정리와 겹치면 먼저 잠근 쪽의 결과가 남는다. 실행 하나와 목록의 응답에는
기준 실행과 견준 오르내림이 붙는다(`evaluation_comparison`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Final
from uuid import UUID

from rag_engine.app.evaluation_comparison import (
    RUN_NOT_FOUND,
    BaselineComparison,
    baseline_comparison,
    baseline_comparisons,
    completed_run,
)
from rag_engine.app.evaluation_judgments import judge_problem, queue_judgment
from rag_engine.domain.entities import JobKind, KnowledgeBase
from rag_engine.domain.errors import ErrorCode, EvaluationInProgressError, RequestError
from rag_engine.domain.evaluation_judgments import (
    JudgeIdentity,
    JudgmentStatus,
    JudgmentTally,
)
from rag_engine.domain.evaluation_queries import EvaluationQuery, QueryFilter
from rag_engine.domain.evaluation_runs import (
    ACTIVE_RUN_STATUSES,
    EvaluationRun,
    NotStartedReason,
    QueueCounts,
    RunFilter,
    RunQuery,
    RunQueryDetail,
    RunQueryFilter,
    RunQueryView,
    RunStatus,
    Starter,
    set_fingerprint,
)
from rag_engine.domain.evaluation_scores import MissCause
from rag_engine.domain.evaluation_sets import EvaluationSet
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import LockMode, Transaction, UnitOfWork

SET_NOT_FOUND: Final = "평가 세트를 찾을 수 없다"
KNOWLEDGE_BASE_NOT_FOUND: Final = "지식베이스를 찾을 수 없다"


class Rerank(Enum):
    """시작 요청이 리랭크 뒤까지 잴지 고르는 값. `SETTING`은 지식베이스의 리랭커 사용 설정을
    따른다."""

    ON = auto()
    OFF = auto()
    SETTING = auto()

    def measures(self, knowledge_base: KnowledgeBase) -> bool:
        """이 지식베이스에서 리랭크 뒤까지 잴지."""
        if self is Rerank.SETTING:
            return knowledge_base.reranker_enabled
        return self is Rerank.ON


@dataclass(frozen=True, slots=True)
class StartRequest:
    """평가를 시작하는 요청."""

    eval_set_id: UUID
    knowledge_base_id: UUID
    rerank: Rerank
    started_by: Starter
    # 평가가 끝나면 LLM으로 판정할지.
    judge: bool = False


@dataclass(frozen=True, slots=True)
class RunQueue:
    """대기 중인 실행의 앞에서 기다리는 수와 지금 도는 실행."""

    waiting_ahead: int
    running: tuple[EvaluationRun, ...]
    # 지금 도는 것 가운데 판정의 진행.
    judgment_tallies: Mapping[UUID, JudgmentTally] = field(
        default_factory=dict[UUID, JudgmentTally]
    )


@dataclass(frozen=True, slots=True)
class RunReport:
    """실행 하나와 그 실행을 읽을 때 함께 내는 것. `queue`는 대기 중인 실행에만 있다.
    `baseline_comparison`은 끝까지 돌았고 기준 실행이 따로 있을 때만 있다.
    `evaluation_set_changed`는 지금 세트의 지문이 시작할 때와 다른지이고, 지문을 적지 않은 실행은
    `None`이다. `missed_by_cause`와 `query_tags`는 끝까지 돈 실행에만 있고 그 밖에는 비어 있다."""

    run: EvaluationRun
    queue: RunQueue | None
    document_only_evidence_count: int
    missed_by_cause: Mapping[MissCause, int]
    query_tags: Sequence[str]
    baseline_comparison: BaselineComparison | None
    evaluation_set_changed: bool | None
    # 판정을 걸거나 건너뛴 적이 있는 실행의 진행과 참고 숫자의 재료.
    judgment_tally: JudgmentTally = field(default_factory=JudgmentTally)

    @property
    def has_document_only_evidence(self) -> bool:
        return self.document_only_evidence_count > 0


@dataclass(frozen=True, slots=True)
class ListedRun:
    """목록의 실행 하나와 기준 실행과 견준 것. 참고 단계의 차이는 싣지 않는다."""

    run: EvaluationRun
    baseline_comparison: BaselineComparison | None


async def start_evaluation(
    unit_of_work: UnitOfWork,
    request: StartRequest,
    *,
    reranker_installed: bool,
    request_id: UUID,
    now: datetime,
    judge_configured: bool = False,
) -> UUID:
    """평가 하나를 대기열에 넣고 실행의 UUID를 낸다. 같은 짝에 대기 중이거나 도는 평가가 있어도
    막지 않고 줄을 세운다. 판정까지 걸려는데 지식베이스가 허용하지 않거나 판정기가 설정되어 있지
    않으면(`judge_configured`) 실행을 만들지 않고 거절한다."""
    async with unit_of_work.begin() as transaction:
        locked = await transaction.catalog.lock_knowledge_bases(
            [request.knowledge_base_id], LockMode.SHARE
        )
        if not locked:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, KNOWLEDGE_BASE_NOT_FOUND)
        knowledge_base = locked[0]
        evaluation_set = await transaction.evaluation_sets.lock_shared(request.eval_set_id)
        if evaluation_set is None:
            raise RequestError(ErrorCode.EVALUATION_SET_NOT_FOUND, SET_NOT_FOUND)
        queries = await transaction.evaluation_queries.list_page(
            evaluation_set.id, QueryFilter(), None, None
        )
        rerank = request.rerank.measures(knowledge_base)
        problem = start_problem(
            knowledge_base, queries, rerank=rerank, reranker_installed=reranker_installed
        )
        if problem is None and request.judge:
            problem = judge_problem(knowledge_base, judge_configured=judge_configured)
        if problem is not None:
            raise problem
        return await enqueue_run(
            transaction,
            knowledge_base,
            evaluation_set,
            queries,
            rerank=rerank,
            started_by=request.started_by,
            schedule_id=None,
            request_id=request_id,
            now=now,
            judge=request.judge,
        )


def start_problem(
    knowledge_base: KnowledgeBase,
    queries: Sequence[EvaluationQuery],
    *,
    rerank: bool,
    reranker_installed: bool,
) -> RequestError | None:
    """평가를 시작하지 못하게 하는 첫째 까닭. 없으면 `None`이다. 손으로 시작하는 요청은 이것을
    올려 거절하고, 일정의 회차는 그 코드로 실패한 실행을 남긴다."""
    if not queries:
        return RequestError(ErrorCode.EVALUATION_SET_EMPTY, "평가 세트에 질의가 없다")
    if knowledge_base.current_index_version_id is None:
        return RequestError(
            ErrorCode.KNOWLEDGE_BASE_NOT_INDEXED, "지식베이스에 현재 색인 버전이 없다"
        )
    if rerank and not reranker_installed:
        return RequestError(ErrorCode.RERANKER_NOT_INSTALLED, "설치에 리랭커 서버가 없다")
    return None


async def enqueue_run(
    transaction: Transaction,
    knowledge_base: KnowledgeBase,
    evaluation_set: EvaluationSet,
    queries: Sequence[EvaluationQuery],
    *,
    rerank: bool,
    started_by: Starter,
    schedule_id: UUID | None,
    request_id: UUID,
    now: datetime,
    judge: bool = False,
) -> UUID:
    """세트의 사본을 담은 대기 중인 실행과 평가 작업을 넣고 실행의 UUID를 낸다. 부르는 쪽이
    지식베이스 행과 세트 행을 함께 읽는 잠금으로 잡고 `start_problem`을 지난 뒤에 부른다."""
    run_id = new_id()
    run = EvaluationRun(
        id=run_id,
        eval_set_id=evaluation_set.id,
        knowledge_base_id=knowledge_base.id,
        status=RunStatus.QUEUED,
        rerank=rerank,
        started_by=started_by,
        requested_at=now,
        eval_set_name=evaluation_set.name,
        knowledge_base_name=knowledge_base.name,
        eval_set_modified_at=evaluation_set.modified_at,
        eval_set_fingerprint=set_fingerprint(query.fingerprint for query in queries),
        schedule_id=schedule_id,
        judge=judge,
    )
    await transaction.evaluation_runs.add(
        run,
        [
            RunQuery(
                id=new_id(),
                run_id=run_id,
                query_id=query.id,
                position=query.position,
                query=query.query,
                style=query.style,
                tags=query.tags,
                evidence=query.evidence,
                fingerprint=query.fingerprint,
            )
            for query in queries
        ],
    )
    await transaction.jobs.enqueue_evaluation(run_id, request_id, now)
    return run_id


async def record_unstarted_run(
    transaction: Transaction,
    knowledge_base: KnowledgeBase,
    evaluation_set: EvaluationSet,
    *,
    rerank: bool,
    started_by: Starter,
    schedule_id: UUID,
    reason: NotStartedReason | ErrorCode,
    now: datetime,
) -> UUID:
    """일정의 회차가 시작하지 못한 기록을 넣고 실행의 UUID를 낸다. 앞 평가 때문이면 `not_started`,
    시작 확인에 걸렸으면 그 코드로 실패한 실행이다. 질의의 사본과 작업은 없고, 넣은 때를 끝난
    때로도 적는다."""
    skipped = isinstance(reason, NotStartedReason)
    run = EvaluationRun(
        id=new_id(),
        eval_set_id=evaluation_set.id,
        knowledge_base_id=knowledge_base.id,
        status=RunStatus.NOT_STARTED if skipped else RunStatus.FAILED,
        rerank=rerank,
        started_by=started_by,
        requested_at=now,
        eval_set_name=evaluation_set.name,
        knowledge_base_name=knowledge_base.name,
        eval_set_modified_at=evaluation_set.modified_at,
        eval_set_fingerprint=None,
        finished_at=now,
        failure_code=None if isinstance(reason, NotStartedReason) else reason,
        not_started_reason=reason if isinstance(reason, NotStartedReason) else None,
        schedule_id=schedule_id,
    )
    await transaction.evaluation_runs.add(run, [])
    return run.id


async def get_evaluation_run(unit_of_work: UnitOfWork, run_id: UUID) -> RunReport:
    async with unit_of_work.begin() as transaction:
        run = await transaction.evaluation_runs.get(run_id)
        if run is None:
            raise RequestError(ErrorCode.EVALUATION_RUN_NOT_FOUND, RUN_NOT_FOUND)
        return await _report(transaction, run)


async def set_evaluation_baseline(
    unit_of_work: UnitOfWork, run_id: UUID, *, now: datetime
) -> RunReport:
    """끝까지 돈 실행을 그 짝의 기준 실행으로 정하고 그 실행을 낸다. 앞의 기준 실행의 표시는
    사라진다. 이미 기준이면 정한 때를 그대로 둔다."""
    async with unit_of_work.begin() as transaction:
        run = await completed_run(transaction, run_id)
        await transaction.evaluation_runs.lock_pair(run.eval_set_id, run.knowledge_base_id)
        # 잠그기를 기다리는 사이에 지워졌거나 이미 기준이 됐을 수 있다.
        run = await completed_run(transaction, run_id)
        if not run.is_baseline:
            await transaction.evaluation_runs.set_baseline(run, now)
            run = await completed_run(transaction, run_id)
        return await _report(transaction, run)


async def cancel_evaluation(
    unit_of_work: UnitOfWork, run_id: UUID, *, cancelled_by: Starter, now: datetime
) -> RunReport:
    """대기 중이거나 도는 평가를 취소하고 취소된 실행을 낸다. 작업자가 멈춰 있어도 바로
    취소됨이 된다."""
    async with unit_of_work.begin() as transaction:
        run = await _lock_run(transaction, run_id)
        if run.status not in ACTIVE_RUN_STATUSES:
            raise RequestError(ErrorCode.EVALUATION_NOT_RUNNING, "대기 중이거나 도는 평가가 아니다")
        await transaction.evaluation_runs.cancel(run_id, cancelled_by, now)
        await transaction.jobs.fail_queued_evaluation_job(
            run_id, ErrorCode.EVALUATION_CANCELLED, now
        )
        return await _report(transaction, await _lock_run(transaction, run_id))


async def start_evaluation_judgment(
    unit_of_work: UnitOfWork,
    run_id: UUID,
    *,
    identity: JudgeIdentity | None,
    request_id: UUID,
    now: datetime,
) -> RunReport:
    """끝까지 돈 평가에 판정을 걸고 그 실행을 낸다. `identity`는 설치의 판정기의 모델과 지시문의
    버전 번호이고 설정되어 있지 않으면 `None`이다. 실행 행을 잠근 채 끝났는지, 지식베이스의 허용,
    판정기, 이미 도는 판정을 차례로 본다."""
    async with unit_of_work.begin() as transaction:
        run = await _lock_run(transaction, run_id)
        if run.status is not RunStatus.COMPLETED:
            raise RequestError(ErrorCode.EVALUATION_NOT_COMPLETED, "끝까지 돌지 않은 평가다")
        knowledge_base = await transaction.catalog.get_knowledge_base_by_id(run.knowledge_base_id)
        if knowledge_base is None:
            raise RuntimeError("평가 실행이 가리키는 지식베이스가 없다")
        problem = judge_problem(knowledge_base, judge_configured=identity is not None)
        if problem is not None or identity is None:
            raise problem or RuntimeError("판정기가 없는데 거절하지 않았다")
        if run.judgment.active:
            raise RequestError(
                ErrorCode.JUDGMENT_IN_PROGRESS, "대기 중이거나 도는 판정이 이미 있다"
            )
        await queue_judgment(transaction, run, identity, request_id=request_id, now=now)
        return await _report(transaction, await _lock_run(transaction, run_id))


async def cancel_evaluation_judgment(
    unit_of_work: UnitOfWork, run_id: UUID, *, now: datetime
) -> RunReport:
    """대기 중이거나 도는 판정을 취소하고 그 실행을 낸다. 작업자가 멈춰 있어도 바로 취소됨이 된다.
    받은 판정값은 남는다."""
    async with unit_of_work.begin() as transaction:
        run = await _lock_run(transaction, run_id)
        if not run.judgment.active:
            raise RequestError(ErrorCode.JUDGMENT_NOT_RUNNING, "대기 중이거나 도는 판정이 아니다")
        await transaction.evaluation_runs.cancel_judgment(run_id, now)
        await transaction.jobs.fail_queued_evaluation_job(
            run_id, ErrorCode.EVALUATION_CANCELLED, now, kind=JobKind.JUDGE_EVALUATION
        )
        return await _report(transaction, await _lock_run(transaction, run_id))


async def delete_evaluation_run(unit_of_work: UnitOfWork, run_id: UUID) -> None:
    """끝난 평가 실행 하나를 삭제한다. 기준 실행도 삭제한다(확인은 화면이 한다)."""
    async with unit_of_work.begin() as transaction:
        run = await _lock_run(transaction, run_id)
        if run.status in ACTIVE_RUN_STATUSES or run.judgment.active:
            raise EvaluationInProgressError((run_id,))
        await transaction.evaluation_runs.delete(run_id)


async def _lock_run(transaction: Transaction, run_id: UUID) -> EvaluationRun:
    run = await transaction.evaluation_runs.lock(run_id)
    if run is None:
        raise RequestError(ErrorCode.EVALUATION_RUN_NOT_FOUND, RUN_NOT_FOUND)
    return run


async def _report(transaction: Transaction, run: EvaluationRun) -> RunReport:
    fingerprint = run.eval_set_fingerprint
    return RunReport(
        run=run,
        queue=await _queue_of(transaction, run),
        document_only_evidence_count=await transaction.evaluation_runs.count_document_only_evidence(
            run.id
        ),
        missed_by_cause=await transaction.evaluation_runs.count_missed_by_cause(run.id)
        if run.status is RunStatus.COMPLETED
        else {},
        query_tags=await transaction.evaluation_runs.list_query_tags(run.id)
        if run.status is RunStatus.COMPLETED
        else (),
        baseline_comparison=await baseline_comparison(transaction, run),
        evaluation_set_changed=None
        if fingerprint is None
        else await _differs_from_set(transaction, run.eval_set_id, fingerprint),
        judgment_tally=await _tally_of(transaction, run),
    )


async def _tally_of(transaction: Transaction, run: EvaluationRun) -> JudgmentTally:
    if run.judgment.status is JudgmentStatus.NONE:
        return JudgmentTally()
    found = await transaction.evaluation_runs.judgment_tallies([run.id])
    return found.get(run.id, JudgmentTally())


async def _differs_from_set(transaction: Transaction, set_id: UUID, fingerprint: str) -> bool:
    """지금 세트의 지문이 실행에 적힌 것과 다른지. 문체와 꼬리표의 수정은 지문을 바꾸지 않는다."""
    current = await transaction.evaluation_queries.list_fingerprints(set_id)
    return set_fingerprint(current) != fingerprint


async def _queue_of(transaction: Transaction, run: EvaluationRun) -> RunQueue | None:
    if run.status is not RunStatus.QUEUED:
        return None
    running = tuple(await transaction.evaluation_runs.list_running())
    return RunQueue(
        waiting_ahead=await transaction.evaluation_runs.count_waiting_ahead(run),
        running=running,
        judgment_tallies=await transaction.evaluation_runs.judgment_tallies(
            [item.id for item in running if item.judgment.active]
        ),
    )


async def list_evaluation_runs(
    unit_of_work: UnitOfWork, run_filter: RunFilter, limit: int, after: UUID | None
) -> list[ListedRun]:
    """최근에 요청한 것부터 낸다."""
    async with unit_of_work.begin() as transaction:
        runs = await transaction.evaluation_runs.list_recent(run_filter, limit, after)
        comparisons = await baseline_comparisons(transaction, runs)
    return [ListedRun(run, comparisons.get(run.id)) for run in runs]


async def list_evaluation_run_queries(
    unit_of_work: UnitOfWork,
    run_id: UUID,
    query_filter: RunQueryFilter,
    limit: int,
    after: UUID | None,
) -> list[RunQueryView]:
    """끝까지 돈 실행의 질의를 세트 안의 차례로 낸다. 조각의 글은 싣지 않는다."""
    async with unit_of_work.begin() as transaction:
        await completed_run(transaction, run_id)
        queries = await transaction.evaluation_runs.list_query_page(
            run_id, query_filter, limit, after
        )
        current = await _current_documents(
            transaction,
            {(item.source, item.key) for query in queries for item in query.evidence},
        )
    return [RunQueryView(query, current) for query in queries]


async def get_evaluation_run_query(
    unit_of_work: UnitOfWork, run_id: UUID, run_query_id: UUID
) -> RunQueryDetail:
    """끝까지 돈 실행의 질의 하나와 그 조각의 줄을 낸다. 이 기능 전에 끝난 실행은 줄이 없다."""
    async with unit_of_work.begin() as transaction:
        await completed_run(transaction, run_id)
        query = await transaction.evaluation_runs.get_query(run_id, run_query_id)
        if query is None:
            raise RequestError(ErrorCode.EVALUATION_QUERY_NOT_FOUND, "이 실행에 그런 질의가 없다")
        hits = await transaction.evaluation_runs.list_hits(run_query_id)
        current = await _current_documents(
            transaction,
            {(item.source, item.key) for item in query.evidence}
            | {(hit.source, hit.key) for hit in hits},
        )
    return RunQueryDetail(query, current, tuple(hits))


async def _current_documents(
    transaction: Transaction, locators: set[tuple[str, str]]
) -> dict[tuple[str, str], UUID]:
    """(원천 이름, 키)마다 지금 있는 문서의 UUID. 원천이나 문서가 삭제됐거나 없으면 들지 않는다."""
    found = await transaction.evaluation_queries.find_documents(locators)
    return {locator: document.id for locator, document in found.items() if not document.deleted}


async def count_evaluation_queue(unit_of_work: UnitOfWork) -> QueueCounts:

    async with unit_of_work.begin() as transaction:
        return await transaction.evaluation_runs.count_queue()
