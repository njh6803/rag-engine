"""검색 사본을 채우고 반영하는 유스케이스가 함께 쓰는 것. 받는 포트의 묶음과, 한 차례에 한 일의
보고다(qdrant-search 명세 "사본 채우기", "밀린 표시를 훑는 반영 반복").

app 층은 로그를 남기지 않는다. 부른 쪽(작업자)이 보고를 읽어 남긴다. 보고에는 UUID, 수, 시간,
까닭, 마친 요청의 종류, 예기치 않은 예외가 든다. 질의의 글, 낱말, 벡터는 싣지 않는다(원칙 V).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.errors import CopyFailureReason, TransientFailure
from rag_engine.domain.ports import CopyLocks, SearchCopy, UnitOfWork

# 문서와 상관없이 모든 요청이 실패하는 까닭. 남은 표시 모두에 적고 다음 차례까지 쉰다.
SHARED_REASONS: Final = frozenset(
    {CopyFailureReason.UNREACHABLE, CopyFailureReason.BAD_KEY, CopyFailureReason.NO_SPACE}
)
# 만난 차례를 이어 돌지 않고 다음 차례까지 쉬게 하는 까닭. 컬렉션이 없다는 답은 채우기를 새로
# 시작하므로, 쉬지 않으면 같은 답이 이어질 때 채우기를 쉼 없이 되풀이한다.
_RESTING_REASONS: Final = SHARED_REASONS | {CopyFailureReason.MISSING}


class SentRequest(StrEnum):
    """검색 저장소가 마쳤다고 답한 요청의 종류."""

    UPSERT = "upsert"
    DELETE = "delete"


@dataclass(frozen=True, slots=True)
class CopyDeps:
    unit_of_work: UnitOfWork
    search_copy: SearchCopy
    locks: CopyLocks
    now: Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class FillStarted:
    index_version_id: UUID
    copy_id: UUID
    documents: int


@dataclass(frozen=True, slots=True)
class FillFinished:
    index_version_id: UUID
    seconds: float


@dataclass(frozen=True, slots=True)
class CopyFailed:
    """반영하지 못한 까닭. 문서의 반영이 아니면(컬렉션 만들기, 목록 읽기) `document_id`가, 버전과
    상관없으면 `index_version_id`가 `None`이다."""

    reason: CopyFailureReason
    index_version_id: UUID | None = None
    document_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CopyReport:
    """한 일의 보고. `reflected`는 표시를 지운 (문서, 버전)이고 `errors`는 예기치 않은 예외다.
    `compared`는 컬렉션의 목록을 읽어 견줬다는 뜻이다."""

    started: tuple[FillStarted, ...] = ()
    created: tuple[UUID, ...] = ()
    finished: tuple[FillFinished, ...] = ()
    reflected: tuple[tuple[UUID, UUID], ...] = ()
    failures: tuple[CopyFailed, ...] = ()
    errors: tuple[Exception, ...] = ()
    sent: frozenset[SentRequest] = frozenset()
    compared: bool = False

    def __add__(self, other: "CopyReport") -> "CopyReport":
        return CopyReport(
            started=self.started + other.started,
            created=self.created + other.created,
            finished=self.finished + other.finished,
            reflected=self.reflected + other.reflected,
            failures=self.failures + other.failures,
            errors=self.errors + other.errors,
            sent=self.sent | other.sent,
            compared=self.compared or other.compared,
        )

    @property
    def progressed(self) -> bool:
        """채우기를 시작했거나 컬렉션을 만들었거나 표시를 지웠다."""
        return bool(self.started or self.created or self.reflected)

    @property
    def resting(self) -> bool:
        """이어 돌지 말고 다음 차례까지 쉬어야 한다."""
        return any(failure.reason in _RESTING_REASONS for failure in self.failures) or any(
            isinstance(error, TransientFailure) for error in self.errors
        )


async def guarded(step: Awaitable[CopyReport]) -> CopyReport:
    """단계 하나의 예기치 않은 예외를 보고에 담는다. 그 앞 단계가 커밋한 일의 보고를 잃지 않고,
    버전이나 문서 하나의 예외가 다른 것을 막지 않는다."""
    try:
        return await step
    except Exception as error:
        return CopyReport(errors=(error,))


def finished_fill(
    index_version_id: UUID, since: datetime | None, now: datetime
) -> tuple[FillFinished, ...]:
    """`since`는 다 채운 것으로 적은 채우기를 시작한 때다. 적지 않았으면 `None`이다."""
    if since is None:
        return ()
    return (FillFinished(index_version_id, (now - since).total_seconds()),)
