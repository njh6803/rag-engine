"""HWP 3.0 파일에서 암호 표시가 어느 바이트에 있는지, 그 표시를 rhwp가 어떻게 알리는지 본다.

rhwp 0.9.3은 머리 30바이트 뒤의 문서 정보 128바이트를 차례로 읽는다(`src/parser/hwp3/records.rs`
53~100행). 그 차례대로 세면 암호 칸(2바이트)은 파일의 126번째 바이트(0부터 셈)에서 시작하고, 압축
칸(1바이트)은 154번째 바이트다. rhwp는 암호 칸이 0이 아니면 본문을 읽지 않고 그만둔다
(`src/parser/hwp3/mod.rs` 4468행). 이 프로브는 그 자리가 맞는지 두 가지로 본다(hwp-binary 명세,
2026-12-24).

1. 암호가 없는 실제 문서에서 그 두 바이트가 0인지 본다.
2. 사본의 126번째 바이트만 1로 바꿔 rhwp에 주고 종료 코드를 본다. 압축 칸까지 0으로 바꾼 사본도
   준다(본문이 압축되지 않은 암호 문서의 흉내다). 암호를 실제로 건 문서가 아니라 표시만 바꾼 것이다.

줄마다 찍는 값:

- `signature`: 머리가 `HWP Document File V3.00`으로 시작하는지
- `password`: 126~127번째 바이트를 수로 읽은 값
- `compressed`: 154번째 바이트
- `pages`, `convert`: 바꾸지 않은 파일에서 `rhwp dump-pages --json`과 `rhwp convert`의 종료 코드
- `flagged_pages`, `flagged_convert`: 암호 칸을 1로 바꾼 사본에서의 종료 코드
- `flagged_plain_pages`, `flagged_plain_convert`: 압축 칸도 0으로 바꾼 사본에서의 종료 코드

문서의 글도 rhwp가 낸 글도 찍지 않는다. 국회 문서는 네트워크를 끊은 짝 이미지 안에서만 연다(Git
Bash에서는 `MSYS_NO_PATHCONV=1`).

    docker run --rm --network none -v <국회 문서 폴더>:/samples:ro -v <이 폴더>:/probe:ro \\
        --entrypoint sh hwp-binary-pair -c \\
        '/app/.venv/bin/python -X utf8 /probe/hwp3_password_flag.py /samples/*.hwp'
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Final

RHWP: Final = "/opt/rhwp/rhwp/rhwp"
SIGNATURE: Final = b"HWP Document File V3.00"
PASSWORD_AT: Final = 126
COMPRESSED_AT: Final = 154


def _exit_code(*args: str) -> int:
    """글꼴을 인터넷에서 받는 기능을 끄고 부른다. 출력은 문서의 글이 섞일 수 있어 버린다."""
    environment = {**os.environ, "RHWP_WEBFONT_OFFLINE": "1"}
    done = subprocess.run(
        [RHWP, *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=environment,
        timeout=300,
        check=False,
    )
    return done.returncode


def _codes(source: Path, folder: Path) -> tuple[int, int]:
    pages = _exit_code("dump-pages", str(source), "--json")
    convert = _exit_code("convert", str(source), str(folder / f"{source.stem}.out.hwp"))
    return pages, convert


def _check(path: Path) -> str:
    data = path.read_bytes()
    password = int.from_bytes(data[PASSWORD_AT : PASSWORD_AT + 2], "little")
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        flagged = bytearray(data)
        flagged[PASSWORD_AT] = 1
        first = folder / "flagged.hwp"
        first.write_bytes(flagged)
        flagged[COMPRESSED_AT] = 0
        second = folder / "flagged_plain.hwp"
        second.write_bytes(flagged)
        plain_codes = _codes(path, folder)
        flagged_codes = _codes(first, folder)
        flagged_plain_codes = _codes(second, folder)
    return (
        f"{path.name}\tsignature={data.startswith(SIGNATURE)} password={password} "
        f"compressed={data[COMPRESSED_AT]} pages={plain_codes[0]} convert={plain_codes[1]} "
        f"flagged_pages={flagged_codes[0]} flagged_convert={flagged_codes[1]} "
        f"flagged_plain_pages={flagged_plain_codes[0]} "
        f"flagged_plain_convert={flagged_plain_codes[1]}"
    )


def main(names: list[str]) -> int:
    for name in sorted(names):
        print(_check(Path(name)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
