"""명세(커밋 a5c67ab)의 412행 되돌리기(비우기 뒤 풀어 넣기)에서 떠 둔 tar.gz 가 끝이 잘렸으면 어떻게
되는지 잰다.

volume-tar-mode/run.py 와 같은 데이터베이스 이미지와 같은 꼴이다. ARC 볼륨에 떠 둔 파일과 끝을 자른
사본을 두고, VOL 볼륨을 '올린 뒤의 데이터'로 채운 뒤 명세의 비우기와 풀어 넣기를 그대로 친다.
돌리기: uv run python .scratch/backup-upgrade/probes/volume-tar-truncated/run.py
"""

import random
import subprocess

IMG = (
    "pgvector/pgvector:0.8.7-pg18-trixie"
    "@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2"
)
TAG = f"specreview-b2-{random.randrange(10**6)}"
ARC, VOL = f"{TAG}-arc", f"{TAG}-vol"
STEPS = [
    (
        "1. 떠 둔 파일과 끝을 자른 사본을 만든다",
        f"{ARC}:/arc",
        "mkdir -p /src/sub && for i in 1 2 3 4 5 6 7 8; do "
        "head -c 300000 /dev/urandom > /src/sub/f$i.bin; done; "
        "tar czf /arc/full.tar.gz --directory=/src . && size=$(stat -c %s /arc/full.tar.gz) && "
        "head -c $((size / 2)) /arc/full.tar.gz > /arc/trunc.tar.gz && ls -ln /arc",
    ),
    (
        "2. VOL 을 올린 뒤의 데이터로 채운다",
        f"{VOL}:/to",
        "echo upgraded-data > /to/new-release.txt; ls -A /to",
    ),
    (
        "3. 명세의 비우기",
        f"{VOL}:/to",
        "find /to -mindepth 1 -delete; echo find_exit=$?; ls -A /to | wc -l",
    ),
]


def docker(*args: str, script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def run(title: str, mounts: list[str], script: str) -> None:
    print(f"== {title}")
    print(f"+ sh -s <<< {script!r}")
    args = ["run", "--rm", "-i"]
    for mount in mounts:
        args += ["-v", mount]
    done = docker(*args, "--entrypoint", "sh", IMG, "-s", script=script)
    for line in (done.stdout + done.stderr).splitlines():
        print(f"    {line}")
    print(f"    container_exit={done.returncode}")


def main() -> None:
    print(f"image={IMG}")
    try:
        for title, mount, script in STEPS:
            run(title, [mount], script)
        run(
            "4. 명세의 풀어 넣기를 잘린 사본으로",
            [f"{VOL}:/to", f"{ARC}:/from:ro"],
            "tar xzf /from/trunc.tar.gz --directory=/to; echo tar_exit=$?; "
            "ls -A /to/sub | wc -l; ls -A /to",
        )
        run(
            "5. 풀어 넣기 전에 읽어만 보는 꼴",
            [f"{ARC}:/from:ro"],
            "tar tzf /from/trunc.tar.gz > /dev/null; echo trunc_list_exit=$?; "
            "tar tzf /from/full.tar.gz > /dev/null; echo full_list_exit=$?",
        )
    finally:
        for name in (ARC, VOL):
            gone = subprocess.run(
                ["docker", "volume", "rm", name], capture_output=True, check=False
            )
            print(f"volume rm {name}: {gone.returncode}")


if __name__ == "__main__":
    main()
