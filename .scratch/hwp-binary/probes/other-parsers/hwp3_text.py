"""HWP 3.0을 rhwp로 HWP 5.0으로 바꿔 python-hwpx로 읽은 글을 짝 PDF와 kordoc의 글에 견준다.

python-hwpx는 HWP 3.0을 열지 않는다(오류 코드 `open-hwp3-unsupported`). 배포용 문서처럼
`rhwp convert`로 바꾼 파일을 읽는 길이 글을 빠뜨리거나 바꾸지 않는지를 본다. 바꾼 파일을 rhwp 자신의
출력과 견주면 같은 해석을 두 번 보는 것이라, 한글이 찍어 낸 PDF와 HWP 3.0을 따로 해석하는 kordoc에
견준다. 글은 유니코드 정규화(NFC)를 하고 글자와 숫자만 남겨 열여섯 글자씩 끊고, 그 조각이 상대의
글에 그대로 나오는 몫을 센다. 정규화를 하지 않으면 같은 한자의 다른 코드(金의 U+F90A와 U+91D1)가
다른 글자로 세인다. 문서의 글은 찍지 않는다. 줄마다 찍는 값:

- `refused`: python-hwpx가 바꾸기 전의 파일을 거부한 오류 코드
- `letters`: 글자와 숫자의 수. `바꾼 파일에서 읽은 것/PDF/kordoc`
- `in_pdf`, `in_kordoc`: 읽은 글의 조각이 PDF, kordoc의 글에 나오는 몫(%). 괄호 안은 조각의 수다.
  낮으면 글이 바뀐 것이다.
- `pdf_found`, `kordoc_found`: 거꾸로 PDF, kordoc의 글의 조각이 읽은 글에 나오는 몫. 낮으면 글을
  빠뜨린 것이다. PDF의 글에는 쪽 번호와 머리말이 쪽마다 끼어 있어 100%가 되지 않는다.
- `only_in_pdf`, `only_in_mine`: 차례를 보지 않고 글자마다 수만 견주어, 한쪽에 더 많은 글자의 수를
  더한 것(숫자는 뺀다). 표의 칸이 여러 쪽에 걸치면 PDF의 글은 차례가 달라 `in_pdf`가 낮아지는데, 이
  수가 0에 가까우면 빠지거나 바뀐 글이 없는 것이다.
- `tables`, `side_by_side`: 바깥 표의 수와, 그 가운데 행이 하나뿐이고 글이 든 문단이 둘 이상인 칸이
  둘 이상인 표의 수(`../table-format/table_shapes.py`의 `side_by_side`와 같다). 현행과 개정안을
  나란히 놓은 표다. HWP 3.0 문서에서는 쪽마다 따로 된 한 줄짜리 표로 만들어져 있다.
- `marks`: 부호의 수가 PDF와 다른 것 가운데 차이가 큰 여섯. 양수면 읽은 글에 더 많다. 부호가 다른
  글자로 바뀌었는지를 본다. `private`은 글꼴 회사가 저마다 쓰는 영역의 글자다.

바꾼 파일은 이미지 안에서 파일마다 아래 명령으로 만든다. 종료 코드와 시간은 `convert_hwp3_out.txt`에
있다. kordoc의 JSON은 `measure.mjs`가 낸다.

    rhwp convert <원본> <바꾼 폴더>/<같은 이름> --verify --verify-pages

받은 파일은 네트워크를 끊은 컨테이너에서만 연다. 저장소 루트에서 친다(Git Bash에서는
`MSYS_NO_PATHCONV=1`). 이미지는 `pair.Dockerfile`로 만든다.

    docker run --rm --network none --cpus 4 --memory 4g -e HWPX_NO_UPDATE_CHECK=1 \\
        -v <7.4.0을 푼 폴더>:/lib740:ro -v <이 폴더>:/probe:ro -v <원본과 PDF 폴더>:/samples:ro \\
        -v <바꾼 폴더>:/saved:ro -v <JSON 폴더>:/json:ro --entrypoint sh hwp-binary-pair -c \\
        'cp -r /lib740 /tmp/lib740 && PYTHONPATH=/tmp/lib740 /app/.venv/bin/python -X utf8 \\
        /probe/hwp3_text.py /samples /saved /json'
"""

import json
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

import pypdfium2
from hwpx import HwpxDocument
from hwpx.errors import HwpxError
from hwpx.oxml.table import HwpxOxmlTable

_SIZE: Final = 16
_WORKERS: Final = 4
_TAGS: Final = re.compile(r"</?[a-z]+[^>]*>|!\[[^\]]*\]\([^)]*\)")


def _letters(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFC", text) if char.isalnum())


def _side_by_side(table: HwpxOxmlTable) -> bool:
    filled = [
        sum(bool((paragraph.text or "").strip()) for paragraph in cell.paragraphs)
        for row in table.rows
        for cell in row.cells
    ]
    return len(table.rows) == 1 and sum(count > 1 for count in filled) > 1


def _mine(path: Path) -> tuple[str, str]:
    """문서 모델의 모든 글 요소(본문, 표, 글상자, 각주, 머리말)를 문서 순서로 이은 것과 표의 수."""
    document = HwpxDocument.open(path.read_bytes())
    tables = [table for paragraph in document.paragraphs for table in paragraph.tables]
    counts = f"tables={len(tables)} side_by_side={sum(map(_side_by_side, tables))}"
    texts = [
        "".join(node.itertext())
        for section in document.sections
        for node in section.element.iter()
        if isinstance(node.tag, str) and node.tag.endswith("}t")
    ]
    document.close()
    return "\n".join(texts), counts


def _refusal(path: Path) -> str:
    try:
        HwpxDocument.open(path.read_bytes()).close()
    except HwpxError as error:
        return str(error.code)
    return "none"


def _pdf(path: Path) -> str:
    document = pypdfium2.PdfDocument(path)
    pages = [document[at].get_textpage().get_text_bounded() for at in range(len(document))]
    return "\n".join(pages)


def _kordoc(path: Path) -> str:
    def texts(node: object) -> Iterator[str]:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "text" and isinstance(value, str):
                    yield value
                else:
                    yield from texts(value)
        elif isinstance(node, list):
            for value in node:
                yield from texts(value)

    blocks = json.loads(path.read_text(encoding="utf-8"))["blocks"]
    return _TAGS.sub("", "\n".join(texts(blocks)))


def _share(pieces_of: str, within: str) -> str:
    text, whole = _letters(pieces_of), _letters(within)
    windows = {whole[at : at + _SIZE] for at in range(len(whole) - _SIZE + 1)}
    pieces = [text[at : at + _SIZE] for at in range(0, len(text) - _SIZE + 1, _SIZE)]
    return f"{100 * sum(piece in windows for piece in pieces) / len(pieces):.1f}%({len(pieces)})"


def _only(text: str, other: str) -> int:
    """다른 쪽에 모자란 글자의 수. 쪽 번호가 PDF에만 있어 숫자는 세지 않는다."""
    counts = Counter(char for char in _letters(text) if not char.isdigit())
    counts.subtract(Counter(_letters(other)))
    return sum(count for count in counts.values() if count > 0)


def _marks(text: str) -> Counter[str]:
    counts: Counter[str] = Counter()
    for char in text:
        if "\ue000" <= char <= "\uf8ff":
            counts["private"] += 1
        elif char.isprintable() and not char.isalnum() and not char.isspace():
            counts[char] += 1
    return counts


def _check(original: Path, saved: Path, outputs: Path) -> str:
    mine, tables = _mine(saved / original.name)
    pdf = _pdf(original.with_suffix(".pdf"))
    kordoc = _kordoc(outputs / f"{original.name}.kordoc.json")
    ours, theirs = _marks(mine), _marks(pdf)
    differences = {mark: ours[mark] - theirs[mark] for mark in ours | theirs}
    largest = sorted(differences.items(), key=lambda item: -abs(item[1]))[:6]
    return (
        f"{original.name}\trefused={_refusal(original)}"
        f" letters={len(_letters(mine))}/{len(_letters(pdf))}/{len(_letters(kordoc))}"
        f" in_pdf={_share(mine, pdf)} pdf_found={_share(pdf, mine)}"
        f" in_kordoc={_share(mine, kordoc)} kordoc_found={_share(kordoc, mine)}"
        f" only_in_pdf={_only(pdf, mine)} only_in_mine={_only(mine, pdf)}"
        f" {tables} marks={dict((mark, count) for mark, count in largest if count)}"
    )


def main(samples: Path, saved: Path, outputs: Path) -> int:
    print(f"python-hwpx {version('python-hwpx')}, pypdfium2 {version('pypdfium2')}", flush=True)
    paths = sorted(samples.glob("*.hwp"))
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = [pool.submit(_check, path, saved, outputs) for path in paths]
        for job in jobs:
            print(job.result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(*(Path(name) for name in sys.argv[1:4])))
