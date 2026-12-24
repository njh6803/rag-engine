"""넓은 본문 칸에서 표를 나누면 뒤쪽 표가 열 이름을 잃는 일이 얼마나 되는지 센다.

여러 칸 표에서 한 행을 통째로 차지하는 칸에 문단이 여럿이거나 표가 들어 있으면, 그 칸은 보통
문단으로 읽고 앞뒤 행은 저마다 표로 남긴다. 그러면 열 이름이 적힌 머리 행은 앞쪽 표에만 남는다.
뒤쪽 표의 칸 나눔이 원래 표의 머리 행과 같으면 그 머리 행이 뒤쪽 표의 열 이름이기도 하다고 본다.
본문 문단에 붙은 바깥 표 가운데 행과 열이 둘 이상인 것만 센다. 문서의 글은 찍지 않는다. 줄마다 찍는
값:

- `split`: 넓은 본문 칸이 있어 나뉘는 표의 수
- `no_head`: 그 가운데 첫 행부터 넓은 본문 칸이라 머리 행이 없는 표의 수
- `later`: 머리 행이 있는 표에서 넓은 칸의 뒤에 남는 부분의 수/글자 수. 괄호 안은 그 가운데 한
  줄뿐인 것의 수
- `same_columns`: `later` 가운데 첫 행의 칸 나눔이 원래 표의 머리 행과 같고 머리 행의 칸이 둘
  이상인 것의 수/글자 수. 괄호 안은 한 줄뿐인 것의 수
- `head_only`: 앞쪽에 머리 행만 남고 `same_columns`인 부분이 뒤에 있는 표의 수

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/table-format/split_rows.py <문서> [<문서> ...]
"""

import io
import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from itertools import groupby
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument
from hwpx.oxml.table import HwpxOxmlTable, HwpxOxmlTableCell

_WORKERS: Final = 4


def _letters(cell: HwpxOxmlTableCell) -> int:
    inner = sum(_letters(c) for table in cell.tables for row in table.rows for c in row.cells)
    return sum(char.isalnum() for char in cell.text) + inner


def _is_boxed(cells: Sequence[HwpxOxmlTableCell], columns: int) -> bool:
    if len(cells) != 1 or cells[0].span[1] < columns:
        return False
    filled = sum(bool((paragraph.text or "").strip()) for paragraph in cells[0].paragraphs)
    return filled > 1 or bool(cells[0].tables)


def _cuts(cells: Sequence[HwpxOxmlTableCell], row: int) -> set[tuple[int, int]]:
    """그 행을 덮는 칸마다의 (첫 열, 마지막 열). 위에서 세로로 걸쳐 내려온 칸도 든다."""
    return {
        (cell.address[1], cell.address[1] + cell.span[1] - 1)
        for cell in cells
        if cell.address[0] <= row < cell.address[0] + cell.span[0]
    }


def _count_table(table: HwpxOxmlTable, count: Counter[str]) -> None:
    rows = [list(row.cells) for row in table.rows]
    boxed = [_is_boxed(cells, table.column_count) for cells in rows]
    if not any(boxed):
        return
    count["split"] += 1
    if boxed[0]:
        count["no_head"] += 1
        return
    every = [cell for cells in rows for cell in cells]
    head = max(cell.span[0] for cell in rows[0])
    names = _cuts(every, head - 1)
    parts = [list(part) for box, part in groupby(range(len(rows)), lambda at: boxed[at]) if not box]
    named = False
    for part in parts[1:]:
        letters = sum(_letters(cell) for at in part for cell in rows[at])
        count["later"] += 1
        count["later letters"] += letters
        count["later one_row"] += len(part) == 1
        if len(names) > 1 and _cuts(every, part[0]) == names:
            named = True
            count["same_columns"] += 1
            count["same_columns letters"] += letters
            count["same_columns one_row"] += len(part) == 1
    count["head_only"] += named and len(parts[0]) <= head


def _check(path: Path) -> Counter[str]:
    document = HwpxDocument.open(path.read_bytes())
    count: Counter[str] = Counter()
    for paragraph in document.paragraphs:
        for table in paragraph.tables:
            if table.column_count > 1 and table.row_count > 1:
                _count_table(table, count)
    document.close()
    return count


def _line(name: str, count: Counter[str]) -> str:
    parts = " ".join(
        f"{key}={count[key]}/{count[f'{key} letters']}({count[f'{key} one_row']})"
        for key in ("later", "same_columns")
    )
    return (
        f"{name}\tsplit={count['split']} no_head={count['no_head']} {parts} "
        f"head_only={count['head_only']}"
    )


def main(paths: list[Path]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    total: Counter[str] = Counter()
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        for path, count in zip(paths, pool.map(_check, paths), strict=True):
            total.update(count)
            print(_line(path.name, count), flush=True)
    print(_line(f"total({len(paths)})", total))
    return 0


if __name__ == "__main__":
    sys.exit(main([Path(name) for name in sys.argv[1:]]))
