"""일정으로 돈 평가의 "확인 필요" 목록(eval-screen 티켓 19, 명세 "일정과 알림"의 "떨어짐과 실패의
표시"). 메뉴의 세모, 첫 화면의 상자, 평가 화면의 목록이 같은 항목을 읽게 할 자리다.

표시는 저장하지 않고 읽을 때마다 가린다. 그래서 다음 회차의 결과와, 일정을 끄거나 삭제한 것이
다음에 읽을 때 바로 드러난다. 회차의 실행을 직접 삭제하면 남은 회차로 다시 판정한다. 새 기준, 기준
실행의 삭제, 폭은 떨어짐에만 걸리고 실패는 그대로다. 다만 지운 기준 실행이 그 일정의 회차였으면
회차를 삭제한 것이기도 해 실패도 다시 판정한다.
켜진 일정만 본다. 일정이 넣은 실행 가운데 마지막으로 켠 뒤에 끝난 것만 보고, 손으로 시작한 실행은
표시를 세우지도 지우지도 않는다.

- 떨어짐: 그 일정으로 끝까지 돈 가장 최근 실행을 짝의 기준 실행과 견준다. 기준을 정한 뒤에 끝난
  실행만 본다. 두 실행에 함께 든 질의만으로, 둘 다 잰 가장 뒤 단계(최소 점수로 거른 참고 단계는
  빼고)의 적중률@5와 MRR을 다시 낸다. 둘 가운데 하나라도 기준에서 폭을 넘게 내려갔으면 선다.
- 실패: 그 일정의 끝까지 돈 실행과 실패한 실행 가운데 가장 최근 것이 실패면 선다. 시작하지 않음과
  취소는 값을 내지 못한 회차라 두 표시를 세우지도 지우지도 않는다.

평가 세트의 "확인 필요"(맞지 않는 기대 근거)는 여기에 들지 않는다.

근거가 되는 실행을 고르는 조회(`list_latest_scheduled`)는 날수 정리가 남기는 실행의 조건과 같은
것이라, 정리가 돈 뒤에도 표시가 그대로다.
"""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from rag_engine.app.eval_metrics import metric_drop
from rag_engine.app.evaluation_comparison import (
    compared_metrics,
    last_stage,
    match_queries,
    measured_stages,
    pair_of,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_runs import EvaluationRun, RunPair, RunStatus, ScoredQuery
from rag_engine.domain.ports import Transaction, UnitOfWork


@dataclass(frozen=True, slots=True)
class MetricValues:
    """지표 하나의 기준 실행의 값과 이번 실행의 값. 함께 든 질의만으로 낸 것이다."""

    baseline: float
    current: float


@dataclass(frozen=True, slots=True)
class Drop:
    """떨어짐. `stage`는 견준 단계이고 `threshold`는 그 일정의 폭이다."""

    baseline_run_id: UUID
    stage: str
    hit_at_5: MetricValues
    mrr: MetricValues
    threshold: Decimal


@dataclass(frozen=True, slots=True)
class Failure:
    """실패. 몇 건에서 멈췄는지는 항목의 실행이 든다."""

    code: ErrorCode


@dataclass(frozen=True, slots=True)
class AttentionItem:
    """ "확인 필요" 한 줄. `pair`의 이름은 지금의 것이고 `run`은 표시의 근거가 된 회차다."""

    pair: RunPair
    run: EvaluationRun
    finding: Drop | Failure

    @property
    def finished_at(self) -> datetime:
        """근거가 된 회차가 끝난 때."""
        return _finished_at(self.run)


@dataclass(frozen=True, slots=True)
class _Target:
    """떨어졌는지 견줄 회차와 그 짝의 기준 실행, 일정의 폭."""

    run: EvaluationRun
    baseline: EvaluationRun
    threshold: Decimal


async def list_evaluation_attention(unit_of_work: UnitOfWork) -> list[AttentionItem]:
    """최근에 끝난 실행의 것부터 낸다. 한 짝에 떨어짐과 실패가 함께 설 수 있다."""
    async with unit_of_work.begin() as transaction:
        runs = transaction.evaluation_runs
        completed = await runs.list_latest_scheduled((RunStatus.COMPLETED,))
        closed = await runs.list_latest_scheduled((RunStatus.COMPLETED, RunStatus.FAILED))
        failed = [run for run in closed if run.status is RunStatus.FAILED]
        if not completed and not failed:
            return []
        pairs = {
            (pair.eval_set_id, pair.knowledge_base_id): pair for pair in await runs.list_pairs()
        }
        targets = await _targets(transaction, completed)
        scored = await runs.list_scored_queries(
            {run.id for target in targets for run in (target.run, target.baseline)}
        )
    # 질의 수만 건을 다시 계산하는 일은 스레드에서 한다. 그래도 읽는 동안 다른 요청(MCP 검색 등)이
    # 잠깐 기다린다(프로브 `.scratch/eval-screen/probes/attention-read/`).
    drops = await asyncio.to_thread(_drops, targets, scored)
    found: list[tuple[EvaluationRun, Drop | Failure]] = [
        *drops,
        *((run, _failure(run)) for run in failed),
    ]
    found.sort(key=lambda item: (_finished_at(item[0]), item[0].id), reverse=True)
    # 읽는 사이에 삭제된 짝은 뺀다.
    return [
        AttentionItem(pairs[pair_of(run)], run, finding)
        for run, finding in found
        if pair_of(run) in pairs
    ]


async def _targets(transaction: Transaction, completed: Sequence[EvaluationRun]) -> list[_Target]:
    """일정마다의 끝까지 돈 가장 최근 회차 가운데, 기준을 정한 뒤에 끝난 것과 그 기준."""
    keys = {pair_of(run) for run in completed}
    thresholds = {
        (schedule.eval_set_id, schedule.knowledge_base_id): schedule.drop_threshold
        for schedule in await transaction.evaluation_schedules.list_for_pairs(keys)
    }
    baselines = {
        pair_of(baseline): baseline
        for baseline in await transaction.evaluation_runs.list_baselines(keys)
    }
    return [
        _Target(run, baseline, thresholds[pair_of(run)])
        for run in completed
        if pair_of(run) in thresholds
        and (baseline := baselines.get(pair_of(run))) is not None
        and baseline.baseline_set_at is not None
        and _finished_at(run) > baseline.baseline_set_at
    ]


def _drops(
    targets: Sequence[_Target], scored: Mapping[UUID, Sequence[ScoredQuery]]
) -> list[tuple[EvaluationRun, Drop]]:
    found: list[tuple[EvaluationRun, Drop]] = []
    for target in targets:
        # 읽는 사이에 지워진 실행은 사본이 없다. 견주지 않는다.
        former = scored.get(target.baseline.id, [])
        current = scored.get(target.run.id, [])
        drop = _drop(target, former, current)
        if drop is not None:
            found.append((target.run, drop))
    return found


def _drop(
    target: _Target, former: Sequence[ScoredQuery], current: Sequence[ScoredQuery]
) -> Drop | None:
    """폭을 넘게 내려갔으면 그 값. 함께 든 질의가 없으면 판정하지 않는다."""
    baseline_stages = measured_stages(target.baseline)
    stage = last_stage([name for name in measured_stages(target.run) if name in baseline_stages])
    compared = compared_metrics(match_queries(former, current).pairs, stage)
    if compared is None:
        return None
    hit_at_5 = MetricValues(compared.left.hit_at_5, compared.right.hit_at_5)
    mrr = MetricValues(compared.left.mrr, compared.right.mrr)
    if all(
        metric_drop(values.baseline, values.current) <= target.threshold
        for values in (hit_at_5, mrr)
    ):
        return None
    return Drop(target.baseline.id, stage, hit_at_5, mrr, target.threshold)


def _failure(run: EvaluationRun) -> Failure:
    if run.failure_code is None:
        raise RuntimeError("실패한 실행에 코드가 없다")
    return Failure(run.failure_code)


def _finished_at(run: EvaluationRun) -> datetime:
    if run.finished_at is None:
        raise RuntimeError("끝난 실행에 끝난 때가 없다")
    return run.finished_at
