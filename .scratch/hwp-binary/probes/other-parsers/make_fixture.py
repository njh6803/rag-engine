"""시험용 HWP 5.0 파일을 우리가 만들 수 있는지, 암호가 걸린 파일을 두 도구가 무엇으로 알리는지 본다.

글은 모두 이 스크립트가 지은 것이다. python-hwpx로 HWPX를 만들고, `rhwp convert`로 HWP 5.0으로 바꾼
뒤, 그 파일을 python-hwpx로 다시 읽어 만든 것과 견준다. 이어서 시험 암호를 건 HWP와 HWPX를 만들어
연다.
찍는 값:

- `convert`: 바꾸는 명령의 종료 코드와 만든 파일의 바이트
- `same`: 종류마다 만든 것과 다시 읽은 것이 같은지. `headings`(개요 수준이 붙은 제목의 글),
  `paragraphs`(글이 있는 본문 문단의 글), `cells`(칸의 자리와 병합 범위와 글), `nested`(칸 안의 표의
  칸), `caption`(표 제목), `text_box`(글상자의 글), `footnote`(각주의 글), `ruby`(덧말의 본말),
  `composed`(겹쳐 쓴 글자)
- `report`: 다시 읽을 때 옮기지 못했거나 버렸거나 손상됐다고 알린 것
- `pages`: `rhwp dump-pages`가 센 쪽 수
- `locked`: 암호를 건 파일마다 python-hwpx의 오류 코드와 `rhwp dump-pages`의 종료 코드
- `declaration`: 잠긴 HWPX에서 암호화된 본문의 앞 두 바이트를 `<!`로 바꿔 열었을 때 python-hwpx의
  오류 코드. 암호화된 바이트는 무작위라 처음 나오는 `<` 뒤에 우연히 `!`가 올 수 있다(256번에 한
  번꼴). 그때 암호가 아닌 다른 코드가 나오는지를 우연에 기대지 않고 본다.

`pair.Dockerfile`로 만든 이미지 안에서 돈다(Git Bash에서는 `MSYS_NO_PATHCONV=1`).

    docker run --rm --network none -e HWPX_NO_UPDATE_CHECK=1 -v <7.4.0을 푼 폴더>:/lib740:ro \\
        -v <이 폴더>:/probe:ro --entrypoint sh hwp-binary-pair -c 'cp -r /lib740 /tmp/lib740 && \\
        PYTHONPATH=/tmp/lib740 /app/.venv/bin/python -X utf8 /probe/make_fixture.py'
"""

import json
import os
import subprocess
import tempfile
import zipfile
from importlib.metadata import version
from pathlib import Path
from typing import Final

from hwpx import HwpxDocument
from hwpx.errors import HwpxError

RHWP: Final = "/opt/rhwp/rhwp/rhwp"
PASSWORD: Final = b"probe-only\n"
BODY: Final = "Contents/section0.xml"

type Facts = dict[str, list[str]]


def _rhwp(*args: str, stdin: bytes = b"") -> tuple[int, bytes]:
    environment = {**os.environ, "RHWP_WEBFONT_OFFLINE": "1"}
    done = subprocess.run(
        [RHWP, *args], input=stdin, capture_output=True, env=environment, check=False
    )
    return done.returncode, done.stdout


def _make(target: Path) -> None:
    document = HwpxDocument.new()
    document.add_heading("추진 배경", level=1)
    document.add_heading("현황", level=2)
    noted = document.add_paragraph("각주가 달린 문단입니다.")
    document.notes.add_footnote("각주의 글입니다.", paragraph=noted)
    boxed = document.add_paragraph("글상자가 붙은 문단입니다.")
    document.shapes.add_rectangle(paragraph=boxed).set_draw_text("글상자의 글입니다.")
    marked = document.add_paragraph("덧말과 겹친 글자가 있는 문단입니다.")
    document.shapes.add_ruby("본말", "덧말", paragraph=marked)
    document.shapes.add_composed_character("12", paragraph=marked)
    table = document.add_table(3, 3)
    for row in range(3):
        for column in range(3):
            table.cell(row, column).text = f"칸 {row}-{column}"
    table.merge_cells(0, 0, 1, 0)
    table.set_caption("표 1 지역별 발급 현황")
    inner = table.cell(2, 2).add_table(1, 2)
    inner.cell(0, 0).text = "안쪽 왼쪽"
    inner.cell(0, 1).text = "안쪽 오른쪽"
    document.save(target)
    document.close()


def _texts(document: HwpxDocument, holder: str) -> list[str]:
    """이름이 `holder`인 요소마다 그 안의 글을 이어 붙여 낸다."""
    return [
        "".join(
            "".join(node.itertext())
            for node in element.iter()
            if isinstance(node.tag, str) and node.tag.endswith("}t")
        )
        for section in document.sections
        for element in section.element.iter()
        if isinstance(element.tag, str) and element.tag.endswith("}" + holder)
    ]


def _facts(path: Path) -> tuple[Facts, str]:
    document = HwpxDocument.open(path.read_bytes())
    facts: Facts = {"headings": [], "paragraphs": [], "cells": [], "nested": [], "caption": []}
    for paragraph in document.paragraphs:
        shape = document.styles.paragraph_property(paragraph.para_pr_id_ref)
        if text := (paragraph.text or "").strip():
            facts["paragraphs"].append(text)
            if shape and shape.heading and shape.heading.type == "OUTLINE":
                facts["headings"].append(f"{shape.heading.level} {text}")
        for table in paragraph.tables:
            facts["caption"].append(table.caption.text if table.caption else "")
            for cell in (cell for row in table.rows for cell in row.cells):
                facts["cells"].append(f"{cell.address} {cell.span} {cell.text}")
                for inner in cell.tables:
                    facts["nested"] += [
                        f"{c.address} {c.span} {c.text}" for r in inner.rows for c in r.cells
                    ]
    facts["text_box"] = _texts(document, "drawText")
    facts["footnote"] = _texts(document, "footNote")
    facts["ruby"] = [item.text for item in document.shapes.rubies]
    facts["composed"] = [item.text for item in document.shapes.composed_characters]
    kept = document.conversion_report
    report = f"{dict(kept.unconverted)} {dict(kept.dropped)} {dict(kept.damaged)}" if kept else "{}"
    document.close()
    return facts, report


def _refusal(path: Path) -> str:
    try:
        HwpxDocument.open(path.read_bytes()).close()
    except HwpxError as error:
        return error.code
    return "opened"


def _start_like_declaration(path: Path) -> None:
    """잠긴 HWPX의 암호화된 본문이 우연히 `<!`로 시작한 것처럼 앞 두 바이트를 바꾼다."""
    with zipfile.ZipFile(path) as archive:
        parts = [(info, archive.read(info)) for info in archive.infolist()]
    with zipfile.ZipFile(path, "w") as archive:
        for info, data in parts:
            archive.writestr(info, b"<!" + data[2:] if info.filename == BODY else data)


def main() -> None:
    print(f"python-hwpx {version('python-hwpx')}")
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "made.hwpx"), Path(folder, "made.hwp")
        _make(source)
        code, _ = _rhwp("convert", str(source), str(target), "--verify", "--verify-pages")
        print(f"convert exit={code} bytes={target.stat().st_size}")
        (before, _), (after, report) = _facts(source), _facts(target)
        print("same " + " ".join(f"{k}={before[k] == after[k]}({len(before[k])})" for k in before))
        print(f"report {report}")
        code, layout = _rhwp("dump-pages", str(target), "--json")
        print(f"pages exit={code} count={json.loads(layout)['pageCount']}")
        for name, command in (("locked.hwp", "convert"), ("locked.hwpx", "export-hwpx")):
            locked = Path(folder, name)
            args = (command, str(target), str(locked), "--output-password-stdin")
            made, _ = _rhwp(*args, stdin=PASSWORD)
            opened, _ = _rhwp("dump-pages", str(locked), "--json")
            print(f"locked {name} made={made} hwpx={_refusal(locked)} rhwp exit={opened}")
        _start_like_declaration(locked)
        print(f"declaration {locked.name} hwpx={_refusal(locked)}")


if __name__ == "__main__":
    main()
