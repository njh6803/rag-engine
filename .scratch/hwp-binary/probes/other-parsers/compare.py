"""kordoc과 rhwp가 낸 JSON을 python-hwpx가 같은 파일에서 읽은 글과 표, 짝 PDF의 쪽, 그리고 서로에게
견준다(hwp-binary 설계 인터뷰, 2026-12-23).

표본 폴더와 `measure.mjs`가 JSON을 둔 폴더를 인자로 받는다. 파일마다 아래를 찍는다. 문서의 글은
찍지 않는다. 글은 모두 글자와 숫자만 남겨 견준다(띄어쓰기와 줄바꿈과 부호의 차이는 보지 않는다).
이름 앞의 `kordoc`과 `rhwp`가 어느 도구의 결과인지를 가리킨다.

- `pages`: 도구가 센 쪽 수와, 여러 쪽에 걸친 표의 행의 수(`rows_over_pages`), 그 가운데 가장 많이
  걸친 쪽 수(`widest`). kordoc은 쪽을 센 방식(`mode`. `layout`은 파일에 저장된 줄 정보로 센 것)도
  찍는다. rhwp는 늘 스스로 조판해 센다.
- `grids`: 본문에 바로 놓인 표의 수(`mine`은 python-hwpx, `theirs`는 그 도구), 병합된 칸의 수, 칸의
  자리와 병합 범위와 글이 모두 같은 표의 수(`identical`), 자리와 병합 범위는 같고 글이 다른 칸이
  있는 표의 수(`text_differs`)와 그 칸의 수, 짝을 찾지 못한 python-hwpx 쪽 표의 수(`unmatched`)와
  도구 쪽 표의 수(`left_in_theirs`).
- `text`: python-hwpx의 글을 열여섯 글자씩 끊어, 그 열여섯 글자가 도구가 낸 글 어딘가에 그대로
  나오는 몫(%). 괄호 안은 견준 조각의 수다. 낮으면 도구가 글을 빠뜨린 것이다.
- `cross`: 본문 문단의 첫 16자가 양쪽에 한 번씩만 나오는 문단에서 두 도구의 쪽을 견준 것. `diff`는
  (rhwp 쪽 - kordoc 쪽)마다의 수이고, `changes`는 그 차이가 바뀐 자리의 kordoc 쪽과 새 차이다.
- `contents`: 목차 줄(점줄이나 탭 뒤에 쪽 번호가 적힌 문단)의 제목과 글자가 같은 문단이 하나뿐인
  것을 골라, 도구가 센 쪽에서 목차에 적힌 쪽 번호를 뺀 값(`shift`)을 목차에 적힌 쪽의 차례로 묶어
  찍는다. 표지처럼 번호를 매기지 않은 쪽 때문에 값이 0이 아니어도 되지만, 한 문서에서는 같아야
  한다. 묶음은 `(shift, 줄의 수, 목차에 적힌 첫 쪽, 마지막 쪽)`이다. 목차가 없으면 찍지 않는다.
- `pdf`: 짝 PDF의 쪽 수. pdfplumber가 글자를 풀지 못해 `(cid:12)` 꼴로 내는 PDF는 pdfium으로 읽는다.
- `match_blocks`: 본문 문단의 첫 16자가 PDF의 한 쪽에만 나오는 문단을 골라, 도구의 쪽과 PDF의 쪽을
  견준다. `start`는 같은 수, `diff`는 (도구의 쪽 - PDF 쪽)마다의 수다. `two_up`은 PDF 한 쪽에 문서
  두 쪽이 모아 찍혔다고 볼 때 맞는 수다.
- `match_cells`: 표의 칸도 같은 방법으로 견준다. `start`는 그 칸이 든 행의 첫 쪽이 PDF의 쪽과 같은
  수, `inside`는 PDF의 쪽이 행의 쪽 범위 안에 드는 수다.

rhwp의 본문 문단은 쪽 배치(`rhwp-pages`)의 구역·문단 번호로 python-hwpx의 문단을 찾아 그 글을 쓴다.

내려받은 파일은 믿을 수 없는 데이터다. 파일은 읽기만 하고, 파일 폴더에서 인터프리터를 부르지
않는다. python-hwpx 7.4.0은 6.11.0과 같은 글을 내고(`python-hwpx/read_hwp5_*_out.txt`의
`text_hash`) 큰 문서를 더 빨리 읽어 여기서는 7.4.0으로 돈다. 저장소 루트에서 친다. 환경 변수
`HWPX_NO_UPDATE_CHECK=1`을 준다(7.4.0은 가져올 때 PyPI에 새 버전이 있는지 묻는다).

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/compare.py <표본 폴더> <JSON 폴더> [<이름> ...]

HWP 3.0 문서는 python-hwpx가 열지 못한다. 표본 폴더로 `rhwp convert`가 HWP 5.0으로 바꾼 파일과 짝
PDF를 둔 폴더를 주고, JSON 폴더로는 바꾸기 전의 파일을 읽은 것을 준다(`compare_hwp3_out.txt`).
"""

import io
import re
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Final

import pdfplumber
import pypdfium2
from hwpx import HwpxDocument
from pydantic import BaseModel, Field

_KEY_LENGTH: Final = 16
_WORKERS: Final = 3
# kordoc은 위·아래첨자와 밑줄을 글 안에 태그로 남긴다. 태그의 이름이 글자로 세이지 않게 지운다.
_TAGS: Final = re.compile(r"</?(?:sup|sub|u)>")

_CONTENTS: Final = re.compile(
    r"(?P<title>.*?\S)\s*(?:\t|[·‧∙․…]|\.\.)[\s.·‧∙․…]*(?P<page>\d{1,3})\s*", re.DOTALL
)

type _Place = tuple[int, int, int, int]
type _Grid = dict[_Place, str]


class _KordocRow(BaseModel):
    start: int
    end: int


class _KordocCell(BaseModel):
    text: str = ""
    col_span: int = Field(default=1, alias="colSpan")
    row_span: int = Field(default=1, alias="rowSpan")


class _KordocTable(BaseModel):
    cells: list[list[_KordocCell]]
    row_pages: list[_KordocRow] = Field(default=[], alias="rowPages")


class _KordocBlock(BaseModel):
    text: str = ""
    page: int = Field(default=0, alias="pageNumber")
    table: _KordocTable | None = None


class _KordocMetadata(BaseModel):
    page_mode: str = Field(default="none", alias="pageMode")
    page_count: int = Field(default=0, alias="pageCount")


class _KordocOutput(BaseModel):
    blocks: list[_KordocBlock]
    metadata: _KordocMetadata


class _RhwpCell(BaseModel):
    row: int
    col: int
    row_span: int = Field(alias="rowSpan")
    col_span: int = Field(alias="colSpan")
    text: str = ""


class _RhwpTable(BaseModel):
    section: int
    paragraph: int
    control: int = -1
    cells: list[_RhwpCell]


class _RhwpTables(BaseModel):
    tables: list[_RhwpTable]


class _RhwpItem(BaseModel):
    kind: str
    paragraph: int = Field(default=-1, alias="paraIndex")
    control: int = Field(default=-1, alias="controlIndex")
    # `partialTable`에만 있다. 끝 행은 넣지 않는다.
    start_row: int = Field(default=0, alias="startRow")
    end_row: int | None = Field(default=None, alias="endRow")


class _RhwpColumn(BaseModel):
    items: list[_RhwpItem]


class _RhwpPage(BaseModel):
    index: int = Field(alias="pageIndex")
    section: int
    columns: list[_RhwpColumn]


class _RhwpPages(BaseModel):
    page_count: int = Field(alias="pageCount")
    pages: list[_RhwpPage]


class _RhwpPageText(BaseModel):
    text: str


class _RhwpText(BaseModel):
    pages: list[_RhwpPageText]


@dataclass(frozen=True, slots=True)
class _Unit:
    """견줄 글 하나와 그 글이 놓였다는 쪽의 범위."""

    letters: str
    first: int
    last: int


@dataclass(frozen=True, slots=True)
class _Mine:
    """python-hwpx가 읽은 것. 문단은 (구역, 문단 번호)로 찾는다."""

    paragraphs: dict[tuple[int, int], str]
    grids: list[_Grid]
    # 목차에 적힌 제목의 글자와 쪽 번호
    contents: list[tuple[str, int]]


@dataclass(frozen=True, slots=True)
class _Reading:
    pages: str
    body: list[_Unit]
    cells: list[_Unit]
    grids: list[_Grid]
    whole: str


def _letters(text: str) -> str:
    return "".join(char for char in _TAGS.sub("", text) if char.isalnum())


def _read_mine(data: bytes) -> _Mine:
    document = HwpxDocument.open(data)
    try:
        paragraphs: dict[tuple[int, int], str] = {}
        grids: list[_Grid] = []
        contents: list[tuple[str, int]] = []
        for at_section, section in enumerate(document.sections):
            for at_paragraph, paragraph in enumerate(section.paragraphs):
                text = paragraph.text or ""
                paragraphs[(at_section, at_paragraph)] = _letters(text)
                if entry := _CONTENTS.fullmatch(text):
                    contents.append((_letters(entry["title"]), int(entry["page"])))
                for table in paragraph.tables:
                    cells = [cell for row in table.rows for cell in row.cells]
                    grids.append(
                        {(*cell.address, *cell.span): _letters(cell.text) for cell in cells}
                    )
        return _Mine(paragraphs, grids, contents)
    finally:
        document.close()


def _row_facts(rows: Sequence[tuple[int, int]]) -> str:
    widths = [last - first + 1 for first, last in rows]
    return (
        f"rows={len(rows)} rows_over_pages={sum(width > 1 for width in widths)} "
        f"widest={max(widths, default=0)}"
    )


def _kordoc_grid(table: _KordocTable) -> _Grid:
    """칸의 자리와 병합 범위마다의 글자. 병합된 칸에 덮인 자리는 뺀다."""
    covered: set[tuple[int, int]] = set()
    grid: _Grid = {}
    for row, line in enumerate(table.cells):
        for column, cell in enumerate(line):
            if (row, column) in covered:
                continue
            grid[(row, column, cell.row_span, cell.col_span)] = _letters(cell.text)
            covered.update(
                (row + down, column + right)
                for down in range(cell.row_span)
                for right in range(cell.col_span)
            )
    return grid


def _read_kordoc(outputs: Path, name: str) -> _Reading:
    output = _KordocOutput.model_validate_json((outputs / f"{name}.kordoc.json").read_bytes())
    body = [
        _Unit(_letters(block.text), block.page, block.page)
        for block in output.blocks
        if block.table is None
    ]
    tables = [block.table for block in output.blocks if block.table is not None]
    grids = [_kordoc_grid(table) for table in tables]
    cells = [
        _Unit(text, table.row_pages[row].start, table.row_pages[row].end)
        for table, grid in zip(tables, grids, strict=True)
        for (row, _, _, _), text in grid.items()
        if row < len(table.row_pages)
    ]
    rows = [(pages.start, pages.end) for table in tables for pages in table.row_pages]
    whole = "".join(unit.letters for unit in (*body, *cells))
    pages = f"mode={output.metadata.page_mode} pages={output.metadata.page_count} "
    return _Reading(pages + _row_facts(rows), body, cells, grids, whole)


def _read_rhwp(outputs: Path, name: str, mine: _Mine) -> _Reading:
    layout = _RhwpPages.model_validate_json((outputs / f"{name}.rhwp-pages.json").read_bytes())
    tables = _RhwpTables.model_validate_json((outputs / f"{name}.rhwp-tables.json").read_bytes())
    text = _RhwpText.model_validate_json((outputs / f"{name}.rhwp-text.json").read_bytes())
    starts: dict[tuple[int, int], int] = {}
    # 표(구역, 문단, 개체 번호)마다 행이 놓인 쪽의 처음과 끝
    rows: dict[tuple[int, int, int], dict[int, tuple[int, int]]] = {}
    sizes = {
        (table.section, table.paragraph, table.control): max(
            (cell.row + cell.row_span for cell in table.cells), default=0
        )
        for table in tables.tables
    }
    for page in layout.pages:
        number = page.index + 1
        for item in (item for column in page.columns for item in column.items):
            starts.setdefault((page.section, item.paragraph), number)
            if item.kind not in {"table", "partialTable"}:
                continue
            key = (page.section, item.paragraph, item.control)
            end = sizes.get(key, 0) if item.end_row is None else item.end_row
            placed = rows.setdefault(key, {})
            for row in range(item.start_row, end):
                placed[row] = (placed.get(row, (number, number))[0], number)
    grids: list[_Grid] = []
    cells: list[_Unit] = []
    for table in tables.tables:
        grid = {
            (cell.row, cell.col, cell.row_span, cell.col_span): _letters(cell.text)
            for cell in table.cells
        }
        grids.append(grid)
        placed = rows.get((table.section, table.paragraph, table.control), {})
        cells += [_Unit(text, *placed[row]) for (row, *_), text in grid.items() if row in placed]
    body = [
        _Unit(letters, starts[key], starts[key])
        for key, letters in mine.paragraphs.items()
        if key in starts
    ]
    spans = [span for placed in rows.values() for span in placed.values()]
    whole = "".join(_letters(page.text) for page in text.pages) + "".join(
        letters for grid in grids for letters in grid.values()
    )
    return _Reading(f"pages={layout.page_count} {_row_facts(spans)}", body, cells, grids, whole)


def _merged(grids: Sequence[_Grid]) -> int:
    return sum(1 for grid in grids for _, _, down, right in grid if down > 1 or right > 1)


def _grid_facts(mine: Sequence[_Grid], theirs: Sequence[_Grid]) -> str:
    left = list(theirs)
    rest: list[_Grid] = []
    identical = 0
    for grid in mine:
        if grid in left:
            left.remove(grid)
            identical += 1
        else:
            rest.append(grid)
    differs = cells = unmatched = 0
    for grid in rest:
        # 자리와 병합 범위가 같은 표 가운데 글이 다른 칸이 가장 적은 것을 짝으로 본다.
        same_places = [other for other in left if other.keys() == grid.keys()]
        if not same_places:
            unmatched += 1
            continue
        partner = min(same_places, key=lambda other: sum(grid[at] != other[at] for at in grid))
        left.remove(partner)
        differs += 1
        cells += sum(grid[at] != partner[at] for at in grid)
    return (
        f"mine={len(mine)} theirs={len(theirs)} merged_mine={_merged(mine)} "
        f"merged_theirs={_merged(theirs)} identical={identical} text_differs={differs} "
        f"cells_with_other_text={cells} unmatched={unmatched} left_in_theirs={len(left)}"
    )


def _keys(pieces: Sequence[str]) -> Iterator[str]:
    for piece in pieces:
        for start in range(0, len(piece) - _KEY_LENGTH + 1, _KEY_LENGTH):
            yield piece[start : start + _KEY_LENGTH]


def _share(mine: _Mine, whole: str) -> str:
    pieces = [*mine.paragraphs.values(), *(text for grid in mine.grids for text in grid.values())]
    windows = {whole[at : at + _KEY_LENGTH] for at in range(len(whole) - _KEY_LENGTH + 1)}
    found = Counter(key in windows for key in _keys(pieces))
    return f"{100 * found[True] / found.total():.1f}%({found.total()})" if found else "none"


def _cross(kordoc: _Reading, rhwp: _Reading) -> str:
    def once(units: Sequence[_Unit]) -> dict[str, int]:
        keys = [unit.letters[:_KEY_LENGTH] for unit in units]
        counts = Counter(keys)
        return {
            key: unit.first
            for key, unit in zip(keys, units, strict=True)
            if len(key) == _KEY_LENGTH and counts[key] == 1
        }

    theirs = once(rhwp.body)
    differences: Counter[int] = Counter()
    changes: list[tuple[int, int]] = []
    for key, page in once(kordoc.body).items():
        if key not in theirs:
            continue
        difference = theirs[key] - page
        differences[difference] += 1
        if difference != (changes[-1][1] if changes else 0):
            changes.append((page, difference))
    return (
        f"checked={differences.total()} same={differences[0]} "
        f"diff={dict(sorted(differences.items()))} changes={changes[:12]}"
    )


def _contents(entries: Sequence[tuple[str, int]], body: Sequence[_Unit]) -> str:
    pages: dict[str, list[int]] = {}
    for unit in body:
        pages.setdefault(unit.letters, []).append(unit.first)
    runs: list[tuple[int, int, int, int]] = []
    checked = 0
    for number, title in sorted((number, title) for title, number in entries if title):
        found = pages.get(title, [])
        if len(found) != 1:
            continue
        checked += 1
        shift = found[0] - number
        if runs and runs[-1][0] == shift:
            _, count, first, _ = runs[-1]
            runs[-1] = (shift, count + 1, first, number)
        else:
            runs.append((shift, 1, number, number))
    return f"entries={len(entries)} checked={checked} runs={runs}"


def _match(units: Sequence[_Unit], pdf_pages: Sequence[str]) -> str:
    differences: Counter[int] = Counter()
    inside = two_up = 0
    for unit in units:
        key = unit.letters[:_KEY_LENGTH]
        if len(key) < _KEY_LENGTH:
            continue
        on = [number for number, text in enumerate(pdf_pages, start=1) if key in text]
        if len(on) != 1:
            continue
        differences[unit.first - on[0]] += 1
        inside += unit.first <= on[0] <= unit.last
        two_up += (unit.first + 1) // 2 == on[0]
    return (
        f"checked={differences.total()} start={differences[0]} inside={inside} "
        f"two_up={two_up} diff={dict(sorted(differences.items()))}"
    )


def _pdf_pages(data: bytes) -> list[str]:
    with pdfplumber.open(io.BytesIO(data)) as opened:
        pages = [page.extract_text() or "" for page in opened.pages]
    if any("(cid:" in page for page in pages):
        document = pypdfium2.PdfDocument(data)
        pages = [document[at].get_textpage().get_text_bounded() for at in range(len(document))]
    return [_letters(page) for page in pages]


def _check(path: Path, outputs: Path) -> list[str]:
    mine = _read_mine(path.read_bytes())
    readings = {
        "kordoc": _read_kordoc(outputs, path.name),
        "rhwp": _read_rhwp(outputs, path.name, mine),
    }
    lines = [path.name]
    for tool, reading in readings.items():
        lines += [
            f"  {tool} pages: {reading.pages}",
            f"  {tool} grids: {_grid_facts(mine.grids, reading.grids)}",
            f"  {tool} text: {_share(mine, reading.whole)}",
        ]
    lines.append(f"  cross: {_cross(readings['kordoc'], readings['rhwp'])}")
    if mine.contents:
        lines += [
            f"  {tool} contents: {_contents(mine.contents, reading.body)}"
            for tool, reading in readings.items()
        ]
    pdf = path.with_suffix(".pdf")
    if pdf.exists():
        pdf_pages = _pdf_pages(pdf.read_bytes())
        lines.append(f"  pdf: pages={len(pdf_pages)}")
        for tool, reading in readings.items():
            lines += [
                f"  {tool} match_blocks: {_match(reading.body, pdf_pages)}",
                f"  {tool} match_cells: {_match(reading.cells, pdf_pages)}",
            ]
    return lines


def main(samples: Path, outputs: Path, names: Sequence[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}, pdfplumber {version('pdfplumber')}", flush=True)
    paths = [path for path in sorted(samples.glob("*.hwp")) if not names or path.stem in names]
    # 큰 문서부터 나눠 맡겨 끝나는 시간을 고르게 한다. 찍는 순서는 이름순이다.
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path, outputs) for path in by_size}
        for path in paths:
            print("\n".join(jobs[path].result()), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
