"""rhwp의 쪽을 python-hwpx의 문단에 붙일 때, 번호만 믿는 것과 글을 대조해 맞추는 것을 견준다.

`address_check.py`에서 법령 HWPX 16건 가운데 2건의 문단 번호가 중간부터 밀렸다. 밀리기 시작하는
자리마다 안이 빈 문단 태그가 있다. python-hwpx는 그 태그를 문단으로 세므로 rhwp는 세지 않는다고
읽었다(해석이다). 이 스크립트는 쪽 배치의 항목마다 함께 오는 문단의 앞 글자로 자리를 확인하고,
다르면 앞뒤로 가까운 문단부터 찾아 그 뒤의 번호를 함께 민다. 문서의 글은 찍지 않는다. 줄마다
찍는 값:

- `moved`: 번호를 민 횟수, `lost`: 글을 대조해도 자리를 찾지 못한 항목의 수
- `text_without_page`: 글이 있는데 쪽이 붙지 않은 문단의 수(번호만 믿을 때 / 대조해 맞출 때)
- `pdf`: 짝 PDF의 쪽 수. 짝이 없으면 여기까지만 찍는다.
- `by_number`, `by_text`: 문단의 첫 16자가 PDF의 한 쪽에만 나오는 문단을 골라 PDF의 쪽과 견준 것.
  앞은 번호만 믿은 것이고 뒤는 글을 대조해 맞춘 것이다. `맞은 수/견준 수`와 (rhwp의 쪽 - PDF의 쪽)
  마다의 수를 찍는다.

글은 글자와 숫자만 남겨 견준다. 저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.
받은 한컴 문서는 네트워크를 끊은 컨테이너에서만 연다. 명령은 `hwp3_text.py`의 것에서 스크립트와
인자만 바꾼다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/align_pages.py <문서 폴더> <JSON 폴더> \\
        <파일 이름> [<파일 이름> ...]
"""

import io
import json
import sys
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any, Final

import pdfplumber
from hwpx import HwpxDocument

_WORKERS: Final = 4
_KEY_LENGTH: Final = 16
_WINDOW: Final = 40
_TABLES: Final = ("table", "partialTable")

type _Key = tuple[int, int]


def _letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def _near(texts: Sequence[str], at: int, preview: str) -> int | None:
    """`at`에서 가까운 차례로 앞 글자가 맞는 문단을 찾는다. 뒤를 앞보다 먼저 본다."""
    steps = (0, *(step for near in range(1, _WINDOW) for step in (near, -near)))
    for step in steps:
        if 0 <= at + step < len(texts) and texts[at + step].startswith(preview):
            return at + step
    return None


def _match(pages: dict[_Key, int], texts: dict[_Key, str], pdf: Sequence[str]) -> str:
    differences: Counter[int] = Counter()
    for key, text in texts.items():
        head = text[:_KEY_LENGTH]
        if len(head) < _KEY_LENGTH or key not in pages:
            continue
        on = [number for number, page in enumerate(pdf, start=1) if head in page]
        if len(on) == 1:
            differences[pages[key] - on[0]] += 1
    return f"{differences[0]}/{differences.total()} diff={dict(sorted(differences.items()))}"


@dataclass(frozen=True, slots=True)
class Attached:
    """문단마다의 쪽(1부터). 열쇠는 (구역 번호, 구역 안의 문단 번호)다."""

    by_number: dict[_Key, int]
    by_text: dict[_Key, int]
    moved: int
    lost: int


def attach(layout: dict[str, Any], paragraphs: Sequence[Sequence[str]]) -> Attached:
    """`rhwp dump-pages`의 쪽을 구역마다의 문단 글에 붙인다. `pair_run.py`도 쓴다."""
    sections = [[_letters(text) for text in section] for section in paragraphs]
    by_number: dict[_Key, int] = {}
    by_text: dict[_Key, int] = {}
    shifts: Counter[int] = Counter()
    moved = lost = 0
    for page in layout["pages"]:
        section, number = page["section"], page["pageIndex"] + 1
        for item in (item for column in page["columns"] for item in column["items"]):
            by_number.setdefault((section, item["paraIndex"]), number)
            at = item["paraIndex"] + shifts[section]
            preview = _letters(item.get("textPreview") or "")[:30]
            # 표에는 앞 글자가 없고, 짧은 글은 엉뚱한 문단에도 맞으므로 밀린 만큼만 옮긴다.
            if item["kind"] not in _TABLES and len(preview) >= 4:
                found = _near(sections[section], at, preview)
                if found is None:
                    lost += 1
                    continue
                moved += found != at
                shifts[section] += found - at
                at = found
            by_text.setdefault((section, at), number)
    return Attached(by_number, by_text, moved, lost)


def _check(path: Path, outputs: Path) -> str:
    layout = json.loads((outputs / f"{path.name}.rhwp-pages.json").read_text(encoding="utf-8"))
    document = HwpxDocument.open(path.read_bytes())
    paragraphs = [[p.text or "" for p in section.paragraphs] for section in document.sections]
    document.close()
    attached = attach(layout, paragraphs)
    by_number, by_text = attached.by_number, attached.by_text
    texts = {
        (s, p): _letters(text)
        for s, section in enumerate(paragraphs)
        for p, text in enumerate(section)
    }
    without = [sum(1 for key in texts if texts[key] and key not in x) for x in (by_number, by_text)]
    line = (
        f"{path.name}\tpages={layout['pageCount']} paragraphs={len(texts)} moved={attached.moved} "
        f"lost={attached.lost} text_without_page={without[0]}/{without[1]}"
    )
    pair = path.with_suffix(".pdf")
    if not pair.exists():
        return line
    with pdfplumber.open(io.BytesIO(pair.read_bytes())) as opened:
        pdf = [_letters(page.extract_text() or "") for page in opened.pages]
    return (
        f"{line} pdf={len(pdf)}\n  by_number {_match(by_number, texts, pdf)}"
        f"\n  by_text {_match(by_text, texts, pdf)}"
    )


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
