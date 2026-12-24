"""여러 쪽에 걸친 표의 행에서, 칸 안의 문단마다 쪽을 구할 수 있는지 잰다.

`rhwp dump-pages`는 표를 행까지만 가른다. 문서 전체가 한 행에 든 문서에서는 모든 글의 쪽이 그 행이
시작한 쪽이 된다. 여기서는 `rhwp export-text`가 쪽마다 따로 내는 글에서, 그 행이 놓인 쪽들 안에서만
문단의 앞 글자를 찾아 쪽을 정한다. 앞 문단의 쪽보다 앞으로 돌아가지 않고, 찾지 못하면 앞 문단의 쪽을
잇는다. 문서의 글은 찍지 않는다. 줄마다 찍는 값:

- `rows_over_pages`: 여러 쪽에 걸친 행의 수(바깥 표만), `paragraphs`: 그 행의 칸에 든 글이 있는
  문단의 수(칸 안의 표의 문단도 센다), `letters`: 그 문단들의 글자 수와 문서 전체 글자에서의 몫
- `found`: 쪽을 글로 찾은 문단의 수, `later`: 그 가운데 행이 시작한 쪽보다 뒤에 있는 문단의 수
- `pdf`: 첫 16자가 짝 PDF의 한 쪽에만 나오는 문단에서, 행이 시작한 쪽을 그대로 쓸 때(`row_start`)와
  문단마다 찾을 때(`by_text`)가 PDF의 쪽과 같은 수/견준 수와, (정한 쪽 - PDF의 쪽)마다의 수.
  짝이 없으면 찍지 않는다.

글은 글자와 숫자만 남겨 견준다. 저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/cell_pages.py <문서 폴더> <JSON 폴더> \\
        <파일 이름> [<파일 이름> ...]
"""

import io
import json
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any, Final

import pdfplumber
from hwpx import HwpxDocument
from hwpx.oxml.table import HwpxOxmlTable

_WORKERS: Final = 4
_KEY_LENGTH: Final = 16

type _Table = tuple[int, int, int]


def _letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


@dataclass(frozen=True, slots=True)
class _Placed:
    """여러 쪽에 걸친 행의 칸에 든 문단 하나와 그 행이 놓인 쪽의 처음과 끝."""

    letters: str
    row_start: int
    by_text: int
    found: bool


def _row_pages(layout: dict[str, Any]) -> dict[_Table, dict[int, tuple[int, int]]]:
    """여러 쪽에 나뉜 표(구역, 문단, 개체 번호)마다 행이 놓인 쪽의 처음과 끝."""
    rows: dict[_Table, dict[int, tuple[int, int]]] = {}
    for page in layout["pages"]:
        number = page["pageIndex"] + 1
        for item in (item for column in page["columns"] for item in column["items"]):
            if item["kind"] != "partialTable":
                continue
            placed = rows.setdefault((page["section"], item["paraIndex"], item["controlIndex"]), {})
            for row in range(item["startRow"], item["endRow"]):
                placed[row] = (placed.get(row, (number, number))[0], number)
    return rows


def _cell_texts(cell: Any) -> Iterator[str]:
    """칸의 문단 글. 칸 안의 표의 글은 그 표가 붙은 문단 뒤에 잇는다."""
    for paragraph in cell.paragraphs:
        if text := _letters(paragraph.text or ""):
            yield text
        for table in paragraph.tables:
            for row in table.rows:
                for inner in row.cells:
                    yield from _cell_texts(inner)


def _place(
    table: HwpxOxmlTable, rows: dict[int, tuple[int, int]], pages: Sequence[str]
) -> Iterator[_Placed]:
    for row in table.rows:
        for cell in row.cells:
            top = cell.address[0]
            first, last = rows.get(top, (0, 0))
            if last <= first:
                continue
            at = first
            for text in _cell_texts(cell):
                head = text[:_KEY_LENGTH]
                on = next((p for p in range(at, last + 1) if head in pages[p - 1]), None)
                at = on or at
                yield _Placed(text, first, at, on is not None)


def _match(placed: Sequence[_Placed], pdf: Sequence[str]) -> str:
    counts = {"row_start": Counter[int](), "by_text": Counter[int]()}
    for unit in placed:
        head = unit.letters[:_KEY_LENGTH]
        on = [number for number, page in enumerate(pdf, start=1) if head in page]
        if len(head) == _KEY_LENGTH and len(on) == 1:
            counts["row_start"][unit.row_start - on[0]] += 1
            counts["by_text"][unit.by_text - on[0]] += 1
    return " ".join(
        f"{name}={found[0]}/{found.total()} {dict(sorted(found.items()))}"
        for name, found in counts.items()
    )


def _check(path: Path, outputs: Path) -> str:
    layout = json.loads((outputs / f"{path.name}.rhwp-pages.json").read_text(encoding="utf-8"))
    output = json.loads((outputs / f"{path.name}.rhwp-text.json").read_text(encoding="utf-8"))
    pages = [_letters(page["text"]) for page in output["pages"]]
    rows = _row_pages(layout)
    over = sum(last > first for placed in rows.values() for first, last in placed.values())
    document = HwpxDocument.open(path.read_bytes())
    units: list[_Placed] = []
    total = 0
    for s, section in enumerate(document.sections):
        for p, paragraph in enumerate(section.paragraphs):
            total += len(_letters(paragraph.text or ""))
            split = [rows[key] for key in sorted(rows) if key[:2] == (s, p)]
            for table in paragraph.tables:
                total += sum(len(t) for r in table.rows for c in r.cells for t in _cell_texts(c))
            # 한 문단에 표가 여럿이면 어느 것이 나뉘었는지 가를 수 없어 하나일 때만 본다.
            if len(split) == 1 and len(paragraph.tables) == 1:
                units += _place(paragraph.tables[0], split[0], pages)
    document.close()
    letters = sum(len(unit.letters) for unit in units)
    line = (
        f"{path.name}\tpages={layout['pageCount']} rows_over_pages={over} paragraphs={len(units)} "
        f"letters={letters}({letters / max(total, 1):.1%}) found={sum(u.found for u in units)} "
        f"later={sum(u.by_text > u.row_start for u in units)}"
    )
    pair = path.with_suffix(".pdf")
    if not pair.exists():
        return line
    with pdfplumber.open(io.BytesIO(pair.read_bytes())) as opened:
        pdf = [_letters(page.extract_text() or "") for page in opened.pages]
    return f"{line}\n  pdf={len(pdf)} {_match(units, pdf)}"


def main(documents: Path, outputs: Path, names: Sequence[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}, pdfplumber {version('pdfplumber')}", flush=True)
    paths = [documents / name for name in names]
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path, outputs) for path in by_size}
        for path in paths:
            print(jobs[path].result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
