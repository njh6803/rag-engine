"""포트. `typing.Protocol`이고 `app`의 유스케이스는 이 모양만 부른다(ADR 0007, 명세 "포트 열셋과 그
값").

작업 단위 안에서 얻는 포트는 `Catalog`, `DocumentStore`, `VectorIndex`, `JobQueue`,
`SyncRecordStore`, `OperatorStore`, `BackupScheduleStore`, `EvaluationSetStore`,
`EvaluationQueryStore`, `EvaluationRunStore` 열뿐이고 한 연결의 한 트랜잭션을 공유한다.
나머지는 트랜잭션 밖에서 부른다.
서드파티 예외는 어댑터가 `domain`의 영구·일시 실패 예외(`rag_engine.domain.errors`)로 바꿔 올리고
메시지는 옮기지 않는다.

동기화 기록은 취소 표시와 진행의 수를 `SyncRecordStore`가 따로 쓴다. 운영자의 취소 요청은 표시만
적고(`request_cancel`), 돌고 있는 작업자는 5초에 한 번 쓰는 진행(`write_progress`)이 돌려주는 값으로
표시를 본다(admin 명세 "동기화 취소", "동기화의 진행").

`Parser`는 플러그인 자리라 인터페이스 버전과 함께 `rag_engine.domain.parsing`에 있고, `Connector`도
같은 까닭으로 `rag_engine.domain.connectors`에 있다. `Transform`의 Protocol은 db-source가
만든다(변환 인터페이스는 db-source로 넘어갔다. ADR 0021 "이번에 짓지 않는 것").
"""

import threading
from collections.abc import (
    AsyncIterator,
    Callable,
    Collection,
    Generator,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Protocol
from uuid import UUID

from rag_engine.domain.backup_restore import BlobUsage, DatabaseState, RestoreTouched
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFailureDetail,
    BackupFailureRecord,
    BackupHeader,
    BackupStem,
    FailurePlacement,
    MemberDigest,
)
from rag_engine.domain.connectors import (
    Connector,
    FolderListing,
    FolderLocation,
    FolderTarget,
    SourceReader,
)
from rag_engine.domain.diag_activity import JobQueueReport, LoginEventsReport, SearchLatencyReport
from rag_engine.domain.diag_bundles import (
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleVia,
    DiagBundleWritten,
)
from rag_engine.domain.diag_sources import SourceSnapshot
from rag_engine.domain.entities import (
    Block,
    CandidateScan,
    Chunk,
    ChunkCheck,
    ChunkDraft,
    ChunkingConfig,
    ChunkListing,
    ChunkSummary,
    ConfirmedChunks,
    Document,
    DocumentContent,
    DocumentCounts,
    DocumentQuery,
    FailedDocumentTally,
    FailureTally,
    FailureTotals,
    Group,
    GroupUsage,
    IndexElements,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    Job,
    JobKind,
    JobStatus,
    JsonValue,
    KnowledgeBase,
    OverallStatus,
    ReindexMisses,
    ReindexOutcome,
    SearchCandidates,
    SearchDiagnosis,
    SearchLatency,
    SearchQuery,
    SearchTiming,
    Source,
    StoredChunk,
    SyncRecord,
    Token,
)
from rag_engine.domain.errors import CopyFailureReason, ErrorCode, JudgeFailureCategory
from rag_engine.domain.evaluation_judgments import (
    JudgeIdentity,
    JudgmentCandidate,
    JudgmentStatus,
    JudgmentTally,
)
from rag_engine.domain.evaluation_queries import EvaluationQuery, QueryFilter, QueryStyle
from rag_engine.domain.evaluation_runs import (
    DeletionImpact,
    EvaluationRun,
    QueryResult,
    QueueCounts,
    RerankScope,
    RunFilter,
    RunHit,
    RunMetrics,
    RunOwner,
    RunPair,
    RunQuery,
    RunQueryFilter,
    RunSettings,
    RunStatus,
    ScoredQuery,
    Starter,
    TrendRun,
)
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.evaluation_scores import MissCause
from rag_engine.domain.evaluation_sets import EvaluationSet
from rag_engine.domain.evidence_check import (
    DocumentText,
    EvidenceDocument,
    LocationCheck,
    StoredEvidence,
)
from rag_engine.domain.operators import (
    LoginClaims,
    LoginEvent,
    LoginSession,
    OperatorAccount,
    PasswordLink,
    RefreshTarget,
    SigningKey,
)
from rag_engine.domain.search_copy import (
    CopyCandidates,
    CopyChunk,
    CopyChunkValues,
    CopyMark,
    CopyQuery,
    CopyStoreProbe,
    CopyTarget,
    CopyVersionReport,
    DocumentCopyMark,
)
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult

# 지식베이스의 임베딩 모델, 차원, 청킹 설정에서 색인 버전의 요소 넷을 계산한다. 청킹 해시와
# 토크나이저 버전이 문장 분리기와 키워드 토크나이저의 버전을 읽으므로 구현은 `adapters`에 있다.
type ComputeIndexElements = Callable[[str, int, ChunkingConfig], IndexElements]

# 글에서 키워드 토큰을 뽑는다(명세 "키워드 토큰"). 조각과 질의가 같은 함수를 지나야 같은 토큰을
# 낸다. 형태소 분석기는 `adapters`에 있어 `app`은 이 모양으로만 부른다.
type KeywordTokenizer = Callable[[str], list[str]]

# 평가 세트의 질의 글에서 문체(문장형, 키워드형)를 추정한다(eval-screen 명세 "평가 세트"). 형태소
# 분석기는 `adapters`에 있다.
type QueryStyleEstimator = Callable[[str], QueryStyle]

# 색인 버전에 적힌 끝점·모델·차원으로 임베딩하는 자를 낸다(명세 "수집 파이프라인과 작업" 셋째 단계).
# 같은 버전은 같은 자를 돌려써 끝점 확인(`/info`)을 한 번만 한다. 구현은 `adapters`에 있다.
type EmbedderFor = Callable[[IndexVersion], Embedder]

# 임베더를 내는 함수를 감싸 다른 임베더를 내는 함수를 낸다. 작업자의 조립이 걸이로 받고, 평가
# 도구가 추론 기록을 끼울 때 쓴다(명세 search-eval "추론 기록"). 작업자는 무엇을 감싸는지 모른다.
type EmbedderWrapper = Callable[[EmbedderFor], EmbedderFor]

# 청킹 전략의 이름으로 청커를 고른다.
type ChunkerFor = Callable[[str], Chunker]

# 지식베이스 설정의 리랭커 끝점·모델로 리랭커를 낸다. 리랭커가 없는 지식베이스는 `None`이다. 같은
# 설정은 같은 자를 돌려써 끝점 확인(`/info`)을 한 번만 한다. 구현은 `adapters`에 있다.
type RerankerFor = Callable[[KnowledgeBase], Reranker | None]


class LockMode(StrEnum):
    """지식베이스 행의 잠금(명세 잠금 규칙). 재색인 시작·삭제·버전 전환은 `UPDATE`이고, 수집은
    문서가 드는 지식베이스를 `SHARE`로, 그룹이 바뀌어 문서가 빠지는 지식베이스를 `UPDATE`로
    잠근다."""

    SHARE = "share"
    UPDATE = "update"


class TokenMeter(Protocol):
    """모델이 글을 읽는 토큰을 세는 자. 청킹은 상한 안인지 가리는 데만 쓴다. `Embedder`가 이 모양을
    채우고, 청킹 시험에서는 글자 수로 세는 가짜를 끼운다."""

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        """글마다 토큰 수를 입력 순서대로 낸다(특수 토큰은 뺀다)."""
        ...

    async def special_token_count(self) -> int:
        """글 하나를 임베딩할 때 모델이 앞뒤에 붙이는 특수 토큰의 수."""
        ...

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        """글의 토큰마다 글자 인덱스의 [처음, 끝) 구간을 낸다(특수 토큰은 뺀다)."""
        ...


class Chunker(Protocol):
    """청킹 전략. 교체 경계가 아니라 층을 위한 포트다. 결정적이라 시험은 실제 전략으로 한다."""

    async def chunk(
        self, blocks: Sequence[Block], config: ChunkingConfig, tokens: TokenMeter
    ) -> list[ChunkDraft]: ...


class Embedder(TokenMeter, Protocol):
    """임베딩 서버의 경계. 끝점 하나, 모델 하나다. 토큰 세기는 이 포트에 맡긴다."""

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]: ...


class Reranker(Protocol):
    """리랭커의 경계. 글마다 점수를 입력 순서대로 낸다."""

    async def rerank(self, query: str, texts: Sequence[str]) -> list[float]: ...


class RelevanceJudge(Protocol):
    """검색 평가의 관련성 판정기(ADR 0019). 질문과 조각의 글을 받아 관련 있으면 참을 낸다. 판정기는
    트랜잭션 밖에서 부른다. 다시 해 볼 만한 실패(연결 실패, 요청 한도, 서버 오류)는
    `TransientFailure`로, 그 밖의 실패(인증 실패, 읽을 수 없는 응답)는 `PermanentFailure`로
    올린다. 실패의 메시지에는 서드파티 예외와 서버가 보낸 오류의 글을 옮기지 않는다(질문과 조각의
    글이 들 수 있다. 원칙 V)."""

    async def judge(self, query: str, text: str) -> bool: ...


class BlobStore(Protocol):
    """원본의 파일 저장소. 키는 `blobs/<문서 UUID>/<원본 UUID>`다. 입출력 오류는 일시 실패다."""

    async def write(self, key: str, data: bytes) -> None: ...

    async def read(self, key: str) -> bytes: ...

    async def delete(self, key: str) -> None: ...

    async def list_written_before(self, cutoff: datetime) -> list[str]:
        """원본의 키(`blobs/…`) 가운데 쓴 시각이 `cutoff`보다 앞서는 것을 낸다. 원본 폴더 밖의
        파일(서버 폴더와 데이터 폴더의 다른 파일)은 열거하지 않는다. 정리 작업이 어느 문서도
        가리키지 않는 원본을 찾는 데 쓴다."""
        ...


class Catalog(Protocol):
    """원천, 그룹, 지식베이스(그룹과의 다대다 포함), 색인 버전 레코드. 작업 단위 안에서 얻는다."""

    async def add_source(self, source: Source) -> None:
        """같은 이름의 원천이 이미 있으면 아무것도 하지 않는다(`migrate`가 겹쳐 돌아도 멱등이다)."""
        ...

    async def create_source(self, source: Source) -> None:
        """같은 이름의 원천이 있으면(지운 원천 포함) `SourceAlreadyExistsError`를 올린다. 이름이
        겹친 두 요청이 동시에 오면 나중에 넣는 쪽이 먼저 넣은 쪽의 커밋을 기다린 뒤 판정하므로
        하나만 만들어진다(이름의 유일 제약이 판정한다)."""
        ...

    async def lock_source_folders(self) -> None:
        """폴더를 정하는 요청(원천 만들기, 폴더 고치기)끼리 차례로 지나게 하는 트랜잭션 수준
        자문 잠금을 잡는다. 겹침 확인 앞에서 맨 먼저 부르고, 작업 단위가 끝나면 풀린다."""
        ...

    async def update_pull_source(
        self,
        source_id: UUID,
        *,
        config: Mapping[str, JsonValue] | None,
        exclude_patterns: Sequence[str] | None,
    ) -> None:
        """가져오는 원천의 `config`와 `exclude_patterns` 가운데 `None`이 아닌 칸만 바꾼다. 다른
        칸은 읽어 둔 값으로 다시 쓰지 않으므로, 같은 원천을 동시에 바꾸는 다른 요청(일시 중지 등)이
        커밋한 칸을 되돌리지 않는다. 이름, 갈래, 커넥터, 그룹은 바꾸지 않는다."""
        ...

    async def set_source_group(self, source_id: UUID, group_id: UUID) -> None:
        """가져오는 원천의 `group_id` 칸만 바꾼다. 원천의 문서는 그대로이고, 옮기는 일은 그룹 옮기기
        작업(`move_source_group`)이 한다."""
        ...

    async def set_source_paused(self, source_id: UUID, *, paused: bool) -> None:
        """가져오는 원천의 `paused` 칸만 바꾼다. 다른 칸은 건드리지 않는다."""
        ...

    async def set_source_schedule(self, source_id: UUID, schedule: str | None) -> None:
        """가져오는 원천의 `schedule` 칸만 바꾼다. `None`이면 일정을 없앤다. 다음 실행 시각은
        `set_next_run_at`이 따로 쓴다."""
        ...

    async def set_next_run_at(self, source_id: UUID, next_run_at: datetime | None) -> None:
        """가져오는 원천의 `next_run_at` 칸만 바꾼다. `None`이면 비운다."""
        ...

    async def lock_source(self, source_id: UUID) -> Source | None:
        """그 원천의 행을 `FOR NO KEY UPDATE`로 잠그고 잠근 뒤의 값을 낸다. 일정, 일시 중지, 다음
        실행 시각을 읽고 고치는 요청이 서로의 칸을 되돌리지 않게 차례로 지나게 한다. 다른 연결이
        잡고 있으면 풀릴 때까지 기다린다. 외래 키 확인이 거는 `FOR KEY SHARE`와는 부딪치지
        않으므로, 그 원천에 작업이나 기록을 넣는 요청은 막지 않는다."""
        ...

    async def lock_source_shared(self, source_id: UUID) -> Source | None:
        """그 원천의 행을 `FOR SHARE`로 잠그고 잠근 뒤의 값을 낸다. 문서를 넣거나 옮기는
        작업 단위(수집 API, 동기화, 원천 삭제 작업, 색인 작업의 첫째 단계)가 맨 먼저 부르고 지움
        표시를 본다. 여럿이 함께 잡을 수 있고, `lock_source`와 지움 표시를 쓰는 갱신은 이 잠금이
        풀리기를 기다린다. 그래서 지움 표시가 선 뒤에 그 원천의 문서를 새로 넣는 작업 단위는
        없다(잠금 순서는 원천 행, 문서 행, 지식베이스 행, 작업 행이다)."""
        ...

    async def mark_source_deleted(self, source_id: UUID, deleted_at: datetime) -> None:
        """원천 행에 지움 표시를 쓰고 다음 실행 시각을 비운다. 다른 칸은 건드리지 않는다. 부르기
        전에 `lock_source`로 잠근다."""
        ...

    async def mark_source_restored(self, source_id: UUID, next_run_at: datetime | None) -> None:
        """원천 행의 지움 표시를 걷고 다음 실행 시각을 `next_run_at`으로 쓴다. 다른 칸은 건드리지
        않는다. 부르기 전에 `lock_source`로 잠근다."""
        ...

    async def lock_due_sources(self, now: datetime) -> list[Source]:
        """다음 실행 시각이 `now` 이전이거나 같고 일시 중지도 지움 표시도 없는 가져오는 원천의 행을
        `FOR NO KEY UPDATE SKIP LOCKED`로 잠가 낸다. 다른 연결이 잡은 행은 기다리지 않고
        건너뛰므로, 작업자를 여럿 띄워도 같은 원천을 두 연결이 함께 잡지 않고, 일정을 고치는
        요청이 잡은 원천은 이번 확인에서 건너뛴다. 다음 실행 시각과 식별자 순이다."""
        ...

    async def get_source(self, name: str) -> Source | None: ...

    async def list_sources(self) -> list[Source]:
        """지운 원천까지 모두 만든 시각 순으로 낸다. 같은 시각이면 ID 순이다."""
        ...

    async def add_group(self, group: Group) -> None:
        """같은 이름의 그룹이 이미 있으면 아무것도 하지 않는다."""
        ...

    async def get_group(self, name: str) -> Group | None: ...

    async def get_default_group(self) -> Group | None:
        """ "기본" 표시가 선 그룹을 낸다. 이름이 아니라 표시로 찾으므로 이름을 고친 뒤에도 같은
        그룹이 나온다. 없으면 `None`이다."""
        ...

    async def create_group(self, group: Group) -> None:
        """그룹을 더한다. 같은 이름의 그룹이 이미 있으면 `GroupNameTakenError`를 올린다."""
        ...

    async def update_group(self, group_id: UUID, name: str, description: str) -> None:
        """그룹의 이름과 설명을 쓴다. 다른 그룹이 그 이름을 쓰면 `GroupNameTakenError`를 올린다.
        부르기 전에 `lock_group`을 `LockMode.UPDATE`로 잡는다."""
        ...

    async def lock_group(self, group_id: UUID, mode: LockMode) -> Group | None:
        """그 그룹의 행을 잠그고 잠근 뒤의 값을 낸다(`LockMode.UPDATE`는 고치는 잠금, `SHARE`는
        함께 읽는 잠금). 없으면 `None`이다. 그룹을 지우는 작업 단위는 고치는 잠금으로, 그 그룹에
        문서나 원천을 넣는 작업 단위는 함께 읽는 잠금으로 잡는다. 잠금 순서는 원천 행, 그룹 행, 문서
        행, 지식베이스 행, 작업 행이다."""
        ...

    async def delete_group(self, group_id: UUID) -> None:
        """그룹의 지식베이스 소속을 지우고 그룹 행을 지운다. 부르기 전에 `lock_group`을
        `LockMode.UPDATE`로 잡고 비어 있음을 확인한다."""
        ...

    async def list_group_usages(self) -> list[GroupUsage]:
        """모든 그룹을 이름 순으로 그 그룹에 걸린 수와 함께 낸다."""
        ...

    async def get_group_usage(self, group_id: UUID) -> GroupUsage | None:
        """그룹 하나를 그 그룹에 걸린 수와 함께 낸다. 없으면 `None`이다."""
        ...

    async def get_source_by_id(self, source_id: UUID) -> Source | None: ...

    async def get_group_by_id(self, group_id: UUID) -> Group | None: ...

    async def add_knowledge_base(self, knowledge_base: KnowledgeBase) -> None:
        """같은 이름의 지식베이스가 이미 있으면 아무것도 하지 않는다."""
        ...

    async def create_knowledge_base(self, knowledge_base: KnowledgeBase) -> None:
        """운영자가 만든 지식베이스를 더한다. 같은 이름이 이미 있으면 `add_knowledge_base`와 달리
        조용히 넘기지 않고 `KnowledgeBaseNameTakenError`를 올린다."""
        ...

    async def update_knowledge_base(self, knowledge_base: KnowledgeBase) -> None:
        """현재 버전 참조를 뺀 이름과 설정을 고친다. 현재 버전 참조는 `switch_current_version`의
        몫이다. 다른 지식베이스가 쓰는 이름으로 고치면 `KnowledgeBaseNameTakenError`를 올린다.
        부르기 전에 `lock_knowledge_bases`로 그 행을 `LockMode.UPDATE`로 잡는다."""
        ...

    async def add_group_to_knowledge_base(self, knowledge_base_id: UUID, group_id: UUID) -> None:
        """이미 들어 있으면 아무것도 하지 않는다."""
        ...

    async def remove_group_from_knowledge_base(
        self, knowledge_base_id: UUID, group_id: UUID
    ) -> None:
        """소속을 지운다. 들어 있지 않으면 아무것도 하지 않는다. 부르기 전에
        `lock_knowledge_bases`로 그 지식베이스 행을 `LockMode.UPDATE`로 잡는다."""
        ...

    async def delete_knowledge_base(self, knowledge_base_id: UUID, now: datetime) -> None:
        """지식베이스의 소속을 모두 지우고, 그 색인 버전들을 주인 없는 버전으로 돌린 뒤(지식베이스를
        가리키는 칸을 비우고 상태를 `retired`로, 물러난 때가 없으면 `now`로 적는다) 지식베이스 행을
        지운다. 그 버전들의 `reindex_misses` 줄과 반영 대기 표시도 지운다. 색인 상태는 부르기 전에
        `delete_states_of_version`으로 지운다. 부르기 전에 `lock_knowledge_bases`로 그 행을
        `LockMode.UPDATE`로 잡는다."""
        ...

    async def has_ownerless_index_version(self) -> bool:
        """주인 없는 버전이 하나라도 있는지 본다(정리 작업이 맞추기 작업을 넣을지 정한다)."""
        ...

    async def get_knowledge_base(self, name: str) -> KnowledgeBase | None: ...

    async def get_default_knowledge_base(self) -> KnowledgeBase | None:
        """ "기본" 표시가 선 지식베이스를 낸다. 행을 잠그지 않는다. 없으면 `None`이다."""
        ...

    async def lock_knowledge_base_settings(self) -> None:
        """지식베이스의 설정을 설치의 값으로 맞추는 작업 단위끼리 차례를 정하는 어드바이저리 잠금을
        이 트랜잭션이 끝날 때까지 잡는다. 같은 잠금을 잡은 다른 작업 단위가 있으면 그것이 끝나기를
        기다린다. 부르는 쪽은 작업 단위의 맨 앞에서 부르고, 그 뒤의 새 문장에서 지식베이스 목록을
        읽는다."""
        ...

    async def get_knowledge_base_by_id(self, knowledge_base_id: UUID) -> KnowledgeBase | None: ...

    async def list_knowledge_bases(self) -> list[KnowledgeBase]: ...

    async def list_knowledge_bases_of_group(self, group_id: UUID) -> list[KnowledgeBase]: ...

    async def list_groups_of_knowledge_base(self, knowledge_base_id: UUID) -> list[Group]:
        """그 지식베이스에 든 그룹을 이름 순으로 낸다."""
        ...

    async def lock_knowledge_bases(
        self, knowledge_base_ids: Sequence[UUID], mode: LockMode
    ) -> list[KnowledgeBase]:
        """ID 순으로 잠그고 잠근 뒤의 행을 낸다(잠금 순서는 문서 행, 지식베이스 행, 색인 버전 행,
        작업 행이다)."""
        ...

    async def lock_live_index_versions(
        self, knowledge_base_ids: Sequence[UUID], *, chunks_of: Sequence[UUID] = ()
    ) -> None:
        """그 지식베이스들의 살아 있는 버전 행을 ID 순으로 고치는 잠금으로 잡는다. 다른 작업 단위는
        그 행을 고치지도, 함께 읽는 잠금으로 잡지도 못한다. 버전을 바꾸거나 물릴 수 있는 작업
        단위가 지식베이스 행을 잠근 바로 뒤에, 조각이나 버전 행을 고치기 전에 부른다.

        `chunks_of`는 그 문서들의 조각이 가리키는 버전 행(물러난 것과 잠그지 않은 지식베이스의
        것까지)도 함께 잡는다. 문서를 지우는 작업 단위가 조각 표를 쓰기 전에 준다. 두 묶음을 한
        문장에서 ID 순으로 잡아야 한다. 나눠 잡으면 상대의 조각이 남은 두 삭제가 서로를 기다리고,
        문서마다 잡으면 조각 표를 쓴 채 버전 행을 기다려 재색인 시작과 서로를 기다린다."""
        ...

    async def lock_all_index_versions(self, knowledge_base_id: UUID) -> None:
        """`lock_live_index_versions`와 같은 잠금을 그 지식베이스의 물러난 버전까지 ID 순으로
        잡는다. 지식베이스 삭제가 모든 버전 행을 고치므로, 조각이 남은 문서를 지우는 작업 단위와
        같은 차례로 잡아야 서로를 기다리지 않는다. 그 버전들의 사본 상태와 반영 대기 표시의 행도
        뒤이어 잡는다(잠금 차례에서 평가의 행보다 앞이다)."""
        ...

    async def list_live_index_versions(self, knowledge_base_id: UUID) -> list[IndexVersion]:
        """현재 버전과 만드는 중인 버전을 낸다."""
        ...

    async def get_index_version(self, version_id: UUID) -> IndexVersion | None: ...

    async def list_index_versions(self, knowledge_base_id: UUID) -> list[IndexVersion]:
        """물러난 버전까지 모든 버전을 만든 순서의 역순(ID의 내림차순)으로 낸다."""
        ...

    async def add_index_version(self, version: IndexVersion) -> None: ...

    async def update_index_version_endpoint(self, version_id: UUID, endpoint: str) -> None:
        """버전에 적어 둔 임베딩 끝점만 고친다. 끝점은 버전의 요소가 아니라 주소다."""
        ...

    async def switch_current_version(self, knowledge_base_id: UUID, new_version_id: UUID) -> None:
        """현재 버전 참조를 새 버전으로 바꾸고 새 버전을 `current`, 옛 버전을 `retired`로 쓴다."""
        ...

    async def retire_index_version(self, version_id: UUID) -> None:
        """버전을 `retired`로 쓰고 물러난 때를 적고 그 버전의 `reindex_misses` 줄과 반영 대기 표시를
        모두 지운다. 현재 버전 참조는 건드리지 않으므로, 참조가 가리키는 버전을 물릴 때는
        `switch_current_version`처럼 같은 작업 단위에서 참조를 옮긴다."""
        ...

    async def record_reindex_result(
        self, version_id: UUID, outcome: ReindexOutcome, totals: FailureTotals
    ) -> None:
        """끝난 재색인의 결과와 실패의 두 수, 가장 많은 오류 코드를 버전에 적는다. 끝난 때는 이
        작업 단위의 시각이다."""
        ...

    async def list_purgeable_source_ids(self, deleted_before: datetime, limit: int) -> list[UUID]:
        """지움 표시의 시각이 `deleted_before` 이전이거나 같은 원천의 ID를 ID 순으로 `limit`개까지
        낸다. 정리 작업이 보관 기간이 지난 원천을 고르는 데 쓴다. 원천을 지우면 다음에 부를 때
        빠지므로 되풀이해 부르면 끝에 이른다."""
        ...

    async def delete_source(self, source_id: UUID) -> None:
        """원천 행을 지운다. 그 원천을 가리키는 문서, 작업, 동기화 기록은 먼저 지워 둔다. 부르기
        전에 `lock_source`로 잠근다."""
        ...


class DocumentStore(Protocol):
    """문서와 최신 파싱 결과. 작업 단위 안에서 얻는다."""

    async def get(self, document_id: UUID) -> Document | None: ...

    async def get_by_key(self, source_id: UUID, key: str) -> Document | None: ...

    async def lock(self, document_id: UUID) -> Document | None:
        """문서 행을 `FOR NO KEY UPDATE`로 잠그고 잠근 뒤의 행을 낸다."""
        ...

    async def add(self, document: Document) -> None:
        """같은 (원천, 키)의 문서가 있으면 `DocumentAlreadyExistsError`를 올린다. 있던 문서를
        커밋한 트랜잭션이 끝나기를 기다린 뒤 판정하므로 같은 키를 동시에 넣은 두 요청이
        직렬화된다."""
        ...

    async def update(self, document: Document) -> None:
        """문서 행의 고칠 수 있는 칸을 모두 새 값으로 덮는다(원천 참조, 키, 식별자, 만든 시각은
        그대로다). 부르기 전에 `lock`으로 잠근다."""
        ...

    async def get_content(self, document_id: UUID) -> DocumentContent | None: ...

    async def get_parsed_at(self, document_id: UUID) -> datetime | None:
        """최신 파싱 결과의 파싱한 때. 파싱 결과가 없으면 `None`이다. 블록을 읽지 않아, 읽어 둔
        결과가 그대로인지 가리는 데 쓴다."""
        ...

    async def save_content(self, content: DocumentContent) -> None: ...

    async def read_texts(self, document_ids: Sequence[UUID]) -> dict[UUID, DocumentText]:
        """문서마다 최신 파싱 결과의 블록 글을 차례로 이은 글과 블록이 있는 쪽을 낸다. 절을
        가르는 제목도 든다. 파싱 결과가 없는 문서는 결과에 없다."""
        ...

    async def move_purged_documents(self, from_group_id: UUID, to_group_id: UUID) -> int:
        """`from_group_id` 그룹을 가리키는, 완전히 지운 문서의 삭제 기록 행(조각도 원본도 없다)이
        `to_group_id` 그룹을 가리키게 하고 옮긴 행의 수를 낸다. 그룹을 삭제하는 작업 단위가 그룹을
        지우기 전에 부른다."""
        ...

    async def list_ids_with_overall_status(self, status: OverallStatus) -> list[UUID]:
        """화면의 문서 상태가 `status`인 문서의 ID를 모두, 고친 시각이 오래된 것부터(같으면 ID 순)
        낸다. 고르는 규칙은 문서 목록을 그 상태로 거를 때와 같다."""
        ...

    async def count_live_documents(self, knowledge_base_id: UUID) -> int:
        """그 지식베이스의 그룹 집합에 드는 그룹의, 지워지지 않은 문서 수. 문서의 원천이 지워졌으면
        문서 행이 그대로여도 센 수에 들지 않는다. 색인 상태와 상관없다."""
        ...

    async def count_live_documents_by_group(self, group_ids: Sequence[UUID]) -> dict[UUID, int]:
        """그룹마다 지워지지 않은 문서 수. 문서의 원천이 지워졌으면 문서 행이 그대로여도 세지
        않는다. 문서가 없는 그룹은 키로 들지 않는다. 색인 상태와 상관없다."""
        ...

    async def list_document_ids_missing_state(
        self, knowledge_base_id: UUID, after: UUID | None, limit: int
    ) -> list[UUID]:
        """`list_live_document_ids`가 고르는 문서(그 지식베이스에 든 그룹의 지워지지 않은 문서)
        가운데 그 지식베이스의 살아 있는 버전(현재 버전과 만드는 중인 버전) 어디에든 색인 상태가
        없는 문서의 ID를 `after`보다 큰 것부터 ID 순으로 `limit`개 낸다(맞추기 작업의 둘째 일). 색인
        상태가 실패로 적힌 문서는 상태가 있어 든다."""
        ...

    async def list_live_document_ids(self, knowledge_base_id: UUID) -> list[UUID]:
        """`count_live_documents`가 세는 문서의 ID를 낸다. 재색인 시작이 문서마다 `pending`을
        쓴다."""
        ...

    async def list_documents(self, query: DocumentQuery) -> list[Document]:
        """조건에 맞는 문서를 최근 순(ID의 내림차순)으로 낸다. 지운 문서와 삭제 기록 행도 든다."""
        ...

    async def count_documents(self, query: DocumentQuery) -> int:
        """`list_documents`가 같은 조건으로 낼 문서의 전체 수. `limit`과 `after`는 보지 않는다."""
        ...

    async def count_documents_of_source(self, source_id: UUID) -> DocumentCounts:
        """그 원천의, 지워지지 않은 문서를 문서 상태로 센다."""
        ...

    async def list_undeleted_ids_of_source(self, source_id: UUID, limit: int) -> list[UUID]:
        """그 원천의, 지워지지 않은 문서(삭제 기록 행이 아닌 것)의 ID를 ID 순으로 `limit`개까지
        낸다. 원천 삭제 작업이 묶음을 고르는 데 쓴다. 지운 문서는 다음에 부를 때 빠지므로 되풀이해
        부르면 끝에 이른다."""
        ...

    async def list_held_keys_of_source(self, source_id: UUID) -> dict[str, UUID]:
        """그 원천의, 지워지지 않은 문서와 원천과 함께 지워졌다는 표시가 남은 문서(원천 복구
        작업이 아직 복구하지 않은 문서)의 키마다 문서 ID를 낸다. 동기화가 삭제 반영 대상을 고르는 데
        쓴다. 표시가 남은 문서도 원천 폴더에 파일이 없으면 따로 지운 문서가 되어야 하기 때문이다."""
        ...

    async def list_ids_deleted_with_source(self, source_id: UUID, limit: int) -> list[UUID]:
        """그 원천의, 원천과 함께 지워졌다는 표시가 남은 문서(삭제 기록 행이 아닌 것)의 ID를 ID
        순으로 `limit`개까지 낸다. 원천 복구 작업이 묶음을 고르는 데 쓴다. 복구한 문서는 다음에
        부를 때 빠지므로 되풀이해 부르면 끝에 이른다."""
        ...

    async def list_stalled_ids_of_source(self, source_id: UUID, limit: int) -> list[UUID]:
        """그 원천의, 지워지지 않은 문서 가운데 색인이 멈춘 문서의 ID를 ID 순으로 `limit`개까지
        낸다. 색인이 멈춘 문서는 대상 버전(그룹이 든 지식베이스의 현재 버전과 만드는 중인 버전)
        가운데 그 문서의 지금 내용으로 색인되지 않은 버전이 있는데 그 문서의 색인 작업이 대기 중도
        실행 중도 아닌 문서다. 지금 내용으로 색인되지 않은 버전은 색인 상태가 `pending`이거나 상태
        행이 없거나, `indexed`인데 만든 내용 해시가 문서의 내용 해시와 다른 버전이다. `failed`는
        정착한 것으로 본다. 색인 작업을 넣으면 다음에 부를 때 빠진다."""
        ...

    async def has_documents_held_by_source(self, source_id: UUID) -> bool:
        """그 원천에 빈 목록 판정이 있는 문서로 셀 문서가 하나라도 있는가. 지워지지 않은 문서와,
        원천과 함께 지워졌다는 표시가 남은 문서(원천 복구 작업이 아직 복구하지 않은 문서)를
        센다. 완전히 지워져 삭제 기록 행만 남은 문서는 세지 않는다."""
        ...

    async def count_deleted_with_source(self, source_id: UUID) -> int:
        """그 원천에 원천과 함께 지워졌다는 표시가 남은 문서(삭제 기록 행이 아닌 것)의 수. 원천
        복구 작업이 아직 옮기지 않은 문서의 수다."""
        ...

    async def has_documents_deleted_with_source(self, source_id: UUID) -> bool:
        """그 원천에 원천과 함께 지워졌다는 표시가 남은 문서(삭제 기록 행이 아닌 것)가 있는가.
        정리 작업이 멈춘 원천 복구 작업을 찾는 데 쓴다."""
        ...

    async def list_ids_of_source_outside_group(
        self, source_id: UUID, group_id: UUID, limit: int
    ) -> list[UUID]:
        """그 원천의 문서 가운데 그룹이 `group_id`가 아닌 것(지워지지 않은 문서와 임시 삭제 문서.
        삭제 기록 행은 아니다)의 ID를 ID 순으로 `limit`개까지 낸다. 그룹 옮기기 작업이 묶음을
        고르는 데 쓴다. 옮긴 문서는 다음에 부를 때 빠지므로 되풀이해 부르면 끝에 이른다."""
        ...

    async def count_of_source_outside_group(self, source_id: UUID, group_id: UUID) -> int:
        """`list_ids_of_source_outside_group`이 낼 문서의 수 전부. 그룹 옮기기 작업이 아직 옮기지
        않은 문서의 수다."""
        ...

    async def has_undeleted_documents(self, source_id: UUID) -> bool:
        """그 원천에 지워지지 않은 문서가 하나라도 있는가. 정리 작업이 멈춘 원천 삭제 작업을 찾는 데
        쓴다."""
        ...

    async def list_purgeable_ids(self, deleted_before: datetime, limit: int) -> list[UUID]:
        """보관 기간이 지난 임시 삭제 문서의 ID를 ID 순으로 `limit`개까지 낸다. 지운 시각이
        `deleted_before` 이전이거나 같고, 완전히 지우지 않았고, 원천과 함께 지워졌다는 표시가 없는
        문서다. 표시가 있는 문서는 원천을 완전히 지울 때 함께 지우거나 원천 복구 작업이
        복구한다. 문서를 지우면 다음에 부를 때 빠지므로 되풀이해 부르면 끝에 이른다."""
        ...

    async def lock_unpurged_shared(self, document_ids: Collection[UUID]) -> set[UUID]:
        """문서 행을 ID 순으로 `FOR SHARE`로 잠그고, 완전히 지우지 않은 문서의 ID를 낸다. 행이
        없거나 완전히 지운 문서는 결과에 없다. 평가의 결과에 조각의 글을 싣기 전에 잠가, 그 사이에
        문서를 완전히 지우지 못하게 한다(eval-screen 명세 "일이 겹칠 때")."""
        ...

    async def purge(self, document: Document, purged_at: datetime) -> None:
        """잠근 문서를 삭제 기록으로 바꾼다. 파싱 결과를 지우고 원본 경로를 비우고 완전히 지운
        시각을 적는다. 조각과 삭제 보관함의 조각은 `VectorIndex`가 지운다."""
        ...

    async def list_ids_of_source(self, source_id: UUID, limit: int) -> list[UUID]:
        """그 원천의 문서(삭제 기록 행까지 모두)의 ID를 ID 순으로 `limit`개까지 낸다. 정리 작업이
        원천을 지울 때 쓴다. 문서를 지우면 다음에 부를 때 빠지므로 되풀이해 부르면 끝에 이른다."""
        ...

    async def delete_documents(self, document_ids: Sequence[UUID]) -> None:
        """문서 행과 파싱 결과를 지운다. 그 문서를 가리키는 조각, 삭제 보관함의 조각, 색인 상태,
        작업은 먼저 지워 둔다."""
        ...

    async def referenced_blob_paths(self, paths: Sequence[str]) -> set[str]:
        """`paths` 가운데 어느 문서 행이 원본 경로로 가리키는 것을 낸다."""
        ...


class VectorIndex(Protocol):
    """조각, 보관 조각, 색인 상태. 색인 버전마다의 HNSW 부분 색인을 맡는다. 작업 단위 안에서
    얻는다.

    살아 있는 버전의 조각을 고치는 메서드(`replace_chunks`, `update_chunk_copies`, `delete_chunks`,
    `archive_chunks`, `restore_archived_chunks`, `delete_chunks_outside_groups`,
    `copy_chunks_as_old_settings`, `delete_stale_chunks`)는 고친 (문서, 버전)에 반영 대기 표시를
    함께 남긴다. 고친 조각이 없거나 버전이 물러났으면 남기지 않는다(qdrant-search 명세 "반영 대기
    표시")."""

    async def create_version_index(self, version: IndexVersion) -> None:
        """버전의 HNSW 부분 색인을 만든다(버전 행을 만드는 작업 단위의 커밋 직전)."""
        ...

    async def has_version_index(self, index_version_id: UUID) -> bool:
        """버전의 HNSW 부분 색인이 있는지 본다(맞추기 작업의 첫째 일)."""
        ...

    async def replace_chunks(
        self, document_id: UUID, index_version_id: UUID, chunks: Sequence[Chunk]
    ) -> None:
        """그 (문서, 버전)의 옛 조각을 지우고 새 조각을 넣는다."""
        ...

    async def delete_chunks_outside_groups(
        self, knowledge_base_id: UUID, index_version_ids: Sequence[UUID], limit: int
    ) -> int:
        """`index_version_ids`의 버전에서 조각의 그룹이 그 지식베이스에 들어 있지 않은 조각을 최대
        `limit`개 지우고 지운 수를 낸다(맞추기 작업의 셋째 일). 다른 작업 단위가 잠근 조각은
        건너뛴다 (`FOR UPDATE SKIP LOCKED`). 소속은 이 문장이 도는 때에 읽는다."""
        ...

    async def update_chunk_copies(self, document: Document) -> None:
        """그 문서의 모든 버전의 조각(물러난 버전의 것도)에서 복사 칸(그룹, 갱신일, 시행일, 접근
        그룹)을 문서 행의 지금 값으로 고친다. 삭제 보관함은 복구가 문서 행의 값으로 다시 쓰므로
        건드리지 않는다."""
        ...

    async def set_archived_chunk_group(self, document_id: UUID, group_id: UUID) -> None:
        """삭제 보관함에 있는 그 문서의 조각의 그룹만 바꾼다. 복구는 문서 행의 값으로 다시 쓰지만,
        보관 조각이 옛 그룹을 가리키면 그 그룹을 삭제할 수 없어 그룹 옮기기가 함께 바꾼다."""
        ...

    async def delete_chunks(self, document_id: UUID, index_version_id: UUID | None) -> None:
        """그 문서의 조각을 지운다. 버전을 주지 않으면 모든 버전의 것이다."""
        ...

    async def delete_stale_chunks(
        self, document_id: UUID, index_version_id: UUID, content_hash: str
    ) -> None:
        """그 (문서, 버전)의 조각 가운데 만든 내용 해시가 `content_hash`가 아닌 것을 지운다."""
        ...

    async def copy_chunks_as_old_settings(
        self, document_id: UUID, from_version_id: UUID, to_version_id: UUID, content_hash: str
    ) -> None:
        """`from_version_id`에 있는 그 문서의 조각 가운데 만든 내용 해시가 `content_hash`인 것을
        `to_version_id`에 새 ID와 옛 설정의 표시로 복사한다."""
        ...

    async def has_newly_built_chunks(self, index_version_id: UUID) -> bool:
        """그 버전에 색인 상태가 있는 문서 가운데 옛 설정이 아닌 조각을 가진 문서가 있는가. 옮겨
        담은 조각과 조각 없이 성공한 문서는 만든 것으로 세지 않는다."""
        ...

    async def count_unbuilt_failures(self, index_version_id: UUID) -> list[FailureTally]:
        """그 버전에 실패로 적혔고 옛 설정이 아닌 조각이 없는 문서를 오류 코드와 조각이 남았는지로
        묶어 센다. 옮겨 담은 옛 설정의 조각이 있으면 검색되는 것이다."""
        ...

    async def record_reindex_misses(
        self, index_version_id: UUID, model_replaced_version_id: UUID | None
    ) -> None:
        """`count_unbuilt_failures`가 세는 문서를 모두 그 버전의 목록(`reindex_misses`)에 그때의
        내용 해시와 함께 적는다. `model_replaced_version_id`는 임베딩 모델이나 차원이 달라 조각을
        옮겨 담지 못한 앞 버전이다. 그 버전에 문서의 지금 내용의 조각이 있으면 모델 때문에 빠졌다고
        적는다. 모델과 차원이 같으면 `None`이고 모델 때문이 아니다."""
        ...

    async def delete_reindex_miss(self, document_id: UUID, index_version_id: UUID) -> None:
        """그 문서를 그 버전의 목록에서 뺀다. 색인 작업이 성공이나 건너뜀으로 끝날 때 부른다. 없으면
        아무것도 하지 않는다."""
        ...

    async def is_missing_by_model(
        self, document_id: UUID, index_version_id: UUID, content_hash: str
    ) -> bool:
        """그 버전의 목록에 그 문서가 모델 때문에 빠졌다고 적혀 있고, 적을 때의 내용 해시가
        `content_hash`와 같은지."""
        ...

    async def count_reindex_misses(self, index_version_id: UUID) -> ReindexMisses:
        """그 버전의 목록에 있고 지금 그 버전에서 실패인 문서를 센다. 지운 문서, 지운 원천의 문서,
        지식베이스에서 빠져 색인 상태가 없는 문서는 세지 않고 목록의 줄은 둔다."""
        ...

    async def tally_failed_documents(self) -> list[FailedDocumentTally]:
        """화면의 문서 상태가 실패인 문서를 문서마다 한 번씩, 까닭과 검색되는지가 같은 것끼리 센다.
        대상은 문서 목록을 '실패'로 거를 때와 같고, 까닭은 문서 하나의 조회가 내는 실패 사유와
        같다."""
        ...

    async def has_searchable_chunks(self, index_version_id: UUID) -> bool:
        """그 버전의 조각 가운데 검색이 낼 수 있는 것(버전의 지식베이스에 든 그룹의 조각)이
        있는가."""
        ...

    async def archive_chunks(self, document_id: UUID, archived_at: datetime) -> None:
        """그 문서의 모든 버전의 조각을 삭제 보관함으로 옮긴다. 검색 표에는 남기지 않는다."""
        ...

    async def restore_archived_chunks(
        self, document: Document, index_version_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        """보관 조각 가운데 `index_version_ids`의 버전의 것이면서 만든 내용 해시가 문서의 내용
        해시와 같은 것을 복사 칸(그룹, 갱신일, 시행일, 접근 그룹)을 문서의 지금 값으로 쓴 채 검색
        표로 되돌리고, 조각이 돌아온 버전마다 돌아온 수를 낸다. 돌아온 버전만 키로 든다. 삭제
        보관함은 건드리지 않는다(`delete_archived_chunks`가 지운다). 되돌리는 일과 센 수가 한
        문장이어야 해서 조회와 변경을 나누지 않고 수를 돌려준다."""
        ...

    async def delete_archived_chunks(self, document_id: UUID) -> None:
        """그 문서의 보관 조각을 모두 지운다."""
        ...

    async def count_chunks(self, document_id: UUID, index_version_id: UUID) -> int:
        """그 (문서, 버전)의 조각 수."""
        ...

    async def summarize_chunks(self, document_id: UUID, index_version_id: UUID) -> ChunkSummary:
        """그 (문서, 버전)의 조각 수와 옛 설정의 조각이 있는지를 함께 낸다."""
        ...

    async def sum_chunks_by_group(
        self, index_version_id: UUID, group_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        """그 버전에서 그룹마다 지워지지 않은 문서가 가진 조각 수의 합. 문서의 원천이 지워졌으면
        그 문서의 수는 더하지 않는다. 조각 표를 세지 않고 색인 상태에 적힌 조각 수를 더한다
        (group-kb 명세 "관리 API"의 끝). 조각이 없는 그룹은 키로 들지 않는다."""
        ...

    async def list_chunks(self, document_id: UUID, index_version_id: UUID) -> list[StoredChunk]:
        """그 (문서, 버전)의 조각을 순번 순으로 낸다(토크나이저 버전만 다른 버전이 복사해 갈
        재료)."""
        ...

    async def list_copy_chunks(self, document_id: UUID, index_version_id: UUID) -> list[CopyChunk]:
        """그 (문서, 버전)의 조각을 검색 사본에 넣을 모양으로 순번 순에 낸다. 낱말은 키워드 칸에
        담긴 것을 읽는다."""
        ...

    async def list_copy_targets(self) -> list[CopyTarget]:
        """살아 있는 색인 버전 모두와 그 사본의 상태를 버전 UUID 차례로 낸다."""
        ...

    async def list_copy_ids(self) -> frozenset[UUID]:
        """사본의 상태 줄에 적힌 사본의 UUID 모두. 물러난 버전의 것도 든다."""
        ...

    async def list_chunk_values(
        self, index_version_id: UUID, after: UUID | None, limit: int
    ) -> list[CopyChunkValues]:
        """그 버전의 조각마다의 문서, 그룹, 갱신일을 조각 UUID 차례로 `limit`개까지 낸다.
        `after`를 주면 그 UUID보다 뒤의 것부터다."""
        ...

    async def leave_drift_marks(
        self, index_version_id: UUID, document_ids: Collection[UUID]
    ) -> int:
        """사본과 견줘 어긋난 문서에 조각이 바뀌어 남은 표시를 남긴다. 이미 표시가 있는 문서는
        번호를 새로 매긴다. 물러난 버전에는 남기지 않는다. 부르기 전에 표시가 없던 문서의 수를
        낸다."""
        ...

    async def leave_marks_before_copy_insert(
        self, document_id: UUID, index_version_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        """색인 작업이 사본에 새 조각을 넣기 전에 (문서, 버전)마다 반영 대기 표시를 남기고
        버전마다의 표시 번호를 낸다. 조각 표를 고치기 전이라 새로 남기는 표시에는 조각이 바뀌어
        남은 것이 아니라고 적고, 이미 있는 표시는 번호만 새로 매긴다. 물러난 버전에는 남기지 않고
        결과에도 없다(qdrant-search 명세 "색인 작업이 사본에 반영하는 차례" ③)."""
        ...

    async def count_words(self, keyword_texts: Sequence[str]) -> list[dict[str, int]]:
        """키워드 글마다 조각 표의 키워드 칸에 담길 낱말과 나온 횟수를 준 차례대로 낸다. 조각 표에
        쓰기 전의 조각을 검색 사본에 넣을 때 쓴다."""
        ...

    async def get_mark_number(self, document_id: UUID, index_version_id: UUID) -> int | None:
        """그 (문서, 버전)의 반영 대기 표시의 번호. 표시가 없으면 `None`이다."""
        ...

    async def read_copy_report(self, index_version_id: UUID) -> CopyVersionReport:
        """그 버전의 사본의 모습과 남은 반영 대기 표시를 읽는다. 사본의 줄이 없어도 조각과
        표시는 센다(qdrant-search 명세 "진단 묶음과 로그")."""
        ...

    async def count_copy_marks(self, index_version_id: UUID) -> dict[CopyFailureReason | None, int]:
        """그 버전에 남은 반영 대기 표시를 적힌 까닭마다 센다. 까닭이 없는 표시는 `None`으로
        센다. 남은 표시가 없으면 비어 있다."""
        ...

    async def try_start_copy_fill(
        self, index_version_id: UUID, copy_id: UUID, now: datetime, *, replaces: UUID | None
    ) -> int | None:
        """그 버전의 사본을 `copy_id`로 새로 채우기 시작한다. 줄을 새로 적고(앞 사본의 때와 거절
        까닭은 비운다) 조각이 있는 문서 모두에 채우기가 남긴 표시를 남기고, 그 문서의 수를 낸다.
        줄의 사본 UUID가 `replaces`(줄이 없어야 하면 `None`)가 아니면 아무것도 하지 않고 `None`이다.
        부르는 쪽은 지식베이스 행과 버전 행을 먼저 잠근다(qdrant-search 명세 "사본 채우기")."""
        ...

    async def record_collection_created(
        self, index_version_id: UUID, copy_id: UUID, now: datetime
    ) -> bool:
        """컬렉션과 찾기 색인을 만든 때를 적고 줄의 거절 까닭을 비운다. 그 버전의 사본이 `copy_id`가
        아니면 적지 않고 거짓이다."""
        ...

    async def record_collection_failure(
        self, index_version_id: UUID, copy_id: UUID, reason: CopyFailureReason, now: datetime
    ) -> bool:
        """컬렉션을 만들지 못한 까닭과 때를 사본의 줄에 적는다. 그 버전의 사본이 `copy_id`가 아니면
        적지 않고 거짓이다."""
        ...

    async def list_marked_documents(self, retry_before: datetime, limit: int) -> list[UUID]:
        """반영할 수 있는 표시가 있는 문서를 가장 작은 표시 번호가 앞인 차례로 `limit`개까지 낸다.
        반영할 수 있는 표시는 쓸 수 있는 사본(형식 버전이 맞고 컬렉션을 만듦)이 있는 버전의
        것이다. 그 문서에만 적는 거절(값이 잘못됨, 그 밖의 거절)은 `retry_before` 뒤에 적혔으면
        뺀다."""
        ...

    async def list_reflectable_marks(
        self, document_id: UUID, retry_before: datetime
    ) -> list[CopyMark]:
        """그 문서의 반영할 수 있는 표시를 버전 UUID 차례로 낸다. 거르는 조건은
        `list_marked_documents`와 같다."""
        ...

    async def list_document_marks(
        self, document_ids: Collection[UUID]
    ) -> dict[UUID, list[DocumentCopyMark]]:
        """그 문서들의 반영 대기 표시를 문서마다 모두 낸다. 표시가 없는 문서는 키가 없다. 사본을 쓸
        수 있는지와 버전이 살아 있는지는 보지 않는다(화면의 문서 상태와 `ingest --wait`)."""
        ...

    async def delete_mark(self, mark: CopyMark, written: Collection[tuple[UUID, datetime]]) -> bool:
        """반영을 마친 표시를 지운다. 사본의 상태 줄을 먼저 고치는 잠금으로 잡고, 사본이 그대로이고
        표시의 번호가 그대로이며 조각 표의 (그룹, 갱신일)이 모두 `written`에 들 때만 지운다.
        지웠으면 참이다."""
        ...

    async def record_mark_failure(
        self, mark: CopyMark, reason: CopyFailureReason, now: datetime
    ) -> bool:
        """그 표시에 반영하지 못한 까닭과 때를 적는다. 사본의 상태 줄을 먼저 고치는 잠금으로 잡고,
        사본이 그 표시를 읽은 때의 것이 아니면 적지 않고 거짓이다. 그 문서만의 거절인데 표시의
        번호가 읽은 때와 다르면, 그사이에 조각이 바뀐 것이라 까닭만 적고 적은 때는 비운다."""
        ...

    async def record_failure_on_all_marks(self, reason: CopyFailureReason, now: datetime) -> None:
        """남은 표시 모두에 까닭과 때를 적는다. 문서와 상관없는 까닭(닿지 못함, 키가 다름, 자리가
        없음)에 쓴다. 같은 까닭이 이미 적힌 표시, 그 문서만의 거절(값이 잘못됨, 그 밖의 거절)이 적힌
        표시, 다른 작업 단위가 잠근 표시는 건드리지 않는다."""
        ...

    async def clear_mark_failures(self, reasons: Collection[CopyFailureReason]) -> None:
        """남은 표시에 적힌 까닭 가운데 `reasons`를 지운다. 다른 작업 단위가 잠근 표시는
        건너뛴다."""
        ...

    async def try_mark_copy_filled(self, index_version_id: UUID, now: datetime) -> datetime | None:
        """그 버전의 사본을 다 채웠으면 다 채운 때를 적고 채우기를 시작한 때를 낸다. 이미 적혔거나
        다 채우지 못했으면 `None`이다. 다 채운 것은 컬렉션을 만들었고 채우기가 남긴 표시가 없는
        것이다. '값이 잘못됨'이 적힌 표시는 빼고 세되, 뺀 것이 있으면 조각이 있는 문서 가운데 표시가
        없는 것이 하나는 있어야 한다. 사본의 상태 줄은 스스로 고치는 잠금으로 잡는다."""
        ...

    async def is_copy_ready_to_switch(self, index_version_id: UUID) -> bool:
        """전환 검사의 ③. 그 버전에 조각이 하나도 없거나, 지금 형식의 사본을 다 채웠고 반영을
        기다리는 표시가 없으면 참이다. 표시는 `try_mark_copy_filled`와 같은 기준으로 '값이 잘못됨'을
        빼고 센다. 채우기가 남긴 것만이 아니라 그 버전의 표시를 모두 센다."""
        ...

    async def list_chunk_page(
        self, document_id: UUID, index_version_id: UUID, after: int | None, limit: int
    ) -> list[ChunkListing]:
        """그 (문서, 버전)의 조각을 순번 순으로 `limit`개 낸다. `after`를 주면 그 순번보다 큰
        것부터다 (관리 화면의 조각 목록)."""
        ...

    async def count_states(self, index_version_id: UUID) -> dict[IndexStateStatus, int]:
        """그 버전의 색인 상태를 상태마다 센다. 행이 없는 상태는 키로 들지 않는다(재색인의 진행과
        전환 검사)."""
        ...

    async def count_progress_states(self, index_version_id: UUID) -> dict[IndexStateStatus, int]:
        """`count_states`와 같되, 반영 대기 표시가 남은 `indexed`는 `pending`으로 센다(재색인의
        진행)."""
        ...

    async def create_pending_states(
        self, index_version_id: UUID, document_ids: Sequence[UUID], now: datetime
    ) -> None:
        """그 버전에 문서마다 색인 상태 `pending`을 쓴다(재색인 시작)."""
        ...

    async def get_state(self, document_id: UUID, index_version_id: UUID) -> IndexState | None: ...

    async def save_state(self, state: IndexState) -> None:
        """(문서, 버전)의 색인 상태를 쓴다. 이미 있으면 덮는다."""
        ...

    async def delete_state(self, document_id: UUID, index_version_id: UUID) -> None:
        """(문서, 버전)의 색인 상태를 지운다. 없으면 아무것도 하지 않는다."""
        ...

    async def copy_failures(self, from_version_id: UUID, to_version_id: UUID) -> None:
        """`from_version_id`에 실패로 적힌 문서 가운데 `to_version_id`에 색인 상태가 없거나
        `pending`인 것에 같은 오류 코드와 때로 실패를 적는다. 조각 수는 `to_version_id`에 남은 그
        문서의 조각 수다."""
        ...

    async def list_pending_versions(self, document_id: UUID) -> list[IndexVersion]:
        """만드는 중인 버전 가운데 그 문서의 색인 상태가 `pending`인 것을 버전 ID 순으로 낸다."""
        ...

    async def delete_states(
        self, document_id: UUID, *, keep_pending_outside: Collection[UUID] | None = None
    ) -> None:
        """그 문서의 색인 상태를 모든 버전에서 지운다(물러난 버전의 것도). `keep_pending_outside`를
        주면, 거기 없는 지식베이스의 만드는 중인 버전의 `pending`은 지우지 않는다(문서 삭제가 잠그지
        않은 지식베이스다)."""
        ...

    async def delete_states_of_version(self, index_version_id: UUID) -> None:
        """그 버전의 색인 상태를 모두 지운다(지식베이스 삭제). 조각 행은 지우지 않는다."""
        ...

    async def delete_states_of_group(self, index_version_id: UUID, group_id: UUID) -> None:
        """그 버전에서 그 그룹의 문서가 가진 색인 상태를 모두 지운다(그룹 빼기). 조각 행은 지우지
        않는다. 조각이 차지한 자리는 맞추기 작업이 뒤에서 묶음으로 비운다."""
        ...

    async def list_confirmed_chunks(self, check: ChunkCheck) -> ConfirmedChunks:
        """검색 저장소에서 받은 조각 가운데 지금도 내도 되는 것을 글까지 읽어 낸다. SQL 하나로
        조각이 조각 표에 있는지, 그 조각의 색인 버전이 `check.index_version_id`인지, 조각의 그룹이
        그 지식베이스에 지금 들어 있는지, 원천이 지워지지 않았는지, `check.filter`의 그룹과 갱신일
        기간에 드는지를 보고, 같은 문장에서 그 버전이 지금도 현재 버전인지 읽는다. 받은 조각만
        열쇠로 하나씩 찾으므로 그 버전의 조각을 모두 읽지 않는다(qdrant-search 명세 "검색 한 번의
        차례")."""
        ...

    async def split_query_words(self, keywords: Sequence[str]) -> list[str]:
        """토크나이저가 뽑은 질의의 토큰을 조각의 키워드 칸과 같은 데이터베이스 함수로 한 번 더
        쪼갠다. 같은 낱말은 한 번만 낸다. `2026-12-24`는 조각에 `2026`, `-12`, `-24`로 담겨
        있다."""
        ...

    async def list_copy_failure_reasons(
        self, index_version_id: UUID | None
    ) -> list[CopyFailureReason]:
        """그 버전(`None`이면 모든 버전)의 사본의 줄과 반영 대기 표시에 적힌 까닭을 겹치지 않게
        낸다. 살아 있는 버전(현재, 만드는 중)의 것만 읽는다."""
        ...

    async def search_candidates(self, query: SearchQuery) -> SearchCandidates:
        """벡터와 키워드 후보를 SQL 하나로 모아 RRF로 합친다. 같은 문장에서 질의한 버전이 아직
        현재 버전인지도 읽는다. 벡터 질의는 버전의 HNSW 부분 색인을 탄다."""
        ...

    async def diagnose_candidates(
        self, query: SearchQuery, *, scan: CandidateScan
    ) -> SearchDiagnosis:
        """`search_candidates`와 같은 SQL 뼈대로 벡터 후보와 키워드 후보의 합집합 전부를 낸다.
        줄마다 벡터·키워드·합친 순위와 벡터·키워드 점수가 붙고, 합친 순위가 후보 수 이하인 줄이
        `search_candidates`의 후보와 같다. `scan`이 `EXACT`이면 같은 트랜잭션에서 HNSW 색인을 쓰지
        않는 계획으로 돌고, 그 계획 설정은 호출이 성공하면 끝에 되돌려져 밖으로 새지
        않는다(데이터베이스 오류로 끝나면 트랜잭션이 되돌려진다). 평가가 단계의 순위를 재는 데만
        쓰고 MCP로는 열지 않는다 (원칙 IV, ADR 0018)."""
        ...


@dataclass(frozen=True, slots=True)
class JobOutcome:
    """한 시도가 끝나고 작업이 놓인 상태(`succeeded`, `failed`, 다시 예약했으면 `queued`). 작업의
    상태는 그 시도의 결과이지 문서의 색인 결과가 아니다."""

    status: JobStatus
    error_code: ErrorCode | None


class AttemptCount(StrEnum):
    """작업을 대기 중으로 되돌릴 때 그 시도를 시도 횟수에 세는가. 결과를 새로 저장한 평가
    시도와 종료 신호에 되돌리는 평가 시도는 세지 않는다(eval-screen 명세 "작업자")."""

    COUNTED = "counted"
    RETURNED = "returned"


class JobQueue(Protocol):
    """작업 표의 대기열. 작업 단위 안에서 얻고, 알림(`NOTIFY`)은 PostgreSQL이 커밋 때 보낸다."""

    async def enqueue(self, document_id: UUID, request_id: UUID, now: datetime) -> Job:
        """같은 문서의 대기 작업이 있으면 새 행 없이 그것을 다시 써서 낸다. 있는지 보는 일과 넣는
        일이 한 번에 이뤄져야 해서 조회와 변경을 나누지 않고 `Job`을 돌려준다."""
        ...

    async def enqueue_source_job(
        self,
        kind: JobKind,
        source_id: UUID,
        options: Mapping[str, JsonValue],
        request_id: UUID,
        now: datetime,
    ) -> Job | None:
        """원천 단위 작업(`sync_source`, `delete_source`, `restore_source`, `move_source_group`)을
        넣는다. 같은 원천의
        같은 종류 작업이 대기 중이거나 실행 중이면 아무것도 넣지 않고 `None`을 낸다. 있는지 보는
        일과 넣는 일이 한 문장(`INSERT … ON CONFLICT DO NOTHING`)이어야 같은 원천에 동시에 넣어도
        하나만 들어가므로 조회와 변경을 나누지 않고 `Job`이나 `None`을
        돌려준다(`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다)."""
        ...

    async def enqueue_reconcile(
        self, knowledge_base_id: UUID | None, request_id: UUID, now: datetime
    ) -> Job:
        """맞추기 작업(`reconcile_knowledge_base`)을 넣는다. `knowledge_base_id`는 옵션에 담고,
        비우면 주인 없는 버전만 비우는 작업이다. 같은 지식베이스(둘 다 비운 것도 같은 것이다)에 대기
        중인 작업이 이미 있으면 새 행 없이 그 작업을 다시 써서 낸다(요청 ID를 바꾸고 실행 시각을
        앞으로만 당긴다). 그 행은 이 작업 단위가 끝날 때까지 잠겨, 작업자는 요청이 커밋한 뒤에야 그
        작업을 꺼낸다. 실행 중인 작업은 대기 중인 것으로 세지 않는다. 있는지 보는 일과 넣는 일이 한
        문장이어야 해서 조회와 변경을 나누지 않고 `Job`을 돌려준다."""
        ...

    async def enqueue_cleanup(self, since: datetime, request_id: UUID, now: datetime) -> Job | None:
        """정리 작업(`cleanup`)을 넣는다. `since` 이후에 넣은 정리 작업이 있거나(끝났어도 그렇다),
        대기 중이거나 실행 중인 정리 작업이 있으면 아무것도 넣지 않고 `None`을 낸다. 있는지 보는
        일과 넣는 일이 한 문장(`INSERT … SELECT … WHERE NOT EXISTS … ON CONFLICT DO NOTHING`)이어야
        일정 확인이 겹쳐 돌아도 하나만 들어가므로 조회와 변경을 나누지 않고 `Job`이나 `None`을
        돌려준다(`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다)."""
        ...

    async def latest_source_job(self, source_id: UUID, kind: JobKind) -> Job | None:
        """그 원천의 그 종류 작업 가운데 가장 나중에 만든 것(ID의 내림차순 첫째). 없으면
        `None`이다."""
        ...

    async def delete_jobs_of_documents(self, document_ids: Sequence[UUID]) -> None:
        """그 문서들을 가리키는 작업 행을 상태와 상관없이 모두 지운다. 작업 표가 문서를 가리키는
        외래 키에는 지울 때의 동작이 없어, 문서 행을 지우기 전에 부른다. 그 작업을 가리키던 동기화
        기록은 작업 참조만 비고 남는다."""
        ...

    async def delete_jobs_of_source(self, source_id: UUID) -> None:
        """그 원천을 가리키는 작업 행(동기화, 원천 삭제, 원천 복구, 그룹 옮기기)을 상태와
        상관없이 모두 지운다. 원천 행을 지우기 전에 부른다."""
        ...

    async def delete_queued(self, document_id: UUID) -> None:
        """그 문서의 대기(`queued`) 작업을 지운다. 실행 중인 작업과 끝난 작업은 건드리지 않는다."""
        ...

    async def lock_queued_source_job(self, source_id: UUID, kind: JobKind) -> Job | None:
        """그 원천의 그 종류 대기(`queued`) 작업 행을 `FOR UPDATE`로 잠가 낸다. 없으면 `None`이다.
        작업자가 막 꺼내 `running`이 된 작업은 대기 작업이 아니다."""
        ...

    async def delete_queued_job(self, job_id: UUID) -> None:
        """잠가 둔 대기 작업 행을 지운다. 그 작업을 가리키던 동기화 기록은 작업 참조만 비고
        남는다."""
        ...

    async def fail_queued_job(self, job_id: UUID, code: ErrorCode, now: datetime) -> None:
        """잠가 둔 대기 작업 행을 `failed`와 그 오류 코드로 닫는다. 아직 꺼내지 않은 동기화를 취소할
        때 부른다. 작업자가 그 행을 꺼내지 못하고(`queued`가 아니다) 다시 시도하지도 않는다."""
        ...

    async def enqueue_missing(
        self, document_ids: Sequence[UUID], request_id: UUID, now: datetime
    ) -> int:
        """`document_ids` 가운데 대기 작업이 없는 문서에는 색인 작업을 넣고, 있는 문서의 대기 작업은
        고치지 않은 채 작업 단위가 끝날 때까지 잠근다(재색인 시작과 맞추기 작업). 새로 넣은 수를
        낸다. 작업자가 꺼낼 때의 `SKIP LOCKED`는 잠긴 행을 건너뛴다. 작업자가 막 꺼내 `running`이 된
        행은 대기 작업이 아니라서 새로 넣는다. 넣거나 잠그는 차례는 문서 ID 순이다. 문서의 대기 작업
        행을 둘 이상 하나씩 잡는 작업 단위(이 메서드, `enqueue`를 되풀이해 부르는 그룹 옮기기와 원천
        복구, `delete_queued`를 되풀이해 부르는 원천 삭제 등)는 이 차례를 지켜야 서로 기다리지
        않는다."""
        ...

    async def get(self, job_id: UUID) -> Job | None: ...

    async def list_jobs(
        self, status: JobStatus | None, limit: int, after: UUID | None
    ) -> list[Job]:
        """작업을 최근 순(ID의 내림차순)으로 낸다. `status`를 주면 그 상태의 작업만이고, `after`는
        마지막으로 본 작업의 ID다."""
        ...

    async def has_active_job(self, document_id: UUID) -> bool:
        """그 문서에 대기(`queued`)나 실행 중(`running`)인 작업이 있는지 본다."""
        ...

    async def has_running_job(self, document_id: UUID) -> bool:
        """그 문서에 실행 중(`running`)인 작업이 있는지 본다. 대기(`queued`)만 있으면 아니다. 화면이
        문서를 수집 중으로 보일지 정할 때 쓴다."""
        ...

    async def has_active_source_job(self, source_id: UUID, kinds: Sequence[JobKind]) -> bool:
        """그 원천에 `kinds` 가운데 한 종류의 작업이 대기(`queued`)나 실행 중(`running`)인지
        본다. 원천을 지우거나 복구하거나 그룹을 바꾸는 요청이 앞의 작업이 끝났는지 볼 때 쓴다."""
        ...

    async def queue_report(self, now: datetime) -> JobQueueReport:
        """진단 묶음의 작업 대기열 집계(diag-bundle 명세 "사실 칸"). 작업 표에 남은 줄 전체를 종류와
        상태의 짝마다, 마지막 오류 코드마다 세고, 대기 상태인 작업 가운데 가장 먼저 넣은 것이
        `now`까지 기다린 초와 작업의 시작 시각 가운데 가장 늦은 것을 낸다. 작업의 옵션, 문서와
        원천의 ID는 읽지 않는다."""
        ...

    async def has_running_backup(self) -> bool:
        """도는 상태(`running`)의 `backup` 작업이 있는지 본다. 작업 담당 기록의 기한이 지났어도
        센다. 끊긴 백업은 닫힐 때까지 원본 지우기를 미루기 때문이다. 대기(`queued`) 중인 `backup`
        작업은 아직 덤프를 뜨지 않았으므로 세지 않는다. 원본을 지우는 쪽이 지우기 직전에, 문서 행이
        그 원본을 가리키지 않게 된 뒤의 새 조회로 부른다(명세 "원본 지우기 미루기")."""
        ...

    async def find_active_source_job(self, source_id: UUID, kinds: Sequence[JobKind]) -> Job | None:
        """그 원천에 `kinds` 가운데 한 종류의 작업이 대기(`queued`)나 실행 중(`running`)이면 그
        작업을 낸다. 없으면 `None`이다. 원천 응답의 `change`가 지우는 중인지 복구하는 중인지 볼
        때 쓴다. 지우는 요청과 복구하는 요청은 서로의 작업이 끝나기 전에는 거절되므로 하나다."""
        ...

    async def enqueue_evaluation(self, run_id: UUID, request_id: UUID, now: datetime) -> None:
        """평가 실행 하나의 평가 작업(`run_evaluation`)을 대기열에 넣고 작업자를 깨운다. 실행의
        UUID는 옵션의 `run_id`에 담는다."""
        ...

    async def enqueue_judgment(self, run_id: UUID, request_id: UUID, now: datetime) -> UUID:
        """평가 실행 하나의 판정 작업(`judge_evaluation`)을 대기열에 넣고 작업자를 깨운 뒤 작업의
        UUID를 낸다. 실행의 UUID는 옵션의 `run_id`에 담는다."""
        ...

    async def fail_queued_evaluation_job(
        self,
        run_id: UUID,
        code: ErrorCode,
        now: datetime,
        *,
        kind: JobKind = JobKind.RUN_EVALUATION,
    ) -> None:
        """그 실행의 대기 중인 평가 작업(`kind`가 판정이면 판정 작업)을 `failed`와 그 오류 코드로
        닫는다. 대기 작업이 없으면(도는 중이면) 아무것도 쓰지 않는다. 실행 행을 잠근 뒤 평가나
        판정을 취소할 때 부른다."""
        ...

    async def claim(
        self,
        worker_id: str,
        now: datetime,
        lease_seconds: float,
        *,
        excluding: Collection[JobKind] = (),
    ) -> Job | None:
        """`SKIP LOCKED`로 꺼낼 수 있는 작업 하나를 `running`으로 바꿔 낸다. 꺼내는 일과 바꾸는 일을
        나누면 두 작업자가 같은 작업을 잡으므로 한 번에 하고 `Job`을 돌려준다. 두 번 묻는다. 색인
        작업이 아닌 작업이 있으면 그 가운데 예약 시각과 식별자 순으로 먼저 꺼내고, 없을 때만 색인
        작업을 같은 순서로 꺼낸다(명세 "작업 대기열"). `excluding`의 종류는 꺼내지 않는다(작업자가
        평가를 이미 돌리고 있을 때 평가와 판정을 뺀다)."""
        ...

    async def hold_attempt(self, job: Job) -> bool:
        """작업 행을 잠그고 작업자 ID와 시도 횟수가 이 시도가 꺼낼 때 쓴 값 그대로인지 본다(작업 행
        조건). 아니면 작업 담당 기록의 기한이 끝나 다른 작업자가 가져간 것이라 `False`이고, 부른
        쪽은 아무것도 쓰지 않고 작업 단위를 롤백한다. 문서 행과 지식베이스 행을 잠근 뒤 마지막에
        부른다."""
        ...

    async def record_raised_generation(self, job: Job, generation: int) -> None:
        """이번 시도가 첫째 단계에서 올린 문서의 세대를 작업 행에 적는다."""
        ...

    async def finish(
        self,
        job: Job,
        outcome: JobOutcome,
        now: datetime,
        *,
        options: Mapping[str, JsonValue] | None = None,
    ) -> None:
        """작업을 끝낸 상태로 쓴다. 이 시도가 쓴 작업 행이 아니면(작업 담당 기록의 기한이 끝나 다른
        작업자가 가져갔다) 아무것도 쓰지 않고 `AttemptLostError`를 올린다. 부른 쪽이 끝난 줄 알고
        지나가지 못하게 반환값이 아니라 예외로 알린다. `options`를 주면 같은 갱신에서 옵션 칸도
        그 값으로 바꾼다(끊긴 백업을 닫는 쪽이 실패 기록을 쓰지 못했다는 표시를 적는다)."""
        ...

    async def claim_expired_backup(
        self, worker_id: str, now: datetime, lease_seconds: float
    ) -> Job | None:
        """작업 담당 기록의 기한이 지난 도는 `backup` 작업 하나를 닫으려고 가져간다(명세 "한 번에
        하나와 끊긴 백업"). 작업자가 기한이 지난 작업을 다시 꺼낼 때와 같은 조건을 건 갱신
        하나(`SKIP LOCKED`)라서 두 쪽이 함께 봐도 한쪽만 가져간다. 먹으면 담당과 시도 횟수가 바뀌고
        기한이 `lease_seconds` 뒤로 새로 잡힌다. 가져간 작업은 `finish`나 `update_options`로 닫는다.
        없으면 `None`이다. 백업을 다시 만들라는 뜻이 아니다. 작업자의 `claim`은 이 작업을 꺼내지
        건드리지 않는다."""
        ...

    async def update_options(self, job: Job, options: Mapping[str, JsonValue]) -> bool:
        """이 시도가 맡은 도는 작업 행의 옵션 칸을 바꾼다. 행이 아직 도는 상태이고 작업자 ID와 시도
        횟수가 이 시도의 값 그대로일 때만 먹고, 먹지 않으면 `False`다. 작업을 닫지 않는다."""
        ...

    async def find_active_backup(self) -> Job | None:
        """대기(`queued`) 중이거나 도는(`running`) `backup` 작업을 낸다. 한 번에 하나라 하나뿐이다.
        없으면 `None`이다(명세 "한 번에 하나와 끊긴 백업")."""
        ...

    async def list_unrecorded_backup_failures(self, schedule_ids: Sequence[UUID]) -> list[Job]:
        """실패 기록을 쓰지 못한 채 실패로 닫힌 `backup` 작업 가운데 그 예약들이 시킨 것을 낸다.
        옵션 칸에 기록을 쓰지 못했다는 표시가 있고 예약의 ID가 `schedule_ids`에 드는 작업이다(명세
        "백업 경고")."""
        ...

    async def start_backup_job(
        self,
        options: Mapping[str, JsonValue],
        worker_id: str,
        request_id: UUID,
        now: datetime,
        lease_seconds: float,
    ) -> Job | None:
        """`backup` 작업 행을 처음부터 도는 상태로 넣는다(관리 명령이 스스로 넣는 행이다). 대기
        중이거나 도는 `backup` 작업이 이미 있으면 아무것도 넣지 않고 `None`을 낸다. 있는지 보는 일과
        넣는 일이 한 문장(`INSERT … ON CONFLICT DO NOTHING`)이어야 하므로 조회와 변경을 나누지 않고
        `Job`이나 `None`을 돌려준다(`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다)."""
        ...

    async def enqueue_backup(
        self, options: Mapping[str, JsonValue], request_id: UUID, now: datetime
    ) -> Job | None:
        """대기 중(`queued`)인 `backup` 작업 행을 넣는다('지금 백업'이 넣는 행이고 작업자가 꺼내
        만든다). 줄기는 적지 않는다(작업자가 꺼낸 뒤 적는다). 대기 중이거나 도는 `backup` 작업이
        이미 있으면 아무것도 넣지 않고 `None`을 낸다. 있는지 보는 일과 넣는 일이 한 문장(`INSERT …
        ON CONFLICT DO NOTHING`)이어야 하므로 조회와 변경을 나누지 않고 `Job`이나 `None`을
        돌려준다(`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다). 넣으면 작업자를 깨운다."""
        ...

    async def claim_queued_backup(
        self,
        job: Job,
        options: Mapping[str, JsonValue],
        worker_id: str,
        now: datetime,
        lease_seconds: float,
    ) -> Job | None:
        """대기 중인 `backup` 작업을 조건을 건 갱신 하나로 맡아 도는 상태로 바꾸고 옵션 칸을
        `options`로 바꾼다. 작업자가 꺼낼 때와 같은 조건이라 작업자와 관리 명령이 함께 집어도 한쪽만
        맡는다. 맡지 못했으면(그사이 다른 쪽이 맡았다) `None`이다."""
        ...

    async def reschedule(
        self,
        job: Job,
        run_after: datetime,
        error_code: ErrorCode | None,
        attempt: AttemptCount = AttemptCount.COUNTED,
    ) -> bool:
        """이 시도의 작업을 `queued`로 되돌려 `run_after`를 두고 작업 담당 기록과 작업자와 올린
        세대를 비운다. `error_code`는 마지막 오류 코드이고, `None`이면 앞의 것을 둔다(종료 신호에
        되돌리는 시도는 실패가 아니다). `attempt`가 `RETURNED`면 꺼낼 때 올린 시도 횟수를
        되돌리고, `COUNTED`면 둔다. 같은 문서에 다른 대기 작업이
        있거나 이 시도가 쓴 작업 행이 아니면 아무것도 쓰지 않고 `False`다. 같은 문서의 대기 작업은
        부분 유일 색인으로 하나라서, 되돌리는 일과 다른 대기 작업을 보는 일이 한 문장이어야 해
        조회와 변경을 나누지 않는다(`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다). 문서 행과
        지식베이스 행(`SHARE`)을 잠근 뒤 `hold_attempt` 다음에 부른다.

        맞추기 작업은 문서가 아니라 옵션의 지식베이스 UUID(비운 것끼리도 같은 것이다)가 같은 대기
        맞추기 작업을 본다. 평가 작업은 종류와 옵션의 실행 UUID가 같은 대기 작업을 보고, 실행 행을
        먼저 잠근 뒤 부른다.

        어느 작업이든, 같은 대상의 대기 작업을 넣는 쪽이 아직 커밋하지 않았으면 이
        쓰기가 유일 제약에 걸려 그 쪽의 커밋을 기다린 뒤 위반으로 끝난다. 그 위반도 다른 대기
        작업이 있는 것과 같으니 아무것도 쓰지 않고 `False`다(작업 단위는 그대로 이어 쓸 수 있다)."""
        ...

    async def has_other_job_from_start(self, document_id: UUID, excluding_job_id: UUID) -> bool:
        """그 문서를 처음부터 맡을 다른 작업이 있는지 본다. 대기 작업과, 실행 중이면서 올린 세대가
        빈 작업이다. 올린 세대가 채워진 실행 중 작업은 세지 않는다(재시도 소진의 판정)."""
        ...

    async def has_job_finished_after(self, document_id: UUID, moment: datetime) -> bool:
        """그 문서를 가리키는 작업 가운데 `moment`보다 뒤에 끝난(`succeeded`, `failed`) 것이 있는지
        본다. 재시도 소진의 판정이 작업이 대기에 든 시각(`run_after`)을 넣어 부른다."""
        ...

    async def extend_lease(self, job: Job, leased_until: datetime) -> None:
        """작업 담당 기록의 만료 시각을 `leased_until`로 늘린다. 작업 행 조건을 지날 때만 쓰고,
        아니면 그 기한이 끝나 다른 작업자가 가져간 것이라 아무것도 쓰지 않고 `AttemptLostError`를
        올린다(부른 쪽은 그 시도를 버린다). 문서 행을 잠그지 않고 작업 행 하나만 쓰므로 잠금 순서를
        거스르지 않는다."""
        ...


class IndexMaintenance(Protocol):
    """물러난 버전의 정리. 작업 단위 밖에서 부른다. `DROP INDEX CONCURRENTLY`는 트랜잭션 안에서 부를
    수 없고(`25001`), 조각은 묶음마다 별도 트랜잭션에서 지워 큰 지식베이스에서도 한 트랜잭션을 길게
    하지 않는다(명세 "수집 파이프라인과 작업"의 버전 전환 항목). 정리는 여러 작업자가 겹쳐 돌아도
    안전하다."""

    async def list_versions_to_clean(
        self, knowledge_base_id: UUID | None = None
    ) -> list[IndexVersion]:
        """물러난 버전 가운데 HNSW 색인이나 조각이나 검색 사본의 상태 줄이 남은 것. 지식베이스를
        주면 그 지식베이스의 것만이다. 주지 않으면 주인 없는 버전은 남은 것이 없어도 행이 있는 동안
        늘 낸다(조각과 벡터 색인을 비운 뒤 행을 지우기 전에 멈춘 작업을 다음 정리가 끝까지 하게
        한다)."""
        ...

    async def get_version_copy(self, index_version_id: UUID) -> UUID | None:
        """버전의 검색 사본 상태 줄에 적힌 사본의 UUID. 줄이 없으면 `None`이다."""
        ...

    async def delete_version_copy(self, index_version_id: UUID) -> None:
        """버전의 검색 사본 상태 줄을 지운다. 컬렉션과 조각을 지운 뒤에 부른다."""
        ...

    async def drop_version_index(self, index_version_id: UUID) -> None:
        """버전의 HNSW 부분 색인을 `DROP INDEX CONCURRENTLY IF EXISTS`로 지운다."""
        ...

    async def delete_version_chunks(self, index_version_id: UUID, limit: int) -> int:
        """버전의 조각을 최대 `limit`개 지우고 지운 수를 낸다. 한 번이 한 트랜잭션이다."""
        ...

    async def delete_version_archived_chunks(self, index_version_id: UUID, limit: int) -> int:
        """버전의 삭제 보관함 조각을 최대 `limit`개 지우고 지운 수를 낸다. 한 번이 한
        트랜잭션이다(주인 없는 버전을 비울 때만 부른다)."""
        ...

    async def delete_ownerless_version(self, index_version_id: UUID) -> None:
        """주인 없는 버전의 행을 지운다. 그 행을 고치는 잠금으로 잡은 뒤 조각과 삭제 보관함의
        조각이 남았는지 다시 보고, 남았으면 지우지 않는다(다음 정리가 다시 비운다). 그 버전을
        가리키는 색인 상태를 함께 지운다. 한 트랜잭션이다."""
        ...


class TokenStore(Protocol):
    """인증 토큰. 다른 표와 한 트랜잭션에 들 일이 없어 작업 단위 밖에서 부른다."""

    async def add(self, token: Token) -> None: ...

    async def get(self, token_id: UUID) -> Token | None: ...

    async def get_by_hash(self, token_hash: str) -> Token | None: ...

    async def list_tokens(self) -> list[Token]:
        """만든 순서로 낸다. 회수된 토큰도 든다."""
        ...

    async def revoke(self, token_id: UUID, revoked_at: datetime) -> None:
        """회수 시각을 적는다. 이미 회수된 토큰이면 처음 시각을 그대로 둔다."""
        ...

    async def has_live_admin(self, now: datetime) -> bool:
        """회수·만료되지 않은 `admin` 토큰이 있는지 본다."""
        ...

    async def replace_live_readers(self, token: Token, confirmed_ids: Collection[UUID]) -> None:
        """새 읽기 토큰을 넣고, 이름이 같은 살아 있는 읽기 토큰을 회수한다. 살아 있는지는 새 토큰의
        `created_at`을 기준으로 보고 회수 시각도 그 값이다. 이미 회수된 토큰의 시각은 그대로 둔다.

        `confirmed_ids`는 부르는 쪽이 확인한 그 토큰들의 id다. 그사이 달라졌으면 아무것도 쓰지 않고
        `ReaderTokensChanged`를 올린다. 같은 때에 부른 둘은 차례로 처리한다."""
        ...


class SearchTimingStore(Protocol):
    """검색에 걸린 시간의 표. 다른 표와 한 트랜잭션에 들 일이 없어 작업 단위 밖에서 부른다. 시각은
    모두 호출한 쪽이 시계에서 읽어 넘긴다."""

    async def record(self, timing: SearchTiming) -> None:
        """한 줄을 적는다."""
        ...

    async def summarize(self, since: datetime, until: datetime) -> SearchLatency:
        """`since` 이상 `until` 이하의 검색 건수와 전체 시간의 p50, p95를 요청할 때 계산한다."""
        ...

    async def delete_before(self, cutoff: datetime) -> int:
        """`cutoff`보다 앞선 줄을 지우고 지운 수를 낸다."""
        ...

    async def latency_report(self, end: datetime) -> SearchLatencyReport:
        """진단 묶음의 검색 지연(diag-bundle 명세 "사실 칸")을 `end`를 끝으로 센다. 최근 1시간,
        24시간, 7일마다 단계별 건수와 가운데값, 느린 쪽 값, 가장 느린 값, 그리고 `end`가 든 UTC
        정시까지 168시간의 건수와 느린 쪽 값이다. 백분위는 데이터베이스가 계산한다."""
        ...


class ConnectorRegistry(Protocol):
    """커넥터의 이름과 원천의 설정을 받아 커넥터를 만들고 인터페이스 버전을 판정한다(source-sync
    명세 "층과 포트"). 트랜잭션 밖에서 부른다. 메서드의 모양은 처음 쓰는 티켓이 바꿀 수 있다."""

    def create(self, name: str, config: Mapping[str, JsonValue]) -> Connector:
        """그 이름의 커넥터를 원천의 설정으로 만든다. 원천에 닿지 않는다. 설치되지 않은 이름이거나
        인터페이스 버전의 major가 1이 아닌 커넥터는 `ConnectorUnavailableError`로 거부한다. 만드는
        함수가 설정이 틀렸다고 알리면 그 `ConnectorError`(사유 `invalid_config`)를 그대로 올린다."""
        ...

    async def locate_folder(self, name: str, config: Mapping[str, JsonValue]) -> FolderLocation:
        """서버 경로 커넥터(`SERVER_PATH_CONNECTOR`)의 폴더를 찾고 확인한다. 인터페이스 밖에서
        서버가 부르는 확인이다. 적은 글자 그대로 찾고, 없으면 NFC로 맞춘 이름이 같은 폴더가 하나뿐일
        때만 그 폴더로 본다. 낸 저장 경로는 글자 그대로 찾은 토막이면 적은 글자이고, NFC로 맞춰
        찾은 토막만 디스크의 이름이다. 호출 장치를 지나고 한도를 넘기거나
        막혀도 폴더를 읽을 수 없다는 `ConnectorError`(사유 `unreadable`)다. 없는 폴더는 `not_found`,
        링크나 폴더가 아닌 것은 `rejected`, 모양이 틀린 설정은 `invalid_config`다."""
        ...

    async def list_folders(self, name: str, folder: str) -> FolderListing:
        """서버 경로 커넥터(`SERVER_PATH_CONNECTOR`)의 폴더 하나 아래의 하위 폴더를 한 단계만 낸다
        (`folder`가 빈 글자면 부모 폴더 자신). 가는 길은 `locate_folder`와 같다. 호출 장치를 지나고,
        기억의 열쇠는 `folder`의 끝 `/`를 떼고 토막마다 NFC로 맞춘 글자(`{"folder": 그 글자}`)라서
        같은 폴더를 다르게 적어도 같은 열쇠다. 모양이 틀린 경로는 `invalid_config`, 없는 폴더는
        `not_found`, 링크나 폴더가 아닌 것은 `rejected`이고, 읽을 수 없거나 한도를 넘기거나 막힌
        호출은 `unreadable`인 `ConnectorError`다."""
        ...

    async def survey_folders(self, targets: Sequence[FolderTarget]) -> list[FolderLocation | None]:
        """이미 있는 원천의 폴더를 한꺼번에 확인한다. 대상마다 따로 내보내 같은 한도 동안 함께
        기다린다. 폴더가 없거나 읽을 수 없거나 한도 안에 답하지 않거나 막힌 대상은 `None`이다.
        부르는 쪽이 그 원천과는 저장 경로의 글자로 견준다."""
        ...

    def open_reader(
        self,
        name: str,
        config: Mapping[str, JsonValue],
        *,
        source: str,
        timeout_seconds: float,
    ) -> SourceReader:
        """작업자가 원천을 읽는 길을 낸다. 커넥터를 만들고(`create`와 같은 예외) 그 `list()`와
        `fetch`를 호출 장치에 태운다. 호출 하나는 `timeout_seconds`까지만 기다린다. `source`는
        한도를 넘긴 호출의 로그 줄에 싣는 원천의 이름이다."""
        ...

    async def check_connection(
        self, name: str, config: Mapping[str, JsonValue], source: str
    ) -> None:
        """커넥터의 `check()`를 호출 장치를 지나 부른다. `source`는 로그에 싣는 원천의 이름이다.
        만들 수 없으면 `ConnectorUnavailableError`나 `ConnectorError`(`invalid_config`)를, 커넥터의
        `ConnectorError`는 그대로, 한도를 넘기면 `ConnectorCallTimedOutError`를, 같은 설정의 호출이
        남아 있으면 `ConnectorCallBlockedError`를, 인터페이스에 없는 예외는 `ConnectorBrokenError`를
        올린다."""
        ...


class ScheduleCalculator(Protocol):
    """일정 표현식(cron 다섯 칸)을 확인하고 다음 실행 시각을 낸다(source-sync 명세 "일정과 일정
    확인"). 두 메서드 모두 받지 않는 표현식에 `InvalidScheduleError`를 올린다."""

    def validate(self, expression: str) -> None:
        """표현식을 받으면 그대로 돌아오고, 칸 수가 다섯이 아니거나 값이 틀리거나 오지 않는
        날짜이면 `InvalidScheduleError`를 올린다."""
        ...

    def next_run(self, expression: str, after: datetime) -> datetime:
        """`after`보다 뒤인 첫 실행 시각을 UTC로 낸다. `after`와 같은 시각은 넘긴다. 표현식의 시각은
        설치 전체에 하나인 시간대 설정으로 읽는다."""
        ...


class SyncRecordStore(Protocol):
    """동기화 기록의 저장소. 동기화 기록을 동기화 작업을 넣는 같은 작업 단위에서 만들기 때문에 작업
    단위 안에서 얻는 포트다(`Transaction.sync_records`).

    취소 표시(`cancel_requested_at`)와 진행의 수는 `update`와 따로 쓴다. 작업자는 기록을 읽어 고쳐
    쓰므로 `update`가 취소 표시까지 쓰면 그 사이에 닿은 취소를 지운다. 그래서 `update`는 표시를
    건드리지 않고, 표시는 `request_cancel`만 쓰며, 작업자는 `write_progress`가 돌려주는 값으로만
    표시를 본다 (admin 명세 "동기화 취소", "동기화의 진행")."""

    async def add(self, record: SyncRecord) -> None: ...

    async def get(self, record_id: UUID) -> SyncRecord | None: ...

    async def get_by_job(self, job_id: UUID) -> SyncRecord | None:
        """그 동기화 작업이 쓰는 기록. 작업자가 기록을 찾는 데 쓴다."""
        ...

    async def update(self, record: SyncRecord) -> None:
        """같은 식별자의 기록을 이 값으로 바꾼다. 개수와 처리한 수와 상태와 끝 시각을 쓰는 데 쓴다.
        취소 표시(`cancel_requested_at`)는 쓰지 않고 그대로 둔다."""
        ...

    async def request_cancel(self, record_id: UUID, now: datetime) -> SyncRecord | None:
        """기록이 아직 끝나지 않았을 때(`queued`나 `running`)만 취소 표시를 `now`로 적고 적은 뒤의
        기록을 낸다. 이미 표시가 있으면 표시를 바꾸지 않고 같은 기록을 낸다. 기록이
        끝났거나(`succeeded`, `failed`, `not_started`) 없어서 쓴 줄이 없으면 `None`이다. 조건과
        쓰기가 한 문장이어야 작업자가 그 사이에 기록을 닫은 것과 겹쳐도 어긋나지 않으므로 조회와
        변경을 나누지 않는다(`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다)."""
        ...

    async def write_progress(self, record: SyncRecord) -> datetime | None:
        """돌고 있는 동기화가 그때까지의 수(`listed`, `processed`, `added`, `updated`, `unchanged`,
        `skipped`, `not_accepted`, `failed`, `deleted`)를 기록에 쓰고 그 기록의 취소 표시를
        돌려받는다. 표시가 없으면 `None`이다. 쓰기 하나가 표시도 돌려받으므로 조회와 변경을 나누지
        않는다 (`CODING_STANDARDS.md`의 CQS에 대한 의도한 예외다). 상태와 시각은 쓰지 않는다."""
        ...

    async def list_for_source(
        self, source_id: UUID, limit: int, after: UUID | None
    ) -> list[SyncRecord]:
        """그 원천의 기록을 최근 것부터(ID의 내림차순) 낸다. `after`는 마지막으로 본 기록의 ID다."""
        ...

    async def latest_for_source(self, source_id: UUID) -> SyncRecord | None:
        """그 원천의 가장 최근 기록. 없으면 `None`이다."""
        ...

    async def delete_of_source(self, source_id: UUID) -> None:
        """그 원천의 동기화 기록을 모두 지운다. 원천 행을 지우기 전에 정리 작업이 부른다."""
        ...

    async def delete_finished_before(self, cutoff: datetime, limit: int) -> int:
        """끝난 시각이 `cutoff` 이전이거나 같은 기록을 `limit`건까지 지우고 지운 수를 낸다. 끝나지
        않은 기록과, 원천마다 가장 최근 기록(ID가 가장 큰 것) 하나는 지우지 않는다. 지운 수가
        `limit`보다 적으면 더 지울 기록이 없다."""
        ...


class PasswordHasher(Protocol):
    """비밀번호의 해시를 만들고 견준다(admin 명세 "운영자 계정과 비밀번호"). 입력은 규칙을 통과한
    NFKC 정규화한 글이다. 해시는 CPU를 오래 쓰므로 부르는 쪽이 트랜잭션 밖에서 부른다."""

    def hash(self, password: str) -> str: ...

    def verify(self, password_hash: str, password: str) -> bool:
        """맞으면 `True`다. 틀리거나 해시를 읽을 수 없으면 `False`다."""
        ...

    def needs_rehash(self, password_hash: str) -> bool:
        """저장된 해시의 매개변수가 지금과 다르면 `True`다. 로그인에 성공했을 때 그 자리에서 다시
        해시할지 가른다."""
        ...


class AsyncPasswordHasher(Protocol):
    """`PasswordHasher`를 이벤트 루프 밖의 전용 스레드에서 돌려 기다리는 모양. 해시와 견줌은 CPU를
    오래 쓰므로 서버는 이 모양으로만 부른다(admin 명세 "운영자 계정과 비밀번호")."""

    async def hash(self, password: str) -> str: ...

    async def verify(self, password_hash: str, password: str) -> bool: ...

    async def needs_rehash(self, password_hash: str) -> bool: ...


class LoginTokenCodec(Protocol):
    """짧은 JWT의 서명과 검증(admin 명세 "로그인 상태"). 서명은 HS256 하나이고 칸 다섯이 다 있어야
    하며 만료에 여유를 두지 않는다. 검증은 데이터베이스를 읽지 않는다."""

    def sign(self, claims: LoginClaims, key: bytes) -> str: ...

    def verify(self, token: str, key: bytes, now: datetime) -> LoginClaims | None:
        """서명이 맞고 칸이 모두 있고 `now`가 만료 전이면 칸을 낸다. 그 밖에는 이유를 가르지 않고
        `None`이다(만료와 서명 오류를 가르면 훔친 증표의 상태를 알려 준다)."""
        ...


class OperatorStore(Protocol):
    """운영자 계정, 로그인, 서명 키, 로그인 기록의 저장소. 줄 잠금이 필요해 작업 단위 안에서
    얻는다(`Transaction.operators`). 시각은 부르는 쪽이 주입한 시계에서 읽어 넘기고 저장소는
    `now()`를 쓰지 않는다(명세 "데이터 모델과 스키마")."""

    async def add_account(self, account: OperatorAccount) -> None:
        """계정을 더한다. 같은 이름이 이미 있거나 시스템 관리자가 이미 있는데 시스템 관리자를 더하면
        `OperatorAccountConflict`를 올린다."""
        ...

    async def get_account(self, name: str) -> OperatorAccount | None: ...

    async def count_accounts(self) -> int:
        """계정 줄의 수. 비활성 계정도 센다."""
        ...

    async def lock_account(self, name: str) -> OperatorAccount | None:
        """그 이름의 계정 줄을 잠가 읽는다. 없으면 `None`이다."""
        ...

    async def lock_system_admin(self) -> OperatorAccount | None:
        """시스템 관리자의 줄을 잠가 읽는다. 없으면 `None`이다."""
        ...

    async def reset_password(self, name: str, password_hash: str) -> None:
        """비밀번호 해시를 바꾸고 틀린 횟수와 잠금을 지운다."""
        ...

    async def end_logins_of(self, name: str, ended_at: datetime) -> None:
        """그 계정의 아직 끊기지 않은 로그인을 모두 끊는다(끊은 시각을 적는다).

        이 메서드는 계정 줄의 잠금을 스스로 잡지 않는다. 비밀번호를 다시 정하며 부르는 쪽은
        `lock_account`나 `lock_system_admin`으로 그 줄을 잠근 같은 트랜잭션 안에서 불러, 끊는 도중에
        새 로그인이 끼어들지 못하게 한다."""
        ...

    async def set_failures(
        self, name: str, failed_attempts: int, locked_until: datetime | None
    ) -> None:
        """연속 틀린 횟수와 잠겨 풀리는 시각을 적는다. 부르는 쪽이 그 줄을 잠근 같은 트랜잭션에서
        부른다."""
        ...

    async def clear_failures(self, name: str, *, new_password_hash: str | None = None) -> None:
        """틀린 횟수와 잠금을 지운다. `new_password_hash`를 주면 해시도 그것으로 바꾼다(로그인에
        성공해 다시 해시한 때)."""
        ...

    async def add_login_session(self, session: LoginSession, refresh_token_hash: str) -> None:
        """로그인 한 건과 그 첫 갱신용 번호(해시)를 한 번에 더한다."""
        ...

    async def end_login(self, session_id: UUID, ended_at: datetime) -> None:
        """그 로그인 한 건을 끊는다. 이미 끊긴 것은 끊은 시각을 바꾸지 않는다."""
        ...

    async def lock_refresh_target(self, token_hash: str) -> RefreshTarget | None:
        """갱신용 번호(해시)가 속한 로그인 한 건의 줄을 잠가 읽고, 잠근 뒤에 그 번호의 쓴 시각을
        읽는다. 같은 번호로 동시에 온 갱신은 이 잠금에서 차례로 서고, 뒤의 요청은 앞의 요청이 적은
        쓴 시각을 본다. 모르는 번호이거나 잠그기 전에 그 로그인이 지워졌으면 `None`이다. 계정 줄은
        잠그지 않는다. 계정을 잠근 채 로그인을 끊는 쪽과 순서가 엇갈려 교착하지 않게 하려는
        것이다."""
        ...

    async def mark_refresh_token_used(self, token_hash: str, used_at: datetime) -> None:
        """그 번호를 쓴 것으로 적는다. 쓴 시각은 처음 쓴 때 한 번만 적고, 이미 적혀 있으면 바꾸지
        건드리지 않는다."""
        ...

    async def add_refresh_token(
        self, session_id: UUID, token_hash: str, created_at: datetime
    ) -> None:
        """그 로그인 한 건에 새 갱신용 번호(해시)를 더한다."""
        ...

    async def touch_login(self, session_id: UUID, refreshed_at: datetime) -> None:
        """그 로그인 한 건의 마지막 갱신 시각을 적는다."""
        ...

    async def delete_ended_logins(
        self, name: str, *, now: datetime, idle: timedelta, total: timedelta
    ) -> None:
        """그 계정의 끝난 로그인(끊겼거나, 마지막 갱신 뒤 `idle`이 지났거나, 로그인한 뒤 `total`이
        지난 것)을 지운다. 그 로그인의 갱신용 번호도 함께 지워진다."""
        ...

    async def list_accounts(self) -> list[OperatorAccount]:
        """모든 계정을 낸다. 비활성 계정도 든다. 시스템 관리자를 먼저, 나머지를 이름의 글자 코드
        순서로 낸다."""
        ...

    async def set_disabled_at(self, name: str, disabled_at: datetime | None) -> None:
        """비활성으로 바꾼 시각을 적는다. `None`이면 활성으로 되돌린다. 부르는 쪽이 그 줄을 잠근
        같은 트랜잭션에서 부른다."""
        ...

    async def end_other_logins_of(
        self, name: str, keep_session_id: UUID, ended_at: datetime
    ) -> None:
        """그 계정의 아직 끊기지 않은 로그인 가운데 `keep_session_id`가 아닌 것을 모두 끊는다.
        `end_logins_of`처럼 계정 줄의 잠금을 스스로 잡지 않는다."""
        ...

    async def add_password_link(self, link: PasswordLink) -> None: ...

    async def get_password_link(self, token_hash: str) -> PasswordLink | None:
        """잠그지 않고 읽는다. 없으면 `None`이다."""
        ...

    async def lock_password_link(self, token_hash: str) -> PasswordLink | None:
        """링크의 줄을 잠가 읽는다. 기다렸다가 잠그므로 앞 요청이 적은 쓴 시각과 못 쓰게 한 시각을
        본다. 없으면 `None`이다. 계정 줄과 함께 잡을 때는 계정 줄을 먼저 잠근다(링크를 다시 만들거나
        계정을 비활성으로 바꾸는 쪽이 같은 차례로 잡아 교착하지 않게 하려는 것이다)."""
        ...

    async def mark_password_link_used(self, token_hash: str, used_at: datetime) -> None: ...

    async def revoke_unused_links_of(self, name: str, revoked_at: datetime) -> None:
        """그 계정의 쓰지 않았고 아직 못 쓰게 하지 않은 링크를 모두 못 쓰게 한다. 쓴 링크와 이미
        못 쓰게 한 링크의 시각은 바꾸지 않는다."""
        ...

    async def get_signing_key(self) -> SigningKey | None: ...

    async def add_signing_key_if_absent(self, key: SigningKey) -> None:
        """키가 없을 때만 넣는다. 있으면 그대로 둔다."""
        ...

    async def replace_signing_key(self, key: SigningKey) -> None:
        """저장된 키를 이 키로 바꾼다. 없으면 넣는다."""
        ...

    async def add_login_event(self, event: LoginEvent) -> None: ...

    async def login_events_report(self, since: datetime, limit: int) -> LoginEventsReport:
        """`since` 이후의 로그인 기록을 최근 것부터 `limit`줄까지 낸다. 넘쳐서 빠진 줄의 수와
        `since` 이후 전체의 종류별 건수도 함께 낸다(진단 묶음의 `login_events`). 비밀번호 해시와
        갱신용 번호, 비밀번호 링크는 읽지 않는다."""
        ...


class BackupScheduleStore(Protocol):
    """백업 예약의 표(`backup_schedules`)."""

    async def name_of(self, schedule_id: UUID) -> str | None:
        """그 예약의 이름. 지워진 예약이면 `None`이다."""
        ...

    async def name_if_enabled(self, schedule_id: UUID) -> str | None:
        """그 예약의 이름. 지워졌거나 꺼진 예약이면 `None`이다. 대기 중이던 예약의 작업을 맡은 쪽이
        그 작업으로 백업을 만들지 정한다."""
        ...

    async def lock_enabled(self, schedule_id: UUID) -> BackupSchedule | None:
        """그 예약 하나를 행 잠금(키를 건드리지 않는 잠금)을 걸어 읽는다. 지워졌거나 꺼진 예약이면
        `None`이다. 보관 개수를 읽어 보관 정리를 하는 쪽이 그 예약이 아직 켜져 있는지 함께 보고,
        정리를 마칠 때까지 트랜잭션을 쥔다. 그동안 예약을 끄거나 지우는 요청(`lock_by_name`, 삭제)과
        같은 예약의 다른 정리는 이 트랜잭션이 끝나기를 기다린다."""
        ...

    async def lock_due(self, now: datetime) -> list[BackupSchedule]:
        """켜져 있고 다음 실행 시각이 `now`와 같거나 지난 예약을 행 잠금(키를 건드리지 않는
        잠금)을 걸어 낸다. 다음 실행 시각이 오래된 예약부터, 같으면 이름의 글자 코드 순서다. 다른
        연결이 잡은 행은 기다리지 않고 건너뛴다. 예약을 끄거나 고치는 요청(`lock_by_name`)이 잡은
        행이 그렇다."""
        ...

    async def set_next_run_at(self, schedule_id: UUID, next_run_at: datetime) -> bool:
        """켜진 예약의 다음 실행 시각을 적는다. 꺼졌거나 지워진 예약에는 적지 않고 거짓이다."""
        ...

    async def list_all(self) -> list[BackupSchedule]:
        """모든 예약을 이름의 차례(글자 코드 순서)로 낸다."""
        ...

    async def lock_by_name(self, name: str) -> BackupSchedule | None:
        """그 이름의 예약을 행 잠금을 걸어 읽는다. 같은 예약을 고치는 요청들이 서로의 값을 읽은
        값으로 되돌리지 않게 한다. 없으면 `None`이다."""
        ...

    async def add(self, schedule: BackupSchedule) -> None:
        """예약을 넣는다. 같은 이름이 이미 있으면 `BackupScheduleNameTakenError`다."""
        ...

    async def update(self, schedule: BackupSchedule) -> None:
        """그 ID의 예약의 일정, 보관 개수, 켜짐 여부, 다음 실행 시각, 고친 때를 바꾼다. 이름은
        바꾸지 않는다."""
        ...

    async def delete(self, schedule_id: UUID) -> None:
        """예약을 지운다. 그 예약이 만든 백업과 실패 기록은 백업 폴더에 있어 건드리지 않는다."""
        ...


class EvaluationSetStore(Protocol):
    """평가 세트의 표(`eval_sets`)."""

    async def add(self, evaluation_set: EvaluationSet) -> None:
        """세트를 넣는다. 같은 이름이 이미 있으면 `EvaluationSetNameTakenError`다."""
        ...

    async def get(self, set_id: UUID) -> EvaluationSet | None:
        """세트 하나. 없으면 `None`이다."""
        ...

    async def list_recent(self, limit: int, after: UUID | None) -> list[EvaluationSet]:
        """최근에 만든 세트부터 `limit`건까지 낸다. `after`를 주면 그 ID의 세트보다 먼저 만든
        것부터다. 그 ID의 세트가 삭제됐어도 이어 읽는다."""
        ...

    async def lock(self, set_id: UUID) -> EvaluationSet | None:
        """세트를 행 잠금을 걸어 읽는다. 세트를 고치거나 삭제하는 요청이 서로를 기다리게 한다.
        없으면 `None`이다. 잠금 차례는 지식베이스 뒤, 평가 일정 앞이다(eval-screen 명세)."""
        ...

    async def lock_shared(self, set_id: UUID) -> EvaluationSet | None:
        """세트를 함께 읽는 잠금(`FOR SHARE`)을 걸어 읽는다. 여럿이 함께 잡을 수 있고 `lock`은 이
        잠금이 풀리기를 기다린다. 기대 근거의 확인 결과를 적는 작업 단위가 부른다. 없으면
        `None`이다."""
        ...

    async def find_last_evaluated_knowledge_base(self, set_id: UUID) -> UUID | None:
        """그 세트로 가장 최근에 평가를 시작한 지식베이스의 ID. 대기 중인 실행과 한 번이라도 돌기
        시작한 실행만 센다. 일정의 회차가 시작하지 못하고 남긴 실행은 들지 않는다. 그런 실행이
        없으면 `None`이다."""
        ...

    async def list_evaluated_knowledge_bases(self, set_id: UUID) -> list[UUID]:
        """그 세트로 평가를 돌렸거나 돌리려고 대기 중인 지식베이스의 ID. 지식베이스마다 한 번이고
        차례는 정하지 않는다. 세는 실행은 `find_last_evaluated_knowledge_base`와 같다."""
        ...

    async def count(self) -> int:
        """평가 세트의 수."""
        ...

    async def update(self, evaluation_set: EvaluationSet) -> None:
        """그 ID의 세트의 이름과 설명을 바꾼다. "수정한 때"는 바꾸지 않는다. 다른 세트의 이름과
        겹치면 `EvaluationSetNameTakenError`다."""
        ...

    async def delete(self, set_id: UUID) -> None:
        """세트를 삭제한다. 딸린 질의, 기대 근거, 평가 실행, 평가 일정은 데이터베이스가 함께
        삭제한다."""
        ...

    async def touch(self, set_id: UUID, modified_at: datetime) -> None:
        """세트의 "수정한 때"를 바꾼다. 질의나 기대 근거가 바뀐 요청이 부른다."""
        ...


class EvaluationQueryStore(Protocol):
    """평가 세트의 질의와 기대 근거의 표(`eval_queries`, `eval_evidence`).

    쓰는 메서드를 부르기 전에 세트 행을 잠근다(`EvaluationSetStore.lock`). 한 세트의 질의를
    더하고 고치는 요청이 차례로 돌아 질의 수의 상한과 차례가 어긋나지 않는다. 확인 결과를 적는
    `record_checks`만은 세트 행을 함께 읽는 잠금으로 잡고 부른다."""

    async def count(self, set_id: UUID) -> int:
        """세트의 질의 수."""
        ...

    async def list_tags(self, set_id: UUID) -> list[str]:
        """세트의 질의에 붙은 꼬리표를 한 번씩, 글자 순으로 낸다."""
        ...

    async def next_position(self, set_id: UUID) -> int:
        """세트의 맨 뒤에 붙일 차례."""
        ...

    async def list_fingerprints(self, set_id: UUID) -> list[str]:
        """세트의 질의마다의 지문. 차례는 정하지 않는다."""
        ...

    async def add(self, query: EvaluationQuery) -> None:
        """질의와 그 기대 근거를 넣는다."""
        ...

    async def add_many(self, queries: Sequence[EvaluationQuery]) -> None:
        """질의 여럿과 그 기대 근거를 넣는다. CSV 올리기가 한 번에 1,000건을 넣을 수 있다."""
        ...

    async def delete_all(self, set_id: UUID) -> None:
        """세트의 질의를 모두 삭제한다. 기대 근거도 함께 삭제된다."""
        ...

    async def get(self, set_id: UUID, query_id: UUID) -> EvaluationQuery | None:
        """그 세트의 질의 하나. 없거나 다른 세트의 것이면 `None`이다."""
        ...

    async def list_page(
        self, set_id: UUID, query_filter: QueryFilter, limit: int | None, after: UUID | None
    ) -> list[EvaluationQuery]:
        """조건에 맞는 질의를 세트 안의 차례로 `limit`건까지 낸다. `after`를 주면 그 ID의 질의보다
        뒤의 것부터다. 그 ID의 질의가 삭제됐어도 이어 읽는다. 질의마다 기대 근거는 모두 싣는다.
        `limit`이 `None`이면 끝까지 낸다."""
        ...

    async def replace(self, query: EvaluationQuery) -> None:
        """그 ID의 질의의 글, 문체, 꼬리표, 지문과 기대 근거를 바꾼다. 차례는 바꾸지 않는다."""
        ...

    async def delete(self, query_id: UUID) -> None:
        """질의를 삭제한다. 기대 근거는 데이터베이스가 함께 삭제한다."""
        ...

    async def list_set_evidence(self, set_id: UUID) -> list[StoredEvidence]:
        """세트의 기대 근거 행을 모두 낸다."""
        ...

    async def list_query_evidence(self, query_ids: Sequence[UUID]) -> list[StoredEvidence]:
        """그 질의들의 기대 근거 행을 낸다."""
        ...

    async def record_checks(self, checks: Mapping[UUID, LocationCheck]) -> None:
        """기대 근거 행의 ID마다 확인 결과를 적는다. 행은 ID 순으로 잠그고, 없어진 행은
        지나간다. 부르기 전에 세트 행을 `EvaluationSetStore.lock_shared`로 잡는다."""
        ...

    async def find_documents(
        self, locators: Iterable[tuple[str, str]]
    ) -> dict[tuple[str, str], EvidenceDocument]:
        """(원천 이름, 문서 키)마다 그 문서의 지금 상태를 낸다. 삭제된 문서도 들고, 원천이나 문서의
        행이 없으면 그 짝은 결과에 없다."""
        ...


class EvaluationScheduleStore(Protocol):
    """평가 일정의 표(`eval_schedules`, eval-screen 명세 "일정과 알림"). 일정 행은 잠금 순서에서
    지식베이스와 세트 행 뒤, 실행 행 앞이다."""

    async def add(self, schedule: EvaluationSchedule) -> None:
        """일정을 넣는다. 그 짝에 일정이 이미 있으면 `EvaluationScheduleExistsError`다."""
        ...

    async def lock(self, schedule_id: UUID) -> EvaluationSchedule | None:
        """일정 행을 `FOR UPDATE`로 잠그고 낸다. 없으면 `None`이다."""
        ...

    async def update(self, schedule: EvaluationSchedule) -> None:
        """그 ID의 일정의 때, 잴 곳, 켜짐, 다음 실행 시각, 켠 때, 폭, 고친 때를 바꾼다."""
        ...

    async def set_next_run_at(self, schedule_id: UUID, next_run_at: datetime) -> None:
        """잠근 일정의 다음 실행 시각을 옮긴다. 고친 때는 바꾸지 않는다."""
        ...

    async def delete(self, schedule_id: UUID) -> None:
        """일정을 삭제한다. 그 일정으로 돈 실행의 일정 칸은 데이터베이스가 비운다."""
        ...

    async def list_due(self, now: datetime) -> list[EvaluationSchedule]:
        """켜져 있고 다음 실행 시각이 `now` 이전인 일정을 오래된 순서로 낸다. 잠그지 않는다."""
        ...

    async def list_for_pairs(
        self, pairs: Collection[tuple[UUID, UUID]]
    ) -> list[EvaluationSchedule]:
        """(평가 세트, 지식베이스) 짝들의 일정을 낸다."""
        ...


class EvaluationRunStore(Protocol):
    """평가 실행과 그 질의의 사본(eval-screen 명세 "평가 실행"). 실행의 행은 잠금 순서에서 세트와
    일정 행 뒤, 작업 행 앞이다."""

    async def add(self, run: EvaluationRun, queries: Sequence[RunQuery]) -> None:
        """실행 하나와 시작할 때 뜬 질의의 사본을 넣는다. 일정의 회차가 시작하지 못하고 남기는
        실행은 끝난 때와 까닭을 담은 채 사본 없이 넣는다."""
        ...

    async def lock_by_schedule(self, schedule_id: UUID) -> None:
        """그 일정으로 돈 실행 행을 ID 순으로 잠근다. 일정을 삭제하기 전에 부른다. 삭제가
        데이터베이스에 그 행들의 일정 칸을 비우게 하기 때문이다."""
        ...

    async def get(self, run_id: UUID) -> EvaluationRun | None: ...

    async def lock(self, run_id: UUID) -> EvaluationRun | None:
        """실행 행을 `FOR UPDATE`로 잠그고 낸다. 평가 작업이 쓰는 작업 단위는 모두 이것을 먼저
        부르고 작업 행(`hold_attempt`)을 마지막에 잠근다."""
        ...

    async def list_recent(
        self, run_filter: RunFilter, limit: int, after: UUID | None
    ) -> list[EvaluationRun]:
        """최근에 요청한 것부터 `limit`건. `after`는 앞 쪽의 마지막 실행이다."""
        ...

    async def list_queries(self, run_id: UUID) -> list[RunQuery]:
        """실행이 뜬 질의의 사본을 세트 안의 차례로 낸다. 잰 질의는 결과가 든다."""
        ...

    async def record_start(
        self,
        run_id: UUID,
        settings: RunSettings,
        now: datetime,
        *,
        eval_set_name: str,
        knowledge_base_name: str,
    ) -> None:
        """대기 중인 실행을 평가 중으로 바꾸고 시작한 때와 설정, 그때의 세트와 지식베이스 이름을
        적는다."""
        ...

    async def count_document_only_evidence(self, run_id: UUID) -> int:
        """질의 사본에 든 기대 근거 가운데 문서만 가리키는 것의 수. 평가할 수 없음으로 남은 질의의
        것은 지표에 들지 않아 세지 않는다. 아직 재지 않은 질의의 것은 센다."""
        ...

    async def list_query_tags(self, run_id: UUID) -> Sequence[str]:
        """질의 사본에 쓰인 꼬리표를 겹침 없이 이름 순으로 낸다."""
        ...

    async def count_missed_by_cause(self, run_id: UUID) -> Mapping[MissCause, int]:
        """놓친 질의를 떨어진 곳마다 센다. 놓친 질의가 없는 곳은 들지 않는다."""
        ...

    async def save_results(self, results: Mapping[UUID, QueryResult]) -> None:
        """질의 사본의 UUID마다 결과를 적는다."""
        ...

    async def add_hits(self, run_query_id: UUID, hits: Sequence[RunHit]) -> None:
        """질의 사본 하나의 결과에 든 조각의 줄을 넣는다. 그 실행 행을 잠근 작업 단위에서 부른다."""
        ...

    async def get_query(self, run_id: UUID, run_query_id: UUID) -> RunQuery | None:
        """그 실행의 질의 사본 하나. 다른 실행의 것이거나 없으면 `None`이다."""
        ...

    async def list_query_page(
        self, run_id: UUID, query_filter: RunQueryFilter, limit: int, after: UUID | None
    ) -> list[RunQuery]:
        """거른 질의 사본을 세트 안의 차례로 `limit`건 낸다. `after`는 앞 쪽의 마지막 사본이다."""
        ...

    async def list_hits(self, run_query_id: UUID) -> list[RunHit]:
        """질의 하나의 조각 줄을 마지막 단계의 순위부터 낸다."""
        ...

    async def list_reranked_top(self, run_id: UUID, rank_limit: int) -> dict[UUID, list[RunHit]]:
        """질의 사본의 UUID마다 리랭크 뒤 순위가 `rank_limit` 안인 줄을 그 순위대로 낸다. 글은 싣지
        않는다(`section`과 `text`는 `None`이다)."""
        ...

    async def erase_hit_texts(self, document_ids: Sequence[UUID]) -> None:
        """그 문서들의 줄에서 글과 절 경로를 비운다. 비울 줄이 든 실행 행을 ID 순으로 먼저 잠근다.
        순위, 점수, 문서 이름은 남는다. 문서를 완전히 지우는 작업 단위에서 그 문서 행을 잠근 뒤에
        부른다."""
        ...

    async def delete_expired(self, finished_before: datetime, limit: int) -> int:
        """끝난 때가 `finished_before` 이전이거나 같은 실행을 `limit`개까지 지우고 수를 낸다. 끝남,
        실패, 취소, 시작하지 않음 가운데 기준 실행이 아니고, 그 짝(평가 세트와 지식베이스)의 가장
        최근에 끝까지 돈 실행이 아니며, 켜진 일정의 표시가 근거로 삼는 실행(그 일정으로 돈 끝까지
        돈 가장 최근 것과, 끝까지 돌았거나 실패한 가장 최근 것. 둘 다 마지막으로 켠 뒤에 끝난 것
        가운데서다)도 아닌 것만 지운다. 고른 행을 ID
        순으로 잠근 뒤 조건을 다시 보고 지운다."""
        ...

    async def complete(self, run_id: UUID, metrics: RunMetrics, now: datetime) -> None:
        """실행을 끝남으로 닫고 지표의 요약을 적는다. 잰 수는 결과가 적힌 질의의 수다."""
        ...

    async def fail(
        self,
        run_id: UUID,
        code: ErrorCode,
        now: datetime,
        *,
        changed_index_version_number: int | None = None,
    ) -> None:
        """실행을 실패로 닫고 까닭의 코드와 잰 수를 적는다. 색인 버전이 바뀌어 닫을 때는 바뀐 뒤의
        번호를 함께 적는다."""
        ...

    async def cancel(self, run_id: UUID, by: Starter, now: datetime) -> None:
        """실행을 취소됨으로 닫고 누가 취소했는지, 취소한 때, 끝난 때(같은 시각), 잰 수를
        적는다. 실행 행을 잠근 뒤 대기 중이거나 도는 실행에 부른다."""
        ...

    async def delete(self, run_id: UUID) -> None:
        """실행과 그 질의의 사본을 지운다. 실행 행을 잠근 뒤 끝난 실행에 부른다."""
        ...

    async def lock_pair(self, eval_set_id: UUID, knowledge_base_id: UUID) -> None:
        """그 짝의 실행 행을 ID 순으로 `FOR UPDATE`로 잠근다. 기준 표시를 옮기기 전에 부른다."""
        ...

    async def set_baseline(self, run: EvaluationRun, now: datetime) -> None:
        """그 실행을 짝의 기준 실행으로 적고 정한 때를 남긴다. 앞의 기준 실행은 표시와 때를
        비운다. `lock_pair`를 부른 작업 단위에서 부른다."""
        ...

    async def list_pairs(self) -> list[RunPair]:
        """실행이나 일정이 하나라도 있는 짝을 낸다. 가장 최근에 요청한 실행(실행이 없으면 일정을
        만든 때)이 있는 짝이 앞이다."""
        ...

    async def list_baselines(self, pairs: Collection[tuple[UUID, UUID]]) -> list[EvaluationRun]:
        """(평가 세트, 지식베이스) 짝들의 기준 실행. 기준이 없는 짝은 결과에 없다."""
        ...

    async def list_latest_completed(
        self, pairs: Collection[tuple[UUID, UUID]], *, scope: RerankScope = RerankScope.ANY
    ) -> list[EvaluationRun]:
        """짝마다 가장 최근에 끝까지 돈 실행. `scope`가 좁힌 실행 가운데 고른다. 그런 실행이 없는
        짝은 결과에 없다."""
        ...

    async def list_trend_runs(
        self, pairs: Collection[tuple[UUID, UUID]], limit: int
    ) -> list[TrendRun]:
        """짝마다 대기 중이거나 도는 것을 뺀, 가장 최근에 요청한 실행 `limit`건을 요청한 차례로
        낸다. 지표의 흐름 그래프에 드는 것이고 질의 수는 세지 않는다."""
        ...

    async def list_active(self, pairs: Collection[tuple[UUID, UUID]]) -> list[EvaluationRun]:
        """그 짝들의 대기 중이거나 도는 실행을 요청한 차례로 낸다."""
        ...

    async def list_latest_scheduled(self, statuses: Collection[RunStatus]) -> list[EvaluationRun]:
        """켜진 일정마다, 마지막으로 켠 뒤에 끝난 그 일정의 실행 가운데 상태가 `statuses`인
        가장 최근 것. 그런 실행이 없는 일정은 결과에 없다. `delete_expired`가 남기는 실행과 같은
        규칙이다."""
        ...

    async def list_scored_queries(self, run_ids: Collection[UUID]) -> dict[UUID, list[ScoredQuery]]:
        """실행의 UUID마다 질의 사본의 지문과 결과를 세트 안의 차례로 낸다. 사본이 없는 실행은
        결과에 없다."""
        ...

    async def count_waiting_ahead(self, run: EvaluationRun) -> int:
        """이 실행보다 먼저 요청했고 아직 대기 중인 실행의 수."""
        ...

    async def list_running(self) -> list[EvaluationRun]:
        """지금 도는 실행을 요청한 차례로 낸다."""
        ...

    async def count_queue(self) -> QueueCounts:
        """설치 전체에서 지금 도는 평가와 판정의 수와 기다리는 수."""
        ...

    async def queue_judgment(self, run_id: UUID, job_id: UUID, identity: JudgeIdentity) -> None:
        """판정을 대기로 적고 판정 작업의 UUID와 모델과 지시문의 버전을 적는다. 앞 판정의 까닭과
        끝난 때는 비운다. 실행 행을 잠근 뒤 부른다."""
        ...

    async def clear_verdicts(self, run_id: UUID) -> None:
        """조각의 줄에 적힌 판정값과 판정에서 뺀 표시를 모두 비운다. 실행 행을 잠근 뒤
        부른다."""
        ...

    async def count_verdicts(self, run_id: UUID) -> int:
        """판정값이 선 줄의 수. 판정에서 뺀 줄도 센다. 한 판정 작업이 도는 동안에는 줄지 않아, 그
        시도가 새로 저장한 것이 있는지를 본다."""
        ...

    async def skip_judgment(self, run_id: UUID, reason: ErrorCode) -> None:
        """걸어 둔 판정을 건너뜀으로 적고 까닭을 남긴다."""
        ...

    async def start_judgment(self, run_id: UUID) -> None:
        """대기 중인 판정을 판정 중으로 바꾼다."""
        ...

    async def finish_judgment(
        self,
        run_id: UUID,
        status: JudgmentStatus,
        now: datetime,
        *,
        code: ErrorCode | None = None,
        category: JudgeFailureCategory | None = None,
    ) -> None:
        """판정을 끝남, 실패, 멈춤 가운데 하나로 닫고 끝난 때와 까닭(`code`)과 갈래를 적는다.
        실행 행을 잠근 뒤 부른다."""
        ...

    async def cancel_judgment(self, run_id: UUID, now: datetime) -> None:
        """판정을 판정 취소됨으로 적고 작업의 UUID를 비운다. 실행 행을 잠근 뒤 부른다."""
        ...

    async def list_judgment_candidates(self, run_id: UUID) -> list[JudgmentCandidate]:
        """평가할 수 있는 질의마다 마지막 단계의 위쪽 `JUDGED_RANKS`개 조각의 줄을 세트 안의 차례,
        순위의 차례로 낸다. 조각의 글과 그 문서의 지금 모습을 담는다."""
        ...

    async def read_judgment_candidates(self, hit_ids: Collection[UUID]) -> list[JudgmentCandidate]:
        """그 줄들을 지금 다시 읽는다. 요청을 보내기 바로 전에 글과 문서를 다시 보는 데 쓴다.
        지워진 줄은 결과에 없다."""
        ...

    async def set_verdicts(self, verdicts: Mapping[UUID, bool]) -> None:
        """조각의 줄마다 판정값을 적는다."""
        ...

    async def mark_judgment_exclusions(
        self, excluded: Collection[UUID], included: Collection[UUID] = ()
    ) -> None:
        """`excluded`의 줄은 판정에서 뺀 것으로, `included`의 줄은 빼지 않은 것으로 적는다."""
        ...

    async def judgment_tallies(self, run_ids: Collection[UUID]) -> dict[UUID, JudgmentTally]:
        """실행마다 판정의 진행과 참고 숫자의 재료. 판정할 조각이 없는 실행은 결과에 없다."""
        ...

    async def lock_for_deletion(self, owner: RunOwner) -> list[EvaluationRun]:
        """세트나 지식베이스를 삭제하기 전에 딸린 일정 행과 실행 행을 각각 ID 순으로 `FOR UPDATE`로
        잠그고, 아직 끝나지 않은 실행을 낸다."""
        ...

    async def deletion_impact(self, owner: RunOwner) -> DeletionImpact:
        """삭제 확인 창이 쓰는 것: 함께 삭제되는 실행과 일정의 수, 삭제를 막는 실행."""
        ...


class RerankScoreStore(Protocol):
    """리랭크 점수의 기록(eval-screen 명세 "평가 실행"). 질의의 글과 조각의 글은 sha256 지문으로만
    가리키고 글은 담지 않는다. 잠금 순서 밖의 행이라, 열쇠의 순서로 고치고 지운 뒤에는 순서가 있는
    행을 새로 잠그지 않는다."""

    async def find(
        self, model: str, query_sha256: str, text_sha256s: Collection[str]
    ) -> dict[str, float]:
        """조각 글의 지문마다 기록된 점수를 낸다. 기록이 없는 지문은 결과에 없다."""
        ...

    async def save(
        self, model: str, query_sha256: str, scores: Mapping[str, float], used_at: datetime
    ) -> None:
        """조각 글의 지문마다 점수를 적고 마지막으로 쓰인 때를 고친다. 열쇠의 순서로 쓴다."""
        ...

    async def delete_unused(self, used_before: datetime, limit: int) -> int:
        """마지막으로 쓰인 때가 `used_before` 이전이거나 같은 기록을 `limit`개까지 지우고 수를
        낸다."""
        ...


class JudgmentRecordStore(Protocol):
    """판정의 기록(eval-screen 명세 "LLM 관련성 판정"). 질의의 글과 조각의 글은 sha256 지문으로만
    가리키고 글은 담지 않는다. 모델과 지시문의 버전이 다르면 다른 기록이다. 잠금 순서 밖의 행이라,
    열쇠의 순서로 고치고 지운 뒤에는 순서가 있는 행을 새로 잠그지 않는다."""

    async def find(
        self, identity: JudgeIdentity, keys: Collection[tuple[str, str]]
    ) -> dict[tuple[str, str], bool]:
        """(질의 지문, 조각 글 지문)마다 기록된 판정값을 낸다. 기록이 없는 열쇠는 결과에 없다."""
        ...

    async def save(
        self, identity: JudgeIdentity, verdicts: Mapping[tuple[str, str], bool], used_at: datetime
    ) -> None:
        """열쇠마다 판정값을 적고 마지막으로 쓰인 때를 고친다. 열쇠의 순서로 쓴다."""
        ...

    async def delete_unused(self, used_before: datetime, limit: int) -> int:
        """마지막으로 쓰인 때가 `used_before` 이전이거나 같은 기록을 `limit`개까지 지우고 수를
        낸다."""
        ...


class Transaction(Protocol):
    """작업 단위 안에서 얻는 열셋의 포트. 한 연결의 한 트랜잭션을 공유한다."""

    @property
    def catalog(self) -> Catalog: ...

    @property
    def documents(self) -> DocumentStore: ...

    @property
    def index(self) -> VectorIndex: ...

    @property
    def jobs(self) -> JobQueue: ...

    @property
    def sync_records(self) -> SyncRecordStore: ...

    @property
    def operators(self) -> OperatorStore: ...

    @property
    def backup_schedules(self) -> BackupScheduleStore: ...

    @property
    def evaluation_sets(self) -> EvaluationSetStore: ...

    @property
    def evaluation_queries(self) -> EvaluationQueryStore: ...

    @property
    def evaluation_runs(self) -> EvaluationRunStore: ...

    @property
    def evaluation_schedules(self) -> EvaluationScheduleStore: ...

    @property
    def rerank_scores(self) -> RerankScoreStore: ...

    @property
    def judgment_records(self) -> JudgmentRecordStore: ...


class UnitOfWork(Protocol):
    """트랜잭션의 경계. 블록을 예외 없이 나가면 커밋이고 예외로 나가면 롤백이다.

    명시적 `commit()`은 두지 않는다. 두 길이 있으면 한쪽을 잊는다. 산문에서는 "작업 단위"라 쓰고
    대기열의 "작업"과 가른다(GLOSSARY.md 작업 항목).
    """

    def begin(self) -> AbstractAsyncContextManager[Transaction]: ...


class ToolStderr(StrEnum):
    """데이터베이스 도구가 표준 오류에 낸 글을 보낼 곳. 부르는 쪽이 고른다.

    그 글에는 접속 주소와 문서의 내용이 들 수 있어 로그, 작업 기록, 실패 기록 어디에도 싣지
    않는다. 명령으로 칠 때만 명령을 친 사람이 까닭을 봐야 하므로 터미널로 보낸다(backup-upgrade
    명세 "오류 코드와 로그", "복원").
    """

    DISCARD = "discard"
    TERMINAL = "terminal"


class DatabaseTools(Protocol):
    """데이터베이스를 뜨고 되돌리는 도구 셋(`pg_dump`, `pg_restore`, `psql`)을 다루는 포트.
    프로세스를 띄우는 일은 어댑터만 안다(backup-upgrade 명세 "층과 의존성"). 부르는 동안 스레드가
    막히므로 이벤트 루프 밖의 스레드에서 부른다. 도구가 실패하면 `DatabaseToolError`를 올린다."""

    def dump(
        self, *, stderr: ToolStderr = ToolStderr.DISCARD, cancel: threading.Event | None = None
    ) -> Generator[bytes, None, None]:
        """데이터베이스를 한 시점의 덤프(`pg_dump -Fc`)로 떠 그 바이트의 흐름으로 낸다. 검색 사본의
        상태와 반영 대기 표시의 표는 모양만 담고 내용은 담지 않는다. 흐름을
        끝까지 읽은 뒤에 도구가 실패했으면 그때 올린다. 흐름을 닫으면 도구를 멈춘다. `cancel`이
        서면 도구가 조각을 내지 않고 있어도 도구를 멈추고, 읽던 쪽은 도구의
        실패(`DatabaseToolError`)를 받는다. 흐름은 읽는 스레드가 쥐고 있어 다른 스레드가 닫지
        못하므로, 읽다가 막힌 쪽을 깨우려고 이 알림을 따로 받는다."""
        ...

    def verify(self, dump: Iterable[bytes], *, stderr: ToolStderr = ToolStderr.DISCARD) -> None:
        """덤프를 끝까지 풀어 본다(`pg_restore -f /dev/null`). 데이터베이스를 건드리지 않는다. 끝이
        잘린 덤프를 잡으면 `DatabaseToolError`를 올린다."""
        ...

    def restore(
        self,
        dump: Iterable[bytes],
        *,
        after_dump_sql: str | None = None,
        stderr: ToolStderr = ToolStderr.DISCARD,
    ) -> bytes:
        """덤프로 데이터베이스를 한 트랜잭션으로 되돌린다. `public` 스키마를 지우고 덤프를 넣은 뒤
        `after_dump_sql`이 있으면 같은 트랜잭션에서 넣는다. 도구가 실패하면 데이터베이스는 되돌리기
        전 그대로이고 `DatabaseToolError`를 올린다. `dump`를 내는 쪽이 올린 예외는 그대로 올라오며,
        그때도 데이터베이스는 그대로다. 덤프의 SQL이 `search_path`를 비워 두므로 `after_dump_sql`의
        표 이름에는 `public.`을 붙인다. 성공하면 `psql`이 표준 출력에 낸 바이트를 낸다. 덤프의
        SQL이 내는 몇 줄과 `after_dump_sql`이 내는 글이 든다(`RestoreTouch`가 거기서 손댄 것을
        읽는다). 표준 오류와 달리 접속 주소를 싣지 않는다."""
        ...


class BackupWriter(Protocol):
    """만드는 중인 백업 파일(`<줄기>.backup.partial`) 하나에 멤버를 쓰는 포트. 압축하지 않는 zip이고
    4GiB를 넘는 크기도 쓴다("백업 파일"). 멤버마다 쓰면서 센 sha256과 바이트 수를 낸다. 쓰지 못하면
    `BackupFolderError`(남은 자리가 없으면 `BackupFolderFullError`)를 올린다. 멤버로 흘려 넣는 쪽이
    올린 예외는 그대로 올라온다. 부르는 동안 스레드가 막힌다."""

    def write_small(self, name: str, data: bytes) -> MemberDigest:
        """크기를 아는 멤버를 한 번에 쓴다. 머리 정보처럼 파일의 앞머리만 읽어 얻어야 하는 첫 멤버에
        쓴다. 멤버의 머리에 크기가 적힌다."""
        ...

    def write_stream(self, name: str, chunks: Iterable[bytes]) -> MemberDigest:
        """크기를 모르는 흐름을 멤버로 흘려 넣는다."""
        ...

    def finish(self) -> None:
        """zip의 목차를 쓰고 파일을 닫아 디스크에 내려쓴다."""
        ...

    def abort(self) -> None:
        """파일을 닫기만 한다(이어 지울 수 있게). 이미 닫았으면 아무것도 하지 않는다."""
        ...


class BlobSource(Protocol):
    """백업이 복사할 원본을 읽는 포트. 파일 저장소의 `blobs/<문서 UUID>/<원본 UUID>`를 훑는다.
    부르는 동안 스레드가 막히므로 이벤트 루프 밖의 스레드에서 부른다."""

    def keys(self) -> list[str]:
        """지금 파일 저장소에 있는 원본의 키를 차례대로 낸다."""
        ...

    def read_chunks(self, key: str) -> Iterator[bytes]:
        """원본 하나를 조각으로 읽는다. 열 때 이미 없으면 `BlobVanishedError`, 읽지 못하면
        `BlobCopyError`를 올린다."""
        ...


class BackupFolder(Protocol):
    """백업 폴더(`RAG_BACKUP_DIR`)를 다루는 포트(backup-upgrade 명세 "층과 의존성"). 폴더에는 세
    꼴의 파일만 둔다(`domain/backups.py`). 부르는 동안 스레드가 막히므로 이벤트 루프 밖의
    스레드에서 부른다. 파일을 읽거나 쓰거나 지우지 못하면 `BackupFolderError`를 올린다."""

    def create_partial(self, stem: BackupStem) -> BackupWriter:
        """그 줄기의 `.partial`을 주인만 읽고 쓰는 모드로 새로 만들어 연다. 이미 있으면
        `BackupFolderError`다."""
        ...

    def complete(self, stem: BackupStem) -> None:
        """`.partial`의 이름을 `.backup`으로 바꾼다. 다 만들었다는 표시다. `.partial`이 이미
        없거나 같은 이름의 `.backup`이 이미 있으면 `BackupFolderError`다(먼저 끝난 백업을
        덮어쓰지 않는다)."""
        ...

    def free_bytes(self) -> int:
        """백업 폴더가 든 디스크의 남은 바이트 수."""
        ...

    def scan(self) -> list[BackupEntry]:
        """세 꼴의 보통 파일을 줄기와 꼴과 크기와 함께 낸다. 세 꼴이 아닌 파일과 하위 폴더와 링크는
        내지 않는다."""
        ...

    def stem_taken(self, stem: BackupStem) -> bool:
        """그 줄기의 세 꼴 가운데 어느 이름이든 무엇인가가 이미 차지했는지 본다."""
        ...

    def delete_partial(self, stem: BackupStem) -> bool:
        """그 줄기의 `.partial`을 지운다. 지웠으면 참이고 이미 없으면 거짓이다. 보통 파일이 아니거나
        지우지 못하면 `BackupFolderError`다."""
        ...

    def read_header(self, stem: BackupStem) -> BackupHeader | None:
        """그 줄기의 다 된 백업의 머리 정보. 파일의 앞머리만 읽는다. 다 된 백업이 없으면 `None`이고,
        머리 정보를 읽을 수 없으면 `BackupHeaderError`다."""
        ...

    def read_failure_code(self, stem: BackupStem) -> str | None:
        """그 줄기의 실패 기록의 실패 코드. 기록이 없으면 `None`이다. 있는데 읽을 수 없으면
        `internal_error`다."""
        ...

    def read_failure(self, stem: BackupStem) -> BackupFailureDetail | None:
        """그 줄기의 실패 기록에서 실패 코드와 자리가 모자랐을 때의 두 수를 읽는다. 기록이 없으면
        `None`이다. 있는데 읽을 수 없으면 코드가 `internal_error`다."""
        ...

    def put_failure(self, stem: BackupStem, record: BackupFailureRecord) -> FailurePlacement:
        """실패 기록을 이미 있으면 실패하는 꼴로 놓는다. 자기 기록을 놓았는지, 아니면 이미 있던
        기록의 실패 코드가 무엇인지를 낸다. 놓지 못하면 `BackupFolderError`다."""
        ...

    def open_archive(self, stem: BackupStem) -> "BackupArchive":
        """그 줄기의 다 된 백업을 zip으로 연다(복원). 보통 파일이 아니거나 없으면
        `BackupNotFoundError`, zip으로 열 수 없으면 `BackupArchiveError`다."""
        ...

    def delete_finished(self, stem: BackupStem) -> bool:
        """그 줄기의 다 된 백업과 실패 기록을 지운다. 둘이 함께 있으면 둘 다 지운다. 하나라도
        지웠으면 참이고 지울 것이 없으면 거짓이다. 보통 파일만 지우고 링크와 폴더는 지우지 않는다.
        만드는 중인 파일은 지우지 않는다. 지우지 못하면 `BackupFolderError`다."""
        ...


class BackupArchive(Protocol):
    """다 된 백업 파일 하나를 읽는 포트(복원). 멤버의 이름과 내용만 안다. 라이브러리의 "모두 풀기"를
    내지 않는다. 부르는 쪽이 이름을 꼴과 대 본 뒤 멤버를 하나씩 읽는다("복원"의 확인 2). 부르는 동안
    스레드가 막히므로 이벤트 루프 밖의 스레드에서 부른다. 읽다가 깨진 것을 알면(끝이 잘렸거나
    zip이 적은 확인값이 맞지 않는다) `BackupArchiveError`를 올린다."""

    def member_names(self) -> list[str]:
        """목차의 멤버 이름을 적힌 차례대로 낸다. 같은 이름이 두 번 있으면 두 번 낸다."""
        ...

    def read_small(self, name: str, limit: int) -> bytes:
        """작은 멤버를 통째로 읽는다. 크기가 `limit` 바이트를 넘으면 읽지 않고
        `BackupArchiveError`다."""
        ...

    def chunks(self, name: str) -> Iterator[bytes]:
        """멤버를 조각으로 읽는다. 큰 멤버를 통째로 메모리에 올리지 않는다."""
        ...

    def close(self) -> None: ...


class BlobRestoreTarget(Protocol):
    """복원이 원본을 비우고 채우는 파일 저장소(`data` 볼륨)의 포트. 부르는 동안 스레드가 막히므로
    이벤트 루프 밖의 스레드에서 부른다. 못 하면 `BlobCopyError`를 올린다(메시지에 경로를 싣지
    않는다)."""

    def check_writable(self) -> None:
        """파일 저장소에 쓸 수 있는지 본다(확인 7)."""
        ...

    def usage(self) -> BlobUsage:
        """지금 원본의 수와 쓰는 바이트 수, 그 디스크의 남은 바이트 수."""
        ...

    def clear(self) -> None:
        """원본을 모두 지운다. 덧씌우지 않는다("복원")."""
        ...

    def write(self, key: str, chunks: Iterable[bytes], *, sha256: str, size: int) -> None:
        """원본 하나를 쓴다. 키가 `blobs/<UUID>/<UUID>` 꼴이 아니면 쓰지 않는다. 쓴 바이트의
        sha256과 수가 받은 값과 다르면 파일을 남기지 않고 올린다."""
        ...


class RestoreProbe(Protocol):
    """복원 명령이 덮어쓸 데이터베이스를 읽는 포트. 이 서버의 모양과 다른 데이터베이스(표가 없는
    빈 새 서버, 더 새 모양)에서도 부르므로 제품의 표를 읽지 않는 읽기가 먼저다. 데이터베이스에 닿지
    못하면 `ConnectionError`가 아니라 어댑터가 옮긴 `DatabaseUnreachableError`다."""

    async def read_state(self, head_revision: str) -> DatabaseState:
        """데이터베이스의 이름과 모양 번호를 읽고, 모양 번호가 `head_revision`과 같을 때만 문서의
        수를 센다."""
        ...

    async def other_connections(self) -> int:
        """그 데이터베이스에 이 읽기 자신 말고 붙어 있는 접속의 수(확인 8). 이름으로 가르지 않고
        수로만 본다."""
        ...


class SearchCopyProbe(Protocol):
    """검색 사본의 저장소에 물어 보는 일만 하는 포트. 진단 묶음이 받는다."""

    async def probe(self, *, limit_seconds: float) -> CopyStoreProbe:
        """저장소에 `limit_seconds` 안에 닿는지(이름 풀기, 연결, 응답), 비밀 키가 맞는지, 버전이
        무엇인지 묻는다. 실패해도 예외를 올리지 않고 결과로 알린다. 진단 묶음의 점검이
        쓴다."""
        ...


class SearchCopy(SearchCopyProbe, Protocol):
    """검색 사본의 저장소(qdrant-search 명세 "따르는 것과 범위"). 색인 버전마다의 사본을 사본의
    UUID로 가리킨다. 데이터베이스의 작업 단위 밖에서 부른다. 요청을 마치지 못하면 까닭을 실은
    `SearchCopyError`를 올린다. 넣기와 지우기는 저장소가 마쳤다고 답한 뒤에 돌아온다."""

    async def create_collection(self, copy_id: UUID, dimensions: int) -> None:
        """사본의 컬렉션과 찾기 색인을 만든다. 컬렉션이 이미 있으면 그대로 두고 색인을 마저
        만든다."""
        ...

    async def delete_collection(self, copy_id: UUID) -> None:
        """사본의 컬렉션을 지운다. 없으면 아무것도 하지 않는다."""
        ...

    async def list_collections(self) -> frozenset[UUID]:
        """이 설치의 컬렉션이 있는 사본의 UUID. 다른 앞머리의 컬렉션은 내지 않는다."""
        ...

    async def upsert_chunks(self, copy_id: UUID, chunks: Sequence[CopyChunk]) -> None:
        """조각을 요청 하나로 넣는다. 같은 UUID의 조각은 덮어쓴다. 비면 요청을 보내지 않는다. 요청
        하나에 실을 조각의 수는 부르는 쪽이 정한다."""
        ...

    async def delete_other_chunks(
        self, copy_id: UUID, document_id: UUID, keep: Collection[UUID]
    ) -> None:
        """그 문서의 조각 가운데 `keep`에 없는 것을 모두 지운다. `keep`이 비면 그 문서의 조각을 모두
        지운다."""
        ...

    async def search_candidates(
        self, copy_id: UUID, query: CopyQuery, *, limit_seconds: float
    ) -> CopyCandidates:
        """벡터 후보와 낱말 후보를 요청 하나로 찾는다. 낱말이 없으면 벡터만 묻는다.
        `limit_seconds`는 검색 전체의 시간 제한에서 남은 만큼이다."""
        ...

    def chunk_values(self, copy_id: UUID) -> AsyncIterator[CopyChunkValues]:
        """사본에 든 조각마다의 문서, 그룹, 갱신일을 조각 UUID 차례로 읽는다. 나눠 읽으므로 읽는
        사이에 바뀐 것은 들 수도 빠질 수도 있다."""
        ...

    async def check_access(self) -> None:
        """저장소에 닿고 비밀 키가 맞는지 짧게 묻는다. 아니면 `SearchCopyError`를 올린다."""
        ...


class CopyLocks(Protocol):
    """문서마다의 사본 잠금(qdrant-search 명세 "사본 잠금"). 한 문서의 사본은 한 번에 작업자 하나만
    고친다. 잠금을 쥔 작업자가 죽으면 저절로 풀린다. 행 잠금을 쥔 작업 단위 안에서 부르지 않는다."""

    def hold(self, document_id: UUID) -> AbstractAsyncContextManager[None]:
        """잡을 때까지 한도 없이 기다리고 블록을 나가면 푼다. 색인 작업이 쓴다."""
        ...

    def try_hold(self, document_id: UUID) -> AbstractAsyncContextManager[bool]:
        """기다리지 않고 잡아 본다. 잡았으면 참이고 블록을 나가면 푼다. 다른 쪽이 쥐고 있으면
        거짓이다."""
        ...


class ServiceReach(Protocol):
    """다른 서비스에 닿아 보는 포트(diag-bundle 명세 "층과 의존성", "닿지 못함의 갈래").

    세 단계를 차례로 해 본다. 호스트 이름을 주소로 풀고, 그 주소와 포트에 TCP로 연결하고, 그 위에서
    요청을 보낸다. 어느 단계에서 막혔는지가 갈래다. 한도(`limit`, 초)는 이름 풀기까지 넣어 바깥에서
    걸고, 한도가 지난 호출은 기다리지 않는다. 닿지 못해도 예외를 올리지 않고 `ReachResult`로 알리며,
    라이브러리가 낸 예외의 글은 읽지도 싣지도 않는다."""

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        """요청을 보낼 주소 전체(스킴, 호스트, 포트, 경로)로 GET을 보낸다. 200이면 닿은 것이고
        200이 아닌 답은 `bad_status`다. 다른 주소로 넘기는 답(3xx)은 따라가지 않는다."""
        ...

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        """설정의 데이터베이스 주소로 접속해 `SELECT 1`을 돌린다. TCP 연결 뒤의 접속이나 질의가
        실패하면 `rejected`다."""
        ...


class SchemaRevisionReader(Protocol):
    """데이터베이스에 적힌 모양 번호(마이그레이션 버전)를 읽는 포트(diag-bundle 명세 "점검과 결과
    코드"). 한도는 부르는 쪽이 건다. 한도가 지나면 부르는 쪽이 이 호출을 취소하므로, 취소를
    받으면 쥐고 있던 연결을 돌려주거나 닫아야 한다."""

    async def read_schema_revision(self) -> str | None:
        """데이터베이스의 모양 번호. 번호를 적는 표가 없거나 줄이 없으면 `None`이다. 데이터베이스에
        닿지 못하면 드라이버의 오류가 그대로 올라온다."""
        ...


class DiagActivityReader(Protocol):
    """진단 묶음의 사실 칸 가운데 데이터베이스가 쌓은 활동 기록 셋(검색 지연, 로그인 기록, 작업
    대기열)을 읽는 포트(diag-bundle 명세 "사실 칸", "층과 의존성"). 한도는 부르는 쪽이 건다. 한도가
    지나면 부르는 쪽이 이 호출을 취소하므로, 취소를 받으면 쥐고 있던 연결을 돌려주거나 닫아야 한다.
    읽지 못하면 예외가 올라온다. 어떤 예외인지(드라이버의 오류이거나 작업 단위가 바꾼 일시 실패)는
    구현이 정하므로 부르는 쪽은 종류를 가리지 않고 그 칸만 읽지 못한 것으로 다룬다."""

    async def read_search_latency(self, end: datetime) -> SearchLatencyReport:
        """`end`를 끝으로 센 검색 지연."""
        ...

    async def read_login_events(self, since: datetime, limit: int) -> LoginEventsReport:
        """`since` 이후의 로그인 기록. 최근 것부터 `limit`줄까지 낸다."""
        ...

    async def read_job_queue(self, now: datetime) -> JobQueueReport:
        """`now`를 기준으로 센 작업 대기열."""
        ...


class ServiceAddressReader(Protocol):
    """임베딩 서버와 리랭커의 주소를 데이터베이스에서 읽는 포트(diag-bundle 명세 "점검과 결과
    코드"). 한도는 부르는 쪽이 건다. 한도가 지나면 부르는 쪽이 이 호출을 취소하므로, 취소를 받으면
    쥐고 있던 연결을 돌려주거나 닫아야 한다. 데이터베이스에 닿지 못하면 드라이버의 오류가 그대로
    올라온다. 주소는 접속 정보가 든 채로 읽히므로 부르는 쪽이 호스트와 포트만 묶음에 싣는다."""

    async def read_embedding_addresses(self) -> list[str]:
        """지식베이스와 살아 있는 색인 버전(현재 버전과 만드는 중인 버전)에 적힌 임베딩 주소들.
        지식베이스의 이름 차례로, 지식베이스 자신의 주소 다음에 그 지식베이스의 살아 있는 버전의
        주소를 적는다. 같은 주소가 여러 번 나올 수 있다."""
        ...

    async def read_reranker_addresses(self) -> list[str]:
        """지식베이스에 적힌 리랭커 주소들(지식베이스의 이름 차례). 리랭커를 쓰지 않는 지식베이스는
        뺀다. 같은 주소가 여러 번 나올 수 있다."""
        ...


class ConnectionChecker(Protocol):
    """원천의 연결 확인을 돌리는 포트(diag-bundle 명세 "점검과 결과 코드"). `ConnectorRegistry`의
    `check_connection`과 같은 모양이라 레지스트리가 그대로 이 포트가 된다. 진단 묶음의 원천 폴더
    점검은 관리 API의 연결 확인과 같은 일을 이 포트로 한다."""

    async def check_connection(
        self, name: str, config: Mapping[str, JsonValue], source: str
    ) -> None:
        """커넥터의 `check()`를 호출 장치를 지나 부른다. 올리는 예외는
        `ConnectorRegistry.check_connection`과 같다."""
        ...


class SourceSnapshotReader(Protocol):
    """지우지 않은 원천과 원천마다의 최근 동기화 기록을 읽는 포트(diag-bundle 명세 "사실 칸").
    한도는 부르는 쪽이 건다. 한도가 지나면 부르는 쪽이 이 호출을 취소하므로, 취소를 받으면
    쥐고 있던 연결을 돌려주거나 닫아야 한다."""

    async def read_sources(self, records_per_source: int) -> list[SourceSnapshot]:
        """지우지 않은 원천(가져오는 원천과 밀어 넣는 원천 모두)을 이름 차례로 읽고, 원천마다 동기화
        기록을 최근 것부터 `records_per_source`건까지 붙인다. 데이터베이스에 닿지 못하면 드라이버의
        오류가 그대로 올라온다."""
        ...


class DiagBundleFolder(Protocol):
    """진단 묶음 폴더(`RAG_DIAG_DIR`)의 포트(diag-bundle 명세 "층과 의존성", "묶음 폴더와 묶음의
    생애"). 이름이 묶음의 꼴에 맞는 보통 파일만 다루고, 다른 이름의 파일과 하위 폴더와 링크는
    건드리지 않는다. 모든 메서드는 부르는 동안 스레드가 막히므로 이벤트 루프 밖의 스레드에서 부른다.
    운영체제의 오류는 `DiagFolderError`로 바꿔 올리고 메시지에 경로를 싣지 않는다."""

    def check_writable(self) -> None:
        """폴더를 쓸 수 있는지 본다. 설정이 없거나 경로가 없거나 폴더가 아니거나 쓸 수 없으면
        `DiagFolderUnavailableError`다."""
        ...

    def scan(self) -> list[DiagBundleEntry]:
        """묶음을 이름 차례의 반대(최근 것부터)로 낸다. 묶음을 열지 않고 시각과 만든 길은 이름에서,
        크기는 파일에서 읽는다. 훑는 도중에 사라진 파일은 뺀다. 훑지 못하면 `DiagFolderError`다."""
        ...

    def write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None = None,
    ) -> DiagBundleWritten:
        """묶음 하나를 쓴다. 임시 이름을 새로 만들기만 하는 방식으로 열고, `render`가 지은 내용을
        쓰고, 디스크에 내려쓴 뒤, 이미 있는 파일을 덮어쓰지 않는 방식으로 최종 이름으로 바꾼다. 최종
        이름이나 임시 이름이 이미 있으면 시각을 1초씩 늦춰 다시 한다. `render`는 실제로 쓸 이름의
        시각(UTC)을 받아 파일의 내용을 낸다(`created_at`이 이름의 시각과 같아야 해서다). 이름이
        겹쳐 시각을 늦추면 `render`는 늦춘 시각으로 다시 불리므로 부르는 쪽이 한 번만 불린다고 믿지
        않아야 한다. `abandoned`가 있으면 임시 파일을 열기 전과 최종 이름을 걸기 직전에 불러, 참이면
        임시 파일을 지우고 `DiagBundleAbandonedError`로 그만둔다(스레드는 밖에서 취소할 수 없어서
        부르는 쪽이 끊김을 알리는 길이다). 이름을 바꾼 뒤에는 그만둘 수 없다. 이름을 바꾼 뒤 이름
        차례로 앞의 묶음부터 지워 `KEPT_BUNDLE_COUNT`개를 남기되 방금 쓴 묶음은 지우지 않는다. 쓰지
        못하면 `DiagFolderError`이고 임시 파일을 지우며 아무것도 지우지 않는다. 낡은 묶음을 지우지
        못한 것은 오류가 아니라 결과에 담는다."""
        ...

    def read(self, name: DiagBundleName) -> bytes:
        """묶음 하나를 끝까지 읽는다. 없으면 `DiagBundleNotFoundError`다."""
        ...

    def delete(self, name: DiagBundleName) -> None:
        """묶음 하나를 지운다. 없으면 `DiagBundleNotFoundError`다(지우기가 겹치면 뒤에 온 쪽이
        그렇게 끝난다). 지우지 못하면 `DiagFolderError`다."""
        ...

    def remove_stale_partials(self) -> tuple[str, ...]:
        """묶음 이름 뒤에 `.partial`이 붙은 보통 파일 가운데 고쳐진 지 `STALE_PARTIAL_SECONDS`가
        넘은 것을 치우고 치운 이름을 낸다. 앞이 묶음 이름의 꼴이 아닌 `.partial`은 건드리지
        않는다. 폴더를 훑지 못하면 `DiagFolderError`다."""
        ...


class RestoreTouch(Protocol):
    """복원이 덤프를 넣은 같은 트랜잭션에서 하는 손대기(명세 "복원이 데이터에 손대는 것")의 SQL과,
    그 SQL이 낸 글에서 손댄 이름을 읽는 일을 맡는다. SQL은 덤프의 모양(백업한 릴리스의 표와 칸)에
    대고 돈다."""

    def sql(self, backup_job_id: UUID) -> str:
        """손대기의 SQL. 덤프를 `pg_restore`로 푼 SQL 뒤에 넣는다. `backup_job_id`는 이 백업을 만든
        작업이다."""
        ...

    def read(self, output: bytes) -> RestoreTouched:
        """`DatabaseTools.restore`가 낸 `psql`의 표준 출력에서 손댄 이름을 읽는다. 읽을 수 없으면
        `ValueError`다."""
        ...


# 백업 폴더가 든 디스크의 남은 바이트 수를 읽는 함수. 운영에서는 운영체제에 묻는 함수이고(어댑터),
# 시험은 정한 값을 내는 함수를 넣어 디스크를 채우지 않고 자리가 모자란 백업을 만든다.
FreeSpaceReader = Callable[[Path], int]
