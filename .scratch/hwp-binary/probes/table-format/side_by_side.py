"""긴 글을 나란히 놓은 한 줄짜리 표를 어떻게 가르고, 조각보다 길면 어떻게 나눌지를 잰다.

현행과 개정안처럼 긴 글을 나란히 놓은 한 줄짜리 표는 표로 둔다. 두 가지를 잰다. 첫째는 그런 표를
가르는 기준이다. 문단의 수로 가르면 PDF의 표(칸에 문단이 없다)에는 쓸 수 없어, 글의 길이로 가른
것과 견준다. 둘째는 조각보다 긴 행을 나누는 방법이다. 칸의 차례대로 채우면 한 조각에 한쪽 칸의 글만
담길 수 있어, 두 칸을 같은 수로 나누어 함께 담는 것과 견준다. 문서의 글은 찍지 않는다.

파일마다 한 줄과 끝에 합계 한 줄을 찍는다.

- `one_row`: 행이 하나이고 칸이 둘 이상인 바깥 표의 수
- `by_paragraphs`: 글이 든 문단이 둘 이상인 칸이 둘 이상인 표
- `by_length`: 글이 40자보다 긴 칸이 둘 이상인 표. 40자는 세로로 합쳐진 칸의 짧은 글과 긴 글을
  가르는 경계와 같다.
- `both`: 두 기준에 모두 드는 표
- `cut<글자 수>`: `by_length`인 표를 그 글자 수로 나눈 결과. 조각의 상한은 토큰으로 재지만
  네트워크를 끊은 이미지에 토큰을 세는 라이브러리가 없어 글자 수로 어림한다. 순서대로 나누어야 하는
  표의 수, `in_order`(칸의 차례대로 채울 때)와 `together`(칸마다 같은 수로 나눌 때)다. 두 값은 각각
  `두 칸 이상의 글을 담은 조각/모든 조각`과 `같은 머리말이 같은 조각에 든 것/견준 머리말`이다.
  머리말은 "제59조", "①", "1."처럼 문단 첫머리의 번호이고, 두 칸에 한 번씩 나오는 것만 견준다.

어느 방법에서도 조각은 그 글자 수를 넘지 않는다. 문단의 끝에서 나누고, 문단 하나가 길면 문장의
끝에서, 문장 하나가 길면 글자 수로 끊는다. `together`는 한 조각에 여러 칸이 함께 들므로, 그 글자
수를 칸의 수로 나눈 길이보다 긴 문단부터 끊는다.

저장소 루트에서 친다. 받은 HWP 3.0 문서(바꾼 파일)는 네트워크를 끊은 컨테이너에서만 연다.
명령은 `../other-parsers/hwp3_text.py`의 것에서 스크립트와 인자만 바꾼다.

    HWPX_NO_UPDATE_CHECK=1 uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/table-format/side_by_side.py <문서> [<문서> ...]
"""

import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument

LONG: Final = 40
BUDGETS: Final = (400, 800)
_WORKERS: Final = 4
_NUMBER: Final = re.compile(r"\s*(제\s?\d+\s?[조條](?:의\s?\d+)?|[①-⑳]|\d{1,2}\.|[가-하]\.)")
_SENTENCE_END: Final = re.compile(r"(?<=[.?!。])\s+")

Cell = list[str]
# 문단이나 그 토막. 둘째 값은 문단의 첫 토막인지다(머리말은 문단 첫머리에서만 찾는다).
Unit = tuple[str, bool]
Piece = list[tuple[int, Unit]]


def _units(cell: Cell, limit: int) -> list[Unit]:
    units: list[Unit] = []
    for paragraph in cell:
        parts: list[str] = []
        for sentence in _SENTENCE_END.split(paragraph) if len(paragraph) > limit else [paragraph]:
            if parts and len(parts[-1]) + 1 + len(sentence) <= limit:
                parts[-1] = f"{parts[-1]} {sentence}"
            else:
                parts.extend(sentence[at : at + limit] for at in range(0, len(sentence), limit))
        units.extend((part, at == 0) for at, part in enumerate(parts))
    return units


def _size(piece: Piece) -> int:
    return sum(len(text) for _, (text, _) in piece)


def _in_order(cells: list[Cell], budget: int) -> list[Piece]:
    pieces: list[Piece] = [[]]
    for at, cell in enumerate(cells):
        for unit in _units(cell, budget):
            if pieces[-1] and _size(pieces[-1]) + len(unit[0]) > budget:
                pieces.append([])
            pieces[-1].append((at, unit))
    return pieces


def _together(cells: list[Cell], budget: int) -> list[Piece]:
    """칸마다 같은 수로 나눈다. 토막은 그 가운데 글자가 놓인 몫의 조각에 넣는다.

    조각의 수를 늘리면 언젠가 한 조각에 칸마다 토막 하나씩만 든다. 토막은 상한을 칸의 수로 나눈
    길이를 넘지 않으므로 그때는 반드시 상한 안에 든다.
    """
    units = [_units(cell, budget // len(cells)) for cell in cells]
    parts = -(-sum(len(text) for cell in units for text, _ in cell) // budget)
    while True:
        pieces: list[Piece] = [[] for _ in range(parts)]
        for at, cell in enumerate(units):
            whole = sum(len(text) for text, _ in cell)
            before = 0
            for unit in cell:
                middle = before + len(unit[0]) / 2
                pieces[min(int(parts * middle / whole), parts - 1)].append((at, unit))
                before += len(unit[0])
        if max(map(_size, pieces)) <= budget:
            return [piece for piece in pieces if piece]
        parts += 1


def _judge(pieces: list[Piece]) -> tuple[int, int, int, int]:
    shared = sum(len({at for at, _ in piece}) > 1 for piece in pieces)
    places: dict[str, list[tuple[int, int]]] = {}
    for number, piece in enumerate(pieces):
        for at, (text, starts) in piece:
            if starts and (found := _NUMBER.match(text)):
                places.setdefault(re.sub(r"\s", "", found[1]), []).append((at, number))
    pairs = [
        found for found in places.values() if len(found) == 2 and len({at for at, _ in found}) == 2
    ]
    return shared, len(pieces), sum(first[1] == second[1] for first, second in pairs), len(pairs)


def _check(path: str) -> Counter[str]:
    document = HwpxDocument.open(Path(path).read_bytes())
    count: Counter[str] = Counter()
    for paragraph in document.paragraphs:
        for table in paragraph.tables:
            if len(table.rows) != 1 or len(table.rows[0].cells) < 2:
                continue
            cells = [
                [text for each in cell.paragraphs if (text := (each.text or "").strip())]
                for cell in table.rows[0].cells
            ]
            by_paragraphs = sum(len(cell) > 1 for cell in cells) > 1
            by_length = sum(len(" ".join(cell)) > LONG for cell in cells) > 1
            count["one_row"] += 1
            count["by_paragraphs"] += by_paragraphs
            count["by_length"] += by_length
            count["both"] += by_paragraphs and by_length
            if not by_length:
                continue
            filled = [cell for cell in cells if cell]
            for budget in BUDGETS:
                if sum(len(text) for cell in filled for text in cell) <= budget:
                    continue
                count[f"cut{budget}"] += 1
                for name, split in (("in_order", _in_order), ("together", _together)):
                    pieces = split(filled, budget)
                    if max(map(_size, pieces)) > budget:
                        raise ValueError(f"{name}: {budget}자를 넘는 조각이 있다")
                    for key, value in zip(
                        ("shared", "pieces", "same", "pairs"), _judge(pieces), strict=True
                    ):
                        count[f"{budget} {name} {key}"] += value
    document.close()
    return count


def _line(name: str, count: Counter[str]) -> str:
    counts = " ".join(
        f"{key}={count[key]}" for key in ("one_row", "by_paragraphs", "by_length", "both")
    )
    cuts = [
        f"cut{budget}={count[f'cut{budget}']}"
        + "".join(
            f" {split}={count[f'{budget} {split} shared']}/{count[f'{budget} {split} pieces']},"
            f"{count[f'{budget} {split} same']}/{count[f'{budget} {split} pairs']}"
            for split in ("in_order", "together")
        )
        for budget in BUDGETS
        if count[f"cut{budget}"]
    ]
    return "\t".join((name, counts, *cuts))


def main(paths: list[str]) -> int:
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    whole: Counter[str] = Counter()
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        for path, count in zip(paths, pool.map(_check, paths), strict=True):
            whole.update(count)
            print(_line(Path(path).name, count), flush=True)
    print(_line(f"total({len(paths)})", whole))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
