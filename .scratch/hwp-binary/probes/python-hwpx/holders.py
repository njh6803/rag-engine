"""본문과 표 밖에 있는 글(글상자, 각주, 미주, 머리말, 꼬리말)이 문서마다 얼마나 되는지 센다.

지금의 HWPX 파서는 본문 문단과 표만 읽으므로, 여기서 센 글은 검색되지 않는다. 글자와 숫자만 세고,
글은 그것을 담은 가장 가까운 그릇의 것으로 센다(글상자 안의 표에 든 글은 표의 것이다). 문서의 글은
찍지 않는다. 그릇마다 `글자 수(전체에서의 몫, 그릇의 수)`를 찍는다. .hwp와 .hwpx를 모두 받는다.

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/python-hwpx/holders.py <문서> [<문서> ...]
"""

import io
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument

_WORKERS: Final = 3
_HOLDERS: Final = ("tbl", "drawText", "footNote", "endNote", "header", "footer")


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _check(path: Path) -> str:
    document = HwpxDocument.open(path.read_bytes())
    letters: Counter[str] = Counter()
    pieces: Counter[str] = Counter()
    for section in document.sections:
        # (요소, 그 요소를 담은 가장 가까운 그릇)을 쌓아 두고 내려간다.
        stack = [(section.element, "body")]
        while stack:
            node, holder = stack.pop()
            kind = _local(node.tag)
            if kind == "t":
                letters[holder] += sum(char.isalnum() for char in "".join(node.itertext()))
                continue
            if kind in _HOLDERS:
                pieces[kind] += 1
                holder = kind
            stack.extend((child, holder) for child in node)
    document.close()
    total = letters.total()
    counts = " ".join(
        f"{name}={letters[name]}({100 * letters[name] / max(total, 1):.1f}%, {pieces[name]})"
        for name in _HOLDERS
    )
    return f"{path.name}\tletters={total} body={letters['body']} {counts}"


def main(paths: list[Path]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path) for path in by_size}
        for path in paths:
            print(jobs[path].result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main([Path(name) for name in sys.argv[1:]]))
