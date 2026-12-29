"""평가 세트 CSV의 글자 인코딩을 "UTF-8로 먼저 읽고, 안 되면 CP949로 읽는다"로 가를 수 있는지 잰다.

eval-screen 명세(`.scratch/eval-screen/spec.md`의 "CSV")가 근거로 든다. ADR 0036은 엑셀이 저장한
CSV의 인코딩이 두 가지(UTF-8, 한글 Windows의 옛 방식인 CP949)라는 것을 확인하지 않은 어림으로 두고
명세에 넘겼다. 이 프로브는 엑셀을 돌리지 않는다. 재는 것은 글자 처리뿐이다.

1. 표본 세트(`evals/public-docs`)의 글(질의 310건, 글귀)을 CP949로 적었을 때, 그 바이트가 UTF-8로도
   오류 없이 읽히는 글이 몇 건인지. 0건이면 "UTF-8로 읽히면 UTF-8"이라는 판정이 CP949 파일을
   UTF-8로 잘못 읽지 않는다. 한글이 없는 글(ASCII만)은 두 인코딩의 바이트가 같아 따로 센다.
2. 거꾸로 UTF-8로 적은 바이트가 CP949로도 오류 없이 읽히는 글이 몇 건인지. 0건이 아니면 CP949를
   먼저 읽는 차례는 쓸 수 없다(깨진 글이 오류 없이 들어온다).
3. CP949로 적을 수 없는 글자가 든 글이 몇 건이고 어떤 글자인지. 그런 글자는 CP949로 저장한 파일에서
   이미 다른 글자로 바뀌었거나 사라졌으므로 내려받는 파일을 CP949로 낼 수 없다는 근거다.
4. 표본으로 CSV 파일 하나를 지어 BOM이 붙은 UTF-8, BOM 없는 UTF-8, CP949의 세 가지 바이트로 만들고,
   위 판정(UTF-8 먼저, BOM은 떼고, 안 되면 CP949)이 세 가지를 모두 원래 글로 되돌리는지.
5. 한글 음절 11,172자를 하나씩 CP949로 적었을 때 그 두 바이트가 UTF-8로도 읽히는 글자가 몇 자인지.
   0자가 아니면 위 판정은 한글이 그런 글자뿐인 파일을 UTF-8로 잘못 읽을 수 있다. 1의 0건은 표본에
   그런 글이 없었다는 것이지 그런 글이 있을 수 없다는 것이 아니다.

실행(저장소 루트에서): uv run python -I -X utf8
.scratch/eval-screen/probes/csv-encoding/probe_csv_encoding.py 출력은 같은 폴더의
probe_csv_encoding_out.txt 에 옮겨 커밋한다. 표준 라이브러리만 쓴다.
"""

import csv
import io
import json
import sys
from pathlib import Path

BUNDLE = Path("evals/public-docs")
BOM = b"\xef\xbb\xbf"


def read_lines(name: str) -> list[dict[str, object]]:
    text = (BUNDLE / name).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def collect_passages(rows: list[dict[str, object]]) -> list[str]:
    """기대 근거 파일에서 글귀만 모은다. 쪽으로 적은 기대 근거에는 글귀가 없다."""
    found: list[str] = []
    for row in rows:
        evidence = row.get("evidence")
        if not isinstance(evidence, list):
            continue
        for item in evidence:
            if isinstance(item, dict) and isinstance(item.get("passage"), str):
                found.append(item["passage"])
    return found


def decodes(data: bytes, encoding: str) -> bool:
    try:
        data.decode(encoding)
    except UnicodeDecodeError:
        return False
    return True


def encodable(text: str, encoding: str) -> bool:
    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        return False
    return True


def decide(data: bytes) -> tuple[str, str]:
    """명세가 정한 판정. (고른 인코딩, 읽은 글)을 낸다."""
    body = data[len(BOM) :] if data.startswith(BOM) else data
    try:
        return "utf-8", body.decode("utf-8")
    except UnicodeDecodeError:
        return "cp949", body.decode("cp949")


def hangul_read_as_utf8() -> list[tuple[str, str]]:
    """CP949로 적은 두 바이트가 UTF-8로도 읽히는 한글 음절과, 그 바이트를 UTF-8로 읽은 글자."""
    found: list[tuple[str, str]] = []
    for code in range(0xAC00, 0xD7A4):
        data = chr(code).encode("cp949")
        if decodes(data, "utf-8"):
            found.append((chr(code), data.decode("utf-8")))
    return found


def main() -> None:
    print(f"python {sys.version.split()[0]}")
    query_files = ("queries-human.jsonl", "queries-keyword.jsonl")
    queries = [str(row["query"]) for name in query_files for row in read_lines(name)]
    passages = collect_passages(read_lines("evidence.jsonl"))
    for label, texts in (("질의", queries), ("글귀", passages)):
        ascii_only = [t for t in texts if t.isascii()]
        with_other = [t for t in texts if not t.isascii()]
        writable = [t for t in with_other if encodable(t, "cp949")]
        unwritable = [t for t in with_other if not encodable(t, "cp949")]
        cp949_reads_as_utf8 = sum(1 for t in writable if decodes(t.encode("cp949"), "utf-8"))
        utf8_reads_as_cp949 = sum(1 for t in with_other if decodes(t.encode("utf-8"), "cp949"))
        missing = sorted({ch for t in unwritable for ch in t if not encodable(ch, "cp949")})
        chars = " ".join(f"U+{ord(ch):04X}({ch})" for ch in missing) or "없음"
        head = f"[{label}]"
        print(f"{head} 모두 {len(texts)}건, ASCII만 {len(ascii_only)}건")
        print(f"{head} ASCII 밖의 글자가 든 것 {len(with_other)}건")
        print(f"{head} 그 가운데 CP949로 적을 수 있는 것 {len(writable)}건")
        print(f"{head} 그 가운데 CP949로 적을 수 없는 것 {len(unwritable)}건")
        print(f"{head} 1. CP949 바이트가 UTF-8로도 읽히는 것 {cp949_reads_as_utf8}건")
        print(f"{head} 2. UTF-8 바이트가 CP949로도 읽히는 것 {utf8_reads_as_cp949}건")
        print(f"{head} 3. CP949에 없는 글자 {len(missing)}가지: {chars}")

    rows = [["query", "group", "style", "tags", "source", "key", "passage", "page"]]
    pairs = zip(queries, passages, strict=False)
    rows += [
        [query, "", "", "", "upload", "laws/sample.pdf", passage, ""]
        for query, passage in pairs
        if encodable(query + passage, "cp949")
    ]
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator="\r\n").writerows(rows)
    original = buffer.getvalue()
    variants = {
        "UTF-8, BOM 있음": BOM + original.encode("utf-8"),
        "UTF-8, BOM 없음": original.encode("utf-8"),
        "CP949": original.encode("cp949"),
    }
    print(f"[파일] 4. CSV {len(rows) - 1}줄(머리 줄 빼고)")
    for label, data in variants.items():
        chosen, text = decide(data)
        same = text == original
        print(f"[파일] {label}: {len(data)}바이트, 판정 {chosen}, 원래 글과 같음 {same}")

    clashes = hangul_read_as_utf8()
    examples = " ".join(f"{syllable}→{misread}" for syllable, misread in clashes[:5])
    total = 0xD7A4 - 0xAC00
    print(f"[한글] 5. 음절 {total}자 가운데 CP949 바이트가 UTF-8로도 읽히는 것 {len(clashes)}자")
    print(f"[한글] 앞의 다섯(한글→UTF-8로 읽은 글자): {examples}")


if __name__ == "__main__":
    main()
