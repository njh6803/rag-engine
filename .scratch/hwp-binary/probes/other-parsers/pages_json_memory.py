"""rhwp의 출력(JSON)을 파이썬으로 읽을 때 메모리를 얼마나 쓰는지 잰다.

hwp-binary 명세가 rhwp 출력의 크기 상한을 정하려고 쟀다(2026-12-24). 두 가지로 돈다. 문서의 글과
JSON의 키는 찍지 않는다. 찍는 것은 파일 이름과 수뿐이다.

1. 인자로 받은 JSON 파일마다 `json.loads`로 통째로 읽고, 읽는 동안 파이썬이 잡은 메모리의 가장 큰
   값(`tracemalloc`)을 찍는다(출력 `pages_json_memory_out.txt`).

   - `size_kb`: 파일의 크기
   - `peak_kb`: 읽는 동안 파이썬이 잡은 메모리의 가장 큰 값. 파일의 바이트와 푼 글과 만든 객체를
     모두 센다
   - `ratio`: `peak_kb`를 `size_kb`로 나눈 값

2. `--capped <몇 벌> <파일>`은 상한만 한 출력을 흉내 낸다. 그 파일의 JSON을 `<몇 벌>`만큼 이어 붙여
   배열 하나로 만들고, 제품의 파서처럼 예약 주소 공간을 2048MB로 막은 뒤(`RLIMIT_AS`) 통째로 읽는다
   (출력 `pages_json_memory_cap_out.txt`). 실제 문서의 출력이 아니라 같은 출력을 되풀이한 것이다.

   - `size_kb`: 이어 붙인 JSON의 크기
   - `loaded`: 한도 안에서 끝까지 읽었는지
   - `as_mb`: 예약한 주소 공간의 최댓값(`VmPeak`). 제품의 한도가 세는 값이다
   - `rss_mb`: 실제로 쓴 메모리의 최댓값(`VmHWM`)

`measure.mjs`가 남긴 JSON을 읽는다. 표본은 네트워크를 끊은 컨테이너 안에서만 연다. 리눅스에서만
돈다.

    docker run --rm --network none -v <JSON 폴더>:/data:ro -v <이 폴더>:/probe:ro \\
        hwp-binary-pair python3 -I /probe/pages_json_memory.py /data/<파일>...
    docker run --rm --network none -v <JSON 폴더>:/data:ro -v <이 폴더>:/probe:ro \\
        hwp-binary-pair python3 -I /probe/pages_json_memory.py --capped 15 /data/<파일>
"""

import json
import resource
import sys
import tracemalloc
from pathlib import Path
from typing import Final

LIMIT_MB: Final = 2048


def _measure(path: Path) -> str:
    size = path.stat().st_size
    tracemalloc.start()
    raw = path.read_bytes()
    loaded: object = json.loads(raw)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    del raw, loaded
    return f"{path.name}\tsize_kb={size // 1024} peak_kb={peak // 1024} ratio={peak / size:.1f}"


def _status_mb(key: str) -> int:
    for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
        if line.startswith(key + ":"):
            return int(line.split()[1]) // 1024
    return 0


def _measure_capped(path: Path, copies: int) -> str:
    joined = b"[" + b",".join([path.read_bytes()] * copies) + b"]"
    limit = LIMIT_MB * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    try:
        loaded: object = json.loads(joined)
    except MemoryError:
        ok = False
    else:
        ok = True
        del loaded
    return (
        f"{path.name} x{copies}\tsize_kb={len(joined) // 1024} limit_mb={LIMIT_MB} loaded={ok} "
        f"as_mb={_status_mb('VmPeak')} rss_mb={_status_mb('VmHWM')}"
    )


def main() -> int:
    print(f"python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
    if sys.argv[1:2] == ["--capped"]:
        print(_measure_capped(Path(sys.argv[3]), int(sys.argv[2])), flush=True)
        return 0
    for name in sys.argv[1:]:
        print(_measure(Path(name)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
