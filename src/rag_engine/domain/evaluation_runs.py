"""평가 실행의 값(eval-screen 티켓 09, 명세 "평가 실행"과 "데이터 모델과 마이그레이션").

실행은 평가를 시작하는 요청을 받은 때의 세트 사본(`RunQuery`)을 가진다. 작업자가 돌기 시작할 때의
지식베이스 설정(`RunSettings`)을 적고, 질의를 하나씩 재며 결과(`QueryResult`)를 저장하고, 끝나면
지표의 요약(`RunMetrics`)을 적는다. 뒤에 세트나 지식베이스를 고쳐도 실행에 적힌 값은 남는다.

평가 세트와 지식베이스의 짝(`RunPair`)마다 끝난 실행 하나를 기준 실행으로 정할 수 있고, 다른
실행의 오르내림은 기준과 함께 든 질의로만 낸다.
"""

import hashlib
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, StrEnum, auto
from typing import Final, Literal
from uuid import UUID

from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_judgments import JudgmentTally, RunJudgment
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    ExpectedEvidence,
    QueryStyle,
    TagPresence,
)
from rag_engine.domain.evaluation_scores import MissCause, QueryScore, StageMetrics
from rag_engine.domain.evidence_check import EvidenceProblem

# 최소 점수로 거른 뒤의 참고 단계 이름. 리랭크 뒤의 순위에서 점수가 실행에 적은 최소 점수 이상인
# 줄만 남긴 것이고, 리랭크까지 잰 실행에 최소 점수가 있을 때만 지표에 든다(eval-screen 명세
# "평가 실행").
MIN_SCORE_STAGE: Final = "min_score"


class RunStatus(StrEnum):
    """실행의 상태 여섯. `not_started`는 일정의 회차가 시작하지 못한 기록이다."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NOT_STARTED = "not_started"


# 아직 끝나지 않은 상태. 작업자는 이 상태의 실행에만 쓰고, 이 상태의 실행이 있으면 세트와
# 지식베이스의 삭제를 거절한다.
ACTIVE_RUN_STATUSES: Final = frozenset({RunStatus.QUEUED, RunStatus.RUNNING})


class NotStartedReason(StrEnum):
    """일정의 회차가 시작하지 않은 까닭. 앞 평가가 대기 중이었는지 돌고 있었는지다."""

    QUEUED = "queued"
    RUNNING = "running"


class StarterKind(StrEnum):
    ACCOUNT = "account"
    TOKEN = "token"
    SCHEDULE = "schedule"


@dataclass(frozen=True, slots=True)
class Starter:
    """평가를 시작하거나 취소한 것의 갈래와 이름. 계정의 이름이나 토큰의 이름이며 일정이면 cron
    표현식이다.
    계정과 토큰을 가리키지 않아, 지워도 지난 실행에 남는다."""

    kind: StarterKind
    name: str


@dataclass(frozen=True, slots=True)
class RunSettings:
    """작업자가 돌기 시작할 때의 색인 버전과 지식베이스 설정. 색인 버전의 UUID는 값이라 그 버전의
    행이 정리되어도 남는다. `chunking`은 색인 버전에 적힌 청킹 설정을 통째로 담는다."""

    index_version_id: UUID
    index_version_number: int
    chunking: Mapping[str, JsonValue]
    embedding_model: str
    reranker_enabled: bool
    reranker_model: str | None
    min_score: float | None
    candidates: int


@dataclass(frozen=True, slots=True)
class RunMetrics:
    """완료된 실행의 지표 요약. 단계의 이름은 `vector`, `keyword`, `fused`, `rerank`와 참고 단계
    `MIN_SCORE_STAGE`이고, 잰 질의가 없는 줄은 들지 않는다. `untagged`는 꼬리표가 하나도 없는
    질의의 단계별 지표다. 이 칸이 생기기 전에 끝난 실행의 요약에는 없어 비어 있다."""

    stages: Mapping[str, StageMetrics]
    styles: Mapping[str, Mapping[str, StageMetrics]]
    tags: Mapping[str, Mapping[str, StageMetrics]]
    untagged: Mapping[str, StageMetrics] = field(default_factory=dict[str, StageMetrics])


class RunOutcome(StrEnum):
    FOUND = "found"
    MISSED = "missed"
    UNEVALUABLE = "unevaluable"


@dataclass(frozen=True, slots=True)
class UnevaluableEvidence:
    """평가할 수 없게 한 기대 근거 하나. `index`는 질의의 기대 근거 목록에서의 자리다."""

    index: int
    problem: EvidenceProblem


@dataclass(frozen=True, slots=True)
class QueryResult:
    """질의 하나의 결과. 평가할 수 없으면 `unevaluable`만, 잰 질의는 단계별 채점 재료(`scores`)를
    담고 놓친 질의면 떨어진 곳(`miss_cause`)을 더 담는다."""

    outcome: RunOutcome
    unevaluable: tuple[UnevaluableEvidence, ...] = ()
    miss_cause: MissCause | None = None
    scores: Mapping[str, QueryScore] = field(default_factory=dict[str, QueryScore])


@dataclass(frozen=True, slots=True)
class RunQuery:
    """시작할 때 뜬 질의의 사본과 그 결과(재기 전에는 `None`)."""

    id: UUID
    run_id: UUID
    query_id: UUID
    position: int
    query: str
    style: QueryStyle
    tags: tuple[str, ...]
    evidence: tuple[ExpectedEvidence, ...]
    fingerprint: str
    result: QueryResult | None = None


@dataclass(frozen=True, slots=True)
class ScoredQuery:
    """질의 사본 하나에서 두 실행을 견줄 때 쓰는 것만 담은 것. 질의의 글과 기대 근거는 없다."""

    id: UUID
    fingerprint: str
    result: QueryResult | None


@dataclass(frozen=True, slots=True)
class StagePlace:
    """조각이 한 단계의 순위에서 놓인 자리(1부터)와 그 단계의 점수."""

    rank: int
    score: float


@dataclass(frozen=True, slots=True)
class RunHit:
    """질의 하나의 결과에 든 조각 하나(eval-screen 티켓 11). `places`는 단계의 이름마다의 자리이고
    그 단계의 후보에 들지 못한 단계는 없다. `matched_evidence`는 이 조각이 닿은 기대 근거의
    번호(0부터, 질의의 기대 근거 목록에서의 자리)다. 문서를 완전히 지우면 `section`과 `text`가
    `None`이 된다. `document_id`는 그때의 문서를 가리키는 값이고 지금 문서가 있다는 뜻이 아니다."""

    document_id: UUID
    source: str
    key: str
    document_name: str
    section: tuple[str, ...] | None
    text: str | None
    places: Mapping[str, StagePlace]
    matched_evidence: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class EvidenceAddition:
    """빠진 정답 후보를 기대 근거에 추가한 때와 사람. 그때 추가했다는 기록이라, 뒤에 세트에서 그
    기대 근거를 지워도 남는다."""

    at: datetime
    by: Starter


@dataclass(frozen=True, slots=True)
class MissingCandidate:
    """빠진 정답 후보 하나: 마지막 단계(`stage`)의 위쪽에 온 조각 가운데 기대 근거에 닿지 않았는데
    LLM이 관련 있다고 본 것(이미 추가한 것은 다시 판정한 값과 상관없이 남는다)과, 그 조각이 나온
    질의의 사본."""

    hit_id: UUID
    hit: RunHit
    query: RunQuery
    stage: Literal["rerank", "fused"]
    added: EvidenceAddition | None

    @property
    def rank(self) -> int:
        """마지막 단계의 순위."""
        return self.hit.places[self.stage].rank


def query_for_addition(copy: RunQuery, found: Sequence[EvaluationQuery]) -> EvaluationQuery | None:
    """후보를 기대 근거에 더할 지금의 질의(eval-screen 명세 "빠진 정답 후보"). 사본이 떠 온 질의가
    지금도 있으면 글(NFC)이 같을 때만 그것이다. 글을 고친 질의는 다른 것을 묻는 질의일 수 있다. 그
    질의가 없으면 글이 같은 질의가 하나뿐일 때 그것이다. 그 밖에는 `None`이다. `found`는 세트의
    질의 가운데 사본의 질의이거나 글이 같은 것을 모두 담는다."""
    text = unicodedata.normalize("NFC", copy.query)
    for query in found:
        if query.id == copy.query_id:
            return query if unicodedata.normalize("NFC", query.query) == text else None
    same = [query for query in found if unicodedata.normalize("NFC", query.query) == text]
    return same[0] if len(same) == 1 else None


@dataclass(frozen=True, slots=True)
class RunQueryFilter:
    """실행의 질의 목록을 거르는 조건. `None`은 거르지 않는다."""

    outcome: RunOutcome | None = None
    style: QueryStyle | None = None
    tag: str | None = None
    presence: TagPresence = TagPresence.ANY
    miss_cause: MissCause | None = None


@dataclass(frozen=True, slots=True)
class RunQueryView:
    """실행의 질의 하나와, 그 질의가 가리키는 문서 가운데 지금 있는 것의 UUID."""

    query: RunQuery
    document_ids: Mapping[tuple[str, str], UUID]

    def document_id_of(self, source: str, key: str) -> UUID | None:
        """그 원천의 그 키의 문서가 지금 있으면 그 UUID."""
        return self.document_ids.get((source, key))


@dataclass(frozen=True, slots=True)
class RunQueryDetail(RunQueryView):
    """질의 하나를 읽을 때의 결과. 조각의 글은 여기에만 든다."""

    hits: tuple[RunHit, ...]

    def hit_document_id(self, hit: RunHit) -> UUID | None:
        """그 줄의 문서가 지금도 있으면 그 UUID. 지워졌거나 같은 키의 다른 문서가 됐으면 `None`."""
        current = self.document_id_of(hit.source, hit.key)
        return current if current == hit.document_id else None


@dataclass(frozen=True, slots=True)
class EvaluationRun:
    """평가 실행 하나. `query_count`는 사본에 든 질의의 수이고 `measured_count`는 그 가운데 결과가
    있는 수다. 세트의 이름과 상태는 시작하지 않은 일정 회차에서 비어 있을 수 있다."""

    id: UUID
    eval_set_id: UUID
    knowledge_base_id: UUID
    status: RunStatus
    rerank: bool
    started_by: Starter
    requested_at: datetime
    eval_set_name: str | None
    knowledge_base_name: str | None
    eval_set_modified_at: datetime | None
    eval_set_fingerprint: str | None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancelled_by: Starter | None = None
    settings: RunSettings | None = None
    changed_index_version_number: int | None = None
    failure_code: ErrorCode | None = None
    metrics: RunMetrics | None = None
    query_count: int = 0
    measured_count: int = 0
    is_baseline: bool = False
    baseline_set_at: datetime | None = None
    # 이 실행을 넣은 일정. 손으로 시작했거나 그 일정이 삭제되면 비어 있다.
    schedule_id: UUID | None = None
    not_started_reason: NotStartedReason | None = None
    # 평가가 끝나면 판정을 걸지. 시작 요청이나 일정이 정한다.
    judge: bool = False
    judgment: RunJudgment = field(default_factory=RunJudgment)


class RerankScope(Enum):
    """짝마다 가장 최근에 끝난 실행을 고를 때, 리랭크를 쟀는지로 좁히는 범위."""

    ANY = auto()
    WITHOUT_RERANK = auto()
    WITH_RERANK = auto()


@dataclass(frozen=True, slots=True)
class TrendRun:
    """지표의 흐름 그래프에 드는 실행 하나. 대기 중이거나 도는 것은 들지 않는다. `stages`는 끝까지
    돈 실행의 단계별 지표이고, 그 밖의 상태거나 평가할 수 있는 질의가 없었으면 비어 있다."""

    id: UUID
    eval_set_id: UUID
    knowledge_base_id: UUID
    status: RunStatus
    rerank: bool
    requested_at: datetime
    started_at: datetime | None
    stages: Mapping[str, StageMetrics]


@dataclass(frozen=True, slots=True)
class RunPair:
    """실행이나 일정이 하나라도 있는 평가 세트와 지식베이스의 짝. 이름과 질의 수는 지금의
    것이다."""

    eval_set_id: UUID
    knowledge_base_id: UUID
    eval_set_name: str
    knowledge_base_name: str
    query_count: int


@dataclass(frozen=True, slots=True)
class RunFilter:
    """실행 목록을 거르는 조건. `None`은 거르지 않는다."""

    eval_set_id: UUID | None = None
    knowledge_base_id: UUID | None = None
    status: RunStatus | None = None


@dataclass(frozen=True, slots=True)
class RunOwner:
    """삭제되면 실행이 함께 삭제되는 것. 평가 세트나 지식베이스 하나를 가리킨다."""

    eval_set_id: UUID | None = None
    knowledge_base_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class QueueCounts:
    """설치 전체에서 지금 도는 평가와 판정의 수와 기다리는 수."""

    running: int
    waiting: int


@dataclass(frozen=True, slots=True)
class DeletionImpact:
    """세트나 지식베이스를 삭제하면 함께 삭제되는 것과 삭제를 막는 실행. 기준 실행이 하나뿐이면
    시작한 때를, 일정이 하나뿐이면 cron 표현식을 함께 담는다. `judgment_tallies`는 삭제를
    막는 실행 가운데 판정이 도는 것의 진행이다."""

    run_count: int
    baseline_count: int
    baseline_started_at: datetime | None
    schedule_count: int
    schedule_cron: str | None
    blocking: tuple[EvaluationRun, ...]
    judgment_tallies: Mapping[UUID, JudgmentTally] = field(
        default_factory=dict[UUID, JudgmentTally]
    )


def set_fingerprint(query_fingerprints: Iterable[str]) -> str:
    """세트의 지문: 사본에 든 질의의 지문을 정렬해 이은 것의 해시다. 문체와 꼬리표만 고친 세트는
    지문이 같다. 병합한 뒤에 규칙을 고치면 앞의 실행과 견줄 수 없게 된다."""
    joined = "".join(sorted(query_fingerprints))
    return hashlib.sha256(joined.encode()).hexdigest()
