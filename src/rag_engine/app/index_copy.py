"""색인 작업이 조각 표를 바꾸면서 검색 사본을 함께 바꾼다(qdrant-search 명세 "색인 작업이 사본에
반영하는 차례").

새 조각을 조각 표보다 먼저 넣고 옛 조각을 뒤에 지워, 고치는 동안에도 문서가 사본에서 비지 않는다.
조각 표를 바꾸는 것은 부르는 쪽(`index_document`)이고, 그 앞의 일이 `insert_new_chunks`, 뒤의 일이
`reflect_swapped`다. 부르는 쪽은 둘을 감싸 문서의 사본 잠금을 쥔다.

사본이 받지 못해도 작업을 실패시키지 않는다. 받지 못한 까닭은 표시에 적고(컬렉션이 없다는 답이면
사본을 새로 채우기 시작한다), 남은 표시는 반영 반복이 조각 표를 읽어 맞춘다.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import batched
from uuid import UUID

from rag_engine.app.copy_report import CopyDeps, CopyReport, SentRequest, guarded
from rag_engine.app.job_attempt import hold_attempt
from rag_engine.app.reflect_marks import CHUNKS_PER_REQUEST, finish_mark, record_failure
from rag_engine.domain.entities import Document, Job
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.ports import Transaction
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION, CopyChunk, CopyMark


@dataclass(frozen=True, slots=True)
class NewChunk:
    """조각 표에 아직 쓰지 않은 새 조각. 사본에 넣는 데 필요한 것만 든다."""

    chunk_id: UUID
    vector: tuple[float, ...]
    keyword_text: str


@dataclass(frozen=True, slots=True)
class Inserted:
    """옛 조각을 지우고 표시를 지울 때(⑥⑦) 쓰는 것. `copies`는 지워도 되는 버전마다의 사본이다.
    새 조각이 있는 버전은 다 넣었어야 들고, 조각 없이 갈아 끼우는 버전은 쓸 수 있는 사본이 있으면
    든다. `chunk_ids`는 남길 새 조각의 UUID이고, `written`은 사본에 넣으려던 (그룹, 갱신일)이다."""

    copies: Mapping[UUID, UUID] = field(default_factory=dict[UUID, UUID])
    chunk_ids: Mapping[UUID, Sequence[UUID]] = field(default_factory=dict[UUID, Sequence[UUID]])
    written: frozenset[tuple[UUID, datetime]] = frozenset()
    report: CopyReport = CopyReport()


async def usable_copies(
    transaction: Transaction, index_version_ids: Collection[UUID]
) -> dict[UUID, UUID]:
    """버전 가운데 넣을 수 있는 사본(형식 버전이 맞고 컬렉션을 만듦)이 있는 것과 그 사본."""
    return {
        target.index_version_id: target.copy_id
        for target in await transaction.index.list_copy_targets()
        if target.index_version_id in index_version_ids
        and target.copy_id is not None
        and target.format_version == SEARCH_COPY_FORMAT_VERSION
        and target.collection_created_at is not None
    }


@dataclass(frozen=True, slots=True)
class _Pending:
    """표시를 남겼거나 새 조각이 없는 버전 하나를 사본에 넣을 차례."""

    index_version_id: UUID
    copy_id: UUID
    chunks: Sequence[CopyChunk]
    # 새 조각이 없는 버전은 표시를 남기지 않아 비어 있다.
    mark: CopyMark | None


async def insert_new_chunks(
    deps: CopyDeps, job: Job, generation: int, versions: Mapping[UUID, Sequence[NewChunk]]
) -> Inserted:
    """③과 ④. 짧은 작업 단위에서 세대를 보고 새 조각이 있는 버전마다 표시를 남겨 커밋한 뒤, 쓸 수
    있는 사본이 있는 버전마다 새 조각을 넣는다. 세대가 다르면 아무것도 하지 않는다. 한 버전이 받지
    못해도 나머지 버전은 끝까지 넣는다."""
    document_id = job.index_document_id
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(document_id)
        if document is None or document.generation != generation:
            return Inserted()
        numbers = await transaction.index.leave_marks_before_copy_insert(
            document_id, [version_id for version_id, chunks in versions.items() if chunks]
        )
        await hold_attempt(transaction, job)
        usable = await usable_copies(transaction, versions)
    pending = await _with_words(deps, document, versions, usable, numbers)

    copies: dict[UUID, UUID] = {}
    report = CopyReport()
    for each in pending:
        failure = await _upsert(deps, each)
        if failure is None:
            copies[each.index_version_id] = each.copy_id
        else:
            report += failure
    return Inserted(
        copies=copies,
        chunk_ids={
            version_id: [chunk.chunk_id for chunk in chunks]
            for version_id, chunks in versions.items()
        },
        written=frozenset(
            (chunk.group_id, chunk.updated_at) for each in pending for chunk in each.chunks
        ),
        report=report,
    )


async def _with_words(
    deps: CopyDeps,
    document: Document,
    versions: Mapping[UUID, Sequence[NewChunk]],
    usable: Mapping[UUID, UUID],
    numbers: Mapping[UUID, int],
) -> list[_Pending]:
    """사본에 넣을 모양을 만든다. 낱말은 조각이 많으면 세는 데 시간이 들어, ③의 잠금을 푼 뒤 따로
    연 작업 단위에서 센다."""
    pending: list[_Pending] = []
    async with deps.unit_of_work.begin() as transaction:
        for version_id, copy_id in usable.items():
            new = versions[version_id]
            number = numbers.get(version_id)
            if new and number is None:
                # 그사이 물러난 버전이다.
                continue
            words = await transaction.index.count_words([chunk.keyword_text for chunk in new])
            chunks = [
                CopyChunk(
                    chunk_id=chunk.chunk_id,
                    document_id=document.id,
                    group_id=document.group_id,
                    updated_at=document.updated_at,
                    vector=chunk.vector,
                    words=counted,
                )
                for chunk, counted in zip(new, words, strict=True)
            ]
            mark = None if number is None else CopyMark(document.id, version_id, copy_id, number)
            pending.append(_Pending(version_id, copy_id, chunks, mark))
    return pending


async def _upsert(deps: CopyDeps, pending: _Pending) -> CopyReport | None:
    """한 버전의 새 조각을 모두 넣는다. 다 넣었으면 `None`이고, 받지 못했으면 그 까닭을 적은 보고를
    낸다."""
    mark = pending.mark
    if mark is None:
        return None
    sent = frozenset[SentRequest]()
    for batch in batched(pending.chunks, CHUNKS_PER_REQUEST):
        try:
            await deps.search_copy.upsert_chunks(pending.copy_id, batch)
        except SearchCopyError as error:
            # 값이 잘못됐다고 거절당하면 이번에 넣던 새 조각만 지운다. 옛 조각은 조각 표가 바뀔
            # 때까지 맞는 조각이라, 지우면 고치는 동안 문서가 검색에서 사라진다.
            keep = (
                await _table_chunk_ids(deps, mark)
                if error.reason is CopyFailureReason.INVALID
                else []
            )
            return await record_failure(deps, mark, error.reason, sent=sent, keep=keep)
        sent = sent | {SentRequest.UPSERT}
    return None


async def _table_chunk_ids(deps: CopyDeps, mark: CopyMark) -> list[UUID]:
    """지금 조각 표에 있는 그 (문서, 버전)의 조각 UUID."""
    async with deps.unit_of_work.begin() as transaction:
        chunks = await transaction.index.list_copy_chunks(mark.document_id, mark.index_version_id)
    return [chunk.chunk_id for chunk in chunks]


async def reflect_swapped(
    deps: CopyDeps, document_id: UUID, inserted: Inserted, numbers: Mapping[UUID, int]
) -> CopyReport:
    """⑥과 ⑦. `numbers`는 조각 표를 갈아 끼운 버전마다의 표시 번호다. 새 조각을 다 넣은 버전의
    사본에서 그 문서의 나머지 조각을 지우고 표시를 지운다. 조각 표를 이미 바꾼 뒤라 여기서 난 예기치
    않은 예외는 작업을 다시 돌게 하지 않고 보고에 담는다. 표시가 남아 반영 반복이 맞춘다."""
    report = CopyReport()
    for version_id, number in numbers.items():
        copy_id = inserted.copies.get(version_id)
        if copy_id is None:
            continue
        mark = CopyMark(document_id, version_id, copy_id, number)
        keep = inserted.chunk_ids.get(version_id, ())
        report += await guarded(_delete_old(deps, mark, keep, inserted.written))
    return report


async def _delete_old(
    deps: CopyDeps,
    mark: CopyMark,
    keep: Sequence[UUID],
    written: frozenset[tuple[UUID, datetime]],
) -> CopyReport:
    sent = frozenset({SentRequest.UPSERT}) if keep else frozenset[SentRequest]()
    try:
        await deps.search_copy.delete_other_chunks(mark.copy_id, mark.document_id, keep)
    except SearchCopyError as error:
        return await record_failure(deps, mark, error.reason, sent=sent, keep=keep)
    return await finish_mark(deps, mark, written, sent=sent | {SentRequest.DELETE})
