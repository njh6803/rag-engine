"""PDF의 표에 "한 열짜리와 한 줄짜리 표는 문단으로 읽는다"를 쓰면 무엇이 바뀌는지 센다.

PDF 파서는 표를 쪽마다 따로 뽑는다. 그래서 여러 쪽에 걸친 표의 한 줄만 다음 쪽으로 넘어가면 그 줄이
한 줄짜리 표로 보인다. 꾸미려고 만든 한 줄짜리 표와, 앞쪽 표에서 넘어온 한 줄을 가를 수 있는지를
센다. 제품의 PDF 파서가 낸 블록을 그대로 쓴다. 문서의 글은 찍지 않는다.

파일마다 한 줄과 끝에 합계 한 줄을 찍는다.

- `tables`: 표 블록의 수
- `one_cell`, `one_column`, `one_row`: 한 칸짜리, 한 칸짜리가 아닌 한 열짜리, 한 칸짜리가 아닌 한
  줄짜리
- `side_by_side`: 한 줄짜리 가운데 40자보다 긴 칸이 둘 이상인 것. 표로 둔다
- `continued`: 그 밖의 한 줄짜리와 한 열짜리 가운데 이웃한 쪽의 표에서 이어진 것으로 보이는 것. 그
  쪽의 첫 표이면서 바로 앞쪽의 마지막 표와 열 수가 같거나, 그 쪽의 마지막 표이면서 바로 뒤쪽의 첫
  표와 열 수가 같고, 두 표 사이에 든 다른 글이 60자(머리말, 꼬리말, 쪽 번호쯤)를 넘지 않는 것이다.
  순서대로 한 줄짜리와 한 열짜리다. 한 칸짜리는 한 열짜리에 넣어 센다

저장소 루트에서 친다. 문서를 넷씩 나란히 읽고 1분쯤 걸린다.

    uv run python -X utf8 .scratch/hwp-binary/probes/table-format/pdf_tables.py <PDF> [<PDF> ...]
"""

import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from rag_engine.adapters.parsers.pdf_parser import PdfParser
from rag_engine.domain.entities import Block, BlockKind
from rag_engine.domain.media_types import PDF_MIME
from rag_engine.domain.parsing import ParserLimits

LONG: Final = 40
BETWEEN: Final = 60
KEYS: Final = (
    "tables",
    "one_cell",
    "one_column",
    "one_row",
    "side_by_side",
    "continued_row",
    "continued_column",
)


def _grid(block: Block) -> list[list[str]]:
    return [line.split(" | ") for line in block.text.split("\n")]


def _between(blocks: Sequence[Block]) -> int:
    return sum(len(block.text) for block in blocks)


def _continues(blocks: Sequence[Block], at: int, columns: int, step: int) -> bool:
    """이 표와 그 방향의 이웃한 쪽에 있는 가장 가까운 표가 한 표로 보이는가."""
    other = at + step
    while 0 <= other < len(blocks) and blocks[other].kind is not BlockKind.TABLE:
        other += step
    if not 0 <= other < len(blocks):
        return False
    here, there = blocks[at].page or 0, blocks[other].page or 0
    if there - here != step or max(map(len, _grid(blocks[other]))) != columns:
        return False
    first, last = sorted((at, other))
    return _between(blocks[first + 1 : last]) <= BETWEEN


def count(path: Path) -> Counter[str]:
    blocks = PdfParser().parse(path.read_bytes(), PDF_MIME, ParserLimits(max_pages=1000))
    counts: Counter[str] = Counter()
    for at, block in enumerate(blocks):
        if block.kind is not BlockKind.TABLE:
            continue
        rows = _grid(block)
        columns = max(map(len, rows))
        counts["tables"] += 1
        if columns > 1 and len(rows) > 1:
            continue
        if len(rows) == 1 and sum(len(cell) > LONG for cell in rows[0]) > 1:
            counts["one_row"] += 1
            counts["side_by_side"] += 1
            continue
        kind = "one_row" if columns > 1 else "one_column" if len(rows) > 1 else "one_cell"
        counts[kind] += 1
        if any(_continues(blocks, at, columns, step) for step in (-1, 1)):
            counts["continued_row" if columns > 1 else "continued_column"] += 1
    return counts


def _line(name: str, counts: Counter[str]) -> str:
    return f"{name} " + " ".join(f"{key}={counts[key]}" for key in KEYS)


def main() -> None:
    sys.stdout.reconfigure(newline="\n")
    print(f"pdfplumber {version('pdfplumber')}")
    paths = [Path(name) for name in sys.argv[1:]]
    total: Counter[str] = Counter()
    with ProcessPoolExecutor(4) as pool:
        for path, counts in zip(paths, pool.map(count, paths), strict=True):
            print(_line(path.name, counts), flush=True)
            total += counts
    print(_line(f"total({len(paths)})", total))


if __name__ == "__main__":
    main()
