"""한글이 자동으로 매기는 번호와 글머리표가 붙은 문단이 문서마다 얼마나 되는지 센다.

자동 번호는 글자로 저장되지 않는다. 파일에는 문단 모양에 "개요 몇 수준"이나 "번호 몇 수준"이라는
표시만 있고 번호 글자는 한글이 화면에 그릴 때 셈한다. 그래서 python-hwpx의 `paragraph.text`에는
번호가 없다. 본문 문단 가운데 글이 있는 것만 세고 표 안의 문단은 세지 않는다. 문서의 글은 찍지
않는다.
줄마다 찍는 값:

- `paragraphs`: 글이 있는 본문 문단의 수
- `outline`, `number`, `bullet`: 그 가운데 개요 번호, 문단 번호, 글머리표가 붙은 문단의 수
- `formats`: 개요 번호와 문단 번호가 쓰는 번호 모양의 종류마다의 문단 수(`DIGIT`은 1,
  `HANGUL_SYLLABLE`은 가)

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다. 배포용 HWP는 `rhwp convert`로 푼
것을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/python-hwpx/auto_numbers.py <파일> [<파일> ...]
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


def _check(path: Path) -> str:
    document = HwpxDocument.open(path.read_bytes())
    kinds: Counter[str] = Counter()
    formats: Counter[str] = Counter()
    known: dict[object, tuple[str, str | None]] = {}
    for section in document.sections:
        outline = section.element.find(".//{*}secPr")
        outline_id = None if outline is None else outline.get("outlineShapeIDRef")
        for paragraph in section.paragraphs:
            if not (paragraph.text or "").strip():
                continue
            ref = (outline_id, paragraph.para_pr_id_ref)
            if ref not in known:
                properties = document.styles.paragraph_property(ref[1])
                heading = None if properties is None else properties.heading
                kind = "NONE" if heading is None else str(heading.type)
                shape = None
                if heading is not None and kind in ("OUTLINE", "NUMBER"):
                    numbering_id = outline_id if kind == "OUTLINE" else heading.id_ref
                    numbering = document.styles.numbering(numbering_id)
                    level = None if numbering is None else numbering.level((heading.level or 0) + 1)
                    shape = "unknown" if level is None else level.number_format
                known[ref] = (kind, shape)
            kind, shape = known[ref]
            kinds[kind] += 1
            if shape is not None:
                formats[shape] += 1
    document.close()
    return (
        f"{path.name}\tparagraphs={kinds.total()} outline={kinds['OUTLINE']} "
        f"number={kinds['NUMBER']} bullet={kinds['BULLET']} formats={dict(formats.most_common())}"
    )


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
