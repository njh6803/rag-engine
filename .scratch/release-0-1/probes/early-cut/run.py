"""release-0-1 명세의 프로브. 크기 상한을 넘는 업로드를 다 받기 전에 끊으면 보내는 프로그램이 무엇을
받는지, 서버가 얼마를 받고 `/tmp`를 얼마나 쓰는지를 본다.

    uv run python .scratch/release-0-1/probes/early-cut/run.py [--port 55643]
    [--image <서버 이미지>] [--out <출력 파일>]

서버 자리에는 옆의 `server.py`를 서버 이미지의 컨테이너에서 띄운다. 상한은 100MiB이고 끊는 자리는
101MiB다(상한에 다른 칸의 몫 1MiB를 더했다). `/tmp`는 단독 compose처럼 1GiB다. 프록시는 배포 파일
묶음의 설정(`deploy/standalone/proxy/`)과 이미지를 그대로 쓴다. 크기를 보는 방법 셋(`server.py`의
독스트링)에 보내는 길 둘(서버에 바로, 프록시의 API 포트를 거쳐)과 보내는 프로그램 셋(curl, 길이를
적지 않고 보내는 curl, httpx2)을 곱해 300MiB 파일을 보낸다. 끝으로 `/tmp`보다 큰 1,200MiB 파일을
프록시를 거쳐 보낸다.

필요한 것: 이 저장소의 `uv` 환경, Docker, `curl`과 `openssl` 명령, 서버 이미지(지은 것), compose가
고정한 nginx 이미지, 비어 있는 포트 둘(`--port`와 그다음 번호), 임시 폴더의 자리 1.5GB. 이미지는
받지 않는다(`--pull never`). 1분 안팎에 끝난다. 이름이 `rag-early-cut-probe-`로 시작하는 컨테이너
둘과 네트워크 하나를 만들고 끝나면 지운다.
"""

import argparse
import io
import re
import secrets
import ssl
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Final, TextIO

import httpx2

HERE: Final = Path(__file__).resolve().parent
STANDALONE: Final = HERE.parents[3] / "deploy" / "standalone"
MIB: Final = 1024 * 1024
WAYS: Final = (
    ("now", "다 받은 뒤에 본다(지금)"),
    ("length", "길이 머리만 먼저 본다"),
    ("both", "길이 머리를 먼저 보고 바이트도 센다"),
)


class Log:
    def __init__(self, handle: TextIO) -> None:
        self.handle = handle

    def line(self, text: str) -> None:
        print(text, flush=True)
        self.handle.write(text + "\n")
        self.handle.flush()


def run(*command: str, check: bool = True) -> str:
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
    if check and done.returncode != 0:
        raise RuntimeError(f"{command[0]} {command[1]} 실패: {done.stderr.strip()[-400:]}")
    return done.stdout.strip()


def make_certificate(folder: Path) -> Path:
    certificate = folder / "fullchain.pem"
    run(
        *("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"),
        *("-keyout", str(folder / "privkey.pem"), "-out", str(certificate)),
        *("-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1"),
    )
    return certificate


def proxy_image() -> str:
    compose = (STANDALONE / "compose.yaml").read_text("utf-8")
    found = re.search(r"image: (nginx@sha256:\w+)", compose)
    if found is None:
        raise RuntimeError("compose.yaml에서 프록시의 이미지를 찾지 못했다")
    return found[1]


def start(name: str, port: int, image: str, tls: Path) -> None:
    run("docker", "network", "create", name)
    run(
        *("docker", "run", "-d", "--pull", "never", "--name", f"{name}-server"),
        *("--network", name, "--network-alias", "server", "--network-alias", "admin"),
        *("--tmpfs", "/tmp:size=1g", "-p", f"127.0.0.1:{port}:8000"),
        *("-v", f"{HERE.as_posix()}:/probe:ro", "--entrypoint", "python"),
        *(image, "/probe/server.py"),
    )
    run(
        *("docker", "run", "-d", "--pull", "never", "--name", f"{name}-proxy"),
        *("--network", name, "-p", f"127.0.0.1:{port + 1}:8443", "--tmpfs", "/tmp"),
        *("-v", f"{(STANDALONE / 'proxy').as_posix()}:/etc/rag-engine/proxy:ro"),
        *("-v", f"{tls.as_posix()}:/etc/nginx/tls:ro", proxy_image()),
        *("nginx", "-c", "/etc/rag-engine/proxy/nginx.conf", "-g", "daemon off;"),
    )


def seen(base: str, trust: ssl.SSLContext) -> tuple[float, float]:
    body = httpx2.get(f"{base}/api/v1/ingest/seen", verify=trust, trust_env=False).text
    received, peak = (int(value) for value in re.findall(r":(\d+)", body))
    return received / MIB, peak / MIB


def wait_until_ready(base: str, trust: ssl.SSLContext) -> None:
    for _ in range(100):
        try:
            seen(base, trust)
        except (httpx2.HTTPError, ValueError):
            time.sleep(0.2)
        else:
            return
    raise RuntimeError(f"{base}가 답하지 않는다")


def with_curl(url: str, path: Path, certificate: Path, *extra: str) -> str:
    done = subprocess.run(
        [
            *("curl", "-sS", "--noproxy", "*", "--cacert", str(certificate), *extra),
            *("-F", f"file=@{path.as_posix()}", "-w", "\n%{http_code} %{size_upload}", url),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    *body, status = done.stdout.splitlines()
    code, sent = status.split()
    detail = "".join(body)[:120] or done.stderr.strip()[:160]
    return f"curl 종료 {done.returncode}, 상태 {code} {detail}, 보낸 {int(sent) / MIB:.0f}MiB"


class CountedFile(io.FileIO):
    sent = 0

    def read(self, size: int | None = -1, /) -> bytes:
        found = super().read(size)
        self.sent += len(found)
        return found


def with_httpx2(url: str, path: Path, trust: ssl.SSLContext) -> str:
    with CountedFile(path) as handle:
        try:
            answer = httpx2.post(
                url,
                files={"file": ("big.pdf", handle, "application/pdf")},
                verify=trust,
                trust_env=False,
                timeout=120,
            )
        except httpx2.HTTPError as error:
            return f"예외 {type(error).__name__}, 읽은 {handle.sent / MIB:.0f}MiB"
        return f"상태 {answer.status_code} {answer.text[:120]}, 읽은 {handle.sent / MIB:.0f}MiB"


def measure(log: Log, base: str, route: str, path: Path, certificate: Path) -> None:
    trust = ssl.create_default_context(cafile=certificate)
    for way, label in WAYS:
        url = f"{base}/api/v1/ingest/{way}"
        for program in ("curl", "길이를 적지 않은 curl", "httpx2"):
            started = time.perf_counter()
            if program == "curl":
                found = with_curl(url, path, certificate)
            elif program == "httpx2":
                found = with_httpx2(url, path, trust)
            else:
                found = with_curl(url, path, certificate, "-H", "Transfer-Encoding: chunked")
            seconds = time.perf_counter() - started
            received, peak = seen(base, trust)
            log.line(
                f"  {route}, {label}, {program}: {found} | 앱이 받은 {received:.0f}MiB,"
                f" /tmp 최고 {peak:.0f}MiB, {seconds:.2f}초"
            )


def measure_huge(log: Log, base: str, path: Path, certificate: Path) -> None:
    trust = ssl.create_default_context(cafile=certificate)
    for way, label in WAYS:
        started = time.perf_counter()
        found = with_curl(f"{base}/api/v1/ingest/{way}", path, certificate)
        seconds = time.perf_counter() - started
        received, peak = seen(base, trust)
        log.line(
            f"  {label}: {found} | 앱이 받은 {received:.0f}MiB, /tmp 최고 {peak:.0f}MiB,"
            f" {seconds:.2f}초"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--port", type=int, default=55643)
    parser.add_argument("--image", default="rag-engine-test/rag-engine-server:0.1.0-rc.1")
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    name = f"rag-early-cut-probe-{secrets.token_hex(4)}"
    direct = f"http://127.0.0.1:{arguments.port}"
    proxied = f"https://127.0.0.1:{arguments.port + 1}"
    with (
        arguments.out.open("w", encoding="utf-8", newline="\n") as handle,
        tempfile.TemporaryDirectory() as folder,
    ):
        log = Log(handle)
        tls = Path(folder) / "tls"
        tls.mkdir()
        certificate = make_certificate(tls)
        big, huge = Path(folder) / "big.pdf", Path(folder) / "huge.pdf"
        for path, size in ((big, 300 * MIB), (huge, 1200 * MIB)):
            with path.open("wb") as file:
                file.truncate(size)
        try:
            start(name, arguments.port, arguments.image, tls)
            for base in (direct, proxied):
                wait_until_ready(base, ssl.create_default_context(cafile=certificate))
            versions = "import importlib.metadata as m; print(', '.join(n + ' ' + m.version(n)"
            versions += " for n in ('fastapi', 'starlette', 'uvicorn', 'h11', 'python-multipart')))"
            log.line(run("docker", "exec", f"{name}-server", "python", "-c", versions))
            log.line(run("curl", "--version").splitlines()[0])
            log.line("== 300MiB 파일, 상한 100MiB, 끊는 자리 101MiB")
            measure(log, direct, "서버에 바로", big, certificate)
            measure(log, proxied, "프록시를 거쳐", big, certificate)
            log.line("== 1200MiB 파일(서버의 /tmp 1GiB보다 크다), 프록시를 거쳐, curl")
            measure_huge(log, proxied, huge, certificate)
        finally:
            for container in (f"{name}-server", f"{name}-proxy"):
                run("docker", "rm", "-f", "-v", container, check=False)
            run("docker", "network", "rm", name, check=False)
            left = run("docker", "ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}")
            log.line(f"-- 치우기: 남은 컨테이너 {left or '없음'} --")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
