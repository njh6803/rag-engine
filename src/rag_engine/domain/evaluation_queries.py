"""평가 세트의 질의와 기대 근거의 엔티티, 입력 규칙, 지문(eval-screen 명세 "평가 세트",
"데이터 모델과 마이그레이션").

규칙은 질의의 글(`checked_query`), 꼬리표 하나(`checked_tag`), 기대 근거 하나(`checked_evidence`)를
보는 함수와, 그 셋을 모아 합치고 개수를 세는 `normalize_query_content`다. 질의, 글귀, 꼬리표는
유니코드 정규화(NFC)를 하고 앞뒤 공백을 떼어 저장한다. 문서 키는 원천이 준 글자 그대로가 문서를
가리키므로 고치지 않는다. 정리해도 상한 안에 들 수 없게 긴 글은 정규화를 하지 않고 거절한다
(`tidy_text`). 저장할 수 없는 글자(널 문자, 짝 없는 서로게이트)는 어느 칸에서도 거절한다.
거절하는 글은 받은 값을 되울리지 않는다(원칙 V).

지문은 질의의 글과 기대 근거로 정하는 값이다. 문체와 꼬리표, 근거를 적은 차례는 들지 않는다.
규칙을 바꾸면 앞에 저장한 질의, 실행의 사본과 견줄 수 없으므로 바꾸는 일은 결정이다.
"""

import hashlib
import json
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

QUERY_MAX_LENGTH: Final = 1000
PASSAGE_MAX_LENGTH: Final = 2000
TAG_MAX_LENGTH: Final = 50
MAX_TAGS: Final = 20
MAX_EVIDENCE: Final = 20
# 쪽 칸은 4바이트 정수다.
MAX_PAGE: Final = 2**31 - 1

_SURROGATE_CATEGORY: Final = "Cs"
# NFC가 글자 수를 가장 많이 줄이는 배수. 유니코드의 글자 하나는 풀어(NFD) 많아야 네 글자다.
MAX_NFC_SHRINK: Final = 4

_QUERY_RULE: Final = f"질의는 1자 이상 {QUERY_MAX_LENGTH}자 이하로 적는다"
_PASSAGE_RULE: Final = f"글귀는 1자 이상 {PASSAGE_MAX_LENGTH}자 이하로 적는다"
_TAG_RULE: Final = (
    f"꼬리표는 1자 이상 {TAG_MAX_LENGTH}자 이하로 적는다. 쉼표와 줄 바꿈은 쓸 수 없다"
)
_TAG_COUNT_RULE: Final = f"꼬리표는 {MAX_TAGS}개까지다"
_EVIDENCE_COUNT_RULE: Final = f"기대 근거는 1개 이상 {MAX_EVIDENCE}개 이하다"
_PAGE_RULE: Final = f"쪽은 1 이상 {MAX_PAGE} 이하의 정수다"
_SOURCE_RULE: Final = "원천 이름을 적는다"
_KEY_RULE: Final = "문서 키를 적는다"


class QueryStyle(StrEnum):
    """질의의 문체."""

    SENTENCE = "sentence"
    KEYWORD = "keyword"


class EvidenceKind(StrEnum):
    """기대 근거를 정하는 방식. 글귀, 쪽, 문서만이다."""

    PASSAGE = "passage"
    PAGE = "page"
    DOCUMENT = "document"


@dataclass(frozen=True, slots=True)
class ExpectedEvidence:
    """검색이 찾아야 하는 곳 하나. 문서는 원천 이름과 문서 키로 가리킨다. `passage`는 글귀
    방식에만, `page`는 쪽 방식에만 있다."""

    source: str
    key: str
    kind: EvidenceKind
    passage: str | None = None
    page: int | None = None


@dataclass(frozen=True, slots=True)
class QueryContent:
    """규칙대로 다듬은 질의의 내용. `style`이 `None`이면 글에서 추정한다."""

    query: str
    style: QueryStyle | None
    tags: tuple[str, ...]
    evidence: tuple[ExpectedEvidence, ...]


@dataclass(frozen=True, slots=True)
class EvaluationQuery:
    """저장한 질의 하나. `position`은 세트 안의 차례이고 수정해도 바뀌지 않는다. `style_auto`는 그
    문체를 글에서 추정했는지다."""

    id: UUID
    eval_set_id: UUID
    position: int
    query: str
    style: QueryStyle
    style_auto: bool
    tags: tuple[str, ...]
    evidence: tuple[ExpectedEvidence, ...]
    fingerprint: str


class TagPresence(StrEnum):
    """목록을 꼬리표가 있는지로 거르는 갈래."""

    ANY = "any"
    UNTAGGED = "untagged"


@dataclass(frozen=True, slots=True)
class QueryFilter:
    """목록을 거르는 조건. 준 것을 모두 만족하는 질의만 남는다."""

    style: QueryStyle | None = None
    tag: str | None = None
    presence: TagPresence = TagPresence.ANY
    evidence_kind: EvidenceKind | None = None


class InvalidQueryValue(ValueError):
    """질의의 값이 규칙에 어긋난다. `loc`은 어긋난 칸의 이름과 순번이다."""

    def __init__(self, loc: tuple[str | int, ...], message: str) -> None:
        super().__init__(message)
        self.loc = loc


def normalize_query_content(
    query: str,
    style: QueryStyle | None,
    tags: Sequence[str],
    evidence: Sequence[ExpectedEvidence],
) -> QueryContent:
    """질의 한 건의 값을 다듬어 낸다. 같은 꼬리표와 같은 기대 근거는 처음 자리로 합치고, 개수의
    한도는 합친 뒤에 센다. 규칙에 어긋나면 `InvalidQueryValue`를 올린다."""
    return QueryContent(
        query=checked_query(query),
        style=style,
        tags=_checked_tags(tags),
        evidence=_checked_evidence_list(evidence),
    )


def checked_query(raw: str) -> str:
    text = tidy_text(raw, QUERY_MAX_LENGTH)
    if not 1 <= len(text) <= QUERY_MAX_LENGTH or not is_storable(text):
        raise InvalidQueryValue(("query",), _QUERY_RULE)
    return text


def checked_tag(raw: str) -> str:
    tag = tidy_text(raw, TAG_MAX_LENGTH)
    broken = "," in tag or len(tag.splitlines()) > 1 or not is_storable(tag)
    if not 1 <= len(tag) <= TAG_MAX_LENGTH or broken:
        raise InvalidQueryValue((), _TAG_RULE)
    return tag


def tidy_filter_tag(raw: str) -> str:
    """목록을 거를 때 적은 꼬리표를 저장한 꼬리표와 같은 꼴로 만든다."""
    return tidy_text(raw, TAG_MAX_LENGTH)


def checked_evidence(raw: ExpectedEvidence) -> ExpectedEvidence:
    """기대 근거 하나를 다듬는다. 방식에 없는 칸은 버린다."""
    source = raw.source.strip()
    if not source or not is_storable(source):
        raise InvalidQueryValue(("source",), _SOURCE_RULE)
    if not raw.key or not is_storable(raw.key):
        raise InvalidQueryValue(("key",), _KEY_RULE)
    passage: str | None = None
    page: int | None = None
    if raw.kind is EvidenceKind.PASSAGE:
        passage = tidy_text(raw.passage or "", PASSAGE_MAX_LENGTH)
        if not 1 <= len(passage) <= PASSAGE_MAX_LENGTH or not is_storable(passage):
            raise InvalidQueryValue(("passage",), _PASSAGE_RULE)
    elif raw.kind is EvidenceKind.PAGE:
        page = raw.page
        if page is None or not 1 <= page <= MAX_PAGE:
            raise InvalidQueryValue(("page",), _PAGE_RULE)
    return ExpectedEvidence(source, raw.key, raw.kind, passage=passage, page=page)


def query_fingerprint(query: str, evidence: Sequence[ExpectedEvidence]) -> str:
    """질의의 글(NFC)과 기대 근거로 정하는 SHA-256 16진수."""
    rows = sorted(_canonical(item) for item in evidence)
    payload = json.dumps([unicodedata.normalize("NFC", query), rows], ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def _checked_tags(raw: Sequence[str]) -> tuple[str, ...]:
    tags: list[str] = []
    for index, item in enumerate(raw):
        try:
            tags.append(checked_tag(item))
        except InvalidQueryValue as error:
            raise InvalidQueryValue(("tags", index), str(error)) from None
    merged = tuple(dict.fromkeys(tags))
    if len(merged) > MAX_TAGS:
        raise InvalidQueryValue(("tags",), _TAG_COUNT_RULE)
    return merged


def _checked_evidence_list(raw: Sequence[ExpectedEvidence]) -> tuple[ExpectedEvidence, ...]:
    checked: list[ExpectedEvidence] = []
    for index, item in enumerate(raw):
        try:
            checked.append(checked_evidence(item))
        except InvalidQueryValue as error:
            raise InvalidQueryValue(("evidence", index, *error.loc), str(error)) from None
    merged = tuple(dict.fromkeys(checked))
    if not 1 <= len(merged) <= MAX_EVIDENCE:
        raise InvalidQueryValue(("evidence",), _EVIDENCE_COUNT_RULE)
    return merged


def tidy_text(raw: str, max_length: int) -> str:
    """질의, 글귀, 꼬리표를 저장하기 전에 다듬는 방식(앞뒤 공백, NFC). `max_length`는 다듬은 글의
    상한이다.

    정리해도 상한 안에 들 수 없게 긴 글은 NFC를 하지 않고 앞뒤 공백만 뗀다. 순서가 어긋난 결합
    문자가 길게 이어진 글의 NFC는 파이썬의 판에 따라 글자 수의 제곱만큼 걸리기 때문이다(프로브
    `.scratch/eval-screen/probes/nfc-long-cells/`). 돌려주는 글은 `max_length`보다 길어서 길이
    검사를 지나지 못하고, 저장한 값과 견주면 같은 것이 없다.
    """
    stripped = raw.strip()
    if len(stripped) > max_length * MAX_NFC_SHRINK:
        return stripped
    return unicodedata.normalize("NFC", stripped)


def is_storable(text: str) -> bool:
    """PostgreSQL의 text 칸에 담을 수 있는지(널 문자와 짝 없는 서로게이트가 없는지) 본다."""
    return "\x00" not in text and not any(
        unicodedata.category(char) == _SURROGATE_CATEGORY for char in text
    )


def _canonical(evidence: ExpectedEvidence) -> str:
    value: str | int | None = evidence.page
    if evidence.passage is not None:
        value = unicodedata.normalize("NFC", evidence.passage)
    return json.dumps(
        [evidence.source, evidence.key, evidence.kind.value, value], ensure_ascii=False
    )
