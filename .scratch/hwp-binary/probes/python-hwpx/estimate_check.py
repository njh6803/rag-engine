"""python-hwpx의 쪽 추정이 틀릴 때 스스로 알리는지 본다.

`read_hwp5.py`의 `pages` 줄은 추정한 쪽 수만 찍는다. 이 프로브는 같은 추정(`estimate_pages`)이 함께
내는 "추정하지 못한다"(`unsupported`)와 경고(`warnings`, 7.x에만 있다)의 수를 찍고, 같은 이름의
PDF가 곁에 있으면 그 쪽 수와 가로로 놓인 쪽의 수를 찍는다. PDF의 쪽이 가로이고 한글 문서의 종이가
세로이면 그 PDF는 두 쪽을 한 장에 모아 찍은 것일 수 있어, 쪽 수를 그대로 견주면 안 된다.

- `pages`: 추정한 쪽 수. `paper`는 첫 구역의 종이 설정(`pagePr`)에 적힌 너비x높이와 방향 속성이다.
- `unsupported`, `warnings`: 추정이 낸 사유와 경고의 수. 글은 찍지 않는다.
- `pair_pdf`: 짝 PDF의 쪽 수. `landscape`는 그 가운데 가로로 놓인 쪽의 수다.

문서의 글은 찍지 않는다. 읽을 파일은 인자로 하나씩 받는다(추정이 몇 분씩 걸리는 큰 문서를 빼려는
것).

실행(7.x로 잴 때. 7.x는 가져올 때 PyPI에 새 버전을 묻는 요청을 보내므로 환경 변수로 끈다):

    HWPX_NO_UPDATE_CHECK=1 uv run --with "python-hwpx==7.4.0" python -I -X utf8 \
        .scratch/hwp-binary/probes/python-hwpx/estimate_check.py <파일> [<파일> ...]
"""

import io
import sys
import warnings
from importlib.metadata import version
from pathlib import Path

import pdfplumber
from hwpx import HwpxDocument
from hwpx.layout.pages import estimate_pages


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _paper(document: HwpxDocument) -> str:
    for node in document.sections[0].element.iter():
        if _local(node.tag) == "pagePr":
            return f"{node.get('width')}x{node.get('height')}/{node.get('landscape')}"
    return "unknown"


def _check(path: Path) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        document = HwpxDocument.open(path.read_bytes())
    try:
        estimate = estimate_pages(document)
        noted = getattr(estimate, "warnings", None)
        line = (
            f"pages={estimate.pages} paper={_paper(document)}"
            f" unsupported={len(estimate.unsupported)}"
            f" warnings={'n/a' if noted is None else len(noted)}"
        )
    finally:
        document.close()
    pair = path.with_suffix(".pdf")
    if pair.exists():
        with pdfplumber.open(pair) as pdf:
            turned = sum(1 for page in pdf.pages if page.width > page.height)
            line += f" pair_pdf={len(pdf.pages)} landscape={turned}"
    return line


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}, pdfplumber {version('pdfplumber')}")
    for name in sys.argv[1:]:
        path = Path(name)
        print(f"{path.name}\t{_check(path)}")


if __name__ == "__main__":
    main()
