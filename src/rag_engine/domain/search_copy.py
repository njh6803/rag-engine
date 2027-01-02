"""검색 사본에 넣고 찾는 값(qdrant-search 명세 "검색 사본의 모양과 이름"). 실패의 까닭과 예외는
`errors.py`의 `CopyFailureReason`, `SearchCopyError`다.

검색 사본은 색인 버전 하나의 조각을 검색 저장소에 따로 담아 둔 것이다. 사본은 UUID로 가리키고, 저장
이름을 짓는 일은 어댑터가 한다. 이 값들은 `SearchCopy` 포트가 주고받는다.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.entities import CandidateScan, SearchFilter
from rag_engine.domain.errors import DOCUMENT_COPY_REASONS, CopyFailureReason
from rag_engine.domain.service_reach import UnreachableReason

# 사본의 형식 버전. 컬렉션의 이름 짓는 법, 칸의 이름, 낱말 번호를 얻는 법, BM25의 식과 상수, 평균
# 길이, 찾기 색인의 종류가 모두 든다. 올리면 재색인 없이 사본만 다시 채운다. 올려야 하는데 올리지
# 않았는지는 나가는 요청을 저장해 둔 것과 견주는 시험이 본다.
SEARCH_COPY_FORMAT_VERSION: Final = 1


@dataclass(frozen=True, slots=True)
class CopyChunk:
    """사본에 넣는 조각 하나. `words`는 조각 표의 키워드 칸에 담긴 낱말과 그 낱말이 나온 횟수다.
    형태소 분석을 다시 하지 않는다. 낱말의 값(BM25)은 어댑터가 넣을 때 셈한다."""

    chunk_id: UUID
    document_id: UUID
    group_id: UUID
    updated_at: datetime
    vector: tuple[float, ...]
    words: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class CopyChunkValues:
    """사본에 든 조각 하나의 값. 조각 표와 견줄 때 읽는다. 벡터와 낱말은 싣지 않는다."""

    chunk_id: UUID
    document_id: UUID
    group_id: UUID
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CopyQuery:
    """후보를 찾는 질의 하나. `words`는 조각의 키워드 칸과 같은 함수로 쪼갠 낱말이고 비면 벡터만
    묻는다. `candidates`는 벡터와 낱말마다 받을 수의 상한이다. `scan`이 `EXACT`면 벡터 후보를 조각
    모두와 견줘 뽑는다. `filter.group_ids`가 빈 튜플이면 맞는 조각이 없다."""

    vector: tuple[float, ...]
    words: tuple[str, ...]
    candidates: int
    scan: CandidateScan = CandidateScan.INDEX
    filter: SearchFilter = SearchFilter()


@dataclass(frozen=True, slots=True)
class CopyHit:
    """후보 하나. `score`는 벡터 쪽이면 코사인 유사도이고 낱말 쪽이면 BM25의 합이다."""

    chunk_id: UUID
    score: float


@dataclass(frozen=True, slots=True)
class CopyCandidates:
    """질의 하나의 후보. 두 목록 모두 점수가 높은 차례이고, 점수가 같은 조각의 차례는 정하지
    않는다."""

    by_vector: tuple[CopyHit, ...]
    by_words: tuple[CopyHit, ...]


@dataclass(frozen=True, slots=True)
class CopyTarget:
    """살아 있는 색인 버전 하나와 그 사본의 상태 줄. 줄이 없으면(사본이 없으면) 뒤의 칸이 모두
    `None`이다."""

    index_version_id: UUID
    dimensions: int
    copy_id: UUID | None
    format_version: int | None
    fill_started_at: datetime | None
    collection_created_at: datetime | None
    filled_at: datetime | None

    @property
    def usable_copy_id(self) -> UUID | None:
        """물을 수 있는 사본의 UUID. 줄이 있고, 형식 버전이 맞고, 컬렉션을 만들었고, 다 채운
        것이다."""
        usable = copy_usable(self.format_version, self.collection_created_at, self.filled_at)
        return self.copy_id if usable else None


class CopyReadiness(StrEnum):
    """화면이 보이는 사본의 모습(qdrant-search 명세 "관리 API")."""

    READY = "ready"
    FILLING = "filling"
    WAITING = "waiting"


@dataclass(frozen=True, slots=True)
class FillChunks:
    """한 색인 버전의 조각 수와, 그 가운데 반영 대기 표시가 있는 문서의 조각 수."""

    total: int
    left_to_fill: int


@dataclass(frozen=True, slots=True)
class CopyProgress:
    state: CopyReadiness
    total_chunks: int
    filled_chunks: int


def measure_copy(target: CopyTarget, chunks: FillChunks) -> CopyProgress:
    """사본의 모습과 조각 수 둘. 쓸 수 있는 사본은 모두 채운 것으로 센다('값이 잘못됨'으로 남은
    표시가 있어도 검색은 그 사본으로 답한다). 컬렉션을 아직 만들지 못했거나 형식 버전이 다른
    사본은 채운 조각이 없다. 그 밖에는 반영 대기 표시가 없는 문서의 조각을 채운 것으로 센다.
    채우기를 시작한 뒤에 올리거나 고친 문서를 채운 것으로 세지 않으려는 것이다. 그래서 채운 수는
    문서 단위로 늘고, 이미 채운 문서에 새 표시가 남으면 줄어든다. 0이면 차례를 기다리는 것으로
    본다. 작업자는 버전의 줄과 표시를 먼저 적고 문서를 표시 번호 차례로 반영하므로, 줄만 있는
    것은 채우는 중이 아니다."""
    if target.usable_copy_id is not None:
        return CopyProgress(CopyReadiness.READY, chunks.total, chunks.total)
    holds_nothing = (
        target.collection_created_at is None or target.format_version != SEARCH_COPY_FORMAT_VERSION
    )
    if holds_nothing:
        return CopyProgress(CopyReadiness.WAITING, chunks.total, 0)
    filled = chunks.total - chunks.left_to_fill
    state = CopyReadiness.FILLING if filled > 0 else CopyReadiness.WAITING
    return CopyProgress(state, chunks.total, filled)


@dataclass(frozen=True, slots=True)
class CopyMark:
    """반영할 수 있는 반영 대기 표시 하나. `copy_id`는 읽은 때의 사본이고, `number`가 그대로인
    표시만 지운다."""

    document_id: UUID
    index_version_id: UUID
    copy_id: UUID
    number: int


def copy_usable(
    format_version: int | None,
    collection_created_at: datetime | None,
    filled_at: datetime | None,
) -> bool:
    """검색이 물을 수 있는 사본인지. 줄이 있고(`format_version`이 있다), 형식 버전이 맞고, 컬렉션을
    만들었고, 다 채운 것이다. 검색과 진단 묶음이 같은 규칙을 쓴다."""
    return (
        format_version == SEARCH_COPY_FORMAT_VERSION
        and collection_created_at is not None
        and filled_at is not None
    )


@dataclass(frozen=True, slots=True)
class CopyVersionReport:
    """색인 버전 하나의 사본의 모습과 남은 반영 대기 표시. 진단 묶음이 읽는다. 사본의 줄이 없으면
    앞의 칸(`format_version`부터 `rejection`까지)이 모두 `None`이다. `chunk_count`는 조각 표의 그
    버전 조각 수이고 `unfilled_chunk_count`는 그 가운데 반영 대기 표시가 있는 문서의 조각 수다.
    다 채운 사본(`filled_at`이 있다)이면 채우기가 남긴 표시만 센다. `marks`는 남은 표시를 적힌
    까닭마다 센 수(까닭이 없으면 `None`)다."""

    format_version: int | None
    fill_started_at: datetime | None
    collection_created_at: datetime | None
    filled_at: datetime | None
    rejection: CopyFailureReason | None
    chunk_count: int
    unfilled_chunk_count: int
    marks: Mapping[CopyFailureReason | None, int]
    oldest_marked_at: datetime | None

    @property
    def filled_chunk_count(self) -> int:
        """사본에 채운 조각 수. 줄이 없거나 형식 버전이 다르거나 컬렉션을 아직 만들지 못했으면
        0이다(채우는 진행은 조각의 수로 센다)."""
        if self.format_version != SEARCH_COPY_FORMAT_VERSION or self.collection_created_at is None:
            return 0
        return self.chunk_count - self.unfilled_chunk_count


@dataclass(frozen=True, slots=True)
class CopyStoreProbe:
    """검색 저장소에 물어 본 결과. `failure`가 `None`이면 닿았고 비밀 키를 받았다. 닿지 못했으면
    `failure`가 `UNREACHABLE`이고 `unreachable_reason`이 그 갈래이며, 그 밖에는 갈래가 `None`이다.
    `host`와 `port`는 주소에서 읽은 값이고 실을 수 없는 호스트면 빈 글자와 0이다. `version`은
    저장소가 알린 버전이고 읽지 못했으면 `None`이다."""

    host: str
    port: int
    failure: CopyFailureReason | None
    unreachable_reason: UnreachableReason | None
    version: str | None


class CopyBlock(StrEnum):
    """검색 사본이 막힌 까닭(qdrant-search 명세 "Qdrant가 멈추거나 거절할 때"). 진단 묶음은 이
    넷으로 알리고, 대시보드는 작업자의 키만 틀린 때를 한 번 더 갈라 알리며(`app/copy_block.py`),
    검색의 오류는 닿지 못함과 거절(나머지 셋) 둘로 묶어 알린다. 적힌 순서가 둘 이상일 때 고르는
    차례다."""

    UNREACHABLE = "unreachable"
    BAD_KEY = "bad_key"
    NO_SPACE = "no_space"
    REJECTED = "rejected"


def choose_copy_block(
    asked: CopyFailureReason | None, recorded: Collection[CopyFailureReason]
) -> CopyBlock | None:
    """지금 물은 결과(`asked`, 정상이면 `None`)와 사본의 줄과 표시에 적힌 까닭(`recorded`)에서
    하나를 고른다. 없으면 `None`이다.

    닿지 못함은 지금 물은 결과로만 안다. 지난번에 적힌 것은 돌아온 뒤에도 남아 있을 수 있다. 키가
    다름은 작업자에 적은 키만 틀린 설치를 놓치지 않게 적힌 것도 본다. 자리가 없음과 그 밖의 거절은
    물어서는 드러나지 않아 적힌 것으로 안다. '값이 잘못됨'처럼 셋에 들지 않는 까닭은 '그 밖의
    거절'이다."""
    if asked is CopyFailureReason.UNREACHABLE:
        return CopyBlock.UNREACHABLE
    reasons = set(recorded) - {CopyFailureReason.UNREACHABLE}
    if asked is not None:
        reasons.add(asked)
    if CopyFailureReason.BAD_KEY in reasons:
        return CopyBlock.BAD_KEY
    if CopyFailureReason.NO_SPACE in reasons:
        return CopyBlock.NO_SPACE
    return CopyBlock.REJECTED if reasons else None


@dataclass(frozen=True, slots=True)
class DocumentCopyMark:
    """문서의 반영 대기 표시 하나를 화면의 문서 상태와 `ingest --wait`의 끝으로 읽을 때 보는 것.
    `left_by_chunk_change`는 조각이 바뀌어 남은 표시라는 뜻이고, `failure_reason`은 반영하지 못한
    까닭이며 적히지 않았으면 `None`이다. `changed_since_failure`는 거절당한 내용을 읽은 뒤에 조각이
    바뀌어 바뀐 내용은 아직 넣어 보지 않았다는 뜻이다."""

    index_version_id: UUID
    left_by_chunk_change: bool
    failure_reason: CopyFailureReason | None
    changed_since_failure: bool

    @property
    def keeps_document_ingesting(self) -> bool:
        """검색이 보는 버전의 이 표시가 색인이 성공한 문서를 '수집 중'으로 보이게 한다. 채우기와
        색인 작업이 사본에 넣기 전에 새로 남긴 표시는, 그 문서만의 거절이 적히지 않았으면 치지
        않는다(명세 "문서의 상태와 한 줄"). 같은 규칙을 SQL로 옮긴 것이 문서 목록의 상태
        거르기(`adapters/postgres/overall_status.py`)다."""
        return self.left_by_chunk_change or self.failure_reason in DOCUMENT_COPY_REASONS
