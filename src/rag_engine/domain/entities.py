"""엔티티. 불변 데이터클래스이고 식별자는 표준 라이브러리 `uuid.UUID`다(명세 "층, 패키지, 조립").

식별자는 UUIDv7이고 파이썬에서 만든다. 만드는 일은 서드파티(uuid6)를 쓰는 `identifiers` 모듈이 맡고
이 모듈은 값의 모양만 안다. 시각은 시간대가 붙은 `datetime`(UTC)이다(ADR 0015).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.errors import ErrorCode

type JsonValue = None | bool | int | float | str | Sequence[JsonValue] | Mapping[str, JsonValue]

# `vector` 열의 HNSW 색인이 받는 차원의 상한이다(명세 "데이터 모델과 스키마").
MAX_EMBEDDING_DIMENSIONS: Final = 2000

# 인증 토큰 이름의 글자 수 상한. 관리 API와 `create-reader-token`이 같이 쓴다.
TOKEN_NAME_MAX_LENGTH: Final = 200


class SourceKind(StrEnum):
    """원천의 종류. 밀어 넣는 원천(`push`)은 클라이언트가 수집 API로 넣고, 가져오는 원천(`pull`)은
    서버가 커넥터로 읽어 온다."""

    PUSH = "push"
    PULL = "pull"


class IngestAction(StrEnum):
    """수집이 문서에 한 일. `unchanged`만 200이고 나머지 넷은 202다."""

    CREATED = "created"
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    RESTORED = "restored"
    REQUEUED = "requeued"


class IndexVersionStatus(StrEnum):
    """색인 버전의 상태. 현재 버전과 만드는 중인 버전을 합쳐 살아 있는 버전이라
    부른다(GLOSSARY.md)."""

    BUILDING = "building"
    CURRENT = "current"
    RETIRED = "retired"


class ReindexReason(StrEnum):
    """지식베이스를 다시 색인해야 하는 까닭(backup-upgrade 명세 "업그레이드와 재색인 알림").

    선언 순서가 화면의 까닭 문장과 `migrate`의 한 줄이 잇는 차례다. `embedding_changed`와
    `chunking_settings_changed`는 운영자가 바꾼 설정이고, 그 뒤 셋은 새 릴리스가 바꾼 것이다.
    `no_current_version`은 아직 색인한 적이 없다는 뜻이다.
    """

    EMBEDDING_CHANGED = "embedding_changed"
    CHUNKING_SETTINGS_CHANGED = "chunking_settings_changed"
    CHUNKER_CHANGED = "chunker_changed"
    TOKENIZER_CHANGED = "tokenizer_changed"
    SCHEMA_CHANGED = "schema_changed"
    NO_CURRENT_VERSION = "no_current_version"


class ReindexOutcome(StrEnum):
    """끝난 재색인의 결과. `switched`는 새 색인으로 바뀐 것이고, `kept`는 새 설정의 조각을 만든
    문서가 하나도 없어 옛 색인을 그대로 둔 것이다(qdrant-search 명세 "데이터 모델과
    마이그레이션")."""

    SWITCHED = "switched"
    KEPT = "kept"


class ChunkingField(StrEnum):
    """재색인 기록이 "바뀐 청킹 설정의 칸"으로 적는 이름. 값은 `ChunkingConfig`의 칸 이름이고 선언
    순서가 칸의 순서다."""

    STRATEGY = "strategy"
    MAX_TOKENS = "max_tokens"
    OVERLAP_TOKENS = "overlap_tokens"


@dataclass(frozen=True, slots=True)
class FailureTally:
    """한 버전에 실패로 적혔고 새 설정의 조각이 없는 문서를 오류 코드와 검색 여부로 묶은 것.
    `searchable`은 그 버전에 옛 설정의 조각이 남은 문서다."""

    error_code: ErrorCode | None
    searchable: bool
    count: int


@dataclass(frozen=True, slots=True)
class FailureTotals:
    """재색인 기록에 적는 실패의 두 수와 가장 많은 오류 코드(실패가 없으면 `None`)."""

    searchable: int
    missing: int
    top_code: ErrorCode | None


@dataclass(frozen=True, slots=True)
class ReindexMisses:
    """재색인에서 새 조각을 만들지 못한 문서 가운데 지금도 그 버전에서 실패인 문서의 수. 옛 설정의
    조각이 남아 검색되는 것(`searchable`)과 조각이 없는 것(`missing`)이다. `missing_by_model`은
    `missing` 가운데 임베딩 모델을 바꾼 재색인이라 옛 설정의 조각을 쓰지 못했고 그 뒤로 내용이
    바뀌지 않은 것이다."""

    searchable: int
    missing: int
    missing_by_model: int


@dataclass(frozen=True, slots=True)
class ReindexResult:
    """끝난 재색인의 기록. 끝난 때의 값이라 뒤에 문서를 다시 수집해도 바뀌지 않는다."""

    finished_at: datetime
    outcome: ReindexOutcome
    failed_searchable: int
    failed_missing: int
    top_failure_code: ErrorCode | None


def reindex_reasons_text(reasons: Iterable[ReindexReason]) -> str:
    """재색인 까닭의 말. 준비 명령(`migrate`)이 지식베이스마다 찍는 한 줄과 진단 묶음의 색인
    점검 문장이 같은 글을 쓰게 한 곳에서 짓는다. 까닭 코드를 한국어로 옮기지 않고 쉼표와
    빈칸(`, `)으로 잇는다. 까닭이 없으면 빈 글자다."""
    return ", ".join(reasons)


class DocumentStatus(StrEnum):
    """문서 행의 상태. `skipped`는 색인할 것이 없어 건너뛴 문서이고 실패가 아니다(`SkipReason`)."""

    RECEIVED = "received"
    PARSED = "parsed"
    FAILED = "failed"
    SKIPPED = "skipped"


class SkipReason(StrEnum):
    """문서를 건너뛴 까닭. 건너뛴 문서에 붙고, 그 문서를 지워도 남는다(명세 "건너뜀")."""

    ENCRYPTED = "encrypted"
    NO_TEXT = "no_text"


class DocumentState(StrEnum):
    """관리 조회가 문서에 붙이는 상태 다섯(받음, 파싱됨, 실패, 건너뜀, 삭제됨). 지운 문서는 행의
    `status`와 상관없이 `deleted`다."""

    RECEIVED = "received"
    PARSED = "parsed"
    FAILED = "failed"
    SKIPPED = "skipped"
    DELETED = "deleted"


class OverallStatus(StrEnum):
    """화면이 보이는 문서 상태 일곱(대기, 수집 중, 성공, 지식베이스 없음, 건너뜀, 실패, 삭제됨).
    문서 상태와 색인 작업, 지식베이스마다 볼 버전의 색인 상태를 합쳐 서버가 정한다(명세 "화면이 쓰는
    조회"). 지식베이스 없음은 파싱을 마쳤지만 볼 버전이 하나도 없어 검색에 나오지 않는 문서다."""

    WAITING = "waiting"
    INGESTING = "ingesting"
    INDEXED = "indexed"
    NO_KNOWLEDGE_BASE = "no_knowledge_base"
    SKIPPED = "skipped"
    FAILED = "failed"
    DELETED = "deleted"


class CopyWaiting(StrEnum):
    """문서의 색인 버전 하나가 검색 사본에 반영되기를 기다리는 까닭. `queued`는 까닭이 적히지 않은
    것이고, '값이 잘못됨'은 그 밖의 거절(`rejected`)에 든다(qdrant-search 명세 "문서의 상태와 한
    줄")."""

    QUEUED = "queued"
    UNREACHABLE = "unreachable"
    BAD_KEY = "bad_key"
    NO_SPACE = "no_space"
    REJECTED = "rejected"


class DocumentNotice(StrEnum):
    """문서 목록과 문서 화면이 상태 아래에 적는 한 줄의 갈래(명세 "문서의 상태와 한 줄"). 글은
    화면이 정한다. `not_searchable`은 실패한 문서가 든 지식베이스 가운데 조각이 없는 곳이 있거나 든
    지식베이스가 없는 것이고, `old_settings`는 옛 설정의 조각으로 검색되는 것이며,
    `still_searchable`은 실패했지만 검색은 그대로 되는 것이다. 모델이 바뀐 지식베이스에 기대서는
    뒤의 둘을 말하지 않는다. `waiting_*`는 '수집 중'인 문서가 검색 사본에 반영되기를 기다리는
    까닭이고 다른 갈래보다 앞이다. `waiting_refused`는 검색 저장소가 거절한 것(키가 다름, 그 밖의
    거절)이다. 한 줄이 없는 문서는 값이 없다."""

    WAITING_UNREACHABLE = "waiting_unreachable"
    WAITING_NO_SPACE = "waiting_no_space"
    WAITING_REFUSED = "waiting_refused"
    OLD_SETTINGS = "old_settings"
    STILL_SEARCHABLE = "still_searchable"
    NOT_SEARCHABLE = "not_searchable"


@dataclass(frozen=True, slots=True)
class ChunkSummary:
    """한 (문서, 버전)에 지금 있는 조각의 수와, 그 가운데 옛 설정의 조각이 있는지."""

    count: int
    old_settings: bool


@dataclass(frozen=True, slots=True)
class FailedDocumentTally:
    """화면의 문서 상태가 실패인 문서 가운데 까닭(오류 코드)과 검색되는지가 같은 것의 수.
    `searchable`은 검색이 보는 버전마다 조각이 있다는 뜻이고, 볼 버전이 없으면 거짓이다.
    `by_model`은 검색되지 않는데, 조각이 없는 곳이 모두 임베딩 모델을 바꾼 재색인 때문이라는
    뜻이다."""

    error_code: ErrorCode
    searchable: bool
    by_model: bool
    documents: int


class IndexStateStatus(StrEnum):
    PENDING = "pending"
    INDEXED = "indexed"
    FAILED = "failed"


class JobKind(StrEnum):
    """작업의 종류 열. 색인 작업(`index_document`)만 문서를 가리키고 원천 단위 작업(`sync_source`,
    `delete_source`, `restore_source`, `move_source_group`)은 원천을 가리킨다. 정리 작업(`cleanup`),
    백업 작업(`backup`), 맞추기 작업(`reconcile_knowledge_base`)은 둘 다 가리키지 않는다. 맞추기
    작업은 지식베이스의 UUID를 옵션에 담는다(주인 없는 버전을 비우는 작업은 그 값을 비운다).
    평가 작업(`run_evaluation`)과 판정 작업(`judge_evaluation`)도 문서와 원천을 가리키지 않고 평가
    실행의 UUID를 옵션의 `run_id`에 담는다. 작업자가 색인 작업보다 먼저 꺼내는 아홉은
    `NON_INDEX_JOB_KINDS`다."""

    INDEX_DOCUMENT = "index_document"
    SYNC_SOURCE = "sync_source"
    DELETE_SOURCE = "delete_source"
    RESTORE_SOURCE = "restore_source"
    MOVE_SOURCE_GROUP = "move_source_group"
    CLEANUP = "cleanup"
    BACKUP = "backup"
    RECONCILE_KNOWLEDGE_BASE = "reconcile_knowledge_base"
    RUN_EVALUATION = "run_evaluation"
    JUDGE_EVALUATION = "judge_evaluation"


# 작업자가 색인 작업보다 먼저 꺼내는 작업(명세 "작업 대기열").
NON_INDEX_JOB_KINDS: Final = frozenset(
    {
        JobKind.SYNC_SOURCE,
        JobKind.DELETE_SOURCE,
        JobKind.RESTORE_SOURCE,
        JobKind.MOVE_SOURCE_GROUP,
        JobKind.CLEANUP,
        JobKind.BACKUP,
        JobKind.RECONCILE_KNOWLEDGE_BASE,
        JobKind.RUN_EVALUATION,
        JobKind.JUDGE_EVALUATION,
    }
)

# 맞추기 작업이 지식베이스의 UUID를 담는 옵션의 키.
RECONCILE_KNOWLEDGE_BASE_OPTION: Final = "knowledge_base_id"

# 평가 작업과 판정 작업이 옵션에 담는 평가 실행 UUID의 열쇠. 조건부 고유 색인
# `uq_jobs_evaluation_run_queued`도 이 열쇠를 본다.
EVALUATION_RUN_OPTION: Final = "run_id"

# 평가와 판정. 작업자 하나는 이 둘을 합쳐 한 번에 하나만 돌린다.
EVALUATION_JOB_KINDS: Final = frozenset({JobKind.RUN_EVALUATION, JobKind.JUDGE_EVALUATION})


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class SyncTrigger(StrEnum):
    """동기화를 시작시킨 것. 일정 확인이거나 운영자의 "지금 동기화"다."""

    SCHEDULE = "schedule"
    MANUAL = "manual"


class SyncRecordStatus(StrEnum):
    """동기화 기록의 상태. `not_started`는 앞 동기화가 돌고 있어 시작하지 않은 일정 회차다."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    NOT_STARTED = "not_started"


class TokenRole(StrEnum):
    ADMIN = "admin"
    READER = "reader"


class BlockKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    TABLE = "table"
    LIST_ITEM = "list_item"


@dataclass(frozen=True, slots=True)
class Source:
    """원천. `deleted_at`은 지움 표시이고 지우지 않은 원천에서는 `None`이다. 아래 일곱 칸은 가져오는
    원천만 쓴다. 밀어 넣는 원천은 비운 값(`None`, `False`, 빈 튜플)이다."""

    id: UUID
    name: str
    kind: SourceKind
    created_at: datetime
    deleted_at: datetime | None = None
    connector: str | None = None
    config: Mapping[str, JsonValue] | None = None
    group_id: UUID | None = None
    schedule: str | None = None
    next_run_at: datetime | None = None
    paused: bool = False
    exclude_patterns: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Group:
    """그룹. `is_default`는 기본 그룹의 표시이고 표시가 선 그룹은 하나뿐이다. 기본 그룹은 이름이
    아니라 이 표시로 찾는다(ADR 0029)."""

    id: UUID
    name: str
    description: str
    is_default: bool = False


@dataclass(frozen=True, slots=True)
class KnowledgeBaseRef:
    """지식베이스 하나를 가리키는 짧은 값(UUID와 이름). 그룹의 응답이 든 지식베이스를 이렇게
    싣는다."""

    id: UUID
    name: str


@dataclass(frozen=True, slots=True)
class GroupUsage:
    """그룹과 그 그룹에 걸린 것의 수(group-kb 명세 "관리 API"). `document_count`는 지워지지 않은
    문서, `source_count`는 지워지지 않은 가져오는 원천이다(밀어 넣는 원천은 그룹에 속하지 않아
    세지 않는다). 삭제 창이 쓰는 `deleted_document_count`(임시 삭제했고 아직 완전히 지우지 않은
    문서)와 `deleted_source_count`(지운 뒤 보관 중인 원천)는 지운 시각 가운데 가장 늦은 때
    `last_deleted_at`과 함께 읽는다. 보관 기간이 끝나는 때는 이 시각에 보관 일수를 더한 것이다."""

    group: Group
    knowledge_bases: tuple[KnowledgeBaseRef, ...]
    document_count: int
    source_count: int
    deleted_document_count: int
    deleted_source_count: int
    last_deleted_at: datetime | None

    @property
    def is_empty(self) -> bool:
        """문서(보관 중인 것 포함)와 가져오는 원천(보관 중인 것 포함)이 하나도 없는가."""
        return not (
            self.document_count
            or self.source_count
            or self.deleted_document_count
            or self.deleted_source_count
        )


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """청킹 설정의 원본. 색인 버전은 해시만이 아니라 이 원본도 적어 둔다."""

    strategy: str
    max_tokens: int
    overlap_tokens: int


@dataclass(frozen=True, slots=True)
class KnowledgeBase:
    id: UUID
    name: str
    description: str
    embedding_endpoint: str
    embedding_model: str
    embedding_dimensions: int
    reranker_endpoint: str | None
    reranker_model: str | None
    chunking: ChunkingConfig
    current_index_version_id: UUID | None
    is_default: bool
    # 검색의 최소 점수 기본값(0 이상 1 이하). 요청 인자가 없을 때 쓰고 `None`이면 거르지 않는다.
    # 리랭크 점수에 거는 값이라 리랭커가 없는 지식베이스에서는 쓸 수 없고, 값이 남은 채 리랭커가
    # 빠지면 그 지식베이스의 검색은 `search_unavailable`이다. 색인 버전의 요소가 아니다(ADR 0017).
    min_score: float | None
    # 이 지식베이스가 리랭커를 쓰기로 했는지. 설치에서 리랭커를 뺐다가 다시 넣어도 기억한다. 리랭커
    # 주소와 모델은 설치가 정하고 이 값이 참일 때만 적힌다(ADR 0029).
    reranker_enabled: bool
    # 이 지식베이스의 질의와 조각의 글을 설치 밖의 LLM으로 보내 관련성을 판정해도 되는지. 새
    # 지식베이스는 늘 거짓으로 시작하고 수정으로만 켠다(eval-screen 명세 "LLM 관련성 판정").
    llm_export_allowed: bool


@dataclass(frozen=True, slots=True)
class IndexElements:
    """색인 버전의 요소 넷. 지식베이스의 현재 설정에서 계산한 넷이 현재 버전의 넷과 다르면 "재색인
    필요"다(ADR 0008). 임베딩 끝점은 요소가 아니다."""

    schema_version: int
    embedding_model: str
    embedding_dimensions: int
    chunking_hash: str
    tokenizer_version: str


@dataclass(frozen=True, slots=True)
class IndexVersion:
    """색인 버전. 요소 넷은 스키마 버전, 임베딩 모델과 차원, 청킹 설정 해시, 토크나이저 버전이다.
    `knowledge_base_id`가 비면 삭제한 지식베이스의 버전, 곧 주인 없는 버전이다(상태는 `retired`).

    `reindex_reasons`와 `changed_chunking`은 재색인을 시작할 때, `reindex_result`는 끝날 때 적는다.
    지식베이스를 만들 때의 첫 색인과 이 기록이 생기기 전에 끝난 버전은 셋 다 `None`이다. 올릴 때
    돌고 있던 재색인은 앞의 둘만 `None`이고 결과는 적힌다. 빈 튜플은 `None`과 달리 까닭 없이
    시작했다는 뜻이다."""

    id: UUID
    knowledge_base_id: UUID | None
    schema_version: int
    embedding_endpoint: str
    embedding_model: str
    embedding_dimensions: int
    chunking: ChunkingConfig
    chunking_hash: str
    tokenizer_version: str
    status: IndexVersionStatus
    created_at: datetime
    retired_at: datetime | None
    reindex_reasons: tuple[ReindexReason, ...] | None = None
    changed_chunking: tuple[ChunkingField, ...] | None = None
    reindex_result: ReindexResult | None = None

    @property
    def elements(self) -> IndexElements:
        return IndexElements(
            schema_version=self.schema_version,
            embedding_model=self.embedding_model,
            embedding_dimensions=self.embedding_dimensions,
            chunking_hash=self.chunking_hash,
            tokenizer_version=self.tokenizer_version,
        )

    def same_embedding(self, other: "IndexVersion") -> bool:
        """임베딩 모델과 차원이 같은가. 같아야 한 버전의 벡터를 다른 버전에서 쓸 수 있다."""
        return (self.embedding_model, self.embedding_dimensions) == (
            other.embedding_model,
            other.embedding_dimensions,
        )


@dataclass(frozen=True, slots=True)
class Document:
    id: UUID
    source_id: UUID
    key: str
    group_id: UUID
    title: str
    mime: str
    size_bytes: int
    content_hash: str
    # 가져오는 원천의 문서는 원본을 파일 저장소에 복사하지 않고 이 칸을 비운다(ADR 0013).
    blob_path: str | None
    metadata: Mapping[str, JsonValue]
    updated_at: datetime
    effective_date: date | None
    access_groups: tuple[str, ...]
    status: DocumentStatus
    error_code: ErrorCode | None
    generation: int
    deleted_at: datetime | None
    purged_at: datetime | None
    created_at: datetime
    modified_at: datetime
    # 행의 상태가 `skipped`일 때만 있다. 사유가 있는데 행의 상태가 `skipped`가 아닌 행은
    # 데이터베이스의 CHECK 제약이 막는다. 반대(`skipped`인데 사유가 없는 행)는 쓰는 자리가
    # `_record_skipped`와 0005 둘뿐이라 생기지 않는다. 지운 문서는 행의 상태가 그대로라 사유가 남고,
    # `state`는 `deleted`다.
    skip_reason: SkipReason | None = None
    # 커넥터가 준 변경 확인값. 밀어 넣는 원천의 문서에서는 비어 있다. 색인 작업이 원천이 목록 뒤에
    # 바뀐 것을 알아내면 비워서 다음 동기화가 그 파일을 다시 읽게 한다.
    change_marker: str | None = None
    # 원천을 지우는 작업이 이 문서를 지웠다. 따로 지운 문서와 갈라 원천을 복구할 때 이 문서만
    # 복구한다. 문서가 지워지지 않았거나 따로 지웠으면 거짓이다.
    deleted_with_source: bool = False

    @property
    def state(self) -> DocumentState:
        if self.deleted_at is not None:
            return DocumentState.DELETED
        return DocumentState(self.status.value)


@dataclass(frozen=True, slots=True)
class DocumentQuery:
    """문서 목록을 거르는 조건. 칸마다 `None`이면 그 조건은 없다(`overall_statuses`는 비면 없다).
    결과는 최근 순(ID의 내림차순)이고 `after`는 마지막으로 본 문서의 ID다. `overall_statuses`는 그
    가운데 하나인 문서를, `text`는 제목이나 키에 그 글이 든(대소문자를 가르지 않는) 문서를
    고른다."""

    state: DocumentState | None
    group_id: UUID | None
    key: str | None
    limit: int
    after: UUID | None
    source_id: UUID | None = None
    overall_statuses: tuple[OverallStatus, ...] = ()
    text: str | None = None


@dataclass(frozen=True, slots=True)
class DocumentCounts:
    """원천 하나의, 지워지지 않은 문서 수. `total`은 모두, `failed`와 `skipped`는 그 문서 상태의
    문서다."""

    total: int
    failed: int
    skipped: int


@dataclass(frozen=True, slots=True)
class Block:
    """파서가 내는 블록. 표 블록의 글은 행마다 한 줄이고 칸은 ` | `로 잇는다.

    `level`은 제목 블록에만 있다(1부터). `page`는 쪽 번호(1부터)이고 쪽이 없는 형식은 `None`이다.
    `ordinal`은 문서 안의 순번(0부터)이다.
    """

    kind: BlockKind
    text: str
    level: int | None
    page: int | None
    ordinal: int

    def __post_init__(self) -> None:
        if (self.kind is BlockKind.HEADING) != (self.level is not None):
            raise ValueError("제목 수준은 제목 블록에만 있고 제목 블록에는 늘 있다")
        if self.level is not None and self.level < 1:
            raise ValueError("제목 수준은 1부터다")
        if self.page is not None and self.page < 1:
            raise ValueError("쪽 번호는 1부터다")
        if self.ordinal < 0:
            raise ValueError("블록 순번은 0부터다")


@dataclass(frozen=True, slots=True)
class DocumentContent:
    """문서의 최신 파싱 결과(문서마다 한 행)."""

    document_id: UUID
    parser_name: str
    parser_interface_version: str
    parser_library_version: str
    blocks: tuple[Block, ...]
    parsed_content_hash: str
    text_hash: str
    parsed_at: datetime


@dataclass(frozen=True, slots=True)
class ChunkLocation:
    """조각의 근거 위치. 조각이 덮는 블록들에서 만든다(명세 "청킹과 토큰 세기").

    `page`는 첫 블록의 쪽 번호이고 없으면 `None`이다. `section`은 절 경로의 제목 글을 바깥에서
    안쪽 순으로 담고 절이 없으면 빈 튜플이다. `block_kind`는 첫 블록의 종류이고 `block_range`는
    덮은 블록 순번의 처음과 끝(0부터, 양 끝 포함)이다.
    """

    page: int | None
    section: tuple[str, ...]
    block_kind: BlockKind
    block_range: tuple[int, int]


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    """청킹이 낸 조각. 임베딩과 키워드는 아직 없다.

    `text`는 조각 글만이고 온전한 절 경로는 `location`에 있다. `index_text`는 임베딩과 키워드에 넣는
    글 전체다(상한 안으로 줄인 절 경로 줄, 빈 줄, 조각 글. `compose_index_text`가 짓는다). 줄인 절
    경로는 토큰 수로 정해져 `location`만으로 되짓지 못해 청킹이 글을 같이 낸다. `token_count`는
    `index_text`의 토큰 수에 특수 토큰 수를 더한 값, 곧 상한과 견준 값이다.
    """

    text: str
    index_text: str
    token_count: int
    location: ChunkLocation


@dataclass(frozen=True, slots=True)
class Chunk:
    """색인 버전 하나에 든 조각. 필터를 위해 문서에서 복사한 칸(그룹, 갱신일, 시행일, 접근 그룹)을
    든다."""

    id: UUID
    document_id: UUID
    index_version_id: UUID
    ordinal: int
    text: str
    token_count: int
    location: ChunkLocation
    embedding: tuple[float, ...]
    keyword_text: str
    source_content_hash: str
    group_id: UUID
    updated_at: datetime
    effective_date: date | None
    access_groups: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StoredChunk:
    """저장한 조각에서 읽은 칸. 키워드는 `tsvector`로 저장돼 만든 글이 없으므로 `Chunk`와 다르다.
    토크나이저 버전만 다른 버전이 임베딩을 그대로 복사하고 키워드만 다시 만들 때 쓴다.
    `source_content_hash`는 조각을 만든 원본의 내용 해시다. `old_settings`는 재색인에서 새 조각을
    만들지 못해 앞 색인 버전에서 옮겨 담은 조각이면 참이다."""

    ordinal: int
    text: str
    token_count: int
    location: ChunkLocation
    embedding: tuple[float, ...]
    source_content_hash: str
    old_settings: bool = False


@dataclass(frozen=True, slots=True)
class ChunkListing:
    """관리 화면이 조각 목록에서 보는 칸. 임베딩과 키워드는 싣지 않는다."""

    id: UUID
    ordinal: int
    text: str
    token_count: int
    location: ChunkLocation


@dataclass(frozen=True, slots=True)
class IndexState:
    """문서 하나가 색인 버전 하나에 반영됐는지 적은 값. `built_content_hash`는 `indexed`일 때만
    있다."""

    document_id: UUID
    index_version_id: UUID
    status: IndexStateStatus
    chunk_count: int
    built_content_hash: str | None
    error_code: ErrorCode | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Job:
    """작업 대기열의 작업. `raised_generation`은 이번 시도가 첫째 단계에서 올린 문서의 세대다."""

    id: UUID
    kind: JobKind
    document_id: UUID | None
    status: JobStatus
    attempts: int
    run_after: datetime
    leased_until: datetime | None
    worker_id: str | None
    raised_generation: int | None
    last_error_code: ErrorCode | None
    request_id: UUID
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    # 원천 단위 작업이 가리키는 원천. 색인 작업과 정리 작업에서는 비어 있다.
    source_id: UUID | None = None
    # 원천 단위 작업의 옵션(지금 동기화의 `apply_empty`, `reread`). 다른 종류에서는 빈 객체다.
    options: Mapping[str, JsonValue] = field(default_factory=lambda: dict[str, JsonValue]())

    @property
    def evaluation_run_id(self) -> UUID:
        """평가 작업과 판정 작업이 가리키는 평가 실행. 다른 종류의 작업에서 부르면 코드의
        잘못이다."""
        value = self.options.get(EVALUATION_RUN_OPTION)
        if not isinstance(value, str):
            raise ValueError("평가 실행을 가리키지 않는 작업이다")
        return UUID(value)

    @property
    def index_document_id(self) -> UUID:
        """색인 작업이 가리키는 문서. 색인 작업이 아닌 작업에서 부르면 코드의 잘못이다."""
        if self.document_id is None:
            raise ValueError("문서를 가리키지 않는 작업이다")
        return self.document_id

    @property
    def target_source_id(self) -> UUID:
        """원천 단위 작업이 가리키는 원천. 원천을 가리키지 않는 작업에서 부르면 코드의 잘못이다."""
        if self.source_id is None:
            raise ValueError("원천을 가리키지 않는 작업이다")
        return self.source_id

    @property
    def reconcile_knowledge_base_id(self) -> UUID | None:
        """맞추기 작업이 옵션에 담은 지식베이스의 UUID. 비어 있으면 주인 없는 버전만 비우는
        작업이다. 맞추기 작업이 아닌 작업에서 부르면 코드의 잘못이다."""
        if self.kind is not JobKind.RECONCILE_KNOWLEDGE_BASE:
            raise ValueError("맞추기 작업이 아니다")
        value = self.options.get(RECONCILE_KNOWLEDGE_BASE_OPTION)
        return None if value is None else UUID(str(value))


@dataclass(frozen=True, slots=True)
class SyncRecord:
    """동기화 한 번의 기록(source-sync 명세 "동기화 기록"). 개수는 그 동기화가 파일과 문서를 본
    순간의 분류다. `skipped`, `not_accepted`, `failed`는 사유를 키로 하는 개수이고, 실패 사유는 닫힌
    코드만 싣는다(커넥터 예외의 글, 폴더 이름, 문서의 키와 제목은 싣지 않는다. 원칙 V)."""

    id: UUID
    source_id: UUID
    job_id: UUID | None
    trigger: SyncTrigger
    options: Mapping[str, JsonValue]
    status: SyncRecordStatus
    failure_code: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    listed: int | None
    added: int
    updated: int
    deleted: int
    unchanged: int
    skipped: Mapping[str, int]
    not_accepted: Mapping[str, int]
    failed: Mapping[str, int]
    # 운영자가 취소를 요청한 시각(admin 명세 "동기화 취소")과 목록 가운데 처리를 마친 파일의 수(같은
    # 명세 "동기화의 진행"). 두 칸이 생기기 전의 기록은 둘 다 `None`이다.
    cancel_requested_at: datetime | None = None
    processed: int | None = None


@dataclass(frozen=True, slots=True)
class Token:
    """인증 토큰. 원문은 두지 않고 sha256 해시만 둔다. `knowledge_base_ids`가 비면 전부다."""

    id: UUID
    name: str
    token_hash: str
    role: TokenRole
    knowledge_base_ids: tuple[UUID, ...]
    expires_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SearchFilter:
    """검색 결과를 거르는 조건. 칸마다 `None`이면 그 조건은 없다.

    `group_ids`는 조각에 복사한 그룹이 이 가운데 하나인 조각만 남긴다. 비어 있으면 어떤 조각도 맞지
    않는다(없는 그룹의 UUID만 준 경우). `updated_after`는 그 시각을 포함하고 `updated_before`는
    포함하지 않는다. 시각은 오프셋이 있는 값이다.
    """

    group_ids: tuple[UUID, ...] | None = None
    updated_after: datetime | None = None
    updated_before: datetime | None = None

    @property
    def is_active(self) -> bool:
        return not (
            self.group_ids is None and self.updated_after is None and self.updated_before is None
        )


@dataclass(frozen=True, slots=True)
class SearchQuery:
    """후보를 모으는 질의 하나. 벡터는 현재 버전에 적힌 모델로 임베딩한 것이고, 키워드는 조각과 같은
    토크나이저가 뽑은 토큰이다(비면 키워드 검색을 건너뛴다)."""

    knowledge_base_id: UUID
    index_version_id: UUID
    dimensions: int
    vector: tuple[float, ...]
    keywords: tuple[str, ...]
    candidates: int
    filter: SearchFilter = SearchFilter()


@dataclass(frozen=True, slots=True)
class SearchHit:
    """후보 하나. 조각의 칸에 문서와 원천과 그룹에서 읽은 칸을 더한 것이고 `rrf_score`는 벡터와
    키워드 순위를 합친 점수다. `rerank_score`는 리랭커가 매긴 점수이고 리랭크하지 않았으면
    `None`이다. `group_id`와 `group`(이름)은 조각이 속한 그룹이다."""

    chunk_id: UUID
    document_id: UUID
    source: str
    key: str
    title: str
    text: str
    location: ChunkLocation
    updated_at: datetime
    effective_date: date | None
    access_groups: tuple[str, ...]
    metadata: Mapping[str, JsonValue]
    group_id: UUID
    group: str
    rrf_score: float
    rerank_score: float | None = None

    @property
    def score(self) -> float:
        """결과에 싣는 점수. 리랭커가 있으면 리랭크 점수이고 없으면 RRF 점수다(명세 "검색 흐름")."""
        return self.rrf_score if self.rerank_score is None else self.rerank_score


@dataclass(frozen=True, slots=True)
class SearchCandidates:
    """후보 모으기의 결과. `is_current`는 같은 문장에서 읽은 "질의한 버전이 아직 현재 버전인가"이다.
    아니면 그사이 버전이 전환된 것이라 호출한 쪽이 결과를 버린다."""

    is_current: bool
    hits: tuple[SearchHit, ...]


@dataclass(frozen=True, slots=True)
class ChunkCheck:
    """검색 저장소에서 받은 조각을 조각 표에서 확인하는 물음(qdrant-search 명세 "검색 한 번의
    차례"). `filter`는 검색이 고른 그룹과 갱신일 기간이다. 지식베이스에 지금 든 그룹인지는
    `filter`와 상관없이 늘 본다."""

    knowledge_base_id: UUID
    index_version_id: UUID
    chunk_ids: tuple[UUID, ...]
    filter: SearchFilter = SearchFilter()


@dataclass(frozen=True, slots=True)
class ConfirmedChunk:
    """확인을 지난 조각. `SearchHit`에서 점수를 뺀 칸에 문서 안의 순번을 더한 것이다. 점수는 확인을
    지난 조각끼리 순위를 매긴 뒤에야 정해지므로 `scored`로 붙인다."""

    chunk_id: UUID
    document_id: UUID
    source: str
    key: str
    title: str
    text: str
    location: ChunkLocation
    updated_at: datetime
    effective_date: date | None
    access_groups: tuple[str, ...]
    metadata: Mapping[str, JsonValue]
    group_id: UUID
    group: str
    ordinal: int

    def scored(self, rrf_score: float) -> SearchHit:
        return SearchHit(
            chunk_id=self.chunk_id,
            document_id=self.document_id,
            source=self.source,
            key=self.key,
            title=self.title,
            text=self.text,
            location=self.location,
            updated_at=self.updated_at,
            effective_date=self.effective_date,
            access_groups=self.access_groups,
            metadata=self.metadata,
            group_id=self.group_id,
            group=self.group,
            rrf_score=rrf_score,
        )


@dataclass(frozen=True, slots=True)
class ConfirmedChunks:
    """확인의 결과. `is_current`는 같은 문장에서 읽은 "확인한 버전이 아직 현재 버전인가"이고, 확인을
    지난 조각이 하나도 없어도 읽는다. `chunks`의 차례는 정하지 않는다."""

    is_current: bool
    chunks: tuple[ConfirmedChunk, ...]


class CandidateScan(StrEnum):
    """벡터 후보를 뽑는 방법(명세 "진단용 검색과 단계", qdrant-search "평가"). `INDEX`는 실제 검색과
    같은 색인 탐색이고, `EXACT`는 색인을 쓰지 않아 모든 조각과의 거리로 정확히 뽑는다. 색인 탐색은
    색인을 지을 때마다 다른 후보를 낼 수 있어 평가는 `EXACT`로 단계의 순위를 낸다. 검색 사본에서는
    Qdrant의 탐색 방법이고, 옛 진단용 검색(`diagnose_candidates`)에서는 HNSW 색인 계획이다."""

    INDEX = "index"
    EXACT = "exact"


@dataclass(frozen=True, slots=True)
class DiagnosedHit:
    """진단용 검색의 줄 하나. 후보(`hit`)에 단계마다의 순위를 더한 것이다. `ordinal`은 그 문서
    안에서 조각의 순번이고, `vector_rank`와 `keyword_rank`는 그 쪽 후보에 들지 못했으면 `None`이다.
    `fused_rank`는 합집합 안에서 RRF 점수 순으로 매긴 1부터의 순위다. 합친 점수는 `hit.rrf_score`다.
    `vector_score`는 질의 벡터와의 코사인 유사도(1에서 코사인 거리를 뺀 값)이고 `keyword_score`는
    키워드 순위를 매긴 값(`diagnose_candidates`는 `ts_rank_cd`, Qdrant에 묻는 검색은 BM25의 합)이며,
    그 쪽 후보에 들지 못했으면 `None`이다."""

    hit: SearchHit
    ordinal: int
    vector_rank: int | None
    keyword_rank: int | None
    fused_rank: int
    vector_score: float | None = None
    keyword_score: float | None = None


@dataclass(frozen=True, slots=True)
class SearchDiagnosis:
    """후보를 순위와 함께 낸 결과. 진단용 검색(`diagnose_candidates`)과 검색 사본을 쓰는 검색
    (`app/find_candidates.py`)이 낸다. `hits`는 벡터 후보와 키워드 후보의 합집합 전부(많아야 후보
    수의 두 배)를 `fused_rank` 순으로 담는다. `fused_rank`가 후보 수 이하인 줄이 검색의 후보다.
    `is_current`의 뜻은 `SearchCandidates`와 같다. `qdrant_ms`는 검색 사본을 쓰는 검색이 Qdrant에
    후보를 물은 시간의 합(ms)이고, 묻지 않았으면 `None`이다. 후보가 같은지 견줄 때는 보지 않는다."""

    is_current: bool
    hits: tuple[DiagnosedHit, ...]
    qdrant_ms: float | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class SearchTiming:
    """검색 한 번에 걸린 시간(ms)과 그 시각. 질의의 내용과 결과, 요청자, 지식베이스의 이름은 담지
    않는다. 리랭커를 쓰지 않은 검색은 `rerank_ms`가 비어 있다(명세 "검색에 걸린 시간의 표").
    `qdrant_ms`는 Qdrant에 후보를 물은 시간의 합이고, 묻지 않은 검색과 이 칸이 생기기 전의 행은
    비어 있다."""

    searched_at: datetime
    total_ms: float
    embedding_ms: float
    sql_ms: float
    rerank_ms: float | None
    qdrant_ms: float | None = None


@dataclass(frozen=True, slots=True)
class SearchLatency:
    """어느 기간의 검색 건수와 전체 시간의 가운데값(p50)과 느린 쪽의 값(p95). 한 건도 없으면
    `count`가 0이고 둘은 `None`이다."""

    count: int
    p50_ms: float | None
    p95_ms: float | None
