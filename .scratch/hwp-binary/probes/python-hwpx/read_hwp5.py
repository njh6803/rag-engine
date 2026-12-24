"""python-hwpx가 HWP 5.0(.hwp)을 어디까지 읽는지 본다(hwp-binary 설계 인터뷰, 2026-12-23).

폴더 하나를 인자로 받아 그 안의 .hwp를 작은 것부터 하나씩 연다. 파일마다 새 프로세스로 보고, 한
파일이 300초(제품의 파싱 제한 시간 기본값) 안에 끝나지 않으면 `timeout`을 찍고 다음 파일로 간다.
파일마다 아래를 찍는다. 문서의 글은 찍지 않는다. 폴더에 .hwpx가 있으면 그 파일은 `product` 줄만
찍는다(라이브러리의 버전을 올려도 지금의 HWPX 파서가 같은 글을 내는지 본다).

- `stored_pages`: 파일의 문서 요약 정보에 저장된 전체 쪽 수(마지막으로 저장한 프로그램이 적는다.
  없으면 `none`).

- `open`: `HwpxDocument.open(바이트)`가 걸린 시간. 실패하면 예외의 종류와 `Hwp5Error.code`.
- `report`: 라이브러리가 HWPX 모델로 옮기지 못했다고 알린 것(`conversion_report`의 `unconverted`,
  `dropped`). 종류별 개수다.
- `tables`: 본문 문단에 붙은 표의 수, 가장 큰 표의 행과 열, 칸의 수, 병합된 칸(행이나 열 병합이 2
  이상)의 수, 칸 안의 표(중첩 표)의 수, 칸 안에 문단이 둘 이상인 칸의 수, "제목 줄 반복"이 켜진
  표의 수(`repeatHeader="1"`), "제목 셀"로 표시된 칸의 수(`header="1"`).
- `letters`: 변환된 모델의 글자(글자와 숫자만)를 그 글을 담은 가장 가까운 그릇으로 갈라 센 수.
  `body`는 본문 문단, `tbl`은 표, `drawText`는 글상자, `footNote`와 `endNote`는 각주와 미주,
  `header`와 `footer`는 머리말과 꼬리말이다. 제품 파서는 본문 문단과 표만 읽는다.
- `linesegs`: 파일에 저장된 줄 정보(`lineseg`)의 수와 표 안에 든 줄의 수, 그리고 `flags`의 bit 0
  (쪽의 첫 줄)과 bit 1(단의 첫 줄)이 켜진 줄의 수. 저장된 표시만으로 쪽을 셀 수 있는지 본다.
- `product`: 제품의 내장 HWPX 파서(`HwpxParser`)에 같은 바이트를 그대로 넣었을 때의 블록 수, 글자
  수, 표 블록 수, 제목 블록 수와 걸린 시간. 파서는 고치지 않았다. 라이브러리가 OLE 머리를 보고
  HWP 5.0으로 여는지를 본다. `text_hash`는 블록마다의 종류와 글을 이어 붙인 것의 SHA-256 앞
  16자다. 라이브러리의 두 버전이 같은 글을 냈는지 견주는 데 쓴다.
- `pages`: `estimate_pages`가 낸 쪽 수와 걸린 시간. 따르지 못하면 `unsupported`와 까닭의 수, 첫
  까닭. `lines`는 쪽 추정이 줄을 낸 본문 문단의 수이고 `paragraphs`는 `document.paragraphs`의 수다.
  둘이 같으면 문단마다 첫 줄의 쪽을 붙일 수 있다. 제품은 이 단계를 쓰지 않는다.
- `pair`: 같은 이름의 .hwpx가 폴더에 있으면 그것을 같은 파서로 읽어 블록 수와, 순서대로 견준 블록
  가운데 종류와 글이 모두 같은 블록의 수를 찍는다. 같은 이름의 .pdf가 있으면 그 쪽 수(pdfplumber)를
  찍는다.
- `page_match`: 같은 이름의 .pdf가 있고 쪽 추정이 됐을 때, 본문 문단의 첫 글자 16자(글자와 숫자만)가
  PDF의 한 쪽에만 나오는 문단을 골라 추정한 쪽과 PDF의 쪽을 견준다. `checked`는 견준 문단의 수,
  `same`은 쪽이 같은 수, `off_by_one`은 한 쪽 어긋난 수, `farther`는 그보다 더 어긋난 수이고
  `diff`는 (추정 쪽 - PDF 쪽)마다의 문단 수다. 첫 글자들이 PDF에 없거나 여러 쪽에 나오는 문단은
  세지 않는다.

내려받은 파일은 믿을 수 없는 데이터다. 파일은 읽기만 하고, 파일 폴더에서 인터프리터를 부르지 않는다.

    uv run python -I -X utf8 .scratch/hwp-binary/probes/python-hwpx/read_hwp5.py <파일 폴더>

저장소 루트에서 돈다. 표준 출력만 쓰고 파일을 쓰지 않는다. `-I`는 PYTHONUTF8 같은 환경 변수를
무시하므로 Windows 콘솔에서 한국어 이름이 깨지지 않게 `-X utf8`을 함께 준다. 다른 버전의
라이브러리로 볼 때는 `uv run --with "python-hwpx==7.4.0" python ...`으로 돌고, 7.4.0은 가져올 때
PyPI에 새 버전이 있는지 묻는 스레드를 띄우므로 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다. 파일마다
첫 줄의 `hwpx=`가 그 파일을 본 프로세스의 라이브러리 버전이다.
"""

import hashlib
import io
import os
import subprocess
import sys
import threading
import time
import warnings
from collections import Counter
from collections.abc import Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Final

import pdfplumber
from hwpx import HwpxDocument
from hwpx.hwp5.cfb import CompoundFile
from hwpx.hwp5.errors import Hwp5Error
from hwpx.hwp5.summary import PAGE_COUNT, read_summary
from hwpx.layout.pages import PageEstimate, estimate_pages

from rag_engine.adapters.parsers.hwpx_parser import HwpxParser
from rag_engine.domain.entities import Block, BlockKind
from rag_engine.domain.media_types import HWPX_MIME
from rag_engine.domain.parsing import ParserLimits

_LIMITS: Final = ParserLimits(max_pages=1000)
_SUMMARY_STREAM: Final = "\x05HwpSummaryInformation"
_KEY_LENGTH: Final = 16
# 글을 담는 그릇의 요소 이름: 표, 글상자, 각주, 미주, 머리말, 꼬리말
_HOLDERS: Final = ("tbl", "drawText", "footNote", "endNote", "header", "footer")
# 제품의 파싱 제한 시간 기본값(`RAG_PARSE_TIMEOUT_SECONDS`)과 같다.
_LIMIT_SECONDS: Final = 300


def _product(data: bytes) -> Sequence[Block]:
    return HwpxParser().parse(data, HWPX_MIME, _LIMITS)


def _block_counts(blocks: Sequence[Block]) -> str:
    chars = sum(len(block.text) for block in blocks)
    tables = sum(1 for block in blocks if block.kind is BlockKind.TABLE)
    headings = sum(1 for block in blocks if block.kind is BlockKind.HEADING)
    # 글을 찍지 않고도 두 버전의 라이브러리가 같은 글을 냈는지 견줄 수 있게 해시의 앞 16자를 찍는다.
    joined = "\x1e".join(f"{block.kind.value}\x1f{block.text}" for block in blocks)
    text_hash = hashlib.sha256(joined.encode()).hexdigest()[:16]
    return (
        f"blocks={len(blocks)} chars={chars} tables={tables} headings={headings} "
        f"text_hash={text_hash}"
    )


def _table_facts(document: HwpxDocument) -> str:
    count = cells = merged = nested = multi_paragraph = repeat_header = header_cells = 0
    largest = (0, 0)
    for paragraph in document.paragraphs:
        for table in paragraph.tables:
            count += 1
            largest = max(largest, (table.row_count, table.column_count))
            repeat_header += 1 if table.element.get("repeatHeader") == "1" else 0
            for row in table.rows:
                for cell in row.cells:
                    cells += 1
                    row_span, col_span = cell.span
                    merged += 1 if row_span > 1 or col_span > 1 else 0
                    nested += len(cell.tables)
                    multi_paragraph += 1 if len(cell.paragraphs) > 1 else 0
                    header_cells += 1 if cell.element.get("header") == "1" else 0
    return (
        f"count={count} largest={largest[0]}x{largest[1]} cells={cells} merged_cells={merged} "
        f"nested_tables={nested} multi_paragraph_cells={multi_paragraph} "
        f"repeat_header_tables={repeat_header} header_cells={header_cells}"
    )


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _outside_facts(document: HwpxDocument) -> str:
    """변환된 모델의 글자(글자와 숫자만)를 그 글을 담은 가장 가까운 그릇의 종류로 갈라 센다."""
    letters: Counter[str] = Counter()
    for section in document.sections:
        # (요소, 그 요소를 담은 가장 가까운 그릇)을 쌓아 두고 내려간다.
        stack = [(section.element, "body")]
        while stack:
            node, holder = stack.pop()
            name = _local(node.tag)
            if name == "t":
                letters[holder] += len(_letters("".join(node.itertext())))
                continue
            inner = name if name in _HOLDERS else holder
            stack.extend((child, inner) for child in node)
    return " ".join(f"{name}={letters[name]}" for name in ("body", *_HOLDERS))


def _line_facts(document: HwpxDocument) -> str:
    """파일에 저장된 줄 정보(`lineseg`)의 수와, 그 `flags`에 쪽의 첫 줄(bit 0)이나 단의 첫 줄(bit 1)
    표시가 켜진 줄의 수. `in_table`은 표 안에 든 줄의 수다."""
    total = in_table = page_first = column_first = 0
    for section in document.sections:
        stack = [(section.element, False)]
        while stack:
            node, inside = stack.pop()
            name = _local(node.tag)
            if name == "lineseg":
                flags = int(node.get("flags", "0"))
                total += 1
                in_table += 1 if inside else 0
                page_first += flags & 1
                column_first += (flags >> 1) & 1
                continue
            stack.extend((child, inside or name == "tbl") for child in node)
    return f"total={total} in_table={in_table} page_first={page_first} column_first={column_first}"


def _stored_pages(data: bytes) -> str:
    """문서 요약 정보에 저장된 전체 쪽 수. 읽지 못하면 `none`이다."""
    try:
        compound = CompoundFile(data)
        if not compound.has_stream(_SUMMARY_STREAM):
            return "none"
        value = read_summary(compound.read(_SUMMARY_STREAM)).get(PAGE_COUNT)
    except Exception as error:  # noqa: BLE001 - 요약을 읽는 길의 모든 실패를 종류만 찍는다
        return f"failed({type(error).__name__})"
    return str(value) if isinstance(value, int) else "none"


def _page_facts(document: HwpxDocument, estimate: PageEstimate, seconds: float) -> str:
    paragraphs = len(document.paragraphs)
    if estimate.pages is None:
        first = estimate.unsupported[0] if estimate.unsupported else ""
        return (
            f"unsupported reasons={len(estimate.unsupported)} first={first!r} "
            f"paragraphs={paragraphs} seconds={seconds:.2f}"
        )
    with_lines = sum(1 for lines in estimate.lines if lines)
    return (
        f"pages={estimate.pages} lines={len(estimate.lines)} with_lines={with_lines} "
        f"paragraphs={paragraphs} seconds={seconds:.2f}"
    )


def _letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def _first_pages(document: HwpxDocument, estimate: PageEstimate) -> list[tuple[str, int]]:
    """본문 문단마다 (첫 글자들, 추정한 첫 줄의 쪽. 1부터)를 낸다. 견줄 수 없는 문단은 뺀다."""
    paragraphs = document.paragraphs
    if estimate.pages is None or len(estimate.lines) != len(paragraphs):
        return []
    found: list[tuple[str, int]] = []
    for paragraph, lines in zip(paragraphs, estimate.lines, strict=True):
        key = _letters(paragraph.text or "")[:_KEY_LENGTH]
        if len(key) == _KEY_LENGTH and lines:
            found.append((key, lines[0].page + 1))
    return found


def _page_match(first_pages: Sequence[tuple[str, int]], pdf_pages: Sequence[str]) -> str:
    differences: Counter[int] = Counter()
    for key, estimated in first_pages:
        on = [number for number, text in enumerate(pdf_pages, start=1) if key in text]
        if len(on) == 1:
            differences[estimated - on[0]] += 1
    checked = differences.total()
    same = differences[0]
    near = differences[1] + differences[-1]
    return (
        f"checked={checked} same={same} off_by_one={near} farther={checked - same - near} "
        f"diff={dict(sorted(differences.items()))}"
    )


def _pair_facts(
    path: Path, blocks: Sequence[Block], first_pages: Sequence[tuple[str, int]]
) -> list[str]:
    facts: list[str] = []
    hwpx = path.with_suffix(".hwpx")
    if hwpx.exists():
        other = _product(hwpx.read_bytes())
        same = sum(
            1
            for mine, theirs in zip(blocks, other, strict=False)
            if mine.kind is theirs.kind and mine.text == theirs.text
        )
        facts.append(f"  pair_hwpx: {_block_counts(other)} same_blocks={same}")
    pdf = path.with_suffix(".pdf")
    if pdf.exists():
        try:
            with pdfplumber.open(io.BytesIO(pdf.read_bytes())) as opened:
                pdf_pages = [_letters(page.extract_text() or "") for page in opened.pages]
        except Exception as error:  # noqa: BLE001 - PDF를 읽는 길의 모든 실패를 종류만 찍는다
            facts.append(f"  pair_pdf: failed {type(error).__name__}")
            return facts
        facts.append(f"  pair_pdf: pages={len(pdf_pages)}")
        if first_pages:
            facts.append(f"  page_match: {_page_match(first_pages, pdf_pages)}")
    return facts


def _say(line: str) -> None:
    # 단계가 오래 걸리는 파일에서 어디까지 갔는지 보이도록 줄마다 바로 내보낸다.
    print(line, flush=True)


def _check(path: Path) -> None:
    data = path.read_bytes()
    _say(
        f"{path.name}\tbytes={len(data)}\tsha256={hashlib.sha256(data).hexdigest()}"
        f"\thwpx={version('python-hwpx')}"
    )
    if path.suffix == ".hwpx":
        # HWPX는 제품 파서의 결과만 본다. 버전을 올려도 지금 파서가 같은 글을 내는지 견주는 데 쓴다.
        started = time.perf_counter()
        try:
            blocks = _product(data)
        except Exception as error:  # noqa: BLE001 - 파서의 모든 실패를 종류만 찍는다
            _say(f"  product: failed {type(error).__name__}")
            return
        _say(f"  product: {_block_counts(blocks)} seconds={time.perf_counter() - started:.2f}")
        return
    _say(f"  stored_pages: {_stored_pages(data)}")
    started = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            document = HwpxDocument.open(data)
    except Hwp5Error as error:
        _say(f"  open: refused code={error.code}")
        return
    except Exception as error:  # noqa: BLE001 - 여는 길의 모든 실패를 종류만 찍는다
        _say(f"  open: failed {type(error).__name__}")
        return
    try:
        _say(f"  open: ok seconds={time.perf_counter() - started:.2f}")
        report = document.conversion_report
        if report is not None:
            unconverted = dict(sorted(report.unconverted.items()))
            dropped = dict(sorted(report.dropped.items()))
            _say(f"  report: unconverted={unconverted} dropped={dropped}")
        started = time.perf_counter()
        table_facts = _table_facts(document)
        _say(f"  tables: {table_facts} seconds={time.perf_counter() - started:.2f}")
        _say(f"  letters: {_outside_facts(document)}")
        _say(f"  linesegs: {_line_facts(document)}")
        # 제품이 쓰는 길(파서)을 쪽 추정보다 먼저 잰다. 쪽 추정이 시간을 넘겨도 이 값은 남는다.
        started = time.perf_counter()
        try:
            blocks = _product(data)
        except Exception as error:  # noqa: BLE001 - 파서의 모든 실패를 종류만 찍는다
            _say(f"  product: failed {type(error).__name__}")
            return
        _say(f"  product: {_block_counts(blocks)} seconds={time.perf_counter() - started:.2f}")
        started = time.perf_counter()
        estimate = estimate_pages(document)
        _say(f"  pages: {_page_facts(document, estimate, time.perf_counter() - started)}")
        first_pages = _first_pages(document, estimate)
    finally:
        document.close()
    for line in _pair_facts(path, blocks, first_pages):
        _say(line)


def _give_up() -> None:
    _say(f"  timeout: {_LIMIT_SECONDS}초 안에 끝나지 않았다(위에 찍힌 마지막 단계의 다음 단계)")
    os._exit(124)


def main(target: Path) -> int:
    # Windows에서 출력을 파일로 돌리면 줄 끝이 CRLF가 되므로 LF로 고정한다.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    if target.is_file():
        # 파일 하나는 제품의 파싱 제한 시간 기본값과 같은 시간 안에서만 본다.
        watchdog = threading.Timer(_LIMIT_SECONDS, _give_up)
        watchdog.daemon = True
        watchdog.start()
        _check(target)
        return 0
    _say(f"python-hwpx {version('python-hwpx')}, pdfplumber {version('pdfplumber')}")
    # 작은 파일부터, 파일마다 새 프로세스로 본다. 한 파일이 시간을 넘겨도 나머지를 이어 간다.
    paths = [found for found in target.iterdir() if found.suffix in {".hwp", ".hwpx"}]
    for path in sorted(paths, key=lambda found: (found.stat().st_size, found.name)):
        subprocess.run(  # noqa: S603 - 이 스크립트를 같은 인터프리터로 다시 부른다
            [sys.executable, "-I", "-X", "utf8", str(Path(__file__).resolve()), str(path)],
            check=False,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
