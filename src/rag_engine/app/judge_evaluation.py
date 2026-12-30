"""작업자가 판정 작업 하나를 돌리는 유스케이스(eval-screen 티켓 23, 명세 "LLM 관련성 판정", "일이
겹칠 때").

끝난 평가 실행의 마지막 단계 위쪽 10개 조각마다 질의와 조각의 글(절 경로를 붙인, 리랭커에 넣는
글)만 판정기에 보낸다. 요청 하나를 보내기 바로 전마다(다시 보낼 때도) 지식베이스의 허용, 실행의
판정 상태와 작업의 ID, 조각의 글과 그 문서를 다시 읽는다. 지식베이스에서 빠졌거나 지운 문서의
조각과 글이 비워진 조각은 보내지 않고 진행의 분모와 참고 숫자에서 뺀다. 같은 질의의 같은 글은 한
번만 보내고, 앞서 판정해 기록한 쌍은 보내지 않는다.

판정값을 저장하거나 판정을 닫는 작업 단위는 실행 행을 먼저 잠그고 작업 행을 마지막에 잠근다. 실행
행이 이 작업의 것이 아니면(취소, 삭제, 실패로 닫힘) 실행에는 아무것도 쓰지 않고 작업 행만 닫는다.
도는 동안 허용이 꺼지면 새 요청을 보내지 않고, 이미 보낸 요청의 답을 저장한 뒤 판정을 멈춤으로,
작업을 `llm_export_not_allowed` 실패로 닫는다.

판정기의 실패 규칙은 명령줄 도구와 같다(`eval_judgments`). 일시 실패는 요청마다 세 번까지 다시
보내고 끝내 풀리지 않으면 `TransientFailure`를 올려 작업자가 다시 예약하거나 재시도 소진으로
끝낸다. 거절은 그 조각만 건너뛰고, 연이어 다섯 번이면 판정을 실패로 끝낸다.
"""

import asyncio
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from uuid import UUID

from rag_engine.app.eval_judgments import (
    JUDGE_CONCURRENCY,
    PERMANENT_STREAK_LIMIT,
    SendWithheld,
    judge_with_retries,
)
from rag_engine.app.eval_run import sha256_text
from rag_engine.app.evaluation_run_failure import closed_outcome
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.app.job_attempt import hold_attempt
from rag_engine.domain.entities import Job, JobStatus
from rag_engine.domain.errors import (
    ErrorCode,
    JudgeFailureCategory,
    JudgeRejected,
    PermanentFailure,
    TransientFailure,
)
from rag_engine.domain.evaluation_judgments import (
    JudgeIdentity,
    JudgmentCandidate,
    JudgmentStatus,
)
from rag_engine.domain.evaluation_runs import EvaluationRun
from rag_engine.domain.index_text import compose_index_text
from rag_engine.domain.ports import JobOutcome, RelevanceJudge, Transaction

type _Key = tuple[str, str]


@dataclass(frozen=True, slots=True)
class _Attempt:
    """이 시도가 쓰는 것."""

    deps: IndexDocumentDeps
    job: Job
    run_id: UUID
    judge: RelevanceJudge
    identity: JudgeIdentity


@dataclass(frozen=True, slots=True)
class _Pair:
    """요청 한 번으로 판정하는 것. 같은 질의의 같은 글을 가진 줄들이다. 글은 `repr`에서 뺀다
    (원칙 V)."""

    key: _Key
    query: str = field(repr=False)
    text: str = field(repr=False)
    hit_ids: list[UUID] = field(default_factory=list[UUID])


class _Halt(Enum):
    """남은 쌍을 더 보내지 않는 까닭."""

    # 실행이 이 작업의 것이 아니게 됐다. 새 요청도 답의 저장도 하지 않는다.
    ABANDONED = auto()
    # 지식베이스가 허용을 껐다. 새 요청은 보내지 않고 이미 보낸 요청의 답은 저장한다.
    EXPORT_OFF = auto()


async def judge_evaluation(deps: IndexDocumentDeps, job: Job) -> JobOutcome:
    """판정 작업 하나를 끝까지 돌리고 작업 행을 닫은 상태를 낸다. 작업 담당 기록을 잃었으면
    `AttemptLostError`, 판정기의 일시 실패면 `TransientFailure`를 올린다."""
    claimed = await _claim(deps, job)
    if isinstance(claimed, JobOutcome):
        return claimed
    pairs = await _screen(claimed)
    if isinstance(pairs, JobOutcome):
        return pairs
    sending = _Sending(claimed)
    await sending.send_all(pairs)
    return await _close(claimed, sending)


async def _claim(deps: IndexDocumentDeps, job: Job) -> _Attempt | JobOutcome:
    """실행 행을 잠그고 판정을 돌기 시작한다. 더 돌 것이 없으면 작업을 닫고 그 상태를 낸다."""
    run_id = job.evaluation_run_id
    async with deps.unit_of_work.begin() as transaction:
        run = await transaction.evaluation_runs.lock(run_id)
        if run is None or not run.judgment.owned_by(job.id):
            closed = await closed_outcome(transaction, job, run)
            return await _finish(transaction, job, closed, deps.now())
        await hold_attempt(transaction, job)
        judge, identity = deps.judge, deps.judge_identity
        if judge is None or identity is None:
            return await _fail(deps, transaction, job, run, ErrorCode.JUDGE_NOT_CONFIGURED)
        recorded = (run.judgment.model, run.judgment.prompt_version)
        if recorded != (identity.model, identity.prompt_version):
            return await _fail(deps, transaction, job, run, ErrorCode.EVALUATION_SETTINGS_CHANGED)
        if not await _export_allowed(transaction, run):
            return await _stop(deps, transaction, job, run)
        await transaction.evaluation_runs.start_judgment(run_id)
    return _Attempt(deps, job, run_id, judge, identity)


async def _screen(attempt: _Attempt) -> list[_Pair] | JobOutcome:
    """판정할 줄을 고른다. 보낼 수 없는 줄은 판정에서 빼고, 기록이 있는 쌍은 판정값을 적는다. 남은
    쌍을 세트 안의 차례로 낸다."""
    deps = attempt.deps
    async with deps.unit_of_work.begin() as transaction:
        run = await _hold_judgment(transaction, attempt)
        if isinstance(run, JobOutcome):
            return run
        group_ids = await _group_ids(transaction, run.knowledge_base_id)
        candidates = await transaction.evaluation_runs.list_judgment_candidates(run.id)
        sendable = [item for item in candidates if item.sendable(group_ids)]
        await transaction.evaluation_runs.mark_judgment_exclusions(
            [item.hit_id for item in candidates if not item.sendable(group_ids)],
            [item.hit_id for item in sendable],
        )
        pairs = _pairs([item for item in sendable if item.relevant is None])
        known = await transaction.judgment_records.find(attempt.identity, list(pairs))
        if known:
            await transaction.evaluation_runs.set_verdicts(
                {hit_id: value for key, value in known.items() for hit_id in pairs[key].hit_ids}
            )
            await transaction.judgment_records.save(attempt.identity, known, deps.now())
    return [pair for key, pair in pairs.items() if key not in known]


def _pairs(candidates: Sequence[JudgmentCandidate]) -> dict[_Key, _Pair]:
    pairs: dict[_Key, _Pair] = {}
    for item in candidates:
        text = _text_of(item)
        key = (sha256_text(item.query), sha256_text(text))
        pairs.setdefault(key, _Pair(key, item.query, text)).hit_ids.append(item.hit_id)
    return pairs


def _text_of(item: JudgmentCandidate) -> str:
    """판정기에 보내는 글. 리랭커에 넣는 글과 같이 조각 글 앞에 절 경로를 붙인다."""
    if item.text is None:
        raise RuntimeError("글이 비워진 조각을 보내려 했다")
    return compose_index_text(item.section or (), item.text)


class _Sending:
    """고른 쌍을 판정기에 보내고 답을 저장하는 동안의 상태. 함께 보내는 요청들이 같이 고친다."""

    def __init__(self, attempt: _Attempt) -> None:
        self._attempt = attempt
        self._streak = 0
        self.halt: _Halt | None = None
        self.rejected: JudgeRejected | None = None
        self.unavailable: TransientFailure | None = None

    async def send_all(self, pairs: Sequence[_Pair]) -> None:
        """쌍을 동시에 `JUDGE_CONCURRENCY`개까지 판정한다. 멈출 까닭이 생기면 남은 쌍을 더 보내지
        않고 보낸 요청은 끝까지 기다린다. 취소(종료 신호)되면 보낸 요청을 기다리지 않는다."""
        queue = deque(pairs)

        async def worker() -> None:
            while queue and not self._stopping():
                await self._judge(queue.popleft())

        workers = [asyncio.create_task(worker()) for _ in range(min(JUDGE_CONCURRENCY, len(queue)))]
        try:
            await asyncio.gather(*workers)
        finally:
            for task in workers:
                task.cancel()
            await asyncio.gather(*workers, return_exceptions=True)

    def _stopping(self) -> bool:
        return self._halted() or self.rejected is not None or self.unavailable is not None

    def _halted(self) -> bool:
        return self.halt is not None

    async def _judge(self, pair: _Pair) -> None:
        sent: list[UUID] = []

        async def before_send() -> bool:
            eligible = await self._recheck(pair)
            sent[:] = eligible
            return bool(eligible)

        try:
            relevant = await judge_with_retries(
                self._attempt.judge,
                pair.query,
                pair.text,
                self._attempt.deps.judge_retry_delay_seconds,
                before_send,
            )
        except SendWithheld:
            return
        except TransientFailure as failure:
            self.unavailable = self.unavailable or failure
            return
        except PermanentFailure as failure:
            self._streak += 1
            if self._streak >= PERMANENT_STREAK_LIMIT:
                self.rejected = self.rejected or _as_rejected(failure)
            return
        self._streak = 0
        await self._save(pair, sent, relevant=relevant)

    async def _recheck(self, pair: _Pair) -> list[UUID]:
        """요청을 보내기 바로 전의 확인. 지금 보내도 되는 줄을 낸다. 비어 있으면 보내지 않는다. 뺄
        줄이 새로 생겼으면 적고, 적는 사이에 취소나 허용 꺼짐이나 문서의 삭제가 끼어들 수 있어
        처음부터 다시 읽는다."""
        excluded: set[UUID] = set()
        while not self._halted():
            current = await self._read_current(pair)
            if current is None:
                break
            eligible, dropped = current
            fresh = [hit_id for hit_id in dropped if hit_id not in excluded]
            if not fresh:
                return eligible
            await self._exclude(fresh)
            excluded.update(fresh)
        return []

    async def _read_current(self, pair: _Pair) -> tuple[list[UUID], list[UUID]] | None:
        """실행과 지식베이스의 허용과 줄의 문서를 지금 다시 읽어 보낼 수 있는 줄과 뺄 줄을 낸다.
        더 보내면 안 되면 `None`이고 까닭을 남긴다."""
        attempt = self._attempt
        async with attempt.deps.unit_of_work.begin() as transaction:
            run = await transaction.evaluation_runs.get(attempt.run_id)
            if run is None or not run.judgment.owned_by(attempt.job.id):
                self.halt = _Halt.ABANDONED
                return None
            if not await _export_allowed(transaction, run):
                self.halt = _Halt.EXPORT_OFF
                return None
            group_ids = await _group_ids(transaction, run.knowledge_base_id)
            current = await transaction.evaluation_runs.read_judgment_candidates(pair.hit_ids)
        eligible = [item.hit_id for item in current if item.sendable(group_ids)]
        dropped = [item.hit_id for item in current if not item.sendable(group_ids)]
        return eligible, dropped

    async def _exclude(self, hit_ids: Sequence[UUID]) -> None:
        async with self._attempt.deps.unit_of_work.begin() as transaction:
            if not await _owned(transaction, self._attempt):
                self.halt = _Halt.ABANDONED
                return
            await hold_attempt(transaction, self._attempt.job)
            await transaction.evaluation_runs.mark_judgment_exclusions(hit_ids)

    async def _save(self, pair: _Pair, hit_ids: Sequence[UUID], *, relevant: bool) -> None:
        """받은 판정값을 줄과 기록에 적는다. 그사이 취소했거나 실행이 지워졌으면 버린다. 허용이
        꺼진 것은 보지 않는다. 이미 보낸 요청의 답은 저장한다."""
        attempt = self._attempt
        async with attempt.deps.unit_of_work.begin() as transaction:
            if not await _owned(transaction, attempt):
                self.halt = _Halt.ABANDONED
                return
            await hold_attempt(transaction, attempt.job)
            await transaction.evaluation_runs.set_verdicts(dict.fromkeys(hit_ids, relevant))
            await transaction.judgment_records.save(
                attempt.identity, {pair.key: relevant}, attempt.deps.now()
            )


def _as_rejected(failure: PermanentFailure) -> JudgeRejected:
    if isinstance(failure, JudgeRejected):
        return failure
    return JudgeRejected(JudgeFailureCategory.OTHER_REJECTION, str(failure))


async def _close(attempt: _Attempt, sending: _Sending) -> JobOutcome:
    """요청을 다 보냈거나 멈춘 판정을 닫는다. 판정기의 일시 실패는 올려 작업자에게 맡긴다."""
    deps, job = attempt.deps, attempt.job
    overridden = sending.halt is not None or sending.rejected is not None
    if sending.unavailable is not None and not overridden:
        raise sending.unavailable
    async with deps.unit_of_work.begin() as transaction:
        run = await _hold_judgment(transaction, attempt)
        if isinstance(run, JobOutcome):
            return run
        if sending.halt is _Halt.EXPORT_OFF:
            return await _stop(deps, transaction, job, run)
        rejected = sending.rejected
        if rejected is not None:
            return await _fail(deps, transaction, job, run, rejected.code, rejected.category)
        await transaction.evaluation_runs.finish_judgment(
            run.id, JudgmentStatus.COMPLETED, deps.now()
        )
        return await _finish(transaction, job, JobOutcome(JobStatus.SUCCEEDED, None), deps.now())


async def _owned(transaction: Transaction, attempt: _Attempt) -> bool:
    run = await transaction.evaluation_runs.lock(attempt.run_id)
    return run is not None and run.judgment.owned_by(attempt.job.id)


async def _hold_judgment(transaction: Transaction, attempt: _Attempt) -> EvaluationRun | JobOutcome:
    """실행 행과 작업 행을 이 순서로 잠근다. 판정이 이 작업의 것이 아니면 작업을 닫고 그 상태를
    낸다."""
    run = await transaction.evaluation_runs.lock(attempt.run_id)
    if run is None or not run.judgment.owned_by(attempt.job.id):
        closed = await closed_outcome(transaction, attempt.job, run)
        return await _finish(transaction, attempt.job, closed, attempt.deps.now())
    await hold_attempt(transaction, attempt.job)
    return run


async def _export_allowed(transaction: Transaction, run: EvaluationRun) -> bool:
    knowledge_base = await transaction.catalog.get_knowledge_base_by_id(run.knowledge_base_id)
    return knowledge_base is not None and knowledge_base.llm_export_allowed


async def _group_ids(transaction: Transaction, knowledge_base_id: UUID) -> frozenset[UUID]:
    groups = await transaction.catalog.list_groups_of_knowledge_base(knowledge_base_id)
    return frozenset(group.id for group in groups)


async def _stop(
    deps: IndexDocumentDeps, transaction: Transaction, job: Job, run: EvaluationRun
) -> JobOutcome:
    """허용이 꺼진 판정을 멈춤으로 닫는다. 끝까지 하지 않은 작업이 성공으로 보이지 않게 작업은
    실패로 닫는다."""
    code = ErrorCode.LLM_EXPORT_NOT_ALLOWED
    await transaction.evaluation_runs.finish_judgment(
        run.id, JudgmentStatus.STOPPED, deps.now(), code=code
    )
    return await _finish(transaction, job, JobOutcome(JobStatus.FAILED, code), deps.now())


async def _fail(
    deps: IndexDocumentDeps,
    transaction: Transaction,
    job: Job,
    run: EvaluationRun,
    code: ErrorCode,
    category: JudgeFailureCategory | None = None,
) -> JobOutcome:
    await transaction.evaluation_runs.finish_judgment(
        run.id, JudgmentStatus.FAILED, deps.now(), code=code, category=category
    )
    return await _finish(transaction, job, JobOutcome(JobStatus.FAILED, code), deps.now())


async def _finish(
    transaction: Transaction, job: Job, outcome: JobOutcome, now: datetime
) -> JobOutcome:
    """작업 행을 닫는다. 작업 담당 기록을 잃은 시도는 `finish`가 거절한다."""
    await transaction.jobs.finish(job, outcome, now)
    return outcome
