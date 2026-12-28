"""rhwp가 쓰는 파일의 크기를 운영체제의 한도로 묶으면 rhwp가 어떻게 끝나는지 본다.

제품은 rhwp의 표준 출력을 임시 폴더의 파일로 받는다. 그 폴더는 단독 설치에서 메모리에 있어, rhwp가
쓰는 만큼 메모리가 든다. 이 프로브는 리눅스의 파일 크기 한도(`RLIMIT_FSIZE`)를 건 프로세스가 띄운
rhwp가 한도에서 멈추는지, 그때의 종료 코드가 무엇인지 본다(hwp-binary 명세, 2026-12-24).

문서마다 두 번 돌린다. 한 번은 한도 없이, 한 번은 한도를 걸고 돌린다. 한도는 자식 프로세스가
물려받으므로 이 프로브가 제 프로세스에 걸고 rhwp를 띄운다. 한도 없는 쪽을 모두 돌린 뒤에 건다.

줄마다 찍는 값:

- `free_code`, `free_kb`: 한도 없이 돌린 `rhwp dump-pages --json`의 종료 코드와 출력의 크기
- `limit_kb`: 건 한도
- `capped_code`, `capped_kb`: 한도를 걸고 돌린 같은 명령의 종료 코드와 남은 출력의 크기.
  종료 코드가 음수이면 그 번호의 신호로 끝난 것이다(25는 `SIGXFSZ`다)

문서의 글도 rhwp가 낸 글도 찍지 않는다. 문서는 공개 평가 묶음(`evals/public-docs/`)의 HWPX이고,
네트워크를 끊은 짝 이미지 안에서 돌린다(Git Bash에서는 `MSYS_NO_PATHCONV=1`).

    docker run --rm --network none -v <저장소>/evals/public-docs/documents/reports:/docs:ro \\
        -v <이 폴더>:/probe:ro --entrypoint sh hwp-binary-pair -c \\
        '/app/.venv/bin/python -X utf8 /probe/rhwp_file_limit.py 64 /docs/*.hwpx'
"""

import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Final

RHWP: Final = "/opt/rhwp/rhwp/rhwp"


def _dump(source: Path, output: Path) -> tuple[int, int]:
    """글꼴을 인터넷에서 받는 기능을 끄고 부른다. 종료 코드와 출력의 크기(KB)를 돌려준다."""
    environment = {**os.environ, "RHWP_WEBFONT_OFFLINE": "1"}
    with output.open("wb") as stream:
        done = subprocess.run(
            [RHWP, "dump-pages", str(source), "--json"],
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.DEVNULL,
            env=environment,
            timeout=300,
            check=False,
        )
    return done.returncode, output.stat().st_size // 1024


def main(limit_kb: int, names: list[str]) -> int:
    sources = [Path(name) for name in sorted(names)]
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        free = [_dump(source, folder / "free.json") for source in sources]
        limit = limit_kb * 1024
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
        capped = [_dump(source, folder / "capped.json") for source in sources]
    for index, (before, after) in enumerate(zip(free, capped, strict=True), start=1):
        print(
            f"doc-{index:02d}\tfree_code={before[0]} free_kb={before[1]} limit_kb={limit_kb} "
            f"capped_code={after[0]} capped_kb={after[1]}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), sys.argv[2:]))
