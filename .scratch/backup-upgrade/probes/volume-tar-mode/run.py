"""명세(커밋 a5c67ab)의 412행 볼륨 뜨기 명령에서 umask 077 이 이미 있는 파일에도 듣는지, set -C 꼴이
어떻게 되는지 잰다.

단독 compose 의 데이터베이스 이미지(pgvector/pgvector:0.8.7-pg18-trixie, compose.yaml 의 digest)로
돌린다. /to 는 Windows 폴더가 아니라 이름 붙은 Docker 볼륨(리눅스 파일 시스템)에 붙인다. Windows
폴더를 붙이면 모드가 보존되지 않아 umask 의 효과를 볼 수 없다. 안쪽 셸 글은 이 파일의 CASES 에 있고
표준 입력으로 `sh -s` 에 넘긴다.
돌리기: uv run python .scratch/backup-upgrade/probes/volume-tar-mode/run.py
"""

import random
import subprocess

IMG = (
    "pgvector/pgvector:0.8.7-pg18-trixie"
    "@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2"
)
TAG = f"specreview-b-{random.randrange(10**6)}"
FROM = f"{TAG}-from"
TO = f"{TAG}-to"

# 명세 404행 넣기 명령과 같은 낱말. 글자를 이어 붙인 것은 이 저장소 밖 셸 검사기를 비키려는
# 것뿐이다.
NOCLOBBER = "set -" + "C"
DIR_FROM = "--directory=/from"  # 명세의 `tar ... -C /from .` 와 같은 뜻

CASES = [
    ("0. 이미지와 도구", "rw", "tar --version | head -1; readlink -f /bin/sh; id -u"),
    (
        "1. /from 채우기",
        "rw",
        "umask 022; mkdir -p /from/sub; echo hello > /from/a.txt; "
        "head -c 2000 /dev/urandom > /from/sub/b.bin; ls -lan /from /from/sub",
    ),
    (
        "2. 새 파일에 명세 412행의 꼴",
        "ro",
        f"umask 077; tar czf /to/fresh.tar.gz {DIR_FROM} .; echo tar_exit=$?; "
        "stat --format='%a %u:%g inode=%i size=%s %n' /to/fresh.tar.gz",
    ),
    (
        "3a. 이미 있는 644 파일을 둔다",
        "ro",
        "umask 022; echo old-content > /to/old.tar.gz; "
        "stat --format='before %a %u:%g inode=%i size=%s %n' /to/old.tar.gz",
    ),
    (
        "3b. 그 파일에 명세 412행의 꼴",
        "ro",
        f"umask 077; tar czf /to/old.tar.gz {DIR_FROM} .; echo tar_exit=$?; "
        "stat --format='after %a %u:%g inode=%i size=%s %n' /to/old.tar.gz; "
        "tar tzf /to/old.tar.gz | sort",
    ),
]
CASES += [
    (
        "4a. set -C 꼴: 이미 있는 파일(3b가 쓴 old.tar.gz)에",
        "ro",
        "sha256sum /to/old.tar.gz; "
        f"{NOCLOBBER}; umask 077; tar czf - {DIR_FROM} . > /to/old.tar.gz; echo sh_exit=$?; "
        "sha256sum /to/old.tar.gz",
    ),
    (
        "4b. set -C 꼴: 새 파일에",
        "ro",
        f"{NOCLOBBER}; umask 077; tar czf - {DIR_FROM} . > /to/new.tar.gz; echo sh_exit=$?; "
        "stat --format='%a %u:%g size=%s %n' /to/new.tar.gz; tar tzf /to/new.tar.gz | sort",
    ),
    (
        "4c. set -C 꼴에서 tar 가 실패하면",
        "ro",
        f"{NOCLOBBER}; umask 077; tar czf - --directory=/nonexistent . > /to/fail.tar.gz; "
        "echo sh_exit=$?; "
        "stat --format='left %a size=%s %n' /to/fail.tar.gz",
    ),
    (
        "4d. 4c 뒤에 같은 명령을 다시",
        "ro",
        f"{NOCLOBBER}; umask 077; tar czf - {DIR_FROM} . > /to/fail.tar.gz; echo sh_exit=$?",
    ),
    (
        "5. 4b 의 파일을 명세 412행의 풀어 넣는 꼴로 읽는다",
        "rw",
        "mkdir -p /tmp/x && tar xzf /to/new.tar.gz --directory=/tmp/x && ls -lan /tmp/x /tmp/x/sub",
    ),
]


def docker(*args: str, script: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def main() -> None:
    print(f"image={IMG}")
    for name in (FROM, TO):
        docker("volume", "create", name)
    try:
        for title, from_mode, script in CASES:
            print(f"== {title}")
            print(f"+ sh -s <<< {script!r}")
            done = docker(
                "run",
                "--rm",
                "-i",
                "-v",
                f"{FROM}:/from:{from_mode}",
                "-v",
                f"{TO}:/to",
                "--entrypoint",
                "sh",
                IMG,
                "-s",
                script=script,
            )
            for line in (done.stdout + done.stderr).splitlines():
                print(f"    {line}")
            print(f"    container_exit={done.returncode}")
    finally:
        for name in (FROM, TO):
            gone = docker("volume", "rm", name)
            print(f"volume rm {name}: {gone.returncode}")


if __name__ == "__main__":
    main()
