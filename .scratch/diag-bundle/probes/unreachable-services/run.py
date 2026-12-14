"""diag-bundle 명세의 프로브. 서버 이미지의 파이썬(`httpx`, `psycopg`)이 같은 Docker 네트워크의 다른
서비스에 닿지 못할 때 실제로 어떤 오류를 보는지 잰다.

    uv run python .scratch/diag-bundle/probes/unreachable-services/run.py [--out <출력 파일>]
    [--count <회차 1의 요청 수>] [--interval <회차 1의 요청 간격(초)>]

하는 일(출력의 머리글 차례)
0. 환경과 이미지를 찍고(이미지마다 `docker image inspect` 의 id 와 라벨
   `org.opencontainers.image.revision`), 같은 폴더의 `compose.yaml` 로 `client`, `admin`,
   `postgres` 를 띄운다. 그 앞에 새 볼륨 `models` 의 뿌리를 사용자 번호 10001 의 것으로 바꾼다.
1. 빈 모델 폴더로 다시 뜨기를 되풀이하는 임베딩 서버. `embedding` 을 띄우고 약 1초 간격으로
   `http://embedding:80/health` 를 요청한다. 끝에 상태와 결과의 조합마다 건수, `RestartCount` 가
   바뀐 때, 컨테이너가 뜨고 끝난 때, 컨테이너의 마지막 로그 30줄을 찍는다.
2. 멈춘 서비스. `docker compose stop embedding` 뒤.
3. 한 번도 만들지 않은 서비스. `http://reranker:80/health`.
4. 관리자 페이지. 떠 있을 때, 듣지 않는 포트, `pause`, `stop`, `rm -sf` 뒤.
5. 데이터베이스. `psycopg.connect(<주소>, connect_timeout=5)` 를 떠 있을 때, `pause`, `stop` 뒤.
   떠 있을 때는 듣지 않는 포트와 틀린 비밀번호로도 붙어 본다(덧붙임).
6. 한 번 띄워 치는 컨테이너. `docker compose run --rm --no-deps -T client ...` 로 띄운 컨테이너에서
   `admin` 과, 다시 뜨기를 되풀이하게 한 `embedding` 을 요청한다.
7. 덧붙임. 바깥으로 나가는 길이 있는 네트워크에도 붙은 `client-ext`, 거기에 더해 바깥 DNS 를 답하지
   않는 주소로 준 `client-deaddns` 에서 멈춘 서비스와 만들지 않은 서비스를 요청한다. `client-ext`
   에서는 다시 뜨기를 되풀이하게 한 `embedding` 도 요청한다.
7-1. 덧붙임. 회차 2, 3, 4, 4-1, 6, 7 의 요청을 `httpx.AsyncClient(timeout=5)` 로 다시 보낸다.
8. 치우기.

요청은 모두 서버 이미지의 컨테이너 안에서 도는 `IN_CONTAINER_PY`(이 파일의 상수)가 보낸다.
`docker compose exec -T <서비스> python -X utf8 -u -c <IN_CONTAINER_PY>` 한 벌이 표준 입력으로
명령을 한 줄씩 받아 그때마다 요청 하나를 보내고 한 줄로 답한다. 요청 하나는 `socket.getaddrinfo` 한
번과 `httpx.get(<주소>, timeout=5)` 한 번이다(데이터베이스는 `psycopg.connect` 한 번). 회차 7-1
은 `httpx.get` 자리에 `httpx.AsyncClient(timeout=5)` 의 `get` 을 쓰고 줄에 "비동기 요청" 이라고
찍는다. 이 파일은 요청 직전과 직후에 호스트에서 `docker inspect` 로 대상 컨테이너의 상태를 읽어
같은 줄에 찍는다.

요청 줄의 칸은 차례로 번호, 회차(또는 그 묶음)를 시작한 때부터 지난 초, 직전 상태, 결과와 걸린
시간, 직후 상태, 판정이다. 실패한 요청은 예외의 종류와 글 뒤에 `__cause__` 만 따라간 사슬을 찍고,
`__cause__` 가 없는 자리에서 `__context__` 를 따라간 사슬이 그것과 다르면 그것도 찍는다. 건수를 세는
줄의 "요청에 걸린 시간" 은 `httpx.get`(또는 `psycopg.connect`) 한 번의 것이고 앞의
`socket.getaddrinfo` 는 들지 않는다. 판정은 둘 가운데 하나다.
- 상태가 정해진 묶음(멈춤, 없음 등): 직전과 직후의 `Status` 가 기대한 값이고 `RestartCount` 가
  같으면 `측정`, 아니면 `측정 아님` 이다.
- 다시 뜨기를 되풀이하는 묶음: 직후에 읽은 `.State.StartedAt`, `.State.FinishedAt` 을 요청을 보낸
  때와 견주어 요청이 도는 동안 컨테이너의 프로세스가 `떠 있음`, `내려가 있음`, `걸침`(요청 도중에
  바뀜) 가운데 무엇이었는지 찍는다. 요청을 보낸 때는 컨테이너 안의 `time.time()` 이다.

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 판정은 README 가 한다. 스택을 띄우는 일처럼 뒤의
측정이 기대는 준비가 실패하면 멈추고 종료 코드가 1 이다.

출력에서 `<프로브>` 는 이 폴더, `<저장소>` 는 저장소 루트다. 명령과 그 출력은 `$ `, `  out| `,
`  err| `, `  종료 코드 N` 으로 찍는다. 표준 출력과 표준 오류를 따로 받으므로 둘 사이의 차례는 남지
않는다. 데이터베이스 비밀번호는 실행마다 새로 지은 버릴 값이고 출력에서 `***` 로 가린다. 회차 5 의
틀린 비밀번호도 실행마다 새로 지은 다른 값이고 `***(틀린 값)` 으로 가린다.

필요한 것: Docker Engine 과 Docker Compose, 이 저장소의 `uv` 환경, `compose.yaml` 이 적은 이미지
넷(로컬에 있어야 한다. 하나라도 없으면 받지 않고 멈춘다). 호스트 포트는 열지 않는다. 회차 7 과
7-1 이 쓰는 `client-ext` 와 `client-deaddns` 만 바깥으로 나가는 길이 있고, 이름 `embedding`,
`reranker` 를 묻는 DNS 질의가 그 길로 나간다.

만드는 것: Docker 프로젝트 `rag-diag-probe-<무작위 8자>`(컨테이너, 볼륨 `models`·`postgres`,
네트워크 `default`·`outside`). 끝나면 그 프로젝트만 `down -v --remove-orphans` 로 내린다.
"""

import argparse
import io
import json
import os
import platform
import queue
import re
import secrets
import shlex
import subprocess
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
COMPOSE_FILE: Final = HERE / "compose.yaml"
PROJECT_PREFIX: Final = "rag-diag-probe"
PASSWORD_VARIABLE: Final = "RAG_DIAG_PROBE_POSTGRES_PASSWORD"
REVISION_LABEL: Final = "org.opencontainers.image.revision"
SERVICES: Final = (
    "embedding",
    "reranker",
    "admin",
    "postgres",
    "client",
    "client-ext",
    "client-deaddns",
)
EMBEDDING_URL: Final = "http://embedding:80/health"
RERANKER_URL: Final = "http://reranker:80/health"
ADMIN_URL: Final = "http://admin:3000/login"
ADMIN_CLOSED_URL: Final = "http://admin:3001/"
MAX_LINES: Final = 60
MAX_WIDTH: Final = 400
ANSI: Final = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

NONE: Final = "컨테이너 없음"
UNKNOWN: Final = "읽지 못함"
UP: Final = "떠 있음"
DOWN: Final = "내려가 있음"
ACROSS: Final = "걸침"
UNSURE: Final = "가르지 못함"

STATE_FORMAT: Final = "{{.RestartCount}}|{{json .State}}"

# 새 볼륨 models 의 모양. 뿌리의 소유와 모드, 든 것의 수, 앞의 스무 개다.
VOLUME_SH: Final = (
    "echo root=$(stat -c '%u:%g %a' /data);"
    " echo entries=$(find /data -mindepth 1 | wc -l);"
    " find /data -mindepth 1 | head -n 20"
)
CHOWN_SH: Final = "chown 10001:10001 /data; " + VOLUME_SH

# 서버 이미지의 컨테이너 안에서 돈다. 표준 입력의 한 줄이 명령 하나이고, 답은 탭으로 나눈 한 줄이다.
# 답의 첫 세 칸은 명령, 시작한 때, 끝난 때(둘 다 time.time())다.
# - http <주소>: socket.getaddrinfo 한 번, 이어서 httpx.get(<주소>, timeout=5) 한 번.
# - ahttp <주소>: socket.getaddrinfo 한 번, 이어서 httpx.AsyncClient(timeout=5) 의 get 한 번.
# - pg <주소>: psycopg.connect(<주소>, connect_timeout=5) 한 번. 예외의 글, repr, traceback 에
#   비밀번호가 있는지 보고, 답에 싣는 글에서는 비밀번호를 *** 로 바꾼다.
# - tcp <호스트> <포트>: socket.create_connection 한 번(제한 3초).
# - versions: 파이썬과 라이브러리의 버전.
# - now: 시각만.
IN_CONTAINER_PY: Final = r"""
import asyncio
import platform
import socket
import sys
import time
import traceback
from urllib.parse import urlsplit

import httpcore
import httpx
import psycopg
from psycopg.conninfo import conninfo_to_dict


def kind(error):
    module = type(error).__module__
    name = type(error).__qualname__
    return name if module == "builtins" else module + "." + name


def flat(value):
    return " ".join(str(value).split())


def link(error):
    number = getattr(error, "errno", None)
    return kind(error) + ("" if number is None else "(errno=" + str(number) + ")")


def causes(error):
    links = []
    cause = error.__cause__
    while cause is not None and len(links) < 10:
        links.append(link(cause))
        cause = cause.__cause__
    return " <- ".join(links)


def contexts(error):
    links = []
    cause = error.__cause__ or error.__context__
    while cause is not None and len(links) < 10:
        links.append(link(cause))
        cause = cause.__cause__ or cause.__context__
    return " <- ".join(links)


def chains(error):
    return [causes(error), contexts(error)]


def took(started):
    return format(time.monotonic() - started, ".3f")


def resolve(host, port):
    started = time.monotonic()
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        fields = ["ok", ",".join(sorted({item[4][0] for item in found}))]
    except OSError as error:
        fields = ["fail", kind(error) + " errno=" + str(error.errno) + " " + flat(error.strerror)]
    return [*fields, took(started)]


async def fetch(url):
    async with httpx.AsyncClient(timeout=5) as client:
        return await client.get(url)


def request(url, command):
    started = time.monotonic()
    try:
        if command == "ahttp":
            response = asyncio.run(fetch(url))
        else:
            response = httpx.get(url, timeout=5)
        text = "status=" + str(response.status_code)
        text += " location=" + response.headers.get("location", "(none)")
        fields = ["ok", text, "", ""]
    except Exception as error:
        fields = ["fail", kind(error) + ": " + (flat(error) or "(empty)"), *chains(error)]
    return [*fields, took(started)]


def connect(conninfo):
    password = conninfo_to_dict(conninfo).get("password") or ""
    started = time.monotonic()
    leak = "no"
    try:
        with psycopg.connect(conninfo, connect_timeout=5) as connection:
            row = connection.execute("select 1").fetchone()
            version = str(connection.info.server_version)
        fields = ["ok", "server_version=" + version + " select_1=" + str(row), "", ""]
    except Exception as error:
        texts = [str(error), repr(error), "".join(traceback.format_exception(error))]
        if password and any(password in text for text in texts):
            leak = "yes"
        shown = flat(error).replace(password, "***") if password else flat(error)
        fields = ["fail", kind(error) + ": " + (shown or "(empty)"), *chains(error)]
    return [*fields, leak, str(len(password)), took(started)]


def tcp(host, port):
    started = time.monotonic()
    try:
        socket.create_connection((host, int(port)), timeout=3).close()
        fields = ["ok", "connected"]
    except OSError as error:
        fields = ["fail", kind(error) + ": " + flat(error)]
    return [*fields, took(started)]


def versions():
    return [
        "python=" + platform.python_version(),
        "libc=" + "-".join(platform.libc_ver()),
        "httpx=" + httpx.__version__,
        "httpcore=" + httpcore.__version__,
        "psycopg=" + psycopg.__version__,
        "psycopg_impl=" + psycopg.pq.__impl__,
        "libpq=" + str(psycopg.pq.version()),
    ]


print("ready\t" + socket.gethostname(), flush=True)
for line in sys.stdin:
    command, _, argument = line.strip().partition(" ")
    at = time.time()
    if command in ("http", "ahttp"):
        parts = urlsplit(argument)
        fields = [*resolve(parts.hostname, parts.port), *request(argument, command)]
    elif command == "pg":
        fields = connect(argument)
    elif command == "tcp":
        fields = tcp(*argument.split(" "))
    elif command == "versions":
        fields = versions()
    else:
        fields = []
    print("\t".join([command, format(at, ".6f"), format(time.time(), ".6f"), *fields]), flush=True)
"""


# ------------------------------ 찍기 ------------------------------
@dataclass
class Output:
    file: IO[str] | None = None
    secrets: dict[str, str] = field(default_factory=dict)
    paths: list[tuple[str, str]] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)


OUTPUT: Final = Output()


def say(text: str = "") -> None:
    for secret, mask in OUTPUT.secrets.items():
        text = text.replace(secret, mask)
    for path, name in OUTPUT.paths:
        text = text.replace(path, name)
    print(text, flush=True)
    if OUTPUT.file is not None:
        OUTPUT.file.write(text + "\n")
        OUTPUT.file.flush()


def head(text: str) -> None:
    say()
    say(f"== {text}")


def sub(text: str) -> None:
    say(f"-- {text}")


def name_path(path: Path, name: str) -> None:
    """출력에서 이 경로를 이름으로 바꿔 찍게 한다. 긴 경로가 먼저 바뀌게 차례를 맞춘다."""
    OUTPUT.paths.append((str(path), name))
    OUTPUT.paths.append((path.as_posix(), name))
    OUTPUT.paths.sort(key=lambda pair: len(pair[0]), reverse=True)


@dataclass(frozen=True)
class Ran:
    code: int
    out: str
    err: str
    seconds: float


def decode(data: bytes) -> str:
    """바이트를 글로 바꾼다. 색을 입히는 제어 글자를 떼고, 홀로 선 CR 은 줄 끝으로 본다."""
    text = data.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    return ANSI.sub("", text)


def render(argv: list[str]) -> str:
    return " ".join(OUTPUT.aliases.get(arg) or shlex.quote(arg) for arg in argv)


def call(argv: list[str], *, env: dict[str, str] | None = None, timeout: float = 300) -> Ran:
    """명령을 이 폴더에서 돌린다. 찍지 않는다. 표준 입력은 빈 입력이다."""
    started = time.monotonic()
    done = subprocess.run(
        argv,
        cwd=HERE,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    seconds = time.monotonic() - started
    return Ran(done.returncode, decode(done.stdout), decode(done.stderr), seconds)


def say_block(mark: str, text: str) -> None:
    lines = text.splitlines()
    shown = lines
    if len(lines) > MAX_LINES:
        shown = [*lines[: MAX_LINES - 15], f"... ({len(lines) - MAX_LINES}줄 줄임)", *lines[-15:]]
    for line in shown:
        say(f"  {mark}| {line[:MAX_WIDTH]}")


def say_ran(ran: Ran, *, quiet: bool = False) -> None:
    if not quiet or ran.code != 0:
        say_block("out", ran.out)
        say_block("err", ran.err)
    say(f"  종료 코드 {ran.code} ({ran.seconds:.1f}초)")


def show(
    argv: list[str],
    *,
    env: dict[str, str] | None = None,
    quiet: bool = False,
    timeout: float = 300,
) -> Ran:
    """명령과 그 출력을 찍는다. `quiet` 이면 성공한 명령의 출력은 찍지 않는다."""
    say("$ " + render(argv))
    ran = call(argv, env=env, timeout=timeout)
    say_ran(ran, quiet=quiet)
    return ran


def must(ran: Ran, what: str) -> Ran:
    if ran.code != 0:
        raise SystemExit(f"{what} 이(가) 실패해 프로브를 멈춘다(종료 코드 {ran.code})")
    return ran


def clean_environment() -> dict[str, str]:
    """compose 가 이 셸에서 값을 받지 않게 한다."""
    prefixes = ("RAG_", "POSTGRES_", "COMPOSE_", "PG")
    return {name: value for name, value in os.environ.items() if not name.startswith(prefixes)}


def dig(data: object, *path: str | int) -> object:
    """JSON 으로 읽은 값에서 경로를 따라 내려간다. 길이 끊기면 None 이다."""
    for step in path:
        if isinstance(step, int) and isinstance(data, list) and step < len(data):
            data = data[step]
        elif isinstance(step, str) and isinstance(data, dict):
            data = data.get(step)
        else:
            return None
    return data


def text_of(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "-" if value is None else str(value)


def epoch(value: object) -> float | None:
    """`docker inspect` 가 내는 시각을 초로 바꾼다. 한 번도 없던 일의 시각(0001년)은 None 이다."""
    if not isinstance(value, str) or value.startswith("0001-"):
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def images_in_compose() -> list[str]:
    text = COMPOSE_FILE.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"^\s+image: (\S+)$", text, re.MULTILINE)))


# ------------------------------ 요청과 상태 ------------------------------
@dataclass(frozen=True)
class State:
    """`docker inspect` 로 읽은 컨테이너의 상태. `started`, `finished` 는 초로 바꾼 시각이다."""

    status: str
    restarting: str = "-"
    restarts: str = "-"
    exit_code: str = "-"
    health: str = "-"
    started: float | None = None
    finished: float | None = None

    def text(self, base: float | None = None) -> str:
        """`base` 를 주면 뜬 때와 끝난 때를 그때부터 지난 초로 덧붙이고, 주지 않으면 건강 상태를
        덧붙인다."""
        if self.status in (NONE, UNKNOWN):
            return self.status
        text = (
            f"Status={self.status} Restarting={self.restarting}"
            f" RestartCount={self.restarts} ExitCode={self.exit_code}"
        )
        if base is None:
            return text if self.health == "-" else f"{text} Health={self.health}"
        started = "-" if self.started is None else f"{self.started - base:+.2f}"
        finished = "-" if self.finished is None else f"{self.finished - base:+.2f}"
        return f"{text} StartedAt={started} FinishedAt={finished}"


@dataclass(frozen=True)
class Answer:
    """컨테이너 안에서 보낸 요청 하나의 결과. `shown` 은 줄에 찍는 글, `key` 는 건수를 세는
    글이다."""

    at: float
    ended: float
    shown: str
    key: str
    seconds: float


@dataclass(frozen=True)
class Row:
    number: int
    before: State
    after: State
    answer: Answer
    held: bool
    span: str
    since: float | None
    verdict: str
    measured: bool


def outcome(flag: str, text: str) -> str:
    return ("성공 " if flag == "ok" else "실패 ") + text


def chain_text(causes: str, contexts: str) -> str:
    """예외의 원인 사슬 둘을 글로 낸다. 첫째는 `__cause__` 만 따라간 것이고, 둘째는 `__cause__` 가
    없는 자리에서 `__context__` 를 따라간 것이다. 둘이 같으면 첫째만 낸다."""
    text = f" / __cause__ 사슬: {causes or '(없음)'}"
    if contexts != causes:
        text += f" / __context__ 까지 따라간 사슬: {contexts}"
    return text


def http_answer(fields: list[str]) -> Answer:
    """`http`, `ahttp` 명령의 답. 칸은 명령, 시작, 끝, 이름 풀기(성공 여부, 글, 초), 요청(성공 여부,
    글, 원인 사슬 둘, 초)이다. 건수를 셀 때의 걸린 시간은 `httpx.get`(`ahttp` 는
    `httpx.AsyncClient` 의 `get`) 한 번의 것이다. `ahttp` 의 요청은 "비동기 요청" 으로 찍는다."""
    if len(fields) != 11 or fields[0] not in ("http", "ahttp"):
        raise SystemExit(f"http 명령의 답을 읽지 못했다: {fields}")
    resolved = outcome(fields[3], fields[4])
    resolved_key = "성공" if fields[3] == "ok" else resolved
    word = "요청" if fields[0] == "http" else "비동기 요청"
    requested = outcome(fields[6], fields[7])
    if fields[6] != "ok":
        requested += chain_text(fields[8], fields[9])
    return Answer(
        at=float(fields[1]),
        ended=float(fields[2]),
        shown=f"이름 풀기 {resolved} ({fields[5]}초) | {word} {requested} ({fields[10]}초)",
        key=f"이름 풀기 {resolved_key} | {word} {requested}",
        seconds=float(fields[10]),
    )


def pg_answer(fields: list[str]) -> Answer:
    """`pg` 명령의 답. 칸은 명령, 시작, 끝, 성공 여부, 글, 원인 사슬 둘, 비밀번호가 실렸는지,
    비밀번호의 길이, 초다."""
    if len(fields) != 10 or fields[0] != "pg":
        raise SystemExit(f"pg 명령의 답을 읽지 못했다: {fields}")
    connected = outcome(fields[3], fields[4])
    if fields[3] != "ok":
        leak = "실렸다" if fields[7] == "yes" else "실리지 않았다"
        connected += (
            chain_text(fields[5], fields[6])
            + f" / 예외의 글·repr·traceback 에 비밀번호({fields[8]}자)가 {leak}"
        )
    return Answer(
        at=float(fields[1]),
        ended=float(fields[2]),
        shown=f"psycopg.connect {connected} ({fields[9]}초)",
        key=f"psycopg.connect {connected}",
        seconds=float(fields[9]),
    )


def read_answer(fields: list[str]) -> Answer:
    return pg_answer(fields) if fields[0] == "pg" else http_answer(fields)


def during(answer: Answer, after: State) -> tuple[str, float | None]:
    """요청이 도는 동안 컨테이너의 프로세스가 떠 있었는지를 요청 직후에 읽은 뜬 때와 끝난 때로
    가른다. 둘째 값은 떠 있었으면 뜬 뒤, 내려가 있었으면 끝난 뒤 요청을 보낼 때까지 지난 초다."""
    if after.started is None:
        return UNSURE, None
    if after.status == "running":
        if after.started <= answer.at:
            return UP, answer.at - after.started
        if after.started >= answer.ended and (
            after.finished is None or after.finished <= answer.at
        ):
            return DOWN, None if after.finished is None else answer.at - after.finished
        return ACROSS, None
    if after.finished is None:
        return UNSURE, None
    if after.finished <= answer.at:
        return DOWN, answer.at - after.finished
    if after.started <= answer.at and after.finished >= answer.ended:
        return UP, answer.at - after.started
    return ACROSS, None


def judge(number: int, before: State, after: State, answer: Answer, expect: str | None) -> Row:
    """요청 하나를 판정한다. `expect` 가 없으면 다시 뜨기를 되풀이하는 묶음이다."""
    held = before.status == after.status and before.restarts == after.restarts
    span, since = during(answer, after)
    if expect is None:
        verdict = f"요청 동안 {span}"
        measured = span in (UP, DOWN)
    elif held and after.status == expect:
        verdict = "측정"
        measured = True
    else:
        verdict = f"측정 아님(요청 앞뒤의 상태가 둘 다 {expect} 이(가) 아니다)"
        measured = False
    return Row(number, before, after, answer, held, span, since, verdict, measured)


@dataclass
class Session:
    """컨테이너 안에서 도는 `IN_CONTAINER_PY` 한 벌. 명령을 한 줄 쓰고 답을 한 줄 읽는다."""

    process: subprocess.Popen[bytes]
    host: str = ""
    answers: queue.Queue[str | None] = field(default_factory=queue.Queue)
    errors: list[str] = field(default_factory=list)

    def pump(self) -> None:
        if self.process.stdout is not None:
            for raw in self.process.stdout:
                self.answers.put(decode(raw).rstrip("\n"))
        self.answers.put(None)

    def pump_errors(self) -> None:
        if self.process.stderr is not None:
            for raw in self.process.stderr:
                self.errors.append(decode(raw).rstrip("\n"))

    def read(self, timeout: float = 180) -> list[str]:
        try:
            answer = self.answers.get(timeout=timeout)
        except queue.Empty:
            raise SystemExit(
                f"컨테이너 안의 스크립트가 {timeout:.0f}초 동안 답하지 않았다"
            ) from None
        if answer is None:
            raise SystemExit("컨테이너 안의 스크립트가 끝났다: " + " / ".join(self.errors))
        return answer.split("\t")

    def ask(self, command: str) -> list[str]:
        if self.process.stdin is None:
            raise SystemExit("컨테이너 안의 스크립트에 표준 입력이 없다")
        self.process.stdin.write((command + "\n").encode())
        self.process.stdin.flush()
        return self.read()

    def now(self) -> float:
        return float(self.ask("now")[1])

    def close(self) -> None:
        """표준 입력을 닫아 스크립트를 끝내고 표준 오류에 남은 글과 종료 코드를 찍는다."""
        if self.process.stdin is not None:
            self.process.stdin.close()
        try:
            code = self.process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.process.kill()
            code = self.process.wait()
        say("컨테이너 안의 스크립트를 끝냈다")
        say_block("err", "\n".join(self.errors))
        say(f"  종료 코드 {code}")


# ------------------------------ 프로브 ------------------------------
@dataclass
class Probe:
    project: str
    password: str
    wrong: str
    env: dict[str, str]
    count: int
    interval: float
    sessions: list[Session] = field(default_factory=list)
    summary: dict[str, str] = field(default_factory=dict)

    # ---------- 명령 ----------
    def compose_argv(self, *args: str) -> list[str]:
        return ["docker", "compose", "-p", self.project, "-f", "compose.yaml", *args]

    def compose(self, *args: str, quiet: bool = False, timeout: float = 300) -> Ran:
        return show(self.compose_argv(*args), env=self.env, quiet=quiet, timeout=timeout)

    def container(self, service: str) -> str:
        return f"{self.project}-{service}-1"

    def state(self, service: str) -> State:
        ran = call(["docker", "inspect", "--format", STATE_FORMAT, self.container(service)])
        if ran.code != 0:
            return State(NONE if "no such" in ran.err.lower() else UNKNOWN)
        count, _, raw = ran.out.strip().partition("|")
        data = json.loads(raw)
        return State(
            status=text_of(dig(data, "Status")),
            restarting=text_of(dig(data, "Restarting")),
            restarts=count,
            exit_code=text_of(dig(data, "ExitCode")),
            health=text_of(dig(data, "Health", "Status")),
            started=epoch(dig(data, "StartedAt")),
            finished=epoch(dig(data, "FinishedAt")),
        )

    def services_line(self) -> None:
        """회차의 첫 줄. 그때 서비스마다 컨테이너가 어떤 상태인지 한 줄로 찍는다."""
        ran = call(
            self.compose_argv("ps", "-a", "--format", "{{.Service}}|{{.State}}|{{.Name}}"),
            env=self.env,
        )
        seen: dict[str, list[str]] = {}
        for line in ran.out.splitlines():
            cells = line.split("|")
            if len(cells) == 3:
                one_off = "(run 으로 띄운 것)" if "-run-" in cells[2] else ""
                seen.setdefault(cells[0], []).append(cells[1] + one_off)
        shown = [f"{name}={'+'.join(seen.get(name, [NONE]))}" for name in SERVICES]
        say(f"시작할 때의 서비스(docker compose ps -a, 종료 코드 {ran.code}): " + ", ".join(shown))

    def containers_of(self, service: str) -> None:
        """이 프로젝트에 그 서비스의 컨테이너가 있는지 이름이 아니라 라벨로 찾아 찍는다."""
        labels = [
            f"com.docker.compose.project={self.project}",
            f"com.docker.compose.service={service}",
        ]
        filters = [part for label in labels for part in ("--filter", f"label={label}")]
        ran = show(["docker", "ps", "-a", *filters, "--format", "{{.Names}}|{{.State}}"])
        say(f"서비스 {service} 의 컨테이너 {len(ran.out.split())}개")

    def open(self, *args: str) -> Session:
        """컨테이너 안의 스크립트를 띄우고 준비됐다는 줄을 기다린다."""
        argv = self.compose_argv(*args, "python", "-X", "utf8", "-u", "-c", IN_CONTAINER_PY)
        say("$ " + render(argv) + "   (뒤에서 돈다. 표준 입력으로 명령을 한 줄씩 받는다)")
        process = subprocess.Popen(
            argv,
            cwd=HERE,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        session = Session(process)
        self.sessions.append(session)
        threading.Thread(target=session.pump, daemon=True).start()
        threading.Thread(target=session.pump_errors, daemon=True).start()
        ready = session.read()
        if ready[0] != "ready" or len(ready) != 2:
            raise SystemExit(f"컨테이너 안의 스크립트가 준비됐다는 줄을 내지 않았다: {ready}")
        session.host = ready[1]
        say(f"  스크립트가 도는 컨테이너의 호스트 이름: {session.host}")
        return session

    def shape(self) -> Ran:
        return self.compose("run", "--rm", "--no-deps", "-T", "prepare", VOLUME_SH)

    # ---------- 요청 묶음 ----------
    def burst(
        self,
        session: Session,
        service: str,
        command: str,
        count: int,
        *,
        expect: str | None,
        base: float | None = None,
        interval: float = 1.0,
    ) -> list[Row]:
        """명령 하나를 `count` 번 보낸다. 번마다 직전과 직후에 `service` 의 상태를 읽어 한 줄을
        찍는다. `expect` 는 요청 앞뒤로 기대하는 `Status` 이고, 없으면 다시 뜨기를 되풀이하는
        묶음이다. 앞 번을 시작한 때부터 `interval` 초가 지나야 다음 번을 시작한다."""
        zero = session.now() if base is None else base
        target = "다시 뜨기를 되풀이하는 중" if expect is None else expect
        sub(f"{command} 을(를) {count}번. 대상 {service}, 기대하는 상태: {target}")
        rows: list[Row] = []
        begun = time.monotonic() - interval
        for index in range(count):
            wait = begun + interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            begun = time.monotonic()
            before = self.state(service)
            answer = read_answer(session.ask(command))
            after = self.state(service)
            row = judge(index + 1, before, after, answer, expect)
            times = zero if expect is None else None
            say(
                f"  {row.number:03d} | t=+{answer.at - zero:.2f}초 | 직전 {before.text(times)}"
                f" | {answer.shown} | 직후 {after.text(times)} | {row.verdict}"
            )
            rows.append(row)
        return rows

    def tally(self, label: str, rows: list[Row]) -> None:
        """상태가 정해진 묶음의 건수. 측정인 요청만 결과마다 센다."""
        measured = [row for row in rows if row.measured]
        say(
            f"요청 {len(rows)}개 가운데 측정 {len(measured)}개,"
            f" 측정 아님 {len(rows) - len(measured)}개"
        )
        parts: list[str] = []
        for key, count in Counter(row.answer.key for row in measured).most_common():
            seconds = [row.answer.seconds for row in measured if row.answer.key == key]
            part = f"{count}건 | {key} | 요청에 걸린 시간 {min(seconds):.3f}~{max(seconds):.3f}초"
            say("  " + part)
            parts.append(part)
        self.summary[label] = f"측정 {len(measured)}/{len(rows)}. " + " // ".join(parts)

    def loop_tally(self, label: str, rows: list[Row]) -> None:
        """다시 뜨기를 되풀이하는 묶음의 건수. 직전 상태로 한 번, 요청 동안의 상태로 한 번 센다."""
        spans = Counter(row.span for row in rows)
        say(
            f"요청 {len(rows)}개 가운데 요청 동안 {UP} {spans[UP]}개, {DOWN} {spans[DOWN]}개,"
            f" {ACROSS} {spans[ACROSS]}개, {UNSURE} {spans[UNSURE]}개"
        )
        sub("직전 상태(docker inspect 의 .State.Status)와 결과의 조합마다 건수")
        by_status = Counter((row.before.status, row.answer.key) for row in rows)
        still = Counter((row.before.status, row.answer.key) for row in rows if row.held)
        for (status, key), count in sorted(by_status.items()):
            say(
                f"  {count}건(그 가운데 직후에도 Status 와 RestartCount 가 같던 것"
                f" {still[(status, key)]}건) | 직전 {status} | {key}"
            )
        sub("요청이 도는 동안의 상태(직후의 StartedAt·FinishedAt 을 요청 시각과 견준 것)와 결과")
        parts: list[str] = []
        for span, key in sorted({(row.span, row.answer.key) for row in rows}):
            group = [row for row in rows if (row.span, row.answer.key) == (span, key)]
            seconds = [row.answer.seconds for row in group]
            part = (
                f"{len(group)}건 | 요청 동안 {span} | {key}"
                f" | 요청에 걸린 시간 {min(seconds):.3f}~{max(seconds):.3f}초"
            )
            sinces = [row.since for row in group if row.since is not None]
            if sinces:
                mark = "뜬 뒤" if span == UP else "끝난 뒤"
                part += f" | {mark} {min(sinces):.2f}~{max(sinces):.2f}초에 보낸 요청"
            say("  " + part)
            parts.append(part)
        self.summary[label] = f"요청 {len(rows)}개. " + " // ".join(parts)

    def restart_changes(self, rows: list[Row], base: float) -> None:
        sub("RestartCount 가 바뀐 것을 처음 본 때(t 는 회차를 시작한 때부터 지난 초)")
        last: str | None = None
        last_at: float | None = None
        for row in rows:
            moments = (("직전", row.before, row.answer.at), ("직후", row.after, row.answer.ended))
            for moment, state, at in moments:
                if last is not None and state.restarts != last:
                    gap = "" if last_at is None else f". 앞의 바뀜을 본 때부터 {at - last_at:.2f}초"
                    say(
                        f"  RestartCount {last} -> {state.restarts}: 요청 {row.number:03d} {moment}"
                        f"(t=+{at - base:.2f}초){gap}"
                    )
                    last_at = at
                last = state.restarts

    def cycles(self, rows: list[Row], base: float) -> None:
        """요청 앞뒤로 읽은 상태에서 뜬 때와 끝난 때를 모아 차례로 찍는다. 읽은 뜸 둘 사이에 끝난
        때가 하나 더 읽혔으면 그 사이에 읽지 못한 뜸이 있는 것이라 그렇게 적는다. 끝에
        `RestartCount` 가 는 수를 찍어 읽은 뜸의 수와 견줄 수 있게 한다."""
        sub("컨테이너가 뜨고 끝난 때(읽은 .State.StartedAt, .State.FinishedAt 을 모은 것)")
        starts: set[float] = set()
        ends: dict[float, str] = {}
        for state in [state for row in rows for state in (row.before, row.after)]:
            if state.started is not None:
                starts.add(state.started)
            if state.finished is not None and state.status != "running":
                ends[state.finished] = state.exit_code
            elif state.finished is not None:
                ends.setdefault(state.finished, "?")
        ordered = sorted(starts)
        for index, started in enumerate(ordered):
            following = ordered[index + 1] if index + 1 < len(ordered) else None
            line = f"  {index + 1}번째: 뜸 t=+{started - base:.2f}초"
            ended = min((end for end in ends if end > started), default=None)
            if ended is None or (following is not None and ended > following):
                say(line + " | 끝난 때를 읽지 못했다")
                continue
            line += (
                f" | 끝남 t=+{ended - base:.2f}초(종료 코드 {ends[ended]},"
                f" 돈 시간 {ended - started:.2f}초)"
            )
            if following is not None and any(ended < end < following for end in ends):
                line += (
                    f" | 다음에 읽은 뜸까지 {following - ended:.2f}초"
                    "(그 사이에 읽지 못한 뜸이 있다)"
                )
            elif following is not None:
                line += f" | 다음에 뜰 때까지 {following - ended:.2f}초"
            say(line)
        say(f"읽은 뜬 때 {len(starts)}개, 끝난 때 {len(ends)}개")
        first = rows[0].before.restarts
        final = rows[-1].after.restarts
        say(f"RestartCount: 첫 요청 직전 {first}, 마지막 요청 직후 {final}")

    # ---------- 0 ----------
    def stage_environment(self) -> None:
        head("0. 환경")
        say(f"잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
        say(f"호스트: {platform.platform()}")
        template = "client {{.Client.Version}} / engine {{.Server.Version}}"
        show(["docker", "version", "--format", template + " {{.Server.Os}}/{{.Server.Arch}}"])
        show(["docker", "compose", "version"])
        template = "{{.OperatingSystem}} / kernel {{.KernelVersion}} / storage {{.Driver}}"
        show(["docker", "info", "--format", template])
        show(["git", "-c", "core.longpaths=true", "-C", str(ROOT), "rev-parse", "HEAD"])
        say(f"이 실행의 Docker 프로젝트 이름: {self.project}")
        sub(f"이미지(docker image inspect 로 읽은 id, 라벨 {REVISION_LABEL}, 지은 때)")
        missing: list[str] = []
        for image in images_in_compose():
            ran = call(["docker", "image", "inspect", "--format", "{{json .}}", image])
            if ran.code != 0:
                missing.append(image)
                say(f"  {image}: 로컬에 없다")
                continue
            data = json.loads(ran.out)
            revision = text_of(dig(data, "Config", "Labels", REVISION_LABEL))
            created = text_of(dig(data, "Created"))
            say(f"  {image}: id={text_of(dig(data, 'Id'))} revision={revision} created={created}")
        if missing:
            raise SystemExit(f"로컬에 없는 이미지 {len(missing)}개. 받지 않고 프로브를 멈춘다")

    def stage_setup(self) -> Session:
        head("0-1. 준비. 빈 모델 볼륨을 10001 의 것으로 바꾸고 client, admin, postgres 를 띄운다")
        must(
            self.compose("run", "--rm", "--no-deps", "-T", "prepare", CHOWN_SH),
            "모델 볼륨 준비",
        )
        waiting = ("up", "-d", "--no-deps", "--wait", "--wait-timeout", "180")
        must(self.compose(*waiting, "client", "admin", "postgres", quiet=True), "스택 띄우기")
        sub("네트워크(docker network inspect)")
        for network in (f"{self.project}_default",):
            self.network(network)
        sub("client 의 /etc/resolv.conf")
        self.compose("exec", "-T", "client", "cat", "/etc/resolv.conf")
        session = self.open("exec", "-T", "client")
        say("  컨테이너 안의 버전: " + " ".join(session.ask("versions")[3:]))
        outside = session.ask("tcp 192.0.2.1 80")
        say(
            "  client 에서 바깥 주소(192.0.2.1:80, 문서용 대역)로 TCP 연결:"
            f" {outcome(outside[3], outside[4])} ({outside[5]}초)"
        )
        return session

    def network(self, name: str) -> None:
        ran = call(["docker", "network", "inspect", "--format", "{{json .}}", name])
        if ran.code != 0:
            say(f"  {name}: 읽지 못했다({ran.err.strip()})")
            return
        data = json.loads(ran.out)
        say(
            f"  {name}: Driver={text_of(dig(data, 'Driver'))}"
            f" Internal={text_of(dig(data, 'Internal'))}"
            f" EnableIPv6={text_of(dig(data, 'EnableIPv6'))}"
            f" Subnet={text_of(dig(data, 'IPAM', 'Config', 0, 'Subnet'))}"
        )

    # ---------- 1 ----------
    def stage_restart_loop(self, session: Session) -> None:
        head("1. 빈 모델 폴더로 다시 뜨기를 되풀이하는 임베딩 서버")
        self.services_line()
        sub("띄우기 전의 모델 볼륨")
        self.shape()
        base = session.now()
        must(self.compose("up", "-d", "--no-deps", "embedding"), "임베딩 서버 띄우기")
        rows = self.burst(
            session,
            "embedding",
            f"http {EMBEDDING_URL}",
            self.count,
            expect=None,
            base=base,
            interval=self.interval,
        )
        self.loop_tally("1 다시 뜨기를 되풀이하는 embedding", rows)
        self.restart_changes(rows, base)
        self.cycles(rows, base)
        if rows[0].before.restarts == rows[-1].after.restarts:
            say("측정 아님: RestartCount 가 늘지 않았다. 임베딩 서버가 다시 뜨지 않았다")
        sub("임베딩 서버 컨테이너의 마지막 로그 30줄")
        show(["docker", "logs", "--tail", "30", self.container("embedding")])
        sub("회차 뒤의 모델 볼륨")
        self.shape()

    # ---------- 2, 3 ----------
    def stage_stopped(self, session: Session) -> None:
        head("2. 멈춘 서비스. docker compose stop embedding 뒤")
        self.services_line()
        self.compose("stop", "embedding")
        rows = self.burst(session, "embedding", f"http {EMBEDDING_URL}", 3, expect="exited")
        self.tally("2 멈춘 embedding", rows)

    def stage_never_created(self, session: Session) -> None:
        head("3. 한 번도 만들지 않은 서비스. reranker")
        self.services_line()
        self.containers_of("reranker")
        rows = self.burst(session, "reranker", f"http {RERANKER_URL}", 3, expect=NONE)
        self.tally("3 만들지 않은 reranker", rows)

    # ---------- 4 ----------
    def stage_admin(self, session: Session) -> None:
        head("4. 관리자 페이지")
        self.services_line()
        rows = self.burst(session, "admin", f"http {ADMIN_URL}", 1, expect="running")
        self.tally("4 떠 있는 admin 의 /login", rows)
        rows = self.burst(session, "admin", f"http {ADMIN_CLOSED_URL}", 3, expect="running")
        self.tally("4 떠 있는 admin 의 듣지 않는 포트 3001", rows)

        head("4-1. 관리자 페이지. docker compose pause admin 뒤")
        self.services_line()
        self.compose("pause", "admin")
        rows = self.burst(session, "admin", f"http {ADMIN_URL}", 3, expect="paused")
        self.tally("4-1 pause 한 admin", rows)
        self.compose("unpause", "admin")
        rows = self.burst(session, "admin", f"http {ADMIN_URL}", 1, expect="running")
        self.tally("4-1 unpause 한 뒤의 admin", rows)

        head("4-2. 관리자 페이지. docker compose stop admin 뒤")
        self.services_line()
        self.compose("stop", "admin")
        rows = self.burst(session, "admin", f"http {ADMIN_URL}", 3, expect="exited")
        self.tally("4-2 stop 한 admin", rows)

        head("4-3. 관리자 페이지. docker compose rm -sf admin 뒤")
        self.services_line()
        self.compose("rm", "-sf", "admin")
        self.containers_of("admin")
        rows = self.burst(session, "admin", f"http {ADMIN_URL}", 3, expect=NONE)
        self.tally("4-3 rm 한 admin", rows)

    # ---------- 5 ----------
    def stage_database(self, session: Session) -> None:
        command = f"pg postgresql://rag:{self.password}@postgres:5432/rag"
        head("5. 데이터베이스. 떠 있을 때")
        self.services_line()
        rows = self.burst(session, "postgres", command, 3, expect="running")
        self.tally("5 떠 있는 postgres", rows)
        closed = f"pg postgresql://rag:{self.password}@postgres:5433/rag"
        rows = self.burst(session, "postgres", closed, 3, expect="running")
        self.tally("5 떠 있는 postgres 의 듣지 않는 포트 5433", rows)
        denied = f"pg postgresql://rag:{self.wrong}@postgres:5432/rag"
        rows = self.burst(session, "postgres", denied, 3, expect="running")
        self.tally("5 떠 있는 postgres 에 틀린 비밀번호", rows)

        head("5-1. 데이터베이스. docker compose pause postgres 뒤")
        self.services_line()
        self.compose("pause", "postgres")
        rows = self.burst(session, "postgres", command, 3, expect="paused")
        self.tally("5-1 pause 한 postgres", rows)
        self.compose("unpause", "postgres")
        rows = self.burst(session, "postgres", command, 1, expect="running")
        self.tally("5-1 unpause 한 뒤의 postgres", rows)

        head("5-2. 데이터베이스. docker compose stop postgres 뒤")
        self.services_line()
        self.compose("stop", "postgres")
        rows = self.burst(session, "postgres", command, 3, expect="exited")
        self.tally("5-2 stop 한 postgres", rows)

    # ---------- 6 ----------
    def stage_one_off(self) -> None:
        head("6. 한 번 띄워 치는 컨테이너(docker compose run --rm --no-deps -T client)")
        self.services_line()
        waiting = ("up", "-d", "--no-deps", "--wait", "--wait-timeout", "180")
        must(self.compose(*waiting, "admin", quiet=True), "관리자 페이지 다시 띄우기")
        session = self.open("run", "--rm", "--no-deps", "-T", "client")
        labels = [f"com.docker.compose.project={self.project}", "com.docker.compose.oneoff=True"]
        filters = [part for label in labels for part in ("--filter", f"label={label}")]
        show(["docker", "ps", *filters, "--format", "{{.Names}}|{{.ID}}|{{.Networks}}"])
        rows = self.burst(session, "admin", f"http {ADMIN_URL}", 1, expect="running")
        self.tally("6 run 으로 띄운 컨테이너에서 떠 있는 admin", rows)
        base = session.now()
        must(self.compose("up", "-d", "--no-deps", "embedding"), "임베딩 서버 다시 띄우기")
        rows = self.burst(session, "embedding", f"http {EMBEDDING_URL}", 15, expect=None, base=base)
        self.loop_tally("6 run 으로 띄운 컨테이너에서 다시 뜨기를 되풀이하는 embedding", rows)
        self.cycles(rows, base)
        session.close()
        self.compose("stop", "embedding")

    # ---------- 7 ----------
    def stage_outside_dns(self) -> None:
        head("7. 덧붙임. 바깥으로 나가는 길이 있는 네트워크에도 붙은 컨테이너에서")
        self.services_line()
        extra = ("client-ext", "client-deaddns")
        must(self.compose("up", "-d", "--no-deps", *extra, quiet=True), "덧붙임 컨테이너 띄우기")
        self.network(f"{self.project}_default")
        self.network(f"{self.project}_outside")
        for service in extra:
            head(f"7. 덧붙임. {service} 에서")
            self.services_line()
            sub(f"{service} 의 /etc/resolv.conf")
            self.compose("exec", "-T", service, "cat", "/etc/resolv.conf")
            session = self.open("exec", "-T", service)
            rows = self.burst(session, "admin", f"http {ADMIN_URL}", 1, expect="running")
            self.tally(f"7 {service} 에서 떠 있는 admin", rows)
            rows = self.burst(session, "embedding", f"http {EMBEDDING_URL}", 3, expect="exited")
            self.tally(f"7 {service} 에서 멈춘 embedding", rows)
            rows = self.burst(session, "reranker", f"http {RERANKER_URL}", 3, expect=NONE)
            self.tally(f"7 {service} 에서 만들지 않은 reranker", rows)
            if service == "client-ext":
                self.outside_loop(session)
            session.close()

    def outside_loop(self, session: Session) -> None:
        """바깥 길이 있는 컨테이너에서, 다시 뜨기를 되풀이하게 한 임베딩 서버를 요청한다."""
        base = session.now()
        must(self.compose("up", "-d", "--no-deps", "embedding"), "임베딩 서버 다시 띄우기")
        rows = self.burst(session, "embedding", f"http {EMBEDDING_URL}", 12, expect=None, base=base)
        self.loop_tally("7 client-ext 에서 다시 뜨기를 되풀이하는 embedding", rows)
        self.cycles(rows, base)
        self.compose("stop", "embedding")

    # ---------- 7-1 ----------
    def stage_async(self) -> None:
        """회차 2, 3, 4, 4-1, 6, 7 의 요청을 `httpx.AsyncClient(timeout=5)` 로 다시 보낸다. 제품의
        서버가 임베딩 서버를 부를 때 쓰는 것이 `httpx.AsyncClient` 다."""
        head("7-1. 덧붙임. 같은 요청을 httpx.AsyncClient(timeout=5) 로")
        self.services_line()
        session = self.open("exec", "-T", "client")
        rows = self.burst(session, "admin", f"ahttp {ADMIN_URL}", 1, expect="running")
        self.tally("7-1 비동기. 떠 있는 admin 의 /login", rows)
        rows = self.burst(session, "admin", f"ahttp {ADMIN_CLOSED_URL}", 3, expect="running")
        self.tally("7-1 비동기. 떠 있는 admin 의 듣지 않는 포트 3001", rows)
        rows = self.burst(session, "embedding", f"ahttp {EMBEDDING_URL}", 3, expect="exited")
        self.tally("7-1 비동기. 멈춘 embedding", rows)
        rows = self.burst(session, "reranker", f"ahttp {RERANKER_URL}", 3, expect=NONE)
        self.tally("7-1 비동기. 만들지 않은 reranker", rows)
        self.compose("pause", "admin")
        rows = self.burst(session, "admin", f"ahttp {ADMIN_URL}", 3, expect="paused")
        self.tally("7-1 비동기. pause 한 admin", rows)
        self.compose("unpause", "admin")
        rows = self.burst(session, "admin", f"ahttp {ADMIN_URL}", 1, expect="running")
        self.tally("7-1 비동기. unpause 한 뒤의 admin", rows)
        base = session.now()
        must(self.compose("up", "-d", "--no-deps", "embedding"), "임베딩 서버 다시 띄우기")
        rows = self.burst(
            session, "embedding", f"ahttp {EMBEDDING_URL}", 20, expect=None, base=base
        )
        self.loop_tally("7-1 비동기. 다시 뜨기를 되풀이하는 embedding", rows)
        self.cycles(rows, base)
        self.compose("stop", "embedding")
        session.close()
        for service in ("client-ext", "client-deaddns"):
            session = self.open("exec", "-T", service)
            rows = self.burst(session, "embedding", f"ahttp {EMBEDDING_URL}", 3, expect="exited")
            self.tally(f"7-1 비동기. {service} 에서 멈춘 embedding", rows)
            session.close()

    # ---------- 8 ----------
    def stage_cleanup(self) -> None:
        head("8. 치우기")
        for service in ("admin", "postgres"):
            call(self.compose_argv("unpause", service), env=self.env)
        self.compose("down", "-v", "--remove-orphans", "--timeout", "5", quiet=True)
        for session in self.sessions:
            if session.process.poll() is None:
                session.process.kill()
        listings = (
            (
                "컨테이너",
                ["ps", "-a", "--filter", f"name={PROJECT_PREFIX}", "--format", "{{.Names}}"],
            ),
            (
                "볼륨",
                ["volume", "ls", "--filter", f"name={PROJECT_PREFIX}", "--format", "{{.Name}}"],
            ),
            (
                "네트워크",
                ["network", "ls", "--filter", f"name={PROJECT_PREFIX}", "--format", "{{.Name}}"],
            ),
        )
        for name, args in listings:
            left = call(["docker", *args]).out.split()
            say(f"이름에 {PROJECT_PREFIX} 가 든 남은 {name} {len(left)}개: {' '.join(left)}")

    def run(self) -> None:
        self.stage_environment()
        session = self.stage_setup()
        self.stage_restart_loop(session)
        self.stage_stopped(session)
        self.stage_never_created(session)
        self.stage_admin(session)
        self.stage_database(session)
        session.close()
        self.stage_one_off()
        self.stage_outside_dns()
        self.stage_async()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--count", type=int, default=270, help="회차 1 의 요청 수")
    parser.add_argument("--interval", type=float, default=1.0, help="회차 1 의 요청 간격(초)")
    args = parser.parse_args()
    out: Path = args.out
    count: int = args.count
    interval: float = args.interval
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    password = secrets.token_hex(24)
    wrong = secrets.token_hex(24)
    OUTPUT.secrets[password] = "***"
    OUTPUT.secrets[wrong] = "***(틀린 값)"
    OUTPUT.aliases[IN_CONTAINER_PY] = "<IN_CONTAINER_PY>"
    name_path(HERE, "<프로브>")
    name_path(ROOT, "<저장소>")
    env = {**clean_environment(), PASSWORD_VARIABLE: password}
    project = f"{PROJECT_PREFIX}-{secrets.token_hex(4)}"
    probe = Probe(project, password, wrong, env, count, interval)
    finished = False
    began = time.monotonic()
    with out.open("w", encoding="utf-8", newline="\n") as opened:
        OUTPUT.file = opened
        try:
            probe.run()
            finished = True
        finally:
            probe.stage_cleanup()
            head("간추림")
            say(f"모든 회차를 끝까지 돌았는가: {finished}")
            say(f"처음부터 치우기까지 걸린 시간: {time.monotonic() - began:.0f}초")
            for label, value in probe.summary.items():
                say(f"{label}: {value}")
            OUTPUT.file = None
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
