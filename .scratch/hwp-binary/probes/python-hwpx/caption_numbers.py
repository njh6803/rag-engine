"""표와 그림의 제목(캡션)에 든 자동 번호를 라이브러리가 글로 내는지, 파일에 번호가 적혀 있는지 센다.

한글에서 표 제목을 달면 '표 3'의 3을 한글이 매기게 할 수 있다. 그 번호는 글이 아니라 자동 번호라는
개체로 들고, 개체에는 저장할 때의 번호가 함께 적힌다. 제목과 문단의 번호(같은 폴더의
`auto_numbers.py`)는 모양만 있고 번호가 적혀 있지 않은 것과 다르다. 문서의 글은 찍지 않는다. 줄마다
찍는 값:

- `captions`: 캡션의 수
- `numbered`: 그 가운데 자동 번호가 든 것의 수
- `stored`: `numbered` 가운데 자동 번호에 번호가 적혀 있는 것의 수
- `read`: `stored` 가운데 라이브러리의 `caption.text`에 그 번호가 든 것의 수. 자동 번호가 아닌 글에
  같은 숫자가 있으면 세지 않는다

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/python-hwpx/caption_numbers.py <문서> [<문서> ...]
"""

import io
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument
from hwpx.oxml.objects import Caption

_WORKERS: Final = 4
_KEYS: Final = ("captions", "numbered", "stored", "read")


def _check(path: Path) -> Counter[str]:
    document = HwpxDocument.open(path.read_bytes())
    count: Counter[str] = Counter()
    for section in document.sections:
        for node in section.element.iterfind(".//{*}caption"):
            count["captions"] += 1
            marks = node.findall(".//{*}autoNum")
            if not marks:
                continue
            count["numbered"] += 1
            number = marks[0].get("num")
            if number is None:
                continue
            count["stored"] += 1
            typed = "".join("".join(text.itertext()) for text in node.iterfind(".//{*}t"))
            count["read"] += number not in typed and number in Caption(node, section).text
    document.close()
    return count


def _line(name: str, count: Counter[str]) -> str:
    return f"{name}\t" + " ".join(f"{key}={count[key]}" for key in _KEYS)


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
