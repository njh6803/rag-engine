"""밀린 반영 대기 표시를 검색 사본에 반영한다(qdrant-search 명세 "밀린 표시를 훑는 반영 반복").

반영하는 방법은 하나다. 문서의 사본 잠금을 잡고, 표시의 번호를 먼저 읽고, 그다음에 조각 표에서 그
문서의 조각을 모두 읽어 사본에 넣고, 사본에 있는 그 문서의 나머지 조각을 지운다. 조각이 없으면
지우기만 한다. 번호를 먼저 읽어야 그사이에 바뀐 문서의 표시를 지우지 않는다. 요청 하나에는 한
문서의 조각만 싣는다. 값이 하나만 틀려도 요청이 통째로 거절돼, 섞으면 다른 문서까지 막는다.
"""

import asyncio
from collections.abc import Callable, Collection, Sequence
from datetime import datetime, timedelta
from itertools import batched
from typing import Final
from uuid import UUID

from rag_engine.app.copy_report import (
    SHARED_REASONS,
    CopyDeps,
    CopyFailed,
    CopyReport,
    SentRequest,
    finished_fill,
    guarded,
)
from rag_engine.app.fill_copies import start_fill
from rag_engine.app.version_switch import check_version_switch, lock_for_switch
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.search_copy import CopyChunk, CopyMark

# 함께 반영하는 문서의 수와 요청 하나에 싣는 조각의 수. 조각 100,000개를 채우며 재고 정했다
# (`.scratch/qdrant-search/probes/fill/`).
DOCUMENTS_AT_ONCE: Final = 4
CHUNKS_PER_REQUEST: Final = 200
# 한 번에 읽어 오는 문서의 수. 반영하는 동안 표시 표를 문서마다 다시 훑지 않는다.
_DOCUMENTS_PER_READ: Final = 1000
# 그 문서만의 거절을 다시 넣어 보기까지 건너뛰는 시간.
_RETRY_AFTER: Final = timedelta(minutes=1)


async def reflect_marks(deps: CopyDeps, *, stopping: Callable[[], bool]) -> CopyReport:
    """반영할 수 있는 표시를 문서 단위로, 가장 작은 번호가 앞인 차례로 반영한다. 쉬어야 하는
    보고(`CopyReport.resting`)가 나오거나 `stopping`이 참이 되면 남은 문서를 두고 돌아온다."""
    async with deps.unit_of_work.begin() as transaction:
        document_ids = await transaction.index.list_marked_documents(
            deps.now() - _RETRY_AFTER, _DOCUMENTS_PER_READ
        )
    pending = iter(document_ids)
    report = CopyReport()

    async def consume() -> None:
        nonlocal report
        for document_id in pending:
            if stopping() or report.resting:
                return
            # 기다린 뒤에 더한다. 함께 도는 다른 문서의 보고를 덮지 않는다.
            done = await guarded(_reflect_document(deps, document_id, stopping=stopping))
            report += done

    async with asyncio.TaskGroup() as group:
        for _ in range(DOCUMENTS_AT_ONCE):
            group.create_task(consume())
    return report + await guarded(_clear_recovered(deps, report))


async def _reflect_document(
    deps: CopyDeps, document_id: UUID, *, stopping: Callable[[], bool]
) -> CopyReport:
    """다른 작업자가 사본 잠금을 쥐고 있으면 건너뛴다."""
    async with deps.locks.try_hold(document_id) as held:
        if not held:
            return CopyReport()
        async with deps.unit_of_work.begin() as transaction:
            # 표시의 번호를 조각보다 먼저 읽는다.
            marks = await transaction.index.list_reflectable_marks(
                document_id, deps.now() - _RETRY_AFTER
            )
            read = [
                (
                    mark,
                    await transaction.index.list_copy_chunks(document_id, mark.index_version_id),
                )
                for mark in marks
            ]
        report = CopyReport()
        for mark, chunks in read:
            if stopping() or report.resting:
                break
            report += await guarded(_reflect_mark(deps, mark, chunks, stopping=stopping))
        return report


async def _reflect_mark(
    deps: CopyDeps, mark: CopyMark, chunks: Sequence[CopyChunk], *, stopping: Callable[[], bool]
) -> CopyReport:
    """표시 하나를 반영한다. 멈추라는 신호가 오면 보내던 요청만 마치고 표시를 둔다."""
    sent = frozenset[SentRequest]()
    for batch in batched(chunks, CHUNKS_PER_REQUEST):
        if stopping():
            return CopyReport(sent=sent)
        try:
            await deps.search_copy.upsert_chunks(mark.copy_id, batch)
        except SearchCopyError as error:
            return await record_failure(deps, mark, error.reason, sent=sent)
        sent = sent | {SentRequest.UPSERT}
    if stopping():
        return CopyReport(sent=sent)
    try:
        await deps.search_copy.delete_other_chunks(
            mark.copy_id, mark.document_id, [chunk.chunk_id for chunk in chunks]
        )
    except SearchCopyError as error:
        return await record_failure(deps, mark, error.reason, sent=sent)
    written = {(chunk.group_id, chunk.updated_at) for chunk in chunks}
    return await finish_mark(deps, mark, written, sent=sent | {SentRequest.DELETE})


async def finish_mark(
    deps: CopyDeps,
    mark: CopyMark,
    written: Collection[tuple[UUID, datetime]],
    *,
    sent: frozenset[SentRequest],
) -> CopyReport:
    """넣기와 지우기를 마친 표시를 지우고, 같은 작업 단위에서 다 채웠는지를 본다. `written`은
    사본에 넣은 (그룹, 갱신일)이다. 조각 표나 표시가 그사이 바뀌었으면 표시를 둔다."""
    now = deps.now()
    async with deps.unit_of_work.begin() as transaction:
        building = await lock_for_switch(transaction, mark.index_version_id)
        if not await transaction.index.delete_mark(mark, written):
            return CopyReport(sent=sent)
        since = await transaction.index.try_mark_copy_filled(mark.index_version_id, now)
        if building is not None:
            await check_version_switch(transaction, building)
    return CopyReport(
        reflected=((mark.document_id, mark.index_version_id),),
        finished=finished_fill(mark.index_version_id, since, now),
        sent=sent,
    )


async def record_failure(
    deps: CopyDeps,
    mark: CopyMark,
    reason: CopyFailureReason,
    *,
    sent: frozenset[SentRequest],
    keep: Collection[UUID] = (),
) -> CopyReport:
    """요청이 실패한 까닭에 따라 적거나, 채우기를 새로 시작한다. `sent`는 실패하기 전에 마친
    요청이고, `keep`은 '값이 잘못됨'일 때 사본에 남길 그 문서의 조각이다."""
    if reason is CopyFailureReason.MISSING:
        return await _lost(deps, mark)
    if reason is CopyFailureReason.INVALID:
        return await _reject_values(deps, mark, keep)
    if reason in SHARED_REASONS and SentRequest.UPSERT not in sent:
        # 이 문서의 조각이 사본에 새로 들지 않았으므로 앞서 적힌 그 문서만의 거절은 그대로 둔다.
        async with deps.unit_of_work.begin() as transaction:
            await transaction.index.record_failure_on_all_marks(reason, deps.now())
        return CopyReport(failures=(CopyFailed(reason, mark.index_version_id, mark.document_id),))
    return await _write_failure(deps, mark, reason)


async def _lost(deps: CopyDeps, mark: CopyMark) -> CopyReport:
    """컬렉션이 없다는 답이면 사본을 잃은 것이다. 버전이 물러났거나 다른 작업자가 먼저 새 사본을
    시작했으면 할 일이 없고, 쉴 까닭도 아니다."""
    restarted = await start_fill(deps, mark.index_version_id, replaces=mark.copy_id)
    if not restarted.started:
        return restarted
    failure = CopyFailed(CopyFailureReason.MISSING, mark.index_version_id, mark.document_id)
    return restarted + CopyReport(failures=(failure,))


async def _reject_values(deps: CopyDeps, mark: CopyMark, keep: Collection[UUID]) -> CopyReport:
    """값이 잘못됐다고 거절당하면 같은 사본 잠금 안에서 그 문서의 조각을 `keep`만 두고 사본에서
    지운다. 반영 반복은 `keep` 없이 모두 지운다. 앞 요청의 조각이 남으면 검색에 일부만 나온다.
    색인 작업은 조각 표에 아직 있는 옛 조각을 남긴다. 지우지 못하면 '값이 잘못됨' 대신 지우지 못한
    까닭을 적는다. '값이 잘못됨'이 적힌 문서는 빼고 다 채운 것으로 보기 때문이다."""
    try:
        await deps.search_copy.delete_other_chunks(mark.copy_id, mark.document_id, keep)
    except SearchCopyError as error:
        if error.reason is CopyFailureReason.MISSING:
            return await _lost(deps, mark)
        return await _write_failure(deps, mark, error.reason)
    return await _write_failure(deps, mark, CopyFailureReason.INVALID)


async def _write_failure(deps: CopyDeps, mark: CopyMark, reason: CopyFailureReason) -> CopyReport:
    """그 표시에 까닭을 적는다. 문서와 상관없는 까닭이면 남은 표시에도 적는다. '값이 잘못됨'을
    적으면 다 채웠는지와 버전을 바꿀지를 함께 본다."""
    now = deps.now()
    since = None
    async with deps.unit_of_work.begin() as transaction:
        building = (
            await lock_for_switch(transaction, mark.index_version_id)
            if reason is CopyFailureReason.INVALID
            else None
        )
        if not await transaction.index.record_mark_failure(mark, reason, now):
            return CopyReport()
        if reason is CopyFailureReason.INVALID:
            since = await transaction.index.try_mark_copy_filled(mark.index_version_id, now)
        if building is not None:
            await check_version_switch(transaction, building)
        if reason in SHARED_REASONS:
            await transaction.index.record_failure_on_all_marks(reason, now)
    failure = CopyFailed(reason, mark.index_version_id, mark.document_id)
    return CopyReport(
        finished=finished_fill(mark.index_version_id, since, now), failures=(failure,)
    )


async def _clear_recovered(deps: CopyDeps, report: CopyReport) -> CopyReport:
    """하나라도 마쳤으면 남은 표시의 닿지 못함과 키가 다름을 지운다. 자리가 없음은 조각을 넣은
    때에만 지운다. 지우기만 됐다고 자리가 난 것은 아니다."""
    if not report.sent or report.resting:
        return CopyReport()
    reasons = {CopyFailureReason.UNREACHABLE, CopyFailureReason.BAD_KEY}
    if SentRequest.UPSERT in report.sent:
        reasons.add(CopyFailureReason.NO_SPACE)
    async with deps.unit_of_work.begin() as transaction:
        await transaction.index.clear_mark_failures(reasons)
    return CopyReport()
