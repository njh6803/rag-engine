"""rhwp의 쪽 배치가 가리키는 문단이 python-hwpx가 같은 번호로 읽은 그 문단인지 센다.

글과 표는 python-hwpx로, 쪽은 rhwp로 구해 맞붙일 수 있는지를 보려는 것이다. 두 프로그램이 같은
(구역, 문단 번호)로 같은 문단을 가리켜야 한다. 문서의 글은 찍지 않는다. 줄마다 찍는 값:

- `pages`: rhwp가 센 쪽 수, `paragraphs`: python-hwpx가 읽은 본문 문단의 수
- `text_same`, `text_other`: 쪽 배치의 항목에는 문단의 앞 글자(40자까지)가 함께 온다. 글자와 숫자만
  남긴 그 앞 30자가 python-hwpx의 같은 번호 문단에 있으면 `text_same`, 없으면 `text_other`다. 글자가
  넷보다 적은 항목은 세지 않는다.
- `table_here`, `table_missing`: 쪽 배치가 표라고 한 항목의 번호에 python-hwpx도 표를 두었는지
- `no_such_paragraph`: python-hwpx에 없는 번호를 가리킨 항목의 수
- `text_without_page`: 글이 있는데 쪽 배치에 나오지 않아 쪽을 붙일 수 없는 문단의 수

쪽 배치는 `measure.mjs`의 `rhwp-pages`가 낸 JSON이다. HWPX도 파일 이름을 주면 같은 방법으로 잰다.
저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다. 받은 한컴 문서는 네트워크를 끊은
컨테이너에서만 연다. 명령은 `hwp3_text.py`의 것에서 스크립트와 인자만 바꾼다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/address_check.py <문서 폴더> <JSON 폴더> \\
        [<파일 이름> ...]
"""

import io
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument

_WORKERS: Final = 3
_TABLES: Final = ("table", "partialTable")
_NAMES: Final = (
    "text_same",
    "text_other",
    "table_here",
    "table_missing",
    "no_such_paragraph",
    "text_without_page",
)


def _letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def _check(path: Path, outputs: Path) -> str:
    layout = json.loads((outputs / f"{path.name}.rhwp-pages.json").read_text(encoding="utf-8"))
    texts: dict[tuple[int, int], str] = {}
    tables: dict[tuple[int, int], int] = {}
    document = HwpxDocument.open(path.read_bytes())
    for at_section, section in enumerate(document.sections):
        for at_paragraph, paragraph in enumerate(section.paragraphs):
            texts[(at_section, at_paragraph)] = _letters(paragraph.text or "")
            tables[(at_section, at_paragraph)] = len(paragraph.tables)
    document.close()
    seen: Counter[str] = Counter()
    placed: set[tuple[int, int]] = set()
    for page in layout["pages"]:
        for item in (item for column in page["columns"] for item in column["items"]):
            key = (page["section"], item["paraIndex"])
            placed.add(key)
            preview = _letters(item.get("textPreview") or "")
            if key not in texts:
                seen["no_such_paragraph"] += 1
            elif item["kind"] in _TABLES:
                seen["table_here" if tables[key] else "table_missing"] += 1
            elif len(preview) >= 4:
                seen["text_same" if preview[:30] in texts[key] else "text_other"] += 1
    seen["text_without_page"] = sum(1 for key in texts if texts[key] and key not in placed)
    counts = " ".join(f"{name}={seen[name]}" for name in _NAMES)
    return f"{path.name}\tpages={layout['pageCount']} paragraphs={len(texts)} {counts}"


def main(documents: Path, outputs: Path, names: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    paths = [documents / name for name in names] or sorted(documents.glob("*.hwp"))
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path, outputs) for path in by_size}
        for path in paths:
            print(jobs[path].result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
