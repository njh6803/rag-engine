"""HWP 5.0 파일에 저장된 줄 정보(`HWPTAG_PARA_LINE_SEG`)만으로 쪽을 셀 수 있는지 본다.

`read_hwp5.py`의 `linesegs` 줄은 python-hwpx가 HWPX 모델로 바꾼 뒤의 값이다. 이 프로브는 바꾸기 전의
레코드를 바로 읽어, 한글이 저장한 값 자체에 쪽의 경계가 들어 있는지를 본다. 파일마다 한 줄을 찍는다.

- `segs`: 줄 정보의 수. `top`은 본문 바로 아래 문단(레코드 수준 1)의 줄, 나머지는 표의 칸, 글상자,
  머리말처럼 다른 것 안에 든 문단의 줄이다.
- `page_first`, `column_first`: 줄의 `flags`에서 bit 0(쪽의 첫 줄)과 bit 1(단의 첫 줄)이 켜진 줄의
  수.
- `flag_values`: 가장 많이 나온 `flags` 값 넷.
- `top_wraps`: 본문 바로 아래 문단의 줄을 차례로 볼 때 세로 위치가 앞 줄보다 작아진 횟수. 세로
  위치는 쪽(단)의 위에서부터 재므로, 작아졌다는 것은 다음 쪽이나 다음 단으로 넘어갔다는 뜻이다.
- `pages_by_wraps`: `top_wraps`에 구역(section) 수를 더한 값. 단이 하나인 문서에서 저장된 세로
  위치만으로 센 쪽 수다. 쪽을 넘어가는 표 안의 줄은 여기에 들지 않는다.
- `inner_wraps`: 표의 칸처럼 다른 것 안에 든 문단의 줄에서, 같은 칸 안의 앞 줄보다 세로 위치가
  작아진 횟수. 칸이 쪽을 넘어가면 그 칸 안에서 세로 위치가 되돌아간다는 것을 보려는 값이고, 쪽 수는
  아니다(쪽에 걸친 행의 칸마다 한 번씩 세어진다).
- `pair_pdf`: 같은 이름의 PDF가 곁에 있으면 그 쪽 수.

문서의 글은 찍지 않는다. 파일이 든 폴더는 인자로 받는다.

실행(내려받은 파일을 읽으므로 `-I`로 돌고, 그러면 `PYTHONUTF8`이 안 읽혀 `-X utf8`을 붙인다):

    uv run python -I -X utf8 .scratch/hwp-binary/probes/python-hwpx/raw_lineseg.py <파일 폴더>
"""

import io
import struct
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import pdfplumber
from hwpx.hwp5 import records as rec
from hwpx.hwp5.reader import read_hwp5

_SEG = struct.Struct("<iiiiiiiiI")


def _facts(data: bytes) -> str:
    document = read_hwp5(data)
    segs = top = page_first = column_first = wraps = inner_wraps = 0
    values: Counter[str] = Counter()
    for section in document.sections:
        previous: int | None = None
        inner_previous: int | None = None
        for record in section.records:
            if record.tag == rec.LIST_HEADER:
                # 칸(또는 글상자, 머리말)이 새로 시작한다. 세로 위치는 그 안에서 다시 0부터다.
                inner_previous = None
                continue
            if record.tag != rec.PARA_LINE_SEG:
                continue
            for offset in range(0, len(record.payload) - _SEG.size + 1, _SEG.size):
                fields = _SEG.unpack_from(record.payload, offset)
                vertical, flags = fields[1], fields[8]
                segs += 1
                page_first += flags & 1
                column_first += (flags >> 1) & 1
                values[hex(flags)] += 1
                if record.level == 1:
                    top += 1
                    if previous is not None and vertical < previous:
                        wraps += 1
                    previous = vertical
                else:
                    if inner_previous is not None and vertical < inner_previous:
                        inner_wraps += 1
                    inner_previous = vertical
    common = ",".join(f"{value}:{count}" for value, count in values.most_common(4))
    return (
        f"sections={len(document.sections)} segs={segs} top={top} page_first={page_first}"
        f" column_first={column_first} flag_values={common} top_wraps={wraps}"
        f" pages_by_wraps={wraps + len(document.sections)} inner_wraps={inner_wraps}"
    )


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    folder = Path(sys.argv[1])
    print(f"python-hwpx {version('python-hwpx')}, pdfplumber {version('pdfplumber')}")
    for path in sorted(found for found in folder.iterdir() if found.suffix == ".hwp"):
        line = f"{path.name}\t{_facts(path.read_bytes())}"
        pair = path.with_suffix(".pdf")
        if pair.exists():
            with pdfplumber.open(pair) as pdf:
                line += f" pair_pdf={len(pdf.pages)}"
        print(line)


if __name__ == "__main__":
    main()
