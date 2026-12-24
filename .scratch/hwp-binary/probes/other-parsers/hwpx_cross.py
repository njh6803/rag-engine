"""HWPX에서 rhwp가 스스로 조판해 센 쪽을, 한글이 파일에 저장해 둔 줄 위치로 센 쪽과 문단마다 견준다.

HWPX 표본에는 짝 PDF가 없다. 대신 kordoc이 `layout`으로 센 쪽(저장된 줄 위치로 센 것)을 기준으로
삼는다. kordoc이 `reflow`로 센 문서는 두 도구가 저마다 조판한 것이라 기준이 되지 못한다. 견주는
방법은 같은 폴더의 `compare.py`의 `cross`와 같다. 본문 문단의 첫 16자가 양쪽에 한 번씩만 나오는
문단에서 쪽을 견주고, `diff`는 (rhwp 쪽 - kordoc 쪽)마다의 수, `changes`는 그 차이가 바뀐 자리의
kordoc 쪽과 새 차이다. 문서의 글은 찍지 않는다.

JSON 폴더에는 `measure.mjs`의 `rhwp-pages`와 `kordoc`이 낸 것이 함께 있어야 한다. 저장소 루트에서
친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/hwpx_cross.py <문서 폴더> <JSON 폴더> \\
        <파일 이름> [<파일 이름> ...]
"""

import io
import json
import sys
from importlib.metadata import version
from pathlib import Path

# `-I`는 스크립트의 폴더를 모듈 찾는 길에서 빼므로 손으로 더한다.
sys.path.insert(0, str(Path(__file__).parent))

import compare


def _check(path: Path, outputs: Path) -> str:
    layout = json.loads((outputs / f"{path.name}.rhwp-pages.json").read_text(encoding="utf-8"))
    mine = compare._read_mine(path.read_bytes())
    starts: dict[tuple[int, int], int] = {}
    for page in layout["pages"]:
        for item in (item for column in page["columns"] for item in column["items"]):
            starts.setdefault((page["section"], item["paraIndex"]), page["pageIndex"] + 1)
    body = [
        compare._Unit(text, starts[key], starts[key])
        for key, text in mine.paragraphs.items()
        if key in starts
    ]
    rhwp = compare._Reading("", body, [], [], "")
    kordoc = compare._read_kordoc(outputs, path.name)
    counted = " ".join(kordoc.pages.split()[:2])
    return (
        f"{path.name}\trhwp pages={layout['pageCount']} kordoc {counted}"
        f"\n  cross: {compare._cross(kordoc, rhwp)}"
    )


def main(documents: Path, outputs: Path, names: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    for name in names:
        print(_check(documents / name, outputs), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
