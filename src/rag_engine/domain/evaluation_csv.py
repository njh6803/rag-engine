"""평가 세트 CSV의 규칙(eval-screen 명세 "CSV"). 바이트를 글로 읽는 것, 글을 질의들로 읽는 것,
질의들을 내려받는 파일로 적는 것까지이고 저장은 하지 않는다.

한 줄에 질의 하나와 기대 근거 하나를 적는다. `group`에 같은 값을 적은 줄들은 질의 한 건이고,
질의의 글과 문체와 꼬리표는 첫 줄의 것을 쓴다. 틀린 곳이 하나라도 있으면 질의를 내지 않고, 처음
`MAX_REPORTED_ERRORS`곳과 전체 수를 낸다. 틀린 곳이 싣는 값은 문체와 쪽과 머리 줄의 모르는
이름뿐이고 `MAX_REPORTED_VALUE_LENGTH`자까지다. 질의와 글귀 같은 다른 칸의 값은 싣지 않는다(원칙 V).
다만 머리 줄이 없는 파일은 첫 줄이 머리 줄로 읽히므로 거기 적힌 글이 모르는 이름으로 그 길이까지
실린다.

파일의 질의가 부르는 쪽이 준 상한을 넘으면 넘은 질의의 내용은 들지 않고 수만 센다. 크기 제한
안의 파일도 줄이 수십만이면 질의 객체가 수백 MiB가 되기 때문이다. 상한을 넘은 묶음은 줄마다의 틀린
곳만 보고 첫 줄과의 어긋남과 기대 근거의 수는 보지 않는다. 그 파일은 상한 때문에 거절된다.

내려받는 파일에서 `= + - @ 탭 CR`로 시작하는 칸은 앞에 작은따옴표 하나를 붙인다. 표 계산
프로그램이 그런 칸을 수식으로 돌리기 때문이다. 읽을 때 그 작은따옴표를 뗀다.
"""

import contextlib
import csv
import io
import re
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from rag_engine.domain.evaluation_queries import (
    MAX_EVIDENCE,
    MAX_PAGE,
    MAX_TAGS,
    PASSAGE_MAX_LENGTH,
    QUERY_MAX_LENGTH,
    TAG_MAX_LENGTH,
    EvaluationQuery,
    EvidenceKind,
    ExpectedEvidence,
    InvalidQueryValue,
    QueryContent,
    QueryStyle,
    checked_evidence,
    checked_query,
    checked_tag,
    is_storable,
    tidy_text,
)
from rag_engine.domain.nfc import MAX_NFC_SHRINK


class CsvColumn(StrEnum):
    """CSV의 칸. 머리 줄에 이 이름 여덟이 모두 있어야 하고 차례는 자유롭다."""

    QUERY = "query"
    GROUP = "group"
    STYLE = "style"
    TAGS = "tags"
    SOURCE = "source"
    KEY = "key"
    PASSAGE = "passage"
    PAGE = "page"


class CsvReason(StrEnum):
    """틀린 곳의 까닭. 화면이 까닭마다 문장을 짓는다."""

    COLUMN_MISSING = "column_missing"
    COLUMN_UNKNOWN = "column_unknown"
    COLUMN_DUPLICATED = "column_duplicated"
    UNREADABLE_LINE = "unreadable_line"
    CELL_COUNT_MISMATCH = "cell_count_mismatch"
    REQUIRED = "required"
    TOO_LONG = "too_long"
    INVALID_CHARACTER = "invalid_character"
    TOO_MANY_TAGS = "too_many_tags"
    STYLE_UNKNOWN = "style_unknown"
    PAGE_NOT_A_NUMBER = "page_not_a_number"
    PAGE_OUT_OF_RANGE = "page_out_of_range"
    PASSAGE_AND_PAGE = "passage_and_page"
    GROUP_MISMATCH = "group_mismatch"
    TOO_MANY_EVIDENCE = "too_many_evidence"


CSV_COLUMNS: Final = tuple(CsvColumn)
# 올리는 파일의 크기 상한. 관리 포트의 프록시는 본문 전체(파일과 다른 칸)에 11MiB를 건다.
CSV_MAX_BYTES: Final = 10 * 1024 * 1024
MAX_REPORTED_ERRORS: Final = 100
MAX_REPORTED_VALUE_LENGTH: Final = 50

_STYLE_LABELS: Final[Mapping[QueryStyle, str]] = {
    QueryStyle.SENTENCE: "문장형",
    QueryStyle.KEYWORD: "키워드형",
}
_STYLES: Final[Mapping[str, QueryStyle]] = {label: style for style, label in _STYLE_LABELS.items()}
_GUARDED_LEADS: Final = frozenset("=+-@\t\r")
_GUARD: Final = "'"
_BYTE_ORDER_MARK: Final = chr(0xFEFF)
_INTEGER: Final = re.compile(r"[+-]?\d+")


@dataclass(frozen=True, slots=True)
class CsvLineError:
    """틀린 곳 하나. `line`은 파일의 줄 번호(1부터)이고, 여러 줄에 걸친 기록은 시작한 줄이다.
    `column`은 칸 하나를 가리키지 못하면(줄 전체, 머리 줄의 모르는 이름) `None`이다. `value`는 문체,
    쪽, 모르는 이름에만 있고 `cells`는 칸 수가 다를 때만 있다."""

    line: int
    column: CsvColumn | None
    reason: CsvReason
    value: str | None = None
    cells: int | None = None


@dataclass(frozen=True, slots=True)
class ParsedCsv:
    """읽은 결과. 틀린 곳이 있거나 파일의 질의가 `max_queries`를 넘으면 `queries`는 비어 있다.
    `query_count`는 파일의 질의 수이고, `row_count`는 머리 줄과 빈 줄을 뺀 줄의 수이고, `errors`는
    처음 `MAX_REPORTED_ERRORS`곳이다."""

    row_count: int
    queries: tuple[QueryContent, ...]
    errors: tuple[CsvLineError, ...]
    error_count: int
    bad_line_count: int
    query_count: int


@dataclass(slots=True)
class _Errors:
    """틀린 곳을 처음 `MAX_REPORTED_ERRORS`곳만 들고 나머지는 센다. 틀린 곳은 줄 차례로 온다."""

    listed: list[CsvLineError] = field(default_factory=list[CsvLineError])
    count: int = 0
    bad_line_count: int = 0
    last_line: int = 0

    def add(self, found: Sequence[CsvLineError]) -> None:
        for error in found:
            self.count += 1
            if error.line != self.last_line:
                self.bad_line_count += 1
                self.last_line = error.line
            if len(self.listed) < MAX_REPORTED_ERRORS:
                self.listed.append(error)


@dataclass(slots=True)
class _Draft:
    """읽는 중인 질의 하나. `query`는 첫 줄의 글이 틀렸으면 비어 있다. `style_text`와 `tag_texts`는
    묶음의 뒤 줄과 견줄 첫 줄의 값이다."""

    query: str
    style_text: str
    style: QueryStyle | None
    tags: tuple[str, ...]
    tag_texts: frozenset[str]
    evidence: dict[ExpectedEvidence, None] = field(default_factory=dict[ExpectedEvidence, None])


def decode_csv(data: bytes) -> str | None:
    """UTF-8(맨 앞의 BOM은 뗀다)로 먼저 읽고, 안 되면 CP949로 읽는다. 둘 다 아니면 `None`이다."""
    with contextlib.suppress(UnicodeDecodeError):
        return data.decode("utf-8-sig")
    try:
        return data.decode("cp949")
    except UnicodeDecodeError:
        return None


def parse_evaluation_csv(text: str, *, max_queries: int) -> ParsedCsv:
    records = _records(text)
    line, header = next(records, (1, list[str]()))
    order, errors = _header_of(line, header)
    reading = _Reading(order, max_queries, errors)
    if not errors.count:
        for line, cells in records:
            reading.read(line, cells)
            if cells is None:
                break
    return reading.result()


def render_evaluation_csv(queries: Sequence[EvaluationQuery]) -> bytes:
    """내려받는 파일. BOM이 붙은 UTF-8이고 줄 끝은 CRLF다. 기대 근거가 여럿인 질의만 `group`에
    1부터 번호를 적는다."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([column.value for column in CSV_COLUMNS])
    group = 0
    for query in queries:
        label = ""
        if len(query.evidence) > 1:
            group += 1
            label = str(group)
        for evidence in query.evidence:
            cells = (
                query.query,
                label,
                _STYLE_LABELS[query.style],
                ", ".join(query.tags),
                evidence.source,
                evidence.key,
                evidence.passage or "",
                "" if evidence.page is None else str(evidence.page),
            )
            writer.writerow([_guard(cell) for cell in cells])
    return (_BYTE_ORDER_MARK + buffer.getvalue()).encode("utf-8")


def _records(text: str) -> Iterator[tuple[int, list[str] | None]]:
    """빈 줄을 뺀 기록과 그 기록이 시작한 줄 번호. 따옴표가 틀렸거나 칸 하나가 `csv` 모듈의
    한도(기본 131,072자)를 넘어 읽을 수 없으면 `None`을 내고 멈춘다. 어디서 다시 시작할지 알 수 없기
    때문이다."""
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    while True:
        line = reader.line_num + 1
        try:
            cells = next(reader)
        except StopIteration:
            return
        except csv.Error:
            yield line, None
            return
        if any(cell.strip() for cell in cells):
            yield line, cells


def _header_of(line: int, cells: list[str] | None) -> tuple[list[CsvColumn], _Errors]:
    """머리 줄의 칸 차례와 틀린 곳. 머리 줄의 칸 수에는 상한이 없어, 틀린 곳을 목록에 모으지 않고
    생기는 대로 센다."""
    errors = _Errors()
    if cells is None:
        errors.add([CsvLineError(line, None, CsvReason.UNREADABLE_LINE)])
        return [], errors
    order: list[CsvColumn] = []
    for cell in cells:
        name = cell.strip()
        try:
            column = CsvColumn(name.lower())
        except ValueError:
            errors.add([_valued(line, None, CsvReason.COLUMN_UNKNOWN, name)])
            continue
        if column in order:
            errors.add([CsvLineError(line, column, CsvReason.COLUMN_DUPLICATED)])
            continue
        order.append(column)
    errors.add(
        [
            CsvLineError(line, column, CsvReason.COLUMN_MISSING)
            for column in CSV_COLUMNS
            if column not in order
        ]
    )
    return order, errors


def _valued(line: int, column: CsvColumn | None, reason: CsvReason, value: str) -> CsvLineError:
    return CsvLineError(line, column, reason, value=value[:MAX_REPORTED_VALUE_LENGTH])


@dataclass(slots=True)
class _Reading:
    """머리 줄 뒤의 줄들을 차례로 읽는다."""

    order: Sequence[CsvColumn]
    max_queries: int
    errors: _Errors = field(default_factory=_Errors)
    drafts: list[_Draft] = field(default_factory=list[_Draft])
    groups: dict[str, _Draft] = field(default_factory=dict[str, _Draft])
    # 상한을 넘어 내용을 들지 않는 묶음의 이름. 뒤 줄을 새 질의로 세지 않는 데만 쓴다.
    overflow_groups: set[str] = field(default_factory=set[str])
    query_count: int = 0
    row_count: int = 0
    # 칸 수가 틀려 읽지 않고 넘긴 줄이 있었는지. 그 줄이 어느 묶음의 첫 줄이었는지는 알 수 없다.
    skipped_line: bool = False

    def read(self, line: int, cells: list[str] | None) -> None:
        if cells is None:
            self.errors.add([CsvLineError(line, None, CsvReason.UNREADABLE_LINE)])
            return
        self.row_count += 1
        if len(cells) != len(self.order):
            self.skipped_line = True
            mismatch = CsvReason.CELL_COUNT_MISMATCH
            self.errors.add([CsvLineError(line, None, mismatch, cells=len(cells))])
            return
        row = {column: _unguard(cell) for column, cell in zip(self.order, cells, strict=True)}
        self._add_row(line, row)

    def result(self) -> ParsedCsv:
        errors = self.errors
        if errors.count:
            listed, bad_lines = tuple(errors.listed), errors.bad_line_count
            return ParsedCsv(self.row_count, (), listed, errors.count, bad_lines, self.query_count)
        kept = () if self.query_count > self.max_queries else self.drafts
        queries = tuple(
            QueryContent(draft.query, draft.style, draft.tags, tuple(draft.evidence))
            for draft in kept
        )
        return ParsedCsv(self.row_count, queries, (), 0, 0, self.query_count)

    def _add_row(self, line: int, row: Mapping[CsvColumn, str]) -> None:
        label = row[CsvColumn.GROUP].strip()
        draft = self.groups.get(label) if label else None
        if draft is not None:
            self.errors.add(_mismatches(line, row, draft))
            self._add_evidence(line, row, draft)
        elif label in self.overflow_groups:
            self.errors.add(_evidence_of(line, row)[1])
        else:
            self._add_query(line, label, row)

    def _add_query(self, line: int, label: str, row: Mapping[CsvColumn, str]) -> None:
        draft, found = _first_line(line, row)
        # 앞에서 넘긴 줄이 이 묶음의 첫 줄이었다면 이 줄의 빈 질의는 틀린 것이 아니다. 파일은
        # 넘긴 줄 때문에 이미 거절되고, 고쳐 다시 올리면 빈 질의를 그때 본다.
        if label and self.skipped_line and not row[CsvColumn.QUERY].strip():
            found = [error for error in found if error.column is not CsvColumn.QUERY]
        self.errors.add(found)
        self.query_count += 1
        if self.query_count > self.max_queries:
            if label:
                self.overflow_groups.add(label)
            self.errors.add(_evidence_of(line, row)[1])
            return
        self.drafts.append(draft)
        if label:
            self.groups[label] = draft
        self._add_evidence(line, row, draft)

    def _add_evidence(self, line: int, row: Mapping[CsvColumn, str], draft: _Draft) -> None:
        evidence, found = _evidence_of(line, row)
        self.errors.add(found)
        # 상한을 넘긴 묶음은 이미 틀렸으므로 더 쌓지 않는다.
        if evidence is None or len(draft.evidence) > MAX_EVIDENCE or evidence in draft.evidence:
            return
        draft.evidence[evidence] = None
        if len(draft.evidence) > MAX_EVIDENCE:
            self.errors.add([CsvLineError(line, None, CsvReason.TOO_MANY_EVIDENCE)])


def _first_line(line: int, row: Mapping[CsvColumn, str]) -> tuple[_Draft, list[CsvLineError]]:
    found: list[CsvLineError] = []
    query = ""
    try:
        query = checked_query(row[CsvColumn.QUERY])
    except InvalidQueryValue:
        reason = _text_reason(row[CsvColumn.QUERY], QUERY_MAX_LENGTH)
        found.append(CsvLineError(line, CsvColumn.QUERY, reason))
    style_text = _tidy_style(row[CsvColumn.STYLE])
    style = _STYLES.get(style_text)
    if style_text and style is None:
        shown = _shown_style(style_text)
        found.append(_valued(line, CsvColumn.STYLE, CsvReason.STYLE_UNKNOWN, shown))
    tag_texts = _split_tags(row[CsvColumn.TAGS])
    tags, tag_errors = _tags_of(line, tag_texts)
    draft = _Draft(query, style_text, style, tags, frozenset(tag_texts))
    return draft, [*found, *tag_errors]


def _mismatches(line: int, row: Mapping[CsvColumn, str], draft: _Draft) -> list[CsvLineError]:
    """묶음의 뒤 줄은 질의, 문체, 꼬리표를 비우거나 첫 줄과 같게 적는다."""
    query = tidy_text(row[CsvColumn.QUERY], QUERY_MAX_LENGTH)
    style_text = _tidy_style(row[CsvColumn.STYLE])
    tag_texts = frozenset(_split_tags(row[CsvColumn.TAGS]))
    differs = {
        CsvColumn.QUERY: bool(query and draft.query and query != draft.query),
        CsvColumn.STYLE: bool(style_text and style_text != draft.style_text),
        # 첫 줄의 꼬리표가 상한을 넘으면 다 들고 있지 않아 견주지 않는다. 그 줄은 이미 틀렸다.
        CsvColumn.TAGS: bool(
            tag_texts and len(draft.tag_texts) <= MAX_TAGS and tag_texts != draft.tag_texts
        ),
    }
    return [
        CsvLineError(line, column, CsvReason.GROUP_MISMATCH)
        for column, different in differs.items()
        if different
    ]


def _tidy_style(raw: str) -> str:
    """문체 칸을 다듬는다. 아는 문체는 몇 글자라, 틀린 값으로 싣는 길이를 상한으로 삼는다."""
    return tidy_text(raw, MAX_REPORTED_VALUE_LENGTH)


def _shown_style(style_text: str) -> str:
    """틀린 문체로 실을 글. 길어서 정리하지 않은 글도 실리는 앞부분은 NFC를 한다."""
    head = style_text[: MAX_REPORTED_VALUE_LENGTH * MAX_NFC_SHRINK]
    return unicodedata.normalize("NFC", head)


def _split_tags(raw: str) -> list[str]:
    """꼬리표 칸을 나누고 같은 것은 처음 자리로 합친다. 상한을 하나 넘기면 그만 모은다. 그 줄은
    이미 틀린 줄이라 나머지를 들 까닭이 없다."""
    found: dict[str, None] = {}
    for piece in raw.split(","):
        if tag := tidy_text(piece, TAG_MAX_LENGTH):
            found[tag] = None
            if len(found) > MAX_TAGS:
                break
    return list(found)


def _tags_of(line: int, tag_texts: Sequence[str]) -> tuple[tuple[str, ...], list[CsvLineError]]:
    """같은 꼬리표는 처음 자리로 합친다. 틀린 꼬리표는 줄마다 첫 하나만 알린다."""
    tags: list[str] = []
    found: list[CsvLineError] = []
    for text in tag_texts:
        try:
            tags.append(checked_tag(text))
        except InvalidQueryValue:
            reason = _text_reason(text, TAG_MAX_LENGTH)
            found.append(CsvLineError(line, CsvColumn.TAGS, reason))
            break
    merged = tuple(dict.fromkeys(tags))
    if len(merged) > MAX_TAGS:
        found.append(CsvLineError(line, CsvColumn.TAGS, CsvReason.TOO_MANY_TAGS))
    return merged, found


def _evidence_of(
    line: int, row: Mapping[CsvColumn, str]
) -> tuple[ExpectedEvidence | None, list[CsvLineError]]:
    """그 줄의 기대 근거와 틀린 칸. 틀린 칸이 있으면 기대 근거는 `None`이다. 문서 키는 원천이 준
    글자 그대로다."""
    source = row[CsvColumn.SOURCE].strip()
    key = row[CsvColumn.KEY]
    passage = tidy_text(row[CsvColumn.PASSAGE], PASSAGE_MAX_LENGTH)
    page_text = row[CsvColumn.PAGE].strip()
    found: list[CsvLineError] = []
    for column, text in ((CsvColumn.SOURCE, source), (CsvColumn.KEY, key)):
        if not text:
            found.append(CsvLineError(line, column, CsvReason.REQUIRED))
        elif not is_storable(text):
            found.append(CsvLineError(line, column, CsvReason.INVALID_CHARACTER))
    page = _page_of(page_text) if page_text and not passage else None
    if passage and page_text:
        found.append(CsvLineError(line, CsvColumn.PASSAGE, CsvReason.PASSAGE_AND_PAGE))
    elif len(passage) > PASSAGE_MAX_LENGTH:
        found.append(CsvLineError(line, CsvColumn.PASSAGE, CsvReason.TOO_LONG))
    elif passage and not is_storable(passage):
        found.append(CsvLineError(line, CsvColumn.PASSAGE, CsvReason.INVALID_CHARACTER))
    elif isinstance(page, CsvReason):
        found.append(_valued(line, CsvColumn.PAGE, page, page_text))
    if found or isinstance(page, CsvReason):
        return None, found
    if passage:
        kind = EvidenceKind.PASSAGE
    elif page is not None:
        kind = EvidenceKind.PAGE
    else:
        kind = EvidenceKind.DOCUMENT
    evidence = ExpectedEvidence(source, key, kind, passage=passage or None, page=page)
    return checked_evidence(evidence), []


def _page_of(text: str) -> int | CsvReason:
    """적힌 쪽 번호. 읽지 못하면 그 까닭이다."""
    if not _INTEGER.fullmatch(text):
        return CsvReason.PAGE_NOT_A_NUMBER
    # 아주 긴 숫자를 정수로 바꾸면 파이썬이 거절하므로 자릿수를 먼저 본다.
    digits = text.lstrip("+-").lstrip("0")
    if text.startswith("-") or not digits or len(digits) > len(str(MAX_PAGE)):
        return CsvReason.PAGE_OUT_OF_RANGE
    number = int(digits)
    # 전각 0처럼 ASCII가 아닌 0은 위의 `lstrip`이 남긴다. 아래 끝도 여기서 본다.
    return number if 1 <= number <= MAX_PAGE else CsvReason.PAGE_OUT_OF_RANGE


def _text_reason(raw: str, max_length: int) -> CsvReason:
    """저장 규칙이 거절한 글의 까닭."""
    text = tidy_text(raw, max_length)
    if not text:
        return CsvReason.REQUIRED
    if len(text) > max_length:
        return CsvReason.TOO_LONG
    return CsvReason.INVALID_CHARACTER


def _guard(cell: str) -> str:
    return _GUARD + cell if cell[:1] in _GUARDED_LEADS else cell


def _unguard(cell: str) -> str:
    if cell[:1] == _GUARD and cell[1:2] in _GUARDED_LEADS:
        return cell[1:]
    return cell
