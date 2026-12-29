"""평가 실행의 값(eval-screen 티켓 09, 명세 "평가 실행"과 "데이터 모델과 마이그레이션").

실행은 평가를 시작하는 요청을 받은 때의 세트 사본(`RunQuery`)을 가진다. 작업자가 돌기 시작할 때의
지식베이스 설정(`RunSettings`)을 적고, 질의를 하나씩 재며 결과(`QueryResult`)를 저장하고, 끝나면
지표의 요약(`RunMetrics`)을 적는다. 뒤에 세트나 지식베이스를 고쳐도 실행에 적힌 값은 남는다.
"""

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_queries import ExpectedEvidence, QueryStyle
from rag_engine.domain.evaluation_scores import MissCause, QueryScore, StageMetrics
from rag_engine.domain.evidence_check import EvidenceProblem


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
    """완료된 실행의 지표 요약. 단계의 이름은 `vector`, `keyword`, `fused`, `rerank`이고, 잰 질의가
    없는 줄은 들지 않는다."""

    stages: Mapping[str, StageMetrics]
    styles: Mapping[str, Mapping[str, StageMetrics]]
    tags: Mapping[str, Mapping[str, StageMetrics]]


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
    """설치 전체에서 지금 도는 평가의 수와 기다리는 수."""

    running: int
    waiting: int


@dataclass(frozen=True, slots=True)
class DeletionImpact:
    """세트나 지식베이스를 삭제하면 함께 삭제되는 것과 삭제를 막는 실행. 기준 실행이 하나뿐이면
    시작한 때를, 일정이 하나뿐이면 cron 표현식을 함께 담는다."""

    run_count: int
    baseline_count: int
    baseline_started_at: datetime | None
    schedule_count: int
    schedule_cron: str | None
    blocking: tuple[EvaluationRun, ...]


def set_fingerprint(query_fingerprints: Iterable[str]) -> str:
    """세트의 지문: 사본에 든 질의의 지문을 정렬해 이은 것의 해시다. 문체와 꼬리표만 고친 세트는
    지문이 같다. 병합한 뒤에 규칙을 고치면 앞의 실행과 견줄 수 없게 된다."""
    joined = "".join(sorted(query_fingerprints))
    return hashlib.sha256(joined.encode()).hexdigest()
