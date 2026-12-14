"""diag-bundle 명세의 프로브. 실제 단독 설치 스택에서 구별되는 표지가 든 질문과 문서를 보내고 오류를
일으킨 뒤, 이 서버가 쓰지 않는 로그(postgres, embedding, proxy)에 그 표지가 실리는지 센다.

    uv run python .scratch/diag-bundle/probes/other-service-logs/run.py [--out <출력 파일>]
    [--work <작업 폴더>] [--only <장면 번호,...>] [--keep]

ADR 0032 가 명세에 넘긴 물음("이 서버가 쓰지 않는 로그에 질문 내용이나 원본 문서의 내용이 실리는지")
을 잰다. 결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 판정은 README 가 한다.

하는 일(출력의 머리글 차례)
0. 환경과 이미지를 찍고, 모델이 든 Docker 볼륨을 고르고, 배포 파일 묶음을 `tools/release.py bundle`
   로 지어 풀고, `.env` 와 버릴 인증서를 만들고, 스택을 띄운다. 이어서 PostgreSQL 의 로그 설정을
   읽고 토큰, 첫 계정, 밀어 넣는 원천을 만든다.
1. 장면 0~7 을 차례로 돈다. 장면(1, 2, 3, 6 은 그 안의 (가), (나), ... 마다, 4 는 (가)~(마)와
   (바)로 나눠)이 끝나면 앞 보고가 끝난 시각(Docker 데몬의 시계)부터의 로그를 서비스 여섯(postgres,
   embedding, proxy, server, worker, admin)마다 따로 읽어 줄 수와 표지마다 나온 줄 수를 찍는다.
   표지가 나온 줄은 300자까지 찍는다. server 와 worker 는 대조이고, 무슨 일이 났는지 알리려고
   실패를 알린 줄(수준이 warning 이상이거나 오류 코드가 있거나 상태가 500 이상이거나 결과가
   succeeded 가 아닌 줄)을 여덟까지 간추려 찍는다.
   - 0 정상: 문서를 수집 API 로 넣고 색인을 기다린 뒤 MCP 검색(443 자리)과 관리자 페이지의 검색
     시험 경로(관리 포트 자리)로 찾는다.
   - 1 긴 질문: 임베딩 서버의 토큰 한도를 넘는 질문, 본문 한도를 넘는 질문, 임베딩 서버에 바로 보낸
     깨진 요청. 같은 긴 질문을 임베딩 서버에 바로 보내 거절하는지도 본다.
   - 2 검색 도중 데이터베이스 오류: `pause postgres` 를 건 채 검색, 검색이 인증을 지나 임베딩을
     기다리는 동안 `pause postgres`(임베딩 서버를 잠깐 `pause` 해 그 때를 만든다), 표 `chunks` 를
     잠근 채 검색.
   - 3 색인 도중 데이터베이스 오류: 색인 도중 `pause`, 색인 도중 `kill -s SIGKILL`, 조각을 넣는
     문장을 잠금에 걸어 두고 취소(`pg_cancel_backend`)와 끊기(`pg_terminate_backend`).
   - 4 겹치는 값: 같은 키의 문서, 같은 이름의 원천·계정·백업 예약을 차례로, 그리고 한꺼번에.
     덧붙여 (바) 값을 되찍는 오류를 노린 입력(tsquery 연산자 글자와 따옴표가 든 질문, NUL 이 든
     메타데이터, 문서 식별자 자리의 표지).
   - 5 색인 도중 임베딩 서버 오류: 색인 도중 `kill embedding` 뒤 다시 띄운다.
   - 6 프록시: 질의 문자열과 경로의 표지, 서버를 멈춘 동안의 요청, 1MiB 를 넘는 본문, 깨진 요청.
   - 7 데이터베이스 접속 실패(덧붙임): 틀린 비밀번호, 없는 역할, 없는 데이터베이스.
2. 서비스마다 로그 줄의 모양을 찍는다.
3. 치우고 간추린다.

스택은 묶음의 `compose.yaml` 에 같은 폴더의 `compose.probe.yaml` 을 얹어 띄운다. 덮어쓰는 것은
proxy 의 `ports`(비운다)와 embedding 의 `/data`(모델이 이미 든 Docker 볼륨을 읽기 전용으로 붙인다)
둘뿐이다. 읽기 전용으로는 뜨지 않으면 그 볼륨의 모델 폴더를 새 볼륨으로 복사해 붙인다. 이미 있는
볼륨에는 쓰지 않는다. 이미지는 받지 않는다(`up --pull never`). 하나라도 없으면 멈춘다.

요청은 프로젝트 네트워크에 붙인 버릴 컨테이너(서버 이미지)에서 같은 폴더의 `in_network.py` 가
`https://proxy:8443`(443 자리)과 `https://proxy:9443`(관리 포트 자리)으로 보낸다. `Host` 머리는
`.env` 의 `RAG_ALLOWED_HOSTS` 에 넣은 이름이다. 출력에는 `> [자리] 메서드 경로` 로 찍는다.

표지는 실행마다 무작위로 지은 ASCII 낱말이다. 갈래마다 머리(예: `QMARK`)에 무작위 영문 8자를 붙인
밑말을 짓고, 장면마다 밑말 뒤에 장면의 낱말(`ZERO`, `ONE`, ...)을 붙여 쓴다. 로그에서는 밑말을
대소문자를 가리지 않고 찾으므로 어느 장면의 표지든 같은 갈래로 세고, 찍힌 줄의 꼬리 낱말이 어느
장면의 것인지 알린다. 갈래의 뜻은 출력의 "표지" 절이 찍는다. 한글 낱말 `연차휴가`(질문과 문서
본문에 든다)와 그 유니코드 이스케이프 꼴, 그리고 비밀 값(토큰, 데이터베이스 비밀번호, 계정
비밀번호, 로그인 쿠키 값)도 함께 센다.

출력에서 `<프로브>` 는 이 폴더, `<저장소>` 는 저장소 루트, `<작업>` 은 작업 폴더, `<묶음>` 은 푼
묶음 폴더다. 명령과 그 출력은 `$ `, `  out| `, `  err| `, `  종료 코드 N` 으로 찍는다. 비밀번호와
토큰과 쿠키 값은 실행마다 새로 지은 버릴 값이고 출력에서 `***` 로 가린다.

필요한 것: Docker Engine 과 Docker Compose, 이 저장소의 `uv` 환경(python-docx 로 문서를 짓는다),
로컬 이미지 여섯(`compose.yaml` 이 digest 로 적은 nginx·pgvector·TEI 와
`rag-engine-test/rag-engine-{server,worker,admin}:0.1.0-rc.1`), `models--BAAI--bge-m3` 가 든 Docker
볼륨. 임베딩 서버가 메모리를 7GiB 쯤 쓴다. 바깥 네트워크는 쓰지 않는다.

만드는 것: Docker 프로젝트 `rag-diag-logs-<무작위 8자>` 와 그 이름으로 시작하는 요청용 컨테이너
하나. 끝나면 `--keep` 이 아닌 한 그 컨테이너를 지우고 프로젝트만 `down -v --remove-orphans` 로
내리며 작업 폴더(시스템 임시 폴더 아래)를 지운다.
"""

import argparse
import base64
import io
import json
import os
import platform
import re
import secrets
import shlex
import shutil
import string
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final
from urllib.parse import quote

from docx import Document

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
OVERLAY: Final = HERE / "compose.probe.yaml"
HELPER: Final = HERE / "in_network.py"
NAMESPACE: Final = "rag-engine-test"
VERSION: Final = "0.1.0-rc.1"
PROJECT_PREFIX: Final = "rag-diag-logs-"
HOST_NAME: Final = "rag.example.test"
HOST_NAMES: Final = f"localhost,{HOST_NAME}"
MODEL_VOLUMES: Final = (
    "rag-engine-test_tei",
    "rag-latency-probe_tei-data",
    "rag-engine-eval_eval-tei-data",
)
MODEL_FOLDER: Final = "models--BAAI--bge-m3"
OUTSIDE: Final = ("postgres", "embedding", "proxy")
OURS: Final = ("server", "worker", "admin")
SERVICES: Final = (*OUTSIDE, *OURS)
PORT_443: Final = 8443
PORT_ADMIN: Final = 9443
PLACE: Final = {PORT_443: "443 자리", PORT_ADMIN: "관리 포트 자리"}
KOREAN: Final = "연차휴가"
UP_SECONDS: Final = 900
# 서버 설정의 기본값(src/rag_engine/adapters/settings.py 의 search_timeout_seconds). .env 에 주지
# 않는다.
SEARCH_TIMEOUT: Final = 20
SMALL_PARAGRAPHS: Final = 3
MEDIUM_PARAGRAPHS: Final = 150
BIG_PARAGRAPHS: Final = 500
MAX_LINES: Final = 60
MAX_WIDTH: Final = 300
HIT_LINES: Final = 25
SETTLE_SECONDS: Final = 3.0
COOKIE_SECONDS: Final = 150.0
TERMINAL: Final = ("indexed", "failed", "skipped")
# 문서 상태 조회가 실패했을 때 상태 자리에 돌려주는 글의 머리. 이 글은 `TERMINAL` 에 없다.
LOOKUP_FAILED: Final = "(상태 "

# 표지의 갈래와 뜻. 대문자 갈래는 글 속에, 소문자 갈래는 소문자만 받는 이름 칸에 쓴다.
KINDS: Final = {
    "QMARK": "질문",
    "DMARK": "문서 본문",
    "KMARK": "문서 키",
    "FMARK": "파일 이름(문서 제목이 된다)",
    "MMARK": "문서 메타데이터의 값",
    "UMARK": "요청 경로",
    "GMARK": "질의 문자열",
    "YMARK": "프록시에 보낸 요청 본문과 깨진 요청 줄",
    "EMARK": "임베딩 서버에 바로 보낸 요청의 글",
    "NMARK": "임베딩 서버에 바로 보낸 요청의 model 칸",
    "WMARK": "데이터베이스에 접속하며 준 틀린 비밀번호",
    "smark": "원천 이름",
    "amark": "계정 이름",
    "bmark": "백업 예약 이름",
    "rmark": "데이터베이스에 접속하며 준 없는 역할 이름",
    "xmark": "데이터베이스에 접속하며 준 없는 데이터베이스 이름",
}

ANSI: Final = re.compile(r"\x1b\[[0-9;]*m")
UUID_TEXT: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MARK_TEXT: Final = re.compile(r"[A-Za-z]MARK[A-Za-z]+", re.IGNORECASE)
PG_LINE: Final = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+ \S+ \[\d+\] ([A-Z]+): ")
PG_KINDS: Final = ("ERROR", "DETAIL", "STATEMENT", "FATAL", "LOG")
ACCESS_LINE: Final = re.compile(r"^\d{4}-\d\d-\d\dT\S+ (\S+) (\S*) (\S*) (\d{3}) [\d.]+$")
TEI_LEVEL: Final = re.compile(r"^\S+\s+(INFO|WARN|ERROR|DEBUG|TRACE)\s")
QUOTED: Final = re.compile(r"'(?:[^']|'')*'")

PG_SETTINGS: Final = (
    "log_statement",
    "log_min_error_statement",
    "log_min_duration_statement",
    "log_parameter_max_length",
    "log_parameter_max_length_on_error",
    "log_connections",
    "log_error_verbosity",
    "log_line_prefix",
    "log_min_messages",
    "log_destination",
    "logging_collector",
)
SETTINGS_SQL: Final = (
    "SELECT name || '=' || setting FROM pg_settings WHERE name IN (\n"
    + ",\n".join(f"  '{name}'" for name in PG_SETTINGS)
    + "\n) ORDER BY name"
)
MODEL_ID: Final = "BAAI/bge-m3"
LOUD_LEVELS: Final = ("warning", "error", "critical")
# 잠금을 기다리는 다른 세션(프로브의 psql 은 application_name 이 probe 로 시작한다). 문장은
# 220자까지.
BLOCKED_SQL: Final = (
    "SELECT pid || '|' || coalesce(wait_event, '-') || '|'"
    " || left(regexp_replace(query, '\\s+', ' ', 'g'), 220)"
    " FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()"
    " AND application_name NOT LIKE 'probe%'"
)
HOLDING_SQL: Final = (
    "SELECT count(*) FROM pg_stat_activity"
    " WHERE application_name = 'probe-holder' AND state = 'idle in transaction'"
)
LOCK_CHUNKS_SQL: Final = "LOCK TABLE chunks IN ACCESS EXCLUSIVE MODE;"
LOCK_GROUPS_SQL: Final = "SELECT count(*) FROM (SELECT 1 FROM groups FOR UPDATE) AS held;"
CERTIFICATE_SH: Final = (
    "openssl req -x509 -newkey rsa:2048 -nodes -days 7 -keyout /tls/privkey.pem"
    f" -out /tls/fullchain.pem -subj /CN={HOST_NAME}"
    f' -addext "subjectAltName=DNS:{HOST_NAME},DNS:proxy,DNS:localhost" 2>/dev/null'
    " && { chown 0:101 /tls/privkey.pem; chmod 0640 /tls/privkey.pem;"
    " chmod 0644 /tls/fullchain.pem; ls -ln /tls; }"
)


# ------------------------------ 찍기 ------------------------------
@dataclass
class Output:
    file: IO[str] | None = None
    secrets: list[str] = field(default_factory=list)
    paths: list[tuple[str, str]] = field(default_factory=list)
    aliases: dict[str, str] = field(default_factory=dict)


OUTPUT: Final = Output()


def say(text: str = "") -> None:
    for secret in OUTPUT.secrets:
        text = text.replace(secret, "***")
    for path, name in OUTPUT.paths:
        text = text.replace(path, name)
    print(text, flush=True)
    if OUTPUT.file is not None:
        OUTPUT.file.write(text + "\n")
        OUTPUT.file.flush()


def still_ingesting(status: str) -> bool:
    """조회에 성공했고 끝 상태가 아니다. 조회 실패를 알리는 글은 색인 중으로 세지 않는다."""
    return not status.startswith(LOOKUP_FAILED) and status not in TERMINAL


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
    return data.decode("utf-8", "replace").replace("\r\n", "\n")


def render(argv: list[str]) -> str:
    return " ".join(OUTPUT.aliases.get(arg) or shlex.quote(arg) for arg in argv)


def call(
    argv: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: bytes | None = None,
    timeout: float = 600,
) -> Ran:
    """명령을 돌린다. 찍지 않는다. 표준 입력을 주지 않으면 빈 입력이다."""
    started = time.monotonic()
    done = subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        input=stdin,
        stdin=subprocess.DEVNULL if stdin is None else None,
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
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: bytes | None = None,
    note: str | None = None,
    quiet: bool = False,
    timeout: float = 600,
) -> Ran:
    """명령과 그 출력을 찍는다. `quiet` 이면 성공한 명령의 출력은 찍지 않는다. `note` 는 표준
    입력을 글자 그대로 찍지 않을 때 대신 찍는 설명이다."""
    say("$ " + render(argv))
    if note is not None:
        say(f"  stdin| ({note})")
    elif stdin is not None:
        say_block("stdin", decode(stdin))
    ran = call(argv, cwd=cwd, env=env, stdin=stdin, timeout=timeout)
    say_ran(ran, quiet=quiet)
    return ran


def must(ran: Ran, what: str) -> Ran:
    if ran.code != 0:
        raise SystemExit(f"{what} 이(가) 실패해 프로브를 멈춘다(종료 코드 {ran.code})")
    return ran


def table(value: object) -> dict[str, object]:
    return {str(key): item for key, item in value.items()} if isinstance(value, dict) else {}


def rows(value: object) -> list[dict[str, object]]:
    return [table(item) for item in value] if isinstance(value, list) else []


def parse_json(text: str) -> dict[str, object]:
    try:
        loaded: object = json.loads(text)
    except ValueError:
        return {}
    return table(loaded)


def clean_environment() -> dict[str, str]:
    """compose 가 자기 `.env` 가 아니라 이 셸에서 값을 받지 않게 한다."""
    prefixes = ("RAG_", "POSTGRES_", "COMPOSE_", "PG")
    return {name: value for name, value in os.environ.items() if not name.startswith(prefixes)}


def fill_env(example: str, values: dict[str, str]) -> str:
    """`.env.example` 에서 이름이 같은 줄(주석 아닌 줄)의 값을 채운다."""
    lines: list[str] = []
    seen: set[str] = set()
    for line in example.splitlines():
        name, separator, _ = line.partition("=")
        if separator and name in values:
            lines.append(f"{name}={values[name]}")
            seen.add(name)
        else:
            lines.append(line)
    if seen != set(values):
        raise SystemExit(f".env.example 에 없는 칸: {sorted(set(values) - seen)}")
    return "\n".join(lines) + "\n"


def letters(count: int, *, lower: bool = False) -> str:
    alphabet = string.ascii_lowercase if lower else string.ascii_uppercase
    return "".join(secrets.choice(alphabet) for _ in range(count))


def docx_bytes(sentences: list[str]) -> bytes:
    document = Document()
    for sentence in sentences:
        document.add_paragraph(sentence)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# ------------------------------ 로그 읽기 ------------------------------
def strip_stamp(line: str) -> str:
    """`docker compose logs --timestamps` 가 줄 앞에 붙인 시각을 떼고 색 코드를 지운다."""
    _, _, rest = line.partition(" ")
    return ANSI.sub("", rest)


def pg_kind(line: str) -> str:
    matched = PG_LINE.match(line)
    if matched is not None:
        return matched.group(1)
    return "(이어지는 줄)" if line.startswith("\t") else "(머리 없는 줄)"


def pg_entries(lines: list[str]) -> list[tuple[str, str]]:
    """줄을 로그 항목으로 묶는다. 탭으로 시작하는 줄은 앞 항목에 ` ⏎ ` 로 잇는다."""
    entries: list[tuple[str, str]] = []
    for line in lines:
        kind = pg_kind(line)
        if kind == "(이어지는 줄)" and entries:
            entries[-1] = (entries[-1][0], entries[-1][1] + " ⏎ " + line.strip())
        else:
            entries.append((kind, line))
    return entries


def shape(text: str) -> str:
    """줄의 모양. 식별자, 표지, 숫자를 한 글자로 바꾼다."""
    text = UUID_TEXT.sub("<uuid>", text)
    text = MARK_TEXT.sub("<표지>", text)
    return re.sub(r"\d+", "N", text)


def pg_shape(entry: str) -> str:
    return shape(PG_LINE.sub("", entry))


def tei_shape(line: str) -> str:
    _, _, rest = line.partition(" ")
    return shape(re.sub(r'"[^"]*"', '"…"', rest))


def brief(line: str) -> str:
    """우리 서비스의 JSON 로그 줄을 한 줄로 간추린다. 고른 칸과 예외의 종류만 남긴다."""
    record = parse_json(line)
    keys = ("time", "level", "logger", "event", "status", "result", "error_code")
    parts = [f"{key}={record.get(key)}" for key in (*keys, "attempts", "kind", "check")]
    exception = table(record.get("exception"))
    if exception:
        parts.append(f"exception.type={exception.get('type')}")
    return " ".join(part for part in parts if not part.endswith("=None"))


def is_loud(line: str) -> bool:
    """우리 서비스(server, worker)의 JSON 로그 줄이 실패를 알리는 줄인가. 수준이 warning 이상이거나
    `error_code` 가 있거나 `status` 가 500 이상이거나 `result` 가 succeeded 가 아닌 줄이다."""
    record = parse_json(line)
    status = record.get("status")
    return (
        str(record.get("level")) in LOUD_LEVELS
        or record.get("error_code") is not None
        or (isinstance(status, int) and status >= 500)
        or record.get("result") not in (None, "succeeded")
    )


@dataclass(frozen=True)
class Reply:
    """요청 하나의 결과. `status` 가 0 이면 응답을 받지 못했고 `error` 에 까닭이 있다."""

    status: int
    body: str
    seconds: float
    error: str
    cookies: tuple[str, ...]

    def data(self) -> dict[str, object]:
        return parse_json(self.body)


def reply_of(result: dict[str, object]) -> Reply:
    status = result.get("status")
    seconds = result.get("seconds")
    cookies = result.get("cookies")
    return Reply(
        status=status if isinstance(status, int) else 0,
        body=str(result.get("body", "")),
        seconds=float(seconds) if isinstance(seconds, int | float) else 0.0,
        error=str(result.get("error", "")),
        cookies=tuple(str(item) for item in cookies) if isinstance(cookies, list) else (),
    )


# ------------------------------ 프로브 ------------------------------
@dataclass
class Probe:
    work: Path
    project: str
    password: str
    env: dict[str, str]
    only: set[int]
    bundle: Path = Path()
    images: dict[str, str] = field(default_factory=dict)
    model_volume: str = ""
    copy_volume: str = ""
    bases: dict[str, str] = field(default_factory=dict)
    secret_needles: list[tuple[str, str]] = field(default_factory=list)
    token: str = ""
    account: str = ""
    account_password: str = ""
    cookie_value: str = ""
    cookie_at: float = 0.0
    source: str = ""
    knowledge_base: str = ""
    cursor: str | None = None
    tally: dict[tuple[str, str], tuple[int, dict[str, int]]] = field(default_factory=dict)
    verdicts: list[str] = field(default_factory=list)
    pool: ThreadPoolExecutor = field(default_factory=lambda: ThreadPoolExecutor(max_workers=2))

    # ---------- 명령 ----------
    @property
    def client_name(self) -> str:
        return f"{self.project}-client"

    def compose_argv(self, *args: str) -> list[str]:
        files = ["-f", "compose.yaml", "-f", str(OVERLAY)]
        return ["docker", "compose", "-p", self.project, *files, *args]

    def compose_env(self) -> dict[str, str]:
        copied = bool(self.copy_volume)
        return {
            **self.env,
            "RAG_DIAG_LOGS_MODEL_VOLUME": self.copy_volume or self.model_volume,
            "RAG_DIAG_LOGS_MODEL_MODE": "rw" if copied else "ro",
        }

    def compose(
        self,
        *args: str,
        stdin: bytes | None = None,
        note: str | None = None,
        quiet: bool = False,
        timeout: float = 600,
    ) -> Ran:
        return show(
            self.compose_argv(*args),
            cwd=self.bundle,
            env=self.compose_env(),
            stdin=stdin,
            note=note,
            quiet=quiet,
            timeout=timeout,
        )

    def silent(self, *args: str, stdin: bytes | None = None, timeout: float = 600) -> Ran:
        return call(
            self.compose_argv(*args),
            cwd=self.bundle,
            env=self.compose_env(),
            stdin=stdin,
            timeout=timeout,
        )

    def psql_argv(self, application: str) -> list[str]:
        base = ["exec", "-T", "-e", f"PGAPPNAME={application}", "postgres", "psql", "-X", "-q"]
        return self.compose_argv(*base, "-At", "-v", "ON_ERROR_STOP=1", "-U", "rag", "-d", "rag")

    def psql(self, sql: str) -> Ran:
        """postgres 컨테이너 안의 psql 로 친다(유닉스 소켓, 역할 rag). 찍는다."""
        argv = self.psql_argv("probe")
        return show(argv, cwd=self.bundle, env=self.compose_env(), stdin=sql.encode())

    def value(self, sql: str) -> str:
        argv = self.psql_argv("probe")
        ran = call(argv, cwd=self.bundle, env=self.compose_env(), stdin=sql.encode())
        return ran.out.strip("\n") if ran.code == 0 else "오류: " + ran.err.strip()

    def mark(self) -> str:
        """Docker 데몬의 지금 시각. 로그의 시각과 같은 시계다."""
        ran = must(call(["docker", "info", "--format", "{{.SystemTime}}"]), "데몬의 시각 읽기")
        return ran.out.strip()

    def states(self) -> dict[str, str]:
        template = "{{.Service}}|{{.State}}|{{.Health}}"
        found: dict[str, str] = {}
        for line in self.silent("ps", "-a", "--format", template).out.splitlines():
            service, _, state = line.partition("|")
            found[service] = state.rstrip("|").replace("|", "/")
        return found

    def say_states(self) -> None:
        states = self.states()
        shown = " ".join(f"{name}={states.get(name, '(없음)')}" for name in (*SERVICES, "migrate"))
        say(f"떠 있는 서비스: {shown}")

    def wait_state(self, service: str, wanted: str, limit: float) -> bool:
        started = time.monotonic()
        while time.monotonic() - started < limit:
            if self.states().get(service, "") == wanted:
                say(f"  {service} 가 {wanted} 가 됐다({time.monotonic() - started:.0f}초)")
                return True
            time.sleep(2)
        say(f"  {service} 가 {limit:.0f}초 안에 {wanted} 가 되지 않았다: {self.states()}")
        return False

    # ---------- 로그 ----------
    def logs(self, service: str, since: str | None, until: str | None) -> list[str]:
        args = ["logs", "--no-color", "--no-log-prefix", "--timestamps"]
        if since is not None:
            args += ["--since", since]
        if until is not None:
            args += ["--until", until]
        ran = self.silent(*args, service)
        return [strip_stamp(line) for line in ran.out.splitlines()]

    def needles(self) -> list[tuple[str, str]]:
        found = list(self.bases.items())
        found.append(("한글", KOREAN))
        found.append(("한글(이스케이프)", KOREAN.encode("unicode_escape").decode()))
        return [*found, *self.secret_needles]

    def labels_in(self, line: str) -> list[str]:
        lowered = line.lower()
        return [label for label, needle in self.needles() if needle.lower() in lowered]

    def count(self, lines: list[str]) -> dict[str, int]:
        counts = {label: 0 for label, _ in self.needles()}
        for line in lines:
            for label in self.labels_in(line):
                counts[label] += 1
        return counts

    def report(self, name: str, *, dump: tuple[str, ...] = ("postgres", "embedding")) -> None:
        """장면을 닫는다. 앞 장면이 끝난 시각부터 지금까지의 로그를 서비스마다 읽어 센다."""
        time.sleep(SETTLE_SECONDS)
        until = self.mark()
        sub(
            f"이 장면 동안의 로그({self.cursor or '처음'} 부터 {until} 까지)."
            " 값은 그 글자가 든 줄 수"
        )
        windows = {service: self.logs(service, self.cursor, until) for service in SERVICES}
        for service, lines in windows.items():
            counts = self.count(lines)
            self.tally[(name, service)] = (len(lines), counts)
            cells = " ".join(f"{label}={count}" for label, count in counts.items())
            say(f"  {service}: 줄={len(lines)} | {cells}")
        for service, lines in windows.items():
            hits = [(self.labels_in(line), line) for line in lines]
            hits = [(labels, line) for labels, line in hits if labels]
            if not hits:
                continue
            say(f"  {service} 에서 표지나 비밀 값이 나온 줄 {len(hits)}개")
            for labels, line in hits[:HIT_LINES]:
                say(f"    [{','.join(labels)}] {line[:MAX_WIDTH]}")
            if len(hits) > HIT_LINES:
                say(f"    ... (외 {len(hits) - HIT_LINES}줄)")
        if "postgres" in dump:
            self.dump_postgres(windows["postgres"])
        if "embedding" in dump:
            self.dump_embedding(windows["embedding"])
        if "proxy" in dump:
            self.dump_lines("proxy 가 이 장면 동안 남긴 줄", windows["proxy"], 90)
        for service in ("server", "worker"):
            loud = [brief(line) for line in windows[service] if is_loud(line)]
            if loud:
                self.dump_lines(f"(대조) {service} 가 실패를 알린 줄(간추림)", loud, 8)
        self.cursor = until

    def dump_lines(self, title: str, lines: list[str], limit: int) -> None:
        say(f"  {title} {len(lines)}개")
        for line in lines[:limit]:
            say(f"    | {line[:MAX_WIDTH]}")
        if len(lines) > limit:
            say(f"    ... (외 {len(lines) - limit}줄)")

    def dump_postgres(self, lines: list[str]) -> None:
        kept = [entry for _, entry in pg_entries(lines) if "checkpoint" not in entry]
        self.dump_lines(
            "postgres 가 이 장면 동안 남긴 항목(checkpoint 줄을 뺀 것)", kept, MAX_LINES
        )

    def dump_embedding(self, lines: list[str]) -> None:
        levels = Counter(
            matched.group(1) if (matched := TEI_LEVEL.match(line)) else "(수준 없는 줄)"
            for line in lines
        )
        say(f"  embedding 이 이 장면 동안 남긴 줄의 수준: {dict(sorted(levels.items()))}")
        loud = [
            line for line in lines if TEI_LEVEL.match(line) is None or " INFO " not in line[:40]
        ]
        self.dump_lines("embedding 의 INFO 아닌 줄", loud, 30)
        quiet = [line for line in lines if line not in loud]
        self.dump_lines("embedding 의 INFO 줄(앞의 여섯까지)", quiet, 6)

    # ---------- 요청 ----------
    def client(self, spec: dict[str, object], *, timeout: float = 300) -> dict[str, object]:
        argv = ["docker", "exec", "-i", self.client_name, "python", "/probe/in_network.py"]
        ran = call(argv, stdin=json.dumps(spec).encode(), timeout=timeout)
        lines = ran.out.strip().splitlines()
        result = parse_json(lines[-1]) if lines else {}
        if not result:
            tail = ran.err.strip()[-300:]
            result = {"error": f"도우미가 결과를 내지 못했다(종료 코드 {ran.code}): {tail}"}
        return result

    def cookie(self, *, fresh: bool = False) -> str:
        """관리 포트 자리로 로그인한 쿠키 머리 값. 짧은 로그인 증표의 수명(5분)보다 자주 새로
        받는다. `fresh` 면 지금 새로 받는다."""
        recent = time.monotonic() - self.cookie_at < COOKIE_SECONDS
        if self.cookie_value and recent and not fresh:
            return self.cookie_value
        body = {"name": self.account, "password": self.account_password}
        spec = self.http_spec("POST", "/api/v1/auth/login", port=PORT_ADMIN, auth="none", body=body)
        reply = reply_of(self.client(spec))
        say(
            f"> [관리 포트 자리] POST /api/v1/auth/login (첫 계정으로 로그인) → 상태 {reply.status}"
        )
        if reply.status != 204:
            raise SystemExit(f"로그인이 실패해 프로브를 멈춘다: {reply.status} {reply.error}")
        for pair in reply.cookies:
            secret = pair.partition("=")[2]
            if secret not in OUTPUT.secrets:
                OUTPUT.secrets.append(secret)
                self.secret_needles.append(("쿠키 값", secret))
        self.cookie_value = "; ".join(reply.cookies)
        self.cookie_at = time.monotonic()
        return self.cookie_value

    def http_spec(
        self,
        method: str,
        path: str,
        *,
        port: int = PORT_443,
        auth: str = "token",
        body: dict[str, object] | None = None,
        text: str | None = None,
        multipart: dict[str, object] | None = None,
        timeout: float = 60.0,
    ) -> dict[str, object]:
        headers = {"Host": HOST_NAME}
        if auth == "token":
            headers["Authorization"] = f"Bearer {self.token}"
        if auth == "cookie":
            headers["Cookie"] = self.cookie()
        spec: dict[str, object] = {"op": "http", "host": "proxy", "port": port, "tls": True}
        spec |= {"method": method, "path": path, "headers": headers, "timeout": timeout}
        if body is not None or text is not None:
            headers["Content-Type"] = "application/json"
            spec["body"] = json.dumps(body, ensure_ascii=False) if text is None else text
        if multipart is not None:
            spec["multipart"] = multipart
        return spec

    def send(
        self,
        method: str,
        path: str,
        *,
        port: int = PORT_443,
        auth: str = "token",
        body: dict[str, object] | None = None,
        text: str | None = None,
        multipart: dict[str, object] | None = None,
        timeout: float = 60.0,
        note: str = "",
        show_body: bool = True,
    ) -> Reply:
        """프록시로 요청 하나를 보내고 찍는다. `auth` 는 `token`, `cookie`, `none` 가운데 하나다."""
        spec = self.http_spec(
            method, path, port=port, auth=auth, body=body, text=text, multipart=multipart
        )
        spec["timeout"] = timeout
        say(f"> [{PLACE[port]}] {method} {path[:200]} ({auth}){' ' + note if note else ''}")
        reply = reply_of(self.client(spec, timeout=timeout + 120))
        self.say_reply(reply, show_body=show_body)
        return reply

    def say_reply(self, reply: Reply, *, show_body: bool = True) -> None:
        if reply.status == 0:
            say(f"  응답 없음({reply.seconds:.1f}초): {reply.error}")
            return
        # nginx 의 오류 페이지는 줄을 CRLF 로 나눈다. CR 을 남기면 출력 파일의 줄 안에
        # 홀로 선 CR 이 든다.
        shown = (
            reply.body[:260].replace("\r", "").replace("\n", " ") if show_body else "(찍지 않는다)"
        )
        say(f"  상태 {reply.status} ({reply.seconds:.1f}초) 본문 {len(reply.body)}자: {shown}")

    def burst(self, title: str, specs: list[dict[str, object]]) -> list[Reply]:
        say(f"> {title} (요청 {len(specs)}개를 한꺼번에)")
        result = self.client({"op": "burst", "requests": specs})
        replies = [reply_of(item) for item in rows(result.get("results"))]
        statuses = Counter(reply.status for reply in replies)
        say(f"  받은 상태(상태: 개수) {dict(sorted(statuses.items()))} {result.get('error', '')}")
        return replies

    def mcp_spec(self, query: str, timeout: float) -> dict[str, object]:
        return {
            "op": "mcp_search",
            "host": "proxy",
            "port": PORT_443,
            "token": self.token,
            "host_header": HOST_NAME,
            "query": query,
            "timeout": timeout,
        }

    def say_mcp(self, result: dict[str, object]) -> None:
        if "error" in result:
            say(f"  MCP 호출이 예외로 끝났다({result.get('seconds')}초): {result['error']}")
            return
        say(
            f"  is_error={result.get('is_error')} 결과 {result.get('count')}개"
            f" ({result.get('seconds')}초) 도구가 낸 글 앞: {str(result.get('content'))[:160]}"
        )
        for row in rows(result.get("top")):
            text = str(row.get("text")).replace("\n", " ⏎ ")
            say(f"    결과| 원천 {row.get('source')} 키 {row.get('key')} 글 {text}")

    def mcp(self, query: str, *, note: str, timeout: float = 90.0) -> dict[str, object]:
        """공식 MCP SDK 클라이언트로 443 자리의 `search` 도구를 부른다."""
        say(f"> [443 자리] MCP search ({note}. 질문 {len(query)}자, 앞 60자: {query[:60]})")
        result = self.client(self.mcp_spec(query, timeout), timeout=timeout + 120)
        self.say_mcp(result)
        return result

    def mcp_later(self, query: str, *, note: str, timeout: float) -> "Future[dict[str, object]]":
        say(f"> [443 자리] MCP search 를 뒤에서 보낸다({note}. 질문 앞 60자: {query[:60]})")
        return self.pool.submit(self.client, self.mcp_spec(query, timeout), timeout=timeout + 120)

    def admin_search(self, query: str, *, note: str, timeout: float = 90.0) -> Reply:
        body: dict[str, object] = {"query": query, "knowledge_base": self.knowledge_base}
        say(f"  (본문의 query 는 {len(query)}자, 앞 60자: {query[:60]})")
        return self.send(
            "POST",
            "/api/v1/admin/search",
            port=PORT_ADMIN,
            auth="cookie",
            body=body,
            timeout=timeout,
            note=note,
        )

    def embedding(
        self,
        path: str,
        text: str,
        *,
        note: str,
        timeout: float = 60.0,
        show_body: bool = True,
    ) -> Reply:
        """임베딩 서버에 바로 보낸다(프록시와 서버를 거치지 않는다)."""
        spec: dict[str, object] = {"op": "http", "host": "embedding", "port": 80, "tls": False}
        spec |= {"method": "POST", "path": path, "body": text, "timeout": timeout}
        spec["headers"] = {"Content-Type": "application/json"}
        say(
            f"> [embedding:80 에 바로] POST {path} ({note}. 본문 {len(text)}자,"
            f" 앞 80자: {text[:80]})"
        )
        reply = reply_of(self.client(spec, timeout=timeout + 120))
        self.say_reply(reply, show_body=show_body)
        return reply

    def embedding_idle(self) -> None:
        """임베딩 서버가 밀린 일을 끝낼 때까지 기다린다. 표지가 없는 짧은 글 하나를 바로 보내 그
        응답이 올 때까지 걸린 시간을 찍는다."""
        body = json.dumps({"input": ["idle"], "model": MODEL_ID})
        spec: dict[str, object] = {"op": "http", "host": "embedding", "port": 80, "tls": False}
        spec |= {"method": "POST", "path": "/v1/embeddings", "body": body, "timeout": 900.0}
        spec["headers"] = {"Content-Type": "application/json"}
        reply = reply_of(self.client(spec, timeout=1020))
        say(
            "임베딩 서버가 밀린 일을 끝내기를 기다렸다: 표지 없는 짧은 요청이"
            f" 상태 {reply.status} 로 {reply.seconds:.1f}초 만에 돌아왔다 {reply.error}"
        )

    def pg_lines(self, kind: str) -> int:
        """앞 보고가 끝난 때부터 지금까지 postgres 로그에서 머리가 `kind` 인 줄의 수."""
        return sum(1 for line in self.logs("postgres", self.cursor, None) if pg_kind(line) == kind)

    # ---------- 표지와 문서 ----------
    def marker(self, kind: str, word: str) -> str:
        tail = word.lower() if kind.islower() else word.upper()
        return self.bases[kind] + tail

    def question(self, word: str) -> str:
        return f"{self.marker('QMARK', word)} {KOREAN}는 며칠인가요"

    def sentences(self, word: str, count: int) -> list[str]:
        mark = self.marker("DMARK", word)
        return [f"{mark} {KOREAN}는 입사 1년 뒤 15일이다. {n}번째 문단이다." for n in range(count)]

    def ingest_spec(
        self, word: str, count: int, *, key: str = "", salt: str = ""
    ) -> dict[str, object]:
        """문서 하나를 넣는 요청 명세. 키를 주지 않으면 장면의 낱말로 새 키를 짓는다."""
        data = docx_bytes([*self.sentences(word, count), *([salt] if salt else [])])
        metadata = {"부서": self.marker("MMARK", word)}
        part: dict[str, object] = {
            "fields": {
                "key": key or f"{self.marker('KMARK', word)}/leave.docx",
                "source": self.source,
                "metadata": json.dumps(metadata, ensure_ascii=False),
            },
            "filename": f"{self.marker('FMARK', word)}.docx",
            "content_b64": base64.b64encode(data).decode(),
            "content_type": "application/octet-stream",
        }
        return self.http_spec("POST", "/api/v1/ingest/documents", multipart=part)

    def ingest(self, word: str, count: int, *, key: str = "", salt: str = "") -> str:
        """문서를 넣고 문서 식별자를 돌려준다. 넣지 못하면 빈 글이다."""
        spec = self.ingest_spec(word, count, key=key, salt=salt)
        part = table(spec.get("multipart"))
        fields = table(part.get("fields"))
        say(
            f"> [443 자리] POST /api/v1/ingest/documents (token) 문단 {count}개의 DOCX,"
            f" 파일 이름 {part.get('filename')}, 키 {fields.get('key')},"
            f" 원천 {fields.get('source')},"
            f" 메타데이터 {fields.get('metadata')}, 본문 첫 문단: {self.sentences(word, 1)[0]}"
        )
        reply = reply_of(self.client(spec))
        self.say_reply(reply)
        return str(reply.data().get("document_id", ""))

    def document_status(self, document_id: str) -> str:
        spec = self.http_spec("GET", f"/api/v1/admin/documents/{document_id}")
        reply = reply_of(self.client(spec))
        if reply.status != 200:
            return f"{LOOKUP_FAILED}{reply.status} {reply.error[:60]})"
        return str(reply.data().get("overall_status", ""))

    def status_after(self, document_id: str, limit: float = 30.0) -> str:
        """서비스를 건드린 직후의 문서 상태를 묻는다. 조회가 실패하면 `limit` 초까지 다시 묻는다.

        서버가 데이터베이스에 다시 붙기 전에는 조회가 500 으로 끝난다. 그 글은 끝 상태가 아니라서
        그대로 판정에 쓰면 색인 중으로 세어진다. 끝까지 실패하면 마지막 실패의 글을 돌려준다.
        """
        started = time.monotonic()
        status = self.document_status(document_id)
        while status.startswith(LOOKUP_FAILED) and time.monotonic() - started < limit:
            time.sleep(1)
            status = self.document_status(document_id)
        return status

    def wait_document(self, document_id: str, wanted: tuple[str, ...], limit: float) -> str:
        """문서의 화면 상태가 `wanted` 가운데 하나가 될 때까지 묻는다. 바뀔 때마다 찍는다."""
        started = time.monotonic()
        seen: list[str] = []
        status = ""
        while time.monotonic() - started < limit:
            status = self.document_status(document_id)
            if not seen or seen[-1] != status:
                seen.append(status)
            if status in wanted:
                break
            time.sleep(1 if time.monotonic() - started < 30 else 5)
        took = time.monotonic() - started
        say(f"  문서 {document_id} 의 상태: {' → '.join(seen)} ({took:.0f}초)")
        return status

    def catch_ingesting(self, word: str, count: int) -> tuple[str, bool]:
        """문서를 넣고 색인 중(`ingesting`)인 때를 잡는다. 잡기 전에 끝났으면 거짓이다."""
        document_id = self.ingest(word, count)
        status = self.wait_document(document_id, ("ingesting", *TERMINAL), 120)
        return document_id, status == "ingesting"

    def verdict(self, scene: str, text: str, *, measured: bool) -> None:
        line = f"{scene}: {'측정' if measured else '측정 아님'}. {text}"
        say(line)
        self.verdicts.append(line)

    # ---------- 잠금 ----------
    def hold(self, sql: str) -> "subprocess.Popen[bytes]":
        """psql 세션 하나가 트랜잭션을 연 채 잠금을 쥐게 한다. 쥔 것을 확인하고 돌려준다."""
        argv = self.psql_argv("probe-holder")
        say("$ " + render(argv) + "   (뒤에서 돈다. 트랜잭션을 연 채 둔다)")
        say(f"  stdin| BEGIN; {sql}")
        process = subprocess.Popen(
            argv,
            cwd=self.bundle,
            env=self.compose_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if process.stdin is not None:
            process.stdin.write(f"BEGIN;\n{sql}\n".encode())
            process.stdin.flush()
        started = time.monotonic()
        while self.value(HOLDING_SQL) != "1" and time.monotonic() - started < 30:
            time.sleep(0.5)
        say(f"  잠금을 쥔 세션 수(idle in transaction): {self.value(HOLDING_SQL)}")
        return process

    def release(self, process: "subprocess.Popen[bytes]") -> None:
        out, err = process.communicate(b"ROLLBACK;\n\\q\n", timeout=60)
        say(f"  잠금을 쥔 세션을 ROLLBACK 으로 닫았다(종료 코드 {process.returncode})")
        say_block("out", decode(out))
        say_block("err", decode(err))

    def wait_blocked(self, needle: str, limit: float, *, other_after: float = 0) -> tuple[int, str]:
        """잠금을 기다리는 세션 가운데 문장에 `needle` 이 든 것이 나올 때까지 본다. 그 세션의 pid 와
        문장의 앞(220자까지)을 돌려준다. `other_after` 를 주면 다른 문장이 그 초만큼 줄곧 기다릴 때
        그 세션을 돌려준다. 끝내 없으면 `(0, "")` 이다."""
        started = time.monotonic()
        first_seen: dict[str, float] = {}
        while time.monotonic() - started < limit:
            now = time.monotonic()
            for line in self.value(BLOCKED_SQL).splitlines():
                pid, _, rest = line.partition("|")
                event, _, query = rest.partition("|")
                if not pid.isdigit():
                    continue
                if line not in first_seen:
                    first_seen[line] = now
                    say(f"  잠금을 기다리는 세션: pid={pid} wait_event={event} 문장={query}")
                if needle.upper() in query.upper():
                    return int(pid), query
                if other_after and now - first_seen[line] >= other_after:
                    say(
                        f"  `{needle}` 이 아닌 문장이 {other_after:.0f}초째 기다린다. 이것을 고른다"
                    )
                    return int(pid), query
            time.sleep(1)
        say(f"  {limit:.0f}초 안에 `{needle}` 이 든 문장이 잠금을 기다리지 않았다")
        return 0, ""

    # ---------- 0 ----------
    def stage_environment(self) -> None:
        head("0. 환경")
        say(f"잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
        say(f"호스트: {platform.platform()}")
        template = "client {{.Client.Version}} / engine {{.Server.Version}}"
        show(["docker", "version", "--format", template + " {{.Server.Os}}/{{.Server.Arch}}"])
        show(["docker", "compose", "version"])
        template = "{{.OperatingSystem}} / kernel {{.KernelVersion}} / storage {{.Driver}}"
        show(["docker", "info", "--format", template + " / mem {{.MemTotal}}"])
        show(["git", "-c", "core.longpaths=true", "-C", str(ROOT), "rev-parse", "HEAD"])
        say(f"이 실행의 Docker 프로젝트 이름: {self.project}")
        sub("표지(갈래 = 밑말: 뜻). 장면마다 밑말 뒤에 장면의 낱말을 붙여 쓴다")
        for kind, meaning in KINDS.items():
            say(f"  {kind} = {self.bases[kind]}: {meaning}")
        say(
            f"  한글 = {KOREAN}: 질문과 문서 본문에 든 낱말."
            f" 이스케이프 꼴({KOREAN.encode('unicode_escape').decode()})도 센다"
        )

    def stage_bundle(self) -> None:
        head("0-1. 배포 파일 묶음을 풀고 .env 와 인증서를 만든다")
        bundle = [sys.executable, "tools/release.py", "bundle", "--number", VERSION]
        built = must(
            show([*bundle, "--namespace", NAMESPACE, "--out", str(self.work)], cwd=ROOT),
            "묶음 짓기",
        )
        archive = Path(built.out.strip().splitlines()[-1])
        target = self.work / "unpacked"
        target.mkdir()
        with tarfile.open(archive) as opened:
            opened.extractall(target, filter="data")
        folders = [entry for entry in target.iterdir() if entry.is_dir()]
        if len(folders) != 1:
            raise SystemExit(f"묶음에 폴더가 하나가 아니다: {[entry.name for entry in folders]}")
        self.bundle = folders[0]
        name_path(self.bundle, "<묶음>")
        for name in ("compose.yaml", "proxy/nginx.conf", "proxy/site.conf"):
            in_bundle = (self.bundle / name).read_bytes()
            in_repo = (ROOT / "deploy" / "standalone" / name).read_bytes().replace(b"\r\n", b"\n")
            say(
                f"묶음의 {name} 이 저장소의 deploy/standalone/{name} 과 같은가:"
                f" {in_bundle == in_repo}"
            )
        values = {
            "RAG_ENGINE_NAMESPACE": NAMESPACE,
            "RAG_ENGINE_VERSION": VERSION,
            "RAG_ALLOWED_HOSTS": HOST_NAMES,
            "POSTGRES_PASSWORD": self.password,
        }
        example = (self.bundle / ".env.example").read_text(encoding="utf-8")
        (self.bundle / ".env").write_text(fill_env(example, values), encoding="utf-8", newline="\n")
        say(f".env 에 채운 칸: {', '.join(values)} (비밀번호는 실행마다 새로 지은 버릴 값이다)")
        say(
            "그 밖의 칸은 .env.example 그대로다. RAG_SEARCH_TIMEOUT_SECONDS 는 주지"
            f" 않았다(기본값 {SEARCH_TIMEOUT}초)"
        )
        self.read_images()
        (self.bundle / "tls").mkdir(exist_ok=True)
        sub(
            "버릴 자체 서명 인증서(서버 이미지의 openssl 로 만든다."
            " 이름은 rag.example.test, proxy, localhost)"
        )
        make = ["docker", "run", "--rm", "--network", "none", "--user", "0"]
        make += ["-v", f"{self.bundle / 'tls'}:/tls", "--entrypoint", "sh", self.images["server"]]
        must(show([*make, "-c", CERTIFICATE_SH]), "인증서 만들기")

    def read_images(self) -> None:
        sub(
            "이미지(docker image inspect 의 Id 와 라벨 org.opencontainers.image.revision)."
            " 받지 않는다"
        )
        text = (self.bundle / "compose.yaml").read_text(encoding="utf-8")
        for service, pattern in (
            ("proxy", "nginx@"),
            ("postgres", "pgvector/"),
            ("embedding", "ghcr"),
        ):
            found = re.search(rf"^\s+image: ({re.escape(pattern)}\S+)$", text, re.MULTILINE)
            if found is None:
                raise SystemExit(f"compose.yaml 에서 {service} 의 이미지를 찾지 못했다")
            self.images[service] = found.group(1)
        for target in OURS:
            self.images[target] = f"{NAMESPACE}/rag-engine-{target}:{VERSION}"
        revisions: set[str] = set()
        for service in SERVICES:
            image = self.images[service]
            template = "{{.Id}}|{{json .Config}}"
            ran = call(["docker", "image", "inspect", "--format", template, image])
            if ran.code != 0:
                raise SystemExit(
                    f"이미지 {image} 가 로컬에 없다. 받지 않고 멈춘다: {ran.err.strip()}"
                )
            identity, _, config = ran.out.strip().partition("|")
            labels = table(parse_json(config).get("Labels"))
            revision = str(labels.get("org.opencontainers.image.revision", "(라벨 없음)"))
            say(f"  {service}: {image} id={identity} revision={revision}")
            if service in OURS:
                revisions.add(revision)
        for revision in sorted(revisions):
            git = ["git", "-c", "core.longpaths=true", "-C", str(ROOT), "diff", "--stat"]
            show([*git, revision, "HEAD", "--", "src", "web", "deploy"])

    def stage_model(self) -> None:
        head("0-2. 모델이 든 Docker 볼륨을 고른다")
        for volume in MODEL_VOLUMES:
            look = ["docker", "run", "--rm", "--network", "none", "-v", f"{volume}:/from:ro"]
            look += ["--entrypoint", "ls", self.images["postgres"], "-1", "/from"]
            if call(["docker", "volume", "inspect", volume]).code != 0:
                say(f"볼륨 {volume}: 없다")
                continue
            ran = show(look)
            if MODEL_FOLDER in ran.out.split():
                self.model_volume = volume
                say(
                    f"고른 볼륨: {volume} ({MODEL_FOLDER} 가 들었다)."
                    " embedding 의 /data 에 읽기 전용으로 붙인다"
                )
                return
        raise SystemExit(f"{MODEL_FOLDER} 가 든 볼륨이 없어 프로브를 멈춘다(모델을 받지 않는다)")

    def up(self) -> bool:
        ran = self.compose(
            "up", "-d", "--pull", "never", "--wait", "--wait-timeout", str(UP_SECONDS),
            quiet=True, timeout=UP_SECONDS + 300,
        )  # fmt: skip
        self.say_states()
        return ran.code == 0

    def copy_model(self) -> None:
        """읽기 전용으로 뜨지 않았을 때만 돈다. 모델 폴더를 새 볼륨으로 복사해 그것을 쓰기로
        붙인다."""
        self.copy_volume = f"{self.project}_model-copy"
        must(show(["docker", "volume", "create", self.copy_volume]), "사본 볼륨 만들기")
        copy = ["docker", "run", "--rm", "--network", "none", "--user", "0"]
        copy += ["-v", f"{self.model_volume}:/from:ro", "-v", f"{self.copy_volume}:/to"]
        copy += ["--entrypoint", "sh", self.images["postgres"], "-c"]
        script = f"cp -a /from/{MODEL_FOLDER} /to/ && chown -R 10001:10001 /to && ls -ln /to"
        must(show([*copy, script], timeout=1800), "모델 폴더 복사")

    def stage_up(self) -> None:
        head("0-3. 스택을 띄운다")
        sub("덮어쓰기를 얹은 뒤의 세 서비스(docker compose config 에서 읽는다)")
        config = parse_json(self.silent("config", "--format", "json").out)
        services = table(config.get("services"))
        for name in OUTSIDE:
            service = table(services.get(name))
            mounts = [
                f"{row.get('type')}:{row.get('source')}→{row.get('target')}"
                f"{'(읽기 전용)' if row.get('read_only') else ''}"
                for row in rows(service.get("volumes"))
            ]
            say(f"  {name}: image={service.get('image')}")
            say(f"    command={service.get('command')} ports={service.get('ports')}")
            say(f"    volumes={mounts} logging={service.get('logging')}")
        if not self.up():
            if self.states().get("embedding", "") == "running/healthy":
                raise SystemExit("스택이 뜨지 않아 프로브를 멈춘다(임베딩 서버는 건강하다)")
            self.compose("logs", "--no-color", "--tail", "30", "embedding")
            say("읽기 전용으로 붙인 모델 볼륨으로는 스택이 뜨지 않았다. 사본 볼륨으로 다시 띄운다")
            self.compose("down", "-v", "--remove-orphans", quiet=True)
            self.copy_model()
            if not self.up():
                self.compose("logs", "--no-color", "--tail", "30")
                raise SystemExit("사본 볼륨으로도 스택이 뜨지 않아 프로브를 멈춘다")
        template = "{{.Name}} log={{.HostConfig.LogConfig.Type}} {{.HostConfig.LogConfig.Config}}"
        for name in OUTSIDE:
            container = self.silent("ps", "-q", name).out.strip()
            show(["docker", "inspect", "--format", template, container])
        sub("PostgreSQL 의 로그 설정(postgres 컨테이너 안의 psql 로 pg_settings 를 읽는다)")
        self.psql(
            SETTINGS_SQL + ";\nSELECT 'server_version=' || current_setting('server_version');"
        )
        sub("요청을 보낼 버릴 컨테이너(프로젝트 네트워크에 붙인 서버 이미지)")
        folder = self.work / "client"
        folder.mkdir()
        shutil.copyfile(HELPER, folder / "in_network.py")
        shutil.copyfile(self.bundle / "tls" / "fullchain.pem", folder / "ca.pem")
        run = ["docker", "run", "-d", "--name", self.client_name]
        run += ["--network", f"{self.project}_default", "-v", f"{folder}:/probe:ro"]
        run += ["--entrypoint", "python", self.images["server"], "-c"]
        must(show([*run, "import time; time.sleep(86400)"], quiet=True), "요청용 컨테이너 띄우기")
        address = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
        show(
            ["docker", "inspect", "--format", f"요청용 컨테이너의 주소 {address}", self.client_name]
        )

    def stage_prepare(self) -> None:
        head("0-4. 토큰, 첫 계정, 밀어 넣는 원천")
        argv = self.compose_argv("exec", "-T", "server", "rag-engine", "bootstrap-token")
        say("$ " + render(argv))
        ran = must(call(argv, cwd=self.bundle, env=self.compose_env()), "토큰 만들기")
        plain = [line for line in ran.out.splitlines() if line.strip() and not line.startswith("{")]
        self.token = plain[-1].strip()
        OUTPUT.secrets.append(self.token)
        self.secret_needles.append(("토큰", self.token))
        say_ran(ran)
        self.account = self.marker("amark", "prep")
        self.account_password = "Aa1!" + secrets.token_hex(12)
        OUTPUT.secrets.append(self.account_password)
        self.secret_needles.append(("계정 비밀번호", self.account_password))
        create = ("exec", "-T", "server", "rag-engine", "create-system-admin", self.account)
        stdin = (self.account_password + "\n").encode()
        must(self.compose(*create, stdin=stdin, note="비밀번호 한 줄"), "첫 계정 만들기")
        self.cookie()
        self.source = self.marker("smark", "prep")
        body: dict[str, object] = {"name": self.source, "kind": "push"}
        self.send("POST", "/api/v1/admin/sources", body=body, note="밀어 넣는 원천을 만든다")
        found = self.send("GET", "/api/v1/admin/knowledge-bases", show_body=False)
        names = [str(row.get("name")) for row in rows(found.data().get("knowledge_bases"))]
        self.knowledge_base = names[0] if names else ""
        say(f"지식베이스: {names}")
        self.report("준비", dump=())

    # ---------- 장면 ----------
    def open_scene(self, title: str) -> None:
        head(title)
        self.say_states()
        say(f"시작 시각(Docker 데몬의 시계): {self.cursor}")

    def scene_normal(self) -> None:
        self.open_scene("장면 0. 정상")
        document_id = self.ingest("ZERO", SMALL_PARAGRAPHS)
        status = self.wait_document(document_id, TERMINAL, 600)
        found = self.mcp(self.question("ZERO"), note="질문 표지가 든 질문")
        top = rows(found.get("top"))
        hit = bool(top) and self.marker("DMARK", "ZERO") in str(top[0].get("text"))
        self.admin_search(self.question("ZEROB"), note="관리자 페이지의 검색 시험 경로")
        self.send("GET", f"/api/v1/admin/sources/{self.source}", note="경로에 원천 이름")
        key = quote(f"{self.marker('KMARK', 'ZERO')}/leave.docx", safe="")
        path = f"/api/v1/admin/documents?source={self.source}&key={key}"
        self.send("GET", path, note="질의 문자열에 원천 이름과 키", show_body=False)
        self.verdict(
            "장면 0",
            f"문서의 끝 상태는 {status} 이고, MCP 검색의 첫 결과에 문서 표지가 들었는가: {hit}",
            measured=status == "indexed" and hit,
        )
        self.report("0 정상", dump=("postgres", "embedding", "proxy"))

    def scene_long_question(self) -> None:
        self.open_scene("장면 1. 임베딩 서버가 거절하는 긴 질문")
        unit = self.question("ONE") + " "
        counted = self.embedding(
            "/tokenize",
            json.dumps({"inputs": [unit], "add_special_tokens": False}, ensure_ascii=False),
            note="질문 한 번의 토큰 수를 센다",
        )
        try:
            loaded: object = json.loads(counted.body)
        except ValueError:
            loaded = []
        per_unit = len(loaded[0]) if isinstance(loaded, list) and loaded else 0
        repeats = 1500
        say(
            f"질문 한 번은 {per_unit} 토큰이고 {repeats}번 되풀이하면"
            f" {per_unit * repeats} 토큰이다(한도 8192)"
        )
        sub("(가) 토큰 한도(8192)를 넘는 질문")
        long = unit * repeats
        body = json.dumps({"input": [long], "model": MODEL_ID}, ensure_ascii=False)
        direct = self.embedding(
            "/v1/embeddings",
            body,
            note="같은 질문을 임베딩 서버에 바로 보내 거절하는지 본다",
            timeout=900,
            show_body=False,
        )
        say(f"  임베딩 서버가 응답에 적은 usage: {direct.data().get('usage')}")
        first = self.mcp(long, note="토큰 한도를 넘는 질문", timeout=180)
        self.admin_search(long, note="같은 질문을 검색 시험 경로로", timeout=180)
        self.embedding_idle()
        failed = bool(first.get("is_error")) or "error" in first
        self.verdict(
            "장면 1(가)",
            f"임베딩 서버에 바로 보낸 같은 질문의 상태는 {direct.status} 다(200 이면 거절하지"
            f" 않은 것이다). MCP 검색이 실패로 끝났는가: {failed}",
            measured=direct.status not in (0, 200),
        )
        self.report("1(가) 토큰 한도를 넘는 질문")
        sub("(나) 임베딩 서버의 본문 한도(2000000바이트)를 넘는 질문")
        unit = self.question("ONEB") + " "
        huge = unit * (2_200_000 // len(unit.encode()) + 1)
        say(f"질문의 크기: {len(huge.encode())}바이트")
        second = self.mcp(huge, note="본문 한도를 넘는 질문", timeout=240)
        mark = self.marker("EMARK", "ONEB")
        filler = f"{mark} {KOREAN} "
        body = json.dumps(
            {"input": [filler * (2_200_000 // len(filler.encode()) + 1)], "model": MODEL_ID},
            ensure_ascii=False,
        )
        direct = self.embedding(
            "/v1/embeddings", body, note="본문 한도를 넘는 글을 임베딩 서버에 바로", timeout=240
        )
        self.embedding_idle()
        failed = bool(second.get("is_error")) or "error" in second
        self.verdict(
            "장면 1(나)",
            f"본문 한도를 넘는 질문의 MCP 검색이 실패로 끝났는가: {failed}. 임베딩 서버에 바로"
            f" 보낸 본문 한도를 넘는 요청의 상태는 {direct.status} 다",
            measured=failed and direct.status == 413,
        )
        self.report("1(나) 본문 한도를 넘는 질문")
        sub("(다) 임베딩 서버에 바로 보낸 요청(서버와 작업자는 이런 요청을 보내지 않는다)")
        mark = self.marker("EMARK", "ONE")
        model = self.marker("NMARK", "ONE")
        wrong = {"inputs": [f"{mark} {KOREAN}"], "normalize": f"{mark} {KOREAN}"}
        self.embedding("/embed", json.dumps(wrong, ensure_ascii=False), note="칸의 꼴이 틀린 본문")
        self.embedding("/v1/embeddings", f'{{"input": ["{mark} {KOREAN}', note="끊긴 JSON")
        named = {"input": [f"{mark} {KOREAN}"], "model": model}
        self.embedding("/v1/embeddings", json.dumps(named, ensure_ascii=False), note="모르는 model")
        many = {"input": [f"{mark} {KOREAN} {n}" for n in range(33)], "model": MODEL_ID}
        self.embedding("/v1/embeddings", json.dumps(many, ensure_ascii=False), note="글 33개")
        empty = {"input": [""], "model": MODEL_ID, "user": f"{mark} {KOREAN}"}
        self.embedding("/v1/embeddings", json.dumps(empty, ensure_ascii=False), note="빈 글")
        self.report("1(다) 임베딩 서버에 바로 보낸 요청")

    def scene_search_database(self) -> None:
        self.open_scene("장면 2. 검색 도중 데이터베이스 오류")
        say(
            f"검색 시간 제한은 기본값 {SEARCH_TIMEOUT}초다"
            "(.env 에 RAG_SEARCH_TIMEOUT_SECONDS 를 주지 않았다)"
        )
        sub("(가) pause postgres 를 건 채 검색을 보내고, 시간 제한이 지난 뒤 unpause 한다")
        self.compose("pause", "postgres")
        later = self.mcp_later(self.question("TWO"), note="postgres 가 멈춘 동안", timeout=120)
        time.sleep(SEARCH_TIMEOUT + 8)
        self.compose("unpause", "postgres")
        result = later.result(timeout=300)
        self.say_mcp(result)
        failed = bool(result.get("is_error")) or "error" in result
        self.verdict(
            "장면 2(가)",
            f"postgres 가 멈춘 동안 보낸 검색이 실패로 끝났는가: {failed}"
            " (어느 문장이 멈춰 있었는지는 이 조건으로 정하지 못한다)",
            measured=failed,
        )
        self.send("GET", "/health", auth="none", note="unpause 뒤")
        self.report("2(가) postgres 를 멈춘 채 검색")
        sub(
            "(나) 검색이 인증을 지난 뒤에 postgres 가 멈추게 한다. 임베딩 서버를 먼저 멈춰 검색이"
            " 임베딩을 기다리게 하고, postgres 를 멈춘 뒤 임베딩 서버를 푼다"
        )
        self.compose("pause", "embedding")
        later = self.mcp_later(self.question("TWOB"), note="임베딩 서버가 멈춘 동안", timeout=150)
        time.sleep(6)
        self.compose("pause", "postgres")
        self.compose("unpause", "embedding")
        time.sleep(SEARCH_TIMEOUT + 6)
        self.compose("unpause", "postgres")
        result = later.result(timeout=300)
        self.say_mcp(result)
        failed = bool(result.get("is_error")) or "error" in result
        self.verdict(
            "장면 2(나)",
            f"임베딩을 기다리던 검색이 멈춘 postgres 를 만나 실패로 끝났는가: {failed}."
            f" 그 뒤 postgres 로그의 ERROR 줄 {self.pg_lines('ERROR')}개,"
            f" STATEMENT 줄 {self.pg_lines('STATEMENT')}개",
            measured=failed,
        )
        self.send("GET", "/health", auth="none", note="unpause 뒤")
        self.embedding_idle()
        self.report("2(나) 임베딩 뒤에 postgres 가 멈춘 검색")
        sub(
            "(다) 표 chunks 를 잠근 채 검색을 보낸다."
            " 검색 문장이 잠금을 기다리다 시간 제한에 걸린다"
        )
        holder = self.hold(LOCK_CHUNKS_SQL)
        later = self.mcp_later(self.question("TWOC"), note="chunks 가 잠긴 동안", timeout=120)
        blocked, query = self.wait_blocked("WITH ", SEARCH_TIMEOUT - 2)
        result = later.result(timeout=300)
        self.say_mcp(result)
        self.release(holder)
        failed = bool(result.get("is_error")) or "error" in result
        self.verdict(
            "장면 2(다)",
            f"검색 문장이 잠금을 기다리는 것을 봤는가: {blocked != 0}(문장의 앞: {query[:50]}),"
            f" 그 검색이 실패로 끝났는가: {failed}",
            measured=blocked != 0 and failed,
        )
        self.send("GET", "/health", auth="none", note="잠금을 푼 뒤")
        self.report("2(다) chunks 를 잠근 채 검색")

    def caught(self, word: str, count: int) -> str:
        """색인 중인 때를 잡은 문서의 식별자. 못 잡으면 문단을 두 배로 늘려 한 번 더 넣는다."""
        document_id, ingesting = self.catch_ingesting(word, count)
        if not ingesting:
            say("색인 중인 때를 잡기 전에 끝났다. 문단을 두 배로 늘려 한 번 더 넣는다")
            document_id, ingesting = self.catch_ingesting(word + "X", count * 2)
        return document_id if ingesting else ""

    def scene_index_database(self) -> None:
        self.open_scene("장면 3. 색인 도중 데이터베이스 오류")
        sub("(가) 작업자가 색인하는 동안 pause postgres 를 20초 걸었다가 푼다")
        document_id = self.caught("THREE", BIG_PARAGRAPHS)
        if document_id:
            time.sleep(2)
            self.compose("pause", "postgres")
            time.sleep(20)
            self.compose("unpause", "postgres")
            after = self.status_after(document_id)
            final = self.wait_document(document_id, TERMINAL, 600)
            self.verdict(
                "장면 3(가)",
                f"색인 중에 멈췄다. 푼 직후의 문서 상태는 {after}, 끝 상태는 {final}."
                f" 그 동안 postgres 로그의 ERROR 줄 {self.pg_lines('ERROR')}개,"
                f" FATAL 줄 {self.pg_lines('FATAL')}개",
                measured=still_ingesting(after),
            )
        else:
            self.verdict("장면 3(가)", "색인 중인 때를 잡지 못했다", measured=False)
        self.report("3(가) 색인 도중 pause")
        sub("(나) 작업자가 색인하는 동안 kill -s SIGKILL postgres 뒤 다시 띄운다")
        document_id = self.caught("THREEB", BIG_PARAGRAPHS)
        if document_id:
            time.sleep(2)
            self.compose("kill", "-s", "SIGKILL", "postgres")
            self.say_states()
            self.compose("start", "postgres")
            self.wait_state("postgres", "running/healthy", 120)
            after = self.status_after(document_id)
            # 죽은 작업의 임대는 시작 뒤 10분에 풀린다. 그 뒤의 다시 시도까지 본다.
            final = self.wait_document(document_id, TERMINAL, 900)
            self.verdict(
                "장면 3(나)",
                f"색인 중에 죽였다. 다시 띄운 직후의 문서 상태는 {after}, 끝 상태는 {final}."
                f" 그 동안 postgres 로그의 ERROR 줄 {self.pg_lines('ERROR')}개,"
                f" FATAL 줄 {self.pg_lines('FATAL')}개",
                measured=still_ingesting(after),
            )
        else:
            self.verdict("장면 3(나)", "색인 중인 때를 잡지 못했다", measured=False)
        self.send("GET", "/health", auth="none", note="postgres 를 다시 띄운 뒤")
        self.report("3(나) 색인 도중 SIGKILL")
        for mark, word, function in (
            ("다", "THREEC", "pg_cancel_backend"),
            ("라", "THREED", "pg_terminate_backend"),
        ):
            sub(
                f"({mark}) 문서를 넣은 직후 groups 의 행을 잠가, 조각을 넣는 문장"
                f"(INSERT INTO chunks)이 외래 키 확인에서 기다리게 한 뒤 {function} 을 부른다"
            )
            self.interrupt_insert(f"장면 3({mark})", word, function)
            self.report(f"3({mark}) 조각을 넣는 문장에 {function}")

    def interrupt_insert(self, scene: str, word: str, function: str) -> None:
        document_id = self.ingest(word, MEDIUM_PARAGRAPHS)
        holder = self.hold(LOCK_GROUPS_SQL)
        pid, query = self.wait_blocked("INSERT INTO chunks", 300, other_after=90)
        if pid:
            self.psql(f"SELECT '{function}=' || {function}({pid});")
            time.sleep(2)
        self.release(holder)
        final = self.wait_document(document_id, TERMINAL, 420)
        self.verdict(
            scene,
            f"잠금을 기다린 문장의 앞: {query[:50] or '(없음)'}. {function} 을 부른 뒤 문서의"
            f" 끝 상태는 {final}",
            measured="INSERT INTO CHUNKS" in query.upper(),
        )

    def scene_duplicates(self) -> None:
        self.open_scene("장면 4. 겹치는 값")
        sub("(가) 같은 키의 문서를 다시 넣는다(같은 내용, 이어서 다른 내용)")
        key = f"{self.marker('KMARK', 'FOUR')}/leave.docx"
        first = self.ingest("FOUR", SMALL_PARAGRAPHS, key=key)
        self.ingest("FOUR", SMALL_PARAGRAPHS, key=key)
        self.ingest("FOUR", SMALL_PARAGRAPHS, key=key, salt="바뀐 문단이다.")
        sub("(나) 새 키 하나로 내용이 다른 문서 열둘을 한꺼번에 넣는다")
        key = f"{self.marker('KMARK', 'FOURB')}/leave.docx"
        specs = [
            self.ingest_spec("FOURB", 1, key=key, salt=f"{n}번째 사본이다.") for n in range(12)
        ]
        self.burst(f"POST /api/v1/ingest/documents 키 {key}", specs)
        sub("(다) 같은 이름의 원천을 다시 만든다. 이어서 새 이름 하나를 여덟이 한꺼번에 만든다")
        body: dict[str, object] = {"name": self.source, "kind": "push"}
        self.send("POST", "/api/v1/admin/sources", body=body, note="이미 있는 이름")
        name = self.marker("smark", "fourb")
        body = {"name": name, "kind": "push"}
        specs = [self.http_spec("POST", "/api/v1/admin/sources", body=body) for _ in range(8)]
        self.burst(f"POST /api/v1/admin/sources 이름 {name}", specs)
        sub("(라) 같은 이름의 계정을 다시 만든다. 이어서 새 이름 하나를 여섯이 한꺼번에 만든다")
        for name in (self.marker("amark", "four"), self.marker("amark", "four")):
            body = {"name": name}
            self.send(
                "POST", "/api/v1/accounts", port=PORT_ADMIN, auth="cookie", body=body,
                note=f"이름 {name}", show_body=False,
            )  # fmt: skip
        self.send(
            "POST", "/api/v1/accounts", port=PORT_ADMIN, auth="cookie",
            body={"name": self.account}, note="첫 계정의 이름", show_body=False,
        )  # fmt: skip
        name = self.marker("amark", "fourb")
        specs = [
            self.http_spec(
                "POST", "/api/v1/accounts", port=PORT_ADMIN, auth="cookie", body={"name": name}
            )
            for _ in range(6)
        ]
        self.burst(f"POST /api/v1/accounts 이름 {name}", specs)
        sub("(마) 같은 이름의 백업 예약을 다시 만든다(꺼진 채로 만들고 끝에 지운다)")
        name = self.marker("bmark", "four")
        body = {"name": name, "schedule": "0 3 1 1 *", "enabled": False}
        for _ in range(2):
            self.send(
                "POST", "/api/v1/admin/backup-schedules", port=PORT_ADMIN, auth="cookie", body=body
            )
        self.send(
            "DELETE", f"/api/v1/admin/backup-schedules/{name}", port=PORT_ADMIN, auth="cookie"
        )
        self.wait_document(first, TERMINAL, 300)
        errors = self.pg_lines("ERROR")
        self.verdict(
            "장면 4",
            f"이 장면 동안 postgres 의 로그에 ERROR 줄이 {errors}개 있다",
            measured=errors > 0,
        )
        self.report("4 겹치는 값")
        sub("(바) 값을 되찍는 오류를 노린 입력(덧붙임)")
        q = self.marker("QMARK", "FOURF")
        answers = [
            self.mcp(f"{q} & | ! ( ) <-> :* {KOREAN}", note="tsquery 연산자 글자가 든 질문"),
            self.mcp(f"{q}'s \\ '' {KOREAN}' | '", note="작은따옴표와 역빗금이 든 질문"),
        ]
        spec = self.ingest_spec("FOURF", 1)
        part = table(spec.get("multipart"))
        metadata = json.dumps({"부서": self.marker("MMARK", "FOURF") + "\u0000끝"})
        spec["multipart"] = {**part, "fields": {**table(part.get("fields")), "metadata": metadata}}
        say(f"> [443 자리] POST /api/v1/ingest/documents (token) 메타데이터 {metadata}")
        refused = reply_of(self.client(spec))
        self.say_reply(refused)
        self.send("GET", f"/api/v1/admin/documents/{q}", note="문서 식별자 자리에 표지")
        clean = [answer.get("is_error") is False for answer in answers]
        self.verdict(
            "장면 4(바)",
            f"두 질문의 검색이 오류 없이 돌아왔는가: {clean},"
            f" NUL 이 든 메타데이터의 상태는 {refused.status}."
            f" 그 동안 postgres 로그의 ERROR 줄 {self.pg_lines('ERROR')}개",
            measured=all("error" not in a for a in answers),
        )
        self.report("4(바) 값을 되찍는 오류를 노린 입력")

    def scene_index_embedding(self) -> None:
        self.open_scene("장면 5. 색인 도중 임베딩 서버 오류")
        document_id = self.caught("FIVE", BIG_PARAGRAPHS)
        if not document_id:
            self.verdict("장면 5", "색인 중인 때를 잡지 못했다", measured=False)
            self.report("5 색인 도중 임베딩 오류")
            return
        time.sleep(3)
        self.compose("kill", "embedding")
        time.sleep(3)
        self.say_states()
        after = self.status_after(document_id)
        self.verdict(
            "장면 5",
            f"색인 중에 임베딩 서버를 죽였다. 죽인 직후의 문서 상태는 {after}",
            measured=still_ingesting(after),
        )
        self.compose("start", "embedding")
        self.wait_state("embedding", "running/healthy", 900)
        final = self.wait_document(document_id, TERMINAL, 900)
        say(f"임베딩 서버를 다시 띄운 뒤 문서의 끝 상태: {final}")
        self.report("5 색인 도중 임베딩 오류")

    def scene_proxy(self) -> None:
        self.open_scene("장면 6. 프록시")
        sub("(가) 질의 문자열과 경로의 표지")
        g = self.marker("GMARK", "SIX")
        u = self.marker("UMARK", "SIX")
        self.send(
            "GET", f"/api/v1/admin/documents?key={g}&limit=1", note="허용된 경로", show_body=False
        )
        self.send("GET", f"/nope/{u}/x?probe={g}", note="허용 목록 밖의 경로")
        self.send(
            "GET", f"/api/v1/admin/documents?key={g}&limit=1", port=PORT_ADMIN, auth="cookie",
            show_body=False,
        )  # fmt: skip
        self.send("GET", f"/nope/{u}/x?probe={g}", port=PORT_ADMIN, auth="cookie", show_body=False)
        account = self.marker("amark", "six")
        self.send(
            "POST", f"/api/v1/accounts/{account}/unlock", port=PORT_ADMIN, auth="cookie",
            note="경로에 계정 이름(없는 계정)",
        )  # fmt: skip
        self.report("6(가) 질의 문자열과 경로", dump=("proxy",))
        sub("(나) 서버를 멈춘 채 보내는 요청")
        self.cookie(fresh=True)
        self.compose("stop", "server")
        g = self.marker("GMARK", "SIXB")
        stopped = self.send(
            "GET", f"/api/v1/admin/documents?key={g}&limit=1", timeout=90, note="서버가 멈춘 동안"
        )
        self.send(
            "GET", f"/api/v1/admin/documents?key={g}&limit=1", port=PORT_ADMIN, auth="cookie",
            timeout=90, note="서버가 멈춘 동안",
        )  # fmt: skip
        self.compose("start", "server")
        self.wait_state("server", "running/healthy", 180)
        self.send("GET", "/health", auth="none", note="서버를 다시 띄운 뒤")
        self.verdict(
            "장면 6(나)",
            f"서버가 멈춘 동안 443 자리로 보낸 요청의 상태는 {stopped.status} 다",
            measured=stopped.status in (502, 504),
        )
        self.report("6(나) 서버를 멈춘 채", dump=("proxy",))
        sub("(다) 관리 포트 자리에 1MiB 를 넘는 본문")
        y = self.marker("YMARK", "SIX")
        big = self.send(
            "POST", "/api/v1/auth/login", port=PORT_ADMIN, auth="none",
            text=json.dumps({"name": y, "password": "0" * (2 * 1024 * 1024)}),
            note=f"본문 2MiB, 앞에 {y}",
        )  # fmt: skip
        self.verdict(
            "장면 6(다)",
            f"관리 포트 자리에 보낸 1MiB 를 넘는 본문의 상태는 {big.status} 다",
            measured=big.status == 413,
        )
        self.report("6(다) 1MiB 를 넘는 본문", dump=("proxy",))
        sub("(라) 깨진 요청 줄과 TLS 없이 보낸 요청")
        for note, spec in (
            ("TLS 를 맺고 요청 줄이 아닌 글", {"tls": True, "data": f"{y}GARBAGE /{u}\r\n\r\n"}),
            ("TLS 를 맺고 빈칸이 든 경로", {"tls": True, "data": f"GET /{u} bad HTTP/1.1\r\n\r\n"}),
            (
                "TLS 없이",
                {"tls": False, "data": f"GET /plain/{u}?probe={g} HTTP/1.1\r\nHost: x\r\n\r\n"},
            ),
        ):
            say(f"> [443 자리] 소켓에 바로 쓴다({note}): {spec['data']!r}")
            result = self.client({"op": "raw", "host": "proxy", "port": PORT_443, **spec})
            say(f"  응답의 앞: {str(result.get('head', result.get('error')))[:120]!r}")
        self.report("6(라) 깨진 요청", dump=("proxy",))

    def scene_database_login(self) -> None:
        self.open_scene("장면 7. 데이터베이스 접속 실패(덧붙임)")
        wrong = self.marker("WMARK", "SEVEN")
        role = self.marker("rmark", "seven")
        database = self.marker("xmark", "seven")
        for note, user, password, dbname in (
            ("역할 rag 에 틀린 비밀번호", "rag", wrong, "rag"),
            ("없는 역할", role, wrong, "rag"),
            ("없는 데이터베이스(비밀번호는 맞다)", "rag", self.password, database),
        ):
            shown = "(맞는 비밀번호)" if password == self.password else password
            say(
                f"> [postgres:5432 에 바로] psycopg 접속({note}):"
                f" user={user} dbname={dbname} password={shown}"
            )
            spec: dict[str, object] = {"op": "pg_connect", "user": user, "dbname": dbname}
            result = self.client({**spec, "password": password})
            say(f"  ok={result.get('ok')} {result.get('error', '')}")
        fatal = self.pg_lines("FATAL")
        self.verdict(
            "장면 7",
            f"이 장면 동안 postgres 의 로그에 FATAL 줄이 {fatal}개 있다",
            measured=fatal > 0,
        )
        self.report("7 DB 접속 실패")

    # ---------- 모양 ----------
    def stage_shapes(self) -> None:
        head("로그 줄의 모양(스택을 띄운 때부터 지금까지의 로그 전체)")
        sub("postgres: 줄 머리의 종류마다 줄 수, 그리고 종류마다 서로 다른 모양의 예를 다섯까지")
        lines = self.logs("postgres", None, None)
        kinds = Counter(pg_kind(line) for line in lines)
        say(f"  전체 {len(lines)}줄. 종류마다: {dict(sorted(kinds.items()))}")
        entries = pg_entries(lines)
        extra = sorted(set(kinds) - set(PG_KINDS) - {"(이어지는 줄)", "(머리 없는 줄)"})
        for kind in (*PG_KINDS, *extra):
            shapes: dict[str, tuple[str, int]] = {}
            for entry_kind, entry in entries:
                if entry_kind == kind:
                    example, count = shapes.get(pg_shape(entry), (entry, 0))
                    shapes[pg_shape(entry)] = (example, count + 1)
            say(
                f"  {kind}: 항목 {sum(count for _, count in shapes.values())}개,"
                f" 모양 {len(shapes)}가지"
            )
            for example, count in list(shapes.values())[:5]:
                say(f"    (×{count}) {example[:MAX_WIDTH]}")
        statements = [entry for kind, entry in entries if kind == "STATEMENT"]
        longest = max((len(entry) for entry in statements), default=0)
        slots = sum(len(re.findall(r"\$\d+", entry)) for entry in statements)
        quoted = Counter(shape(text) for entry in statements for text in QUOTED.findall(entry))
        say(
            f"  STATEMENT 항목 {len(statements)}개: 가장 긴 것은 {longest}자, `$n` 자리는 모두"
            f" {slots}개, 작은따옴표로 싼 글은 모두 {sum(quoted.values())}개"
        )
        say(f"  그 작은따옴표로 싼 글(모양: 개수, 서른까지) {dict(quoted.most_common(30))}")
        bare = [entry for kind, entry in entries if kind == "(머리 없는 줄)" and entry.strip()]
        self.dump_lines("머리 없는 줄 가운데 빈 줄이 아닌 것(앞의 다섯까지)", bare, 5)
        sub(
            "embedding: 서로 다른 모양의 줄. 처음 뜰 때(첫 Ready 줄까지)의 줄과 그 뒤의 줄을"
            " 따로, 저마다 열다섯까지"
        )
        lines = self.logs("embedding", None, None)
        ready = next((n for n, line in enumerate(lines) if line.rstrip().endswith("Ready")), -1)
        say(f"  전체 {len(lines)}줄. 첫 Ready 줄은 {ready + 1}번째 줄이다")
        seen_shapes: set[str] = set()
        for title, part in (
            ("처음 뜰 때", lines[: ready + 1]),
            ("그 뒤(처음 뜰 때 없던 모양만)", lines[ready + 1 :]),
        ):
            found: dict[str, tuple[str, int]] = {}
            for line in part:
                if tei_shape(line) not in seen_shapes:
                    example, count = found.get(tei_shape(line), (line, 0))
                    found[tei_shape(line)] = (example, count + 1)
            seen_shapes.update(found)
            say(f"  {title}: {len(part)}줄, 모양 {len(found)}가지")
            for example, count in list(found.values())[:15]:
                say(f"    (×{count}) {example[:MAX_WIDTH]}")
        for line in [line for line in lines if "Args {" in line][:1]:
            say(f"  뜰 때 설정을 찍는 줄(Args)의 전체 {len(line)}자: {line[:3000]}")
        sub("proxy: 접근 로그 줄을 다섯까지(상태 코드가 서로 다른 것부터), 그 밖의 줄은 모양마다")
        lines = self.logs("proxy", None, None)
        access = [(line, matched) for line in lines if (matched := ACCESS_LINE.match(line))]
        others = [line for line in lines if ACCESS_LINE.match(line) is None]
        addresses = Counter(matched.group(1) for _, matched in access)
        statuses = Counter(matched.group(4) for _, matched in access)
        say(f"  전체 {len(lines)}줄. 접근 로그 {len(access)}줄, 그 밖 {len(others)}줄")
        say(f"  접근 로그의 접속 주소(주소: 줄 수) {dict(addresses)}")
        say(f"  접근 로그의 상태 코드(코드: 줄 수) {dict(sorted(statuses.items()))}")
        by_status: dict[str, str] = {}
        local = ""
        for line, matched in access:
            if matched.group(1) != "127.0.0.1":
                by_status.setdefault(matched.group(4), line)
            else:
                local = local or line
        for line in list(by_status.values())[:5]:
            say(f"    | {line[:MAX_WIDTH]}")
        say(f"  접속 주소가 127.0.0.1 인 줄의 예(컨테이너 안의 건강 확인): {local}")
        other_shapes: dict[str, tuple[str, int]] = {}
        for line in others:
            example, count = other_shapes.get(shape(line), (line, 0))
            other_shapes[shape(line)] = (example, count + 1)
        say(f"  그 밖의 줄의 모양 {len(other_shapes)}가지(스물다섯까지 찍는다)")
        for example, count in list(other_shapes.values())[:25]:
            say(f"    (×{count}) {example[:MAX_WIDTH]}")

    # ---------- 치우기 ----------
    def stage_cleanup(self, *, keep: bool) -> None:
        head("치우기")
        self.pool.shutdown(wait=False, cancel_futures=True)
        if keep:
            say("--keep 이라 컨테이너와 볼륨과 작업 폴더를 지우지 않았다")
        else:
            call(["docker", "rm", "-f", self.client_name])
            if self.model_volume:
                self.compose("down", "-v", "--remove-orphans", quiet=True)
            else:
                say("스택을 띄우기 전에 멈췄다. 내릴 프로젝트가 없다")
            if self.copy_volume:
                show(["docker", "volume", "rm", self.copy_volume])
            shutil.rmtree(self.work, ignore_errors=True)
        show(["docker", "ps", "-a", "--filter", "name=rag-diag-logs", "--format", "{{.Names}}"])
        show(["docker", "volume", "ls", "--filter", "name=rag-diag-logs", "--format", "{{.Name}}"])
        show(["docker", "network", "ls", "--filter", "name=rag-diag-logs", "--format", "{{.Name}}"])
        say(f"작업 폴더가 남았는가: {self.work.exists()}")

    def say_summary(self) -> None:
        sub("장면마다 측정인지")
        for line in self.verdicts:
            say("  " + line)
        sub("장면마다 바깥 서비스의 로그에서 0 이 아닌 것(값은 그 글자가 든 줄 수)")
        for (scene, service), (total, counts) in self.tally.items():
            if service in OUTSIDE:
                found = " ".join(f"{label}={count}" for label, count in counts.items() if count)
                say(f"  {scene} / {service}: 줄={total} | {found or '표지와 비밀 값 0'}")

    def run(self) -> None:
        self.stage_environment()
        self.stage_bundle()
        self.stage_model()
        self.stage_up()
        self.stage_prepare()
        scenes = (
            self.scene_normal,
            self.scene_long_question,
            self.scene_search_database,
            self.scene_index_database,
            self.scene_duplicates,
            self.scene_index_embedding,
            self.scene_proxy,
            self.scene_database_login,
        )
        for number, scene in enumerate(scenes):
            if not self.only or number in self.only:
                scene()
        self.stage_shapes()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--work", type=Path, default=None, help="묶음을 풀 작업 폴더")
    parser.add_argument("--only", default="", help="돌 장면의 번호(쉼표로 여럿). 비우면 모두")
    parser.add_argument("--keep", action="store_true", help="끝난 뒤 만든 것을 지우지 않는다")
    args = parser.parse_args()
    out: Path = args.out
    given: Path | None = args.work
    chosen: str = args.only
    keep: bool = args.keep
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    suffix = secrets.token_hex(4)
    parent = Path(tempfile.gettempdir()) if given is None else given.resolve()
    work = parent / f"{PROJECT_PREFIX}{suffix}"
    work.mkdir(parents=True)
    password = secrets.token_hex(24)
    OUTPUT.secrets.append(password)
    OUTPUT.aliases[sys.executable] = "python"
    name_path(HERE, "<프로브>")
    name_path(ROOT, "<저장소>")
    name_path(work, "<작업>")
    only = {int(part) for part in chosen.split(",") if part.strip()}
    probe = Probe(work, f"{PROJECT_PREFIX}{suffix}", password, clean_environment(), only)
    probe.bases = {kind: kind + letters(8, lower=kind.islower()) for kind in KINDS}
    probe.secret_needles.append(("DB 비밀번호", password))
    finished = False
    with out.open("w", encoding="utf-8", newline="\n") as opened:
        OUTPUT.file = opened
        try:
            probe.run()
            finished = True
        finally:
            probe.stage_cleanup(keep=keep)
            head("간추림")
            say(f"모든 단계를 끝까지 돌았는가: {finished} (돈 장면: {sorted(only) or '모두'})")
            probe.say_summary()
            OUTPUT.file = None
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
