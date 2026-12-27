"""DOCX 파서(python-docx). 내장 파서 셋의 하나이고 entry point 그룹 `rag_engine.parsers`에 등록한다.

제목 스타일(`Heading N`)은 수준이 있는 제목 블록, 그 밖의 문단은 문단 블록, 표는 행마다 한 줄이고
칸을 ` | `로 잇는 표 블록이다. 쪽 번호는 없다(DOCX는 쪽을 렌더링해야 알 수 있다). 빈 문단은
건너뛴다. 가로로 합쳐진 칸은 한 번만 적고, 세로로 합쳐진 칸은 행마다 같은 글을 적는다. 칸 안에 다시
든 표의 글은 그 칸의 글에 빈칸으로 이어 넣고, 그 칸은 한 줄로 접는다. 콘텐츠 컨트롤처럼 감싸기만
하는 요소(`_WRAPPERS`)는 읽기 전에 벗긴다. 지운 글, 옮겨 간 원래 자리의 글,
콘텐츠 컨트롤로 감싼 목차, 채우지 않은 컨트롤의 안내 글은 싣지 않는다.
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
# 켜고 끄는 요소의 `w:val`이 이 값이면 꺼진 것이다.
_OFF: Final = frozenset({"false", "0", "off"})
# 자동 목차 컨트롤의 갤러리 이름.
_TOC_GALLERY: Final = "Table of Contents"


class _XmlElement(Protocol):
    """python-docx의 XML 요소에서 벗기기에 쓰는 것. lxml에는 타입이 없어 여기서 적는다. `w:` 접두를
    아는 `xpath`는 python-docx가 등록한 요소에만 있어, 등록하지 않은 요소(`w:sdt` 등)에서는 부르지
    않는다."""

    @property
    def tag(self) -> str: ...
    def __iter__(self) -> Iterator["_XmlElement"]: ...
    def xpath(self, xpath_str: str) -> list["_XmlElement"]: ...
    def find(self, path: str) -> "_XmlElement | None": ...
    def iter(self, tag: str) -> Iterator["_XmlElement"]: ...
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
    """문서를 열고 본문의 감싸는 요소를 벗겨 안의 내용을 그 자리에 올린다. 그러면 감싼 문단, 표,
    행, 칸, 글이 python-docx에 보통 것으로 보이고 세로 합침도 감싼 경계를 넘어 풀린다. 감싸는
    요소가 없는 문서는 바뀌는 것이 없다."""
    document = Document(io.BytesIO(data))
    root: _XmlElement = document.element
    wrappers = root.xpath(_FIND_WRAPPERS)
    # 문서 차례라 바깥 것을 먼저 벗긴다. 겹친 안쪽 것은 올라온 자리에서 마저 벗긴다.
    for wrapper in wrappers:
        _unwrap(wrapper)
    # 벗기면 전에는 읽지 않던 깨진 것이 보이는데, 그대로 두면 전에 읽히던 문서가 통째로 실패한다.
    if wrappers:
        _drop_broken_marks(document)
    return document


def _unwrap(wrapper: _XmlElement) -> None:
    parent = wrapper.getparent()
    if parent is None:
        return
    if _is_omitted(wrapper):
        # 글만 비운다. 칸까지 빼면 뒤 칸이 앞으로 밀려 읽힌다.
        for run in list(wrapper.iter(qn("w:r"))):
            run.clear()
    content = wrapper.find(qn("w:sdtContent")) if wrapper.tag == qn("w:sdt") else wrapper
    for child in [] if content is None else list(content):
        wrapper.addprevious(child)
    parent.remove(wrapper)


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


def _drop_broken_marks(document: DocxDocument) -> None:
    """읽다가 실패하게 하는 깨진 표시를 지운다. 스타일 표시를 지운 문단은 기본 스타일로 읽히고,
    합침을 풀 수 없는 표는 합침 표시를 지워 칸마다 제 글을 읽는다."""
    for mark in document.element.xpath(_FIND_BROKEN_STYLES):
        mark.getparent().remove(mark)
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
