"""diag-bundle 명세의 프로브. 진단 묶음을 서버 밖으로 꺼내는 길과, 묶음 볼륨이 붙지 않은
컨테이너에서 파일을 쓰려 할 때 나는 오류를 실제 서버 이미지로 잰다.

    uv run python .scratch/diag-bundle/probes/bundle-extract/run.py [--image <서버 이미지>]
    [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경(Docker, Compose, 이미지의 ID와 이미지가 정한 사용자)을 찍는다.
1. 아무것도 띄우지 않은 새 프로젝트에서 `docker compose run --rm --no-deps -T server`로 볼륨에 표본
   파일을 쓴다. 임시 이름(`.partial`)으로 쓰고 이름을 바꾼다.
2. 서버 컨테이너가 없을 때 `docker compose cp`로 꺼내기.
3. `docker compose up --no-start --no-deps server`로 컨테이너를 만들기만 한 뒤 `docker compose cp`로
   꺼내기.
4. 서버 컨테이너를 지운 뒤 `docker compose run --rm --no-deps -T server cat <파일>`의 표준 출력으로
   꺼내기.
5. 볼륨을 붙이지 않은 컨테이너(읽기 전용 루트)에서 이미지에 있는 폴더와 없는 폴더에 쓰기.
6. 치우기.

묶음 볼륨이 붙을 자리는 이 이미지에 아직 없는 `/diag` 대신, 이미지가 사용자 번호 10001의 것으로
만들어 둔 `/backups`를 쓴다(같은 폴더 `compose.yaml`). 새 볼륨의 소유와 쓰기, 서버가 도는 동안과
멈춘 동안의 `docker compose cp`는 backup-upgrade 프로브 `standalone-bundle`이 이미 쟀고 여기서는
다시 재지 않는다.

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 꺼낸 파일은 바이트 수와 sha256만 찍는다. 명령과
그 출력은 `$ `, `  out| `, `  err| `, `  종료 코드 N`으로 찍는다. 출력에서 `<프로브>`는 이 폴더,
`<작업>`은 꺼낸 파일을 두는 임시 폴더다.

필요한 것: Docker Engine과 Docker Compose, 로컬에 있는 서버 이미지(내려받지 않는다). 호스트 포트를
열지 않고 바깥 네트워크를 쓰지 않는다.

만드는 것: Docker 프로젝트 `rag-diag-probe-extract-<무작위 8자>`(볼륨 하나와 네트워크 하나). 끝나면
그 프로젝트만 `down -v --remove-orphans`로 내리고 임시 폴더를 지운다.
"""

import argparse
import hashlib
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import IO, Final

HERE: Final = Path(__file__).resolve().parent
COMPOSE_FILE: Final = HERE / "compose.yaml"
DEFAULT_IMAGE: Final = "rag-engine-test/rag-engine-server:0.1.0-rc.1"
SAMPLE: Final = "/backups/rag-engine-diag-sample.json"
RUN: Final = ("run", "--rm", "--no-deps", "-T")
MAX_LINES: Final = 30

# 컨테이너 안에서 표본 파일을 쓴다. 제품이 쓸 차례(임시 이름으로 만들고, 다 쓴 뒤 이름을 바꾼다)를
# 따른다.
WRITE_SAMPLE: Final = f"""
import hashlib, os
path = {SAMPLE!r}
data = os.urandom(300000)
with open(os.open(path + ".partial", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
    handle.write(data)
    handle.flush()
    os.fsync(handle.fileno())
os.rename(path + ".partial", path)
info = os.stat(path)
print(f"uid={{os.getuid()}} owner={{info.st_uid}}:{{info.st_gid}} mode={{info.st_mode & 0o777:o}}")
print(f"size={{info.st_size}} sha256={{hashlib.sha256(data).hexdigest()}}")
"""

# 컨테이너 안에서 폴더 하나에 새 파일을 만들려 해 보고, 난 오류의 이름을 찍는다.
TRY_WRITE: Final = """
import errno, os, sys
folder = sys.argv[1]
print(f"uid={os.getuid()} isdir={os.path.isdir(folder)} access_w={os.access(folder, os.W_OK)}")
if os.path.isdir(folder):
    info = os.stat(folder)
    print(f"owner={info.st_uid}:{info.st_gid} mode={info.st_mode & 0o777:o}")
try:
    fd = os.open(os.path.join(folder, "probe.json.partial"), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
except OSError as error:
    print(f"write={type(error).__name__} {errno.errorcode.get(error.errno)} {error.strerror}")
else:
    os.close(fd)
    print("write=ok")
"""


class Probe:
    def __init__(self, image: str, out: IO[str], work: Path) -> None:
        self.image: Final = image
        self._out = out
        self._work = work
        self.project: Final = f"rag-diag-probe-extract-{secrets.token_hex(4)}"

    def say(self, text: str = "") -> None:
        print(text)
        self._out.write(text + "\n")

    def _shown(self, text: str) -> str:
        return text.replace(str(self._work), "<작업>").replace(str(HERE), "<프로브>")

    def run(
        self, *command: str, binary_out: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        """명령을 돌려 찍는다. `binary_out`을 주면 표준 출력을 그 파일에 쓰고 바이트 수만 찍는다."""
        environment = {**os.environ, "PROBE_PROJECT": self.project, "PROBE_IMAGE": self.image}
        self.say("$ " + self._shown(" ".join(command)))
        done = subprocess.run(command, capture_output=True, env=environment, check=False)
        if binary_out is None:
            self._lines("out", done.stdout)
        else:
            binary_out.write_bytes(done.stdout)
            self.say(f"  out| <표준 출력 {len(done.stdout)}바이트를 파일로 받았다>")
        self._lines("err", done.stderr)
        self.say(f"  종료 코드 {done.returncode}")
        return done

    def _lines(self, label: str, raw: bytes) -> None:
        lines = raw.decode("utf-8", errors="replace").splitlines()
        for line in lines[:MAX_LINES]:
            self.say(f"  {label}| {self._shown(line.rstrip())}")
        if len(lines) > MAX_LINES:
            self.say(f"  {label}| <{len(lines) - MAX_LINES}줄 더>")

    def compose(
        self, *args: str, binary_out: Path | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        return self.run("docker", "compose", "-f", str(COMPOSE_FILE), *args, binary_out=binary_out)

    def states(self) -> None:
        self.compose("ps", "-a", "--format", "{{.Service}}|{{.State}}")

    def describe(self, path: Path) -> None:
        if not path.is_file():
            self.say(f"  꺼낸 파일: 없음({self._shown(str(path))})")
            return
        data = path.read_bytes()
        self.say(f"  꺼낸 파일: size={len(data)} sha256={hashlib.sha256(data).hexdigest()}")


def measure(probe: Probe, work: Path) -> None:
    probe.say("## 0. 환경")
    probe.run(
        "docker", "version", "--format", "client={{.Client.Version}} server={{.Server.Version}}"
    )
    probe.run("docker", "compose", "version", "--short")
    probe.run(
        "docker",
        "image",
        "inspect",
        "--format",
        "id={{.Id}} user={{.Config.User}} revision="
        '{{index .Config.Labels "org.opencontainers.image.revision"}}',
        probe.image,
    )

    probe.say()
    probe.say("## 1. 새 프로젝트에서 run 으로 볼륨에 표본 파일 쓰기")
    probe.states()
    probe.compose(*RUN, "server", "python", "-c", WRITE_SAMPLE)
    probe.compose(*RUN, "server", "ls", "-ln", "/backups")
    probe.states()

    probe.say()
    probe.say("## 2. 서버 컨테이너가 없을 때 docker compose cp 로 꺼내기")
    absent = work / "absent"
    absent.mkdir()
    probe.compose("cp", f"server:{SAMPLE}", str(absent))
    probe.describe(absent / Path(SAMPLE).name)

    probe.say()
    probe.say("## 3. 컨테이너를 만들기만 한 뒤 docker compose cp 로 꺼내기")
    created = work / "created"
    created.mkdir()
    probe.compose("up", "--no-start", "--no-deps", "server")
    probe.states()
    probe.compose("cp", f"server:{SAMPLE}", str(created))
    probe.describe(created / Path(SAMPLE).name)
    probe.states()

    probe.say()
    probe.say("## 4. 서버 컨테이너를 지운 뒤 run 의 표준 출력으로 꺼내기")
    probe.compose("rm", "-sf", "server")
    probe.states()
    piped = work / "piped.json"
    probe.compose(*RUN, "server", "cat", SAMPLE, binary_out=piped)
    probe.describe(piped)
    probe.say("  (-T 없이)")
    plain = work / "plain.json"
    probe.compose("run", "--rm", "--no-deps", "server", "cat", SAMPLE, binary_out=plain)
    probe.describe(plain)

    probe.say()
    probe.say("## 5. 볼륨을 붙이지 않은 컨테이너에서 쓰기")
    probe.say("  (이미지에 있는 폴더, 볼륨 없음)")
    probe.compose(*RUN, "server-novolume", "python", "-c", TRY_WRITE, "/backups")
    probe.say("  (없는 폴더)")
    probe.compose(*RUN, "server-novolume", "python", "-c", TRY_WRITE, "/diag")
    probe.say("  (볼륨이 붙은 폴더, 대조)")
    probe.compose(*RUN, "server", "python", "-c", TRY_WRITE, "/backups")


def main() -> int:
    parser = argparse.ArgumentParser(description="진단 묶음을 꺼내는 길을 재는 프로브")
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="rag-diag-probe-extract-"))
    with arguments.out.open("w", encoding="utf-8", newline="\n") as out:
        probe = Probe(arguments.image, out, work)
        try:
            measure(probe, work)
        finally:
            probe.say()
            probe.say("## 6. 치우기")
            probe.compose("down", "-v", "--remove-orphans")
            shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
