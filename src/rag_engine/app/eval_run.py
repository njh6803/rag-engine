"""평가 유스케이스: 빠른 실행과 전체 실행(티켓 search-eval 04, 05, 06, 명세 "진단용 검색과 단계",
eval-screen 티켓 02).

질의마다 실제 검색과 같은 준비를 한다. 받은 지식베이스의 현재 버전에 적힌 모델·차원으로 질의를
임베딩하고, 같은 키워드 토크나이저로 토큰을 뽑고, 설정의 후보 수와 `CandidateScan.EXACT`로
`diagnose`를 부른다. `diagnose`는 검색과 같은 코드(`find_candidates.py`)로 검색 사본에 묻고 조각
표에서 확인한다. 사본에 물을 수 없으면 `CopyUnavailable`이고, 바꾸지 않고 올린다. 단계의 순위는 한
번의 결과에서 만든다. 그 앞뒤로 기대 근거의
문서가 바뀌었으면 검색부터 다시 하고, 처음 것을 넣어 세 번까지만 읽는다(`_search_and_read`,
eval-screen 티켓 11). 벡터만은
`vector_rank` 순, 키워드만은 `keyword_rank` 순, 합친 뒤는 `fused_rank`가 후보 수 이하인 줄의 그
순위다. 키워드 토큰이 빈 질의는 키워드만 단계에서 결과가 없는 것으로 센다.

빠른 실행(`run_fast_evaluation`)은 여기까지다. 전체 실행(`run_full_evaluation`)은 합친 뒤의 후보
전부를 실제 검색과 같은 `Reranker` 포트로 채점해 리랭크 뒤 단계를 더한다. 그 순위는 점수 순이고
점수가 같으면 합친 순위 순이며, 리랭커에 보내는 글은 검색과 같이 절 경로를 붙인 글이다. 후보
전부의 점수와 닿았는지는 `QueryOutcome.scored`에 남아 점수 분포의 재료가 된다(빠른 실행은 `None`).

마지막 단계(빠른 실행은 합친 뒤, 전체 실행은 리랭크 뒤)의 상위 10개에 닿은 조각이 없는 질의에는
탈락 지점과 낱말 겹침(`QueryMiss`)을 붙인다(`eval_misses`). 필터가 붙은 질의는
`diagnose`를 `CandidateScan.INDEX`로 한 번 더 불러 색인을 쓰는 탐색의 벡터 후보 수를
센다(`FilterScanProbe`). 정확 스캔도 후보를 채우지 못하는 경우(필터를 지나는 조각이 후보 수보다
적다)는 모자란 것으로 세지 않는다.

검색 유스케이스를 부르지 않고 같은 준비(지식베이스와 현재 버전 읽기, 질의 임베딩)를 이 모듈에서
따로 한다. 검색 유스케이스는 `top_k`로 자른 결과만 돌려주어 단계의 순위를 주지 못하고, 시간
제한은 평가가 재는 것(품질)이 아니다. 질의를 임베딩하는 끝점은 호출하는 쪽이 건넨 `embedder_for`가
정한다. 명령줄 도구는 버전에 적힌 끝점이 아니라 환경의 끝점을 쓴다. 임베딩과 리랭크의 일시 실패와
영구 실패는 바꾸지 않고 올린다. 그 실패를 무엇이라고 알릴지는 부르는 쪽이 정한다.

질의 하나를 재는 길은 `open_evaluator`가 낸 `Evaluator.measure`다. 부르는 쪽은 질의와 질의 사이에
결과를 저장하거나 멈출 수 있다. 그사이에 문서가 다시 파싱되거나 색인될 수 있어, 기대 근거의 문서에서
읽는 쪽 번호와 조각은 질의를 잴 때, 검색 바로 뒤에 읽은 것이다(`_DocumentReads`). 명령줄 도구의
`run` (`run_fast_evaluation`, `run_full_evaluation`)과 `inspect`(`eval_inspect`)가 같은 길을 쓴다.

평가 도중 버전이 전환되면(`is_current`가 거짓) `IndexVersionChanged`를 올린다. 평가는 고정된 색인
하나를 재는 일이라 다시 하지 않는다. 질의의 글과 조각의 글은 보고서에 싣지 않고 식별자와 순위만
싣는다(원칙 V).

LLM 관련성 판정(티켓 search-eval 12)은 마지막 단계(빠른 실행은 합친 뒤, 전체 실행은 리랭크 뒤)의
상위 10개 조각을 본다. 그 조각마다 `QueryOutcome.top`에 `TopPassage`를 싣는다. 판정기에 보낼
글(질의의 글과 리랭커에 보내는 것과 같은 조각의 글)은 메모리에만 들고 `repr`에서 뺀다. 보고서와 판정
파일에는 해시와 식별자만 나간다.
"""

import asyncio
import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.eval_metrics import (
    TOP_K,
    BlockPages,
    DocumentRef,
    QueryScore,
    document_of,
    is_from_expected_document,
    reaches,
    score_query,
)
from rag_engine.app.eval_misses import (
    ChunkRef,
    MissCause,
    classify_miss,
    hit_document,
    reaching_chunks,
    word_overlap,
)
from rag_engine.app.eval_stages import FAST_STAGES, Stage
from rag_engine.app.find_candidates import (
    CopyMissing,
    CopyUnavailable,
    FindDeps,
    find_candidates,
)
from rag_engine.domain.entities import (
    CandidateScan,
    DiagnosedHit,
    Document,
    IndexElements,
    IndexState,
    IndexVersion,
    KnowledgeBase,
    SearchFilter,
    SearchQuery,
)
from rag_engine.domain.eval_set import (
    EvalFilter,
    EvalQuery,
    EvalSet,
    EvidenceItem,
    PageEvidence,
)
from rag_engine.domain.index_text import compose_index_text
from rag_engine.domain.ports import (
    Embedder,
    EmbedderFor,
    KeywordTokenizer,
    Reranker,
    SearchCopy,
    Transaction,
    UnitOfWork,
)
from rag_engine.domain.search_copy import CopyBlock

type Reach = tuple[frozenset[int], ...]


# LLM 판정이 보는 순위의 깊이(명세 "LLM 관련성 판정"). 지표의 가장 깊은 순위(@10)와 같다.
JUDGED_TOP: Final = 10

# 질의 하나의 후보를 Qdrant에 묻는 데 주는 시간(초). 평가는 검색의 시간 제한을 재지 않아, 답이
# 없는 Qdrant에 영원히 매달리지 않을 만큼만 둔다.
_QDRANT_LIMIT_SECONDS: Final = 60.0

_VERSION_CHANGED: Final = "평가하는 사이 색인 버전이 바뀌었다. 평가는 다시 하지 않는다"

# 검색과 쪽 번호·조각 읽기를 한 벌로 읽는 횟수의 상한(처음 것 포함). 그 사이에 문서가 바뀌었으면
# 처음부터 다시 읽는다.
_READ_ATTEMPTS: Final = 3


def sha256_text(text: str) -> str:
    """글의 sha256 16진 소문자 글. 판정 파일의 `query_sha256`과 `text_sha256`이 이 표기다."""
    return hashlib.sha256(text.encode()).hexdigest()


class EvalRunError(Exception):
    """평가를 끝까지 하지 못한 까닭. 메시지는 값이 아니라 까닭만 싣는다."""


class IndexVersionChanged(EvalRunError):
    """평가하는 사이 지식베이스의 현재 색인 버전이 바뀌었다. 부르는 쪽이 다른 실패와 가려
    받는다."""


@dataclass(frozen=True, slots=True)
class EvalRunDeps:
    unit_of_work: UnitOfWork
    embedder_for: EmbedderFor
    tokenize_keywords: KeywordTokenizer
    search_copy: SearchCopy


@dataclass(frozen=True, slots=True)
class ScoredCandidate:
    """리랭크 뒤 순위의 조각 하나. 리랭커가 매긴 점수와 그 조각이 기대 근거에 하나라도 닿았는지다.
    글이나 식별자는 싣지 않는다(원칙 V)."""

    score: float
    reached: bool


@dataclass(frozen=True, slots=True)
class TopPassage:
    """마지막 단계의 상위 10개에 든 조각 하나. `document`와 `ordinal`(문서 안의 조각 순번)이
    보고서가 조각을 가리키는 식별자다. `reached`는 그 조각이 질문의 기대 근거에 하나라도 닿았는지다.
    `query`와 `text`는 판정기에 보내는 글이라 메모리에만 들고 `repr`에는 싣지 않는다(원칙 V)."""

    document: str
    ordinal: int
    reached: bool
    query_sha256: str
    text_sha256: str
    query: str = field(repr=False)
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class QueryMiss:
    """마지막 단계의 상위 10개에 닿은 조각이 없는 질의의 탈락 지점과 낱말 겹침(값이 없으면
    `None`)이다."""

    cause: MissCause
    word_overlap: float | None


@dataclass(frozen=True, slots=True)
class FilterScanProbe:
    """필터가 붙은 질의 하나의 벡터 후보 수. `expected_vectors`는 정확 스캔이 낸 벡터 후보 수와 후보
    수 가운데 작은 값이고, `index_vectors`는 색인을 쓰는 탐색이 낸 벡터 후보 수다. 정확 스캔도
    필터를 지나는 조각이 후보 수보다 적어 후보를 채우지 못한 몫은 `expected_vectors`가 이미 덜어
    낸다."""

    expected_vectors: int
    index_vectors: int

    @property
    def short(self) -> bool:
        return self.index_vectors < self.expected_vectors


@dataclass(frozen=True, slots=True)
class QueryOutcome:
    """질의 하나의 단계별 결과. `reach[단계][i]`는 그 단계에서 순위 `i + 1`인 조각이 닿은 기대
    근거의 번호(질문의 기대 근거 안의 자리) 집합이다. `expected`는 그 질문의 기대 근거 수다.
    `from_expected_document[단계][i]`는 그 조각이 기대 근거의 문서에서 나왔는지다(`reach`와 같은
    순위). `scored`는 전체 실행에서만 있고(빠른 실행은 `None`, 후보가 하나도 없었던 전체 실행은 빈
    튜플), 합친 뒤의 후보 전부를 리랭크 뒤 순위 순으로 담는다. `top`은 마지막 단계의 상위 10개
    조각이고 순위 순이다. `miss`는 마지막 단계에서 놓친 질의에만 있고 `filter_probe`는 필터가 붙은
    질의에만 있다."""

    query_list: str
    evidence_id: str
    expected: int
    reach: dict[Stage, Reach]
    from_expected_document: dict[Stage, tuple[bool, ...]]
    scored: tuple[ScoredCandidate, ...] | None = None
    top: tuple[TopPassage, ...] = ()
    miss: QueryMiss | None = None
    filter_probe: FilterScanProbe | None = None

    def score(self, stage: Stage) -> QueryScore:
        """`stage`의 점수."""
        return score_query(
            self.reach[stage],
            expected=self.expected,
            from_expected_document=self.from_expected_document[stage],
        )


@dataclass(frozen=True, slots=True)
class IndexSummary:
    """평가가 잰 색인. 현재 버전의 요소와 조각 수다."""

    elements: IndexElements
    chunks: int


@dataclass(frozen=True, slots=True)
class EvalRunResult:
    index: IndexSummary
    outcomes: tuple[QueryOutcome, ...]


@dataclass(frozen=True, slots=True)
class EvaluationIndex:
    """평가가 재는 색인 하나: 지식베이스와 평가를 열 때의 현재 버전이다."""

    knowledge_base: KnowledgeBase
    version: IndexVersion


@dataclass(frozen=True, slots=True)
class PreparedQuery:
    """임베딩하고 키워드 토큰을 뽑은 질의. 정확 스캔과 색인 스캔이 같은 벡터를 쓴다."""

    query: EvalQuery
    vector: tuple[float, ...]
    keywords: tuple[str, ...]


async def run_fast_evaluation(
    deps: EvalRunDeps,
    eval_set: EvalSet,
    *,
    knowledge_base_id: UUID,
    source_name: str,
    candidates: int,
) -> EvalRunResult:
    """질의 목록의 모든 질의를 합친 뒤까지 평가한다. `source_name`은 묶음의 문서가 든 원천이고
    `candidates`는 `config.json`의 `search_candidates`다."""
    return await _evaluate(
        deps,
        eval_set,
        knowledge_base_id=knowledge_base_id,
        source_name=source_name,
        candidates=candidates,
        reranker=None,
    )


async def run_full_evaluation(
    deps: EvalRunDeps,
    reranker: Reranker,
    eval_set: EvalSet,
    *,
    knowledge_base_id: UUID,
    source_name: str,
    candidates: int,
) -> EvalRunResult:
    """질의 목록의 모든 질의를 리랭크 뒤까지 평가한다. 합친 뒤의 후보 전부를 실제 검색과 같은
    `Reranker` 포트로 채점한다. 리랭커의 모델은 지식베이스가 아니라 `config.json`의
    `reranker_model`이라, 포트를 지을 때 호출하는 쪽이 정한다."""
    return await _evaluate(
        deps,
        eval_set,
        knowledge_base_id=knowledge_base_id,
        source_name=source_name,
        candidates=candidates,
        reranker=reranker,
    )


@dataclass(frozen=True, slots=True)
class ReadDocument:
    """기대 근거의 문서 하나에서 읽은 것. 조각은 잰 색인 버전의 것이고 순번 순이다."""

    document_id: UUID
    title: str
    chunks: list[ChunkRef]


@dataclass(frozen=True, slots=True)
class _SearchRead:
    """진단용 검색의 줄과 그때 색인에서 읽은 것 한 벌."""

    hits: tuple[DiagnosedHit, ...]
    filter_probe: FilterScanProbe | None
    pages: BlockPages
    documents: dict[DocumentRef, ReadDocument]


@dataclass(frozen=True, slots=True)
class _ChunkStamp:
    """읽어 둔 조각이 아직 맞는지 가리는 값. 하나라도 다르면 다시 읽는다."""

    document_id: UUID
    parsed_at: datetime | None
    state: IndexState | None
    chunk_count: int


@dataclass(slots=True)
class _DocumentReads:
    """기대 근거의 문서에서 읽은 블록의 쪽 번호와 조각을 들어 둔다. 질의마다 문서의 지금 상태를
    보고, 파싱한 때가 같으면 들어 둔 것을 쓴다. 조각은 색인 상태와 조각 수도 같아야 한다. 임베딩이
    일시 실패한 색인은 파싱 결과만 새로 남기고, 다시 시도는 파싱한 때가 그대로인 채 조각만 바꾼다.
    지식베이스에서 그룹을 빼면 색인 상태를 먼저 지우고 조각은 맞추기 작업이 나중에 지우므로, 상태가
    그대로인 채 조각 수만 준다."""

    deps: EvalRunDeps
    version_id: UUID
    _pages: dict[DocumentRef, tuple[tuple[UUID, datetime], dict[int, int | None]]] = field(
        default_factory=dict[DocumentRef, tuple[tuple[UUID, datetime], dict[int, int | None]]]
    )
    _chunks: dict[DocumentRef, tuple[_ChunkStamp, list[ChunkRef]]] = field(
        default_factory=dict[DocumentRef, tuple[_ChunkStamp, list[ChunkRef]]]
    )

    async def pages(self, refs: Iterable[DocumentRef]) -> BlockPages:
        """문서마다 최신 파싱 결과의 블록 쪽 번호. 문서가 없거나 지워졌거나 파싱 결과가 없으면
        그 문서는 들지 않는다."""
        found: dict[DocumentRef, dict[int, int | None]] = {}
        async with self.deps.unit_of_work.begin() as transaction:
            for ref in refs:
                document = await _find_document(transaction, ref)
                if document is None:
                    continue
                parsed_at = await transaction.documents.get_parsed_at(document.id)
                if parsed_at is None:
                    continue
                kept = self._pages.get(ref)
                if kept is None or kept[0] != (document.id, parsed_at):
                    content = await transaction.documents.get_content(document.id)
                    if content is None:
                        continue
                    kept = (
                        (document.id, content.parsed_at),
                        {block.ordinal: block.page for block in content.blocks},
                    )
                    self._pages[ref] = kept
                found[ref] = kept[1]
        return found

    async def documents(self, refs: Iterable[DocumentRef]) -> dict[DocumentRef, ReadDocument]:
        """문서마다 이 버전의 조각. 문서가 없거나 지워졌으면 그 문서는 들지 않는다."""
        found: dict[DocumentRef, ReadDocument] = {}
        async with self.deps.unit_of_work.begin() as transaction:
            for ref in refs:
                document = await _find_document(transaction, ref)
                if document is None:
                    continue
                # 열쇠를 조각보다 먼저 읽는다. 그사이 조각이 바뀌면 다음 질의가 다시 읽는다.
                stamp = await self._stamp(transaction, document)
                kept = self._chunks.get(ref)
                if kept is None or kept[0] != stamp:
                    stored = await transaction.index.list_chunks(document.id, self.version_id)
                    kept = (
                        stamp,
                        [
                            ChunkRef(
                                chunk.ordinal,
                                chunk.text,
                                chunk.location.block_range,
                                chunk.location.section,
                            )
                            for chunk in stored
                        ],
                    )
                    self._chunks[ref] = kept
                found[ref] = ReadDocument(document.id, document.title, kept[1])
        return found

    async def stamps(self, refs: Iterable[DocumentRef]) -> dict[DocumentRef, _ChunkStamp | None]:
        """문서마다 지금의 파싱한 때와 색인 상태. 앞뒤로 견주어, 그 사이에 문서가 다시 파싱되거나
        색인됐는지 본다. 문서가 없거나 지워졌으면 `None`이다."""
        found: dict[DocumentRef, _ChunkStamp | None] = {}
        async with self.deps.unit_of_work.begin() as transaction:
            for ref in refs:
                document = await _find_document(transaction, ref)
                found[ref] = None if document is None else await self._stamp(transaction, document)
        return found

    async def _stamp(self, transaction: Transaction, document: Document) -> _ChunkStamp:
        return _ChunkStamp(
            document.id,
            await transaction.documents.get_parsed_at(document.id),
            await transaction.index.get_state(document.id, self.version_id),
            await transaction.index.count_chunks(document.id, self.version_id),
        )


async def _find_document(transaction: Transaction, ref: DocumentRef) -> Document | None:
    """(원천 이름, 키)의 문서. 없거나 문서나 원천에 지움 표시가 있으면 `None`이다."""
    source_name, key = ref
    source = await transaction.catalog.get_source(source_name)
    if source is None or source.deleted_at is not None:
        return None
    document = await transaction.documents.get_by_key(source.id, key)
    if document is None or document.deleted_at is not None:
        return None
    return document


@dataclass(frozen=True, slots=True)
class RankedQuery:
    """질의 하나의 단계별 순위. `rankings[단계]`는 그 단계의 순위 순으로 늘어선 줄이고, `hits`는
    진단용 검색이 낸 줄 전부(벡터와 키워드 후보의 합집합)다. `scores`는 리랭크 뒤 순위
    (`rankings[Stage.RERANK]`)의 리랭크 점수이고 빠른 실행은 `None`이다."""

    prepared: PreparedQuery
    hits: tuple[DiagnosedHit, ...]
    rankings: dict[Stage, tuple[DiagnosedHit, ...]]
    scores: tuple[float, ...] | None


@dataclass(frozen=True, slots=True)
class Measurement:
    """질의 하나를 잰 결과. `ranked`는 단계마다의 순위와 점수이고, `outcome`은 그 순위가 닿은
    기대 근거와 놓친 질의의 떨어진 곳이다. `documents`는 기대 근거의 문서 가운데 지금 있는 것이고
    `pages`는 쪽으로 적은 기대 근거의 문서의 블록 쪽 번호다."""

    ranked: RankedQuery
    outcome: QueryOutcome
    documents: Mapping[DocumentRef, ReadDocument]
    pages: BlockPages


@dataclass(frozen=True, slots=True)
class Evaluator:
    """평가가 재는 색인 하나에 대해 질의를 하나씩 잰다. `reranker`가 없으면 합친 뒤까지,
    있으면 리랭크 뒤까지가 마지막 단계다."""

    deps: EvalRunDeps
    index: EvaluationIndex
    embedder: Embedder
    reranker: Reranker | None
    candidates: int
    reads: _DocumentReads

    @property
    def last_stage(self) -> Stage:
        return Stage.FUSED if self.reranker is None else Stage.RERANK

    async def measure(self, query_list: str, item: EvidenceItem, query: EvalQuery) -> Measurement:
        """질의 하나를 재고 결과 하나를 낸다. 색인 버전이 바뀌었으면 `IndexVersionChanged`다.
        임베딩과 리랭크의 실패는 그대로 올린다."""
        prepared = await prepare_query(self.deps, self.embedder, query)
        expected = dict.fromkeys(document_of(expectation) for expectation in item.evidence)
        paged = dict.fromkeys(
            document_of(expectation)
            for expectation in item.evidence
            if isinstance(expectation, PageEvidence)
        )
        # 리랭크는 오래 걸릴 수 있어, 색인을 읽는 일(색인을 쓰는 비교 검색, 쪽 번호, 조각)을
        # 그 앞에서 한다.
        read = await self._search_and_read(prepared, expected, paged)
        ranked = await self._rank(prepared, read.hits)
        chunks = {ref: document.chunks for ref, document in read.documents.items()}
        outcome = await self._outcome(
            query_list, item, ranked, read.pages, chunks, read.filter_probe
        )
        return Measurement(ranked, outcome, read.documents, read.pages)

    async def _search_and_read(
        self,
        prepared: PreparedQuery,
        expected: Iterable[DocumentRef],
        paged: Iterable[DocumentRef],
    ) -> _SearchRead:
        """진단용 검색과 색인 읽기를 한 벌로 낸다. 둘은 작업 단위가 달라, 그 사이에 기대 근거의
        문서가 다시 파싱되거나 색인되면 옛 검색 줄에 새 쪽 번호와 조각을 대게 된다. 앞뒤의
        열쇠가 다르면 다시 읽는다. 문서가 쉬지 않고 바뀌면 마지막에 읽은 것을 쓴다."""
        attempt = 1
        while True:
            before = await self.reads.stamps(expected)
            hits = await diagnose(
                self.deps,
                self.index,
                prepared,
                candidates=self.candidates,
                scan=CandidateScan.EXACT,
            )
            read = _SearchRead(
                hits,
                await self._probe_filter(prepared, hits),
                await self.reads.pages(paged),
                await self.reads.documents(expected),
            )
            if attempt == _READ_ATTEMPTS or await self.reads.stamps(expected) == before:
                return read
            attempt += 1

    async def _rank(self, prepared: PreparedQuery, hits: tuple[DiagnosedHit, ...]) -> RankedQuery:
        """진단용 검색의 줄로 단계마다의 순위를 만든다. 리랭커가 있으면 리랭크 뒤를 더한다."""
        rankings = {
            stage: tuple(stage_ranking(hits, stage, prepared.keywords, self.candidates))
            for stage in FAST_STAGES
        }
        scores: tuple[float, ...] | None = None
        if self.reranker is not None:
            ranked = await rerank_candidates(
                self.reranker, prepared.query.query, rankings[Stage.FUSED]
            )
            rankings[Stage.RERANK] = tuple(hit for hit, _ in ranked)
            scores = tuple(score for _, score in ranked)
        return RankedQuery(prepared, hits, rankings, scores)

    async def _outcome(
        self,
        query_list: str,
        item: EvidenceItem,
        ranked: RankedQuery,
        pages: BlockPages,
        chunks: dict[DocumentRef, list[ChunkRef]],
        filter_probe: FilterScanProbe | None,
    ) -> QueryOutcome:
        """순위에서 질의의 결과를 만든다. 마지막 단계에서 놓쳤으면 탈락 지점과 낱말 겹침을
        더한다."""
        reach = {stage: _reach(item, ranking, pages) for stage, ranking in ranked.rankings.items()}
        from_expected_document = {
            stage: tuple(
                is_from_expected_document(item.evidence, hit_document(hit)) for hit in ranking
            )
            for stage, ranking in ranked.rankings.items()
        }
        scored: tuple[ScoredCandidate, ...] | None = None
        if ranked.scores is not None:
            scored = tuple(
                ScoredCandidate(score, bool(reached))
                for score, reached in zip(ranked.scores, reach[Stage.RERANK], strict=True)
            )
        query = ranked.prepared.query
        missed = not any(reach[self.last_stage][:TOP_K])
        miss = (
            await self._analyze_miss(item, query.query, ranked.hits, pages, chunks)
            if missed
            else None
        )
        return QueryOutcome(
            query_list=query_list,
            evidence_id=query.evidence_id,
            expected=len(item.evidence),
            reach=reach,
            from_expected_document=from_expected_document,
            scored=scored,
            top=top_passages(query.query, ranked.rankings[self.last_stage], reach[self.last_stage]),
            miss=miss,
            filter_probe=filter_probe,
        )

    async def _analyze_miss(
        self,
        item: EvidenceItem,
        query: str,
        hits: Sequence[DiagnosedHit],
        pages: BlockPages,
        chunks: dict[DocumentRef, list[ChunkRef]],
    ) -> QueryMiss:
        cause = classify_miss(
            reaching_chunks(item, chunks, pages),
            hits,
            candidates=self.candidates,
            last_stage=self.last_stage,
        )
        # 낱말 겹침도 형태소 분석을 부르므로 스레드에서 돈다.
        overlap = await asyncio.to_thread(word_overlap, item, query, self.deps.tokenize_keywords)
        return QueryMiss(cause, overlap)

    async def _probe_filter(
        self, prepared: PreparedQuery, exact_hits: Sequence[DiagnosedHit]
    ) -> FilterScanProbe | None:
        if not _search_filter(prepared.query.filter).is_active:
            return None
        index_hits = await diagnose(
            self.deps, self.index, prepared, candidates=self.candidates, scan=CandidateScan.INDEX
        )
        return FilterScanProbe(
            expected_vectors=min(self.candidates, _vector_candidates(exact_hits)),
            index_vectors=_vector_candidates(index_hits),
        )


def _vector_candidates(hits: Sequence[DiagnosedHit]) -> int:
    return sum(1 for hit in hits if hit.vector_rank is not None)


async def open_evaluator(
    deps: EvalRunDeps, knowledge_base_id: UUID, *, candidates: int, reranker: Reranker | None
) -> Evaluator:
    """지식베이스의 현재 버전을 읽고 그 버전의 모델로 질의를 임베딩하는 평가자를 만든다."""
    index = await read_evaluation_index(deps, knowledge_base_id)
    return Evaluator(
        deps=deps,
        index=index,
        embedder=deps.embedder_for(index.version),
        reranker=reranker,
        candidates=candidates,
        reads=_DocumentReads(deps, index.version.id),
    )


def find_evidence(eval_set: EvalSet, evidence_id: str) -> EvidenceItem:
    """질문의 기대 근거. 없으면 `EvalRunError`다."""
    for item in eval_set.evidence:
        if item.id == evidence_id:
            return item
    raise EvalRunError(f"질의의 기대 근거 {evidence_id}가 기대 근거 목록에 없다")


async def _evaluate(
    deps: EvalRunDeps,
    eval_set: EvalSet,
    *,
    knowledge_base_id: UUID,
    source_name: str,
    candidates: int,
    reranker: Reranker | None,
) -> EvalRunResult:
    evaluator = await open_evaluator(
        deps, knowledge_base_id, candidates=candidates, reranker=reranker
    )
    version = evaluator.index.version
    summary = IndexSummary(
        elements=version.elements,
        chunks=await _count_chunks(deps, version.id, source_name, eval_set),
    )
    outcomes: list[QueryOutcome] = []
    for query_list in eval_set.query_lists:
        for query in query_list.queries:
            item = find_evidence(eval_set, query.evidence_id)
            measured = await evaluator.measure(query_list.name, item, query)
            outcomes.append(measured.outcome)
    return EvalRunResult(index=summary, outcomes=tuple(outcomes))


async def _count_chunks(
    deps: EvalRunDeps, version_id: UUID, source_name: str, eval_set: EvalSet
) -> int:
    """묶음의 문서가 이 버전에 가진 조각 수. 보고서의 색인 칸에 싣는다."""
    async with deps.unit_of_work.begin() as transaction:
        chunks = 0
        for listed in eval_set.documents:
            document = await _find_document(transaction, (source_name, listed.key))
            if document is not None:
                chunks += await transaction.index.count_chunks(document.id, version_id)
    return chunks


def top_passages(
    query: str, ranked: Sequence[DiagnosedHit], reach: Reach
) -> tuple[TopPassage, ...]:
    """마지막 단계의 상위 `JUDGED_TOP`개. 판정기에 보내는 글은 리랭커에 보내는 글과 같다."""
    query_hash = sha256_text(query)
    passages: list[TopPassage] = []
    for hit, reached in zip(ranked[:JUDGED_TOP], reach[:JUDGED_TOP], strict=True):
        text = compose_index_text(hit.hit.location.section, hit.hit.text)
        passages.append(
            TopPassage(
                document=hit.hit.key,
                ordinal=hit.ordinal,
                reached=bool(reached),
                query_sha256=query_hash,
                text_sha256=sha256_text(text),
                query=query,
                text=text,
            )
        )
    return tuple(passages)


async def prepare_query(deps: EvalRunDeps, embedder: Embedder, query: EvalQuery) -> PreparedQuery:
    """질의를 현재 버전의 모델로 임베딩하고 키워드 토큰을 뽑는다. 토큰화는 CPU를 써서 운영
    검색처럼 스레드로 넘긴다."""
    (vector,) = await embedder.embed([query.query])
    keywords = await asyncio.to_thread(deps.tokenize_keywords, query.query)
    return PreparedQuery(query, vector, tuple(keywords))


async def diagnose(
    deps: EvalRunDeps,
    index: EvaluationIndex,
    prepared: PreparedQuery,
    *,
    candidates: int,
    scan: CandidateScan,
) -> tuple[DiagnosedHit, ...]:
    """진단용 검색을 한 번 부른다. 버전이 그사이 전환되었으면 `IndexVersionChanged`, 검색 사본에
    물을 수 없으면 `CopyUnavailable`이다. Qdrant가 `_QDRANT_LIMIT_SECONDS` 안에 답하지 않은 것도
    닿지 못한 것으로 친다."""
    try:
        diagnosis = await find_candidates(
            FindDeps(deps.unit_of_work, deps.search_copy),
            SearchQuery(
                knowledge_base_id=index.knowledge_base.id,
                index_version_id=index.version.id,
                dimensions=index.version.embedding_dimensions,
                vector=prepared.vector,
                keywords=prepared.keywords,
                candidates=candidates,
                filter=_search_filter(prepared.query.filter),
            ),
            scan=scan,
            deadline=asyncio.get_running_loop().time() + _QDRANT_LIMIT_SECONDS,
        )
    except CopyMissing:
        # 버전이 바뀌면 물러난 버전의 컬렉션을 지운다. 그 때문에 없는 것이면 버전이 바뀐 것이다.
        now = await read_evaluation_index(deps, index.knowledge_base.id)
        if now.version.id == index.version.id:
            raise
        raise IndexVersionChanged(_VERSION_CHANGED) from None
    except TimeoutError:
        raise CopyUnavailable(CopyBlock.UNREACHABLE) from None
    if not diagnosis.is_current:
        raise IndexVersionChanged(_VERSION_CHANGED)
    return diagnosis.hits


async def rerank_candidates(
    reranker: Reranker, query: str, fused: Sequence[DiagnosedHit]
) -> list[tuple[DiagnosedHit, float]]:
    """합친 뒤의 후보 전부를 리랭크한다. 후보가 없으면 리랭커를 부르지 않는다. 실패는 그대로
    올린다. 점수를 조용히 비우지 않는다."""
    if not fused:
        return []
    return rerank_ranking(fused, await reranker.rerank(query, rerank_texts(fused)))


async def read_evaluation_index(deps: EvalRunDeps, knowledge_base_id: UUID) -> EvaluationIndex:
    """지식베이스와 그 현재 버전을 읽는다. 버전이 없으면 색인되지 않은 것이다."""
    async with deps.unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        knowledge_base = await catalog.get_knowledge_base_by_id(knowledge_base_id)
        current_id = None if knowledge_base is None else knowledge_base.current_index_version_id
        version = None if current_id is None else await catalog.get_index_version(current_id)
    if knowledge_base is None or version is None:
        raise EvalRunError("지식베이스의 현재 버전이 없다")
    return EvaluationIndex(knowledge_base=knowledge_base, version=version)


def _search_filter(value: EvalFilter | None) -> SearchFilter:
    """그룹 필터는 이 묶음 버전이 거부하므로(`validate`) 옮기지 않는다."""
    if value is None:
        return SearchFilter()
    return SearchFilter(
        group_ids=None, updated_after=value.updated_after, updated_before=value.updated_before
    )


def stage_ranking(
    hits: Sequence[DiagnosedHit], stage: Stage, keywords: Sequence[str], candidates: int
) -> list[DiagnosedHit]:
    """단계의 순위 순으로 늘어선 줄. 합친 뒤는 `fused_rank`가 후보 수 이하인 줄만이다. 리랭크
    뒤는 점수가 있어야 만들 수 있어 `rerank_ranking`이 만든다."""
    if stage is Stage.RERANK:
        raise ValueError("리랭크 뒤 순위는 점수가 필요해 rerank_ranking이 만든다")
    if stage is Stage.VECTOR:
        vector = [hit for hit in hits if hit.vector_rank is not None]
        return sorted(vector, key=lambda hit: hit.vector_rank or 0)
    if stage is Stage.KEYWORD:
        if not keywords:
            return []
        keyword = [hit for hit in hits if hit.keyword_rank is not None]
        return sorted(keyword, key=lambda hit: hit.keyword_rank or 0)
    fused = [hit for hit in hits if hit.fused_rank <= candidates]
    return sorted(fused, key=lambda hit: hit.fused_rank)


def rerank_texts(hits: Sequence[DiagnosedHit]) -> list[str]:
    """리랭커에 보내는 글. 검색(`app/search.py`의 `_rerank`)과 같이 절 경로를 온전히 붙인 글이다."""
    return [compose_index_text(hit.hit.location.section, hit.hit.text) for hit in hits]


def rerank_ranking(
    fused: Sequence[DiagnosedHit], scores: Sequence[float]
) -> list[tuple[DiagnosedHit, float]]:
    """합친 뒤의 줄을 리랭크 점수가 큰 순서로 늘어놓는다. 점수가 같으면 합친 순위 순이다(명세
    "진단용 검색과 단계"). `scores`는 `fused`의 줄마다 하나다."""
    if len(scores) != len(fused):
        raise ValueError(f"점수 {len(scores)}개가 줄 {len(fused)}개와 맞지 않는다")
    return sorted(zip(fused, scores, strict=True), key=lambda pair: (-pair[1], pair[0].fused_rank))


def chunk_reach(item: EvidenceItem, hit: DiagnosedHit, pages: BlockPages) -> frozenset[int]:
    """조각 하나가 닿은 기대 근거의 번호(질문의 기대 근거 안의 자리) 집합."""
    document = hit_document(hit)
    return frozenset(
        number
        for number, expectation in enumerate(item.evidence)
        if reaches(expectation, document, hit.hit.text, hit.hit.location.block_range, pages)
    )


def _reach(item: EvidenceItem, ranked: Sequence[DiagnosedHit], pages: BlockPages) -> Reach:
    return tuple(chunk_reach(item, hit, pages) for hit in ranked)
