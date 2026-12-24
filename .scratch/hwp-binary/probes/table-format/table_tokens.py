"""표를 조각의 글로 적는 모양들의 토큰 수와 키워드 토큰을 견준다(hwp-binary 설계 인터뷰).

    uv run --with "tokenizers==1.0.0" python -I -X utf8 \
        .scratch/hwp-binary/probes/table-format/table_tokens.py <tokenizer.json> <hwpx 폴더>

`<tokenizer.json>`은 TEI가 읽는 bge-m3의 토크나이저 파일이다(모델 저장소 `BAAI/bge-m3`, 스냅숏
`5617a9f6`, sha256 `21106b6d…10dd08`). `<hwpx 폴더>`는 표가 든 HWPX가 있는 폴더이고 잴 때는
`evals/public-docs/documents/reports`를 줬다.

표마다 글을 아래 모양들로 적는다. 칸의 글은 어느 모양에서나 공백을 하나로 줄인 같은 글이다.

- now: 지금 HWPX 파서의 글. 행마다 한 줄, 칸은 ` | `, 병합으로 없는 자리는 건너뛴다.
- filled: 병합된 칸의 글을 걸친 자리마다 되풀이한다. 그 밖은 now와 같다.
- markdown: filled를 마크다운 표로 적는다(줄 앞뒤 `|`, 첫 행 아래 구분선).
- markdown_rows: 마크다운 표인데 세로로 걸친 행마다만 되풀이하고, 가로로 걸친 자리는 첫 열에만
  적고 나머지를 빈 칸으로 둔다.
- markdown_rows_20, markdown_rows_40, markdown_rows_80: markdown_rows인데 글이 그 글자 수보다 긴
  칸은 되풀이하지 않고 첫 자리에만 적는다.
- markdown_blank: 마크다운 표인데 병합이 걸친 자리를 빈 칸으로 둔다.
- html: `<table>`로 적고 병합은 `rowspan`·`colspan`으로 적는다. 행마다 한 줄이다.

찍는 것은 문서마다의 표 수, 모양마다의 토큰 합, 기본 조각 크기를 넘는 표의 수, 키워드 토큰의
수다. 키워드는 제품 함수 `tokenize_keywords`로 뽑고, 같은 칸 글을 같은 횟수로 담은 기준 모양
(markdown은 filled, markdown_blank와 html은 now)에 없던 키워드가 얼마나 늘었는지를 태그 낱말
(`table`, `tr`, `td`, `rowspan`, `colspan`), 숫자, 그 밖으로 갈라 세고, 기준에만 있던 키워드는
missing으로 센다. 문서의 글은 찍지 않는다.
"""

import html
import io
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import tokenizers
from hwpx import HwpxDocument
from hwpx.oxml.table import HwpxOxmlTable
from tokenizers import CompiledTokenizer, Tokenizer

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.domain.knowledge_base_rules import DEFAULT_CHUNKING

# 세로로 걸친 행마다 되풀이할 글의 길이 상한(글자 수) 셋. 이보다 긴 글은 첫 자리에만 적는다.
ROW_REPEAT_LIMITS: Final = (20, 40, 80)
FORMATS: Final = (
    "now",
    "filled",
    "markdown",
    "markdown_rows",
    *(f"markdown_rows_{limit}" for limit in ROW_REPEAT_LIMITS),
    "markdown_blank",
    "html",
)
# 키워드를 뽑는 모양(아래 짝에 드는 것만. Kiwi가 느려 나머지는 토큰 수만 센다)
KEYWORD_FORMATS: Final = ("now", "filled", "markdown", "markdown_blank", "html")
TAG_WORDS: Final = frozenset({"table", "tr", "td", "rowspan", "colspan"})
# 키워드를 견주는 짝: (모양, 같은 칸 글을 같은 횟수로 담은 기준 모양)
KEYWORD_PAIRS: Final = (("markdown", "filled"), ("markdown_blank", "now"), ("html", "now"))
BUDGET: Final = DEFAULT_CHUNKING.max_tokens

# 격자의 한 자리: (칸의 글, 병합의 첫 자리인가, 병합의 첫 열인가, (행 병합 수, 열 병합 수))
type _Slot = tuple[str, bool, bool, tuple[int, int]]


@dataclass(slots=True)
class _Tally:
    tables: int = 0
    merged: int = 0
    with_row_span: int = 0
    with_col_span: int = 0
    tokens: Counter[str] = field(default_factory=lambda: Counter[str]())
    merged_tokens: Counter[str] = field(default_factory=lambda: Counter[str]())
    over_budget: Counter[str] = field(default_factory=lambda: Counter[str]())
    keywords: Counter[str] = field(default_factory=lambda: Counter[str]())
    extra: Counter[str] = field(default_factory=lambda: Counter[str]())

    def add(self, other: "_Tally") -> None:
        self.tables += other.tables
        self.merged += other.merged
        self.with_row_span += other.with_row_span
        self.with_col_span += other.with_col_span
        self.tokens.update(other.tokens)
        self.merged_tokens.update(other.merged_tokens)
        self.over_budget.update(other.over_budget)
        self.keywords.update(other.keywords)
        self.extra.update(other.extra)


def _clean(text: str) -> str:
    return " ".join(text.split())


def _join_rows(rows: list[list[str]]) -> str:
    lines = [" | ".join(row) for row in rows]
    return "\n".join(line for line in lines if line.strip(" |"))


def _markdown(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    lines = ["| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |" for row in rows]
    separator = "| " + " | ".join("---" for _ in rows[0]) + " |"
    return "\n".join([lines[0], separator, *lines[1:]])


def _html(grid: list[list[_Slot]]) -> str:
    lines = ["<table>"]
    for row in grid:
        cells: list[str] = []
        for text, is_anchor, _, (row_span, col_span) in row:
            if not is_anchor:
                continue
            attributes = ""
            if row_span > 1:
                attributes += f' rowspan="{row_span}"'
            if col_span > 1:
                attributes += f' colspan="{col_span}"'
            cells.append(f"<td{attributes}>{html.escape(text, quote=False)}</td>")
        lines.append("<tr>" + "".join(cells) + "</tr>")
    lines.append("</table>")
    return "\n".join(lines)


def _render(table: HwpxOxmlTable) -> dict[str, str] | None:
    """표를 `FORMATS`의 모양마다 적는다. 글이 하나도 없는 표는 None이다."""
    now = _join_rows([[_clean(cell.text) for cell in row.cells] for row in table.rows])
    if not now:
        return None
    grid: list[list[_Slot]] = [
        [
            (_clean(slot.cell.text), slot.is_anchor, slot.column == slot.anchor[1], slot.span)
            for slot in row
        ]
        for row in table.get_cell_map()
    ]
    # 글이 있는 행만 남긴다(지금 파서와 같다). html은 rowspan이 행 수를 세므로 모든 행을 둔다.
    kept = [row for row in grid if any(text for text, _, _, _ in row)]
    texts = {
        "now": now,
        "filled": _join_rows([[text for text, _, _, _ in row] for row in kept]),
        "markdown": _markdown([[text for text, _, _, _ in row] for row in kept]),
        "markdown_rows": _markdown(
            [[text if first_column else "" for text, _, first_column, _ in row] for row in kept]
        ),
        "markdown_blank": _markdown(
            [[text if is_anchor else "" for text, is_anchor, _, _ in row] for row in kept]
        ),
        "html": _html(grid),
    }
    for limit in ROW_REPEAT_LIMITS:
        texts[f"markdown_rows_{limit}"] = _markdown(
            [
                [
                    text if is_anchor or (first_column and len(text) <= limit) else ""
                    for text, is_anchor, first_column, _ in row
                ]
                for row in kept
            ]
        )
    return texts


def _measure(path: Path, tokenizer: CompiledTokenizer) -> _Tally:
    tally = _Tally()
    document = HwpxDocument.open(path.read_bytes())
    try:
        for paragraph in document.paragraphs:
            for table in paragraph.tables:
                texts = _render(table)
                if texts is None:
                    continue
                spans = [cell.span for row in table.rows for cell in row.cells]
                has_row_span = any(span[0] > 1 for span in spans)
                has_col_span = any(span[1] > 1 for span in spans)
                tally.tables += 1
                tally.with_row_span += has_row_span
                tally.with_col_span += has_col_span
                tally.merged += has_row_span or has_col_span
                # 제품의 토큰 세기(`count_tokens`)처럼 특수 토큰 없이 세고, 자르기와 채우기는 끈다.
                encodings = tokenizer.encode_batch(
                    [texts[name] for name in FORMATS],
                    add_special_tokens=False,
                    padding=None,
                    truncation=None,
                )
                for name, encoding in zip(FORMATS, encodings, strict=True):
                    count = len(encoding.ids)
                    tally.tokens[name] += count
                    tally.over_budget[name] += count > BUDGET
                    if has_row_span or has_col_span:
                        tally.merged_tokens[name] += count
                keywords = {
                    name: Counter(tokenize_keywords(texts[name])) for name in KEYWORD_FORMATS
                }
                for name in KEYWORD_FORMATS:
                    tally.keywords[name] += keywords[name].total()
                for name, base_name in KEYWORD_PAIRS:
                    found, base = keywords[name], keywords[base_name]
                    tally.extra[f"{name}_missing"] += (base - found).total()
                    for form, count in (found - base).items():
                        if form in TAG_WORDS:
                            tally.extra[f"{name}_tag"] += count
                            tally.extra[f"{name}_tag:{form}"] += count
                        elif form.isdigit():
                            tally.extra[f"{name}_digits"] += count
                        else:
                            tally.extra[f"{name}_other"] += count
    finally:
        document.close()
    return tally


def _ratios(counts: Counter[str]) -> str:
    base = counts["now"]
    return " ".join(
        f"{name}={counts[name]}" + (f"(x{counts[name] / base:.2f})" if base else "")
        for name in FORMATS
    )


def _report(label: str, tally: _Tally) -> None:
    print(f"== {label}")
    print(
        f"tables total={tally.tables} merged={tally.merged} "
        f"row_span={tally.with_row_span} col_span={tally.with_col_span}"
    )
    print(f"tokens_all {_ratios(tally.tokens)}")
    print(f"tokens_merged_tables {_ratios(tally.merged_tokens)}")
    print(
        f"tables_over_{BUDGET}_tokens "
        + " ".join(f"{name}={tally.over_budget[name]}" for name in FORMATS)
    )
    print("keywords " + " ".join(f"{name}={tally.keywords[name]}" for name in KEYWORD_FORMATS))
    for name, base_name in KEYWORD_PAIRS:
        print(
            f"keywords_{name}_vs_{base_name} tag={tally.extra[f'{name}_tag']} "
            f"digits={tally.extra[f'{name}_digits']} other={tally.extra[f'{name}_other']} "
            f"missing={tally.extra[f'{name}_missing']}"
        )
    tag_forms = sorted(key for key in tally.extra if ":" in key)
    if tag_forms:
        print("tag_keywords " + " ".join(f"{key}={tally.extra[key]}" for key in tag_forms))


def main(tokenizer_path: Path, folder: Path) -> int:
    # Windows에서 출력을 파일로 돌리면 줄 끝이 CRLF가 되므로 LF로 고정한다.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    tokenizer = Tokenizer.from_file(str(tokenizer_path)).compile()
    print(f"tokenizers={tokenizers.__version__} budget={BUDGET}")
    total = _Tally()
    # .hwp(HWP 5.0)도 같은 라이브러리가 같은 모델로 연다.
    for path in sorted(found for found in folder.iterdir() if found.suffix in {".hwpx", ".hwp"}):
        tally = _measure(path, tokenizer)
        _report(path.name, tally)
        total.add(tally)
    _report("합계", total)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
