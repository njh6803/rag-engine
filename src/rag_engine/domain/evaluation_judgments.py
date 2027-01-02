"""평가의 LLM 관련성 판정의 값(eval-screen 티켓 23, 명세 "LLM 관련성 판정").

판정은 끝난 평가 실행의 마지막 단계(리랭크를 쟀으면 리랭크 뒤, 아니면 합친 뒤) 위쪽
`JUDGED_RANKS`개 조각마다 질의와 관련 있는지 LLM에 묻는다. 판정의 상태와 작업의 ID, 모델, 지시문의
버전은 실행에 적고(`RunJudgment`), 판정값은 조각의 줄에 적는다. 지표는 바뀌지 않고 참고 숫자
둘과 빠진 정답 후보의 수(`JudgmentTally`)를 낸다.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.errors import ErrorCode, JudgeFailureCategory

# 판정하는 마지막 단계의 위쪽 순위.
JUDGED_RANKS: Final = 10


class JudgmentStatus(StrEnum):
    """실행의 판정 상태 여덟. `stopped`는 도는 동안 허용이 꺼져 멈춘 것이다."""

    NONE = "none"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    STOPPED = "stopped"
    CANCELLED = "cancelled"


# 아직 끝나지 않은 판정의 상태. 이 상태의 판정이 있으면 판정을 새로 걸지 못하고, 실행과 세트와
# 지식베이스의 삭제를 거절한다.
ACTIVE_JUDGMENT_STATUSES: Final = frozenset({JudgmentStatus.QUEUED, JudgmentStatus.RUNNING})


@dataclass(frozen=True, slots=True)
class JudgeIdentity:
    """판정값이 누구의 것인지 가리는 모델과 지시문의 버전 번호. 둘 가운데 하나라도 다르면 다른
    판정이다."""

    model: str
    prompt_version: int


@dataclass(frozen=True, slots=True)
class RunJudgment:
    """실행에 적는 판정의 모양. `job_id`는 지금의 판정 작업이고 취소하면 비운다. `skip_reason`은
    건너뛴 까닭, `failure_code`는 실패하거나 멈춘 까닭이다. `failure_category`는 판정기 때문에
    실패했을 때의 갈래다."""

    status: JudgmentStatus = JudgmentStatus.NONE
    job_id: UUID | None = None
    skip_reason: ErrorCode | None = None
    model: str | None = None
    prompt_version: int | None = None
    finished_at: datetime | None = None
    failure_code: ErrorCode | None = None
    failure_category: JudgeFailureCategory | None = None

    @property
    def active(self) -> bool:
        return self.status in ACTIVE_JUDGMENT_STATUSES

    def owned_by(self, job_id: UUID) -> bool:
        """그 작업이 지금의 판정 작업이고 판정이 아직 끝나지 않았는지."""
        return self.active and self.job_id == job_id


@dataclass(frozen=True, slots=True)
class JudgmentCandidate:
    """판정할 조각의 줄 하나와, 그 줄이 가리키는 문서의 지금 모습. 문서 행이 없으면
    `document_group`이 `None`이다. 문서를 완전히 지워 글이 비었으면 `text`가 `None`이다. 글은
    `repr`에서 뺀다(원칙 V)."""

    hit_id: UUID
    query: str = field(repr=False)
    section: tuple[str, ...] | None = field(repr=False)
    text: str | None = field(repr=False)
    document_group: UUID | None
    document_deleted: bool
    relevant: bool | None

    def sendable(self, group_ids: frozenset[UUID]) -> bool:
        """지금 LLM으로 내보내도 되는 조각인지. 글이 남아 있고, 문서가 있고 지워지지 않았으며, 그
        문서의 그룹이 지식베이스의 그룹(`group_ids`)에 들어야 한다."""
        return (
            self.text is not None
            and not self.document_deleted
            and self.document_group is not None
            and self.document_group in group_ids
        )


@dataclass(frozen=True, slots=True)
class JudgmentTally:
    """판정의 진행과 참고 숫자의 재료. `total`은 판정할 조각의 수, `judged`는 판정값이 선 수,
    `relevant`는 그 가운데 관련 있다고 본 수다. `reached`는 판정값이 선 것 가운데 기대 근거에 닿은
    조각의 수, `reached_relevant`는 그 가운데 관련 있다고 본 수다. `candidates`는 빠진 정답 후보,
    곧 기대 근거에 닿지 않았는데 관련 있다고 본 조각의 수에, 이미 기대 근거에 추가한 줄을 더한
    것이다. 판정에서 뺀 조각은 추가한 줄이 아니면 어디에도 세지 않는다."""

    total: int = 0
    judged: int = 0
    relevant: int = 0
    reached: int = 0
    reached_relevant: int = 0
    candidates: int = 0

    @property
    def relevant_rate(self) -> float | None:
        """관련 있다고 본 비율. 판정한 조각이 없으면 `None`이다."""
        return self.relevant / self.judged if self.judged else None

    @property
    def agreement_rate(self) -> float | None:
        """기대 근거에 닿은 조각 가운데 LLM도 관련 있다고 본 비율. 닿은 조각이 없으면
        `None`이다."""
        return self.reached_relevant / self.reached if self.reached else None
