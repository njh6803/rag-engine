"""python-hwpx가 빠뜨린 글이 있는지를, kordoc과 rhwp가 낸 글이 python-hwpx의 글에 있는지로 센다.

`compare.py`의 `text`는 python-hwpx의 글을 기준으로 다른 도구가 빠뜨린 것을 센다. 이 스크립트는
거꾸로다. python-hwpx의 글은 문서 모델의 모든 글 요소(본문, 표, 칸 안의 표, 글상자, 각주, 머리말)를
이어 붙인 것이다. 제품의 파서가 읽는 범위가 아니라 라이브러리가 읽어 낸 범위를 본다. 다른 도구의
글을 열여섯 글자씩 끊어 그 안에 그대로 있는지 센다. 글은 글자와 숫자만 남겨 견주고 찍지 않는다.

- `pieces`: 견준 조각의 수, `found`: 있는 몫(%)
- `missing_in`: 없는 조각이 든 덩어리의 종류와 수. `(first)`는 첫 조각만 없는 것이다. 도구가 앞에
  번호나 기호를 붙여 글이 밀린 것일 수 있다.

kordoc이 넣은 태그와 그림 자리 표시와 수식 표시는 지우고 견준다. rhwp는 표의 칸만 본다(본문은
`address_check.py`가 문단마다 견준다). 저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을
준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/missing_text.py <표본 폴더> <JSON 폴더> \\
        [<이름> ...]
"""

import io
import json
import re
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument

_SIZE: Final = 16
_WORKERS: Final = 3
_MARKS: Final = re.compile(r"</?[a-z]+[^>]*>|!\[[^\]]*\]\([^)]*\)|\$[^$\n]+\$")

type _Piece = tuple[str, str]


def _only_letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def _windows(path: Path) -> set[str]:
    document = HwpxDocument.open(path.read_bytes())
    parts: list[str] = []
    for section in document.sections:
        for element in section.element.iter():
            if isinstance(element.tag, str) and element.tag.rsplit("}", 1)[-1] == "t":
                parts.append("".join(element.itertext()))
    document.close()
    whole = _only_letters("".join(parts))
    return {whole[at : at + _SIZE] for at in range(len(whole) - _SIZE + 1)}


def _kordoc(outputs: Path, name: str) -> Iterator[_Piece]:
    output = json.loads((outputs / f"{name}.kordoc.json").read_text(encoding="utf-8"))
    for block in output["blocks"]:
        if table := block.get("table"):
            yield from (("cell", cell["text"]) for row in table["cells"] for cell in row)
        else:
            yield block.get("type", "other"), block.get("text", "")


def _rhwp(tables: Sequence[dict[str, object]]) -> Iterator[_Piece]:
    for table in tables:
        for cell in table["cells"]:
            yield "cell", cell["text"]
            nested = cell.get("nested") or []
            yield from _rhwp(nested if isinstance(nested, list) else [nested])


def _count(pieces: Iterator[_Piece], windows: set[str]) -> str:
    total = missing = 0
    kinds: Counter[str] = Counter()
    for kind, text in pieces:
        letters = _only_letters(_MARKS.sub("", text))
        keys = [letters[at : at + _SIZE] for at in range(0, len(letters) - _SIZE + 1, _SIZE)]
        gone = [key for key in keys if key not in windows]
        total += len(keys)
        missing += len(gone)
        if gone:
            kinds[f"{kind}(first)" if gone == keys[:1] else kind] += 1
    share = 100 * (total - missing) / total if total else 100.0
    return f"pieces={total} found={share:.2f}% missing_in={dict(kinds)}"


def _check(path: Path, outputs: Path) -> str:
    windows = _windows(path)
    tables = json.loads((outputs / f"{path.name}.rhwp-tables.json").read_text(encoding="utf-8"))
    return "\n".join(
        (
            f"{path.name}\tkordoc\t{_count(_kordoc(outputs, path.name), windows)}",
            f"{path.name}\trhwp tables\t{_count(_rhwp(tables['tables']), windows)}",
        )
    )


def main(samples: Path, outputs: Path, names: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    paths = [path for path in sorted(samples.glob("*.hwp")) if not names or path.stem in names]
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path, outputs) for path in by_size}
        for path in paths:
            print(jobs[path].result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
