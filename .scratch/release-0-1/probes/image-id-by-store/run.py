"""release-0-1 명세의 프로브. 이미지를 두는 방식(저장소)이 다른 Docker로 이미지를 옮기면, 설치 안내
"폐쇄망 설치"의 ID 견주기가 멀쩡한 이미지를 다르다고 하는지 본다.

    uv run python .scratch/release-0-1/probes/image-id-by-store/run.py [--out <출력 파일>]

Docker 엔진 셋을 저마다 빈 컨테이너로 띄운다(Docker 안의 Docker). 29.9.2를 새로 깐 것, 28.3.3을 새로
깐 것, 29.9.2이지만 옛 저장소를 쓰게 한 것(28에서 올린 서버가 이렇다)이다. 셋이 저마다 받는 기계가
되어 이미지 하나를 받아 안내의 명령으로 담고, 셋이 저마다 빈 싣는 기계가 되어 싣고 견준다. 견주는
값은 안내가 지금 쓰는 ID와, 바꿀 후보 둘(파일 층의 목록, 실행 설정)이다. 실은 뒤에 이름은 같고
내용이 다른 이미지로 바꿔 놓고 다시 견주어, 후보가 틀린 이미지를 잡는지도 본다. digest로만 부르는
이미지를 이름을 다시 붙이지 않고 옮기면 그 이름으로 찾을 수 있는지도 본다.

필요한 것: Docker(높은 권한의 컨테이너를 띄운다)와 인터넷. `docker:29.9.2-dind`와
`docker:28.3.3-dind`를 받고, 띄운 엔진 안에서 `alpine`을 받는다. 몇 분 걸린다. 이름이
`rag-image-id-probe-`로 시작하는 컨테이너와 볼륨을 만들고, 끝나면 그것과 이번에 받은 이미지를
지운다. 띄운 엔진은 컨테이너 안의 소켓으로만 부르고 포트를 열지 않는다.
"""

import argparse
import secrets
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final, NamedTuple, TextIO

HERE: Final = Path(__file__).resolve().parent
DIGEST: Final = "sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e"
PINNED: Final = f"alpine@{DIGEST}"
LOCAL: Final = f"rag-engine-offline/alpine:{DIGEST.removeprefix('sha256:')[:12]}"
TAGGED: Final = "alpine:3.25.1"
HASHED: Final = "| sha256sum | cut -d' ' -f1"
WAYS: Final = (
    ("ID(안내의 지금 명령)", "ids", "docker image inspect --format '{{.Id}}' \"$image\""),
    (
        "파일 층의 목록",
        "layers",
        f"docker image inspect --format '{{{{json .RootFS.Layers}}}}' \"$image\" {HASHED}",
    ),
    (
        "실행 설정",
        "config",
        f"docker image inspect --format '{{{{json .Config}}}}' \"$image\" {HASHED}",
    ),
)


class Engine(NamedTuple):
    label: str
    image: str
    flags: tuple[str, ...] = ()


NEW: Final = (
    "docker:29.9.2-dind@sha256:9e79b879b177fbd72c34376a3dd3d91747da5db49e1f560f76aea59561471977"
)
OLD: Final = (
    "docker:28.3.3-dind@sha256:a56b3bdde89315ed2cc0e4906e582b5033d93bf20d9cb9510c2cdd4e7f7690b1"
)
ENGINES: Final = (
    Engine("29.9.2 새 설치", NEW),
    Engine("28.3.3 새 설치", OLD),
    Engine("29.9.2 옛 저장소", NEW, ("--feature", "containerd-snapshotter=false")),
)


class Log:
    def __init__(self, handle: TextIO) -> None:
        self.handle = handle

    def line(self, text: str) -> None:
        print(text, flush=True)
        self.handle.write(text + "\n")
        self.handle.flush()


def attempt(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)


def run(*command: str) -> str:
    done = attempt(*command)
    if done.returncode != 0:
        raise RuntimeError(f"{' '.join(command[:3])} 실패: {done.stderr.strip()[-400:]}")
    return done.stdout.strip()


def inside(container: str, script: str) -> str:
    return run("docker", "exec", container, "sh", "-c", script)


@contextmanager
def started(name: str, engine: Engine) -> Iterator[str]:
    """엔진을 띄워 그 컨테이너의 이름을 준다. 뜨지 않았거나 도중에 끊겨도 컨테이너를 지운다."""
    container = f"{name}-{secrets.token_hex(3)}"
    try:
        run(
            *("docker", "run", "-d", "--privileged", "--name", container, "-v", f"{name}:/share"),
            *(engine.image, "dockerd", "--host=unix:///var/run/docker.sock", *engine.flags),
        )
        for _ in range(120):
            if attempt("docker", "exec", container, "docker", "info").returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError(f"{engine.label}이 뜨지 않는다")
        yield container
    finally:
        attempt("docker", "rm", "-f", "-v", container)


def listing(value: str, names: str) -> str:
    return f'for image in {names}; do echo "$({value}) $image"; done'


def facts(container: str, image: str) -> str:
    template = "ID {{.Id}}, RepoTags {{json .RepoTags}}, RepoDigests {{json .RepoDigests}}"
    return inside(container, f"docker image inspect --format '{template}' {image}")


def receive(log: Log, name: str, engine: Engine, folder: str) -> None:
    with started(name, engine) as container:
        info = "{{.ServerVersion}}, 저장소 {{.Driver}} {{json .DriverStatus}}"
        log.line(f"{engine.label}: 엔진 {inside(container, f"docker info --format '{info}'")}")
        inside(
            container, f"mkdir -p {folder} && docker pull -q {PINNED} && docker pull -q {TAGGED}"
        )
        inside(container, f"docker tag {PINNED} {LOCAL}")
        save = f'IMAGES="{LOCAL} {TAGGED}"; docker save -o rag-engine-images.tar $IMAGES'
        save += " && sha256sum rag-engine-images.tar > rag-engine-images.tar.sha256"
        inside(container, f"cd {folder} && {save}")
        for _, suffix, value in WAYS:
            made = listing(value, f"{LOCAL} {TAGGED}")
            inside(container, f"cd {folder} && {made} > rag-engine-images.{suffix}")
        inside(container, f"cd {folder} && docker save -o by-digest.tar {PINNED}")
        for image in (LOCAL, TAGGED):
            log.line(f"  {image}: {facts(container, image)}")


def compare(container: str, folder: str, suffix: str, value: str) -> str:
    names = f"$(cut -d' ' -f2 rag-engine-images.{suffix})"
    check = f"{listing(value, names)} | diff - rag-engine-images.{suffix} && echo 같다"
    done = attempt("docker", "exec", container, "sh", "-c", f"cd {folder} && {check}")
    return "같다" if done.stdout.strip() == "같다" else "다르다"


def load(log: Log, name: str, engine: Engine, folder: str) -> None:
    with started(name, engine) as container:
        check = "sha256sum -c rag-engine-images.tar.sha256 && docker load -i rag-engine-images.tar"
        inside(container, f"cd {folder} && {check}")
        found = [f"{label} {compare(container, folder, *way)}" for label, *way in WAYS]
        inside(container, f"tar -c -C /etc hostname | docker import - {TAGGED}")
        swapped = [f"{label} {compare(container, folder, *way)}" for label, *way in WAYS]
        log.line(f"  {engine.label}에 싣기: {', '.join(found)}")
        log.line(f"    한 이름을 다른 이미지로 바꾼 뒤: {', '.join(swapped)}")


def load_by_digest(log: Log, name: str, engine: Engine, folder: str) -> None:
    with started(name, engine) as container:
        said = inside(container, f"cd {folder} && docker load -i by-digest.tar").splitlines()[-1]
        by_name = attempt("docker", "exec", container, "docker", "image", "inspect", PINNED)
        found = "있다" if by_name.returncode == 0 else "없다"
        left = facts(container, "$(docker image ls -aq)")
        log.line(
            f"  {engine.label}에 싣기: 그 이름으로 찾으면 {found}. {left}. 싣는 명령의 말: {said}"
        )


def measure(log: Log, name: str) -> None:
    log.line("== 받는 기계 셋: 이미지를 받아 안내의 명령으로 담는다")
    for number, engine in enumerate(ENGINES):
        receive(log, name, engine, f"/share/{number}")
    log.line("== 싣는 기계 셋: 안내의 명령으로 싣고 견준다")
    for number, receiver in enumerate(ENGINES):
        log.line(f"{receiver.label}에서 담은 파일")
        for engine in ENGINES:
            load(log, name, engine, f"/share/{number}")
    log.line(f"== 이름을 다시 붙이지 않고 {PINNED[:20]}…로 담은 파일")
    for number, receiver in enumerate(ENGINES):
        log.line(f"{receiver.label}에서 담은 파일")
        for engine in ENGINES:
            load_by_digest(log, name, engine, f"/share/{number}")


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    name = f"rag-image-id-probe-{secrets.token_hex(4)}"
    with arguments.out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        pulled = [
            image for image in (NEW, OLD) if attempt("docker", "image", "inspect", image).returncode
        ]
        try:
            for image in pulled:
                run("docker", "pull", "-q", image)
            run("docker", "volume", "create", name)
            measure(log, name)
        finally:
            attempt("docker", "volume", "rm", name)
            for image in pulled:
                attempt("docker", "image", "rm", image)
            left = run("docker", "ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}")
            left += run("docker", "volume", "ls", "--filter", f"name={name}", "-q")
            log.line(f"-- 치우기: 남은 컨테이너와 볼륨 {left or '없음'} --")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
