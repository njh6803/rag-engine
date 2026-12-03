"""브라우저 시험(admin 18)이 올리는 3쪽짜리 PDF `tests/fixtures/three_articles.pdf`를 만드는 코드.

조(제1조 휴가, 제2조 출장, 제3조 보안)마다 한 쪽이고, 쪽마다 제목 한 줄과 10줄짜리 문단 넷이다.
파서가 이 PDF에서 제목을 알아보지 못해 문단만 나오므로, 청킹이 쪽 경계에서 끊기려면 한 쪽이 조각
한도의 대부분을 채워야 한다. 쪽이 짧으면 세 쪽이 조각 하나로 합쳐져 "조각을 고르면 그 쪽으로
넘어간다"를 볼 수 없다. 커밋한 파일이 이 코드가 만든 것과 같은지는
`tests/adapters/test_three_articles_fixture.py`가 본다. 다시 만들 때는 저장소 루트에서
`uv run python -m tests.support.three_articles <파일>`을 친다.
"""

import sys
from pathlib import Path
from typing import Final

from tests.support.pdf_files import PdfPage, pdf_bytes, text_block

ARTICLES: Final = (
    ("제1조 휴가", "연차휴가는 입사 일 년 뒤에 생기고 사용 계획은 팀장이 승인한다"),
    ("제2조 출장", "출장비는 출장을 다녀온 뒤에 증빙과 함께 정산을 신청해야 한다"),
    ("제3조 보안", "퇴근할 때에는 서류를 잠금장치가 있는 보관함에 넣어 두어야 한다"),
)
PARAGRAPHS: Final = 4
LINES: Final = 10


def _page(title: str, sentence: str) -> PdfPage:
    lines: list[str | None] = [title, None]
    for paragraph in range(PARAGRAPHS):
        lines.extend(f"{sentence} {paragraph + 1}-{line + 1}." for line in range(LINES))
        lines.append(None)
    return PdfPage(text_block(*lines))


def three_articles_pdf() -> bytes:
    return pdf_bytes([_page(title, sentence) for title, sentence in ARTICLES])


if __name__ == "__main__":
    Path(sys.argv[1]).write_bytes(three_articles_pdf())
