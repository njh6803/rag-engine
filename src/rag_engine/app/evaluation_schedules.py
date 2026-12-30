"""평가 일정을 만들고 고치고 지우는 유스케이스와 일정 미리 보기(eval-screen 티켓 18, 명세 "일정과
알림", "일이 겹칠 때").

다음 실행 시각은 설치의 일정 시간대로 셈해 UTC로 저장한다(`ScheduleCalculator`). 켜진 일정만 다음
실행 시각을 갖고, 끄면 비운다. 다시 켜거나 켜진 일정의 때를 고치면 그때보다 뒤의 첫 때로 잡는다.
끄거나 지워도 이미 대기 중이거나 도는 회차는 그대로 돌고, 지워도 그 일정으로 돈 실행과 기준 실행은
남는다. 질의가 없는 세트, 색인되지 않은 지식베이스, 리랭커 서버가 없는 설치도 저장하고, 걸리는 것은
회차가 알린다.

판정을 켠 일정을 만들거나 꺼져 있던 판정을 켜는 저장은 지식베이스의 허용과 판정기를 보고 거절한다
(`llm_export_not_allowed`, `judge_not_configured`). 이미 켜 둔 일정의 때나 폭을 고치는 요청은 보지
않는다. 그 뒤에 허용이 꺼졌으면 회차가 판정만 건너뛴다.

만들 때는 지식베이스 행과 세트 행을 함께 읽는 잠금으로 잡아 삭제와 차례를 세운다. 지울 때는 일정
행, 그 일정의 실행 행(ID 순)의 차례로 잠근다.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from enum import Enum, auto
from uuid import UUID

from rag_engine.app.evaluation_judgments import judge_problem
from rag_engine.app.evaluation_runs import KNOWLEDGE_BASE_NOT_FOUND, SET_NOT_FOUND, Rerank
from rag_engine.domain.entities import KnowledgeBase
from rag_engine.domain.errors import (
    ErrorCode,
    EvaluationScheduleExistsError,
    InvalidInput,
    InvalidScheduleError,
    RequestError,
)
from rag_engine.domain.evaluation_schedules import PREVIEW_RUNS, EvaluationSchedule
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import LockMode, ScheduleCalculator, Transaction, UnitOfWork


class Switch(Enum):
    """일정의 켜고 끄는 값과 잴 곳을 고치는 요청의 값."""

    ON = auto()
    OFF = auto()

    @staticmethod
    def of(chosen: object) -> "Switch | None":
        """요청 본문의 칸을 옮긴다. 보내지 않았으면(`None`) 그대로 `None`이다."""
        if chosen is None:
            return None
        return Switch.ON if chosen else Switch.OFF


class EvaluationSchedules:
    def __init__(
        self,
        unit_of_work: UnitOfWork,
        calculator: ScheduleCalculator,
        *,
        judge_configured: bool = False,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._calculator = calculator
        self._judge_configured = judge_configured

    async def create(
        self,
        eval_set_id: UUID,
        knowledge_base_id: UUID,
        *,
        schedule: str,
        rerank: Rerank,
        drop_threshold: Decimal,
        now: datetime,
        judge: Switch = Switch.OFF,
    ) -> EvaluationSchedule:
        """켜진 일정을 만든다. `rerank`가 `SETTING`이면 지식베이스의 리랭커 사용 설정을 따른다.
        일정이 틀리면 422(종류 `invalid_schedule`), 세트나 지식베이스가 없으면 404, 그 짝에 일정이
        이미 있으면 409 `evaluation_schedule_exists`, 판정을 켜는데 지식베이스가 허용하지 않거나
        판정기가 없으면 409 `llm_export_not_allowed`, `judge_not_configured`다."""
        self._check(schedule)
        next_run_at = self._calculator.next_run(schedule, now)

        def draft(knowledge_base: KnowledgeBase) -> EvaluationSchedule:
            if judge is Switch.ON:
                self._check_judge(knowledge_base)
            return EvaluationSchedule(
                id=new_id(),
                eval_set_id=eval_set_id,
                knowledge_base_id=knowledge_base.id,
                rerank=rerank.measures(knowledge_base),
                schedule=schedule,
                enabled=True,
                next_run_at=next_run_at,
                last_enabled_at=now,
                drop_threshold=drop_threshold,
                created_at=now,
                updated_at=now,
                judge=judge is Switch.ON,
            )

        try:
            return await self._add(eval_set_id, knowledge_base_id, draft)
        except EvaluationScheduleExistsError:
            raise RequestError(
                ErrorCode.EVALUATION_SCHEDULE_EXISTS, "그 짝에 평가 일정이 이미 있다"
            ) from None

    async def _add(
        self,
        eval_set_id: UUID,
        knowledge_base_id: UUID,
        draft: Callable[[KnowledgeBase], EvaluationSchedule],
    ) -> EvaluationSchedule:
        """지식베이스와 세트를 잠그고 있는지 본 뒤, 잠근 지식베이스로 지은 일정을 넣는다."""
        async with self._unit_of_work.begin() as transaction:
            locked = await transaction.catalog.lock_knowledge_bases(
                [knowledge_base_id], LockMode.SHARE
            )
            if not locked:
                raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, KNOWLEDGE_BASE_NOT_FOUND)
            if await transaction.evaluation_sets.lock_shared(eval_set_id) is None:
                raise RequestError(ErrorCode.EVALUATION_SET_NOT_FOUND, SET_NOT_FOUND)
            created = draft(locked[0])
            await transaction.evaluation_schedules.add(created)
        return created

    async def update(
        self,
        schedule_id: UUID,
        *,
        schedule: str | None = None,
        rerank: Switch | None = None,
        drop_threshold: Decimal | None = None,
        enabled: Switch | None = None,
        judge: Switch | None = None,
        now: datetime,
    ) -> EvaluationSchedule:
        """보낸 것만 고친다. 꺼져 있던 일정을 켜면 켠 때보다 뒤의 첫 때를 다음 실행 시각으로 잡고 켠
        때를 적는다. 켜진 일정의 때를 다른 것으로 고치면 고친 때부터 다시 센다. 같은 때를 다시
        보내면 다음 실행 시각은 그대로다."""
        if schedule is not None:
            self._check(schedule)
        async with self._unit_of_work.begin() as transaction:
            current = await _locked(transaction, schedule_id)
            turned_on = enabled is Switch.ON and not current.enabled
            if judge is Switch.ON and not current.judge:
                knowledge_base = await transaction.catalog.get_knowledge_base_by_id(
                    current.knowledge_base_id
                )
                if knowledge_base is None:
                    raise RuntimeError("평가 일정이 가리키는 지식베이스가 없다")
                self._check_judge(knowledge_base)
            changed = replace(
                current,
                schedule=current.schedule if schedule is None else schedule,
                rerank=current.rerank if rerank is None else rerank is Switch.ON,
                drop_threshold=current.drop_threshold if drop_threshold is None else drop_threshold,
                judge=current.judge if judge is None else judge is Switch.ON,
                enabled=current.enabled if enabled is None else enabled is Switch.ON,
                last_enabled_at=now if turned_on else current.last_enabled_at,
                updated_at=now,
            )
            if not changed.enabled:
                changed = replace(changed, next_run_at=None)
            elif turned_on or changed.schedule != current.schedule:
                changed = replace(
                    changed, next_run_at=self._calculator.next_run(changed.schedule, now)
                )
            await transaction.evaluation_schedules.update(changed)
        return changed

    async def delete(self, schedule_id: UUID) -> None:
        """일정을 지운다. 그 일정으로 돈 실행은 남고 일정 칸만 비워진다."""
        async with self._unit_of_work.begin() as transaction:
            await _locked(transaction, schedule_id)
            await transaction.evaluation_runs.lock_by_schedule(schedule_id)
            await transaction.evaluation_schedules.delete(schedule_id)

    def preview(self, expression: str, now: datetime) -> list[datetime]:
        """일정이 `now`보다 뒤에 도는 때 셋(UTC). 아무것도 저장하지 않는다. 일정이 틀리면 422(종류
        `invalid_schedule`)이다."""
        self._check(expression)
        runs: list[datetime] = []
        moment = now
        for _ in range(PREVIEW_RUNS):
            moment = self._calculator.next_run(expression, moment)
            runs.append(moment)
        return runs

    def _check_judge(self, knowledge_base: KnowledgeBase) -> None:
        problem = judge_problem(knowledge_base, judge_configured=self._judge_configured)
        if problem is not None:
            raise problem

    def _check(self, expression: str) -> None:
        failure: InvalidInput | None = None
        try:
            self._calculator.validate(expression)
        except InvalidScheduleError as error:
            failure = InvalidInput(("schedule",), "invalid_schedule", str(error))
        if failure is not None:
            raise failure


async def _locked(transaction: Transaction, schedule_id: UUID) -> EvaluationSchedule:
    found = await transaction.evaluation_schedules.lock(schedule_id)
    if found is None:
        raise RequestError(ErrorCode.EVALUATION_SCHEDULE_NOT_FOUND, "평가 일정을 찾을 수 없다")
    return found
