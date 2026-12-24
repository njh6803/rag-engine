"""HWPX 파서(python-hwpx, 티켓 08).

문단과 표를 문서 순서대로 내고, 개요 수준이 있는 문단은 제목 블록이다. HWPX에는 쪽 번호가 없다. 글이
없는 문서는 빈 목록이다(`parsed`이고 조각이 0개).
"""

from collections.abc import Callable, Sequence

import pytest
from hwpx import HwpxDocument
from tests.support.hwpx_files import (
    HwpxHeading,
    HwpxParagraph,
    HwpxTable,
    hwpx_bytes,
    saved_bytes,
)

from rag_engine.adapters.parsers.hwpx_parser import HwpxParser
from rag_engine.domain.entities import Block, BlockKind
from rag_engine.domain.media_types import HWPX_MIME
from rag_engine.domain.parsing import ParserLimits


def _parse(data: bytes) -> Sequence[Block]:
    return HwpxParser().parse(data, HWPX_MIME, ParserLimits(max_pages=1000))


def _shape(blocks: Sequence[Block]) -> list[tuple[BlockKind, str, int | None, int]]:
    return [(block.kind, block.text, block.level, block.ordinal) for block in blocks]


def test_제목과_문단과_표를_문서_순서대로_내고_쪽_번호는_없다() -> None:
    data = hwpx_bytes(
        HwpxHeading("제1조 휴가", level=1),
        HwpxParagraph("연차휴가는 입사 일 년 뒤부터 발생한다."),
        HwpxTable([["구분", "일수"], ["연차", "15"]]),
        HwpxParagraph("표 아래 문단이다."),
    )

    blocks = _parse(data)

    assert _shape(blocks) == [
        (BlockKind.HEADING, "제1조 휴가", 1, 0),
        (BlockKind.PARAGRAPH, "연차휴가는 입사 일 년 뒤부터 발생한다.", None, 1),
        (BlockKind.TABLE, "구분 | 일수\n연차 | 15", None, 2),
        (BlockKind.PARAGRAPH, "표 아래 문단이다.", None, 3),
    ]
    assert [block.page for block in blocks] == [None] * 4


def test_개요_수준이_제목_수준이_된다() -> None:
    data = hwpx_bytes(
        HwpxHeading("1장", level=1),
        HwpxHeading("1.1절", level=2),
        HwpxHeading("1.1.1항", level=3),
    )

    assert [(block.text, block.level) for block in _parse(data)] == [
        ("1장", 1),
        ("1.1절", 2),
        ("1.1.1항", 3),
    ]


def test_빈_문단은_건너뛴다() -> None:
    data = hwpx_bytes(HwpxParagraph(""), HwpxParagraph("  "), HwpxParagraph("본문이다."))

    assert [block.text for block in _parse(data)] == ["본문이다."]


def test_글이_없는_문서는_빈_목록이다() -> None:
    assert _parse(hwpx_bytes()) == []


def test_같은_문단_모양을_쓰는_문단은_개요_수준을_한_번만_찾는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 라이브러리의 문단 모양 조회는 부를 때마다 헤더의 모든 문단 모양을 훑는다. 문단 2만 개 문서가
    # 7초 가까이 걸려, 같은 모양은 한 번만 찾아야 한다.
    asked: list[str | int | None] = []

    def counting(document: HwpxDocument, para_pr_id_ref: str | int | None) -> int | None:
        asked.append(para_pr_id_ref)
        return None

    monkeypatch.setattr("rag_engine.adapters.parsers.hwpx_parser._outline_level", counting)
    data = hwpx_bytes(HwpxHeading("1장", level=1), *[HwpxParagraph(f"본문 {n}") for n in range(30)])

    blocks = _parse(data)

    assert [len(blocks), len(asked) == len(set(asked))] == [31, True]


def _built(build: Callable[[HwpxDocument], None]) -> bytes:
    """칸 안에 표를 넣는 모양은 `hwpx_bytes`로 못 만들어 문서를 직접 쓴다."""
    document = HwpxDocument.new()
    build(document)
    return saved_bytes(document)


def test_칸_안에_다시_든_표의_글은_그_칸의_글에_문서_차례대로_이어_넣는다() -> None:
    def build(document: HwpxDocument) -> None:
        outer = document.add_table(2, 2)
        for row, column in ((0, 0), (0, 1), (1, 0), (1, 1)):
            outer.set_cell_text(row, column, f"바깥{row}{column}")
        inner = outer.cell(1, 1).add_table(1, 2)
        inner.set_cell_text(0, 0, "안쪽가")
        inner.set_cell_text(0, 1, "안쪽나")
        outer.cell(1, 1).add_paragraph("뒤 글")

    (block,) = _parse(_built(build))

    assert block.text == "바깥00 | 바깥01\n바깥10 | 바깥11 안쪽가 안쪽나 뒤 글"


def test_두_겹으로_든_표의_글도_바깥_칸에_이어_넣는다() -> None:
    def build(document: HwpxDocument) -> None:
        outer = document.add_table(1, 2)
        outer.set_cell_text(0, 0, "왼쪽")
        outer.set_cell_text(0, 1, "한 겹 앞")
        middle = outer.cell(0, 1).add_table(1, 1)
        middle.set_cell_text(0, 0, "두 겹 앞")
        deepest = middle.cell(0, 0).add_table(1, 1)
        deepest.set_cell_text(0, 0, "가장 안")

    (block,) = _parse(_built(build))

    assert block.text == "왼쪽 | 한 겹 앞 두 겹 앞 가장 안"


def test_칸의_글이_안쪽_표뿐이어도_표_블록이_빠지지_않는다() -> None:
    def build(document: HwpxDocument) -> None:
        outer = document.add_table(1, 1)
        inner = outer.cell(0, 0).add_table(1, 2)
        inner.set_cell_text(0, 0, "안쪽가")
        inner.set_cell_text(0, 1, "안쪽나")

    (block,) = _parse(_built(build))

    assert (block.kind, block.text) == (BlockKind.TABLE, "안쪽가 안쪽나")
