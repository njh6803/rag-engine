"""반영 반복의 한 차례(qdrant-search 명세 "밀린 표시를 훑는 반영 반복"). 사본을 채울 버전을 먼저
준비하고, 밀린 표시를 반영한다. 언제 다음 차례를 도는지는 작업자가 정한다
(`worker/copy_loop.py`)."""

from collections.abc import Callable
from enum import StrEnum

from rag_engine.app.copy_report import CopyDeps, CopyReport, finished_fill, guarded
from rag_engine.app.fill_copies import find_lost_copies, prepare_copy
from rag_engine.app.reflect_marks import reflect_marks
from rag_engine.app.version_switch import check_version_switch, lock_for_switch
from rag_engine.domain.search_copy import CopyTarget


class Comparison(StrEnum):
    """이번 차례에 컬렉션의 목록을 견주고 빠뜨린 검사를 다시 할지다. 1분마다 한다."""

    DUE = "due"
    NOT_DUE = "not_due"


async def run_copy_cycle(
    deps: CopyDeps, *, comparison: Comparison, stopping: Callable[[], bool]
) -> CopyReport:
    """예기치 않은 예외는 올리지 않고 보고에 담는다. 그 앞에 마친 일의 보고가 남는다."""
    report = CopyReport()
    if comparison is Comparison.DUE:
        report += await guarded(find_lost_copies(deps))
        # 검색 저장소에 묻지 않으므로 닿지 못해 쉬어야 하는 때에도 한다.
        report += await guarded(_recheck(deps, stopping=stopping))
    report += await guarded(_prepare_copies(deps, report, stopping=stopping))
    if stopping() or report.resting:
        return report
    return report + await guarded(reflect_marks(deps, stopping=stopping))


async def _recheck(deps: CopyDeps, *, stopping: Callable[[], bool]) -> CopyReport:
    """살아 있는 버전마다 채우는 중인 사본이 다 찼는지와, 만드는 중인 버전을 바꿀지를 다시 본다. 그
    검사를 빠뜨린 길이 하나라도 있으면 재색인이나 채우기가 끝나지 않은 채 남기 때문에 두는
    안전장치다."""
    async with deps.unit_of_work.begin() as transaction:
        targets = await transaction.index.list_copy_targets()
    report = CopyReport()
    for target in targets:
        if stopping():
            break
        report += await guarded(_recheck_version(deps, target))
    return report


async def _recheck_version(deps: CopyDeps, target: CopyTarget) -> CopyReport:
    version_id = target.index_version_id
    now = deps.now()
    since = None
    async with deps.unit_of_work.begin() as transaction:
        building = await lock_for_switch(transaction, version_id)
        if target.collection_created_at is not None and target.filled_at is None:
            since = await transaction.index.try_mark_copy_filled(version_id, now)
        if building is not None:
            await check_version_switch(transaction, building)
    return CopyReport(finished=finished_fill(version_id, since, now))


async def _prepare_copies(
    deps: CopyDeps, before: CopyReport, *, stopping: Callable[[], bool]
) -> CopyReport:
    """살아 있는 버전마다 사본을 준비한다. `before`는 이 차례에 앞서 마친 일이다."""
    async with deps.unit_of_work.begin() as transaction:
        targets = await transaction.index.list_copy_targets()
    report = CopyReport()
    for target in targets:
        if stopping() or (before + report).resting:
            break
        report += await guarded(prepare_copy(deps, target))
    return report
