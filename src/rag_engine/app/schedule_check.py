"""일정 확인 한 번(source-sync 명세 "일정과 일정 확인", 스토리 10, 11, 12, 13, 21, 22).

원천의 일정 확인 한 번은 작업 단위 하나다. 다음 실행 시각이 지났고 일시 중지도 지움 표시도 없는
원천의 행을 `FOR NO KEY UPDATE SKIP LOCKED`로 잠근다. 다른 연결이 잡은 행은 기다리지 않고 건너뛰므로
작업자를 여럿 띄워도 같은 일정이 한 번만 시작된다(프로브 `schedule-once`의 A2). `FOR UPDATE`가
아니라 키를 건드리지 않는 잠금인 까닭은, 지금 동기화가 작업 행을 넣을 때 외래 키 확인이 거는
`FOR KEY SHARE`를 막지 않아 두 요청이 서로를 기다리는 교착을 피하기 위해서다. 잡은 원천마다 동기화
기록(`trigger`가 `schedule`)과 동기화 작업을 넣고 다음 실행 시각을 지금 다음의 시각으로 옮긴 뒤 한
번에 커밋한다. 놓친 회차가 여럿이어도 한 번만 넣는다.

같은 원천의 동기화가 대기 중이거나 실행 중이면 작업을 넣지 않고 기록을 `not_started`로 남긴다(실패
사유 `sync_in_progress`, 시작 시각은 비우고 끝 시각은 만든 시각과 같다). 일정이 넣은 작업에는 새
요청 ID를 붙이고, 일정이 시작한 동기화에는 "빈 목록도 반영"과 "모두 다시 읽기"가 없다. 어느 원천의
일정이 계산하지 못하는 글이면(저장할 때 확인한 글이라 일어나지 않는 일이다) 이 작업 단위 전체를
되돌린다. 로그와 다시 하기는 부르는 쪽(작업자)의 몫이다.

같은 모듈의 `check_backup_schedules`는 백업 예약을 같은 방식으로 본다(backup-upgrade 명세 "백업
예약"). 켜진 예약의 행을 잠그고 때가 된 것마다 백업 작업을 넣는다. 백업 작업은 설치 전체에 하나만
들어갈 수 있어, 못 넣은 예약은 다음 실행 시각을 옮기지 않고 다음 확인이 다시 넣는다.

`check_evaluation_schedules`는 평가 일정을 본다(eval-screen 명세 "일정과 알림"). 때가 된 일정은
잠그지 않고 찾고, 일정마다 작업 단위를 따로 열어 지식베이스 행, 평가 세트 행(둘은 함께 읽는 잠금),
일정 행의 차례로 잠근 뒤 켜져 있고 때가 됐는지를 다시 본다. 그래서 작업자가 여럿이어도 회차가 둘
들어가지 않고, 세트나 지식베이스의 삭제와 서로 기다리다 멈추지 않는다. 그 짝에 대기 중이거나 도는
평가가 있으면 `not_started` 실행을, 시작 확인에 걸리면 그 코드로 실패한 실행을 남긴다. 둘은 넣은
때를 끝난 때로도 적는다. 놓친 회차가 여럿이어도 한 번만 넣는다.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from rag_engine.app.evaluation_runs import enqueue_run, record_unstarted_run, start_problem
from rag_engine.domain.backups import BackupJobOptions, BackupTrigger
from rag_engine.domain.entities import (
    Job,
    JobKind,
    KnowledgeBase,
    Source,
    SyncRecord,
    SyncRecordStatus,
    SyncTrigger,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_queries import EvaluationQuery, QueryFilter
from rag_engine.domain.evaluation_runs import (
    NotStartedReason,
    RunStatus,
    Starter,
    StarterKind,
)
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.evaluation_sets import EvaluationSet
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import LockMode, ScheduleCalculator, Transaction, UnitOfWork

# 정리 작업을 넣는 때. 일정 시간대로 매일 새벽 3시다(명세 "정리 작업"). 원천의 일정이 아니라 이
# 저장소가 정한 값이라 설정으로 열지 않는다.
CLEANUP_SCHEDULE: Final = "0 3 * * *"
# 가장 최근의 새벽 3시를 찾으려고 지금에서 거슬러 오르는 폭. 새벽 3시는 하루 간격(서머타임이 있는
# 시간대에서도 스물세 시간에서 스물다섯 시간)이라 이틀이면 한 번은 든다.
_CLEANUP_LOOKBACK: Final = timedelta(days=2)


@dataclass(frozen=True, slots=True)
class ScheduledSync:
    """일정 확인이 한 원천에서 한 일. `job_id`가 없으면 앞 동기화가 돌고 있어 시작하지 않은
    회차다."""

    source: str
    sync_record_id: UUID
    job_id: UUID | None
    request_id: UUID

    @property
    def started(self) -> bool:
        return self.job_id is not None


async def check_schedules(
    unit_of_work: UnitOfWork, calculator: ScheduleCalculator, *, now: datetime
) -> list[ScheduledSync]:
    """`now`에 시각이 지난 원천마다 동기화를 한 번 시작시키고, 한 일을 원천 순서대로 낸다."""
    async with unit_of_work.begin() as transaction:
        handled: list[ScheduledSync] = []
        for source in await transaction.catalog.lock_due_sources(now):
            result = await _start(transaction, calculator, source, now)
            if result is not None:
                handled.append(result)
        return handled


@dataclass(frozen=True, slots=True)
class ScheduledBackup:
    """일정 확인이 한 백업 예약에서 넣은 백업 작업. `schedule_name`은 예약의 이름이다."""

    schedule_name: str
    schedule_id: UUID
    job_id: UUID
    request_id: UUID


async def check_backup_schedules(
    unit_of_work: UnitOfWork, calculator: ScheduleCalculator, *, now: datetime
) -> list[ScheduledBackup]:
    """`now`에 때가 된 켜진 백업 예약마다 백업 작업을 넣고, 넣은 것을 다음 실행 시각이 오래된 예약
    순서로 낸다(backup-upgrade 명세 "백업 예약", "한 번에 하나와 끊긴 백업").

    예약의 행은 잠그고 읽는다. 예약을 끄거나 고치는 요청이 잡은 행은 기다리지 않고 건너뛰고 다음
    확인이 본다. 놓친 때가 여럿이어도 한 번만 넣는다. 작업을 넣으려다 대기 중이거나 도는 백업 작업이
    있어 유일 색인에 걸리면 그 예약의 다음 실행 시각은 옮기지 않는다. 앞 백업이 끝난 뒤의 확인이
    다시 넣는다. 때가 겹친 예약이 여럿이면 하나가 들어가고 나머지가 그렇게 기다린다."""
    async with unit_of_work.begin() as transaction:
        started: list[ScheduledBackup] = []
        for schedule in await transaction.backup_schedules.lock_due(now):
            request_id = new_id()
            options = BackupJobOptions(BackupTrigger.SCHEDULE, schedule_id=schedule.id)
            job = await transaction.jobs.enqueue_backup(options.to_mapping(), request_id, now)
            if job is None:
                continue
            following = calculator.next_run(schedule.schedule, now)
            # 이 행은 `lock_due`가 잠가 끄기 요청이 끼어들 수 없다. `set_next_run_at`의 `enabled`
            # 조건은 잠금을 거치지 않는 다른 길이 꺼진 예약에 시각을 적는 일을 막으려는 이중 장치라
            # 반환값을 보지 않는다.
            await transaction.backup_schedules.set_next_run_at(schedule.id, following)
            started.append(ScheduledBackup(schedule.name, schedule.id, job.id, request_id))
        return started


@dataclass(frozen=True, slots=True)
class ScheduledEvaluation:
    """일정 확인이 평가 일정 하나에서 넣은 회차. `status`는 대기 중, 실패, 시작하지 않음 가운데
    하나다. `reason`은 시작하지 않음이면 앞 평가의 상태, 실패면 걸린 확인의 코드다."""

    schedule_id: UUID
    run_id: UUID
    status: RunStatus
    reason: NotStartedReason | ErrorCode | None
    request_id: UUID


async def check_evaluation_schedules(
    unit_of_work: UnitOfWork,
    calculator: ScheduleCalculator,
    *,
    reranker_installed: bool,
    now: datetime,
) -> AsyncIterator[ScheduledEvaluation]:
    """`now`에 때가 된 켜진 평가 일정마다 회차를 하나 넣고, 다음 실행 시각이 오래된 일정부터
    회차를 커밋할 때마다 낸다. 뒤 일정에서 예외가 나도 앞에서 넣은 회차는 부르는 쪽이 이미 받았다.
    `reranker_installed`는 이 설치에 리랭커 서버가 있는지다."""
    async with unit_of_work.begin() as transaction:
        due = await transaction.evaluation_schedules.list_due(now)
    for schedule in due:
        async with unit_of_work.begin() as transaction:
            recorded = await _evaluation_round(
                transaction, calculator, schedule, reranker_installed=reranker_installed, now=now
            )
        if recorded is not None:
            yield recorded


async def _evaluation_round(
    transaction: Transaction,
    calculator: ScheduleCalculator,
    found: EvaluationSchedule,
    *,
    reranker_installed: bool,
    now: datetime,
) -> ScheduledEvaluation | None:
    """잠그지 않고 찾은 일정 하나의 회차. 잠근 뒤에 보니 삭제됐거나 꺼졌거나 다른 작업자가 이미
    넣었으면 `None`이다."""
    locked = await _lock_due(transaction, found, now)
    if locked is None:
        return None
    knowledge_base, evaluation_set, schedule = locked
    started_by = Starter(StarterKind.SCHEDULE, schedule.schedule)
    request_id = new_id()
    reason: NotStartedReason | ErrorCode | None = await _active_reason(transaction, schedule)
    queries: list[EvaluationQuery] = []
    if reason is None:
        queries = await transaction.evaluation_queries.list_page(
            evaluation_set.id, QueryFilter(), None, None
        )
        problem = start_problem(
            knowledge_base,
            queries,
            rerank=schedule.rerank,
            reranker_installed=reranker_installed,
        )
        reason = None if problem is None else problem.code
    if reason is None:
        status = RunStatus.QUEUED
        run_id = await enqueue_run(
            transaction,
            knowledge_base,
            evaluation_set,
            queries,
            rerank=schedule.rerank,
            started_by=started_by,
            schedule_id=schedule.id,
            request_id=request_id,
            now=now,
            judge=schedule.judge,
        )
    else:
        status = RunStatus.NOT_STARTED if isinstance(reason, NotStartedReason) else RunStatus.FAILED
        run_id = await record_unstarted_run(
            transaction,
            knowledge_base,
            evaluation_set,
            rerank=schedule.rerank,
            started_by=started_by,
            schedule_id=schedule.id,
            reason=reason,
            now=now,
        )
    await transaction.evaluation_schedules.set_next_run_at(
        schedule.id, calculator.next_run(schedule.schedule, now)
    )
    return ScheduledEvaluation(schedule.id, run_id, status, reason, request_id)


async def _lock_due(
    transaction: Transaction, found: EvaluationSchedule, now: datetime
) -> tuple[KnowledgeBase, EvaluationSet, EvaluationSchedule] | None:
    """지식베이스 행, 세트 행, 일정 행의 차례로 잠근다. 셋 가운데 없는 것이 있거나 일정이 꺼졌거나
    때가 아니면 `None`이다."""
    knowledge_bases = await transaction.catalog.lock_knowledge_bases(
        [found.knowledge_base_id], LockMode.SHARE
    )
    evaluation_set = await transaction.evaluation_sets.lock_shared(found.eval_set_id)
    if not knowledge_bases or evaluation_set is None:
        return None
    schedule = await transaction.evaluation_schedules.lock(found.id)
    if (
        schedule is None
        or not schedule.enabled
        or schedule.next_run_at is None
        or schedule.next_run_at > now
    ):
        return None
    return knowledge_bases[0], evaluation_set, schedule


async def _active_reason(
    transaction: Transaction, schedule: EvaluationSchedule
) -> NotStartedReason | None:
    """그 짝에 대기 중이거나 도는 평가가 있으면 그 상태. 도는 것이 하나라도 있으면 돌고 있었다고
    적는다."""
    active = await transaction.evaluation_runs.list_active(
        [(schedule.eval_set_id, schedule.knowledge_base_id)]
    )
    if not active:
        return None
    if any(run.status is RunStatus.RUNNING for run in active):
        return NotStartedReason.RUNNING
    return NotStartedReason.QUEUED


async def check_cleanup(
    unit_of_work: UnitOfWork, calculator: ScheduleCalculator, *, now: datetime
) -> Job | None:
    """일정 시간대로 가장 최근의 새벽 3시 뒤에 넣은 정리 작업이 없으면 하나 넣고 낸다. 이미 있으면
    `None`이다. 정리 작업을 넣은 적이 없는 설치에서는 첫 확인이 넣는다. 작업자가 며칠 꺼져 있었어도
    다시 켠 뒤의 첫 확인이 한 번만 넣는다. 대기 중이거나 실행 중인 정리 작업이 있어도 넣지 않는다.
    여러 작업자가 함께 확인해도 하나만 들어가는 것은 `enqueue_cleanup`이 맡는다."""
    since = _latest_cleanup_time(calculator, now)
    async with unit_of_work.begin() as transaction:
        return await transaction.jobs.enqueue_cleanup(since, new_id(), now)


def _latest_cleanup_time(calculator: ScheduleCalculator, now: datetime) -> datetime:
    """`now` 이전이거나 같은 가장 최근의 새벽 3시."""
    latest = calculator.next_run(CLEANUP_SCHEDULE, now - _CLEANUP_LOOKBACK)
    while (following := calculator.next_run(CLEANUP_SCHEDULE, latest)) <= now:
        latest = following
    return latest


async def _start(
    transaction: Transaction, calculator: ScheduleCalculator, source: Source, now: datetime
) -> ScheduledSync | None:
    if source.schedule is None:
        # 일정이 없는데 시각만 남은 원천이다. 일정을 없앨 때 시각도 함께 비우므로 보통은 없다.
        await transaction.catalog.set_next_run_at(source.id, None)
        return None
    following = calculator.next_run(source.schedule, now)
    request_id = new_id()
    job = await transaction.jobs.enqueue_source_job(
        JobKind.SYNC_SOURCE, source.id, {}, request_id, now
    )
    record = SyncRecord(
        id=new_id(),
        source_id=source.id,
        job_id=None if job is None else job.id,
        trigger=SyncTrigger.SCHEDULE,
        options={},
        status=SyncRecordStatus.NOT_STARTED if job is None else SyncRecordStatus.QUEUED,
        failure_code=ErrorCode.SYNC_IN_PROGRESS.value if job is None else None,
        created_at=now,
        started_at=None,
        finished_at=now if job is None else None,
        listed=None,
        added=0,
        updated=0,
        deleted=0,
        unchanged=0,
        skipped={},
        not_accepted={},
        failed={},
    )
    await transaction.sync_records.add(record)
    await transaction.catalog.set_next_run_at(source.id, following)
    return ScheduledSync(source.name, record.id, record.job_id, request_id)
