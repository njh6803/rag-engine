"""표가 어떤 생김새인지, 자료가 아니라 글을 담은 표와 행이 얼마나 되는지, 캡션이 얼마나 되는지 센다.

본문 문단에 붙은 바깥 표만 표 하나로 세고, 칸 안의 표의 글은 그 바깥 칸의 글로 센다. 글은 지금의
파서처럼 공백을 하나로 줄인다. 표를 넷으로 가른다. 종류마다 `표 수/글자 수(문서 전체 글자에서의
몫)`를 찍는다.

- `single`: 칸이 하나뿐인 표. 글을 상자에 담으려고 쓴 것이다.
- `column`: 열이 하나이고 행이 둘 이상인 표
- `one_row`: 행이 하나이고 칸이 둘 이상인 표. `number_first`는 그 가운데 글이 든 첫 칸이 장이나 절의
  번호뿐인 표의 수다("Ⅰ"과 "추진 배경"처럼 제목을 꾸민 것). `side_by_side`는 글이 든 문단이 둘
  이상인 칸이 둘 이상인 표의 수/글자 수다. 현행과 개정안을 나란히 놓은 것처럼 칸끼리 견주는 표다.
- `grid`: 그 밖. `boxed_rows`는 한 행을 통째로 차지하는 칸(모든 열을 합친 칸)에 글이 든 문단이 둘
  이상이거나 표가 든 행의 수/글자 수(이 종류의 글자에서의 몫)다.

`long`은 한 행의 글이 기본 조각 크기(512토큰)를 넘는 행의 수다. 지금의 청킹은 그런 행을 문장과
관계없이 토큰 수로 고르게 자르고 머리 행을 붙이지 않는다. `long_boxed`는 `grid`의 그런 행 가운데
위의 `boxed_rows`에 드는 수다. `captions`는 표와 그림에 붙은 캡션의 수/글자 수이고, 괄호 안은 그것을
가진 개체의 종류마다의 수다. `paragraph.text`와 `cell.text`에는 캡션이 없다. 마지막 줄은 모든 문서의
합이다. 문서의 글은 찍지 않는다.

`<tokenizer.json>`은 같은 폴더의 `table_tokens.py`가 쓰는 것과 같다. 저장소 루트에서 친다. 환경 변수
`HWPX_NO_UPDATE_CHECK=1`을 준다. 배포용 HWP는 `rhwp convert`로 푼 것을 준다.

    uv run --with "tokenizers==1.0.0" --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/table-format/table_shapes.py <tokenizer.json> <파일> [<파일> ...]
"""

import io
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument
from hwpx.oxml.table import HwpxOxmlTable, HwpxOxmlTableCell, HwpxOxmlTableRow
from tokenizers import Tokenizer

_WORKERS: Final = 4
_BUDGET: Final = 512
_KINDS: Final = ("single", "column", "one_row", "grid")
_NUMBER: Final = re.compile(r"(제\s*\d+\s*[장절편]|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]|[IVX]{1,4}|\d{1,2}|[가-하])[.)]?")


def _letters(text: str) -> int:
    return sum(char.isalnum() for char in text)


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _cell_text(cell: HwpxOxmlTableCell) -> str:
    """칸의 글. 칸 안의 표의 글을 그 칸의 글 뒤에 잇는다."""
    inner = [_cell_text(c) for table in cell.tables for row in table.rows for c in row.cells]
    return " ".join(" ".join([cell.text, *inner]).split())


def _kind(table: HwpxOxmlTable) -> str:
    if sum(len(row.cells) for row in table.rows) == 1:
        return "single"
    if table.column_count == 1:
        return "column"
    return "one_row" if len(table.rows) == 1 else "grid"


def _starts_with_number(texts: list[str]) -> bool:
    filled = [text for text in texts if text]
    return len(filled) > 1 and _NUMBER.fullmatch(filled[0]) is not None


def _paragraphs(cell: HwpxOxmlTableCell) -> int:
    return sum(bool((paragraph.text or "").strip()) for paragraph in cell.paragraphs)


def _is_boxed(row: HwpxOxmlTableRow, columns: int) -> bool:
    if len(row.cells) != 1 or row.cells[0].span[1] < columns:
        return False
    return _paragraphs(row.cells[0]) > 1 or bool(row.cells[0].tables)


def _count_table(table: HwpxOxmlTable, tokenizer: Tokenizer, count: Counter[str]) -> None:
    kind = _kind(table)
    rows = [[_cell_text(cell) for cell in row.cells] for row in table.rows]
    counted = tokenizer.encode_batch([" | ".join(row) for row in rows], add_special_tokens=False)
    long = [len(encoding.ids) > _BUDGET for encoding in counted]
    count[kind] += 1
    count[f"{kind} letters"] += sum(_letters(text) for row in rows for text in row)
    count[f"{kind} long"] += sum(long)
    if kind == "one_row":
        count["number_first"] += _starts_with_number(rows[0])
        if sum(_paragraphs(cell) > 1 for cell in table.rows[0].cells) > 1:
            count["side_by_side"] += 1
            count["side_by_side letters"] += sum(_letters(text) for text in rows[0])
    if kind == "grid":
        boxed = [_is_boxed(row, table.column_count) for row in table.rows]
        count["boxed_rows"] += sum(boxed)
        count["boxed letters"] += sum(
            _letters(row[0]) for row, box in zip(rows, boxed, strict=True) if box
        )
        count["long_boxed"] += sum(
            is_long and box for is_long, box in zip(long, boxed, strict=True)
        )


def _count_captions(document: HwpxDocument, count: Counter[str]) -> None:
    for section in document.sections:
        for node in section.element.iter():
            if _local(node.tag) == "caption":
                count["captions"] += 1
                count[f"caption of {_local(node.getparent().tag)}"] += 1
                count["caption letters"] += sum(
                    _letters("".join(t.itertext())) for t in node.iter() if _local(t.tag) == "t"
                )


def _check(path: Path, tokenizer_path: str) -> Counter[str]:
    tokenizer = Tokenizer.from_file(tokenizer_path).compile()
    document = HwpxDocument.open(path.read_bytes())
    count: Counter[str] = Counter()
    for paragraph in document.paragraphs:
        count["letters"] += _letters(paragraph.text or "")
        for table in paragraph.tables:
            _count_table(table, tokenizer, count)
    count["letters"] += sum(count[f"{kind} letters"] for kind in _KINDS)
    _count_captions(document, count)
    document.close()
    return count


def _line(name: str, count: Counter[str]) -> str:
    letters, grid = max(count["letters"], 1), max(count["grid letters"], 1)
    kinds = {
        kind: f"{kind}={count[kind]}/{count[f'{kind} letters']}"
        f"({count[f'{kind} letters'] / letters:.1%}) long={count[f'{kind} long']}"
        for kind in _KINDS
    }
    owners = {
        key.removeprefix("caption of "): value
        for key, value in count.most_common()
        if key.startswith("caption of ")
    }
    return (
        f"{name}\tletters={count['letters']} {kinds['single']} {kinds['column']} "
        f"{kinds['one_row']} number_first={count['number_first']} "
        f"side_by_side={count['side_by_side']}/{count['side_by_side letters']} {kinds['grid']} "
        f"boxed_rows={count['boxed_rows']}/{count['boxed letters']}"
        f"({count['boxed letters'] / grid:.1%}) long_boxed={count['long_boxed']} "
        f"captions={count['captions']}/{count['caption letters']} {owners}"
    )


def main(tokenizer_path: str, paths: list[Path]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(
        f"python-hwpx {version('python-hwpx')} tokenizers {version('tokenizers')} budget={_BUDGET}",
        flush=True,
    )
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    total: Counter[str] = Counter()
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path, tokenizer_path) for path in by_size}
        for path in paths:
            count = jobs[path].result()
            total.update(count)
            print(_line(path.name, count), flush=True)
    print(_line(f"total({len(paths)})", total))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], [Path(name) for name in sys.argv[2:]]))
