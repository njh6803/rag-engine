"""실패한 문서를 한꺼번에 다시 수집하는 유스케이스(qdrant-search 명세 "실패한 문서를 한꺼번에 다시
수집하기", 스토리 45, 46, 티켓 06).

그때 화면의 문서 상태가 실패인 문서를 문서 목록의 '실패' 거르기와 같은 규칙으로 모두 고른다. 가장
오래 손대지 않은 문서부터 `REINGEST_BATCH`건씩 묶어 묶음마다 작업 단위 하나에서 다시 수집을 건다.
다시 수집을 건 문서는 고친 시각이 새로워지므로, 그 뒤 다시 실패해도 다음 요청에서 아직 손대지 않은
문서가 먼저 잡힌다. 문서마다 하는 일은 하나씩 누르는 '다시 수집'과 같다(`reset_for_reingest`).
건너뜀인 문서는 고르지 않는다. 고른 뒤에 지워지거나 실패가 아니게 된 문서와 원천이 지워진 문서는
건너뛰고 나머지를 이어 간다. 도중에 끊겨도 앞의 묶음은 남고, 다시 부르면 아직 실패인 문서만 고른다.

잠금 순서는 원천 행(공유), 문서 행, 지식베이스 행(공유), 작업 행이고 저마다 ID 순이다. 묶음의 것을
모두 잠근 뒤에 문서를 고치고, 작업은 문서의 ID 순으로 넣는다. 문서마다 차례로 잠그면 앞 문서의
지식베이스를 잡은 채 다음 문서를 기다리게 되는데, 문서 삭제는 문서를 잡은 채 지식베이스를 기다려
둘이 서로를 기다린다. 두 요청이 겹치면 뒤의 것이 문서 행을 잠근 뒤 상태를 다시 보므로 문서마다
작업이 하나다.

요청 하나는 `time_limit`초까지만 일한다. 묶음을 커밋할 때마다 걸린 시간을 보고, 지났으면 남은
문서를 그대로 두고 남은 수를 답한다. 관리자 페이지가 서버로 넘기는 요청은 30초 동안 아무것도
오가지 않으면 끊기기 때문이다. 시간은 묶음 사이에서만 보므로, 다른 일이 잡고 있는 행을 오래
기다리면 한도를 넘긴다.
"""

import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import batched
from typing import Final
from uuid import UUID

from rag_engine.app.ingest import requeue_within_locks
from rag_engine.app.lock_targets import lock_in_order
from rag_engine.app.reingest_document import reset_for_reingest
from rag_engine.domain.entities import Document, OverallStatus, Source
from rag_engine.domain.errors import RequestError
from rag_engine.domain.ports import LockMode, Transaction, UnitOfWork

# 작업 단위 하나에서 다시 수집을 거는 문서 수. 더 키우면 한도 안에 거는 문서는 많아야 조금 늘고,
# 묶음 하나가 행을 더 오래 잠그며 한도를 더 넘긴다(.scratch/qdrant-search/probes/reingest-failed/).
REINGEST_BATCH: Final = 50
# 요청 하나가 일하는 시간(초).
TIME_LIMIT_SECONDS: Final = 20.0


@dataclass(frozen=True, slots=True)
class FailedReingestion:
    """`reingested`는 다시 수집을 건 문서 수이고 `remaining`은 시간이 모자라 손대지 못한 문서
    수다. 거절되어 건너뛴 문서는 어느 쪽에도 들지 않는다."""

    reingested: int
    remaining: int


async def reingest_failed_documents(
    unit_of_work: UnitOfWork,
    *,
    request_id: UUID,
    now: datetime,
    time_limit: float = TIME_LIMIT_SECONDS,
    batch_size: int = REINGEST_BATCH,
) -> FailedReingestion:
    started = time.monotonic()
    async with unit_of_work.begin() as transaction:
        ids = await transaction.documents.list_ids_with_overall_status(OverallStatus.FAILED)
    reingested = 0
    handled = 0
    for batch in batched(ids, batch_size):
        reingested += await _reingest_batch(unit_of_work, sorted(batch), request_id, now)
        handled += len(batch)
        if time.monotonic() - started >= time_limit:
            break
    return FailedReingestion(reingested=reingested, remaining=len(ids) - handled)


async def _reingest_batch(
    unit_of_work: UnitOfWork, ids: Sequence[UUID], request_id: UUID, now: datetime
) -> int:
    """묶음 하나를 작업 단위 하나에서 다시 수집에 걸고 건 수를 낸다. 행은 `ids`의 차례(ID 순)로
    잠근다."""
    reingested = 0
    async with unit_of_work.begin() as transaction:
        sources = await _lock_sources(transaction, ids)
        documents = await _lock_documents(transaction, ids)
        await _lock_knowledge_bases(transaction, documents)
        for document in documents:
            source = sources.get(document.source_id)
            if source is None:
                continue
            try:
                reset = await reset_for_reingest(
                    transaction, source, document, accepted=(OverallStatus.FAILED,)
                )
            except RequestError:
                continue
            await requeue_within_locks(transaction, reset, request_id=request_id, now=now)
            reingested += 1
    return reingested


async def _lock_sources(transaction: Transaction, ids: Sequence[UUID]) -> dict[UUID, Source]:
    """묶음의 문서가 든 원천 행을 ID 순으로 함께 읽는 잠금으로 잡는다. 문서의 원천은 바뀌지 않아
    잠그지 않고 읽는다. 그 사이 사라진 문서와 원천은 빠진다."""
    source_ids: set[UUID] = set()
    for document_id in ids:
        document = await transaction.documents.get(document_id)
        if document is not None:
            source_ids.add(document.source_id)
    sources: dict[UUID, Source] = {}
    for source_id in sorted(source_ids):
        source = await transaction.catalog.lock_source_shared(source_id)
        if source is not None:
            sources[source_id] = source
    return sources


async def _lock_documents(transaction: Transaction, ids: Sequence[UUID]) -> list[Document]:
    """문서 행을 `ids`의 차례(ID 순)로 잠근다. 그 사이 사라진 문서는 뺀다."""
    locked: list[Document] = []
    for document_id in ids:
        document = await transaction.documents.lock(document_id)
        if document is not None:
            locked.append(document)
    return locked


async def _lock_knowledge_bases(transaction: Transaction, documents: Sequence[Document]) -> None:
    """묶음의 문서가 든 지식베이스 행을 ID 순으로 함께 읽는 잠금으로 모두 잡는다."""
    modes: dict[UUID, LockMode] = {}
    for group_id in {document.group_id for document in documents}:
        for knowledge_base in await transaction.catalog.list_knowledge_bases_of_group(group_id):
            modes[knowledge_base.id] = LockMode.SHARE
    await lock_in_order(transaction, modes)
