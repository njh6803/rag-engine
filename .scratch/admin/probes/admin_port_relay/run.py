"""admin 명세의 프로브. 관리 포트로 들어온 요청을 관리자 페이지(Next)가 받아 검색 서버로 넘기는 길을
잰다.

    uv run python .scratch/admin/probes/admin_port_relay/run.py [--out <출력 파일>] [--no-build]
    [--keep]

ADR 0025 는 관리자 페이지와 그 API 를 관리 포트 하나에서 받고, API 와 로그인 요청이 서버에 닿는 길과
443 에서 쿠키를 받지 않게 하는 방법을 명세에 넘겼다. 사용자는 관리자 페이지가 API 요청을 받아
넘기는 길을 골랐다. 이 프로브는 그 길을 실제 nginx(배포가 고정한 digest), 실제 Next(rewrites 하나만
든 최소 앱), 실제 Chromium 으로 띄워 결과만 낸다. 결정은 명세가 한다.

띄우는 것은 같은 폴더의 `compose.yaml` 이다. 검색 서버 자리에는 대역(`server_stub.py`)이 서고,
프록시 설정(`nginx/site.conf`)은 배포의 리스너에 후보와 대조를 더한 것이다.

재는 것(회차 이름의 머리글자)
- H  프록시와 Next 를 지나 대역에 닿는 `Host`, `X-Forwarded-For`, `X-Forwarded-Proto`,
     `x-forwarded-host`. 클라이언트가 그 값을 지어 보낸 회차와 프록시를 거치지 않는 직접 길(대조)
- C  로그인과 로그아웃 응답의 `Set-Cookie` 두 줄이 클라이언트에 닿는 모양
- X  443 자리에 쿠키를 실어 보냈을 때 후보 설정(`proxy_set_header Cookie ""`)과 대조 설정에서
     대역이 받는 것, 443 자리에서 로그인 경로가 막히는지, 관리 포트가 `/mcp` 와 그 밖의 경로를
     넘기지 않는지
- B  multipart 본문 올리기. 100MiB 를 관리 포트(Next 의 rewrites), 443 자리(지금 배포의 길), 직접
     길로 보내고, rewrites 가 10MiB 에서 본문을 자르는 것이 보여 큰 파일 올리기의 후보 셋으로도
     보낸다. 본문이 온전한지, 흘려 넘기는지(느리게 보낼 때 대역이 본문을 받은 시간), 회차 동안
     컨테이너 메모리의 가장 큰 값, 올린 뒤의 413. rewrites 의 한도 아래인 8MiB 회차도 둔다
     - 한도 올림: Next 설정 `experimental.proxyClientMaxBodySize` 를 1GB 로 올린 같은 앱(admin_big)
     - 전용 처리기: 올리는 경로 하나를 Next 의 Route Handler 가 받아 `fetch` 로 흘려 넘긴다
     - 프록시 직행: 관리 포트의 프록시가 수집 API 경로만 서버로 바로 넘긴다
- D  100MiB 응답 내려받기와 `Range` 요청, 응답 머리. 회차 동안 프록시의 메모리와 `/tmp`(tmpfs)에
     쌓이는 양을 관리 포트의 후보와 대조(`proxy_max_temp_file_size 0`)로
- S  대역이 25초, 35초 뒤에 답할 때 클라이언트가 받는 것(중계의 시간 한도). 후보 셋의 35초도
- W  브라우저 회차(`browser/probe.mjs`. 무엇을 재는지는 그 머리 주석)
- L  프록시가 없는 길의 브라우저 회차(`browser/local.mjs`). Chromium 이 TLS 없이
     `http://127.0.0.1:3000` 으로 열었을 때 `__Host-` 접두사와 `Secure` 가 붙은 쿠키를 저장하는지
- U 대역이 멈췄을 때와 관리자 페이지 자리가 멈췄을 때 클라이언트가 받는 것

표지. 회차마다 재려는 상황이 실제로 났는지 본다. 그 태그의 요청이 대역에 하나만 닿았고, 대역이
받은 `X-Probe-Hop` 이 그 리스너의 이름이고, Next 를 지나는 길은 `x-forwarded-host`(Next 의 중계가
붙인다)가 있고 TCP 상대가 그 관리자 페이지 자리의 컨테이너다(프록시 직행은 프록시 컨테이너).
전용 처리기를 지난 요청은 `x-probe-relay` 가 있고 그 밖의 요청은 없다. 지어 보낸 값과 쿠키는 nginx
의 접근 로그(`probe` 꼴)에 그 값이 있어야 한다. 메모리를 재는 회차는 컨테이너 안의 셈이 한 번 넘게
읽었어야 한다. 표지가 없는 회차는 측정이 아니고 종료 코드가 0 이 아니다. 미리 적은 기대와 견주지
않는다.

필요한 것: Docker Engine 과 Compose, `openssl`, 로컬의 이미지 셋(배포의 nginx digest,
`python:3.12-slim-trixie`, 그리고 `--no-build` 가 아니면 `node:24-trixie-slim` 과
`mcr.microsoft.com/playwright:v1.63.0-noble`). 이미지를 지을 때 npm 이 공개 레지스트리에서 `next`,
`react`, `react-dom`, `playwright` 를 받는다. 127.0.0.1 의 빈 포트 여덟을 쓴다.

쿠키 값은 대역이 내는 고정된 가짜 글이고 비밀이 아니다. 컨테이너의 주소는 이름표로 바꿔 찍는다.
대역이 받은 요청 전부는 임시 폴더의 `stub_log.json` 에 남긴다(커밋하지 않는다).
"""

import argparse
import functools
import hashlib
import http.client
import json
import re
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TextIO

HERE: Final = Path(__file__).resolve().parent
COMPOSE_FILE: Final = HERE / "compose.yaml"
NONCE: Final = secrets.token_hex(4)
PROJECT: Final = f"rag-admin-relay-{NONCE}"
WORK: Final = Path(tempfile.mkdtemp(prefix="rag-admin-relay-"))
TLS: Final = WORK / "tls"
HOST_NAME: Final = "admin.test"
BLOCK: Final = 1024 * 1024
BLOCKS: Final = 100
SIZE: Final = BLOCK * BLOCKS
PATTERN: Final = bytes(range(256)) * (BLOCK // 256)
BOUNDARY: Final = "----ragprobeboundary"
HEAD: Final = (
    f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="probe.pdf"\r\n'
    "Content-Type: application/pdf\r\n\r\n"
).encode()
TAIL: Final = (
    f'\r\n--{BOUNDARY}\r\nContent-Disposition: form-data; name="key"\r\n\r\n'
    f"probe/probe.pdf\r\n--{BOUNDARY}--\r\n"
).encode()
FORGED: Final = {
    "X-Forwarded-For": "203.0.113.7",
    "X-Forwarded-Host": "evil.test",
    "X-Forwarded-Proto": "gopher",
    "X-Real-IP": "203.0.113.8",
}
COOKIE_LINE: Final = "__Host-rag_at=at-probe-value; __Host-rag_rt=rt-probe-value"
# 리스너의 이름(`X-Probe-Hop`)과 컨테이너 안의 포트. nginx 의 `probe` 로그 줄이 이 포트를 적는다.
LISTENER_PORT: Final = {
    "admin": "9443",
    "admin_no_temp": "9444",
    "admin_big": "9445",
    "admin_split": "9446",
    "api": "8443",
    "api_control": "8444",
}
# 리스너마다 대역이 보는 TCP 상대(서비스 이름). None 은 프록시가 없는 직접 길이다. 프록시 직행
# 리스너는 수집 API 경로만 재므로 상대가 프록시다.
PEER_OF: Final[dict[str | None, str]] = {
    None: "admin",
    "admin": "admin",
    "admin_no_temp": "admin",
    "admin_big": "admin_big",
    "admin_split": "proxy",
    "api": "proxy",
    "api_control": "proxy",
}
# 메모리와 /tmp 를 재는 컨테이너.
SAMPLED: Final = ("admin", "admin_big", "proxy")
# 컨테이너 안에서 도는 셈. 멈춤 파일이 생길 때까지 cgroup 의 메모리와 /tmp(tmpfs)의 쓴 양을 되풀이해
# 읽어 가장 큰 값을 든다. `df` 는 지웠지만 아직 열려 있는 임시 파일도 센다(`du` 는 세지 않는다).
SAMPLE_SCRIPT: Final = (
    'm=0; u=0; n=0; while [ ! -e "$1" ] && [ "$n" -lt 6000 ]; do '
    'v=$(cat /sys/fs/cgroup/memory.current); [ "$v" -gt "$m" ] && m=$v; '
    'k=$(df -k /tmp | awk \'END{print $3}\'); [ "$k" -gt "$u" ] && u=$k; '
    'n=$((n+1)); sleep 0.05; done; rm -f "$1"; echo "$m $u $n"'
)
PICKED: Final = (
    "host",
    "x-forwarded-for",
    "x-forwarded-proto",
    "x-forwarded-host",
    "x-real-ip",
    "x-forwarded-port",
    "forwarded",
    "cookie",
    "content-type",
    "content-length",
    "transfer-encoding",
    "range",
)
UNVERIFIED: Final = ssl.create_default_context()
UNVERIFIED.check_hostname = False
UNVERIFIED.verify_mode = ssl.CERT_NONE

Entry = dict[str, object]


@dataclass
class State:
    out: TextIO | None = None
    ports: dict[str, int] | None = None
    containers: dict[str, str] | None = None
    addresses: dict[str, str] | None = None

    def port(self, name: str) -> int:
        assert self.ports is not None
        return self.ports[name]

    def container(self, name: str) -> str:
        assert self.containers is not None
        return self.containers[name]

    def address(self, name: str) -> str:
        assert self.addresses is not None
        return self.addresses[name]


STATE: Final = State()


def named(text: str) -> str:
    """컨테이너의 주소와 실행마다 바뀌는 값을 이름표로 바꾼다."""
    for name, address in (STATE.addresses or {}).items():
        text = text.replace(address, f"<{name}>")
    for name, port in (STATE.ports or {}).items():
        text = text.replace(f":{port}", f":<{name} 포트>")
    return text.replace(NONCE, "<N>")


def say(text: str = "") -> None:
    line = named(text)
    print(line, flush=True)
    if STATE.out is not None:
        STATE.out.write(line + "\n")
        STATE.out.flush()


def run(
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    check: bool = True,
    timeout: float = 900,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        env=env,
        check=check,
        timeout=timeout,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def compose_env() -> dict[str, str]:
    import os

    env = dict(os.environ)
    env.update(
        {f"PROBE_{name.upper()}_PORT": str(port) for name, port in (STATE.ports or {}).items()}
    )
    env.update({"PROBE_TLS_DIR": str(TLS), "PROBE_NONCE": NONCE})
    return env


def compose(
    *args: str, check: bool = True, timeout: float = 900
) -> subprocess.CompletedProcess[str]:
    return run(
        ["docker", "compose", "-p", PROJECT, "-f", str(COMPOSE_FILE), *args],
        env=compose_env(),
        check=check,
        timeout=timeout,
    )


def free_ports(count: int) -> list[int]:
    held = [socket.socket() for _ in range(count)]
    for probe in held:
        probe.bind(("127.0.0.1", 0))
    ports = [int(probe.getsockname()[1]) for probe in held]
    for probe in held:
        probe.close()
    return ports


def make_certificate() -> None:
    TLS.mkdir(parents=True, exist_ok=True)
    run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
            "-keyout", str(TLS / "privkey.pem"),
            "-out", str(TLS / "fullchain.pem"),
            "-subj", f"/CN={HOST_NAME}",
            "-addext", f"subjectAltName=DNS:{HOST_NAME},DNS:evil.test,DNS:localhost,IP:127.0.0.1",
        ]
    )  # fmt: skip


def block(index: int) -> bytes:
    return index.to_bytes(8, "big") + PATTERN[8:]


def content(start: int, stop: int) -> bytes:
    parts: list[bytes] = []
    position = start
    while position < stop:
        index, offset = divmod(position, BLOCK)
        take = min(BLOCK - offset, stop - position)
        parts.append(block(index)[offset : offset + take])
        position += take
    return b"".join(parts)


@functools.cache
def expected_hashes(blocks: int = BLOCKS) -> tuple[str, str]:
    """블록 `blocks` 개짜리 본문의 해시와, 그것을 실은 multipart 본문의 해시."""
    blob = hashlib.sha256()
    multipart = hashlib.sha256(HEAD)
    for index in range(blocks):
        piece = block(index)
        blob.update(piece)
        multipart.update(piece)
    multipart.update(TAIL)
    return blob.hexdigest(), multipart.hexdigest()


# ----------------------------------------------------------------------------------------------
# 날 HTTP


@dataclass(frozen=True)
class Answer:
    status: int
    headers: list[tuple[str, str]]
    body: bytes
    size: int
    sha256: str
    seconds: float

    def header(self, name: str) -> list[str]:
        return [value for key, value in self.headers if key.lower() == name]

    def brief(self) -> str:
        return " ".join(self.body[:160].decode("utf-8", "replace").split())


def connect(port: int, *, tls: bool, timeout: float) -> http.client.HTTPConnection:
    if tls:
        return http.client.HTTPSConnection("127.0.0.1", port, context=UNVERIFIED, timeout=timeout)
    return http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)


def begin(
    connection: http.client.HTTPConnection,
    method: str,
    path: str,
    port: int,
    headers: dict[str, str],
    *,
    tls: bool,
) -> None:
    connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    connection.putheader("Host", f"{HOST_NAME}:{port}" if tls else f"127.0.0.1:{port}")
    for name, value in headers.items():
        connection.putheader(name, value)
    connection.endheaders()


def read_answer(
    response: http.client.HTTPResponse, started: float, *, pause: float = 0.0
) -> Answer:
    digest = hashlib.sha256()
    size = 0
    kept = b""
    while piece := response.read(BLOCK):
        digest.update(piece)
        size += len(piece)
        if size <= 64 * 1024:
            kept += piece
        if pause:
            time.sleep(pause)
    return Answer(
        status=response.status,
        headers=list(response.getheaders()),
        body=kept,
        size=size,
        sha256=digest.hexdigest(),
        seconds=time.perf_counter() - started,
    )


def call(
    port: int,
    method: str,
    path: str,
    *,
    tls: bool = True,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 30.0,
    pause: float = 0.0,
) -> Answer:
    sent = dict(headers or {})
    if body is not None:
        sent["Content-Length"] = str(len(body))
    started = time.perf_counter()
    connection = connect(port, tls=tls, timeout=timeout)
    try:
        begin(connection, method, path, port, sent, tls=tls)
        if body:
            connection.send(body)
        return read_answer(connection.getresponse(), started, pause=pause)
    finally:
        connection.close()


def upload(
    port: int, path: str, *, tls: bool = True, pause: float = 0.0, blocks: int = BLOCKS
) -> tuple[Answer, float]:
    """multipart 본문을 1MiB 씩 `blocks` 번 보낸다. 돌려주는 초는 본문을 보내는 데 걸린 시간이다."""
    headers = {
        "Content-Type": f"multipart/form-data; boundary={BOUNDARY}",
        "Content-Length": str(len(HEAD) + blocks * BLOCK + len(TAIL)),
    }
    started = time.perf_counter()
    connection = connect(port, tls=tls, timeout=300.0)
    try:
        begin(connection, "POST", path, port, headers, tls=tls)
        connection.send(HEAD)
        for index in range(blocks):
            connection.send(block(index))
            if pause:
                time.sleep(pause)
        connection.send(TAIL)
        sending = time.perf_counter() - started
        return read_answer(connection.getresponse(), started), sending
    finally:
        connection.close()


# ----------------------------------------------------------------------------------------------
# 대역의 기록, nginx 의 로그, 컨테이너의 메모리


def stub_log() -> list[Entry]:
    connection = http.client.HTTPConnection("127.0.0.1", STATE.port("stub"), timeout=20)
    try:
        connection.request("GET", "/log")
        loaded = json.loads(connection.getresponse().read())
    finally:
        connection.close()
    assert isinstance(loaded, list)
    return loaded


def entries_of(tag: str, method: str, *, wait: float = 5.0) -> list[Entry]:
    deadline = time.monotonic() + wait
    while True:
        found = [entry for entry in stub_log() if entry["tag"] == tag]
        if any(entry["method"] == method for entry in found) or time.monotonic() > deadline:
            time.sleep(0.3)
            return [entry for entry in stub_log() if entry["tag"] == tag]
        time.sleep(0.1)


def header_of(entry: Entry | None, name: str) -> str | None:
    if entry is None:
        return None
    headers = entry["headers"]
    assert isinstance(headers, list)
    found = [str(value) for key, value in headers if str(key).lower() == name]
    return " | ".join(found) if found else None


def picked(entry: Entry | None) -> dict[str, object] | None:
    if entry is None:
        return None
    out: dict[str, object] = {"peer": entry["peer"]}
    for name in PICKED:
        value = header_of(entry, name)
        if value is not None:
            out[name] = value
    return out


def only(entries: list[Entry], method: str) -> Entry | None:
    matching = [entry for entry in entries if entry["method"] == method]
    return matching[0] if len(matching) == 1 else None


def chain_problems(
    entries: list[Entry], method: str, hop: str | None, *, handler: bool = False
) -> list[str]:
    """요청이 그 길을 지났다는 표지. 빈 목록이면 다 있다. `hop` 이 None 이면 프록시 없는 직접 길,
    `handler` 는 전용 처리기를 지나야 하는 요청이다."""
    matching = [entry for entry in entries if entry["method"] == method]
    if len(matching) != 1:
        return [f"대역에 닿은 {method} 요청이 {len(matching)}개다"]
    entry = matching[0]
    problems: list[str] = []
    seen = header_of(entry, "x-probe-hop")
    if seen != hop:
        problems.append(f"X-Probe-Hop 이 {seen} 이다(기대한 길 {hop})")
    peer = PEER_OF[hop]
    if peer != "proxy" and header_of(entry, "x-forwarded-host") is None:
        problems.append("x-forwarded-host 가 없다(Next 를 지나지 않았다)")
    if entry["peer"] != STATE.address(f"{peer} 컨테이너"):
        problems.append(f"TCP 상대가 {peer} 컨테이너가 아니다({entry['peer']})")
    relay = header_of(entry, "x-probe-relay")
    if relay != ("handler" if handler else None):
        problems.append(f"x-probe-relay 가 {relay} 이다(전용 처리기를 지나는 요청: {handler})")
    return problems


def nginx_line(tag: str, *, hop: str | None = None) -> dict[str, str] | None:
    """nginx 가 그 요청에서 받은 값(`probe` 꼴의 접근 로그 줄). `hop` 을 주면 그 리스너의 줄만
    본다."""
    logs = run(["docker", "logs", STATE.container("proxy")], check=False).stdout
    listener = "" if hop is None else f"port={LISTENER_PORT[hop]} "
    for line in logs.splitlines():
        if line.startswith(f"probe {listener}") and tag in line:
            fields = dict(part.split("=", 1) for part in line[6:].split(" ", 3)[:3])
            for key in ("xff", "xfh", "xfp", "cookie"):
                marker = f'{key}="'
                rest = line.split(marker, 1)[1] if marker in line else '"'
                fields[key] = rest.split('"', 1)[0]
            return fields
    return None


def memory_now() -> dict[str, str]:
    """재는 컨테이너마다 cgroup 의 지금 메모리(MiB)."""
    out: dict[str, str] = {}
    for service in SAMPLED:
        args = ["docker", "exec", STATE.container(service), "cat", "/sys/fs/cgroup/memory.current"]
        value = run(args, check=False).stdout.strip()
        out[service] = f"{int(value) / BLOCK:.0f}MiB" if value.isdigit() else "없음"
    return out


class Sampler:
    """회차 동안 컨테이너마다 메모리와 /tmp 의 쓴 양을 되풀이해 읽어 가장 큰 값을 든다. 셈은
    컨테이너 안에서 돌고(`SAMPLE_SCRIPT`), 커널이 주는 시작 뒤 최고값(`memory.peak`)은 앞 회차의
    값이 남아서 쓰지 않는다."""

    def __init__(self) -> None:
        self._flag = f"/tmp/.probe-sample-{secrets.token_hex(4)}"
        self._pool = ThreadPoolExecutor(max_workers=len(SAMPLED))
        self._running: dict[str, Future[subprocess.CompletedProcess[str]]] = {}
        self.peaks: dict[str, dict[str, object]] = {}

    def __enter__(self) -> "Sampler":
        for service in SAMPLED:
            container = STATE.container(service)
            args = ["docker", "exec", container, "sh", "-c", SAMPLE_SCRIPT, "sh", self._flag]
            self._running[service] = self._pool.submit(run, args, check=False, timeout=600)
        time.sleep(0.5)
        return self

    def __exit__(self, *exc: object) -> None:
        for service in self._running:
            run(["docker", "exec", STATE.container(service), "touch", self._flag], check=False)
        for service, pending in self._running.items():
            values = [int(value) for value in pending.result().stdout.split() if value.isdigit()]
            top, used, reads = values if len(values) == 3 else (0, 0, 0)
            self.peaks[service] = {
                "메모리": f"{top / BLOCK:.0f}MiB",
                "/tmp": f"{used}KiB",
                "읽은 횟수": reads,
            }
        self._pool.shutdown()

    def problems(self) -> list[str]:
        return [
            f"{service} 컨테이너의 셈이 한 번도 읽지 못했다"
            for service, peak in self.peaks.items()
            if peak["읽은 횟수"] == 0
        ]


# ----------------------------------------------------------------------------------------------
# 회차의 셈


@dataclass(frozen=True)
class Outcome:
    problems: list[str]
    result: str
    fact: object


class Rounds:
    def __init__(self) -> None:
        self.entries: list[tuple[str, bool, str]] = []

    def run(self, label: str, body: Callable[[], Outcome]) -> None:
        try:
            outcome = body()
        except Exception as error:
            self.note(label, f"예외 {error!r}", measured=False)
            return
        measured = not outcome.problems
        self.note(
            label, outcome.result if measured else "; ".join(outcome.problems), measured=measured
        )
        for line in json.dumps(outcome.fact, ensure_ascii=False, indent=2).splitlines():
            say(f"    {line}")

    def note(self, label: str, result: str, *, measured: bool) -> None:
        self.entries.append((label, measured, result))
        say(f"[{label}] {'측정' if measured else '측정 아님'}: {result}")

    def unmeasured(self) -> int:
        return sum(1 for _, measured, _ in self.entries if not measured)


def t(name: str) -> str:
    """회차의 태그. 주소의 경로에 실리므로 이름에서 ASCII 글자만 남긴다."""
    kept = re.sub(r"-+", "-", re.sub(r"[^A-Za-z0-9-]", "", name)).strip("-")
    return f"{kept}-{NONCE}"


# ----------------------------------------------------------------------------------------------
# H, C, X: 머리와 쿠키와 경로


def header_round(
    name: str, port_name: str, hop: str | None, *, forged: bool, surface: str = "admin"
) -> Outcome:
    tag = t(name)
    answer = call(
        STATE.port(port_name),
        "GET",
        f"/api/v1/{surface}/echo/{tag}",
        tls=hop is not None,
        headers=FORGED if forged else None,
    )
    entries = entries_of(tag, "GET")
    problems = chain_problems(entries, "GET", hop)
    seen = None if hop is None else nginx_line(tag)
    if hop is not None and seen is None:
        problems.append("nginx 접근 로그에 그 요청이 없다")
    if forged and seen is not None and seen["xff"] != FORGED["X-Forwarded-For"]:
        problems.append(f"지어 보낸 값이 nginx 에 닿지 않았다({seen})")
    entry = only(entries, "GET")
    fact = {
        "보낸 머리": FORGED if forged else "지어 보낸 머리 없음",
        "상태": answer.status,
        "nginx 가 받은 것": seen,
        "대역이 받은 것": picked(entry),
    }
    forwarded = header_of(entry, "x-forwarded-for")
    return Outcome(problems, f"XFF={forwarded} XFH={header_of(entry, 'x-forwarded-host')}", fact)


def cookie_line_round(name: str, action: str) -> Outcome:
    tag = t(name)
    answer = call(STATE.port("admin"), "POST", f"/api/v1/auth/{action}/{tag}", body=b"")
    entries = entries_of(tag, "POST")
    problems = chain_problems(entries, "POST", "admin")
    entry = only(entries, "POST")
    at_server = entry["set_cookie"] if entry is not None else None
    at_client = answer.header("set-cookie")
    same = at_server == at_client
    if not isinstance(at_server, list) or len(at_server) != 2:
        problems.append("대역이 Set-Cookie 두 줄을 내지 않았다")
    fact = {"상태": answer.status, "대역이 낸 줄": at_server, "클라이언트가 받은 줄": at_client}
    return Outcome(problems, f"{len(at_client)}줄, {'줄마다 같다' if same else '다르다'}", fact)


def api_cookie_round(name: str, port_name: str, hop: str, *, surface: str = "admin") -> Outcome:
    tag = t(name)
    port = STATE.port(port_name)
    answer = call(port, "GET", f"/api/v1/{surface}/echo/{tag}", headers={"Cookie": COOKIE_LINE})
    entries = entries_of(tag, "GET")
    problems = chain_problems(entries, "GET", hop)
    seen = nginx_line(tag)
    if seen is None or seen["cookie"] != COOKIE_LINE:
        problems.append(f"쿠키가 nginx 에 닿지 않았다({seen})")
    received = header_of(only(entries, "GET"), "cookie")
    fact = {
        "상태": answer.status,
        "nginx 가 받은 Cookie": None if seen is None else seen["cookie"],
        "대역이 받은 Cookie": received,
    }
    return Outcome(problems, f"대역의 Cookie={received}", fact)


def blocked_path_round(port_name: str, method: str, path: str, hop: str) -> Outcome:
    """대역에 닿지 않아야 하는 경로. 표지는 nginx 가 그 요청을 받았다는 접근 로그 줄이다."""
    before = len(stub_log())
    answer = call(STATE.port(port_name), method, path, body=b"" if method == "POST" else None)
    time.sleep(0.5)
    reached = [entry for entry in stub_log()[before:] if entry["path"] == path]
    seen = nginx_line(f"uri={path} ", hop=hop)
    problems = [] if seen is not None else ["nginx 접근 로그에 그 요청이 없다"]
    fact = {
        "리스너": hop,
        "요청": f"{method} {path}",
        "상태": answer.status,
        "대역에 닿은 요청": len(reached),
        "응답의 첫머리": answer.brief()[:80],
    }
    return Outcome(problems, f"상태 {answer.status}, 대역에 닿은 요청 {len(reached)}개", fact)


def passed_path_round(name: str, port_name: str, method: str, prefix: str, hop: str) -> Outcome:
    tag = t(name)
    path = f"{prefix}/{tag}" if prefix != "/mcp" else "/mcp"
    before = len(stub_log())
    answer = call(STATE.port(port_name), method, path, body=b"" if method == "POST" else None)
    time.sleep(0.5)
    reached = [entry for entry in stub_log()[before:] if entry["path"] == path]
    problems = chain_problems(reached, method, hop)
    fact = {"리스너": hop, "요청": f"{method} {named(path)}", "상태": answer.status}
    return Outcome(problems, f"상태 {answer.status}, 대역에 닿았다", fact)


# ----------------------------------------------------------------------------------------------
# B, D: 큰 본문과 큰 응답


@dataclass(frozen=True)
class Upload:
    """올리기 회차 하나. `handler` 는 전용 처리기의 경로로 보내는 회차다."""

    port_name: str
    hop: str | None
    pause: float = 0.0
    action: str = "documents"
    blocks: int = BLOCKS
    handler: bool = False

    def path(self, tag: str) -> str:
        if self.handler:
            return f"/api/v1/ingest/stream?action={self.action}&tag={tag}"
        return f"/api/v1/ingest/{self.action}/{tag}"


def upload_round(name: str, case: Upload) -> Outcome:
    tag = t(name)
    path = case.path(tag)
    before = memory_now()
    answer: Answer | None = None
    sending: float | None = None
    got = ""
    with Sampler() as sampler:
        try:
            answer, sending = upload(
                STATE.port(case.port_name),
                path,
                tls=case.hop is not None,
                pause=case.pause,
                blocks=case.blocks,
            )
            got = f"상태 {answer.status}"
        except (OSError, http.client.HTTPException) as error:
            got = f"끊겼다: {error!r}"
        entries = entries_of(tag, "POST", wait=30.0)
    problems = chain_problems(entries, "POST", case.hop, handler=case.handler)
    problems += sampler.problems()
    entry = only(entries, "POST") or {}
    first, last = entry.get("body_first_at"), entry.get("body_last_at")
    received = last - first if isinstance(first, float) and isinstance(last, float) else None
    same_hash = entry.get("body_sha256") == expected_hashes(case.blocks)[1]
    fact = {
        "요청": f"POST {path}",
        "클라이언트가 받은 것": got,
        "응답의 Content-Type": None if answer is None else answer.header("content-type"),
        "응답의 첫머리": None if answer is None else answer.brief()[:80],
        "보낸 바이트": len(HEAD) + case.blocks * BLOCK + len(TAIL),
        "대역이 받은 바이트": entry.get("body_bytes"),
        "해시가 같다": same_hash,
        "대역이 받은 Content-Length": header_of(entry or None, "content-length"),
        "대역이 받은 Transfer-Encoding": header_of(entry or None, "transfer-encoding"),
        "보내는 데 걸린 초": None if sending is None else round(sending, 1),
        "대역이 본문의 첫 바이트부터 끝까지 받은 초": None
        if received is None
        else round(received, 1),
        "응답까지 걸린 초": None if answer is None else round(answer.seconds, 1),
        "메모리(올리기 전)": before,
        "회차 동안의 가장 큰 값": sampler.peaks,
    }
    result = f"{got}, 받은 {entry.get('body_bytes')} 바이트, 해시 {same_hash}"
    return Outcome(problems, result, fact)


def download_round(name: str, port_name: str, hop: str | None, *, pause: float = 0.0) -> Outcome:
    tag = t(name)
    before = memory_now()
    with Sampler() as sampler:
        answer = call(
            STATE.port(port_name),
            "GET",
            f"/api/v1/admin/blob/{tag}?size={SIZE}",
            tls=hop is not None,
            timeout=300.0,
            pause=pause,
        )
    entries = entries_of(tag, "GET")
    problems = chain_problems(entries, "GET", hop) + sampler.problems()
    same_hash = answer.sha256 == expected_hashes()[0]
    fact: dict[str, object] = {
        "상태": answer.status,
        "받은 바이트": answer.size,
        "해시가 같다": same_hash,
        "걸린 초": round(answer.seconds, 1),
        "응답 머리": [f"{key}: {value}" for key, value in answer.headers],
        "메모리(받기 전)": before,
        "회차 동안의 가장 큰 값": sampler.peaks,
    }
    return Outcome(problems, f"상태 {answer.status}, {answer.size} 바이트, 해시 {same_hash}", fact)


def range_round() -> Outcome:
    tag = t("d-range")
    start, stop = BLOCK - 6, BLOCK + 14
    answer = call(
        STATE.port("admin"),
        "GET",
        f"/api/v1/admin/blob/{tag}?size={SIZE}",
        headers={"Range": f"bytes={start}-{stop - 1}"},
    )
    entries = entries_of(tag, "GET")
    problems = chain_problems(entries, "GET", "admin")
    same = answer.body == content(start, stop)
    fact = {
        "보낸 Range": f"bytes={start}-{stop - 1}",
        "대역이 받은 Range": header_of(only(entries, "GET"), "range"),
        "상태": answer.status,
        "Content-Range": answer.header("content-range"),
        "Content-Length": answer.header("content-length"),
        "본문이 같다": same,
    }
    return Outcome(problems, f"상태 {answer.status}, 본문 {same}", fact)


# ----------------------------------------------------------------------------------------------
# S, U: 느린 응답과 멈춘 뒷단


@dataclass(frozen=True)
class Slow:
    """대역이 늦게 답하는 회차 하나. 전용 처리기는 POST 만 받고, 프록시 직행은 수집 API 경로만
    서버로 바로 넘긴다."""

    label: str
    port_name: str
    seconds: int
    hop: str | None
    handler: bool = False

    @property
    def method(self) -> str:
        return "POST" if self.handler else "GET"

    def path(self) -> str:
        tag = t(self.label)
        if self.handler:
            return f"/api/v1/ingest/stream?action=slow&tag={tag}&seconds={self.seconds}"
        surface = "ingest" if self.hop == "admin_split" else "admin"
        return f"/api/v1/{surface}/slow/{tag}?seconds={self.seconds}"


def slow_call(case: Slow) -> tuple[str, float]:
    started = time.perf_counter()
    try:
        answer = call(
            STATE.port(case.port_name),
            case.method,
            case.path(),
            tls=case.hop is not None,
            body=b"" if case.handler else None,
            timeout=90.0,
        )
    except (OSError, http.client.HTTPException) as error:
        return f"끊겼다: {error!r}", time.perf_counter() - started
    return f"상태 {answer.status} 본문 {answer.brief()[:100]}", answer.seconds


def slow_rounds(rounds: Rounds) -> None:
    cases = [
        Slow("S1-관리포트-25초", "admin", 25, "admin"),
        Slow("S2-관리포트-35초", "admin", 35, "admin"),
        Slow("S3-직접-35초", "direct", 35, None),
        Slow("S4-443자리-35초", "api", 35, "api"),
        Slow("S5-한도올림-35초", "admin_big", 35, "admin_big"),
        Slow("S6-전용처리기-35초", "admin", 35, "admin", handler=True),
        Slow("S7-프록시직행-35초", "admin_split", 35, "admin_split"),
    ]
    with ThreadPoolExecutor(max_workers=len(cases)) as pool:
        answers = list(pool.map(slow_call, cases))
    for case, (got, took) in zip(cases, answers, strict=True):
        entries = entries_of(t(case.label), case.method, wait=float(case.seconds))

        def body(
            case: Slow = case, entries: list[Entry] = entries, got: str = got, took: float = took
        ) -> Outcome:
            fact = {
                "요청": f"{case.method} {case.path()}",
                "대역이 답을 늦춘 초": case.seconds,
                "클라이언트가 받은 것": got,
                "걸린 초": round(took, 1),
            }
            problems = chain_problems(entries, case.method, case.hop, handler=case.handler)
            return Outcome(problems, f"{got[:40]} ({took:.1f}초)", fact)

        rounds.run(case.label, body)


def stopped_round(service: str, *, timeout: float = 30.0) -> Outcome:
    compose("stop", "--timeout", "2", service, timeout=120)
    running = run(
        ["docker", "inspect", "--format", "{{.State.Running}}", STATE.container(service)]
    ).stdout.strip()
    problems = [] if running == "false" else [f"{service} 컨테이너가 멈추지 않았다({running})"]
    started = time.perf_counter()
    try:
        answer = call(
            STATE.port("admin"),
            "GET",
            f"/api/v1/admin/echo/{t('u-' + service)}",
            timeout=timeout,
        )
        got = f"상태 {answer.status}"
        fact: dict[str, object] = {
            "상태": answer.status,
            "Content-Type": answer.header("content-type"),
            "응답의 첫머리": answer.brief()[:120],
        }
    except (OSError, http.client.HTTPException) as error:
        got = f"끊겼다: {error!r}"
        fact = {"클라이언트가 받은 것": got}
    fact["걸린 초"] = round(time.perf_counter() - started, 1)
    return Outcome(problems, got, fact)


# ----------------------------------------------------------------------------------------------
# 본문


def versions() -> None:
    admin = STATE.container("admin")
    node = (
        "require('next/package.json').version + ' react ' + require('react/package.json').version"
    )
    lines = {
        "docker": run(["docker", "version", "--format", "{{.Server.Version}}"]).stdout.strip(),
        "compose": run(["docker", "compose", "version", "--short"]).stdout.strip(),
        "nginx": run(
            ["docker", "exec", STATE.container("proxy"), "nginx", "-v"], check=False
        ).stderr.strip(),
        "next": run(["docker", "exec", admin, "node", "-p", node], check=False).stdout.strip(),
        "node(관리자 페이지 자리)": run(
            ["docker", "exec", admin, "node", "--version"], check=False
        ).stdout.strip(),
        "python(호스트)": sys.version.split()[0],
        "openssl": run(["openssl", "version"], check=False).stdout.strip(),
    }
    for name, value in lines.items():
        say(f"판 {name}: {value}")


def discover() -> None:
    containers: dict[str, str] = {}
    addresses: dict[str, str] = {}
    for service in ("server", "admin", "admin_big", "proxy"):
        identifier = compose("ps", "-q", service).stdout.strip()
        containers[service] = identifier
        networks = json.loads(
            run(
                ["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", identifier]
            ).stdout
        )
        network = next(iter(networks.values()))
        addresses[f"{service} 컨테이너"] = network["IPAddress"]
        addresses["안쪽 게이트웨이"] = network["Gateway"]
    STATE.containers = containers
    # 긴 주소가 먼저 바뀌게 한다(게이트웨이 x.x.x.1 이 x.x.x.10 의 앞머리와 겹친다).
    STATE.addresses = dict(sorted(addresses.items(), key=lambda item: -len(item[1])))


def wait_ready() -> None:
    deadline = time.monotonic() + 120
    path = f"/api/v1/admin/echo/{t('ready')}"
    while True:
        try:
            if all(
                call(STATE.port(name), "GET", path).status == 200 for name in ("admin", "admin_big")
            ):
                return
        except (OSError, http.client.HTTPException):
            pass
        if time.monotonic() > deadline:
            raise RuntimeError("관리 포트의 길이 열리지 않았다")
        time.sleep(1)


def browser_rounds(rounds: Rounds, service: str, label: str) -> None:
    """브라우저 컨테이너 하나를 돌려 그 스크립트가 찍은 회차를 싣는다.

    `browser` 는 프록시를 지나는 길(W 회차)이고, `browser_local` 은 관리자 페이지 자리의 네트워크를
    함께 써서 프록시 없이 http://127.0.0.1:3000 으로 여는 길(L 회차)이다.
    """
    done = compose("--profile", "browser", "run", "--rm", service, check=False, timeout=900)
    try:
        loaded = json.loads(done.stdout)
    except json.JSONDecodeError:
        rounds.note(label, f"출력을 읽지 못했다: {done.stderr.strip()[-400:]}", measured=False)
        return
    say(f"판 {label}: {json.dumps(loaded['versions'], ensure_ascii=False)}")
    for entry in loaded["rounds"]:
        rounds.note(entry["label"], entry["result"], measured=bool(entry["measured"]))
    for line in json.dumps(loaded["facts"], ensure_ascii=False, indent=2).splitlines():
        say(f"    {line}")
    if loaded["failure"] is not None:
        rounds.note(label, f"실행이 멈췄다: {loaded['failure']}", measured=False)


def measure(rounds: Rounds) -> None:
    def header(name: str, port: str, hop: str | None, *, forged: bool = False) -> None:
        rounds.run(name, lambda: header_round(name, port, hop, forged=forged))

    header("H1-관리포트", "admin", "admin")
    header("H2-관리포트-지어보냄", "admin", "admin", forged=True)
    header("H3-직접", "direct", None)
    header("H4-직접-지어보냄", "direct", None, forged=True)
    header("H5-443자리", "api", "api")
    header("H6-443자리-지어보냄", "api", "api", forged=True)
    rounds.run(
        "H7-프록시직행-지어보냄",
        lambda: header_round(
            "H7-프록시직행", "admin_split", "admin_split", forged=True, surface="ingest"
        ),
    )

    rounds.run("C1-로그인-쿠키줄", lambda: cookie_line_round("C1-로그인-쿠키줄", "login"))
    rounds.run("C2-로그아웃-지우는줄", lambda: cookie_line_round("C2-로그아웃-지우는줄", "logout"))

    rounds.run("X1-443자리-후보-쿠키", lambda: api_cookie_round("X1-후보-쿠키", "api", "api"))
    rounds.run(
        "X2-443자리-대조-쿠키",
        lambda: api_cookie_round("X2-대조-쿠키", "api_control", "api_control"),
    )
    login = f"/api/v1/auth/login/{t('x-api-login')}"
    rounds.run("X3-443자리-로그인경로", lambda: blocked_path_round("api", "POST", login, "api"))
    rounds.run("X4-관리포트-mcp", lambda: blocked_path_round("admin", "POST", "/mcp", "admin"))
    rounds.run(
        "X4-443자리-mcp(대조)", lambda: passed_path_round("x-mcp", "api", "POST", "/mcp", "api")
    )
    for path in ("/health", "/openapi.json", "/docs"):
        rounds.run(
            f"X5-관리포트-{path}",
            lambda path=path: blocked_path_round("admin", "GET", path, "admin"),
        )
    rounds.run(
        "X6-관리포트-수집경로",
        lambda: passed_path_round("x-ingest", "admin", "POST", "/api/v1/ingest/echo", "admin"),
    )

    rounds.run(
        "X7-프록시직행-수집경로-쿠키",
        lambda: api_cookie_round("X7-프록시직행", "admin_split", "admin_split", surface="ingest"),
    )

    # 400MiB 회차는 본문을 통째로 쥐는 길과 흘려 넘기는 길을 메모리로 가르려는 것이다. 100MiB 로는
    # Node 가 아직 거두지 않은 쓰레기와 healthcheck 가 띄우는 프로세스의 몫에 묻혀 갈리지 않았다.
    slow, small, big = 0.05, 8, 400
    uploads = {
        "B1-관리포트-올리기": Upload("admin", "admin"),
        "B2-관리포트-올리기-느리게": Upload("admin", "admin", pause=slow),
        "B3-443자리-올리기": Upload("api", "api"),
        "B4-443자리-올리기-느리게": Upload("api", "api", pause=slow),
        "B5-직접-올리기": Upload("direct", None),
        "B6-관리포트-413": Upload("admin", "admin", action="toolarge"),
        "B7-관리포트-올리기-8MiB": Upload("admin", "admin", blocks=small),
        "B8-관리포트-413-8MiB": Upload("admin", "admin", action="toolarge", blocks=small),
        "B9-한도올림-올리기": Upload("admin_big", "admin_big"),
        "B10-한도올림-올리기-느리게": Upload("admin_big", "admin_big", pause=slow),
        "B11-한도올림-413": Upload("admin_big", "admin_big", action="toolarge"),
        "B12-전용처리기-올리기": Upload("admin", "admin", handler=True),
        "B13-전용처리기-올리기-느리게": Upload("admin", "admin", pause=slow, handler=True),
        "B14-전용처리기-413": Upload("admin", "admin", action="toolarge", handler=True),
        "B15-전용처리기-직접-올리기": Upload("direct", None, handler=True),
        "B16-프록시직행-올리기": Upload("admin_split", "admin_split"),
        "B17-프록시직행-올리기-느리게": Upload("admin_split", "admin_split", pause=slow),
        "B18-프록시직행-413": Upload("admin_split", "admin_split", action="toolarge"),
        "B19-한도올림-올리기-400MiB": Upload("admin_big", "admin_big", blocks=big),
        "B20-전용처리기-올리기-400MiB": Upload("admin", "admin", blocks=big, handler=True),
        "B21-프록시직행-올리기-400MiB": Upload("admin_split", "admin_split", blocks=big),
    }
    for name, case in uploads.items():
        rounds.run(name, lambda name=name, case=case: upload_round(name, case))

    rounds.run("D1-관리포트-내려받기", lambda: download_round("D1-내려받기", "admin", "admin"))
    rounds.run("D2-관리포트-Range", range_round)
    rounds.run(
        "D3-관리포트-느린수신",
        lambda: download_round("D3-느린수신", "admin", "admin", pause=0.08),
    )
    rounds.run(
        "D4-관리포트대조-느린수신",
        lambda: download_round("D4-대조-느린수신", "admin_notemp", "admin_no_temp", pause=0.08),
    )
    rounds.run("D5-직접-내려받기", lambda: download_round("D5-직접-내려받기", "direct", None))

    slow_rounds(rounds)
    browser_rounds(rounds, "browser", "W-브라우저")
    browser_rounds(rounds, "browser_local", "L-브라우저-프록시없음")

    (WORK / "stub_log.json").write_text(
        json.dumps(stub_log(), ensure_ascii=False, indent=1), encoding="utf-8"
    )
    rounds.run("U1-대역이-멈췄을때", lambda: stopped_round("server"))
    rounds.run("U2-관리자페이지자리가-멈췄을때", lambda: stopped_round("admin", timeout=100.0))


def teardown(*, keep: bool) -> bool:
    if keep:
        say(f"--keep: 내리지 않았다. docker compose -p {PROJECT} -f {COMPOSE_FILE} down -v")
        return True
    down = compose("down", "-v", "--remove-orphans", "--timeout", "5", check=False, timeout=300)
    label = f"label=com.docker.compose.project={PROJECT}"
    left = run(["docker", "ps", "-a", "-q", "--filter", label], check=False).stdout.strip()
    say(f"내림: 종료 {down.returncode}, 남은 컨테이너 {len(left.split())}개")
    return down.returncode == 0 and not left


def bring_up(*, build: bool) -> None:
    make_certificate()
    if build:
        compose("--profile", "browser", "build", "admin", "browser", timeout=1800)
    compose("up", "-d", "--wait", "--wait-timeout", "300", timeout=600)
    discover()
    versions()
    wait_ready()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    if args.out is not None:
        STATE.out = args.out.open("w", encoding="utf-8", newline="\n")
    names = (
        "stub", "direct", "admin", "admin_notemp", "api", "api_control", "admin_big", "admin_split",
    )  # fmt: skip
    STATE.ports = dict(zip(names, free_ports(len(names)), strict=True))
    rounds = Rounds()
    failure: str | None = None
    try:
        bring_up(build=not args.no_build)
        measure(rounds)
    except Exception as error:
        failure = repr(error)
        say(f"실행이 멈췄다: {failure}")
    finally:
        torn = teardown(keep=args.keep)
    say(
        f"측정 {len(rounds.entries) - rounds.unmeasured()}회차, 측정 아님 {rounds.unmeasured()}회차"
    )
    ok = failure is None and torn and rounds.unmeasured() == 0 and len(rounds.entries) > 0
    say(f"종료 코드 {0 if ok else 1}")
    if STATE.out is not None:
        STATE.out.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
