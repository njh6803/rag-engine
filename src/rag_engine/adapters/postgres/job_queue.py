"""`JobQueue` 어댑터. 작업 표의 대기열이다(명세 "수집 파이프라인과 작업", ADR 0009).

같은 문서의 대기(`queued`) 작업은 부분 유일 색인으로 하나라서, 넣는 쪽은 `INSERT … ON CONFLICT … DO
UPDATE` 한 문장으로 있는 행을 다시 쓴다. 있는지 보는 일과 넣는 일이 한 문장이어야 같은 문서에 동시에
넣어도 대기 작업이 둘이 되지 않는다. 알림(`NOTIFY rag_jobs`)은 PostgreSQL이 커밋 때 보낸다.

작업 담당 기록을 쓰는 문장(`finish`, `extend_lease`, `reschedule`)은 모두 작업 행 조건
(`_attempt_of`)을 걸어, 작업 담당 기록의 기한이 끝나 다른 작업자가 가져간 작업 행은 쓰지 않는다.
쓰지 않았음을 `finish`와 `extend_lease`는 `AttemptLostError`로, `reschedule`은 `False`로 알린다.
"""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

import psycopg
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.diag_activity import ErrorCodeCount, JobCount, JobQueueReport
from rag_engine.domain.entities import (
    EVALUATION_JOB_KINDS,
    EVALUATION_RUN_OPTION,
    NON_INDEX_JOB_KINDS,
    RECONCILE_KNOWLEDGE_BASE_OPTION,
    Job,
    JobKind,
    JobStatus,
    JsonValue,
)
from rag_engine.domain.errors import AttemptLostError, ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import AttemptCount, JobOutcome

NOTIFY_CHANNEL: Final = "rag_jobs"
_ENQUEUE_BATCH: Final = 1_000
# `ON CONFLICT`의 색인 추론 술어는 부분 색인의 술어와 글자가 같아야 한다. 값을 바인드 파라미터로
# 보내면 psycopg가 같은 문장을 다섯 번 돌린 뒤 서버에 준비시키고, 일반 계획은 파라미터를 상수로
# 접지 못해 색인을 찾지 못한다(`42P10`). 그래서 리터럴로 렌더링한다.
_QUEUED: Final[sa.ColumnClause[str]] = sa.literal_column(
    f"'{JobStatus.QUEUED.value}'", type_=sa.String()
)
_CLEANUP: Final[sa.ColumnClause[str]] = sa.literal_column(
    f"'{JobKind.CLEANUP.value}'", type_=sa.String()
)
# 원천 단위 작업의 부분 유일 색인(`uq_jobs_source_id_kind_active`)의 술어. 같은 까닭으로 글자로
# 적는다. 바인드 값으로 적은 문장은 같은 연결에서 되풀이하다 `42P10`으로 실패했다(명세 "작업
# 대기열").
_SOURCE_JOB_ACTIVE: Final = sa.text(
    "document_id IS NULL AND status IN ('queued', 'running')"
    " AND kind NOT IN ('reconcile_knowledge_base', 'run_evaluation', 'judge_evaluation')"
)
# 맞추기 작업의 부분 유일 색인(`uq_jobs_reconcile_knowledge_base_queued`)의 추론 식과 술어. 같은
# 까닭으로 글자로 적는다.
_RECONCILE_KEY: Final = sa.text("(options ->> 'knowledge_base_id')")
_RECONCILE_QUEUED: Final = sa.text("kind = 'reconcile_knowledge_base' AND status = 'queued'")
_RECONCILE_UNIQUE_INDEX: Final = "uq_jobs_reconcile_knowledge_base_queued"
_DOCUMENT_UNIQUE_INDEX: Final = "uq_jobs_document_id_queued"
_EVALUATION_UNIQUE_INDEX: Final = "uq_jobs_evaluation_run_queued"
# 색인 작업, 맞추기 작업, 평가 작업을 다시 예약해 대기로 되돌리다 걸릴 수 있는 대기 작업의 유일
# 색인. 걸렸으면 다른 대기 작업이 있는 것이다.
_QUEUED_UNIQUE_INDEXES: Final = frozenset(
    {_DOCUMENT_UNIQUE_INDEX, _RECONCILE_UNIQUE_INDEX, _EVALUATION_UNIQUE_INDEX}
)
_NON_INDEX_KINDS: Final = sorted(kind.value for kind in NON_INDEX_JOB_KINDS)


def _job(row: sa.RowMapping) -> Job:
    error_code: str | None = row["last_error_code"]
    return Job(
        id=row["id"],
        kind=JobKind(row["kind"]),
        document_id=row["document_id"],
        status=JobStatus(row["status"]),
        attempts=row["attempts"],
        run_after=row["run_after"],
        leased_until=row["leased_until"],
        worker_id=row["worker_id"],
        raised_generation=row["raised_generation"],
        last_error_code=None if error_code is None else ErrorCode(error_code),
        request_id=row["request_id"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        source_id=row["source_id"],
        options=row["options"],
    )


def _attempt_of(job: Job) -> list[sa.ColumnElement[bool]]:
    """이 시도가 쓴 작업 행만 고르는 조건. 작업 담당 기록의 기한이 끝나 다른 작업자가 가져간
    작업(작업자 ID나 시도 횟수가 다르다)은 고르지 않는다. 지식베이스 행을 잠금 순서에 맞게 작업 행
    앞에서 잠그는 것은 부르는 쪽의 몫이다(다시 예약하기와 재시도 소진은 `app/job_failure.py`가, 색인
    작업 자신의 작업 단위는 `app/index_document.py`가 잠근다)."""
    return [
        tables.jobs.c.id == job.id,
        tables.jobs.c.worker_id == job.worker_id,
        tables.jobs.c.attempts == job.attempts,
    ]


def _new_index_job(document_id: UUID, request_id: UUID, now: datetime) -> dict[str, object]:
    """새로 넣는 색인 작업 행의 값."""
    return {
        "id": new_id(),
        "kind": JobKind.INDEX_DOCUMENT.value,
        "document_id": document_id,
        "status": JobStatus.QUEUED.value,
        "run_after": now,
        "request_id": request_id,
        "created_at": now,
    }


class PostgresJobQueue:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def enqueue(self, document_id: UUID, request_id: UUID, now: datetime) -> Job:
        insertion = insert(tables.jobs).values(_new_index_job(document_id, request_id, now))
        statement = insertion.on_conflict_do_update(
            index_elements=[tables.jobs.c.document_id],
            index_where=tables.jobs.c.status == _QUEUED,
            set_={"run_after": insertion.excluded.run_after, "request_id": request_id},
        ).returning(tables.jobs)
        row = (await self._connection.execute(statement)).mappings().one()
        await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return _job(row)

    async def enqueue_source_job(
        self,
        kind: JobKind,
        source_id: UUID,
        options: Mapping[str, JsonValue],
        request_id: UUID,
        now: datetime,
    ) -> Job | None:
        statement = (
            insert(tables.jobs)
            .values(
                id=new_id(),
                kind=kind.value,
                source_id=source_id,
                options=dict(options),
                status=JobStatus.QUEUED.value,
                run_after=now,
                request_id=request_id,
                created_at=now,
            )
            .on_conflict_do_nothing(
                index_elements=[tables.jobs.c.source_id, tables.jobs.c.kind],
                index_where=_SOURCE_JOB_ACTIVE,
            )
            .returning(tables.jobs)
        )
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        if row is None:
            return None
        await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return _job(row)

    async def enqueue_reconcile(
        self, knowledge_base_id: UUID | None, request_id: UUID, now: datetime
    ) -> Job:
        jobs = tables.jobs
        options: dict[str, JsonValue] = (
            {}
            if knowledge_base_id is None
            else {RECONCILE_KNOWLEDGE_BASE_OPTION: str(knowledge_base_id)}
        )
        insertion = insert(jobs).values(
            id=new_id(),
            kind=JobKind.RECONCILE_KNOWLEDGE_BASE.value,
            options=options,
            status=JobStatus.QUEUED.value,
            run_after=now,
            request_id=request_id,
            created_at=now,
        )
        statement = insertion.on_conflict_do_update(
            index_elements=[_RECONCILE_KEY],
            index_where=_RECONCILE_QUEUED,
            # 실행 시각은 앞으로만 당긴다. 백오프로 미뤄 둔 작업을 더 늦추지 않는다.
            set_={
                "run_after": sa.func.least(jobs.c.run_after, insertion.excluded.run_after),
                "request_id": request_id,
            },
        ).returning(jobs)
        row = (await self._connection.execute(statement)).mappings().one()
        await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return _job(row)

    async def enqueue_cleanup(self, since: datetime, request_id: UUID, now: datetime) -> Job | None:
        jobs = tables.jobs
        recent = sa.exists().where(jobs.c.kind == JobKind.CLEANUP.value, jobs.c.created_at >= since)
        # 상수와 값은 칸의 형으로 적어 서버가 자리 표시 값의 형을 따로 추론하지 않게 한다.
        candidate = sa.select(
            sa.literal(new_id(), type_=jobs.c.id.type),
            _CLEANUP,
            _QUEUED,
            sa.literal(now, type_=jobs.c.run_after.type),
            sa.literal(request_id, type_=jobs.c.request_id.type),
            sa.literal(now, type_=jobs.c.created_at.type),
        ).where(~recent)
        statement = (
            insert(jobs)
            .from_select(
                ["id", "kind", "status", "run_after", "request_id", "created_at"], candidate
            )
            .on_conflict_do_nothing(
                index_elements=[jobs.c.source_id, jobs.c.kind], index_where=_SOURCE_JOB_ACTIVE
            )
            .returning(jobs)
        )
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        if row is None:
            return None
        await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return _job(row)

    async def latest_source_job(self, source_id: UUID, kind: JobKind) -> Job | None:
        jobs = tables.jobs
        row = (
            (
                await self._connection.execute(
                    sa.select(jobs)
                    .where(jobs.c.source_id == source_id, jobs.c.kind == kind.value)
                    .order_by(jobs.c.id.desc())
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _job(row)

    async def delete_jobs_of_documents(self, document_ids: Sequence[UUID]) -> None:
        await self._connection.execute(
            sa.delete(tables.jobs).where(tables.jobs.c.document_id.in_(document_ids))
        )

    async def delete_jobs_of_source(self, source_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.jobs).where(tables.jobs.c.source_id == source_id)
        )

    async def delete_queued(self, document_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.jobs).where(
                tables.jobs.c.document_id == document_id,
                tables.jobs.c.status == JobStatus.QUEUED.value,
            )
        )

    async def lock_queued_source_job(self, source_id: UUID, kind: JobKind) -> Job | None:
        jobs = tables.jobs
        row = (
            (
                await self._connection.execute(
                    sa.select(jobs)
                    .where(
                        jobs.c.source_id == source_id,
                        jobs.c.kind == kind.value,
                        jobs.c.status == JobStatus.QUEUED.value,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _job(row)

    async def delete_queued_job(self, job_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.jobs).where(
                tables.jobs.c.id == job_id, tables.jobs.c.status == JobStatus.QUEUED.value
            )
        )

    async def fail_queued_job(self, job_id: UUID, code: ErrorCode, now: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.jobs)
            .where(tables.jobs.c.id == job_id, tables.jobs.c.status == JobStatus.QUEUED.value)
            .values(
                status=JobStatus.FAILED.value,
                last_error_code=code.value,
                finished_at=now,
                leased_until=None,
            )
        )

    async def enqueue_missing(
        self, document_ids: Sequence[UUID], request_id: UUID, now: datetime
    ) -> int:
        # 작업 행 여럿을 잡는 작업 단위끼리 교착하지 않으려면 모두 문서 ID 순으로 잡아야 한다.
        # 문서마다 대기 작업은 하나뿐이라 이것이 대기 작업 행의 전체 순서다. 있는 행을 먼저 모두
        # 잠그고 없는 문서를 뒤에 넣으면 두 단계를 합친 순서가 어긋나, 그 사이에 앞 문서의 작업이
        # 생긴 쪽과 서로 기다린다(`40P01`, `tests/adapters/test_reconcile_interleaving.py`가 그
        # 모양을 만든다). 그래서 문장 하나가 `VALUES`의 차례대로 문서마다 넣거나 잠근다. 거짓 조건의
        # `DO UPDATE`는 있는 행을 고치지 않고 잠그기만 하고, 돌려받는 행은 새로 넣은 것뿐이다.
        # psycopg는 한 문장에 바인드 파라미터를 65535개까지만 받으므로 묶음으로 나눠 보낸다.
        jobs = tables.jobs
        ordered = sorted(document_ids)
        enqueued = 0
        for start in range(0, len(ordered), _ENQUEUE_BATCH):
            insertion = insert(jobs).values(
                [
                    _new_index_job(document_id, request_id, now)
                    for document_id in ordered[start : start + _ENQUEUE_BATCH]
                ]
            )
            statement = insertion.on_conflict_do_update(
                index_elements=[jobs.c.document_id],
                index_where=jobs.c.status == _QUEUED,
                set_={"run_after": jobs.c.run_after},
                where=sa.false(),
            ).returning(jobs.c.id)
            enqueued += len((await self._connection.scalars(statement)).all())
        if enqueued:
            await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return enqueued

    async def get(self, job_id: UUID) -> Job | None:
        row = (
            (
                await self._connection.execute(
                    sa.select(tables.jobs).where(tables.jobs.c.id == job_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _job(row)

    async def list_jobs(
        self, status: JobStatus | None, limit: int, after: UUID | None
    ) -> list[Job]:
        query = sa.select(tables.jobs).order_by(tables.jobs.c.id.desc()).limit(limit)
        if status is not None:
            query = query.where(tables.jobs.c.status == status.value)
        if after is not None:
            query = query.where(tables.jobs.c.id < after)
        rows = (await self._connection.execute(query)).mappings().all()
        return [_job(row) for row in rows]

    async def has_active_job(self, document_id: UUID) -> bool:
        active = sa.select(tables.jobs.c.id).where(
            tables.jobs.c.document_id == document_id,
            tables.jobs.c.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
        )
        return bool(await self._connection.scalar(sa.select(active.exists())))

    async def has_running_job(self, document_id: UUID) -> bool:
        running = sa.select(tables.jobs.c.id).where(
            tables.jobs.c.document_id == document_id,
            tables.jobs.c.status == JobStatus.RUNNING.value,
        )
        return bool(await self._connection.scalar(sa.select(running.exists())))

    async def has_active_source_job(self, source_id: UUID, kinds: Sequence[JobKind]) -> bool:
        active = sa.select(tables.jobs.c.id).where(
            tables.jobs.c.source_id == source_id,
            tables.jobs.c.kind.in_([kind.value for kind in kinds]),
            tables.jobs.c.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
        )
        return bool(await self._connection.scalar(sa.select(active.exists())))

    async def queue_report(self, now: datetime) -> JobQueueReport:
        """작업 표에 남은 줄 전체의 집계. 읽는 칸은 종류, 상태, 마지막 오류 코드, 넣은 시각, 시작
        시각뿐이고 작업의 옵션과 문서와 원천의 ID는 읽지 않는다. 종류와 상태, 코드는 이름 차례로
        낸다."""
        jobs = tables.jobs
        counted = await self._connection.execute(
            sa.select(jobs.c.kind, jobs.c.status, sa.func.count())
            .group_by(jobs.c.kind, jobs.c.status)
            .order_by(jobs.c.kind, jobs.c.status)
        )
        coded = await self._connection.execute(
            sa.select(jobs.c.last_error_code, sa.func.count())
            .where(jobs.c.last_error_code.is_not(None))
            .group_by(jobs.c.last_error_code)
            .order_by(jobs.c.last_error_code)
        )
        oldest, last_started = (
            await self._connection.execute(
                sa.select(
                    sa.func.min(jobs.c.created_at).filter(jobs.c.status == JobStatus.QUEUED.value),
                    sa.func.max(jobs.c.started_at),
                )
            )
        ).one()
        return JobQueueReport(
            counts=[
                JobCount(JobKind(kind), JobStatus(status), count) for kind, status, count in counted
            ],
            error_codes=[ErrorCodeCount(code, count) for code, count in coded],
            oldest_queued_seconds=None
            if oldest is None
            else max(0, int((now - oldest).total_seconds())),
            last_started_at=last_started,
        )

    async def has_running_backup(self) -> bool:
        running = sa.select(tables.jobs.c.id).where(
            tables.jobs.c.kind == JobKind.BACKUP.value,
            tables.jobs.c.status == JobStatus.RUNNING.value,
        )
        return bool(await self._connection.scalar(sa.select(running.exists())))

    async def find_active_source_job(self, source_id: UUID, kinds: Sequence[JobKind]) -> Job | None:
        row = (
            (
                await self._connection.execute(
                    sa.select(tables.jobs)
                    .where(
                        tables.jobs.c.source_id == source_id,
                        tables.jobs.c.kind.in_([kind.value for kind in kinds]),
                        tables.jobs.c.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
                    )
                    .order_by(tables.jobs.c.id.desc())
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _job(row)

    async def enqueue_evaluation(self, run_id: UUID, request_id: UUID, now: datetime) -> None:
        await self._enqueue_for_run(JobKind.RUN_EVALUATION, run_id, request_id, now)

    async def enqueue_judgment(self, run_id: UUID, request_id: UUID, now: datetime) -> UUID:
        return await self._enqueue_for_run(JobKind.JUDGE_EVALUATION, run_id, request_id, now)

    async def _enqueue_for_run(
        self, kind: JobKind, run_id: UUID, request_id: UUID, now: datetime
    ) -> UUID:
        job_id = new_id()
        await self._connection.execute(
            sa.insert(tables.jobs).values(
                id=job_id,
                kind=kind.value,
                options={EVALUATION_RUN_OPTION: str(run_id)},
                status=JobStatus.QUEUED.value,
                run_after=now,
                request_id=request_id,
                created_at=now,
            )
        )
        await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return job_id

    async def fail_queued_evaluation_job(
        self,
        run_id: UUID,
        code: ErrorCode,
        now: datetime,
        *,
        kind: JobKind = JobKind.RUN_EVALUATION,
    ) -> None:
        jobs = tables.jobs
        await self._connection.execute(
            sa.update(jobs)
            .where(
                jobs.c.kind == kind.value,
                jobs.c.options[EVALUATION_RUN_OPTION].astext == str(run_id),
                jobs.c.status == JobStatus.QUEUED.value,
            )
            .values(
                status=JobStatus.FAILED.value,
                last_error_code=code.value,
                finished_at=now,
                leased_until=None,
            )
        )

    async def claim(
        self,
        worker_id: str,
        now: datetime,
        lease_seconds: float,
        *,
        excluding: Collection[JobKind] = (),
    ) -> Job | None:
        # 색인 작업이 아닌 작업을 먼저 묻는다. 대기 중인 색인 작업이 10만 건 쌓여 있을 때 프로브
        # `schedule-once`의 F는 그 종류만 묻는 질의(`kind`가 색인 작업이 아님)가 1.6ms로 끝났고
        # 종류로 가른 순서는 193ms였다. 여기 질의의 조건은 `kind IN (…)`이라 프로브의 것과 글자는
        # 다르고, 그 질의가 같은 빠르기를 내는지는 이 저장소의 시험이 재지 않았다. 색인 작업이 아닌
        # 작업이 없을 때만 색인 작업을 묻는다.
        skipped = frozenset(kind.value for kind in excluding)
        non_index = await self._claim(
            worker_id, now, lease_seconds, index_documents=False, skipped=skipped
        )
        if non_index is not None:
            return non_index
        if JobKind.INDEX_DOCUMENT.value in skipped:
            return None
        return await self._claim(
            worker_id, now, lease_seconds, index_documents=True, skipped=skipped
        )

    async def _claim(
        self,
        worker_id: str,
        now: datetime,
        lease_seconds: float,
        *,
        index_documents: bool,
        skipped: frozenset[str],
    ) -> Job | None:
        jobs = tables.jobs
        kind_condition = (
            jobs.c.kind == JobKind.INDEX_DOCUMENT.value
            if index_documents
            else jobs.c.kind.in_([kind for kind in _NON_INDEX_KINDS if kind not in skipped])
        )
        picked = (
            sa.select(jobs.c.id)
            .where(
                kind_condition,
                sa.or_(
                    sa.and_(jobs.c.status == JobStatus.QUEUED.value, jobs.c.run_after <= now),
                    # 기한이 지난 도는 백업 작업은 다시 꺼내지 않는다. 끊긴 백업은 스스로 다시
                    # 돌리지 않고 닫는 쪽이 실패로 닫는다(`claim_expired_backup`).
                    sa.and_(
                        jobs.c.status == JobStatus.RUNNING.value,
                        jobs.c.leased_until <= now,
                        jobs.c.kind != JobKind.BACKUP.value,
                    ),
                ),
            )
            .order_by(jobs.c.run_after, jobs.c.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .cte("picked")
        )
        statement = (
            sa.update(jobs)
            .where(jobs.c.id == picked.c.id)
            .values(
                status=JobStatus.RUNNING.value,
                attempts=jobs.c.attempts + 1,
                raised_generation=None,
                worker_id=worker_id,
                leased_until=now + timedelta(seconds=lease_seconds),
                started_at=sa.func.coalesce(jobs.c.started_at, now),
            )
            .returning(jobs)
        )
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        return None if row is None else _job(row)

    async def hold_attempt(self, job: Job) -> bool:
        held = await self._connection.execute(
            sa.select(tables.jobs.c.id).where(*_attempt_of(job)).with_for_update()
        )
        return held.first() is not None

    async def record_raised_generation(self, job: Job, generation: int) -> None:
        await self._connection.execute(
            sa.update(tables.jobs).where(*_attempt_of(job)).values(raised_generation=generation)
        )

    async def finish(
        self,
        job: Job,
        outcome: JobOutcome,
        now: datetime,
        *,
        options: Mapping[str, JsonValue] | None = None,
    ) -> None:
        values: dict[str, object] = {
            "status": outcome.status.value,
            "last_error_code": None if outcome.error_code is None else outcome.error_code.value,
            "finished_at": now,
            "leased_until": None,
        }
        if options is not None:
            values["options"] = dict(options)
        finished = await self._connection.execute(
            sa.update(tables.jobs)
            .where(*_attempt_of(job))
            .values(values)
            .returning(tables.jobs.c.id)
        )
        if finished.first() is None:
            raise AttemptLostError

    async def claim_expired_backup(
        self, worker_id: str, now: datetime, lease_seconds: float
    ) -> Job | None:
        jobs = tables.jobs
        picked = (
            sa.select(jobs.c.id)
            .where(
                jobs.c.kind == JobKind.BACKUP.value,
                jobs.c.status == JobStatus.RUNNING.value,
                jobs.c.leased_until <= now,
            )
            .order_by(jobs.c.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .cte("picked")
        )
        statement = (
            sa.update(jobs)
            .where(jobs.c.id == picked.c.id)
            .values(
                attempts=jobs.c.attempts + 1,
                worker_id=worker_id,
                leased_until=now + timedelta(seconds=lease_seconds),
            )
            .returning(jobs)
        )
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        return None if row is None else _job(row)

    async def update_options(self, job: Job, options: Mapping[str, JsonValue]) -> bool:
        updated = await self._connection.execute(
            sa.update(tables.jobs)
            .where(*_attempt_of(job), tables.jobs.c.status == JobStatus.RUNNING.value)
            .values(options=dict(options))
            .returning(tables.jobs.c.id)
        )
        return updated.first() is not None

    async def reschedule(
        self,
        job: Job,
        run_after: datetime,
        error_code: ErrorCode | None,
        attempt: AttemptCount = AttemptCount.COUNTED,
    ) -> bool:
        jobs = tables.jobs
        other = jobs.alias("other")
        if job.kind is JobKind.RECONCILE_KNOWLEDGE_BASE:
            # 맞추기 작업은 문서가 아니라 옵션의 지식베이스 UUID로 같은 대기 작업을 찾는다. 빈
            # 값끼리도 같은 것이다.
            same_target = other.c.options[
                RECONCILE_KNOWLEDGE_BASE_OPTION
            ].astext.is_not_distinct_from(jobs.c.options[RECONCILE_KNOWLEDGE_BASE_OPTION].astext)
            same_kind = other.c.kind == JobKind.RECONCILE_KNOWLEDGE_BASE.value
        elif job.kind in EVALUATION_JOB_KINDS:
            # 평가와 판정의 작업은 옵션의 실행 UUID로 같은 대기 작업을 찾는다. 평가와 판정은 서로
            # 다른 작업이다.
            same_target = (
                other.c.options[EVALUATION_RUN_OPTION].astext
                == jobs.c.options[EVALUATION_RUN_OPTION].astext
            )
            same_kind = other.c.kind == job.kind.value
        else:
            same_target = other.c.document_id == jobs.c.document_id
            same_kind = sa.true()
        no_other_queued = ~sa.exists().where(
            same_target,
            same_kind,
            other.c.status == JobStatus.QUEUED.value,
            other.c.id != jobs.c.id,
        )
        values: dict[str, object] = {
            "status": JobStatus.QUEUED.value,
            "run_after": run_after,
            "leased_until": None,
            "worker_id": None,
            "raised_generation": None,
        }
        if error_code is not None:
            values["last_error_code"] = error_code.value
        if attempt is AttemptCount.RETURNED:
            values["attempts"] = jobs.c.attempts - 1
        statement = (
            sa.update(jobs)
            .where(*_attempt_of(job), no_other_queued)
            .values(values)
            .returning(jobs.c.id)
        )
        # 대기 작업을 넣는 쪽이 아직 커밋하지 않았으면 위 조건은 그 작업을 보지 못하고, 쓰기가 유일
        # 색인에서 그 쪽의 커밋을 기다렸다가 위반으로 끝난다. 색인 작업은 맞추기 작업의 색인 작업
        # 넣기(다시 예약이 잡는 문서 행·지식베이스 행 잠금에 막히지 않는다)와, 맞추기 작업은 맞추기
        # 작업을 넣는 쪽(소속을 바꾸는 요청, 정리 작업 등)과 이렇게 겹친다. 그 위반은 다른 대기
        # 작업이 있는 것과 같은 결과라 저장점으로 되돌려 `False`로 알린다. 이 작업 단위는 이어서 이
        # 작업을 실패로 끝낼 수 있다.
        try:
            async with self._connection.begin_nested():
                rescheduled = await self._connection.execute(statement)
        except IntegrityError as error:
            original = error.orig
            if (
                isinstance(original, psycopg.errors.UniqueViolation)
                and original.diag.constraint_name in _QUEUED_UNIQUE_INDEXES
            ):
                return False
            raise
        return rescheduled.first() is not None

    async def has_other_job_from_start(self, document_id: UUID, excluding_job_id: UUID) -> bool:
        jobs = tables.jobs
        found = await self._connection.execute(
            sa.select(jobs.c.id)
            .where(
                jobs.c.document_id == document_id,
                jobs.c.id != excluding_job_id,
                sa.or_(
                    jobs.c.status == JobStatus.QUEUED.value,
                    sa.and_(
                        jobs.c.status == JobStatus.RUNNING.value,
                        jobs.c.raised_generation.is_(None),
                    ),
                ),
            )
            .limit(1)
        )
        return found.first() is not None

    async def has_job_finished_after(self, document_id: UUID, moment: datetime) -> bool:
        jobs = tables.jobs
        found = await self._connection.execute(
            sa.select(jobs.c.id)
            .where(
                jobs.c.document_id == document_id,
                jobs.c.status.in_([JobStatus.SUCCEEDED.value, JobStatus.FAILED.value]),
                jobs.c.finished_at > moment,
            )
            .limit(1)
        )
        return found.first() is not None

    async def list_unrecorded_backup_failures(self, schedule_ids: Sequence[UUID]) -> list[Job]:
        if not schedule_ids:
            return []
        jobs = tables.jobs
        rows = await self._connection.execute(
            sa.select(jobs)
            .where(
                jobs.c.kind == JobKind.BACKUP.value,
                jobs.c.status == JobStatus.FAILED.value,
                jobs.c.options.contains({"record_unwritten": True}),
                jobs.c.options["schedule_id"].astext.in_([str(item) for item in schedule_ids]),
            )
            .order_by(jobs.c.id)
        )
        return [_job(row) for row in rows.mappings()]

    async def find_active_backup(self) -> Job | None:
        jobs = tables.jobs
        row = (
            (
                await self._connection.execute(
                    sa.select(jobs)
                    .where(
                        jobs.c.kind == JobKind.BACKUP.value,
                        jobs.c.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
                    )
                    .order_by(jobs.c.id)
                    .limit(1)
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _job(row)

    async def start_backup_job(
        self,
        options: Mapping[str, JsonValue],
        worker_id: str,
        request_id: UUID,
        now: datetime,
        lease_seconds: float,
    ) -> Job | None:
        statement = (
            insert(tables.jobs)
            .values(
                id=new_id(),
                kind=JobKind.BACKUP.value,
                options=dict(options),
                status=JobStatus.RUNNING.value,
                attempts=1,
                run_after=now,
                leased_until=now + timedelta(seconds=lease_seconds),
                worker_id=worker_id,
                request_id=request_id,
                created_at=now,
                started_at=now,
            )
            .on_conflict_do_nothing(
                index_elements=[tables.jobs.c.source_id, tables.jobs.c.kind],
                index_where=_SOURCE_JOB_ACTIVE,
            )
            .returning(tables.jobs)
        )
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        return None if row is None else _job(row)

    async def enqueue_backup(
        self, options: Mapping[str, JsonValue], request_id: UUID, now: datetime
    ) -> Job | None:
        statement = (
            insert(tables.jobs)
            .values(
                id=new_id(),
                kind=JobKind.BACKUP.value,
                options=dict(options),
                status=JobStatus.QUEUED.value,
                run_after=now,
                request_id=request_id,
                created_at=now,
            )
            .on_conflict_do_nothing(
                index_elements=[tables.jobs.c.source_id, tables.jobs.c.kind],
                index_where=_SOURCE_JOB_ACTIVE,
            )
            .returning(tables.jobs)
        )
        row = (await self._connection.execute(statement)).mappings().one_or_none()
        if row is None:
            return None
        await self._connection.execute(sa.select(sa.func.pg_notify(NOTIFY_CHANNEL, "")))
        return _job(row)

    async def claim_queued_backup(
        self,
        job: Job,
        options: Mapping[str, JsonValue],
        worker_id: str,
        now: datetime,
        lease_seconds: float,
    ) -> Job | None:
        jobs = tables.jobs
        row = (
            (
                await self._connection.execute(
                    sa.update(jobs)
                    .where(
                        jobs.c.id == job.id,
                        jobs.c.kind == JobKind.BACKUP.value,
                        jobs.c.status == JobStatus.QUEUED.value,
                    )
                    .values(
                        status=JobStatus.RUNNING.value,
                        attempts=jobs.c.attempts + 1,
                        worker_id=worker_id,
                        leased_until=now + timedelta(seconds=lease_seconds),
                        started_at=sa.func.coalesce(jobs.c.started_at, now),
                        options=dict(options),
                    )
                    .returning(jobs)
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _job(row)

    async def extend_lease(self, job: Job, leased_until: datetime) -> None:
        jobs = tables.jobs
        extended = await self._connection.execute(
            sa.update(jobs)
            .where(
                *_attempt_of(job),
                # 닫은 백업 작업 행을 되살리지 않는다. 다른 종류에는 조건을 걸지 않는다. 평가 작업은
                # 유스케이스가 행을 닫은 뒤에도 연장이 돌 수 있지만, 닫힌 행의 기한은 꺼내기가 보지
                # 않는다.
                sa.or_(
                    jobs.c.kind != JobKind.BACKUP.value,
                    jobs.c.status == JobStatus.RUNNING.value,
                ),
            )
            .values(leased_until=leased_until)
            .returning(jobs.c.id)
        )
        if extended.first() is None:
            raise AttemptLostError
