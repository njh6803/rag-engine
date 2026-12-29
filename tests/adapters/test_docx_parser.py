"""DOCX 파서(명세 "파싱의 격리와 자원 한도"의 파서가 내는 블록의 최소 규칙).

제목 스타일은 제목 블록(수준 포함), 문단은 문단 블록, 표는 행마다 한 줄이고 칸을 ` | `로 잇는
표 블록이다. 쪽 번호는 없고 순번은 문서 안에서 0부터다. 픽스처 문서는 시험이 python-docx로 만든다.
"""

import io
import tracemalloc
import zipfile
from collections.abc import Callable

import pytest
from docx import Document
from docx.document import Document as DocxDocument
from docx.table import Table

from rag_engine.adapters.parsers.docx_parser import DocxParser
from rag_engine.domain.entities import BlockKind
from rag_engine.domain.media_types import DOCX_MIME
from rag_engine.domain.parsing import PARSER_INTERFACE_VERSION, ParserLimits

LIMITS = ParserLimits(max_pages=1000)


def _docx(build: Callable[[DocxDocument], None]) -> bytes:
    document = Document()
    build(document)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _inner_table(document: DocxDocument, rows: int) -> Table:
    """바깥 1행 2열(`왼쪽`, `오른쪽`)의 둘째 칸에 든 1열짜리 표를 낸다."""
    outer = document.add_table(rows=1, cols=2)
    outer.cell(0, 0).text = "왼쪽"
    outer.cell(0, 1).text = "오른쪽"
    return outer.cell(0, 1).add_table(rows=rows, cols=1)


def _with_document_xml(data: bytes, edit: Callable[[str], str]) -> bytes:
    """본문 XML을 고친 DOCX. python-docx가 만들지 않는 깨진 모양을 짓는다."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(buffer, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "word/document.xml":
                content = edit(content.decode()).encode()
            target.writestr(name, content)
    return buffer.getvalue()


def _규정(document: DocxDocument) -> None:
    document.add_heading("제1장 총칙", level=1)
    document.add_paragraph("연차휴가는 입사 일 년 뒤부터 발생한다.")
    document.add_heading("제2조 정의", level=2)
    document.add_paragraph("")
    document.add_paragraph("연차는 유급 휴가를 말한다.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "구분"
    table.cell(0, 1).text = "일수"
    table.cell(1, 0).text = "기본"
    table.cell(1, 1).text = "15일"


def test_파서는_DOCX_MIME을_받고_인터페이스_버전을_밝힌다() -> None:
    parser = DocxParser()

    assert list(parser.mime_types) == [DOCX_MIME]
    assert parser.interface_version == PARSER_INTERFACE_VERSION


def test_제목은_수준을_가진_제목_블록이_되고_문단과_표가_문서_순서로_따른다() -> None:
    blocks = DocxParser().parse(_docx(_규정), DOCX_MIME, LIMITS)

    assert [(block.kind, block.level, block.text) for block in blocks] == [
        (BlockKind.HEADING, 1, "제1장 총칙"),
        (BlockKind.PARAGRAPH, None, "연차휴가는 입사 일 년 뒤부터 발생한다."),
        (BlockKind.HEADING, 2, "제2조 정의"),
        (BlockKind.PARAGRAPH, None, "연차는 유급 휴가를 말한다."),
        (BlockKind.TABLE, None, "구분 | 일수\n기본 | 15일"),
    ]


def test_순번은_0부터_빈_문단을_건너뛴_채_이어지고_쪽_번호는_없다() -> None:
    blocks = DocxParser().parse(_docx(_규정), DOCX_MIME, LIMITS)

    assert [block.ordinal for block in blocks] == [0, 1, 2, 3, 4]
    assert [block.page for block in blocks] == [None] * 5


def test_가로로_합쳐진_칸은_한_번만_적는다() -> None:
    def build(document: DocxDocument) -> None:
        table = document.add_table(rows=2, cols=2)
        merged = table.cell(0, 0).merge(table.cell(0, 1))
        merged.text = "합친 제목"
        table.cell(1, 0).text = "가"
        table.cell(1, 1).text = "나"

    (block,) = DocxParser().parse(_docx(build), DOCX_MIME, LIMITS)

    assert block.text == "합친 제목\n가 | 나"


def test_세로로_합쳐진_칸은_행마다_같은_글을_적는다() -> None:
    def build(document: DocxDocument) -> None:
        table = document.add_table(rows=2, cols=2)
        merged = table.cell(0, 0).merge(table.cell(1, 0))
        merged.text = "세로 합침"
        table.cell(0, 1).text = "가"
        table.cell(1, 1).text = "나"

    (block,) = DocxParser().parse(_docx(build), DOCX_MIME, LIMITS)

    assert block.text == "세로 합침 | 가\n세로 합침 | 나"


def test_칸_안에_든_표의_글은_그_칸에_문서_차례대로_이어_넣고_행을_나누지_않는다() -> None:
    def build(document: DocxDocument) -> None:
        outer = document.add_table(rows=2, cols=2)
        for row, column in ((0, 0), (0, 1), (1, 0), (1, 1)):
            outer.cell(row, column).text = f"바깥{row}{column}"
        inner = outer.cell(1, 1).add_table(rows=1, cols=2)
        inner.cell(0, 0).text = "안쪽가"
        inner.cell(0, 1).text = "안쪽나"
        outer.cell(1, 1).add_paragraph("뒤 글")

    (block,) = DocxParser().parse(_docx(build), DOCX_MIME, LIMITS)

    assert block.text == "바깥00 | 바깥01\n바깥10 | 바깥11 안쪽가 안쪽나 뒤 글"


def test_두_겹으로_든_표의_글도_바깥_칸에_이어_넣는다() -> None:
    def build(document: DocxDocument) -> None:
        outer = document.add_table(rows=1, cols=2)
        outer.cell(0, 0).text = "왼쪽"
        outer.cell(0, 1).text = "한 겹 앞"
        middle = outer.cell(0, 1).add_table(rows=1, cols=1)
        middle.cell(0, 0).text = "두 겹 앞"
        deepest = middle.cell(0, 0).add_table(rows=1, cols=1)
        deepest.cell(0, 0).text = "가장 안"

    (block,) = DocxParser().parse(_docx(build), DOCX_MIME, LIMITS)

    assert block.text == "왼쪽 | 한 겹 앞 두 겹 앞 가장 안"


def test_안쪽_표뿐인_칸도_표_블록에_남고_안쪽의_합친_칸은_한_번만_적는다() -> None:
    def build(document: DocxDocument) -> None:
        outer = document.add_table(rows=1, cols=1)
        inner = outer.cell(0, 0).add_table(rows=2, cols=2)
        merged = inner.cell(0, 0).merge(inner.cell(0, 1))
        merged.text = "안쪽 제목"
        inner.cell(1, 0).text = "가"
        inner.cell(1, 1).text = "나"

    (block,) = DocxParser().parse(_docx(build), DOCX_MIME, LIMITS)

    assert (block.kind, block.text) == (BlockKind.TABLE, "안쪽 제목 가 나")


def test_안쪽_표의_세로로_합친_칸은_행마다_같은_글을_적는다() -> None:
    def build(document: DocxDocument) -> None:
        outer = document.add_table(rows=1, cols=1)
        inner = outer.cell(0, 0).add_table(rows=2, cols=2)
        merged = inner.cell(0, 0).merge(inner.cell(1, 0))
        merged.text = "세로"
        inner.cell(0, 1).text = "가"
        inner.cell(1, 1).text = "나"

    (block,) = DocxParser().parse(_docx(build), DOCX_MIME, LIMITS)

    assert block.text == "세로 가 세로 나"


def test_안쪽_표의_합침이_깨졌으면_그_안쪽_표만_빼고_읽는다() -> None:
    def build(document: DocxDocument) -> None:
        inner = _inner_table(document, rows=2)
        inner.cell(0, 0).merge(inner.cell(1, 0)).text = "안쪽"

    # 합침의 시작 표시를 지워 첫 행이 위 행을 잇는 칸이 되게 한다.
    data = _with_document_xml(
        _docx(build), lambda xml: xml.replace('<w:vMerge w:val="restart"/>', "<w:vMerge/>")
    )

    (block,) = DocxParser().parse(data, DOCX_MIME, LIMITS)

    assert block.text == "왼쪽 | 오른쪽"


def test_안쪽_표의_합침이_풀지_못할_만큼_길어도_문서를_읽는다() -> None:
    def build(document: DocxDocument) -> None:
        _inner_table(document, rows=1200).cell(0, 0).text = "긴 합침"

    def merge_inner_rows(xml: str) -> str:
        # python-docx의 `merge`는 재귀라 이 길이를 만들지 못해 XML에 직접 적는다.
        start = xml.index("<w:tbl>", xml.index("<w:tbl>") + 1)
        end = xml.index("</w:tbl>", start)
        inner = xml[start:end].replace("</w:tcPr>", "<w:vMerge/></w:tcPr>")
        inner = inner.replace("<w:vMerge/>", '<w:vMerge w:val="restart"/>', 1)
        return xml[:start] + inner + xml[end:]

    data = _with_document_xml(_docx(build), merge_inner_rows)

    (block,) = DocxParser().parse(data, DOCX_MIME, LIMITS)

    assert block.text == "왼쪽 | 오른쪽"


def test_글이_하나도_없는_문서는_빈_목록을_낸다() -> None:
    assert list(DocxParser().parse(_docx(lambda document: None), DOCX_MIME, LIMITS)) == []


# 아래는 python-docx가 만들지 않는 감싸는 요소를 본문 XML에 직접 적는다(core 19).

_REVISION = 'w:id="1" w:author="시험"'
_PLACEHOLDER = "<w:showingPlcHdr/>"
_TOC = '<w:docPartObj><w:docPartGallery w:val="Table of Contents"/></w:docPartObj>'


def _body_docx(fragment: str) -> bytes:
    """빈 문서의 본문 맨 앞에 XML 조각을 끼운 DOCX."""
    return _with_document_xml(
        _docx(lambda document: None),
        lambda xml: xml.replace("<w:body>", "<w:body>" + fragment, 1),
    )


def _texts(fragment: str) -> list[str]:
    return [block.text for block in DocxParser().parse(_body_docx(fragment), DOCX_MIME, LIMITS)]


def _r(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def _p(*inner: str) -> str:
    return f"<w:p>{''.join(inner)}</w:p>"


def _sdt(*inner: str, properties: str = "") -> str:
    return (
        f"<w:sdt><w:sdtPr>{properties}</w:sdtPr>"
        f"<w:sdtContent>{''.join(inner)}</w:sdtContent></w:sdt>"
    )


def _wrap(tag: str, *inner: str, attributes: str = "") -> str:
    return f"<{tag} {attributes}>{''.join(inner)}</{tag}>"


def _tc(*inner: str, properties: str = "") -> str:
    return f"<w:tc><w:tcPr>{properties}</w:tcPr>{''.join(inner)}</w:tc>"


def _cell(text: str) -> str:
    return _tc(_p(_r(text)) if text else "<w:p/>")


def _restart(text: str) -> str:
    """세로 합침을 시작하는 칸."""
    return _tc(_p(_r(text)), properties='<w:vMerge w:val="restart"/>')


def _continue(text: str = "") -> str:
    """세로 합침을 이어받는 칸."""
    return _tc(_p(_r(text)) if text else "<w:p/>", properties="<w:vMerge/>")


def _tr(*cells: str) -> str:
    return f"<w:tr>{''.join(cells)}</w:tr>"


def _tbl(*rows: str, columns: int = 1) -> str:
    grid = "<w:gridCol/>" * columns
    return f"<w:tbl><w:tblPr/><w:tblGrid>{grid}</w:tblGrid>{''.join(rows)}</w:tbl>"


_WRAPPED = {
    "콘텐츠 컨트롤: 본문의 문단": (_sdt(_p(_r("감싼 글"))), ["감싼 글"]),
    "콘텐츠 컨트롤: 본문의 표": (_sdt(_tbl(_tr(_cell("감싼 글")))), ["감싼 글"]),
    "콘텐츠 컨트롤: 문단 안의 글": (
        _p(_r("앞 "), _sdt(_r("감싼")), _r(" 뒤")),
        ["앞 감싼 뒤"],
    ),
    "콘텐츠 컨트롤: 칸 안의 문단": (
        _tbl(_tr(_tc(_sdt(_p(_r("감싼 글"))), "<w:p/>"))),
        ["감싼 글"],
    ),
    "콘텐츠 컨트롤: 칸 안의 표": (
        _tbl(_tr(_tc(_sdt(_tbl(_tr(_cell("안쪽")))), "<w:p/>"))),
        ["안쪽"],
    ),
    "콘텐츠 컨트롤: 표의 행": (
        _tbl(_tr(_cell("머리")), _sdt(_tr(_cell("감싼"))), _tr(_cell("꼬리"))),
        ["머리\n감싼\n꼬리"],
    ),
    "콘텐츠 컨트롤: 표의 칸": (
        _tbl(_tr(_cell("왼쪽"), _sdt(_cell("감싼")), _cell("오른쪽")), columns=3),
        ["왼쪽 | 감싼 | 오른쪽"],
    ),
    "넣은 글": (
        _p(_r("앞 "), _wrap("w:ins", _r("넣은"), attributes=_REVISION), _r(" 뒤")),
        ["앞 넣은 뒤"],
    ),
    "하이퍼링크 안에 넣은 글": (
        _p(
            _r("앞 "),
            _wrap(
                "w:hyperlink",
                _wrap("w:ins", _r("넣은"), attributes=_REVISION),
                attributes='w:anchor="x"',
            ),
        ),
        ["앞 넣은"],
    ),
    "옮겨 온 글": (
        _p(_r("앞 "), _wrap("w:moveTo", _r("옮긴"), attributes=_REVISION)),
        ["앞 옮긴"],
    ),
    "필드의 결과": (
        _p(_r("앞 "), _wrap("w:fldSimple", _r("필드"), attributes='w:instr="TITLE"')),
        ["앞 필드"],
    ),
    "smartTag": (
        _p(_r("앞 "), _wrap("w:smartTag", _r("감싼"), attributes='w:element="x"')),
        ["앞 감싼"],
    ),
    "dir": (_p(_r("앞 "), _wrap("w:dir", _r("감싼"), attributes='w:val="rtl"')), ["앞 감싼"]),
    "bdo": (_p(_r("앞 "), _wrap("w:bdo", _r("감싼"), attributes='w:val="rtl"')), ["앞 감싼"]),
    "customXml": (
        _wrap("w:customXml", _p(_r("감싼 글")), attributes='w:element="x"'),
        ["감싼 글"],
    ),
    "겹쳐 감싼 본문과 글": (
        _sdt(
            _wrap(
                "w:customXml",
                _sdt(
                    _p(
                        _wrap(
                            "w:ins", _sdt(_wrap("w:smartTag", _r("깊은 글"))), attributes=_REVISION
                        )
                    )
                ),
                attributes='w:element="x"',
            )
        ),
        ["깊은 글"],
    ),
    "겹쳐 감싼 행과 칸": (
        _tbl(_sdt(_sdt(_tr(_sdt(_wrap("w:customXml", _cell("깊은 칸"))), _cell("옆")))), columns=2),
        ["깊은 칸 | 옆"],
    ),
}


@pytest.mark.parametrize(("fragment", "expected"), _WRAPPED.values(), ids=_WRAPPED.keys())
def test_감싸는_요소_안의_글을_읽는다(fragment: str, expected: list[str]) -> None:
    assert _texts(fragment) == expected


def test_감싼_문단과_표는_문서_차례대로_순번을_받는다() -> None:
    fragment = (
        _p(_r("앞 문단"))
        + _sdt(_p(_r("감싼 문단")), _tbl(_tr(_cell("감싼 표"))))
        + _p(_r("뒤 문단"))
    )

    blocks = DocxParser().parse(_body_docx(fragment), DOCX_MIME, LIMITS)

    assert [(block.ordinal, block.text) for block in blocks] == [
        (0, "앞 문단"),
        (1, "감싼 문단"),
        (2, "감싼 표"),
        (3, "뒤 문단"),
    ]


def test_콘텐츠_컨트롤에_감싼_제목_스타일_문단은_수준이_있는_제목_블록이_된다() -> None:
    heading = '<w:pPr><w:pStyle w:val="Heading2"/></w:pPr>'
    fragment = _sdt(_p(heading, _r("감싼 제목")))

    (block,) = DocxParser().parse(_body_docx(fragment), DOCX_MIME, LIMITS)

    assert (block.kind, block.level, block.text) == (BlockKind.HEADING, 2, "감싼 제목")


_MERGES = {
    "시작 칸은 밖, 이어받는 칸은 감싼 행 안": (
        _tbl(
            _tr(_restart("합침"), _cell("가")),
            _sdt(_tr(_continue(), _cell("나"))),
            columns=2,
        ),
        "합침 | 가\n합침 | 나",
    ),
    "시작 칸은 감싼 행 안, 이어받는 칸은 밖": (
        _tbl(
            _tr(_cell("위"), _cell("머리")),
            _sdt(_tr(_restart("합침"), _cell("가"))),
            _tr(_continue(), _cell("나")),
            columns=2,
        ),
        "위 | 머리\n합침 | 가\n합침 | 나",
    ),
    "감싼 첫 행에서 시작": (
        _tbl(_sdt(_tr(_restart("합침"))), _tr(_continue())),
        "합침\n합침",
    ),
    "시작 칸을 감쌈, 두 열": (
        _tbl(_tr(_sdt(_restart("합침")), _cell("B")), _tr(_continue(), _cell("C")), columns=2),
        "합침 | B\n합침 | C",
    ),
    "시작 칸을 감쌈, 세 열": (
        _tbl(
            _tr(_cell("x"), _sdt(_restart("합침")), _cell("B")),
            _tr(_cell("y"), _continue(), _cell("C")),
            columns=3,
        ),
        "x | 합침 | B\ny | 합침 | C",
    ),
    "합침과 상관없는 왼쪽 칸을 감쌈, 두 열": (
        _tbl(_tr(_sdt(_cell("x")), _restart("합침")), _tr(_cell("y"), _continue()), columns=2),
        "x | 합침\ny | 합침",
    ),
    "합침과 상관없는 왼쪽 칸을 감쌈, 세 열": (
        _tbl(
            _tr(_sdt(_cell("x")), _restart("합침"), _cell("N")),
            _tr(_cell("y"), _continue(), _cell("z")),
            columns=3,
        ),
        "x | 합침 | N\ny | 합침 | z",
    ),
}


@pytest.mark.parametrize(("fragment", "expected"), _MERGES.values(), ids=_MERGES.keys())
def test_감싼_행이나_칸이_섞여도_세로로_합친_칸은_시작_칸의_글을_행마다_적는다(
    fragment: str, expected: str
) -> None:
    assert _texts(fragment) == [expected]


_HIDDEN = {
    "지운 글": (
        _p(
            _r("앞"),
            _wrap("w:del", "<w:r><w:delText>지운</w:delText></w:r>", attributes=_REVISION),
        ),
        ["앞"],
    ),
    "옮겨 간 원래 자리": (
        _p(_r("앞"), _wrap("w:moveFrom", _r("옮긴"), attributes=_REVISION)),
        ["앞"],
    ),
    "옮겨 간 원래 자리 안의 컨트롤": (
        _p(_r("앞"), _wrap("w:moveFrom", _sdt(_r("옮긴")), attributes=_REVISION)),
        ["앞"],
    ),
    "콘텐츠 컨트롤로 감싼 목차": (
        _sdt(_p(_r("목차")), _p(_r("제1장 총칙 3")), properties=_TOC) + _p(_r("본문")),
        ["본문"],
    ),
    "채우지 않은 컨트롤의 문단": (
        _sdt(_p(_r("여기에 입력")), properties=_PLACEHOLDER) + _p(_r("본문")),
        ["본문"],
    ),
    "채우지 않은 컨트롤의 글": (
        _p(_r("성명: "), _sdt(_r("여기에 입력"), properties=_PLACEHOLDER)),
        ["성명:"],
    ),
    "채우지 않은 컨트롤이 칸을 감쌈": (
        _tbl(
            _tr(_cell("성명"), _sdt(_cell("여기에 입력"), properties=_PLACEHOLDER), _cell("끝")),
            columns=3,
        ),
        ["성명 |  | 끝"],
    ),
    "채우지 않은 컨트롤이 행을 감쌈": (
        _tbl(
            _tr(_cell("머리")),
            _sdt(_tr(_cell("여기에 입력")), properties=_PLACEHOLDER),
            _tr(_cell("꼬리")),
        ),
        ["머리\n꼬리"],
    ),
    "안내 글 표지가 꺼진 컨트롤": (
        _sdt(_p(_r("채운 값")), properties='<w:showingPlcHdr w:val="false"/>'),
        ["채운 값"],
    ),
    "목차가 아닌 갤러리 컨트롤은 싣는다": (
        _sdt(
            _p(_r("표지 제목")),
            properties='<w:docPartObj><w:docPartGallery w:val="Cover Pages"/></w:docPartObj>',
        ),
        ["표지 제목"],
    ),
    "컨트롤 없이 필드로만 만든 목차는 싣는다": (
        _p(
            '<w:r><w:fldChar w:fldCharType="begin"/></w:r>',
            "<w:r><w:instrText>TOC</w:instrText></w:r>",
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>',
            _r("제1장 총칙 3"),
            '<w:r><w:fldChar w:fldCharType="end"/></w:r>',
        ),
        ["제1장 총칙 3"],
    ),
}


@pytest.mark.parametrize(("fragment", "expected"), _HIDDEN.values(), ids=_HIDDEN.keys())
def test_지운_글과_목차_컨트롤과_안내_글만_뺀다(fragment: str, expected: list[str]) -> None:
    assert _texts(fragment) == expected


_BROKEN = {
    "컨트롤이 감싼 표의 첫 행이 이어받는 칸": (
        _sdt(_tbl(_tr(_continue("위")), _tr(_cell("아래")))),
        ["위\n아래"],
    ),
    "감싼 행이 없는 열을 이어받음": (
        _tbl(_tr(_cell("머리")), _sdt(_tr(_cell("가"), _continue("남음"))), columns=2),
        ["머리\n가 | 남음"],
    ),
    "감싼 표의 합침 칸 수가 숫자가 아님": (
        _sdt(_tbl(_tr(_tc(_p(_r("값")), properties='<w:gridSpan w:val="둘"/>')))),
        ["값"],
    ),
    "감싼 표의 합침 칸 수에 값이 없음": (
        _sdt(_tbl(_tr(_tc(_p(_r("값")), properties="<w:gridSpan/>")))),
        ["값"],
    ),
    "감싼 문단의 스타일 표시에 값이 없음": (
        _sdt(_p("<w:pPr><w:pStyle/></w:pPr>", _r("값"))),
        ["값"],
    ),
    "감싼 문단의 스타일 이름에 따옴표": (
        _sdt(_p('<w:pPr><w:pStyle w:val="a&quot;b"/></w:pPr>', _r("값"))),
        ["값"],
    ),
    "컨트롤이 감싼 안쪽 표의 합침이 깨짐": (
        _tbl(_tr(_tc(_p(_r("바깥")), _sdt(_tbl(_tr(_continue("안쪽")))), "<w:p/>"))),
        ["바깥 안쪽"],
    ),
    "컨트롤이 감싼 표의 합침이 풀지 못할 만큼 긺": (
        _sdt(_tbl(_tr(_restart("긴")), *[_tr(_continue()) for _ in range(1200)])),
        ["긴"],
    ),
}


@pytest.mark.parametrize(("fragment", "expected"), _BROKEN.values(), ids=_BROKEN.keys())
def test_감싼_곳이_깨졌어도_문서가_실패하지_않고_글을_읽는다(
    fragment: str, expected: list[str]
) -> None:
    assert _texts(fragment) == expected


def test_감싸지_않는_추적_표시만_있는_문서는_전과_같이_읽는다() -> None:
    mark = f"<w:pPr><w:rPr><w:ins {_REVISION}/></w:rPr></w:pPr>"
    broken = _tbl(_tr(_continue("안쪽")))
    fragment = _p(mark, _r("앞")) + _tbl(_tr(_tc(_p(_r("바깥")), broken, "<w:p/>")))

    assert _texts(fragment) == ["앞", "바깥"]


# 덧말(`w:ruby`)과 호환 대체 블록(`mc:AlternateContent`)도 본문 XML에 직접 적는다(core 22).

_SYMEX = "http://schemas.microsoft.com/office/word/2015/wordml/symex"


def _ruby_element(base: str, guide: str = "덧말") -> str:
    """덧말 요소. `base`는 `w:rubyBase` 안의 XML이다."""
    return f"<w:ruby><w:rubyPr/><w:rt>{_r(guide)}</w:rt><w:rubyBase>{base}</w:rubyBase></w:ruby>"


def _ruby(base: str, guide: str = "덧말") -> str:
    return f"<w:r>{_ruby_element(base, guide)}</w:r>"


def _choice(*inner: str, requires: str = "w14") -> str:
    return f'<mc:Choice Requires="{requires}">{"".join(inner)}</mc:Choice>'


def _fallback(*inner: str) -> str:
    return f"<mc:Fallback>{''.join(inner)}</mc:Fallback>"


def _alternate(*branches: str) -> str:
    return f"<mc:AlternateContent>{''.join(branches)}</mc:AlternateContent>"


_RUBY = {
    "본말만 문서 차례대로": (
        _p(_r("앞 "), _ruby(_r("韓"), "한"), _r(" 뒤")),
        ["앞 韓 뒤"],
    ),
    "본말이 여러 글": (_p(_ruby(_r("大韓") + _r("民國"), "대한민국")), ["大韓民國"]),
    "한 글 안에서 앞뒤 글 사이": (
        _p(
            "<w:r><w:t>앞</w:t>"
            + _ruby_element("<w:r><w:rPr><w:b/></w:rPr><w:t>韓</w:t></w:r>")
            + "<w:t>뒤</w:t></w:r>"
        ),
        ["앞韓뒤"],
    ),
    "하이퍼링크 안": (
        _p(_r("앞 "), _wrap("w:hyperlink", _ruby(_r("韓")), attributes='w:anchor="x"')),
        ["앞 韓"],
    ),
    "칸 안": (_tbl(_tr(_tc(_p(_ruby(_r("韓")))))), ["韓"]),
    "본말 안의 넣은 글은 싣고 지운 글은 뺀다": (
        _p(
            _ruby(
                _wrap("w:ins", _r("넣은"), attributes=_REVISION)
                + _wrap("w:del", "<w:r><w:delText>지운</w:delText></w:r>", attributes=_REVISION)
            )
        ),
        ["넣은"],
    ),
    "감싼 컨트롤 안": (_sdt(_p(_ruby(_r("韓")))), ["韓"]),
    "채우지 않은 컨트롤 안은 싣지 않는다": (
        _p(_r("성명: "), _sdt(_ruby(_r("韓")), properties=_PLACEHOLDER)),
        ["성명:"],
    ),
}


@pytest.mark.parametrize(("fragment", "expected"), _RUBY.values(), ids=_RUBY.keys())
def test_덧말을_단_낱말의_본말을_읽고_덧말은_싣지_않는다(
    fragment: str, expected: list[str]
) -> None:
    assert _texts(fragment) == expected


def _emoji() -> str:
    """새 갈래에는 글자 코드만, 옛 갈래에는 실제 글자가 있는 이모지 블록."""
    symbol = f'<w16se:symEx xmlns:w16se="{_SYMEX}" w16se:font="x" w16se:char="1F60A"/>'
    choice = f'<mc:Choice xmlns:w16se="{_SYMEX}" Requires="w16se">{symbol}</mc:Choice>'
    return _alternate(choice, _fallback("<w:t>\U0001f60a</w:t>"))


_ALTERNATE = {
    "글 안의 옛 갈래": (_p(_r("웃음 "), f"<w:r>{_emoji()}</w:r>"), ["웃음 \U0001f60a"]),
    "문단 안": (
        _p(_r("앞 "), _alternate(_choice(_r("새")), _fallback(_r("옛"))), _r(" 뒤")),
        ["앞 옛 뒤"],
    ),
    "본문": (
        _alternate(_choice(_p(_r("새 문단"))), _fallback(_p(_r("옛 문단")))),
        ["옛 문단"],
    ),
    "표의 행": (
        _tbl(
            _tr(_cell("머리")),
            _alternate(_choice(_tr(_cell("새"))), _fallback(_tr(_cell("옛")))),
        ),
        ["머리\n옛"],
    ),
    "옛 갈래가 없으면 첫 새 갈래": (
        _p(_alternate(_choice(_r("첫째")), _choice(_r("둘째"), requires="wps"))),
        ["첫째"],
    ),
    "옛 갈래가 비었으면 첫 새 갈래": (
        _p(_alternate(_choice(_r("새")), "<mc:Fallback/>")),
        ["새"],
    ),
    "옛 갈래에 빈 글과 주석뿐이면 첫 새 갈래": (
        _p(_alternate(_choice(_r("새")), _fallback("<!-- 주석 -->", "<w:r><w:rPr/></w:r>"))),
        ["새"],
    ),
    "옛 갈래 안에 다시 있는 대체 블록": (
        _p(
            _alternate(
                _choice(_r("새")),
                _fallback(_alternate(_choice(_r("안 새")), _fallback(_r("안 옛")))),
            )
        ),
        ["안 옛"],
    ),
    "옛 갈래 안의 컨트롤": (
        _p(_alternate(_choice(_r("새")), _fallback(_sdt(_r("옛"))))),
        ["옛"],
    ),
    "옛 갈래 안의 덧말": (
        _p(_alternate(_choice(_r("새")), _fallback(_ruby(_r("韓"))))),
        ["韓"],
    ),
    "글상자는 읽지 않는다": (
        _p(
            _r("본문"),
            "<w:r>"
            + _alternate(
                _choice("<w:drawing/>", requires="wps"),
                _fallback("<w:pict><w:txbxContent>" + _p(_r("상자")) + "</w:txbxContent></w:pict>"),
            )
            + "</w:r>",
        ),
        ["본문"],
    ),
    "옮겨 간 원래 자리 안은 싣지 않는다": (
        _p(
            _r("앞"),
            _wrap("w:moveFrom", _alternate(_fallback(_r("옮긴"))), attributes=_REVISION),
        ),
        ["앞"],
    ),
}


@pytest.mark.parametrize(("fragment", "expected"), _ALTERNATE.values(), ids=_ALTERNATE.keys())
def test_대체_블록_안의_글은_한_벌만_읽는다(fragment: str, expected: list[str]) -> None:
    assert _texts(fragment) == expected


_BROKEN_NEWLY_READ = {
    "본말이 없는 덧말": (_p(_r("값"), "<w:r><w:ruby/></w:r>"), ["값"]),
    "덧말만 든 문단의 스타일 표시에 값이 없음": (
        _p(_r("값")) + _p("<w:pPr><w:pStyle/></w:pPr>", _ruby(_r("韓"))),
        ["값", "韓"],
    ),
    "덧말만 든 문단의 스타일 이름에 따옴표": (
        _p(_r("값")) + _p('<w:pPr><w:pStyle w:val="a&quot;b"/></w:pPr>', _ruby(_r("韓"))),
        ["값", "韓"],
    ),
    "글 밖의 덧말": (_p(_r("값"), _ruby_element(_r("韓"))), ["값"]),
    "아무 갈래도 없는 대체 블록": (_p(_r("값"), _alternate()), ["값"]),
    "옛 갈래 문단의 스타일 표시에 값이 없음": (
        _alternate(_fallback(_p("<w:pPr><w:pStyle/></w:pPr>", _r("값")))),
        ["값"],
    ),
    "옛 갈래 표의 합침 칸 수가 숫자가 아님": (
        _alternate(_fallback(_tbl(_tr(_tc(_p(_r("값")), properties='<w:gridSpan w:val="둘"/>'))))),
        ["값"],
    ),
}


@pytest.mark.parametrize(
    ("fragment", "expected"), _BROKEN_NEWLY_READ.values(), ids=_BROKEN_NEWLY_READ.keys()
)
def test_전에는_읽지_않던_곳이_깨졌어도_문서가_실패하지_않는다(
    fragment: str, expected: list[str]
) -> None:
    assert _texts(fragment) == expected


_WRAPPED_ONLY_IN_DROPPED_BRANCH = {
    "바깥 표의 첫 행이 이어받는 칸": (_tbl(_tr(_continue("위"))), ["앞", "위"]),
    "칸 안 표의 합침이 깨짐": (
        _tbl(_tr(_tc(_p(_r("바깥")), _tbl(_tr(_continue("안쪽"))), "<w:p/>"))),
        ["앞", "바깥 안쪽"],
    ),
}


@pytest.mark.parametrize(
    ("table", "expected"),
    _WRAPPED_ONLY_IN_DROPPED_BRANCH.values(),
    ids=_WRAPPED_ONLY_IN_DROPPED_BRANCH.keys(),
)
def test_감싼_것이_버리는_갈래에만_있어도_깨진_표를_전과_같이_읽는다(
    table: str, expected: list[str]
) -> None:
    dropped = _alternate(_choice(_sdt(_r("새")), requires="wps"), _fallback("<w:pict/>"))
    assert _texts(_p(_r("앞"), f"<w:r>{dropped}</w:r>") + table) == expected


_NOTHING_REVEALED = {
    "덧말만": (_ruby(_r("韓")), ["韓", "바깥"]),
    "그림만 올리는 대체 블록": (
        "<w:r>"
        + _alternate(_choice("<w:drawing/>", requires="wps"), _fallback("<w:pict/>"))
        + "</w:r>"
        + _r("앞"),
        ["앞", "바깥"],
    ),
    "그림만 든 글을 올리는 대체 블록": (
        _alternate(
            _choice("<w:r><w:drawing/></w:r>", requires="wps"),
            _fallback("<w:r><w:rPr/><w:pict/></w:r>"),
        )
        + _r("앞"),
        ["앞", "바깥"],
    ),
    "버리는 새 갈래 안에 겹친 대체 블록": (
        "<w:r>"
        + _alternate(
            _choice(_alternate(_fallback("<w:t>안</w:t>")), requires="wps"),
            _fallback("<w:pict/>"),
        )
        + "</w:r>"
        + _r("앞"),
        ["앞", "바깥"],
    ),
    "읽지 않는 글상자 안에 겹친 대체 블록": (
        "<w:r>"
        + _alternate(
            _choice("<w:drawing/>", requires="wps"),
            _fallback(
                "<w:pict><w:txbxContent>"
                + _p(_alternate(_fallback(_r("상자"))))
                + "</w:txbxContent></w:pict>"
            ),
        )
        + "</w:r>"
        + _r("앞"),
        ["앞", "바깥"],
    ),
    "주석과 그림만 올리는 대체 블록": (
        "<w:r>"
        + _alternate(
            _choice("<!-- 주석 --><w:drawing/>", requires="wps"), _fallback("<!-- 주석 -->")
        )
        + "</w:r>"
        + _r("앞"),
        ["앞", "바깥"],
    ),
    "그림만 올리는 겹친 대체 블록": (
        "<w:r>" + _alternate(_fallback(_alternate(_fallback("<w:pict/>")))) + "</w:r>" + _r("앞"),
        ["앞", "바깥"],
    ),
    "글 안에 겹친 대체 블록이 그림만 올림": (
        _alternate(_fallback("<w:r>" + _alternate(_fallback("<w:pict/>")) + "</w:r>")) + _r("앞"),
        ["앞", "바깥"],
    ),
    "옮겨 간 원래 자리 안의 대체 블록": (
        _wrap("w:moveFrom", _alternate(_fallback(_r("옮긴"))), attributes=_REVISION) + _r("앞"),
        ["앞", "바깥"],
    ),
    "지운 글 안의 대체 블록": (
        _wrap(
            "w:del",
            _alternate(_fallback("<w:r><w:delText>지운</w:delText></w:r>")),
            attributes=_REVISION,
        )
        + _r("앞"),
        ["앞", "바깥"],
    ),
    "덧말 안의 대체 블록": (
        "<w:r><w:ruby><w:rt><w:r>"
        + _alternate(_fallback("<w:t>음</w:t>"))
        + "</w:r></w:rt><w:rubyBase>"
        + _r("韓")
        + "</w:rubyBase></w:ruby></w:r>"
        + _r("앞"),
        ["韓앞", "바깥"],
    ),
}


@pytest.mark.parametrize(
    ("first", "expected"), _NOTHING_REVEALED.values(), ids=_NOTHING_REVEALED.keys()
)
def test_전에_읽지_않던_표를_드러내지_않는_문서는_깨진_표를_전과_같이_읽는다(
    first: str, expected: list[str]
) -> None:
    broken = _tbl(_tr(_continue("안쪽")))
    fragment = _p(first) + _tbl(_tr(_tc(_p(_r("바깥")), broken, "<w:p/>")))

    assert _texts(fragment) == expected


@pytest.mark.parametrize("value", ["5000000", "+5000000", "5_000_000", "５００００００"])
def test_감싼_표의_칸_수_표시가_터무니없이_커도_메모리를_부풀리지_않는다(value: str) -> None:
    span = f'<w:gridSpan w:val="{value}"/>'
    data = _body_docx(_sdt(_tbl(_tr(_tc(_p(_r("값")), properties=span)))))

    tracemalloc.start()
    try:
        blocks = DocxParser().parse(data, DOCX_MIME, LIMITS)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert [block.text for block in blocks] == ["값"]
    assert peak < 20_000_000
