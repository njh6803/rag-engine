"""덧말과 글자 겹침의 글이 `paragraph.text`에 들어 있는지 센다.

덧말(`dutmal`)은 본말 위나 아래에 작은 글을 붙이는 기능이고, 글자 겹침(`compose`)은 원 안의 두 자리
숫자처럼 글자를 포개는 기능이다. 둘 다 한글의 화면에는 글로 보이지만 파일에는 문단의 글(`hp:t`)이
아니라 따로 둔 요소에 저장된다. 본문, 표의 칸, 칸 안의 표, 글상자, 각주의 문단을 한 번씩만 본다.
문서의 글은 찍지 않는다. 줄마다 찍는 값:

- `dutmal`: 덧말의 수, 본말의 글자 수, 본말이 그 문단의 `paragraph.text`에 있는 것의 수
- `compose`: 글자 겹침의 수, 겹친 글자 수, 그 글자가 `paragraph.text`에 있는 것의 수

둘 다 없는 문서는 이름만 끝에 모아 찍는다. 저장소 루트에서 친다. 환경 변수
`HWPX_NO_UPDATE_CHECK=1`을 준다. `--with`를 빼면 제품이 지금 쓰는 6.11.0으로 돌고, 이때는 .hwpx만
받는다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/python-hwpx/inline_marks.py <파일> [<파일> ...]
"""

import io
import sys
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Any, Final

from hwpx import HwpxDocument

_WORKERS: Final = 4


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def _marks(paragraph: Any) -> Iterator[tuple[str, str]]:
    """그 문단에 바로 든 덧말과 글자 겹침. 안쪽 문단(칸, 글상자, 각주)의 것은 내지 않는다."""
    stack = list(paragraph)
    while stack:
        node = stack.pop()
        kind = _local(node.tag)
        if kind == "p":
            continue
        if kind == "dutmal":
            yield kind, "".join("".join(n.itertext()) for n in node if _local(n.tag) == "mainText")
        elif kind == "compose":
            yield kind, node.get("composeText") or ""
        else:
            stack.extend(node)


def _own_text(paragraph: Any) -> str:
    """`paragraph.text`와 같은 범위의 글. 그 문단의 런에 바로 든 `t`만 잇는다."""
    runs = (run for run in paragraph if _local(run.tag) == "run")
    return "".join("".join(t.itertext()) for run in runs for t in run if _local(t.tag) == "t")


def _check(path: Path) -> tuple[str, str]:
    document = HwpxDocument.open(path.read_bytes())
    counts = {"dutmal": [0, 0, 0], "compose": [0, 0, 0]}
    for section in document.sections:
        for paragraph in section.element.iter():
            if _local(paragraph.tag) != "p":
                continue
            text = _letters(_own_text(paragraph))
            for kind, inside in _marks(paragraph):
                letters = _letters(inside)
                counts[kind][0] += 1
                counts[kind][1] += len(letters)
                counts[kind][2] += bool(letters) and letters in text
    document.close()
    if not any(count for count, _, _ in counts.values()):
        return path.name, ""
    return path.name, " ".join(
        f"{kind}={count} letters={letters} in_text={found}"
        for kind, (count, letters, found) in counts.items()
    )


def main(paths: list[Path]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    without: list[str] = []
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path) for path in by_size}
        for path in paths:
            name, facts = jobs[path].result()
            if facts:
                print(f"{name}\t{facts}", flush=True)
            else:
                without.append(name)
    print(f"none in {len(without)}: {', '.join(without)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main([Path(name) for name in sys.argv[1:]]))
