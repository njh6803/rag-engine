"""평가 도구가 검색 사본을 새로 채우고, 다 채웠는지 판정한다(qdrant-search 명세 "평가").

`index`는 끝에 `refill_copies`로 사본을 버리고 조각 표에서 새로 채운다. 채우는 일은 작업자의 반영
반복과 같은 유스케이스(`fill_copies`, `copy_cycle`)다. 새 컬렉션에 채우므로 지운 조각이 낱말의
무게에 남지 않고, 같은 자료에서는 같은 사본이 나온다. 평가(`run`, `inspect`, `judge`)는 시작하기
전에 `check_copy_ready`를 지나, 일부만 든 사본으로는 재지 않는다.
"""

from typing import Final
from uuid import UUID

from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyDeps, CopyReport
from rag_engine.app.eval_run import EvalRunError
from rag_engine.app.fill_copies import start_fill
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import SearchCopy, UnitOfWork
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION

# 검색 저장소가 요청을 마치지 못한 까닭의 문장. 여기 없는 까닭은 거절이라고만 말한다.
_UNUSABLE: Final = {
    CopyFailureReason.UNREACHABLE: "Qdrant에 닿지 못했다",
    CopyFailureReason.BAD_KEY: "Qdrant의 비밀 키가 다르다",
}
_REFUSED: Final = "Qdrant가 요청을 거절했다"
# 남은 표시에 적힌 까닭의 이름. 까닭이 적혀 있지 않은 표시는 아직 반영하지 않은 것이다.
_LEFT_REASONS: Final[dict[CopyFailureReason | None, str]] = {
    None: "아직 반영하지 않음",
    CopyFailureReason.UNREACHABLE: "Qdrant에 닿지 못함",
    CopyFailureReason.BAD_KEY: "Qdrant의 비밀 키가 다름",
    CopyFailureReason.NO_SPACE: "Qdrant의 디스크에 자리가 없음",
    CopyFailureReason.MISSING: "Qdrant에 컬렉션이 없음",
    CopyFailureReason.INVALID: "Qdrant가 조각의 값을 거절함",
    CopyFailureReason.REJECTED: "Qdrant가 요청을 거절함",
}
_AGAIN: Final = "index를 다시 친다"
# 값이 잘못됐다는 거절은 같은 값을 다시 넣어도 같은 답이 올 수 있다. 그 밖의 거절에는 서버의
# 일시 오류도 들어 있어 이 말을 덧붙이지 않는다.
_MAY_STAY: Final = "Qdrant가 거절한 문서는 다시 쳐도 그대로일 수 있다"


async def refill_copies(deps: CopyDeps) -> CopyReport:
    """살아 있는 버전마다 옛 사본을 버리고 새 채우기를 시작한 뒤, 더 나아가지 않거나 쉬어야 할
    때까지 반영 반복을 돈다. 다 채웠는지는 `check_copy_ready`가 따로 판정한다. 예기치 않은 예외가
    보고에 있거나 컬렉션을 만들지 못했으면 `EvalRunError`다. 컬렉션을 만들지 못한 까닭은 남은
    표시에 적히지 않을 수 있어 여기서 말한다."""
    async with deps.unit_of_work.begin() as transaction:
        targets = await transaction.index.list_copy_targets()
    report = CopyReport()
    for target in targets:
        report += await start_fill(deps, target.index_version_id, replaces=target.copy_id)
    while True:
        cycle = await run_copy_cycle(deps, comparison=Comparison.NOT_DUE, stopping=lambda: False)
        report += cycle
        if cycle.errors or cycle.resting or not cycle.progressed:
            break
    if report.errors:
        raise EvalRunError(f"채우는 중에 오류가 났다({type(report.errors[0]).__name__})")
    for failure in report.failures:
        # 문서의 반영이 아닌 실패는 컬렉션을 만들지 못한 것이다.
        if failure.document_id is None:
            raise EvalRunError(f"컬렉션을 만들지 못했다: {_UNUSABLE.get(failure.reason, _REFUSED)}")
    return report


async def list_reachable_collections(search_copy: SearchCopy) -> frozenset[UUID]:
    """검색 저장소에 있는 컬렉션을 낸다. 저장소를 쓰지 못하면 까닭을 담은 `EvalRunError`다."""
    try:
        return await search_copy.list_collections()
    except SearchCopyError as error:
        raise EvalRunError(_UNUSABLE.get(error.reason, _REFUSED)) from None


async def check_copy_ready(unit_of_work: UnitOfWork, search_copy: SearchCopy) -> None:
    """기본 지식베이스의 현재 버전의 사본이 다 차 있는지 본다. 검색 저장소를 쓰지 못하거나, 사본을
    채운 적이 없거나, 형식이 다르거나, 다 채우지 못했거나, 컬렉션이 없거나, 반영 대기 표시가
    하나라도 남아 있으면 까닭을 담은 `EvalRunError`다. 남은 표시가 있으면 건수도 담는다."""
    async with unit_of_work.begin() as transaction:
        knowledge_base = await transaction.catalog.get_default_knowledge_base()
        if knowledge_base is None or knowledge_base.current_index_version_id is None:
            raise EvalRunError("기본 지식베이스의 현재 버전이 없다. 먼저 index를 친다")
        version_id = knowledge_base.current_index_version_id
        targets = await transaction.index.list_copy_targets()
        marks = await transaction.index.count_copy_marks(version_id)
    # 사본의 줄을 먼저 읽고 컬렉션의 목록을 그다음에 읽는다. 차례를 바꾸면 그사이에 만든 컬렉션을
    # 없어진 것으로 안다(`find_lost_copies`와 같다).
    collections = await list_reachable_collections(search_copy)
    target = next((each for each in targets if each.index_version_id == version_id), None)
    if target is None or target.copy_id is None:
        raise EvalRunError(f"검색 사본을 채운 적이 없다. {_AGAIN}")
    if target.format_version != SEARCH_COPY_FORMAT_VERSION:
        raise EvalRunError(f"검색 사본의 형식이 지금과 다르다. {_AGAIN}")
    left = sum(marks.values())
    reasons = ", ".join(
        f"{name} {marks[reason]}건" for reason, name in _LEFT_REASONS.items() if reason in marks
    )
    advice = f"{_AGAIN}. {_MAY_STAY}" if CopyFailureReason.INVALID in marks else _AGAIN
    if target.collection_created_at is None or target.filled_at is None:
        remaining = f" 남은 문서 {left}건({reasons})." if left else ""
        raise EvalRunError(f"검색 사본을 다 채우지 못했다.{remaining} {advice}")
    if target.copy_id not in collections:
        raise EvalRunError(f"검색 사본의 컬렉션이 없다. {_AGAIN}")
    if left:
        raise EvalRunError(f"검색 사본에 반영하지 못한 문서가 {left}건 남았다({reasons}). {advice}")
