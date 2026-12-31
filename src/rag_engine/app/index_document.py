"""`index_document` 작업의 유스케이스(명세 "수집 파이프라인과 작업", 티켓 07).

이 문서를 그 그룹이 든 모든 지식베이스의 살아 있는 색인 버전에 맞춘다. 순서는 넷이다.

1. 작업 단위 하나에서 문서가 속한 원천 행을 공유 잠금으로, 이어서 문서 행을 잠근다. 남은
   `pending`을 걷을 지식베이스와 앞 결과를 치울 지식베이스의 행을 한꺼번에 잠근 뒤
   (`_lock_first_step`) 문서를 기다릴 까닭이 없는 지식베이스에 남은 `pending`을
   걷고(`clear_stranded_pending`) 작업 행 조건을 본다. 지워진 문서이거나 지움 표시가 선 원천의
   문서면 거기서 성공으로 끝낸다. 아니면 앞 결과의 색인 상태를 치우고(현재 버전의 것은 지우고 만드는
   중인 버전의 것은 `pending`으로 바꾼다), 세대를 올려 작업 행에 적는다. 그때의 내용 해시와 원본
   경로를 기억한다.
2. 파싱 결과가 없거나, 파싱한 내용 해시가 다르거나, 파서 버전이 바뀌었으면 원본을 파싱해 파싱 결과
   행을 쓰고 문서 상태를 `parsed`로 쓴다. 저장해 둔 파싱 결과를 다시 쓸 때도 색인할 글이 있으면
   문서 상태를 `parsed`로 쓴다.
3. 살아 있는 버전을 대상 버전으로 읽어 버전마다 청킹, 토큰 세기, 임베딩, 키워드 토큰화를 한 뒤, 작업
   단위 하나에서 문서 행을 다시 잠그고 세대를 대조한다. 같으면 그 문서의 그룹이 든 지식베이스 행을
   잠근 뒤에 소속과 살아 있는 버전을 다시 읽고(`lock_targets`), 준비해 둔 버전 가운데 지금도 대상인
   버전에만 그 (문서, 버전)의 옛 조각을 지우고 새 조각과 색인 상태 `indexed`를 쓴다. 준비하지 못한
   대상 버전이 생겼으면 쓰지 않고 이 문서의 대기 작업을 하나 넣는다. 이 한 번의 작업 단위가 문서
   단위 원자 교체(ADR 0008)다.
   그 작업 단위의 앞뒤로 검색 사본을 함께 고친다(`index_copy`). 문서의 사본 잠금을 쥔 채, 표시를
   남기고 새 조각을 사본에 먼저 넣은 뒤 조각 표를 바꾸고, 사본에서 옛 조각을 지우고 표시를 지운다.
   사본이 받지 못해도 작업은 실패하지 않고 남은 표시를 반영 반복이 맞춘다.
   토크나이저 버전만 다른 만드는 중인 버전은 청킹과 임베딩 대신 현재 버전의 조각을 복사하고 키워드만
   다시 만든다(`keyword_copy`). 만드는 중인 버전에 쓰면 같은 작업 단위에서 전환 검사를 부른다.
   저장해 둔 파싱 결과를 그대로 썼으면 이미 맞게 만든 버전은 조각을 다시 만들지 않는다
   (`built_versions`). 그 버전도 대상 버전이지만 쓰지 않는다.
   임베딩 모델을 바꿔 서버가 더는 낼 수 없게 된 현재 버전은, 다른 대상 버전이 있으면 조각을 만들지
   않는다(`unservable_current_ids`). 거기 남은 그 문서의 조각이 지금 내용의 것이 아니면 지운다.
4. 작업을 `succeeded`로 끝낸다. 끝내는 일은 호출한 쪽(작업자)이 한다.

문서에 쓰는 작업 단위는 모두 문서 행을 먼저, 작업 행을 마지막에 잠근다. 작업 행 조건이 어긋나면
(작업 담당 기록의 기한이 끝나 다른 작업자가 가져갔다) `AttemptLostError`를 올려 그 작업 단위를
롤백한다. 세대가 첫째 단계에서 올린 값과 다르면(그사이 수집·삭제나 뒤에 시작한 작업이 세대를 올렸다)
문서에 쓰지 않고 성공으로 끝낸다. 새 상태는 세대를 올린 쪽이 맞춘다. 영구 실패는 예외다. 파싱의 영구
실패와 (셋째 단계에서 이미 알아낸) 임베딩의 영구 실패는 세대가 달라 문서와 색인에 쓰지 않을 때도 그
실패를 작업의 결과로 올리므로 작업은 `failed`로 끝난다(아래).

암호가 걸린 파일(파서가 `encrypted_document`로 알린다)과 색인할 글이 하나도 나오지 않는 파일(공백만
있는 것도 같다)은 실패가 아니라 건너뜀이다. 문서 상태를 `skipped`와 그 사유(`encrypted`,
`no_text`)로 쓰고, 대상 버전마다 그 문서의 옛 조각을 지운 뒤 색인 상태를 `indexed`(조각 0개)로 쓰며,
만드는 중인 버전이면 전환 검사를 부르고, 작업은 `succeeded`로 끝난다(`_record_skipped`). 색인 상태를
`indexed`로 쓰는 것은 건너뜀 문서가 버전 전환을 막지 않게 하려는 것이다(전환 검사의 첫 조건은 모든
색인 상태가 `indexed`나 `failed`다). 사본에서도 사본 잠금을 쥔 채 조각 표를 바꾼 뒤에 그 문서의
조각을 지운다. 오류 코드 `encrypted_document`는 문서, 색인 상태, 작업 행에 더는 쓰이지
않는다.

파싱이 그 밖의 이유로 영구 실패하면 둘째 단계가 문서와 색인에 그 실패를 적고
(`_record_permanent_failure`) 실패를 그대로 올려 작업자가 작업을 재시도 없이 `failed`로 끝낸다.
임베딩이 영구 실패한 버전은 그 버전만
`failed`로 쓰고(`mark_version_failed`) 남은 버전을 끝까지 처리한 뒤 작업을 그 오류 코드로 끝낸다.
일시 실패는 그대로 올리고, 작업자가 `job_failure`로 다시 예약하거나 재시도를 다 썼으면 그쪽에서
끝낸다. 작업 담당 기록 연장은 작업자(`worker/processing.py`)가 이 유스케이스를 돌리는 동안 따로
한다.
"""

import asyncio
import hashlib
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum, auto
from uuid import UUID

from rag_engine.app.built_versions import built_version_ids
from rag_engine.app.copy_report import CopyDeps, CopyReport
from rag_engine.app.create_backup import CreateBackupDeps
from rag_engine.app.eval_judgments import RETRY_DELAY_SECONDS
from rag_engine.app.evaluation_tools import EvaluationTools
from rag_engine.app.index_copy import (
    Inserted,
    NewChunk,
    insert_new_chunks,
    reflect_swapped,
    usable_copies,
)
from rag_engine.app.index_failure import (
    check_building_switches,
    drop_stale_results,
    mark_version_failed,
)
from rag_engine.app.job_attempt import hold_attempt
from rag_engine.app.keyword_copy import read_copy_sources, rebuild_keywords
from rag_engine.app.live_versions import live_index_versions, unservable_current_ids
from rag_engine.app.lock_targets import Exclusive, follow_up, lock_in_order, lock_targets
from rag_engine.app.previous_result import (
    previous_result_knowledge_base_ids,
    previous_result_versions,
)
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.app.stranded_pending import (
    clear_stranded_pending,
    stranded_knowledge_base_ids,
)
from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.connectors import (
    ConnectorBrokenError,
    ConnectorCallBlockedError,
    ConnectorCallTimedOutError,
    ConnectorError,
    ConnectorFailureReason,
    ConnectorUnavailableError,
)
from rag_engine.domain.entities import (
    Block,
    Chunk,
    ChunkDraft,
    Document,
    DocumentContent,
    DocumentStatus,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    Job,
    JobStatus,
    SkipReason,
    Source,
    StoredChunk,
)
from rag_engine.domain.errors import ErrorCode, PermanentFailure, TransientFailure
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.parsing import ParseRunner, ParserVersion
from rag_engine.domain.ports import (
    BlobStore,
    ChunkerFor,
    ConnectorRegistry,
    CopyLocks,
    EmbedderFor,
    IndexMaintenance,
    JobOutcome,
    KeywordTokenizer,
    LockMode,
    RelevanceJudge,
    SearchCopy,
    SearchTimingStore,
    Transaction,
    UnitOfWork,
)

_MS_PER_SECOND = 1000.0


@dataclass(frozen=True, slots=True)
class IndexDocumentDeps:
    """유스케이스가 부르는 포트와 시계. `now`는 시각 칸에 쓸 지금이다. `maintenance`와
    `search_copy`는 이 유스케이스가 아니라 작업자(`process_job`의 정리, 정리 작업과 맞추기 작업,
    반영 반복)가 쓴다."""

    unit_of_work: UnitOfWork
    blob_store: BlobStore
    parse_runner: ParseRunner
    embedder_for: EmbedderFor
    chunker_for: ChunkerFor
    tokenize_keywords: KeywordTokenizer
    now: Callable[[], datetime]
    retry: RetryPolicy
    maintenance: IndexMaintenance
    # 새 조각을 조각 표보다 먼저 넣고 옛 조각을 뒤에 지우는 검색 사본과, 문서마다의 사본 잠금.
    search_copy: SearchCopy
    copy_locks: CopyLocks
    # 가져오는 원천의 문서는 원본을 그 원천의 커넥터로 읽는다. 호출 하나를 기다리는 한도다.
    connectors: ConnectorRegistry
    source_read_timeout_seconds: float
    # 동기화가 읽은 파일의 크기 상한. 수집 API와 같은 값이다.
    max_upload_bytes: int
    # 정리 작업이 쓰는 보관 기간(날수). 지운 문서와 원천, 끝난 동기화 기록에 각각 적용한다.
    deleted_retention_days: int
    sync_record_retention_days: int
    # 검색에 걸린 시간의 표와 그 보관 기간(날수). 정리 작업이 함께 지운다.
    search_timings: SearchTimingStore
    search_timing_retention_days: int
    evaluation_retention_days: int
    # 백업 작업을 만드는 데 쓰는 것. 작업자의 조립만 채우고, 비어 있으면 백업 작업을 처리하지
    # 못한다.
    backup: CreateBackupDeps | None = None
    # 평가 작업을 돌리는 데 쓰는 것. 작업자의 조립만 채우고, 비어 있으면 평가 작업을 처리하지
    # 못한다.
    evaluation: EvaluationTools | None = None
    # 검색 평가의 관련성 판정기. 설치에 판정기의 설정 셋이 모두 있을 때만 작업자의 조립이 채운다.
    # 판정 작업이 부른다.
    judge: RelevanceJudge | None = None
    # 그 판정기의 모델과 지시문의 버전 번호. `judge`와 함께 있거나 함께 없다.
    judge_identity: JudgeIdentity | None = None
    # 일시 실패한 판정 요청을 다시 보내기 전 기다림의 처음 값(초).
    judge_retry_delay_seconds: float = RETRY_DELAY_SECONDS


@dataclass(frozen=True, slots=True)
class IndexTimings:
    """단계별 지연(밀리초). 작업자 로그의 `job_finished`가 싣는다."""

    parse_ms: float
    embedding_ms: float
    write_ms: float


@dataclass(frozen=True, slots=True)
class IndexResult:
    """작업이 끝난 모양과 지연. 세대 대조에 걸려 문서에 쓰지 않았어도 `succeeded`다. 작업의 상태는
    그 작업이 끝난 모양이지 문서의 색인 결과가 아니다."""

    outcome: JobOutcome
    timings: IndexTimings
    # 검색 사본에 반영하며 한 일. 작업자가 로그에 남긴다.
    copies: CopyReport = CopyReport()


@dataclass(frozen=True, slots=True)
class _Claim:
    """첫째 단계가 기억한 값. 둘째와 셋째 단계가 이 값으로 일하고 세대를 대조한다."""

    generation: int
    content_hash: str
    # 가져오는 원천의 문서는 비어 있고, 그때는 그 원천의 커넥터로 원본을 읽는다.
    blob_path: str | None
    mime: str
    group_id: UUID
    source_id: UUID
    key: str
    # 문서를 맡을 때의 상태. 저장해 둔 파싱 결과를 다시 쓸 때 이미 `parsed`면 다시 쓰지 않는다.
    status: DocumentStatus


@dataclass(slots=True)
class IndexTimer:
    """단계별 지연을 쌓는다. 실패로 끝난 시도도 그때까지의 지연을 남기도록 부르는 쪽이 만들어
    건넨다."""

    parse_ms: float = 0.0
    embedding_ms: float = 0.0
    write_ms: float = 0.0

    def timings(self) -> IndexTimings:
        return IndexTimings(self.parse_ms, self.embedding_ms, self.write_ms)

    def result(
        self, failure: ErrorCode | None = None, copies: CopyReport | None = None
    ) -> IndexResult:
        status = JobStatus.SUCCEEDED if failure is None else JobStatus.FAILED
        return IndexResult(
            outcome=JobOutcome(status, failure),
            timings=self.timings(),
            copies=copies or CopyReport(),
        )


class _ContentOrigin(Enum):
    """색인할 파싱 결과가 온 곳."""

    SAVED = auto()  # 저장해 둔 것을 그대로 썼다
    PARSED_NOW = auto()  # 이번 시도가 파싱했다


@dataclass(frozen=True, slots=True)
class _Parsed:
    """색인할 파싱 결과와 그것이 온 곳."""

    content: DocumentContent
    origin: _ContentOrigin


@dataclass(frozen=True, slots=True)
class _Prepared:
    """버전 하나에 쓸 조각의 재료. 청킹이 낸 조각과 그 임베딩, 키워드 글."""

    version: IndexVersion
    drafts: list[ChunkDraft]
    embeddings: list[tuple[float, ...]]
    keyword_texts: list[str]


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * _MS_PER_SECOND


async def index_document(
    deps: IndexDocumentDeps, job: Job, timer: IndexTimer | None = None
) -> IndexResult:
    """`timer`를 주면 예외로 끝난 시도의 지연도 부른 쪽이 그 timer에서 읽는다."""
    timer = timer or IndexTimer()
    claim = await _raise_generation(deps, job)
    if claim is None:
        return timer.result()
    parsed = await _ensure_parsed(deps, job, claim, timer)
    if parsed is None:
        return timer.result()
    if isinstance(parsed, SkipReason):
        return timer.result(copies=await _record_skipped(deps, job, claim, parsed))
    if not _has_text(parsed.content):
        copies = await _record_skipped(deps, job, claim, SkipReason.NO_TEXT)
        return timer.result(copies=copies)
    failure, copies = await _replace_chunks(deps, job, claim, parsed, timer)
    return timer.result(failure, copies)


def _copy_deps(deps: IndexDocumentDeps) -> CopyDeps:
    return CopyDeps(deps.unit_of_work, deps.search_copy, deps.copy_locks, deps.now)


def _has_text(content: DocumentContent) -> bool:
    """색인할 글이 있는가. 공백만 있는 블록은 글로 세지 않는다."""
    return any(block.text.strip() for block in content.blocks)


async def _raise_generation(deps: IndexDocumentDeps, job: Job) -> _Claim | None:
    """첫째 단계. 지워진 문서이거나 지운 원천의 문서면 `None`이다. 잠금 순서(원천 행, 문서 행,
    지식베이스 행, 작업 행)를 지키려고 문서가 속한 원천을 먼저 읽어 공유 잠금으로 잡는다. 문서의
    원천은 바뀌지 않는다."""
    async with deps.unit_of_work.begin() as transaction:
        peeked = await transaction.documents.get(job.index_document_id)
        source = (
            None
            if peeked is None
            else await transaction.catalog.lock_source_shared(peeked.source_id)
        )
        document = await transaction.documents.lock(job.index_document_id)
        target = _indexable(document, source)
        # 잠금 순서는 문서 행, 지식베이스 행, 작업 행이라 작업 행 조건을 보기 전에 잠근다. 지워진
        # 문서의 `pending`도 걷어야 하므로 지움 판정과 따로 문서를 준다.
        stranded, locked = await _lock_first_step(transaction, document, target)
        if document is not None:
            await clear_stranded_pending(transaction, document, stranded)
        previous = (
            [] if target is None else await previous_result_versions(transaction, target, locked)
        )
        await hold_attempt(transaction, job)
        if target is None:
            return None
        document = target
        for version in previous:
            await _forget_previous_result(transaction, document, version, deps.now())
        generation = document.generation + 1
        await transaction.documents.update(
            replace(document, generation=generation, modified_at=deps.now())
        )
        await transaction.jobs.record_raised_generation(job, generation)
        return _Claim(
            generation=generation,
            content_hash=document.content_hash,
            blob_path=document.blob_path,
            mime=document.mime,
            group_id=document.group_id,
            source_id=document.source_id,
            key=document.key,
            status=document.status,
        )


async def _lock_first_step(
    transaction: Transaction, document: Document | None, target: Document | None
) -> tuple[set[UUID], set[UUID]]:
    """첫째 단계가 잠글 지식베이스 행을 ID 순으로 한꺼번에 잠근다. 남은 `pending`을 걷을 곳은
    `FOR UPDATE`이고(버전 행도 잠근다) 앞 결과를 치울 곳은 `FOR SHARE`이며, 겹치면 `FOR UPDATE`다.
    걷을 곳의 버전을 바꾼 뒤에 앞 결과를 치울 곳을 새로 잠그면 다른 작업 단위와 서로를 기다린다
    (qdrant-search 명세 "반영 대기 표시"). (걷을 곳으로 잠근 것, 잠근 것 모두)를 낸다."""
    stranded = (
        set[UUID]()
        if document is None
        else await stranded_knowledge_base_ids(transaction, document)
    )
    modes: dict[UUID, LockMode] = {}
    if target is not None:
        previous = await previous_result_knowledge_base_ids(transaction, target)
        modes = dict.fromkeys(previous, LockMode.SHARE)
    modes.update(dict.fromkeys(stranded, LockMode.UPDATE))
    locked = set(await lock_in_order(transaction, modes))
    stranded &= locked
    if stranded:
        await transaction.catalog.lock_live_index_versions(sorted(stranded))
    return stranded, locked


async def _forget_previous_result(
    transaction: Transaction, document: Document, version: IndexVersion, now: datetime
) -> None:
    """문서를 다시 맡을 때 앞 결과의 색인 상태를 치운다. 만드는 중인 버전은 지우지 않고
    `pending`으로 바꾼다. 지우면 전환 검사가 이 문서를 기다리지 않아, 다시 처리하는 사이에 버전이
    바뀌거나 물러난다."""
    if version.status is not IndexVersionStatus.BUILDING:
        await transaction.index.delete_state(document.id, version.id)
        return
    await transaction.index.save_state(
        IndexState(
            document_id=document.id,
            index_version_id=version.id,
            status=IndexStateStatus.PENDING,
            chunk_count=0,
            built_content_hash=None,
            error_code=None,
            updated_at=now,
        )
    )


def _indexable(document: Document | None, source: Source | None) -> Document | None:
    """색인할 문서면 그 문서를, 지워졌거나 지움 표시가 선 원천의 문서면 `None`을 낸다."""
    if document is None or document.deleted_at is not None or document.purged_at is not None:
        return None
    if source is not None and source.deleted_at is not None:
        return None
    return document


def _as_parsed(document: Document, now: datetime) -> Document:
    """파싱을 마친 문서. 앞 결과가 남긴 오류 코드와 건너뜀 사유를 비운다."""
    return replace(
        document,
        status=DocumentStatus.PARSED,
        error_code=None,
        skip_reason=None,
        modified_at=now,
    )


async def _ensure_parsed(
    deps: IndexDocumentDeps, job: Job, claim: _Claim, timer: IndexTimer
) -> _Parsed | SkipReason | None:
    """둘째 단계. 세대 대조에 걸렸으면 `None`이고, 암호가 걸린 파일이라 건너뛸 것이면 그
    사유다."""
    async with deps.unit_of_work.begin() as transaction:
        saved = await transaction.documents.get_content(job.index_document_id)
    if saved is not None and _is_reusable(
        saved, claim.content_hash, deps.parse_runner.current_version(claim.mime)
    ):
        if claim.status is not DocumentStatus.PARSED and _has_text(saved):
            await _mark_parsed(deps, job, claim)
        return _Parsed(saved, _ContentOrigin.SAVED)
    started = time.perf_counter()
    try:
        content = await _parse_and_save(deps, job, claim)
        if content is None or isinstance(content, SkipReason):
            return content
        return _Parsed(content, _ContentOrigin.PARSED_NOW)
    finally:
        timer.parse_ms += _elapsed_ms(started)


async def _mark_parsed(deps: IndexDocumentDeps, job: Job, claim: _Claim) -> None:
    """저장해 둔 파싱 결과를 다시 쓸 때 문서 상태를 `parsed`로 쓴다. 그러지 않으면 임베딩을 다시
    시도하는 동안 화면이 "대기"를 보이고, 끝내 실패하면 파싱을 마친 문서가 `failed`로 적힌다. 다시
    파싱할 때(`_parse_and_save`)와 같이 세대가 같을 때만 쓴다."""
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(job.index_document_id)
        await hold_attempt(transaction, job)
        if document is not None and document.generation == claim.generation:
            await transaction.documents.update(_as_parsed(document, deps.now()))


async def _read_original(deps: IndexDocumentDeps, claim: _Claim) -> bytes:
    """원본 바이트를 낸다. 파일 저장소에 복사해 둔 문서는 거기서 읽고, 원본 경로가 빈 문서(가져오는
    원천의 문서)는 그 원천의 커넥터로 읽는다. 목록을 받은 뒤에 원천이 바뀐 것(그 키의 파일이 없거나
    크기 상한을 넘거나 내용 해시가 다르다)은 `source_changed`(영구 실패)이고, 원천을 읽을 수 없거나
    한도까지 돌아오지 않거나 커넥터를 만들지 못한 것은 `source_unreadable`(일시 실패)이다. 예외의
    글과 키는 싣지 않는다(원칙 V)."""
    if claim.blob_path is not None:
        return await deps.blob_store.read(claim.blob_path)
    async with deps.unit_of_work.begin() as transaction:
        source = await transaction.catalog.get_source_by_id(claim.source_id)
    if source is None or source.connector is None or source.config is None:
        raise TransientFailure(ErrorCode.SOURCE_UNREADABLE, "원천을 읽을 수 없다")
    try:
        reader = deps.connectors.open_reader(
            source.connector,
            source.config,
            source=source.name,
            timeout_seconds=deps.source_read_timeout_seconds,
        )
        fetched = await reader.fetch(claim.key)
    except ConnectorError as error:
        if error.reason in (ConnectorFailureReason.NOT_FOUND, ConnectorFailureReason.TOO_LARGE):
            raise PermanentFailure(ErrorCode.SOURCE_CHANGED, "원천이 바뀌었다") from None
        raise TransientFailure(ErrorCode.SOURCE_UNREADABLE, "원천을 읽을 수 없다") from None
    except (
        ConnectorUnavailableError,
        ConnectorCallTimedOutError,
        ConnectorCallBlockedError,
        ConnectorBrokenError,
    ):
        raise TransientFailure(ErrorCode.SOURCE_UNREADABLE, "원천을 읽을 수 없다") from None
    if len(fetched.data) > deps.max_upload_bytes:
        # 동기화 뒤에 운영자가 상한을 낮췄을 수 있고, 커넥터가 제 상한을 지킨다는 보장은 없다.
        raise PermanentFailure(ErrorCode.SOURCE_CHANGED, "원천이 바뀌었다")
    digest = await asyncio.to_thread(lambda: hashlib.sha256(fetched.data).hexdigest())
    if digest != claim.content_hash:
        raise PermanentFailure(ErrorCode.SOURCE_CHANGED, "원천이 바뀌었다")
    return fetched.data


async def _parse_and_save(
    deps: IndexDocumentDeps, job: Job, claim: _Claim
) -> DocumentContent | SkipReason | None:
    """원본을 읽어 파싱하고 결과를 쓴다. 어떻게 끝나든 호출한 쪽이 걸린 시간을 `parse_ms`에
    더한다."""
    try:
        data = await _read_original(deps, claim)
    except PermanentFailure as failure:
        await _record_permanent_failure(deps, job, claim, failure)
        raise
    try:
        parsed = await deps.parse_runner.parse(data, claim.mime)
    except PermanentFailure as failure:
        if failure.code is ErrorCode.ENCRYPTED_DOCUMENT:
            return SkipReason.ENCRYPTED
        await _record_permanent_failure(deps, job, claim, failure)
        raise
    content = DocumentContent(
        document_id=job.index_document_id,
        parser_name=parsed.parser_name,
        parser_interface_version=parsed.interface_version,
        parser_library_version=parsed.library_version,
        blocks=parsed.blocks,
        parsed_content_hash=claim.content_hash,
        text_hash=_text_hash(parsed.blocks),
        parsed_at=deps.now(),
    )
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(job.index_document_id)
        await hold_attempt(transaction, job)
        if document is None or document.generation != claim.generation:
            return None
        await transaction.documents.save_content(content)
        await transaction.documents.update(_as_parsed(document, deps.now()))
    return content


async def _record_skipped(
    deps: IndexDocumentDeps, job: Job, claim: _Claim, reason: SkipReason
) -> CopyReport:
    """문서를 건너뜀으로 적고, 조각을 지운 버전의 사본에서도 그 문서의 조각을 지운다. 조각 없이
    성공한 버전은 조각을 갈아 끼운 것으로 본다(`index_copy`)."""
    copy_deps = _copy_deps(deps)
    async with deps.copy_locks.hold(job.index_document_id):
        inserted, numbers = await _write_skipped(deps, job, claim, reason)
        return await reflect_swapped(copy_deps, job.index_document_id, inserted, numbers)


async def _write_skipped(
    deps: IndexDocumentDeps, job: Job, claim: _Claim, reason: SkipReason
) -> tuple[Inserted, dict[UUID, int]]:
    """문서를 건너뜀으로 적는다. 세대가 같을 때만 문서 상태를 `skipped`와 사유로 쓰고, 살아 있는
    버전마다 그 문서의 옛 조각을 지우고 색인 상태 `indexed`(조각 0개)를 쓴다. 옛 조각을 두면 지금
    내용과 다른 글이 검색에 남는다. 만드는 중인 버전이면 전환 검사를 부른다. 세대가 다르면 새 내용을
    맡은 쪽이 문서를 맞추므로 아무것도 건드리지 않는다. 잠금 순서는 `_record_permanent_failure`와
    같다."""
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(job.index_document_id)
        if document is None or document.generation != claim.generation:
            await hold_attempt(transaction, job)
            return Inserted(), {}
        targets = await lock_targets(transaction, claim.group_id, Exclusive.BUILDING)
        await hold_attempt(transaction, job)
        await transaction.documents.update(
            replace(
                document,
                status=DocumentStatus.SKIPPED,
                error_code=None,
                skip_reason=reason,
                modified_at=deps.now(),
            )
        )
        if targets.unreached:
            await follow_up(transaction, document.id, job.request_id, deps.now())
        for version in targets.writable:
            await transaction.index.delete_chunks(document.id, version.id)
            await transaction.index.save_state(
                IndexState(
                    document_id=document.id,
                    index_version_id=version.id,
                    status=IndexStateStatus.INDEXED,
                    chunk_count=0,
                    built_content_hash=document.content_hash,
                    error_code=None,
                    updated_at=deps.now(),
                )
            )
            await transaction.index.delete_reindex_miss(document.id, version.id)
        for version in targets.writable:
            if version.status is IndexVersionStatus.BUILDING:
                await check_version_switch(transaction, version)
        numbers = await _mark_numbers(transaction, document.id, targets.writable)
        return Inserted(copies=await usable_copies(transaction, numbers)), numbers


async def _mark_numbers(
    transaction: Transaction, document_id: UUID, versions: Sequence[IndexVersion]
) -> dict[UUID, int]:
    """조각을 갈아 끼운 버전마다의 반영 대기 표시 번호. 표시가 없는 버전(고친 조각이 없거나 그사이
    물러났다)은 뺀다."""
    numbers: dict[UUID, int] = {}
    for version in versions:
        number = await transaction.index.get_mark_number(document_id, version.id)
        if number is not None:
            numbers[version.id] = number
    return numbers


async def _record_permanent_failure(
    deps: IndexDocumentDeps, job: Job, claim: _Claim, failure: PermanentFailure
) -> None:
    """파일 읽기와 파싱의 영구 실패를 문서와 색인에 적는다. 세대가 같을 때만 문서 상태를 `failed`와
    그 코드로 쓰고, 살아 있는 버전마다 `mark_version_failed`를 부른다(지금 내용의 것이 아닌 조각만
    지우고, `source_changed`는 모두 지운다). 모두 쓴 뒤에 전환 검사를 부른다. 세대가 다르면 새
    내용을 맡은 쪽이 문서를 맞추므로 문서도 조각도 색인 상태도 건드리지 않는다. 호출한 쪽이 실패를
    다시 올려 작업이 재시도 없이 `failed`로 끝난다."""
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(job.index_document_id)
        if document is None or document.generation != claim.generation:
            await hold_attempt(transaction, job)
            return
        # 만드는 중인 버전에 쓰면 전환 검사가 그 지식베이스 행을 `FOR UPDATE`로 잠그므로 만드는 중인
        # 버전이 든 지식베이스는 처음부터 고치는 잠금으로 잡는다. 잠근 뒤에 소속과 버전을 다시
        # 읽는다(`lock_targets`).
        targets = await lock_targets(transaction, claim.group_id, Exclusive.BUILDING)
        await hold_attempt(transaction, job)
        if targets.unreached:
            await follow_up(transaction, document.id, job.request_id, deps.now())
        await transaction.documents.update(
            replace(
                document,
                status=DocumentStatus.FAILED,
                error_code=failure.code,
                skip_reason=None,
                modified_at=deps.now(),
                # 원천이 목록 뒤에 바뀐 것을 알았으므로 다음 동기화가 그 파일을 다시 읽게 비운다.
                change_marker=(
                    None if failure.code is ErrorCode.SOURCE_CHANGED else document.change_marker
                ),
            )
        )
        for version in targets.writable:
            await mark_version_failed(transaction, document, version, failure.code, deps.now())
        await check_building_switches(transaction, targets.writable)


def _is_reusable(saved: DocumentContent, content_hash: str, current: ParserVersion | None) -> bool:
    """저장된 파싱 결과를 다시 쓸 수 있는가. 파싱한 내용이 같고 파서 버전도 같아야 한다."""
    return (
        current is not None
        and saved.parsed_content_hash == content_hash
        and (saved.parser_name, saved.parser_interface_version, saved.parser_library_version)
        == (current.parser_name, current.interface_version, current.library_version)
    )


def _text_hash(blocks: Sequence[Block]) -> str:
    return hashlib.sha256("\n".join(block.text for block in blocks).encode()).hexdigest()


async def _replace_chunks(
    deps: IndexDocumentDeps, job: Job, claim: _Claim, parsed: _Parsed, timer: IndexTimer
) -> tuple[ErrorCode | None, CopyReport]:
    """셋째 단계. 버전마다 재료를 만든 뒤 작업 단위 하나에서 세대를 대조하고 모두 바꾼다. 바꾸기
    전에 새 조각을 검색 사본에 넣고 바꾼 뒤에 옛 조각을 지운다(`index_copy`). 어느
    버전의 임베딩이 영구 실패했으면 그 버전의 계산은 건너뛰고 남은 버전을 이어 가며, 마지막 영구
    실패의 코드를 낸다(작업이 그 코드로 `failed`가 된다). 남은 버전에서 일시 실패가 나면 아무것도
    쓰기 전에 그 예외가 올라가 시도 전체가 일시 실패다. 이미 맞게 만든 버전은 재료를 만들지 않고
    쓰지 않는다."""
    content = parsed.content
    built: set[UUID] = set()
    async with deps.unit_of_work.begin() as transaction:
        versions = await live_index_versions(transaction, claim.group_id)
        unservable = await unservable_current_ids(transaction, claim.group_id, versions)
        if parsed.origin is _ContentOrigin.SAVED:
            built = await built_version_ids(
                transaction,
                job.index_document_id,
                versions,
                claim.content_hash,
                content.parsed_at,
            )
        copies = await read_copy_sources(transaction, versions, job.index_document_id, built)
    started = time.perf_counter()
    prepared: list[_Prepared] = []
    rejected: list[tuple[IndexVersion, ErrorCode]] = []
    try:
        for version in versions:
            if version.id in unservable or version.id in built:
                continue
            try:
                prepared.append(
                    await _prepare(deps, version, content.blocks, copies.get(version.id))
                )
            except PermanentFailure as failure:
                rejected.append((version, failure.code))
    finally:
        timer.embedding_ms += _elapsed_ms(started)
    failure_code = rejected[-1][1] if rejected else None
    building = {
        version.knowledge_base_id
        for version in [material.version for material in prepared] + [v for v, _ in rejected]
        if version.status is IndexVersionStatus.BUILDING and version.knowledge_base_id is not None
    }

    # 새 조각의 UUID는 임베딩을 마친 뒤 짓는다. 사본과 조각 표가 같은 UUID를 쓴다.
    new_chunks = {
        material.version.id: [
            NewChunk(new_id(), vector, keyword_text)
            for vector, keyword_text in zip(
                material.embeddings, material.keyword_texts, strict=True
            )
        ]
        for material in prepared
    }
    copy_deps = _copy_deps(deps)
    # 새로 쓸 버전이 없으면 사본을 고치지 않으므로 잠그지 않는다.
    lock = deps.copy_locks.hold(job.index_document_id) if prepared else nullcontext()
    started = time.perf_counter()
    try:
        async with lock:
            inserted = (
                await insert_new_chunks(copy_deps, job, claim.generation, new_chunks)
                if prepared
                else Inserted()
            )
            failure_code, numbers = await _swap_chunks(
                deps,
                job,
                claim,
                content.parsed_at,
                prepared,
                rejected,
                built,
                building,
                new_chunks,
            )
            reflected = await reflect_swapped(copy_deps, job.index_document_id, inserted, numbers)
    finally:
        timer.write_ms += _elapsed_ms(started)
    return failure_code, inserted.report + reflected


async def _swap_chunks(
    deps: IndexDocumentDeps,
    job: Job,
    claim: _Claim,
    parsed_at: datetime,
    prepared: Sequence[_Prepared],
    rejected: Sequence[tuple[IndexVersion, ErrorCode]],
    built: set[UUID],
    building: set[UUID],
    new_chunks: Mapping[UUID, Sequence[NewChunk]],
) -> tuple[ErrorCode | None, dict[UUID, int]]:
    """작업 단위 하나에서 세대를 대조하고 조각 표를 바꾼다. (작업을 끝낼 실패 코드, 새 조각으로
    갈아 끼운 버전마다의 반영 대기 표시 번호)를 낸다."""
    async with deps.unit_of_work.begin() as transaction:
        document = await transaction.documents.lock(job.index_document_id)
        if document is None or document.generation != claim.generation:
            await hold_attempt(transaction, job)
            return (rejected[-1][1] if rejected else None), {}
        # 잠금 순서는 문서 행, 지식베이스 행, 작업 행이다. 소속 지식베이스를 잠근 뒤에 소속과
        # 버전을 다시 읽어 그룹을 뺐거나 버전이 물러난 곳에는 쓰지 않는다(`lock_targets`).
        # 만드는 중인 버전에 쓰면 전환 검사가 그 행을 `FOR UPDATE`로 잠그므로 그런 지식베이스는
        # 고치는 잠금으로 잡고, 나머지는 함께 읽는 잠금이라 평소의 색인 쓰기끼리는 줄을 서지
        # 않는다.
        targets = await lock_targets(
            transaction, claim.group_id, Exclusive.BUILDING, also_exclusive=building
        )
        await hold_attempt(transaction, job)
        # 잠근 뒤의 값으로 다시 가른다. 그사이 재색인이 시작됐거나 모델 값이 돌아왔을 수 있다.
        unservable = await unservable_current_ids(
            transaction,
            claim.group_id,
            await live_index_versions(transaction, claim.group_id),
        )
        writable: dict[UUID, IndexVersion] = {}
        for version in targets.writable:
            if version.id in unservable:
                await drop_stale_results(transaction, document, version)
            else:
                writable[version.id] = version
        prepared_ids = {material.version.id for material in prepared}
        rejected_ids = {version.id for version, _ in rejected}
        # 건너뛴 버전은 잠근 뒤에도 맞아야 한다.
        kept = await built_version_ids(
            transaction,
            document.id,
            [version for version in writable.values() if version.id in built],
            claim.content_hash,
            parsed_at,
        )
        if targets.unreached or not writable.keys() <= prepared_ids | rejected_ids | kept:
            # 처음 읽을 때는 없었거나 맞게 만들어져 있었는데 지금은 만들어야 하는 버전이 있다.
            # 재료를 준비하지 못한 버전에는 쓰지 않고, 다음 작업이 채우게 이 문서의 대기 작업을
            # 하나 넣는다.
            await follow_up(transaction, document.id, job.request_id, deps.now())
        # 영구 실패한 버전이 그사이 대상에서 빠졌으면(그룹을 뺐거나 버전이 물러났다) 그 실패로
        # 작업을 끝내지 않는다. 쓸 버전 가운데 마지막으로 영구 실패한 버전의 코드만 낸다.
        failure_code = next(
            (code for version, code in reversed(rejected) if version.id in writable), None
        )
        if document.status is not DocumentStatus.PARSED:
            await transaction.documents.update(_as_parsed(document, deps.now()))
        # 새 조각을 만든 버전부터 쓴다. 만드는 중인 버전의 실패는 현재 버전의 지금 내용의
        # 조각을 옮겨 담으므로, 현재 버전을 먼저 새로 써야 옮길 것이 있다. 전환 검사는 모두 쓴
        # 뒤에 부른다.
        written: list[IndexVersion] = []
        for material in prepared:
            target = writable.get(material.version.id)
            if target is None:
                continue
            chunks = [
                Chunk(
                    id=new_chunks[target.id][ordinal].chunk_id,
                    document_id=document.id,
                    index_version_id=target.id,
                    ordinal=ordinal,
                    text=draft.text,
                    token_count=draft.token_count,
                    location=draft.location,
                    embedding=material.embeddings[ordinal],
                    keyword_text=material.keyword_texts[ordinal],
                    source_content_hash=document.content_hash,
                    group_id=document.group_id,
                    updated_at=document.updated_at,
                    effective_date=document.effective_date,
                    access_groups=document.access_groups,
                )
                for ordinal, draft in enumerate(material.drafts)
            ]
            await transaction.index.replace_chunks(document.id, target.id, chunks)
            await transaction.index.save_state(
                IndexState(
                    document_id=document.id,
                    index_version_id=target.id,
                    status=IndexStateStatus.INDEXED,
                    chunk_count=len(chunks),
                    built_content_hash=document.content_hash,
                    error_code=None,
                    updated_at=deps.now(),
                )
            )
            await transaction.index.delete_reindex_miss(document.id, target.id)
            written.append(target)
        for version, code in rejected:
            if version.id in writable:
                target = writable[version.id]
                await mark_version_failed(transaction, document, target, code, deps.now())
                written.append(target)
        for target in written:
            if target.status is IndexVersionStatus.BUILDING:
                await check_version_switch(transaction, target)
        swapped = [target for target in written if target.id not in rejected_ids]
        return failure_code, await _mark_numbers(transaction, document.id, swapped)


async def _prepare(
    deps: IndexDocumentDeps,
    version: IndexVersion,
    blocks: Sequence[Block],
    copied: Sequence[StoredChunk] | None,
) -> _Prepared:
    """버전에 적힌 청킹 설정으로 자르고, 버전에 적힌 끝점·모델·차원으로 임베딩한다. 임베딩과
    키워드에는 청커가 지은 `index_text`를 그대로 쓴다(줄인 절 경로는 토큰 수로 정해져
    `location`만으로는 되짓지 못한다). 현재 버전에서 복사해 올 조각이 있으면(토크나이저 버전만 다른
    만드는 중인 버전) 청킹과 임베딩을 하지 않고 키워드만 다시 만든다."""
    embedder = deps.embedder_for(version)
    if copied is not None:
        material = await rebuild_keywords(embedder, deps.tokenize_keywords, version, copied)
        return _Prepared(version, material.drafts, material.embeddings, material.keyword_texts)
    drafts = await deps.chunker_for(version.chunking.strategy).chunk(
        blocks, version.chunking, embedder
    )
    index_texts = [draft.index_text for draft in drafts]
    embeddings = await embedder.embed(index_texts) if index_texts else []
    keyword_texts = [" ".join(deps.tokenize_keywords(text)) for text in index_texts]
    return _Prepared(version, drafts, embeddings, keyword_texts)
