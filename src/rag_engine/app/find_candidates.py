"""검색 사본(Qdrant)에 물어 후보를 모은다(qdrant-search 명세 "검색 한 번의 차례"). 검색과 평가가
함께 쓴다.

차례는 이렇다. 지식베이스에 지금 든 그룹과 사본의 상태를 읽고 질의의 낱말을 키워드 칸과 같은 함수로
쪼갠다. 사본을 쓸 수 있으면 Qdrant에 벡터와 낱말을 한 번에 묻고, 받은 조각을 조각 표에서 확인하며
글을 읽고, 확인을 지난 것끼리 순위를 매겨 RRF로 합친다. 확인에서 빠진 조각 때문에 모자라면 받는 수를
네 배로 늘려 다시 묻는다. Qdrant에 묻는 동안에는 데이터베이스 연결을 쥐지 않는다.

질의의 글과 낱말, 벡터는 로그에 남기지 않는다(원칙 V).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Final
from uuid import UUID

from rag_engine.app.copy_block import find_copy_block
from rag_engine.domain.entities import (
    CandidateScan,
    ChunkCheck,
    ConfirmedChunk,
    DiagnosedHit,
    SearchDiagnosis,
    SearchQuery,
)
from rag_engine.domain.errors import CopyFailureReason, ErrorCode, RequestError, SearchCopyError
from rag_engine.domain.ports import SearchCopy, Transaction, UnitOfWork
from rag_engine.domain.search_copy import (
    SEARCH_COPY_FORMAT_VERSION,
    CopyBlock,
    CopyCandidates,
    CopyHit,
    CopyQuery,
    CopyTarget,
    choose_copy_block,
)

logger = logging.getLogger(__name__)

# RRF의 순위 상수(명세 "검색 흐름"). 점수는 `1/(60+순위)`의 합이다.
_RRF_RANK_CONSTANT: Final = 60
# 모두 합쳐 Qdrant에 묻는 횟수의 한도.
_MOST_ASKS: Final = 10
# 확인을 지난 조각이 모자라면 받는 수를 이만큼 늘린다.
_LIMIT_FACTOR: Final = 4
# 현재 버전이 바뀌었거나 컬렉션이 없어 처음부터 다시 찾는 횟수의 한도. 둘을 함께 센다.
_REDO_LIMIT: Final = 1


@dataclass(frozen=True, slots=True)
class FindDeps:
    unit_of_work: UnitOfWork
    search_copy: SearchCopy


class CopyUnavailable(Exception):
    """검색 사본에 물을 수 없다. `block`이 막힌 까닭이고, `None`이면 사본을 준비하는 중이다. 예외의
    글은 사람에게 그대로 보일 수 있는 까닭이다(`copy_unavailable_message`)."""

    def __init__(self, block: CopyBlock | None) -> None:
        super().__init__(copy_unavailable_message(block))
        self.block = block


def copy_unavailable_message(block: CopyBlock | None) -> str:
    """막힌 까닭의 글(명세 "Qdrant가 멈추거나 거절할 때"). 키가 다름, 자리가 없음, 그 밖의 거절은
    거절 하나로 알린다. 주소, 키, Qdrant가 보낸 글은 싣지 않는다."""
    if block is None:
        return "검색을 준비하는 중이다. 검색 사본을 다 채우면 검색된다"
    if block is CopyBlock.UNREACHABLE:
        return "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다"
    return "검색에 쓰는 Qdrant가 요청을 거절해 검색하지 못했다"


class CopyMissing(CopyUnavailable):
    """물은 컬렉션이 없었다. 버전 전환이나 채우기를 새로 시작한 직후면 다시 읽고 찾는다.
    `qdrant_ms`는
    그 답을 받을 때까지 Qdrant에 물은 시간이다."""

    def __init__(self, qdrant_ms: float) -> None:
        super().__init__(None)
        self.qdrant_ms = qdrant_ms


async def find_in_current_version(
    deps: FindDeps,
    read_query: Callable[[], Awaitable[SearchQuery | None]],
    *,
    scan: CandidateScan,
    deadline: float,
) -> tuple[SearchQuery, SearchDiagnosis] | None:
    """`read_query`가 지금의 현재 버전으로 지은 질의를 찾는다. 현재 버전이 없으면 `None`이다. 찾는
    사이 현재 버전이 바뀌었거나 컬렉션이 없으면 `read_query`부터 한 번 더 한다. 다시 해도 컬렉션이
    없으면 준비하는 중(`CopyUnavailable`)이고, 버전이 또 바뀌었으면 `search_unavailable`이다.
    `deadline`은 `find_candidates`의 것과 같다. 답의 `qdrant_ms`는 다시 찾느라 물은 시간까지 더한
    것이다."""
    redone = 0
    asked_before: float | None = None
    while True:
        query = await read_query()
        if query is None:
            return None
        try:
            found = await find_candidates(deps, query, scan=scan, deadline=deadline)
        except CopyMissing as missing:
            if redone == _REDO_LIMIT:
                raise
            asked_before = _added(asked_before, missing.qdrant_ms)
        else:
            asked_before = _added(asked_before, found.qdrant_ms)
            if found.is_current:
                return query, replace(found, qdrant_ms=asked_before)
            if redone == _REDO_LIMIT:
                raise RequestError(
                    ErrorCode.SEARCH_UNAVAILABLE, "색인 버전이 바뀌는 중이라 검색하지 못했다"
                )
        redone += 1


async def find_candidates(
    deps: FindDeps,
    query: SearchQuery,
    *,
    scan: CandidateScan,
    deadline: float,
) -> SearchDiagnosis:
    """그 버전의 후보를 벡터와 낱말의 합집합으로 낸다. 줄마다의 순위와 점수는 확인을 지난 조각끼리
    매긴 것이고, `fused_rank`가 `query.candidates` 이하인 줄이 검색의 후보다. 물은 버전이 더는 현재
    버전이 아니면 `is_current`가 거짓이고 줄이 없다.

    `deadline`은 이벤트 루프의 시각이다. Qdrant에 묻기 전에 지났거나 묻다가 지나면
    `TimeoutError`다. 데이터베이스를 읽는 시간은 이 값으로 끊지 않으므로, 검색 전체의 제한은
    부르는 쪽이 `asyncio.timeout`으로 건다. 사본에 물을 수 없으면 `CopyUnavailable`이다. 답의
    `qdrant_ms`에는 후보를 물은 시간만 든다. 막힌 까닭을 가리려고 닿는지만 묻는 요청은 세지
    않는다."""
    async with deps.unit_of_work.begin() as transaction:
        members = {
            group.id
            for group in await transaction.catalog.list_groups_of_knowledge_base(
                query.knowledge_base_id
            )
        }
        chosen = query.filter.group_ids
        group_ids = tuple(sorted(members if chosen is None else members.intersection(chosen)))
        if not group_ids:
            return SearchDiagnosis(is_current=await _is_current(transaction, query), hits=())
        target = _target_of(await transaction.index.list_copy_targets(), query.index_version_id)
        if target is None:
            return SearchDiagnosis(is_current=False, hits=())
        copy_id = _usable_copy(target)
        if copy_id is None:
            has_chunks = await transaction.index.has_searchable_chunks(query.index_version_id)
            # 조각이 있는지 읽은 뒤에 현재 버전인지 읽는다. 그 사이에 버전이 바뀌어 정리된 빈 표를
            # '조각이 없다'로 답하지 않는다.
            current = await _is_current(transaction, query)
            if not (current and has_chunks):
                return SearchDiagnosis(is_current=current, hits=())
            words = []
        else:
            words = (
                await transaction.index.split_query_words(query.keywords) if query.keywords else []
            )
    if copy_id is None:
        raise CopyUnavailable(
            await find_copy_block(deps.unit_of_work, deps.search_copy, query.index_version_id)
        )
    sent = CopyQuery(
        vector=query.vector,
        words=tuple(words),
        candidates=query.candidates,
        scan=scan,
        filter=replace(query.filter, group_ids=group_ids),
    )
    return await _ask_until_enough(deps, query, copy_id, sent, deadline)


async def _is_current(transaction: Transaction, query: SearchQuery) -> bool:
    """물은 버전이 지금도 지식베이스의 현재 버전인지. 조각 없이 확인하는 문장으로 읽는다."""
    check = ChunkCheck(query.knowledge_base_id, query.index_version_id, chunk_ids=())
    return (await transaction.index.list_confirmed_chunks(check)).is_current


def _added(total_ms: float | None, more_ms: float | None) -> float | None:
    """물은 시간의 합. 둘 다 묻지 않았으면 `None`이다."""
    if more_ms is None:
        return total_ms
    return (total_ms or 0.0) + more_ms


def _target_of(targets: list[CopyTarget], index_version_id: UUID) -> CopyTarget | None:
    return next((target for target in targets if target.index_version_id == index_version_id), None)


def _usable_copy(target: CopyTarget) -> UUID | None:
    """물을 수 있는 사본의 UUID. 줄이 있고, 형식 버전이 맞고, 컬렉션을 만들었고, 다 채운 것이다."""
    usable = (
        target.format_version == SEARCH_COPY_FORMAT_VERSION
        and target.collection_created_at is not None
        and target.filled_at is not None
    )
    return target.copy_id if usable else None


@dataclass(frozen=True, slots=True)
class _Ranked:
    """확인을 지난 조각과 두 검색에서의 차례. 차례의 앞이 높은 순위다."""

    by_vector: tuple[CopyHit, ...]
    by_words: tuple[CopyHit, ...]
    chunks: dict[UUID, ConfirmedChunk]


async def _ask_until_enough(
    deps: FindDeps,
    query: SearchQuery,
    copy_id: UUID,
    sent: CopyQuery,
    deadline: float,
) -> SearchDiagnosis:
    """확인을 지난 조각이 모자라거나 새로 빠진 조각이 있으면 다시 묻는다(명세 "검색 한 번의 차례").
    되풀이마다 받은 조각을 모두 다시 확인하므로, 답은 마지막에 확인한 조각으로만 짓는다."""
    limit = query.candidates
    dropped: set[UUID] = set()
    ranked = _Ranked((), (), {})
    qdrant_ms = 0.0
    for asked in range(1, _MOST_ASKS + 1):
        try:
            answer, asked_ms = await _ask(deps, copy_id, replace(sent, candidates=limit), deadline)
        except CopyMissing as missing:
            # 앞서 물은 시간까지 실어 올린다. 다시 읽고 찾는 쪽이 이 값을 더한다.
            raise CopyMissing(qdrant_ms + missing.qdrant_ms) from None
        qdrant_ms += asked_ms
        by_vector = _ordered(answer.by_vector)
        by_words = _ordered(answer.by_words)
        received = tuple(dict.fromkeys(hit.chunk_id for hit in (*by_vector, *by_words)))
        async with deps.unit_of_work.begin() as transaction:
            confirmed = await transaction.index.list_confirmed_chunks(
                ChunkCheck(
                    knowledge_base_id=query.knowledge_base_id,
                    index_version_id=query.index_version_id,
                    chunk_ids=received,
                    filter=query.filter,
                )
            )
        if not confirmed.is_current:
            return SearchDiagnosis(is_current=False, hits=(), qdrant_ms=qdrant_ms)
        chunks = {chunk.chunk_id: chunk for chunk in confirmed.chunks}
        ranked = _Ranked(
            tuple(hit for hit in by_vector if hit.chunk_id in chunks)[: query.candidates],
            tuple(hit for hit in by_words if hit.chunk_id in chunks)[: query.candidates],
            chunks,
        )
        # 한쪽이 후보 수에 못 미치는데 Qdrant가 받는 수만큼 줬으면 더 받으면 채울 수 있다.
        short = any(
            len(kept) < query.candidates and len(side) >= limit
            for kept, side in ((ranked.by_vector, by_vector), (ranked.by_words, by_words))
        )
        newly_dropped = set(received) - chunks.keys() - dropped
        if not short and not newly_dropped:
            break
        if asked == _MOST_ASKS:
            logger.warning(
                "search_candidates_short",
                extra={
                    "event_fields": {
                        "index_version_id": str(query.index_version_id),
                        "received": len(received),
                        "confirmed": len(chunks),
                    }
                },
            )
            break
        dropped |= newly_dropped
        if short:
            limit *= _LIMIT_FACTOR
    return SearchDiagnosis(is_current=True, hits=_fuse(ranked), qdrant_ms=qdrant_ms)


async def _ask(
    deps: FindDeps, copy_id: UUID, sent: CopyQuery, deadline: float
) -> tuple[CopyCandidates, float]:
    """후보를 한 번 묻고, 답과 물은 시간(ms)을 낸다."""
    loop = asyncio.get_running_loop()
    started = loop.time()
    remaining = deadline - started
    if remaining <= 0:
        raise TimeoutError
    try:
        answer = await deps.search_copy.search_candidates(copy_id, sent, limit_seconds=remaining)
    except SearchCopyError as error:
        if error.reason is CopyFailureReason.MISSING:
            raise CopyMissing((loop.time() - started) * 1000.0) from None
        # 남은 시간을 다 써서 답을 못 받은 것은 Qdrant에 닿지 못한 것이 아니라 시간 초과다.
        if error.reason is CopyFailureReason.UNREACHABLE and loop.time() >= deadline:
            raise TimeoutError from None
        raise CopyUnavailable(choose_copy_block(error.reason, ())) from None
    return answer, (loop.time() - started) * 1000.0


def _ordered(hits: tuple[CopyHit, ...]) -> tuple[CopyHit, ...]:
    """점수가 높은 차례이고, 점수가 같으면 조각의 UUID 차례다."""
    return tuple(sorted(hits, key=lambda hit: (-hit.score, hit.chunk_id)))


def _fuse(ranked: _Ranked) -> tuple[DiagnosedHit, ...]:
    """두 순위를 RRF로 합쳐 `fused_rank` 순으로 낸다. 점수가 같으면 조각의 UUID 차례다."""
    by_vector = {hit.chunk_id: (rank, hit.score) for rank, hit in enumerate(ranked.by_vector, 1)}
    by_words = {hit.chunk_id: (rank, hit.score) for rank, hit in enumerate(ranked.by_words, 1)}
    scores = {
        chunk_id: sum(
            1.0 / (_RRF_RANK_CONSTANT + side[chunk_id][0])
            for side in (by_vector, by_words)
            if chunk_id in side
        )
        for chunk_id in {*by_vector, *by_words}
    }
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    lines: list[DiagnosedHit] = []
    for fused_rank, chunk_id in enumerate(ordered, 1):
        chunk = ranked.chunks[chunk_id]
        vector_rank, vector_score = by_vector.get(chunk_id, (None, None))
        keyword_rank, keyword_score = by_words.get(chunk_id, (None, None))
        lines.append(
            DiagnosedHit(
                hit=chunk.scored(scores[chunk_id]),
                ordinal=chunk.ordinal,
                vector_rank=vector_rank,
                keyword_rank=keyword_rank,
                fused_rank=fused_rank,
                vector_score=vector_score,
                keyword_score=keyword_score,
            )
        )
    return tuple(lines)
