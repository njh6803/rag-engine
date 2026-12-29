"""같은 한자의 다른 코드가 문서에 얼마나 있는지, 키워드 검색이 둘을 같은 낱말로 보는지를 본다.

한자 가운데 일부는 유니코드에 코드가 둘이다. 金은 U+91D1이고, 옛 한글 문서와의 호환을 위한 U+F90A도
있다. 화면에는 똑같이 보인다. 문서는 한쪽 코드로 저장되고 사람이 친 질문은 다른 쪽 코드이면 키워드
검색이 둘을 다른 낱말로 볼 수 있다. 유니코드 정규화(NFC)를 하면 앞의 코드 하나로 모인다. 문서의 글은
찍지 않는다. 찍는 값:

- `keyword`: 이 스크립트가 지은 낱말(所得金額)을 두 코드로 적어 제품의 `tokenize_keywords`에 넣었을
  때 토큰이 같은지. `raw`는 그대로 넣은 것이고 `nfc`는 정규화한 뒤 넣은 것이다.
- `embedding`: bge-m3의 토큰 번호가 두 코드에서 같은지. `--tokenizer`로 `tokenizer.json`을 줄 때만
  찍는다.
- 문서마다 `changed`(정규화로 바뀌는 글자의 수)와 `hanja`(한자의 수. 바뀌는 글자도 센다)

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다. 제품의 코드를 부르므로 `-I`를 줘도
되는 저장소의 `uv` 환경이나 작업자 이미지에서 돈다. 받은 HWP 3.0 문서(바꾼 파일)는 네트워크를 끊은
컨테이너에서만 연다. 명령은 `../other-parsers/hwp3_text.py`의 것에서 스크립트와 인자만 바꾼다.

    uv run --with "tokenizers==1.0.0" --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/python-hwpx/same_hanja.py [--tokenizer <tokenizer.json>] \\
        <문서> [<문서> ...]
"""

import argparse
import io
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path
from typing import Final
from unicodedata import normalize

from hwpx import HwpxDocument

_WORKERS: Final = 4
_TYPED: Final = "所得金額"
_STORED: Final = _TYPED.replace("\u91d1", "\uf90a")


def _is_hanja(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff" or "\uf900" <= char <= "\ufaff"


def _check(path: Path) -> tuple[int, int]:
    document = HwpxDocument.open(path.read_bytes())
    letters: Counter[str] = Counter()
    for section in document.sections:
        for node in section.element.iter():
            if isinstance(node.tag, str) and node.tag.endswith("}t"):
                letters.update("".join(node.itertext()))
    document.close()
    changed = sum(count for char, count in letters.items() if normalize("NFC", char) != char)
    return changed, sum(count for char, count in letters.items() if _is_hanja(char))


def _words(tokenizer: Path | None) -> None:
    from rag_engine.adapters.kiwi import tokenize_keywords

    typed = tokenize_keywords(_TYPED)
    print(
        f"keyword raw={tokenize_keywords(_STORED) == typed} "
        f"nfc={tokenize_keywords(normalize('NFC', _STORED)) == typed}",
        flush=True,
    )
    if tokenizer is not None:
        from tokenizers import Tokenizer

        ready = Tokenizer.from_file(str(tokenizer)).compile()
        typed_ids, stored_ids = (piece.ids for piece in ready.encode_batch([_TYPED, _STORED]))
        print(f"embedding raw={typed_ids == stored_ids}", flush=True)


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    parser = argparse.ArgumentParser()
    parser.add_argument("--tokenizer", type=Path)
    parser.add_argument("paths", type=Path, nargs="+")
    options = parser.parse_args()
    print(f"python-hwpx {version('python-hwpx')}, kiwipiepy {version('kiwipiepy')}", flush=True)
    _words(options.tokenizer)
    with ProcessPoolExecutor(max_workers=_WORKERS) as pool:
        found = pool.map(_check, options.paths)
        for path, (changed, hanja) in zip(options.paths, found, strict=True):
            print(f"{path.name}\tchanged={changed} hanja={hanja}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
