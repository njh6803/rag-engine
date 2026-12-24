"""python-hwpx가 HWP 5.0을 읽는 데 드는 시간과 메모리를 작업자 이미지(리눅스) 안에서 잰다.

제품의 파서 프로세스와 같은 조건을 만든다. 파일마다 새 프로세스를 띄우고, 그 안에서 예약 주소
공간을 2048MB로 막은 뒤(`RLIMIT_AS`. 제품의 `parse_memory_mb` 기본값) 지금의 HWPX 파서에 바이트를
넣는다. 파일마다 걸린 시간, 실제로 쓴 메모리의 최댓값(`VmHWM`), 예약한 주소 공간의 최댓값(`VmPeak`),
블록 수, 글의 해시(`read_hwp5.py`의 `text_hash`와 같은 셈)를 찍는다. 문서의 글은 찍지 않는다.

이미지에 든 라이브러리는 6.11.0이다. 7.4.0으로 잴 때는 순수 파이썬인 그 패키지를 푼 폴더를 읽기
전용으로 붙이고, 컨테이너 안으로 복사한 뒤 그 자리를 첫 인자로 준다. Windows 폴더에 둔 채로 재면
라이브러리가 늦게 가져오는 모듈의 파일을 읽는 시간이 파싱 시간에 섞인다. 저장소 루트에서 돈다(Git
Bash에서는 `MSYS_NO_PATHCONV=1`).

    docker run --rm --network none --cpus 2 --memory 3g -e HWPX_NO_UPDATE_CHECK=1 \
        -v <표본 폴더>:/samples:ro -v <7.4.0을 푼 폴더>:/lib740:ro -v <이 폴더>:/probe:ro \
        --entrypoint sh rag-engine-ci/rag-engine-worker:ci -c 'cp -r /lib740 /tmp/lib740 && \
        /app/.venv/bin/python -X utf8 /probe/linux_cost.py /tmp/lib740 /samples [<이름> ...]'

이미지에 든 버전으로 잴 때는 첫 인자를 `-`로 준다.
"""

import hashlib
import resource
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path

LIMIT = 2048 * 1024 * 1024


def child(library: str, path: Path) -> None:
    if library != "-":
        sys.path.insert(0, library)
    resource.setrlimit(resource.RLIMIT_AS, (LIMIT, LIMIT))
    from rag_engine.adapters.parsers.hwpx_parser import HwpxParser
    from rag_engine.domain.media_types import HWPX_MIME
    from rag_engine.domain.parsing import ParserLimits

    data = path.read_bytes()
    started = time.perf_counter()
    blocks = HwpxParser().parse(data, HWPX_MIME, ParserLimits(max_pages=1000))
    seconds = time.perf_counter() - started
    joined = "\x1e".join(f"{block.kind.value}\x1f{block.text}" for block in blocks)
    status = Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
    memory = {line.split(":")[0]: int(line.split()[1]) // 1024 for line in status if " kB" in line}
    print(
        f"{path.name}\thwpx={version('python-hwpx')}\tseconds={seconds:.2f}"
        f"\trss_mb={memory['VmHWM']}\tpeak_mb={memory['VmPeak']}\tblocks={len(blocks)}"
        f"\ttext_hash={hashlib.sha256(joined.encode()).hexdigest()[:16]}",
        flush=True,
    )


def main() -> None:
    library, samples = sys.argv[1], Path(sys.argv[2])
    if len(sys.argv) > 4 and sys.argv[3] == "--child":
        child(library, Path(sys.argv[4]))
        return
    names = sys.argv[3:] or [
        path.stem for path in sorted(samples.glob("*.hwp"), key=lambda path: path.stat().st_size)
    ]
    for name in names:
        path = samples / f"{name}.hwp"
        command = [sys.executable, "-X", "utf8", __file__, library, str(samples), "--child"]
        done = subprocess.run([*command, str(path)], timeout=300, check=False)
        if done.returncode:
            print(f"{path.name}\texit={done.returncode}", flush=True)


if __name__ == "__main__":
    main()
