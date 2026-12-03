"""브라우저 시험이 올리는 `tests/fixtures/three_articles.pdf`(admin 티켓 18)가 만드는 코드와 같은지,
그리고 쪽마다 문단 넷이 나오는지 본다. 파일이 코드와 갈리면 시험 장면이 기대하는 조각의 쪽 배치가
조용히 달라진다."""

from collections import Counter
from pathlib import Path

from tests.support.three_articles import three_articles_pdf

from rag_engine.adapters.parsers.pdf_parser import PdfParser
from rag_engine.domain.entities import BlockKind
from rag_engine.domain.media_types import PDF_MIME
from rag_engine.domain.parsing import ParserLimits

FIXTURE = Path(__file__).parents[1] / "fixtures" / "three_articles.pdf"


def test_커밋한_세_쪽_시험_파일은_만드는_코드가_만든_것과_같다() -> None:
    assert FIXTURE.read_bytes() == three_articles_pdf()


def test_세_쪽마다_제목_한_줄과_문단_넷이_나온다() -> None:
    blocks = PdfParser().parse(three_articles_pdf(), PDF_MIME, ParserLimits(max_pages=1000))

    assert {block.kind for block in blocks} == {BlockKind.PARAGRAPH}
    assert Counter(block.page for block in blocks) == {1: 5, 2: 5, 3: 5}
