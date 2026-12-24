"""DOCX 파서(python-docx). 내장 파서 셋의 하나이고 entry point 그룹 `rag_engine.parsers`에 등록한다.

제목 스타일(`Heading N`)은 수준이 있는 제목 블록, 그 밖의 문단은 문단 블록, 표는 행마다 한 줄이고
칸을 ` | `로 잇는 표 블록이다. 쪽 번호는 없다(DOCX는 쪽을 렌더링해야 알 수 있다). 빈 문단은
건너뛴다. 가로로 합쳐진 칸은 한 번만 적고, 세로로 합쳐진 칸은 행마다 같은 글을 적는다. 칸 안에 다시
든 표의 글은 그 칸의 글에 빈칸으로 이어 넣고, 그 칸은 한 줄로 접는다. 파서는 자식 프로세스에서
돌므로 상태를 들지 않는다.
"""

import io
import re
from collections.abc import Iterator, Sequence
from typing import Final

from docx import Document
from docx.blkcntnr import BlockItemContainer
from docx.table import Table
from docx.text.paragraph import Paragraph

from rag_engine.domain.entities import Block, BlockKind
from rag_engine.domain.media_types import DOCX_MIME
from rag_engine.domain.parsing import PARSER_INTERFACE_VERSION, ParserLimits

_HEADING_STYLE: Final = re.compile(r"^Heading (\d)$")
_CELL_SEPARATOR: Final = " | "


class DocxParser:
    @property
    def interface_version(self) -> str:
        return PARSER_INTERFACE_VERSION

    @property
    def mime_types(self) -> Sequence[str]:
        return (DOCX_MIME,)

    def parse(self, data: bytes, mime: str, limits: ParserLimits) -> Sequence[Block]:
        document = Document(io.BytesIO(data))
        blocks: list[Block] = []
        for item in document.iter_inner_content():
            block = _table_block(item, len(blocks)) if isinstance(item, Table) else None
            if isinstance(item, Paragraph):
                block = _paragraph_block(item, len(blocks))
            if block is not None:
                blocks.append(block)
        return blocks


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
