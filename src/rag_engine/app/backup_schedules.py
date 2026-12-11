"""백업 예약을 만들고 고치고 켜고 끄고 지우는 유스케이스와 일정 미리 보기(backup-upgrade 명세 "백업
예약", "관리 API").

다음 실행 시각은 설치 전체에 하나인 시간대로 셈해 UTC로 저장한다(`ScheduleCalculator`). 켜진 예약만
다음 실행 시각을 갖고, 끄면 비운다. 다시 켜거나 켜진 예약의 일정을 고치거나 켜진 채 만들 때는
그때(`now`) 보다 뒤의 첫 때로 잡는다. 꺼져 있던 동안 지난 때는 건너뛴다. 예약을 지워도 그 예약이
만든 백업과 실패 기록은 백업 폴더에 남는다.

일정이 틀리면 422 `validation_error`(종류는 `invalid_schedule`)이고 글은 이 저장소가 쓴 것이다.
"""

from dataclasses import replace
from datetime import datetime

from rag_engine.domain.backup_schedules import (
    PREVIEW_COUNT,
    BackupSchedule,
    is_reserved_name,
)
from rag_engine.domain.errors import (
    BackupScheduleNameTakenError,
    ErrorCode,
    InvalidInput,
    InvalidScheduleError,
    RequestError,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import ScheduleCalculator, Transaction, UnitOfWork

_RESERVED_NAME_MESSAGE = "now와 command는 예약의 이름으로 쓸 수 없다"


def _not_found() -> RequestError:
    return RequestError(ErrorCode.BACKUP_SCHEDULE_NOT_FOUND, "그 이름의 백업 예약이 없다")


class BackupSchedules:
    def __init__(self, unit_of_work: UnitOfWork, calculator: ScheduleCalculator) -> None:
        self._unit_of_work = unit_of_work
        self._calculator = calculator

    async def create(
        self, *, name: str, schedule: str, retention: int, enabled: bool, now: datetime
    ) -> BackupSchedule:
        """예약을 만든다. 이름이 `now`나 `command`이면 422, 일정이 틀리면 422(종류
        `invalid_schedule`), 같은 이름이 있으면 409 `backup_schedule_name_taken`이다. 켜진 채 만들면
        만든 때보다 뒤의 첫 때를 다음 실행 시각으로 갖고, 꺼진 채 만들면 비어 있다."""
        if is_reserved_name(name):
            raise InvalidInput(("name",), "reserved_name", _RESERVED_NAME_MESSAGE)
        self._check(schedule)
        created = BackupSchedule(
            id=new_id(),
            name=name,
            schedule=schedule,
            retention=retention,
            enabled=enabled,
            next_run_at=self._calculator.next_run(schedule, now) if enabled else None,
            created_at=now,
            updated_at=now,
        )
        try:
            async with self._unit_of_work.begin() as transaction:
                await transaction.backup_schedules.add(created)
        except BackupScheduleNameTakenError:
            raise RequestError(
                ErrorCode.BACKUP_SCHEDULE_NAME_TAKEN, "같은 이름의 백업 예약이 이미 있다"
            ) from None
        return created

    async def update(
        self, name: str, *, schedule: str | None, retention: int | None, now: datetime
    ) -> BackupSchedule:
        """일정과 보관 개수 가운데 보낸 것만 고친다. 켜진 예약의 일정을 고치면 고친 때보다 뒤의 첫
        때로 다음 실행 시각을 다시 잡는다. 꺼진 예약은 비어 있는 채다."""
        if schedule is not None:
            self._check(schedule)
        async with self._unit_of_work.begin() as transaction:
            current = await _locked(transaction, name)
            changed = replace(
                current,
                schedule=current.schedule if schedule is None else schedule,
                retention=current.retention if retention is None else retention,
                updated_at=now,
            )
            if schedule is not None and current.enabled:
                changed = replace(changed, next_run_at=self._calculator.next_run(schedule, now))
            await transaction.backup_schedules.update(changed)
        return changed

    async def enable(self, name: str, *, now: datetime) -> BackupSchedule:
        """예약을 켠다. 꺼져 있던 예약은 켠 때보다 뒤의 첫 때를 다음 실행 시각으로 잡는다(그동안
        지난 때는 건너뛴다). 이미 켜져 있으면 아무것도 바꾸지 않는다."""
        async with self._unit_of_work.begin() as transaction:
            current = await _locked(transaction, name)
            if current.enabled:
                return current
            changed = replace(
                current,
                enabled=True,
                next_run_at=self._calculator.next_run(current.schedule, now),
                updated_at=now,
            )
            await transaction.backup_schedules.update(changed)
        return changed

    async def disable(self, name: str, *, now: datetime) -> BackupSchedule:
        """예약을 끄고 다음 실행 시각을 비운다. 이미 꺼져 있으면 아무것도 바꾸지 않는다."""
        async with self._unit_of_work.begin() as transaction:
            current = await _locked(transaction, name)
            if not current.enabled:
                return current
            changed = replace(current, enabled=False, next_run_at=None, updated_at=now)
            await transaction.backup_schedules.update(changed)
        return changed

    async def delete(self, name: str) -> None:
        """예약을 지운다. 그 예약이 만든 백업과 실패 기록은 건드리지 않는다."""
        async with self._unit_of_work.begin() as transaction:
            current = await _locked(transaction, name)
            await transaction.backup_schedules.delete(current.id)

    def preview(self, expression: str, now: datetime) -> list[datetime]:
        """일정이 `now`보다 뒤에 도는 때 셋(UTC). 아무것도 저장하지 않는다. 일정이 틀리면 422(종류
        `invalid_schedule`)이다."""
        self._check(expression)
        runs: list[datetime] = []
        moment = now
        for _ in range(PREVIEW_COUNT):
            moment = self._calculator.next_run(expression, moment)
            runs.append(moment)
        return runs

    def _check(self, expression: str) -> None:
        failure: InvalidInput | None = None
        try:
            self._calculator.validate(expression)
        except InvalidScheduleError as error:
            failure = InvalidInput(("schedule",), "invalid_schedule", str(error))
        if failure is not None:
            raise failure


async def _locked(transaction: Transaction, name: str) -> BackupSchedule:
    found = await transaction.backup_schedules.lock_by_name(name)
    if found is None:
        raise _not_found()
    return found
