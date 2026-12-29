"""DOCX 파서(python-docx). 내장 파서 셋의 하나이고 entry point 그룹 `rag_engine.parsers`에 등록한다.

제목 스타일(`Heading N`)은 수준이 있는 제목 블록, 그 밖의 문단은 문단 블록, 표는 행마다 한 줄이고
칸을 ` | `로 잇는 표 블록이다. 쪽 번호는 없다(DOCX는 쪽을 렌더링해야 알 수 있다). 빈 문단은
건너뛴다. 가로로 합쳐진 칸은 한 번만 적고, 세로로 합쳐진 칸은 행마다 같은 글을 적는다. 칸 안에 다시
든 표의 글은 그 칸의 글에 빈칸으로 이어 넣고, 그 칸은 한 줄로 접는다. 콘텐츠 컨트롤처럼 감싸기만
하는 요소(`_WRAPPERS`)는 읽기 전에 벗긴다. 덧말을 단 낱말은 본말만 싣고, 호환 대체 블록
(`mc:AlternateContent`)은 한 갈래만 읽는다(`_choose_branch`). 지운 글, 옮겨 간 원래 자리의 글,
콘텐츠 컨트롤로 감싼 목차, 채우지 않은 컨트롤의 안내 글, 글상자의 글은 싣지 않는다.
파서는 자식 프로세스에서 돌므로 상태를 들지 않는다.
"""

import io
import re
from collections.abc import Iterator, Sequence
from typing import Final, Protocol

from docx import Document
from docx.blkcntnr import BlockItemContainer
from docx.document import Document as DocxDocument
from docx.oxml.exceptions import InvalidXmlError
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from rag_engine.domain.entities import Block, BlockKind
from rag_engine.domain.media_types import DOCX_MIME
from rag_engine.domain.parsing import PARSER_INTERFACE_VERSION, ParserLimits

_HEADING_STYLE: Final = re.compile(r"^Heading (\d)$")
_CELL_SEPARATOR: Final = " | "
# 글, 문단, 표, 행, 칸을 감싸기만 하는 요소. python-docx는 바로 아래의 것만 내줘서 그 안의 글이
# 빠진다. 지운 글(`w:del`)과 옮겨 간 원래 자리(`w:moveFrom`)는 벗기지 않는다.
_WRAPPERS: Final = (
    "w:sdt",
    "w:ins",
    "w:moveTo",
    "w:fldSimple",
    "w:smartTag",
    "w:dir",
    "w:bdo",
    "w:customXml",
)
# 자식이 없는 것은 아무것도 감싸지 않는 추적 표시(행이나 문단 기호의 `w:ins`)라 그대로 둔다.
_FIND_WRAPPERS: Final = " | ".join(f"./w:body//{tag}[*]" for tag in _WRAPPERS)
# 이보다 큰 합침 칸 수는 깨진 것으로 본다. python-docx는 칸 수만큼 칸을 늘어놓는다.
_MAX_GRID_SPAN: Final = 1000
# 읽으면 실패하는 문단 스타일 표시. 값이 없거나 이름에 따옴표가 든 것이다(python-docx가 XPath에
# 그대로 끼워 넣는다).
_FIND_BROKEN_STYLES: Final = "./w:body//w:pStyle[not(@w:val) or contains(@w:val, '\"')]"
# 덧말은 글(`w:r`) 안에 있다. 그 밖의 자리에 있는 것은 깨진 것이라 두고, 그 안의 글은 읽히지 않는다.
_FIND_RUBIES: Final = "./w:body//w:r/w:ruby"
# 호환 대체 블록의 이름공간. python-docx의 `nsmap`에 `mc`가 없어 XPath에서는 주소로 가리고, 자식을
# 찾을 때는 Clark 표기(`{주소}이름`)를 쓴다.
_MC_URI: Final = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_MC: Final = f"{{{_MC_URI}}}"
_FIND_ALTERNATES: Final = (
    f"./w:body//*[local-name()='AlternateContent' and namespace-uri()='{_MC_URI}']"
)
# 글을 읽지 않는 그림 요소. 도형과 글상자의 대체 블록은 이것만 올려 드러나는 글이 없다.
_GRAPHICS: Final = frozenset({qn("w:drawing"), qn("w:pict"), qn("w:object")})
# 이 안의 글은 읽지 않는다. 그림(글상자), 지운 글, 옮겨 간 원래 자리, 덧말이다.
_UNREAD: Final = _GRAPHICS | {qn("w:del"), qn("w:moveFrom"), qn("w:rt")}
# 켜고 끄는 요소의 `w:val`이 이 값이면 꺼진 것이다.
_OFF: Final = frozenset({"false", "0", "off"})
# 자동 목차 컨트롤의 갤러리 이름.
_TOC_GALLERY: Final = "Table of Contents"


class _XmlElement(Protocol):
    """python-docx의 XML 요소에서 글을 읽는 자리로 옮기는 데 쓰는 것. lxml에는 타입이 없어 여기서
    적는다. `w:` 접두를 아는 `xpath`는 python-docx가 등록한 요소에만 있어, 등록하지 않은
    요소(`w:sdt` 등)에서는 부르지 않는다."""

    @property
    def tag(self) -> str: ...
    def __iter__(self) -> Iterator["_XmlElement"]: ...
    def xpath(self, xpath_str: str) -> list["_XmlElement"]: ...
    def find(self, path: str) -> "_XmlElement | None": ...
    def iter(self, tag: str) -> Iterator["_XmlElement"]: ...
    def iterchildren(self, tag: str) -> Iterator["_XmlElement"]: ...
    def get(self, key: str) -> str | None: ...
    def getparent(self) -> "_XmlElement | None": ...
    def addprevious(self, element: "_XmlElement") -> None: ...
    def remove(self, element: "_XmlElement") -> None: ...
    def clear(self) -> None: ...


class DocxParser:
    @property
    def interface_version(self) -> str:
        return PARSER_INTERFACE_VERSION

    @property
    def mime_types(self) -> Sequence[str]:
        return (DOCX_MIME,)

    def parse(self, data: bytes, mime: str, limits: ParserLimits) -> Sequence[Block]:
        document = _open_document(data)
        blocks: list[Block] = []
        for item in document.iter_inner_content():
            block = _table_block(item, len(blocks)) if isinstance(item, Table) else None
            if isinstance(item, Paragraph):
                block = _paragraph_block(item, len(blocks))
            if block is not None:
                blocks.append(block)
        return blocks


def _open_document(data: bytes) -> DocxDocument:
    """문서를 열고 python-docx가 읽지 않는 자리의 글을 읽는 자리로 옮긴다. 호환 대체 블록은 한
    갈래만 남기고, 감싸는 요소는 벗겨 안의 내용을 그 자리에 올리고, 덧말을 단 본말은 덧말을 달기
    전의 글처럼 둔다. 그러면 감싼 문단, 표, 행, 칸, 글이 python-docx에 보통 것으로 보이고 세로
    합침도 감싼 경계를 넘어 풀린다. 셋 다 없는 문서는 바뀌는 것이 없다."""
    document = Document(io.BytesIO(data))
    root: _XmlElement = document.element
    # 갈래를 버리기 전에 센다. 감싼 요소가 버리는 갈래에만 있는 문서도 전에는 깨진 표시를 지웠다.
    wrapped = bool(root.xpath(_FIND_WRAPPERS))
    # 버릴 갈래의 것을 뒤 단계가 다루지 않게 대체 블록부터 고른다. 셋 다 문서 차례라 바깥 것을 먼저
    # 다루고, 겹친 안쪽 것은 올라온 자리에서 마저 다룬다.
    revealed = [_choose_branch(alternate) for alternate in root.xpath(_FIND_ALTERNATES)]
    for wrapper in root.xpath(_FIND_WRAPPERS):
        _unwrap(wrapper)
    rubies = root.xpath(_FIND_RUBIES)
    for ruby in rubies:
        _lift_base(ruby)
    # 옮기면 전에는 읽지 않던 깨진 것이 보이는데, 그대로 두면 전에 읽히던 문서가 통째로 실패한다.
    if any(revealed) or wrapped:
        _drop_broken_marks(document)
    elif rubies:
        # 본말을 올리면 빈 문단이던 것에 글이 생겨 그 문단의 스타일을 읽는다. 표는 전과 같이 읽는다.
        _drop_broken_styles(document)
    return document


def _choose_branch(alternate: _XmlElement) -> bool:
    """호환 대체 블록을 한 갈래의 내용으로 바꾼다. `mc:Fallback`은 새 갈래(`mc:Choice`)의 확장을
    모르는 읽기 프로그램 몫이고 이 파서는 확장을 모르므로 그것을 읽는다. `mc:Fallback`이 없거나
    비었으면(주석과 속성만 든 글뿐이어도) 글을 잃지 않게 첫 `mc:Choice`를 읽는다. 읽는 자리에
    그림이 아닌 것을 올렸으면 참이다."""
    branch = alternate.find(f"{_MC}Fallback")
    if branch is None or all(_is_blank(child) for child in branch.iterchildren("*")):
        branch = alternate.find(f"{_MC}Choice")
    # `"*"`는 요소만 낸다. 주석까지 올리면 그것을 그림이 아닌 것으로 센다.
    children = [] if branch is None else list(branch.iterchildren("*"))
    read = _is_read(alternate)
    _replace(alternate, children)
    return read and not all(_is_graphic(child) for child in children)


def _is_read(element: _XmlElement) -> bool:
    """`element`가 `_UNREAD` 밖에 있고 본문에 닿는지. 먼저 버린 갈래에 있던 것은 본문에 닿지
    않는다. 속성 요소 안처럼 글이 없는 다른 자리까지 가리지는 않는다."""
    node: _XmlElement | None = element
    while node is not None and node.tag not in _UNREAD:
        if node.tag == qn("w:body"):
            return True
        node = node.getparent()
    return False


def _is_blank(element: _XmlElement) -> bool:
    """속성(`w:rPr`)만 든 글(`w:r`)인지."""
    return element.tag == qn("w:r") and all(
        child.tag == qn("w:rPr") for child in element.iterchildren("*")
    )


def _is_graphic(element: _XmlElement) -> bool:
    """그림이거나 그림만 든 글(`w:r`)인지. 겹친 대체 블록은 제 차례에 따로 재므로 여기서는 그림처럼
    친다."""
    if element.tag == qn("w:r"):
        return all(
            child.tag == qn("w:rPr") or _is_graphic(child) for child in element.iterchildren("*")
        )
    return element.tag in _GRAPHICS or element.tag == f"{_MC}AlternateContent"


def _lift_base(ruby: _XmlElement) -> None:
    """덧말 요소를 본말(`w:rubyBase`)의 글 내용으로 바꾼다. 덧말(`w:rt`)은 싣지 않는다. 함께
    실으면 덧말이 본말 사이에 끼어 본말로 찾기 어려워진다."""
    base = ruby.find(qn("w:rubyBase"))
    runs = [] if base is None else [run for run in base if run.tag == qn("w:r")]
    _replace(ruby, [child for run in runs for child in run if child.tag != qn("w:rPr")])


def _replace(element: _XmlElement, children: list[_XmlElement]) -> None:
    """`element` 자리에 `children`을 올리고 `element`를 뺀다."""
    parent = element.getparent()
    if parent is None:
        return
    for child in children:
        element.addprevious(child)
    parent.remove(element)


def _unwrap(wrapper: _XmlElement) -> None:
    if _is_omitted(wrapper):
        # 글만 비운다. 칸까지 빼면 뒤 칸이 앞으로 밀려 읽힌다.
        for run in list(wrapper.iter(qn("w:r"))):
            run.clear()
    content = wrapper.find(qn("w:sdtContent")) if wrapper.tag == qn("w:sdt") else wrapper
    _replace(wrapper, [] if content is None else list(content))


def _is_omitted(wrapper: _XmlElement) -> bool:
    """글을 싣지 않는 콘텐츠 컨트롤인가. 채우지 않아 안내 글을 보이는 것과, 본문의 제목을 되풀이하는
    자동 목차다."""
    properties = wrapper.find(qn("w:sdtPr"))
    if properties is None:
        return False
    placeholder = properties.find(qn("w:showingPlcHdr"))
    if placeholder is not None and placeholder.get(qn("w:val")) not in _OFF:
        return True
    gallery = properties.find(f"{qn('w:docPartObj')}/{qn('w:docPartGallery')}")
    return gallery is not None and gallery.get(qn("w:val")) == _TOC_GALLERY


def _drop_broken_styles(document: DocxDocument) -> None:
    """읽으면 실패하는 문단 스타일 표시를 지운다. 지운 문단은 기본 스타일로 읽힌다."""
    for mark in document.element.xpath(_FIND_BROKEN_STYLES):
        mark.getparent().remove(mark)


def _drop_broken_marks(document: DocxDocument) -> None:
    """읽다가 실패하게 하는 깨진 표시를 지운다. 깨진 스타일 표시를 지우고, 합침을 풀 수 없는 표는
    합침 표시를 지워 칸마다 제 글을 읽는다."""
    _drop_broken_styles(document)
    for mark in document.element.xpath("./w:body//w:gridSpan"):
        if _is_huge_span(mark.get(qn("w:val"))):
            mark.getparent().remove(mark)
    for table in document.element.xpath("./w:body//w:tbl"):
        if _rows_resolve(Table(table, document)):
            continue
        for mark in table.xpath("./w:tr/w:tc/w:tcPr/*[self::w:vMerge or self::w:gridSpan]"):
            mark.getparent().remove(mark)


def _is_huge_span(value: str | None) -> bool:
    """터무니없이 큰 합침 칸 수인가. python-docx가 읽는 방법(`int()`)으로 읽는다. XPath의 수 비교는
    `+5000000`, `5_000_000`, 전각 숫자를 수로 읽지 않는다."""
    try:
        return value is not None and int(value) > _MAX_GRID_SPAN
    except ValueError:
        return False


def _rows_resolve(table: Table) -> bool:
    """행마다 칸을 낼 수 있는가. 세로 합침이 위 칸을 찾지 못하거나, 재귀 한도를 넘게 길거나, 합침 칸
    수에 값이 없거나 숫자가 아니면 낼 수 없다."""
    try:
        for row in table.rows:
            _ = row.cells
    except (ValueError, RecursionError, InvalidXmlError):
        return False
    return True


def _paragraph_block(paragraph: Paragraph, ordinal: int) -> Block | None:
    text = paragraph.text.strip()
    if not text:
        return None
    style = paragraph.style
    heading = None if style is None else _HEADING_STYLE.match(style.name or "")
    if heading is None:
        return Block(BlockKind.PARAGRAPH, text, level=None, page=None, ordinal=ordinal)
    return Block(BlockKind.HEADING, text, level=max(int(heading[1]), 1), page=None, ordinal=ordinal)


def _table_block(table: Table, ordinal: int) -> Block | None:
    lines: list[str] = []
    for texts in _row_texts(table):
        line = _CELL_SEPARATOR.join(texts)
        if line.strip(" |"):
            lines.append(line)
    if not lines:
        return None
    return Block(BlockKind.TABLE, "\n".join(lines), level=None, page=None, ordinal=ordinal)


def _row_texts(table: Table) -> Iterator[list[str]]:
    """행마다 칸의 글."""
    for row in table.rows:
        # 가로로 합쳐진 칸은 `cells`가 칸마다 같은 칸을 되풀이해 내므로 이어 오는 같은 칸은
        # 건너뛴다.
        texts: list[str] = []
        previous = None
        for cell in row.cells:
            if cell != previous:
                texts.append(_nested_cell_text(cell) if cell.tables else cell.text.strip())
            previous = cell
        yield texts


def _nested_cell_text(cell: BlockItemContainer) -> str:
    """안쪽 표가 든 칸의 글. 문단과 표를 문서 차례대로 읽고 빈칸 하나로 접는다. 줄바꿈으로 이으면
    바깥 표의 행이 나뉘어 보인다. `cell.text`는 칸의 바로 아래 문단만 이어서 안쪽 표의 글이
    빠진다."""
    pieces: list[str] = []
    for item in cell.iter_inner_content():
        if isinstance(item, Paragraph):
            pieces.append(item.text)
        else:
            # python-docx는 `row.cells`에서 세로 합침을 위 칸으로 거슬러 풀어서, 합침이 깨졌거나
            # 아주 길면 실패한다. 안쪽 표를 읽지 않던 때는 읽히던 문서라 그 표만 뺀다.
            try:
                inner = [text for texts in _row_texts(item) for text in texts]
            except (ValueError, RecursionError):
                continue
            pieces.extend(inner)
    return " ".join(" ".join(pieces).split())
