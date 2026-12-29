"""머리 행을 "첫 행과, 첫 행의 칸이 세로로 걸친 행까지"로 볼 때 파일의 표시와 맞는지 센다.

표를 여러 조각으로 나눌 때 되풀이할 머리 행을 정해야 한다. 한글 파일에는 칸마다 제목 칸이라는 표시를
둘 수 있지만 표시한 문서가 드물다. 그래서 모양으로 어림한 것이 표시가 있는 표에서 맞는지, 어림한
행의 수가 얼마나 되는지를 본다. 본문 문단에 붙은 바깥 표 가운데 행과 열이 둘 이상인 것만 센다.
문서의 글은 찍지 않는다. 줄마다 찍는 값:

- `grid`: 센 표의 수
- `marked`: 제목 칸 표시(`header="1"`)가 하나라도 있는 표의 수
- `same`: 그 가운데 표시된 행이 어림한 행과 똑같은 표의 수
- `rows`: 어림한 머리 행의 수마다 표의 수

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/table-format/header_rows.py <문서> [<문서> ...]
"""

import io
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument

_WORKERS: Final = 4


def _check(path: Path) -> tuple[Counter[str], Counter[int]]:
    document = HwpxDocument.open(path.read_bytes())
    count: Counter[str] = Counter()
    guesses: Counter[int] = Counter()
    for paragraph in document.paragraphs:
        for table in paragraph.tables:
            if table.column_count < 2 or table.row_count < 2:
                continue
            marked: set[int] = set()
            guess = 1
            for row in table.rows:
                for cell in row.cells:
                    top, down = cell.address[0], cell.span[0]
                    if cell.element.get("header") == "1":
                        marked.update(range(top, top + down))
                    if top == 0:
                        guess = max(guess, down)
            count["grid"] += 1
            count["marked"] += bool(marked)
            count["same"] += marked == set(range(guess))
            guesses[guess] += 1
    document.close()
    return count, guesses


def _line(name: str, count: Counter[str], guesses: Counter[int]) -> str:
    counts = " ".join(f"{key}={count[key]}" for key in ("grid", "marked", "same"))
    return f"{name}\t{counts} rows={dict(sorted(guesses.items()))}"


def main(paths: list[Path]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    whole: Counter[str] = Counter()
    every: Counter[int] = Counter()
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        for path, (count, guesses) in zip(paths, pool.map(_check, paths), strict=True):
            whole.update(count)
            every.update(guesses)
            print(_line(path.name, count, guesses), flush=True)
    print(_line(f"total({len(paths)})", whole, every))
    return 0


if __name__ == "__main__":
    sys.exit(main([Path(name) for name in sys.argv[1:]]))
