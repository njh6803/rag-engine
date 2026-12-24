"""글은 python-hwpx로, 쪽은 rhwp로 읽는 길을 제품의 작업자 이미지 안에서 끝까지 돌려 본다.

따로 잰 것(`../python-hwpx/linux_cost.py`, `measure.mjs`)을 이어도 되는지 보는 시제품이다. 제품의
파서 프로세스처럼 문서마다 새 프로세스를 띄우고 예약 주소 공간을 2048MB로 막는다(`RLIMIT_AS`). 그
안에서 띄우는 rhwp도 같은 한도를 물려받는다. 차례는 이렇다.

1. `rhwp dump-pages`로 쪽마다 놓인 문단을 얻는다.
2. python-hwpx로 연다. 배포용(`hwp5-distribution`)이거나 HWP 3.0(`open-hwp3-unsupported`)이라고
   거부하면 `rhwp convert`가 보통 HWP 5.0으로 바꾼 임시 파일을 연다.
3. 지금의 HWPX 파서처럼 문단과 표를 블록으로 만들고, `align_pages.py`의 방법으로 쪽을 붙인다.

줄마다 찍는 값: `pages_s`, `convert_s`, `read_s`(1, 2의 바꾸기, 여는 것부터 3까지의 초),
`total_s`(파이썬 라이브러리를 가져오는 시간을 뺀 합), `rss_mb`(파이썬과 rhwp가 저마다 실제로 쓴
메모리의 최댓값), `blocks`와 `with_page`(블록 수와 그 가운데 쪽이 붙은 수), `pages`(쪽 수),
`moved`와 `lost`(`align_pages.py`와 같다). 문서의 글은 찍지 않는다. 이미지는 같은 폴더의
`pair.Dockerfile`로 만든다. 저장소 루트에서 돈다(Git Bash에서는 `MSYS_NO_PATHCONV=1`).

    docker run --rm --network none --cpus 2 --memory 3g -e HWPX_NO_UPDATE_CHECK=1 \
        -v <문서 폴더>:/samples:ro -v <7.4.0을 푼 폴더>:/lib740:ro -v <이 폴더>:/probe:ro \
        --entrypoint sh hwp-binary-pair -c 'cp -r /lib740 /tmp/lib740 && \
        /app/.venv/bin/python -X utf8 /probe/pair_run.py /tmp/lib740 /samples <파일 이름> ...'
"""

import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Final

LIMIT: Final = 2048 * 1024 * 1024
RHWP: Final = "/opt/rhwp/rhwp/rhwp"
CONVERTIBLE: Final = frozenset({"hwp5-distribution", "open-hwp3-unsupported"})


def _rhwp(*args: str) -> bytes:
    """글꼴을 인터넷에서 받는 기능을 끄고 부른다. 오류의 글에는 문서의 글이 섞일 수 있어 버린다."""
    environment = {**os.environ, "RHWP_WEBFONT_OFFLINE": "1"}
    done = subprocess.run([RHWP, *args], capture_output=True, env=environment, check=False)
    if done.returncode:
        raise RuntimeError(f"rhwp {args[0]} exit={done.returncode}")
    return done.stdout


def _child(library: str, path: Path) -> None:
    sys.path.insert(0, library)
    resource.setrlimit(resource.RLIMIT_AS, (LIMIT, LIMIT))
    from align_pages import attach
    from hwpx import HwpxDocument
    from hwpx.errors import HwpxError

    data = path.read_bytes()
    started = time.perf_counter()
    layout = json.loads(_rhwp("dump-pages", str(path), "--json"))
    paged = time.perf_counter()
    try:
        document = HwpxDocument.open(data)
        opened = paged
    except HwpxError as error:
        if error.code not in CONVERTIBLE:
            raise
        with tempfile.TemporaryDirectory() as folder:
            converted = Path(folder) / "converted.hwp"
            _rhwp("convert", str(path), str(converted))
            data = converted.read_bytes()
        opened = time.perf_counter()
        document = HwpxDocument.open(data)
    sections = [list(section.paragraphs) for section in document.sections]
    attached = attach(layout, [[p.text or "" for p in section] for section in sections])
    blocks: list[tuple[str, str, int | None]] = []
    for index, section in enumerate(sections):
        for at, paragraph in enumerate(section):
            page = attached.by_text.get((index, at))
            if text := (paragraph.text or "").strip():
                blocks.append(("paragraph", text, page))
            for table in paragraph.tables:
                rows = [
                    " | ".join(" ".join(c.text.split()) for c in row.cells) for row in table.rows
                ]
                if text := "\n".join(row for row in rows if row.strip(" |")):
                    blocks.append(("table", text, page))
    document.close()
    ended = time.perf_counter()
    mine, theirs = (
        resource.getrusage(who).ru_maxrss // 1024
        for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    )
    print(
        f"{path.name}\tpages_s={paged - started:.2f} convert_s={opened - paged:.2f} "
        f"read_s={ended - opened:.2f} total_s={ended - started:.2f} rss_mb={mine}/{theirs} "
        f"blocks={len(blocks)} with_page={sum(page is not None for _, _, page in blocks)} "
        f"pages={layout['pageCount']} moved={attached.moved} lost={attached.lost}",
        flush=True,
    )


def main() -> None:
    library, samples = sys.argv[1], Path(sys.argv[2])
    if sys.argv[3] == "--child":
        _child(library, samples / sys.argv[4])
        return
    for name in sys.argv[3:]:
        command = [sys.executable, "-X", "utf8", __file__, library, str(samples), "--child", name]
        done = subprocess.run(command, timeout=300, check=False)
        if done.returncode:
            print(f"{name}\texit={done.returncode}", flush=True)


if __name__ == "__main__":
    main()
