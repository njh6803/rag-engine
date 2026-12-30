"""평가 세트 CSV의 규칙(eval-screen 명세 "CSV"). 규칙 표를 그대로 시험한다."""

import csv
import io
import json
import tracemalloc
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Literal
from uuid import uuid4

import pytest

from rag_engine.domain.evaluation_csv import (
    CSV_COLUMNS,
    MAX_REPORTED_ERRORS,
    CsvColumn,
    CsvLineError,
    CsvReason,
    ParsedCsv,
    decode_csv,
    parse_evaluation_csv,
    render_evaluation_csv,
)
from rag_engine.domain.evaluation_queries import (
    EvaluationQuery,
    EvidenceKind,
    ExpectedEvidence,
    QueryStyle,
)

# 설정 `RAG_EVALUATION_MAX_QUERIES`의 기본값.
LIMIT = 1000
HEADER = "query,group,style,tags,source,key,passage,page"
BOM = chr(0xFEFF)


def csv_of(*lines: str) -> str:
    return "\r\n".join((HEADER, *lines)) + "\r\n"


def parse(text: str, max_queries: int = LIMIT) -> ParsedCsv:
    return parse_evaluation_csv(text, max_queries=max_queries)


def parsed(*lines: str) -> ParsedCsv:
    return parse(csv_of(*lines))


def only_error(result: ParsedCsv) -> CsvLineError:
    assert result.error_count == 1, result.errors
    assert result.queries == ()
    return result.errors[0]


def test_칸의_이름은_명세의_여덟이다() -> None:
    assert [column.value for column in CSV_COLUMNS] == HEADER.split(",")


def test_머리_줄의_차례가_달라도_이름으로_읽는다() -> None:
    result = parse("key,source,page,passage,tags,style,group,query\r\n문서,원천,3,,,,,질문?\r\n")

    [query] = result.queries
    assert query.query == "질문?"
    assert query.evidence == (ExpectedEvidence("원천", "문서", EvidenceKind.PAGE, page=3),)


def test_머리_줄은_대소문자와_양_끝_공백을_가리지_않는다() -> None:
    result = parse(" Query ,GROUP,Style,tags,SOURCE,key,passage,page\r\n질문,,,,원천,문서,,\r\n")

    assert result.error_count == 0
    assert len(result.queries) == 1


def test_빠진_이름을_알리고_파일_전체를_거부한다() -> None:
    result = parse("query,group,style,tags,source,key,passage\r\n질문,,,,a,b,\r\n")

    assert result.errors == (CsvLineError(1, CsvColumn.PAGE, CsvReason.COLUMN_MISSING),)
    assert result.queries == ()


def test_모르는_이름은_50자까지만_알린다() -> None:
    header = HEADER + "," + "가" * 60
    result = parse(header + "\r\n")

    assert result.errors == (CsvLineError(1, None, CsvReason.COLUMN_UNKNOWN, value="가" * 50),)


def test_같은_이름이_두_번_있으면_거부한다() -> None:
    result = parse(HEADER + ",query\r\n")

    assert result.errors == (CsvLineError(1, CsvColumn.QUERY, CsvReason.COLUMN_DUPLICATED),)


def test_빈_파일은_여덟_이름이_모두_빠진_것이다() -> None:
    result = parse("")

    assert [error.reason for error in result.errors] == [CsvReason.COLUMN_MISSING] * 8


def test_글귀만_적으면_글귀_쪽만_적으면_쪽_둘_다_비우면_문서만이다() -> None:
    result = parsed(
        "하나,,,,원천,a,글귀,",
        "둘,,,,원천,b,,7",
        "셋,,,,원천,c,,",
    )

    assert [query.evidence[0] for query in result.queries] == [
        ExpectedEvidence("원천", "a", EvidenceKind.PASSAGE, passage="글귀"),
        ExpectedEvidence("원천", "b", EvidenceKind.PAGE, page=7),
        ExpectedEvidence("원천", "c", EvidenceKind.DOCUMENT),
    ]


def test_글귀와_쪽을_함께_적은_줄은_틀린_줄이다() -> None:
    error = only_error(parsed("질문,,,,원천,a,글귀,7"))

    assert error == CsvLineError(2, CsvColumn.PASSAGE, CsvReason.PASSAGE_AND_PAGE)


@pytest.mark.parametrize(
    ("style", "expected"),
    [("문장형", QueryStyle.SENTENCE), (" 키워드형 ", QueryStyle.KEYWORD), ("", None)],
)
def test_문체는_문장형_키워드형_빈_칸이다(style: str, expected: QueryStyle | None) -> None:
    [query] = parsed(f"질문,,{style},,원천,a,,").queries

    assert query.style is expected


def test_모르는_문체는_값을_50자까지_싣고_알린다() -> None:
    error = only_error(parsed(f"질문,,{'문' * 60},,원천,a,,"))

    assert error == CsvLineError(2, CsvColumn.STYLE, CsvReason.STYLE_UNKNOWN, value="문" * 50)


@pytest.mark.parametrize(
    ("page", "reason"),
    [
        ("십이", CsvReason.PAGE_NOT_A_NUMBER),
        ("1.5", CsvReason.PAGE_NOT_A_NUMBER),
        ("0", CsvReason.PAGE_OUT_OF_RANGE),
        ("-3", CsvReason.PAGE_OUT_OF_RANGE),
        ("2147483648", CsvReason.PAGE_OUT_OF_RANGE),
    ],
)
def test_쪽이_숫자가_아니거나_범위_밖이면_값을_싣고_알린다(page: str, reason: CsvReason) -> None:
    error = only_error(parsed(f"질문,,,,원천,a,,{page}"))

    assert error == CsvLineError(2, CsvColumn.PAGE, reason, value=page)


def test_꼬리표는_한_칸에_쉼표로_나눠_적고_빈_값은_버린다() -> None:
    [query] = parsed('질문,,,"계약, 인사 ,,계약",원천,a,,').queries

    assert query.tags == ("계약", "인사")


def test_꼬리표가_20개를_넘으면_틀린_줄이다() -> None:
    tags = ",".join(str(number) for number in range(21))
    error = only_error(parsed(f'질문,,,"{tags}",원천,a,,'))

    assert error == CsvLineError(2, CsvColumn.TAGS, CsvReason.TOO_MANY_TAGS)


def test_긴_꼬리표와_줄_바꿈이_든_꼬리표는_거절한다() -> None:
    result = parsed(f"질문,,,{'가' * 51},원천,a,,", '질문,,,"가\n나",원천,a,,')

    assert [(error.line, error.reason) for error in result.errors] == [
        (2, CsvReason.TOO_LONG),
        (3, CsvReason.INVALID_CHARACTER),
    ]


@pytest.mark.parametrize(
    ("line", "column"),
    [
        (",,,,원천,a,,", CsvColumn.QUERY),
        ("질문,,,,,a,,", CsvColumn.SOURCE),
        ("질문,,,,원천,,,", CsvColumn.KEY),
    ],
)
def test_비울_수_없는_칸이_비면_알린다(line: str, column: CsvColumn) -> None:
    error = only_error(parsed(line))

    assert error == CsvLineError(2, column, CsvReason.REQUIRED)


@pytest.mark.parametrize(
    ("line", "column"),
    [
        (f"{'가' * 1001},,,,원천,a,,", CsvColumn.QUERY),
        (f"질문,,,,원천,a,{'나' * 2001},", CsvColumn.PASSAGE),
    ],
)
def test_긴_질의와_글귀는_값_없이_알린다(line: str, column: CsvColumn) -> None:
    error = only_error(parsed(line))

    assert error == CsvLineError(2, column, CsvReason.TOO_LONG)


def test_저장할_수_없는_글자는_거절한다() -> None:
    error = only_error(parsed("질\x00문,,,,원천,a,,"))

    assert error == CsvLineError(2, CsvColumn.QUERY, CsvReason.INVALID_CHARACTER)


def test_붙어_있지_않은_줄도_group이_같으면_한_질의다() -> None:
    result = parsed(
        "첫째,a,,,원천,1,,",
        "둘째,,,,원천,2,,",
        ",a,,,원천,3,,",
        "첫째,a,,,원천,1,,",
    )

    assert [query.query for query in result.queries] == ["첫째", "둘째"]
    assert [item.key for item in result.queries[0].evidence] == ["1", "3"]
    assert result.row_count == 4


def test_묶음의_뒤_줄은_비우거나_첫_줄과_같아야_한다() -> None:
    result = parsed(
        "질문,g,문장형,계약,원천,1,,",
        "질문,g,문장형,계약,원천,2,,",
        "다른 질문,g,,,원천,3,,",
        ",g,키워드형,,원천,4,,",
        ",g,,인사,원천,5,,",
    )

    assert [(error.line, error.column, error.reason) for error in result.errors] == [
        (4, CsvColumn.QUERY, CsvReason.GROUP_MISMATCH),
        (5, CsvColumn.STYLE, CsvReason.GROUP_MISMATCH),
        (6, CsvColumn.TAGS, CsvReason.GROUP_MISMATCH),
    ]


def test_첫_줄이_문체를_비우고_뒤_줄이_적으면_다른_것이다() -> None:
    error = only_error(parsed("질문,g,,,원천,1,,", ",g,문장형,,원천,2,,"))

    assert error == CsvLineError(3, CsvColumn.STYLE, CsvReason.GROUP_MISMATCH)


def test_group을_비운_줄은_줄_하나가_질의_한_건이다() -> None:
    result = parsed("질문,,,,원천,1,,", "질문,,,,원천,1,,")

    assert len(result.queries) == 2


def test_질의의_기대_근거는_합친_뒤_20개까지다() -> None:
    lines = ["질문,g,,,원천,0,,"] + [f",g,,,원천,{number},," for number in range(21)]

    error = only_error(parsed(*lines))

    assert error == CsvLineError(23, None, CsvReason.TOO_MANY_EVIDENCE)


def test_따옴표로_감싼_칸의_쉼표와_줄_바꿈과_두_번_적은_따옴표를_읽는다() -> None:
    [query] = parsed('"쉼표, ""따옴표""",,,,원천,a,"첫 줄\n둘째 줄",').queries

    assert query.query == '쉼표, "따옴표"'
    assert query.evidence[0].passage == "첫 줄\n둘째 줄"


def test_줄_번호는_파일의_줄_번호이고_여러_줄_칸은_시작한_줄이다() -> None:
    result = parsed('"첫 줄\n둘째 줄\n셋째 줄",,,,원천,a,,', "질문,,,,,a,,")

    error = only_error(result)
    assert error.line == 5


@pytest.mark.parametrize("newline", ["\r\n", "\n"])
def test_CRLF와_LF를_모두_받고_빈_줄은_건너뛴다(newline: str) -> None:
    text = newline.join(("", HEADER, "", "질문,,,,원천,a,,", ",,,,,,,", "")) + newline

    result = parse(text)

    assert result.error_count == 0
    assert result.row_count == 1


def test_칸_수가_다르면_칸_수를_알린다() -> None:
    error = only_error(parsed("질문,,,,원천,a,글귀, 쉼표,"))

    assert error == CsvLineError(2, None, CsvReason.CELL_COUNT_MISMATCH, cells=9)


def test_닫히지_않은_따옴표는_그_줄에서_읽기를_멈춘다() -> None:
    error = only_error(parsed("질문,,,,원천,a,,", '"닫지 않은,,,,원천,a,,'))

    assert error == CsvLineError(3, None, CsvReason.UNREADABLE_LINE)


def test_틀린_곳은_처음_100곳까지_싣고_모두_몇_곳인지_센다() -> None:
    lines = [",,,,,a,," for _ in range(120)]

    result = parsed(*lines)

    assert MAX_REPORTED_ERRORS == 100
    assert len(result.errors) == 100
    assert result.error_count == 240
    assert result.bad_line_count == 120


def test_머리_줄의_칸이_아주_많아도_틀린_곳을_객체로_쌓아_두지_않는다() -> None:
    # 칸마다 객체를 쌓으면 이 크기에서 10MiB를 넘고, 처음 100곳만 남기면 그보다 한참 아래다.
    cells = 100_000
    header = ",".join(["a"] * cells)

    tracemalloc.start()
    try:
        result = parse(header)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert result.error_count == cells + len(CSV_COLUMNS)
    assert len(result.errors) == MAX_REPORTED_ERRORS
    assert peak < 5 * 1024 * 1024, f"최대 {peak}바이트를 썼다"


def test_틀린_줄이_하나라도_있으면_질의를_내지_않는다() -> None:
    result = parsed("질문,,,,원천,a,,", ",,,,원천,a,,")

    assert result.queries == ()


@pytest.mark.parametrize(
    "data",
    [
        (BOM + "질문").encode(),
        "질문".encode(),
        "질문".encode("cp949"),
    ],
    ids=["BOM 붙은 UTF-8", "BOM 없는 UTF-8", "CP949"],
)
def test_UTF8과_CP949를_읽는다(data: bytes) -> None:
    assert decode_csv(data) == "질문"


def test_둘_다_아니면_읽지_못한다() -> None:
    assert decode_csv(b"\xff\xff") is None


def _query(
    query: str,
    evidence: Sequence[ExpectedEvidence],
    *,
    tags: tuple[str, ...] = (),
    style: QueryStyle = QueryStyle.SENTENCE,
) -> EvaluationQuery:
    return EvaluationQuery(
        id=uuid4(),
        eval_set_id=uuid4(),
        position=1,
        query=query,
        style=style,
        style_auto=True,
        tags=tags,
        evidence=tuple(evidence),
        fingerprint="x",
    )


def _rows(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def test_내려받는_파일은_BOM이_붙은_UTF8이고_CRLF이며_여덟_칸이다() -> None:
    data = render_evaluation_csv(
        [_query("질문", [ExpectedEvidence("원천", "a", EvidenceKind.DOCUMENT)])]
    )

    assert data.startswith(BOM.encode())
    assert data.endswith(b"\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert _rows(data) == [
        HEADER.split(","),
        ["질문", "", "문장형", "", "원천", "a", "", ""],
    ]


def test_기대_근거가_여럿인_질의만_group에_1부터_번호를_적는다() -> None:
    one = [ExpectedEvidence("원천", "a", EvidenceKind.PAGE, page=2)]
    two = [
        ExpectedEvidence("원천", "b", EvidenceKind.PASSAGE, passage="글귀"),
        ExpectedEvidence("원천", "c", EvidenceKind.DOCUMENT),
    ]

    rows = _rows(
        render_evaluation_csv(
            [_query("하나", one), _query("둘", two, tags=("가", "나")), _query("셋", two)]
        )
    )[1:]

    assert [row[1] for row in rows] == ["", "1", "1", "2", "2"]
    assert rows[1] == ["둘", "1", "문장형", "가, 나", "원천", "b", "글귀", ""]
    assert rows[0][7] == "2"


@pytest.mark.parametrize("lead", ["=", "+", "-", "@", "\t", "\r"])
def test_수식으로_읽히는_칸은_작은따옴표를_달고_나갔다가_떼어져_들어온다(lead: str) -> None:
    key = f"{lead}문서"
    original = _query("=1+1", [ExpectedEvidence("원천", key, EvidenceKind.DOCUMENT)])

    data = render_evaluation_csv([original])
    [_, row] = _rows(data)
    assert row[0] == "'=1+1"
    assert row[5] == f"'{key}"
    decoded = decode_csv(data)
    assert decoded is not None
    [query] = parse(decoded).queries
    assert query.query == "=1+1"
    assert query.evidence[0].key == key


def test_작은따옴표로_시작하는_글은_뒤가_여섯_글자가_아니면_그대로다() -> None:
    [query] = parsed("'따옴표,,,,원천,a,,").queries

    assert query.query == "'따옴표"


def test_내려받은_파일을_다시_읽으면_질의와_근거와_문체와_꼬리표가_같다() -> None:
    stored = [
        _query(
            '쉼표, "따옴표"',
            [
                ExpectedEvidence("원천", "a", EvidenceKind.PASSAGE, passage="첫 줄\n둘째 줄"),
                ExpectedEvidence("원천", "b", EvidenceKind.PAGE, page=2),
            ],
            tags=("계약", "-5"),
            style=QueryStyle.KEYWORD,
        ),
        _query("둘째", [ExpectedEvidence("원천", "c", EvidenceKind.DOCUMENT)]),
    ]

    decoded = decode_csv(render_evaluation_csv(stored))
    assert decoded is not None
    result = parse(decoded)

    assert result.errors == ()
    assert [(q.query, q.style, q.tags, q.evidence) for q in result.queries] == [
        (q.query, q.style, q.tags, q.evidence) for q in stored
    ]


def test_묶음_첫_줄의_칸_수가_틀리면_뒤_줄의_빈_질의는_알리지_않는다() -> None:
    header = "query,group,style,tags,source,key,passage,page"
    parsed = parse(f"{header}\r\n질문,g,,,docs,a.md,,,더 있는 칸\r\n,g,,,docs,a.md,,2\r\n")

    assert [(item.line, item.reason) for item in parsed.errors] == [(2, "cell_count_mismatch")]
    assert parsed.bad_line_count == 1


def test_앞에_0이_많이_붙은_쪽_번호를_읽는다() -> None:
    header = "query,group,style,tags,source,key,passage,page"
    parsed = parse(f"{header}\r\n질문,,,,docs,a.md,,{'0' * 30}7\r\n")

    assert [item.page for item in parsed.queries[0].evidence] == [7]


@pytest.mark.parametrize("zero", ["０", "٠"])
def test_ASCII가_아닌_0인_쪽은_범위_밖이다(zero: str) -> None:
    error = only_error(parsed(f"질문,,,,원천,a,,{zero}"))

    assert (error.column, error.reason) == (CsvColumn.PAGE, CsvReason.PAGE_OUT_OF_RANGE)


def test_질의_수가_상한과_같으면_질의를_모두_낸다() -> None:
    result = parse(csv_of("하나,,,,원천,a,,", "둘,,,,원천,a,,"), max_queries=2)

    assert (result.query_count, len(result.queries)) == (2, 2)


def test_상한을_넘는_파일은_질의를_내지_않고_수를_센다() -> None:
    lines = ("하나,,,,원천,a,,", "둘,g,,,원천,a,,", "셋,,,,원천,a,,", ",g,,,원천,b,,")

    result = parse(csv_of(*lines), max_queries=1)

    assert (result.error_count, result.query_count, result.queries) == (0, 3, ())


def test_상한을_넘은_뒤의_틀린_줄도_알린다() -> None:
    result = parse(csv_of("하나,,,,원천,a,,", "둘,g,,,원천,a,,", ",g,,,,b,,"), max_queries=1)

    error = only_error(result)
    assert (error.line, error.column) == (4, CsvColumn.SOURCE)


def test_꼬리표가_너무_많은_묶음의_뒤_줄에는_꼬리표가_다르다고_알리지_않는다() -> None:
    # 첫 줄의 꼬리표를 다 들지 않으므로, 차례만 다른 뒤 줄을 다르다고 알릴 수 없다.
    tags = [str(number) for number in range(25)]

    result = parsed(
        f'질문,g,,"{",".join(tags)}",원천,a,,',
        f',g,,"{",".join(reversed(tags))}",원천,b,,',
    )

    assert only_error(result).reason is CsvReason.TOO_MANY_TAGS


def _peak_of(text: str, max_queries: int) -> tuple[ParsedCsv, int]:
    tracemalloc.start()
    try:
        result = parse(text, max_queries=max_queries)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return result, peak


def test_상한을_넘는_질의는_객체로_쌓아_두지_않는다() -> None:
    # 질의마다 객체를 쌓으면 이 크기에서 10MiB를 넘고, 상한까지만 들면 그보다 한참 아래다.
    text = csv_of(*["q,,,,s,k,,"] * 20_000)

    result, peak = _peak_of(text, 10)

    assert (result.query_count, result.queries) == (20_000, ())
    assert peak < 5 * 1024 * 1024, f"최대 {peak}바이트를 썼다"


def test_한_묶음의_기대_근거는_상한을_넘긴_뒤로_쌓지_않는다() -> None:
    lines = ["q,g,,,s,k0,,", *(f",g,,,s,k{number},," for number in range(1, 50_000))]
    text = csv_of(*lines)

    result, peak = _peak_of(text, 10)

    assert only_error(result).reason is CsvReason.TOO_MANY_EVIDENCE
    assert peak < 6 * 1024 * 1024, f"최대 {peak}바이트를 썼다"


def test_상한을_넘는_꼬리표는_객체로_쌓아_두지_않는다() -> None:
    # 줄마다 꼬리표를 다 들면 이 크기에서 10MiB를 넘고, 상한 둘레까지만 들면 그보다 한참 아래다.
    lines: list[str] = []
    for number in range(100):
        tags = ",".join(f"{number}-{tag}" for tag in range(2_000))
        lines.append(f'q{number},,,"{tags}",s,k,,')
    text = csv_of(*lines)

    result, peak = _peak_of(text, 1000)

    assert result.error_count == 100
    assert peak < 8 * 1024 * 1024, f"최대 {peak}바이트를 썼다"


def test_관리_화면의_CSV_양식은_틀린_줄_없이_읽힌다() -> None:
    # 화면의 "CSV 양식 내려받기"는 서버 경로 없이 화면이 파일을 만든다(eval-screen 티켓 08).
    # 양식의 줄은 화면과 이 시험이 같은 파일을 읽어, 규칙이 바뀌면 여기서 드러난다.
    root = Path(__file__).parents[2]
    path = root / "web/apps/admin/format/evaluationCsvTemplate.json"
    lines: list[str] = json.loads(path.read_text(encoding="utf-8"))["lines"]
    content = (BOM + "".join(f"{line}\r\n" for line in lines)).encode("utf-8")

    text = decode_csv(content)
    assert text is not None
    result = parse(text)

    assert result.errors == ()
    assert lines[0] == HEADER
    assert result.row_count == len(result.queries) == 2


_MARK = chr(0x301)


@pytest.mark.parametrize(
    ("template", "limit", "column", "reason"),
    [
        ("{},,,,원천,a,,", 1000, CsvColumn.QUERY, CsvReason.TOO_LONG),
        ("질문,,,{},원천,a,,", 50, CsvColumn.TAGS, CsvReason.TOO_LONG),
        ("질문,,,,원천,a,{},", 2000, CsvColumn.PASSAGE, CsvReason.TOO_LONG),
        ("질문,,{},,원천,a,,", 50, CsvColumn.STYLE, CsvReason.STYLE_UNKNOWN),
        ("질문,g,,,원천,a,,\r\n{},g,,,원천,b,,", 1000, CsvColumn.QUERY, CsvReason.GROUP_MISMATCH),
        ("질문,g,,,원천,a,,\r\n,g,{},,원천,b,,", 50, CsvColumn.STYLE, CsvReason.GROUP_MISMATCH),
        ("질문,g,,,원천,a,,\r\n,g,,{},원천,b,,", 50, CsvColumn.TAGS, CsvReason.GROUP_MISMATCH),
    ],
    ids=["질의", "꼬리표", "글귀", "문체", "뒤 줄의 질의", "뒤 줄의 문체", "뒤 줄의 꼬리표"],
)
def test_상한의_네_배를_넘는_칸은_정리하지_않고_거절한다(
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    limit: int,
    column: CsvColumn,
    reason: CsvReason,
) -> None:
    long = _MARK * (limit * 4 + 1)
    seen: list[str] = []
    real = unicodedata.normalize

    def spy(form: Literal["NFC", "NFD", "NFKC", "NFKD"], text: str) -> str:
        seen.append(text)
        return real(form, text)

    monkeypatch.setattr(unicodedata, "normalize", spy)

    error = only_error(parsed(template.format(long)))

    assert (error.column, error.reason) == (column, reason)
    assert max(len(text) for text in seen) <= limit * 4


def test_풀어_적은_긴_문체는_조합한_글의_50자를_싣는다() -> None:
    # 문체의 상한(네 배)을 넘어 칸 전체는 정리하지 않지만, 싣는 값은 전처럼 조합한 글이다.
    style = "긴 문장 " * 40
    decomposed = unicodedata.normalize("NFD", style)

    error = only_error(parsed(f"질문,,{decomposed},,원천,a,,"))

    assert len(decomposed) > 200
    assert error.value == style[:50]
