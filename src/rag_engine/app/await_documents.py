"""`ingest --wait`의 기다림(core 명세 "관리 명령"의 스토리 9, qdrant-search 명세 "색인 작업이
사본에 반영하는 차례").

넣은 문서마다 그 문서의 대기·실행 중인 작업이 없어질 때까지 폴링하고, 그때 색인이 실패한 문서를
낸다. 실패하지 않은 문서는 현재 버전의 반영 대기 표시가 없어질 때까지 더 기다린다. 작업이 끝나도
검색 저장소가 조각을 받지 못했으면 아직 찾을 수 없기 때문이다. 표시에 '값이 잘못됨'이 적힌 문서는
기다려도 끝나지 않아 거절당한 문서로 따로 낸다. 다만 거절당한 내용을 읽은 뒤에 조각이 바뀌어
바뀐 내용을 아직 넣어 보지 않은 표시는 더 기다린다. 명령줄 평가 도구의 `index`는 색인 작업만
기다린다(`WaitUntil.INDEXED`).

작업이 없는 `unchanged`·`restored`의 문서도 센다. 앞서 넣은 작업이 아직 돌 수 있기 때문이다.
넣은 작업의 상태로 판정하지 않는다. 작업의 상태는 문서의 결과가 아니어서(수집 파이프라인의 넷째
단계) 넣은 작업이 세대 대조에 걸려 `succeeded`로 끝나도 같은 문서의 뒤 작업이 실패할 수 있고,
`failed`로 끝나도 뒤 작업이 문서를 색인할 수 있다. 판정은 수집의 `requeued` 조건과 같다
(`index_failure_code`). 그사이 지워진 문서나 없는 문서는 끝난 것으로 보고 실패로 세지 않는다.

잠과 시계는 호출하는 쪽이 건넨다. 시험이 폴링 사이에 작업자를 돌린다.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from uuid import UUID

from rag_engine.app.document_outcome import index_failure_code
from rag_engine.app.live_versions import live_index_versions
from rag_engine.domain.entities import Document, IndexVersionStatus
from rag_engine.domain.errors import CopyFailureReason, ErrorCode
from rag_engine.domain.ports import Transaction, UnitOfWork
from rag_engine.domain.search_copy import DocumentCopyMark


class WaitUntil(Enum):
    """문서를 어디까지 기다리는지. `INDEXED`는 색인 작업이 끝날 때까지이고, `REFLECTED`는 그
    조각이 검색 사본에 반영될 때까지다."""

    INDEXED = auto()
    REFLECTED = auto()


class WaitStatus(Enum):
    FINISHED = auto()
    TIMED_OUT = auto()


@dataclass(frozen=True, slots=True)
class FailedDocument:
    document_id: UUID
    error_code: ErrorCode


@dataclass(frozen=True, slots=True)
class WaitResult:
    """`failed`는 색인이 실패한 문서이고 `copy_rejected`는 검색 저장소가 값이 잘못됐다고 거절한
    문서다. 시간 초과로 돌아와도 그때까지 끝난 문서를 든다."""

    status: WaitStatus
    failed: tuple[FailedDocument, ...]
    copy_rejected: tuple[UUID, ...] = ()


async def wait_for_documents(
    unit_of_work: UnitOfWork,
    document_ids: Sequence[UUID],
    *,
    poll_seconds: float,
    timeout_seconds: float,
    sleep: Callable[[float], Awaitable[None]],
    monotonic: Callable[[], float],
    until: WaitUntil = WaitUntil.REFLECTED,
) -> WaitResult:
    """`timeout_seconds`가 0이면 끝날 때까지 기다린다."""
    deadline = None if timeout_seconds <= 0 else monotonic() + timeout_seconds
    pending = list(dict.fromkeys(document_ids))
    failed: list[FailedDocument] = []
    rejected: list[UUID] = []
    while True:
        pending, newly_failed, newly_rejected = await _poll(unit_of_work, pending, until=until)
        failed.extend(newly_failed)
        rejected.extend(newly_rejected)
        if not pending:
            return WaitResult(WaitStatus.FINISHED, tuple(failed), tuple(rejected))
        pause = poll_seconds
        if deadline is not None:
            remaining = deadline - monotonic()
            if remaining <= 0:
                return WaitResult(WaitStatus.TIMED_OUT, tuple(failed), tuple(rejected))
            pause = min(poll_seconds, remaining)
        await sleep(pause)


async def _poll(
    unit_of_work: UnitOfWork, pending: Sequence[UUID], *, until: WaitUntil
) -> tuple[list[UUID], list[FailedDocument], list[UUID]]:
    """아직 끝나지 않은 문서와, 이번에 끝난 문서 가운데 색인이 실패한 문서와 검색 저장소가 거절한
    문서를 낸다."""
    unfinished: list[UUID] = []
    failed: list[FailedDocument] = []
    rejected: list[UUID] = []
    async with unit_of_work.begin() as transaction:
        for document_id in pending:
            document = await transaction.documents.get(document_id)
            if document is None or document.deleted_at is not None:
                continue
            if await transaction.jobs.has_active_job(document_id):
                unfinished.append(document_id)
                continue
            code = await index_failure_code(transaction, document)
            if code is not None:
                failed.append(FailedDocument(document_id, code))
                continue
            if until is WaitUntil.INDEXED:
                continue
            marks = await _current_marks(transaction, document)
            if any(_is_rejected(mark) for mark in marks):
                rejected.append(document_id)
            elif marks:
                unfinished.append(document_id)
    return unfinished, failed, rejected


def _is_rejected(mark: DocumentCopyMark) -> bool:
    """지금 조각이 '값이 잘못됨'으로 거절당했다."""
    return mark.failure_reason is CopyFailureReason.INVALID and not mark.changed_since_failure


async def _current_marks(transaction: Transaction, document: Document) -> list[DocumentCopyMark]:
    """문서가 드는 지식베이스의 현재 버전에 남은 반영 대기 표시."""
    marks = (await transaction.index.list_document_marks([document.id])).get(document.id)
    if not marks:
        return []
    current = {
        version.id
        for version in await live_index_versions(transaction, document.group_id)
        if version.status is IndexVersionStatus.CURRENT
    }
    return [mark for mark in marks if mark.index_version_id in current]
