"""DOCX에서 감싸는 요소 안의 글을 내장 파서가 읽는지 잰다(core 19).

python-docx는 본문, 칸, 문단의 바로 아래 요소만 내준다. 경우마다 표지 글 `MARK`를 감싸 넣은
문서를 만들고, `DocxParser`가 낸 블록에 표지 글이 있는지를 찍는다. 세로 합침과 겹친 경우는
파싱이 실패하는지, 이어받는 행에 어느 칸의 글이 실리는지를 블록에서 본다.

문서는 python-docx의 빈 문서의 `word/document.xml`에 XML 조각을 끼운 것이고 Word가 저장한 파일이
아니다. 자동 목차, 채우지 않은 콘텐츠 컨트롤의 안내 글, 글상자, 머리글, 각주는 재지 않는다.

    uv run python -X utf8 .scratch/core/probes/parsers/docx_wrapped_text.py

출력은 옆의 `docx_wrapped_text_out.txt`에 쓴다.
"""

import io
import zipfile
from importlib.metadata import version
from pathlib import Path

from docx import Document

from rag_engine.adapters.parsers.docx_parser import DocxParser
from rag_engine.domain.media_types import DOCX_MIME
from rag_engine.domain.parsing import ParserLimits


def run(text: str) -> str:
    return f"<w:r><w:t>{text}</w:t></w:r>"


def paragraph(inner: str) -> str:
    return f"<w:p>{inner}</w:p>"


def sdt(inner: str) -> str:
    return f"<w:sdt><w:sdtContent>{inner}</w:sdtContent></w:sdt>"


def cell(inner: str) -> str:
    return f"<w:tc>{inner}</w:tc>"


def row(inner: str) -> str:
    return f"<w:tr>{inner}</w:tr>"


def table(rows: str, columns: int = 1) -> str:
    grid = "<w:gridCol/>" * columns
    return f"<w:tbl><w:tblPr/><w:tblGrid>{grid}</w:tblGrid>{rows}</w:tbl>"


def text_cell(text: str) -> str:
    return cell(paragraph(run(text)))


def merged_cell(text: str, *, restart: bool) -> str:
    """세로 합침의 시작 칸(`restart`)이나 이어받는 칸."""
    merge = '<w:vMerge w:val="restart"/>' if restart else "<w:vMerge/>"
    inner = paragraph(run(text)) if text else "<w:p/>"
    return cell(f"<w:tcPr>{merge}</w:tcPr>{inner}")


REVISION = 'w:id="1" w:author="probe"'
INSERTED = f"<w:ins {REVISION}>{run('MARK')}</w:ins>"
COMPLEX_FIELD = (
    '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
    "<w:r><w:instrText>DOCPROPERTY Title</w:instrText></w:r>"
    '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
    f"{run('MARK')}"
    '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
)

# 이름: 본문에 넣는 XML 조각. `MARK`가 감싼 글이다.
CASES: dict[str, str] = {
    "기준: 감싸지 않은 문단": paragraph(run("MARK")),
    "콘텐츠 컨트롤: 본문의 문단을 감쌈": sdt(paragraph(run("MARK"))),
    "콘텐츠 컨트롤: 본문의 표를 감쌈": sdt(table(row(text_cell("MARK")))),
    "콘텐츠 컨트롤: 문단 안의 글을 감쌈": paragraph(run("앞 ") + sdt(run("MARK"))),
    "콘텐츠 컨트롤: 칸 안의 문단을 감쌈": table(row(cell(sdt(paragraph(run("MARK"))) + "<w:p/>"))),
    "콘텐츠 컨트롤: 표의 행을 감쌈(반복 구역)": table(
        row(text_cell("머리")) + sdt(row(text_cell("MARK")))
    ),
    "콘텐츠 컨트롤: 표의 칸을 감쌈": table(row(text_cell("머리") + sdt(text_cell("MARK"))), 2),
    "변경 추적: 넣은 글(w:ins)": paragraph(run("앞 ") + INSERTED),
    "변경 추적: 하이퍼링크 안에 넣은 글": paragraph(
        run("앞 ") + f'<w:hyperlink w:anchor="x">{INSERTED}</w:hyperlink>'
    ),
    "변경 추적: 옮겨 온 글(w:moveTo)": paragraph(
        run("앞 ") + f"<w:moveTo {REVISION}>{run('MARK')}</w:moveTo>"
    ),
    "변경 추적: 지운 글(w:del, 안 나와야 맞다)": paragraph(
        run("앞 ") + f"<w:del {REVISION}><w:r><w:delText>MARK</w:delText></w:r></w:del>"
    ),
    "변경 추적: 옮겨 간 원래 자리(w:moveFrom, 안 나와야 맞다)": paragraph(
        run("앞 ") + f"<w:moveFrom {REVISION}>{run('MARK')}</w:moveFrom>"
    ),
    "필드의 결과(w:fldSimple)": paragraph(
        run("앞 ") + f'<w:fldSimple w:instr="DOCPROPERTY Title">{run("MARK")}</w:fldSimple>'
    ),
    "복합 필드(w:fldChar)의 결과": paragraph(run("앞 ") + COMPLEX_FIELD),
    "smartTag로 감싼 글": paragraph(
        run("앞 ") + f'<w:smartTag w:element="x">{run("MARK")}</w:smartTag>'
    ),
    "글 방향 요소(w:dir)로 감싼 글": paragraph(
        run("앞 ") + f'<w:dir w:val="rtl">{run("MARK")}</w:dir>'
    ),
    "글 방향 요소(w:bdo)로 감싼 글": paragraph(
        run("앞 ") + f'<w:bdo w:val="rtl">{run("MARK")}</w:bdo>'
    ),
    "customXml이 본문의 문단을 감쌈": (
        f'<w:customXml w:element="x">{paragraph(run("MARK"))}</w:customXml>'
    ),
    "세로 합침: 감싼 행의 바로 아래 행이 이어받음": table(
        sdt(row(merged_cell("MARK", restart=True))) + row(merged_cell("", restart=False))
    ),
    "세로 합침: 보통 행, 감싼 행, 이어받는 행": table(
        row(text_cell("위"))
        + sdt(row(merged_cell("MARK", restart=True)))
        + row(merged_cell("", restart=False))
    ),
    "세로 합침: 합침을 시작하는 칸을 감쌈(2행 첫 칸이 MARK여야 맞다)": table(
        row(sdt(merged_cell("MARK", restart=True)) + text_cell("B"))
        + row(merged_cell("", restart=False) + text_cell("C")),
        2,
    ),
    "세로 합침: 합침과 무관한 왼쪽 칸을 감쌈": table(
        row(sdt(text_cell("x")) + merged_cell("MARK", restart=True))
        + row(text_cell("y") + merged_cell("", restart=False)),
        2,
    ),
    "세로 합침: 왼쪽 칸을 감쌈, 세 열(2행 가운데 칸이 MARK여야 맞다)": table(
        row(sdt(text_cell("x")) + merged_cell("MARK", restart=True) + text_cell("N"))
        + row(text_cell("y") + merged_cell("", restart=False) + text_cell("z")),
        3,
    ),
}


def document_with(fragment: str) -> bytes:
    """빈 문서의 본문 맨 앞에 조각을 끼운다."""
    blank = io.BytesIO()
    Document().save(blank)
    result = io.BytesIO()
    with zipfile.ZipFile(blank) as source, zipfile.ZipFile(result, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "word/document.xml":
                if b"<w:body>" not in data:
                    raise RuntimeError("본문의 시작을 찾지 못했다")
                data = data.replace(b"<w:body>", b"<w:body>" + fragment.encode(), 1)
            target.writestr(item, data)
    return result.getvalue()


def main() -> None:
    lines = [f"python-docx {version('python-docx')}"]
    for name, fragment in CASES.items():
        try:
            blocks = DocxParser().parse(
                document_with(fragment), DOCX_MIME, ParserLimits(max_pages=1000)
            )
        except ValueError as error:
            lines.append(f"실패   | {name} | ValueError: {error}")
            continue
        texts = [block.text for block in blocks]
        found = any("MARK" in text for text in texts)
        lines.append(f"{'나옴  ' if found else '안 나옴'} | {name} | 블록 {texts!r}")
    output = "".join(f"{line}\n" for line in lines)
    Path(__file__).with_name("docx_wrapped_text_out.txt").write_bytes(output.encode("utf-8"))
    print(output, end="")


if __name__ == "__main__":
    main()
