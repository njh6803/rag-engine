"""rhwp의 `convert`가 다시 저장한 HWP를 python-hwpx로 읽으면 원본과 같은 글과 표가 나오는지 센다.

배포용 문서를 rhwp로 풀어 임시 파일로 두고 python-hwpx로 읽는 길이 글을 바꾸지 않는지를 보려는
것이다. 표본 10건에는 배포용 문서가 없으므로 여기서 재는 것은 다시 저장하는 단계뿐이고, 푸는 단계는
재지 않는다. 문서의 글은 찍지 않는다. 줄마다 찍는 값은 `원본의 수/다시 저장한 것의 수`이고,
`same`은 같은 차례의 문단이나 표가 똑같은 수다. 표는 칸의 자리와 병합 범위와 글이 모두 같아야 같은
것으로 센다(칸 안의 표도 풀어서 견준다).

다시 저장하는 명령은 이미지 안에서 파일마다 아래와 같다. 종료 코드와 시간은 `convert_out.txt`에
있다.

    rhwp convert <원본> <다시 저장할 폴더>/<같은 이름> --verify --verify-pages

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/other-parsers/convert_check.py <표본 폴더> \\
        <다시 저장한 폴더> [<이름> ...]
"""

import io
import sys
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument
from hwpx.oxml.table import HwpxOxmlTable

_WORKERS: Final = 3

type _Cell = tuple[tuple[int, int], tuple[int, int], str]


def _flat(text: str) -> str:
    return " ".join(text.split())


def _cells(table: HwpxOxmlTable) -> Iterator[_Cell]:
    for row in table.rows:
        for cell in row.cells:
            yield cell.address, cell.span, _flat(cell.text)
            for nested in cell.tables:
                yield from _cells(nested)


def _read(path: Path) -> tuple[int, list[str], list[list[_Cell]]]:
    document = HwpxDocument.open(path.read_bytes())
    try:
        paragraphs = document.paragraphs
        texts = [_flat(paragraph.text or "") for paragraph in paragraphs]
        tables = [list(_cells(table)) for paragraph in paragraphs for table in paragraph.tables]
        return len(document.sections), texts, tables
    finally:
        document.close()


def _check(original: Path, saved: Path) -> str:
    sections, texts, tables = _read(original)
    new_sections, new_texts, new_tables = _read(saved)
    same_texts = sum(a == b for a, b in zip(texts, new_texts, strict=False))
    same_tables = sum(a == b for a, b in zip(tables, new_tables, strict=False))
    return (
        f"{original.name}\tsections={sections}/{new_sections}"
        f" paragraphs={len(texts)}/{len(new_texts)} same={same_texts}"
        f" tables={len(tables)}/{len(new_tables)} same={same_tables}"
        f" cells={sum(len(table) for table in tables)}"
    )


def main(samples: Path, saved: Path, names: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    paths = [path for path in sorted(samples.glob("*.hwp")) if not names or path.stem in names]
    by_size = sorted(paths, key=lambda path: path.stat().st_size, reverse=True)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        jobs = {path: pool.submit(_check, path, saved / path.name) for path in by_size}
        for path in paths:
            print(jobs[path].result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
