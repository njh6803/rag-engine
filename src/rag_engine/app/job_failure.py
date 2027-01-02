"""실패한 시도를 마무리하는 자리(명세 "수집 파이프라인과 작업", 티켓 12).

일시 실패는 시도가 남아 있으면 백오프 뒤로 다시 예약하고(`reschedule`), 시도를 다 썼으면 재시도
소진으로 끝낸다(`exhaust`). 어느 갈래에도 들지 않는 예외(`internal_error`)는 같은 예외가 다시 날
것이라 다시 예약하지 않고 바로 재시도 소진으로 끝낸다. 문서가 있는 작업의 두 작업 단위는 모두 잠금
순서(문서 행, 그 문서의 그룹이 든 지식베이스 행, 작업 행)를 따르고 작업 행 조건을 본다. 조건이
어긋나면 `AttemptLostError`다. 문서가 없는 원천 단위 작업은 `_exhaust_source_job`이 맡고, 그 순서는
그 함수의 독스트링에 있다.

평가 작업과 판정 작업은 종료 신호에도 대기 중으로 되돌린다(`return_evaluation`).

다시 예약하는 작업 단위는 지식베이스 행을 `FOR SHARE`로 잠가 재색인 시작이 넣는 작업과 직렬화한다.
같은 문서에 다른 대기 작업이 있으면 다시 예약하지 않고 이번 오류 코드로 작업만 `failed`로 끝낸다.
그 대기 작업이 뒤에 첫째 단계부터 해 그때의 문서를 맡으므로 문서 쪽은 쓰지 않는다.

재시도 소진은 지식베이스 행을 `FOR UPDATE`로 잠가 재색인 시작이 쓴 `pending`과 작업을 보고
판정한다. 문서가 지워지지 않았고, 같은 문서를 처음부터 맡을 다른 작업이 없고, 세대가 마지막
시도가 올린 값 그대로일 때만(올린 값이 없으면 아래의 판정을 본다) 지금 내용으로 색인되지 않은 살아
있는 버전에 마지막 오류 코드로 실패를 적는다(`index_failure.mark_version_failed`). 이미 실패로 적힌
버전은 오류 코드를 두고 옛 내용의 조각만 치운다(`drop_stale_results`).

문서 상태가 `parsed`가 아니면 문서에도 끝난 모양을 쓴다(admin 티켓 24). 화면은 문서 상태를 먼저
보므로 색인 상태만 쓰면 "대기"나 앞 결과로 남는다. 지금 내용의 조각이 있는 버전이 있으면
`parsed`이고, 실패를 쓴 버전이 있으면 색인 상태가 그것을 말한다. 없으면 `failed`와 마지막 오류
코드다. 올린 세대가 없으면 이 작업이 문서를 마지막으로 맡았는지 알 수 없으므로, 문서가
`received`이거나 지금 내용으로 색인되지 않은 버전이 있을 때만 쓴다. 그 밖에는 다른 작업이 옳게 끝낸
건너뜀이나 실패일 수 있다. 또 올린 세대가 없고, 이 작업이 대기에 든 뒤에 같은 문서의 다른 작업이
끝났고, 문서가 `skipped`나 `failed`이고, `pending`인 버전이 없으면 문서에도 버전에도 아무것도 쓰지
않는다.
"""

from dataclasses import replace
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from rag_engine.app.evaluation_run_failure import (
    close_failed_run,
    closed_outcome,
    still_runs,
)
from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.app.index_failure import (
    check_building_switches,
    drop_stale_results,
    mark_version_failed,
)
from rag_engine.app.job_attempt import hold_attempt
from rag_engine.app.lock_targets import Exclusive, follow_up, lock_targets
from rag_engine.app.sync_source import fail_record
from rag_engine.domain.entities import (
    EVALUATION_JOB_KINDS,
    Document,
    DocumentStatus,
    IndexStateStatus,
    IndexVersion,
    Job,
    JobKind,
    JobStatus,
)
from rag_engine.domain.errors import AttemptLostError, ErrorCode, JudgeFailureCategory
from rag_engine.domain.ports import AttemptCount, JobOutcome, LockMode, Transaction


async def settle_transient_failure(
    deps: IndexDocumentDeps,
    job: Job,
    code: ErrorCode,
    measured_before: int | None = None,
    category: JudgeFailureCategory | None = None,
) -> JobOutcome:
    """일시 실패한 시도를 다시 예약하거나 재시도 소진으로 끝낸다. 결과나 판정값을 새로 저장한
    평가·판정 시도는 시도를 다 썼는지 보기 전에 가려, 시도 횟수에 세지 않고 다시 예약한다.
    `category`는 판정기가 답하지 않은 갈래다."""
    if await _progressed(deps, job, measured_before):
        return await reschedule(deps, job, code, AttemptCount.RETURNED, category)
    if deps.retry.is_exhausted(job.attempts):
        return await exhaust(deps, job, code, category)
    return await reschedule(deps, job, code, category=category)


async def saved_result_count(deps: IndexDocumentDeps, job: Job) -> int | None:
    """평가 작업의 실행에 저장돼 있는 결과의 수(판정 작업이면 판정값의 수). 실행이 없으면
    `None`이다. 시도를 시작하기 전에 읽어 두고, 일시 실패한 뒤의 수가 이보다 많으면 나아간 시도라
    시도 횟수에 세지 않는다."""
    async with deps.unit_of_work.begin() as transaction:
        runs = transaction.evaluation_runs
        run = await runs.get(job.evaluation_run_id)
        if run is None:
            return None
        if job.kind is JobKind.JUDGE_EVALUATION:
            return await runs.count_verdicts(run.id)
    return run.measured_count


async def _progressed(deps: IndexDocumentDeps, job: Job, measured_before: int | None) -> bool:
    if measured_before is None:
        return False
    measured = await saved_result_count(deps, job)
    return measured is not None and measured > measured_before


async def reschedule(
    deps: IndexDocumentDeps,
    job: Job,
    code: ErrorCode,
    attempt: AttemptCount = AttemptCount.COUNTED,
    category: JudgeFailureCategory | None = None,
) -> JobOutcome:
    async with deps.unit_of_work.begin() as transaction:
        if job.document_id is not None:
            document = await transaction.documents.lock(job.document_id)
            if document is not None:
                await _lock_share(transaction, document.group_id)
        if job.kind in EVALUATION_JOB_KINDS:
            # 이미 끝난 실행(판정)의 작업은 다시 예약하지 않는다.
            run = await transaction.evaluation_runs.lock(job.evaluation_run_id)
            if run is None or not still_runs(job, run):
                closed = await closed_outcome(transaction, job, run)
                await hold_attempt(transaction, job)
                await transaction.jobs.finish(job, closed, deps.now())
                return closed
        await hold_attempt(transaction, job)
        run_after = deps.now() + deps.retry.backoff(job.attempts)
        if await transaction.jobs.reschedule(job, run_after, code, attempt):
            return JobOutcome(JobStatus.QUEUED, code)
        failed = JobOutcome(JobStatus.FAILED, code)
        outcome = await close_failed_run(transaction, job, failed, deps.now(), category)
        await transaction.jobs.finish(job, outcome, deps.now())
        return outcome


async def return_evaluation(deps: IndexDocumentDeps, job: Job) -> JobOutcome:
    """종료 신호에 평가나 판정의 작업을 대기 중으로 되돌린다. 실패가 아니라서 오류 코드와 백오프를
    더하지 않고 시도 횟수에도 세지 않는다. 그 시도가 자기 일을 모두 멈춘 뒤에 부른다. 실행은
    "평가 중"(판정이면 "판정 중")으로 남아 다시 꺼낸 시도가 남은 것부터 잇는다. 실행이 끝났거나
    삭제됐거나 자기 판정이 아니면 작업만 닫는다."""
    async with deps.unit_of_work.begin() as transaction:
        run = await transaction.evaluation_runs.lock(job.evaluation_run_id)
        if run is None or not still_runs(job, run):
            closed = await closed_outcome(transaction, job, run)
            await hold_attempt(transaction, job)
            await transaction.jobs.finish(job, closed, deps.now())
            return closed
        await hold_attempt(transaction, job)
        returned = await transaction.jobs.reschedule(
            job, job.run_after, None, AttemptCount.RETURNED
        )
        if not returned:
            # 평가의 대기 작업은 시작할 때 하나만 넣으므로, 이 작업 행을 잠근 채 되돌리지
            # 못하는 것은 이 시도가 쓴 행이 아닐 때뿐이다.
            raise AttemptLostError
    return JobOutcome(JobStatus.QUEUED, None)


async def exhaust(
    deps: IndexDocumentDeps,
    job: Job,
    code: ErrorCode,
    category: JudgeFailureCategory | None = None,
) -> JobOutcome:
    outcome = JobOutcome(JobStatus.FAILED, code)
    if job.document_id is None:
        return await _exhaust_source_job(deps, job, outcome, category)
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(job.document_id)
        targets = (
            None
            if document is None
            else await lock_targets(transaction, document.group_id, Exclusive.ALL)
        )
        await hold_attempt(transaction, job)
        if document is not None and targets is not None:
            claimant = await _claimant(transaction, job, document, targets.writable)
            if claimant is not _Claimant.OTHER:
                stale = [
                    version
                    for version in targets.writable
                    if await _is_stale(transaction, document, version)
                ]
                if document.status is not DocumentStatus.PARSED and (
                    claimant is _Claimant.THIS_JOB
                    or document.status is DocumentStatus.RECEIVED
                    or stale
                ):
                    # 버전에 실패를 쓰면 전환 검사가 버전을 물릴 수 있어 그 앞에서 본다.
                    await _write_document_outcome(
                        transaction, document, targets.writable, code, deps.now()
                    )
                for version in targets.writable:
                    if version in stale:
                        await mark_version_failed(transaction, document, version, code, deps.now())
                        continue
                    # 이미 실패로 적힌 버전은 오류 코드를 덮지 않고 옛 내용의 조각만 치운다.
                    state = await transaction.index.get_state(document.id, version.id)
                    if state is not None and state.status is IndexStateStatus.FAILED:
                        await drop_stale_results(transaction, document, version)
                await check_building_switches(transaction, stale)
                if targets.unreached:
                    await follow_up(transaction, document.id, job.request_id, deps.now())
        await transaction.jobs.finish(job, outcome, deps.now())
    return outcome


async def _exhaust_source_job(
    deps: IndexDocumentDeps,
    job: Job,
    outcome: JobOutcome,
    category: JudgeFailureCategory | None,
) -> JobOutcome:
    """문서를 가리키지 않는 작업(동기화, 평가 따위)을 끝낸다. 잠글 문서나 지식베이스가 없고, 동기화
    기록이 아직 끝나지 않았으면 그 작업의 오류 코드로 실패로 닫는다. 평가 작업은 도는 평가 실행을
    같은 코드로 닫고, 실행이 이미 끝났으면 작업이 그 끝을 따른다. 잠금 순서는 동기화
    본문(`sync_source`)과 같이 동기화 기록 행이 먼저이고 작업 행(`hold_attempt`)이 마지막이다.
    순서가 다르면 작업 담당 기록을 잃은 앞 시도와 인수한 시도가 서로 상대의 행을 기다린다. 기록을
    먼저 고쳐도 잃은 시도는 `hold_attempt`가 올리는 예외로 작업 단위째 되돌려져 기록에 남지
    않는다."""
    async with deps.unit_of_work.begin() as transaction:
        if job.kind is JobKind.SYNC_SOURCE and outcome.error_code is not None:
            # 취소를 요청한 동기화는 기록이 `sync_cancelled`로 닫히므로 작업에도 같은 코드를 적는다.
            code = await fail_record(transaction, job, outcome.error_code, deps.now())
            outcome = JobOutcome(outcome.status, code)
        # 평가나 판정의 작업을 실패로 닫으면 실행(판정)도 함께 닫는다. 실행 행을 작업 행보다 먼저
        # 잠근다.
        outcome = await close_failed_run(transaction, job, outcome, deps.now(), category)
        await hold_attempt(transaction, job)
        await transaction.jobs.finish(job, outcome, deps.now())
    return outcome


async def _lock_share(transaction: Transaction, group_id: UUID) -> None:
    """그 그룹이 든 지식베이스 행을 ID 순으로 함께 읽는 잠금으로 잡는다(다시 예약하는 작업 단위는
    조각도 색인 상태도 쓰지 않으므로 소속을 다시 읽지 않는다)."""
    listed = await transaction.catalog.list_knowledge_bases_of_group(group_id)
    await transaction.catalog.lock_knowledge_bases([row.id for row in listed], LockMode.SHARE)


class _Claimant(StrEnum):
    """문서를 마지막으로 맡은 것이 누구인가. `OTHER`면 이 시도는 문서 쪽에 실패를 쓰지 않는다."""

    THIS_JOB = "this_job"
    # 올린 세대가 작업 행에 없다(문서를 맡기 전에 실패했거나 다시 꺼낸 작업이다).
    UNKNOWN = "unknown"
    OTHER = "other"


async def _claimant(
    transaction: Transaction, job: Job, document: Document, versions: list[IndexVersion]
) -> _Claimant:
    if document.deleted_at is not None or document.purged_at is not None:
        return _Claimant.OTHER
    if await transaction.jobs.has_other_job_from_start(document.id, job.id):
        return _Claimant.OTHER
    held = await transaction.jobs.get(job.id)
    raised = None if held is None else held.raised_generation
    if raised is None:
        settled = await _settled_by_another_job(transaction, job, document, versions)
        return _Claimant.OTHER if settled else _Claimant.UNKNOWN
    return _Claimant.THIS_JOB if raised == document.generation else _Claimant.OTHER


async def _settled_by_another_job(
    transaction: Transaction, job: Job, document: Document, versions: list[IndexVersion]
) -> bool:
    """이 작업이 대기에 든 뒤에(`run_after`는 다시 넣고 다시 예약할 때마다 새로 쓴다) 다른 작업이
    끝났고 문서가 이미 건너뜀이나 실패라, 이 작업에 남은 일이 없는가. 이 판정이 없으면 그 뒤에 생긴
    버전이 색인되지 않은 버전으로 읽혀 결과를 덮고, 버전에 실패를 써서 맞추기 작업이 그 문서를 다시
    넣지 않는다. 끝난 작업이 아무것도 쓰지 못했을 수 있어, 새 내용(`received`)과 `pending`인 버전은
    이 작업의 일로 본다."""
    if document.status not in (DocumentStatus.SKIPPED, DocumentStatus.FAILED):
        return False
    if not await transaction.jobs.has_job_finished_after(document.id, job.run_after):
        return False
    for version in versions:
        state = await transaction.index.get_state(document.id, version.id)
        if state is not None and state.status is IndexStateStatus.PENDING:
            return False
    return True


async def _write_document_outcome(
    transaction: Transaction,
    document: Document,
    versions: list[IndexVersion],
    code: ErrorCode,
    now: datetime,
) -> None:
    """끝내 실패한 작업의 문서 상태를 쓴다. 지금 내용의 조각이 있는 버전(만드는 중인 버전도 센다)이
    있으면 `parsed`로 두고(옛 설정의 조각과 실패로 적힌 버전의 조각도 센다), 실패를 쓴 버전이 있으면
    색인 상태가 그것을 말한다. 없으면 `failed`와
    이번 오류 코드다. 건너뜀 사유는 비운다 (데이터베이스는 `skipped`가 아닌 문서에 사유를 받지
    않는다)."""
    searchable = False
    for version in versions:
        chunks = await transaction.index.list_chunks(document.id, version.id)
        if any(chunk.source_content_hash == document.content_hash for chunk in chunks):
            searchable = True
    await transaction.documents.update(
        replace(
            document,
            status=DocumentStatus.PARSED if searchable else DocumentStatus.FAILED,
            error_code=None if searchable else code,
            skip_reason=None,
            modified_at=now,
        )
    )


async def _is_stale(transaction: Transaction, document: Document, version: IndexVersion) -> bool:
    """문서가 그 버전에 지금 내용으로 색인되어 있지 않은가. 색인 상태가 `pending`이거나 없거나,
    `indexed`인데 만든 내용 해시가 문서의 내용 해시와 다르면 그렇다."""
    state = await transaction.index.get_state(document.id, version.id)
    if state is None or state.status is IndexStateStatus.PENDING:
        return True
    return (
        state.status is IndexStateStatus.INDEXED
        and state.built_content_hash != document.content_hash
    )
