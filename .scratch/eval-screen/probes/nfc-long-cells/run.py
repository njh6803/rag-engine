"""긴 칸의 NFC에 걸리는 시간을 글의 모양과 길이별로 재고, 평가 세트 CSV 파서가 긴 칸을 읽는 시간을
잰다(eval-screen 28).

실행: 저장소 루트에서 아래를 친다.
`PYTHONPATH=src <파이썬 3.12> -B .scratch/eval-screen/probes/nfc-long-cells/run.py`
저장소의 `rag_engine.domain`만 import하고 서드파티는 필요 없다. 첫 줄에 파이썬 판을 찍는다.
"""

import sys
import time
import unicodedata

from rag_engine.domain.evaluation_csv import CSV_MAX_BYTES, parse_evaluation_csv

HEADER = "query,group,style,tags,source,key,passage,page"
# 결합 부류가 230인 부호와 220인 부호. 차례가 어긋나게 섞이면 정준 재정렬이 일어난다.
ABOVE = chr(0x301)
BELOW = chr(0x323)
# `csv` 모듈이 칸 하나에 받는 한도(131,072자) 안의 긴 칸.
LONG_CELL = 131_000
# 글귀의 상한 2,000자의 네 배. NFC를 거치는 가장 긴 칸이다.
LONGEST_NORMALIZED = 8_000


def mixed(length: int) -> str:
    """230이 앞에, 220이 뒤에 몰린 글."""
    return ABOVE * (length // 2) + BELOW * (length - length // 2)


def alternating(length: int) -> str:
    return (ABOVE + BELOW) * (length // 2)


def single(length: int) -> str:
    return ABOVE * length


def time_normalize() -> None:
    for name, make in (("몰림", mixed), ("번갈아", alternating), ("한 가지", single)):
        for length in (LONGEST_NORMALIZED, LONG_CELL):
            text = make(length)
            begin = time.perf_counter()
            unicodedata.normalize("NFC", text)
            print(f"NFC {name} {length}자: {time.perf_counter() - begin:.4f}초", flush=True)


def time_parse(name: str, text: str) -> None:
    begin = time.perf_counter()
    result = parse_evaluation_csv(text, max_queries=1000)
    spent = time.perf_counter() - begin
    print(f"파싱 {name}: {len(text.encode())}바이트, {spent:.3f}초, 틀린 곳 {result.error_count}")


def main() -> None:
    print(f"파이썬 {sys.version.split()[0]}, 유니코드 {unicodedata.unidata_version}")
    time_normalize()
    time_parse("긴 질의 칸 하나", f"{HEADER}\r\n{mixed(LONG_CELL)},,,,s,k,,\r\n")
    row = f"q,,,,s,k,{mixed(LONGEST_NORMALIZED)},\r\n"
    rows = row * (CSV_MAX_BYTES // len(row.encode()))
    time_parse("8,000자 글귀로 채운 10MiB", f"{HEADER}\r\n{rows}")


if __name__ == "__main__":
    main()
