"""backup-upgrade 명세의 프로브. PostgreSQL 18 의 pg_dump, pg_restore, psql 을 호스트에 깔지 않고
명령 앞에 `docker exec -i <테스트 데이터베이스 컨테이너>` 를 붙여 그 컨테이너 안에서 돌리는 길이
되는지 잰다.

    uv run python .scratch/backup-upgrade/probes/pg-tools-docker-exec/run.py [--out <출력 파일>]

테스트 데이터베이스 컨테이너는 `compose.test.yml` 의 것이다. 떠 있지 않으면
`docker compose -f compose.test.yml up -d --wait` 로 띄운다. 이 컨테이너는 다른 세션과 워크트리가
함께 쓰므로 프로브는 `probe_<무작위>` 데이터베이스를 스스로 만들어 그 안에서만 일하고, 끝날 때 그
데이터베이스와 컨테이너의 `/tmp` 에 둔 자기 파일 둘만 지운다. 컨테이너를 내리거나 다시 띄우지
않는다. 관리용 데이터베이스(compose 의 `POSTGRES_DB`)에는 `CREATE DATABASE`, `DROP DATABASE` 와
프로브의 데이터베이스가 지워졌는지 세는 조회 하나만 친다.

Docker 명령은 모두 `subprocess` 에 인자 목록으로 넘기고 표준 입력과 표준 출력은 바이트로 주고받는다.

찍는 것(출력의 머리글 차례)
1. 환경: 날짜, 운영체제, 파이썬, Docker 와 Compose 의 판, compose 파일이 적은 이미지와 포트.
2. 컨테이너를 찾는 방법 셋과 찾은 컨테이너, 그 안의 도구.
3. 프로브의 데이터베이스와 처음 상태(확장 vector, 표 셋, 행). 호스트의 포트로 붙어 같은 서버인지도
   본다.
4. 잴 것 2: `pg_dump -Fc` 의 표준 출력을 호스트에서 바이트로 받아 파일로 쓴다. 컨테이너 안에서
   `pg_dump -f` 로 쓴 파일과 크기를 견주고, 둘을 `pg_restore -f -` 로 푼 SQL 을 견준다. 표준 출력과
   표준 입력이 바이트를 바꾸지 않는지 sha256 으로 본다.
5. 잴 것 3: 받은 덤프를 `pg_restore -f -` 의 표준 입력에 넣어 받은 SQL 앞에
   `DROP SCHEMA public CASCADE; CREATE SCHEMA public;` 을 붙여 `psql --single-transaction` 의 표준
   입력에 넣는다. 그 전에 데이터를 일부러 바꿔 두고, 복원한 뒤의 상태를 처음 상태와 항목마다 견준다.
   5-덧(잴 것 밖): 그렇게 복원한 데이터베이스를 다시 떠서 목차가 처음 뜬 덤프와 무엇이 다른지 보고,
   그 덤프도 같은 길로 한 번 더 복원한다.
6. 잴 것 4: 비밀번호를 `docker exec -e PGPASSWORD`(이름만) 로 넘긴다. 값이 컨테이너 안에 닿는지,
   도구가 도는 동안 호스트와 컨테이너의 프로세스 명령줄에 값이 없는지, 서버가 비밀번호를 묻는 주소로
   붙을 때 맞는 값과 틀린 값이 어떻게 갈리는지, 접속 정보를 낱 인자로 넘기는 꼴이 되는지 본다.
7. 잴 것 5: `docker exec` 한 번에 드는 시간.
8. 잴 것 6: 끝을 뗀 덤프를 `pg_restore` 에 넣었을 때의 종료 코드.
9. 치우기와 간추림.

비밀번호는 출력에 찍지 않는다. 진짜 비밀번호는 `compose.test.yml` 에서 읽어 자식 프로세스의 환경
변수로만 넘긴다. 진짜 비밀번호는 다른 인자(사용자 이름, 데이터베이스 이름)와 글자가 겹칠 수 있어
"명령줄에 값이 없다" 를 글자 찾기로 가르지 못한다. 그래서 그 확인은 실행마다 새로 지은 무작위
값(32자)으로 하고, 그 값도 찍지 않는다. 진짜 비밀번호의 해시도 찍지 않는다. 프로세스를 훑을 때
명령줄을 찍는 것은 이 실행이 띄운 프로세스뿐이다. 같은 컨테이너를 쓰는 다른 세션의 프로세스는 그
명령줄에 접속 주소가 들어 있을 수 있어 수만 센다.

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 판정은 README 가 한다. 명령이 뜻밖에 실패해 다음
단계를 잴 수 없으면 멈추고, 그때에도 치우기와 출력 파일 쓰기는 한다.

필요한 것: Docker Engine 과 Compose, `compose.test.yml` 의 컨테이너(없으면 프로브가 띄운다), 이
저장소의 파이썬 환경(`psycopg`). 바깥 네트워크는 컨테이너를 새로 띄워 이미지를 받을 때만 쓴다.
"""

import argparse
import hashlib
import io
import os
import platform
import re
import secrets
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import psycopg

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
COMPOSE_NAME: Final = "compose.test.yml"
SERVICE: Final = "postgres"
LOOPBACK: Final = "127.0.0.1"
HOLD_SECONDS: Final = 12
TIMING_COUNT: Final = 15
LOOKUP_COUNT: Final = 5
RESTRICT_KEY: Final = "probekey"

# 표 셋. docs 는 한글과 CR LF, 탭, 역슬래시가 든 글이다. chunks 는 벡터 칸과 바이트 칸을 가진다.
# 바이트 칸은 sha512 를 이어 붙인 1024바이트라 눌러도 줄지 않아 덤프가 파이프의 버퍼보다 훨씬
# 커진다. byte_edges 는 줄바꿈 변환이나 텍스트 모드가 건드릴 만한 바이트만 모은 표다.
SEED_SQL: Final = r"""
CREATE EXTENSION vector;
CREATE TABLE docs (
    id bigint PRIMARY KEY,
    title text NOT NULL,
    body text NOT NULL
);
INSERT INTO docs (id, title, body)
SELECT g, '문서 ' || g,
       E'첫 줄\r\n둘째 줄\t탭 \\ 역슬래시 ' || repeat('가나다 abc ', (g % 7) + 1) || E'\n끝'
  FROM generate_series(1, 200) AS g;
CREATE TABLE chunks (
    id bigint PRIMARY KEY,
    doc_id bigint NOT NULL REFERENCES docs (id),
    embedding vector(8) NOT NULL,
    payload bytea NOT NULL
);
INSERT INTO chunks (id, doc_id, embedding, payload)
SELECT g, (g % 200) + 1,
       (SELECT array_agg(sin(g * 1.7 + d * 0.9 + g * d * 0.31)::real ORDER BY d)
          FROM generate_series(1, 8) AS d)::vector(8),
       (SELECT string_agg(sha512(convert_to((g * 1000 + k)::text, 'UTF8')), ''::bytea ORDER BY k)
          FROM generate_series(1, 16) AS k)
  FROM generate_series(1, 3000) AS g;
CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE TABLE byte_edges (
    id bigint PRIMARY KEY,
    note text NOT NULL,
    data bytea NOT NULL
);
INSERT INTO byte_edges (id, note, data) VALUES
    (1, '0x00 부터 0xff 까지 256바이트',
     (SELECT string_agg(set_byte('\x00'::bytea, 0, b), ''::bytea ORDER BY b)
        FROM generate_series(0, 255) AS b)),
    (2, '빈 값', ''::bytea),
    (3, 'CR LF, Ctrl-Z, NUL 이 섞인 값', '\x0d0a1a000a0d0d0a1a'::bytea),
    (4, 'LF 1000개', decode(repeat('0a', 1000), 'hex'));
"""
# 덤프를 뜬 뒤에 일부러 바꾸는 것. 복원이 처음 상태로 되돌리는지를 뜻있게 본다.
MUTATE_SQL: Final = """
DELETE FROM chunks WHERE id % 2 = 0;
UPDATE docs SET body = '바꾼 본문' WHERE id <= 100;
DROP TABLE byte_edges;
CREATE TABLE added_after_dump (id bigint PRIMARY KEY);
INSERT INTO added_after_dump VALUES (1);
"""
DROP_SQL: Final = "DROP SCHEMA public CASCADE; CREATE SCHEMA public;\n"

_ROWS: Final = "SELECT count(*), md5(string_agg(md5(t::text), ',' ORDER BY t.id)) FROM {table} AS t"
# 복원한 뒤의 상태를 처음 상태와 견주는 항목. 값은 psql -At 의 출력 그대로다.
SNAPSHOT: Final = (
    (
        "확장(이름|판|스키마)",
        "SELECT extname, extversion, extnamespace::regnamespace FROM pg_extension ORDER BY extname",
    ),
    ("표", "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"),
    (
        "칸의 타입",
        "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod)"
        " FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid"
        " WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'"
        " AND a.attnum > 0 AND NOT a.attisdropped ORDER BY c.relname, a.attnum",
    ),
    ("docs 의 행 수|내용의 md5", _ROWS.format(table="docs")),
    ("chunks 의 행 수|내용의 md5", _ROWS.format(table="chunks")),
    ("byte_edges 의 행 수|내용의 md5", _ROWS.format(table="byte_edges")),
    (
        "byte_edges 1번 행의 길이|sha256",
        "SELECT length(data), encode(sha256(data), 'hex') FROM byte_edges WHERE id = 1",
    ),
    (
        "docs 1번 행의 제목|본문의 UTF-8 바이트(hex)",
        "SELECT title, encode(convert_to(body, 'UTF8'), 'hex') FROM docs WHERE id = 1",
    ),
    (
        "색인(이름|정의)",
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY indexname",
    ),
    (
        "public 스키마(주인|권한|설명)",
        "SELECT nspowner::regrole, coalesce(nspacl::text, '(없음)'),"
        " coalesce(obj_description(oid, 'pg_namespace'), '(없음)')"
        " FROM pg_namespace WHERE nspname = 'public'",
    ),
)
# 표의 내용만 가리키는 항목. 간추림이 이것만 따로 센다.
ROW_LABELS: Final = (
    "docs 의 행 수|내용의 md5",
    "chunks 의 행 수|내용의 md5",
    "byte_edges 의 행 수|내용의 md5",
)
HBA_SQL: Final = (
    "SELECT rule_number, type, array_to_string(database, ','), array_to_string(user_name, ','),"
    " coalesce(address, ''), coalesce(netmask, ''), auth_method"
    " FROM pg_hba_file_rules ORDER BY rule_number"
)
PATTERNS: Final = (
    ("LF(0x0a)", b"\n"),
    ("CR LF(0x0d 0x0a)", b"\r\n"),
    ("Ctrl-Z(0x1a)", b"\x1a"),
    ("NUL(0x00)", b"\x00"),
)

# 컨테이너 안에서 프로세스마다 `번호|명령줄` 한 줄을 찍는다.
CMDLINE_SH: Final = (
    "for p in /proc/[0-9]*; do"
    ' printf "%s|" "${p#/proc/}";'
    ' { tr "\\000" " " < "$p/cmdline"; } 2>/dev/null;'
    " echo; done"
)
# 컨테이너 안에서 환경에 PGPASSWORD 가 든 프로세스마다 `번호|명령줄|그 줄의 sha256` 을 찍는다. 값은
# 찍지 않는다. POSTGRES_PASSWORD 는 `PGPASSWORD=` 를 담지 않아 걸리지 않는다.
ENVIRON_SH: Final = (
    "for p in /proc/[0-9]*; do"
    ' if grep -qa "PGPASSWORD=" "$p/environ" 2>/dev/null; then'
    ' printf "%s|%s|" "${p#/proc/}" "$(tr "\\000" " " < "$p/cmdline")";'
    ' tr "\\000" "\\n" < "$p/environ" | grep -a "^PGPASSWORD=" | sha256sum;'
    " fi; done"
)

LINES: Final[list[str]] = []
SUMMARY: Final[dict[str, str]] = {}
# 자식 프로세스에 넘길 비밀. "real" 은 compose 파일의 비밀번호, "sentinel" 은 실행마다 새로 지은
# 무작위 값이다. 어느 것도 찍지 않는다.
SECRETS: Final[dict[str, str]] = {}
SECRET_NAMES: Final = {"real": "진짜 비밀번호(가림)", "sentinel": "무작위 값(가림)"}
BASE_ENV: Final = {name: value for name, value in os.environ.items() if name != "PGPASSWORD"}


def say(text: str = "") -> None:
    print(text, flush=True)
    LINES.append(text)


def head(text: str) -> None:
    say()
    say(f"== {text}")


def note(label: str, value: object) -> None:
    """한 줄을 찍고 간추림에도 담는다."""
    say(f"{label}: {value}")
    SUMMARY[label] = str(value)


def decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def quote(args: list[str]) -> str:
    return " ".join(shlex.quote(arg) for arg in args)


@dataclass(frozen=True)
class Target:
    """`compose.test.yml` 이 적은 것."""

    project: str
    image: str
    user: str
    admin_db: str
    host_port: int
    inner_port: int
    password: str = field(repr=False)


@dataclass(frozen=True)
class Ran:
    code: int
    out: bytes
    err: bytes
    ms: float


def read_compose() -> Target:
    text = (ROOT / COMPOSE_NAME).read_text(encoding="utf-8")

    def one(pattern: str) -> re.Match[str]:
        match = re.search(pattern, text, re.MULTILINE)
        if match is None:
            raise SystemExit(f"{COMPOSE_NAME} 에서 {pattern} 을 찾지 못했다")
        return match

    ports = one(r'^\s+- "127\.0\.0\.1:(\d+):(\d+)"$')
    return Target(
        project=one(r"^name: (\S+)$").group(1),
        image=one(r"^\s+image: (\S+)$").group(1),
        user=one(r"^\s+POSTGRES_USER: (\S+)$").group(1),
        admin_db=one(r"^\s+POSTGRES_DB: (\S+)$").group(1),
        host_port=int(ports.group(1)),
        inner_port=int(ports.group(2)),
        password=one(r"^\s+POSTGRES_PASSWORD: (\S+)$").group(1),
    )


def env_for(secret: str | None) -> dict[str, str]:
    if secret is None:
        return dict(BASE_ENV)
    return {**BASE_ENV, "PGPASSWORD": SECRETS[secret]}


def docker(
    args: list[str],
    *,
    stdin: bytes | None = None,
    secret: str | None = None,
    cwd: Path | None = None,
    timeout: float = 600,
) -> Ran:
    """`docker` 를 인자 목록으로 띄우고 바이트로 주고받는다. 걸린 시간은 프로세스를 띄운 때부터
    출력을 다 받고 끝날 때까지다."""
    command = ["docker", *args]
    env = env_for(secret)
    start = time.perf_counter()
    if stdin is None:
        done = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=env,
            cwd=cwd,
            timeout=timeout,
            check=False,
        )
    else:
        done = subprocess.run(
            command,
            input=stdin,
            capture_output=True,
            env=env,
            cwd=cwd,
            timeout=timeout,
            check=False,
        )
    return Ran(done.returncode, done.stdout, done.stderr, (time.perf_counter() - start) * 1000)


def show(
    args: list[str],
    *,
    stdin: bytes | None = None,
    secret: str | None = None,
    cwd: Path | None = None,
    stdout: str = "lines",
    limit: int = 40,
) -> Ran:
    """명령과 결과를 찍는다. `stdout` 은 `lines`(줄마다 찍는다), `size`(바이트 수만), `none`
    이다."""
    say("$ docker " + quote(args))
    if "PGPASSWORD" in args or secret is not None:
        say(f"  호스트 환경의 PGPASSWORD: {SECRET_NAMES[secret] if secret else '없음'}")
    if stdin is not None:
        say(f"  표준 입력 {len(stdin)}바이트")
    ran = docker(args, stdin=stdin, secret=secret, cwd=cwd)
    if stdout == "lines":
        lines = decode(ran.out).splitlines()
        for line in lines[:limit]:
            say("  out| " + line)
        if len(lines) > limit:
            say(f"  out| (모두 {len(lines)}줄. 앞 {limit}줄만 찍었다)")
    elif stdout == "size":
        say(f"  표준 출력 {len(ran.out)}바이트")
    for line in decode(ran.err).splitlines():
        say("  err| " + line)
    say(f"  종료 코드 {ran.code}, {ran.ms:.0f}ms")
    return ran


def must(ran: Ran, what: str) -> Ran:
    if ran.code != 0:
        say(f"{what} 이(가) 실패해 프로브를 멈춘다(종료 코드 {ran.code})")
        raise SystemExit(1)
    return ran


def conn_args(
    target: Target, db: str, *, host: str = LOOPBACK, port: int | None = None
) -> list[str]:
    """접속 정보를 낱 인자로 적은 것. 비밀번호는 들지 않는다. `-w` 는 비밀번호를 묻지 않게 한다."""
    return ["-w", "-h", host, "-p", str(port or target.inner_port), "-U", target.user, "-d", db]


def psql_args(
    target: Target, container: str, db: str, *extra: str, with_env: bool = True
) -> list[str]:
    name = ["-e", "PGPASSWORD"] if with_env else []
    return [
        "exec",
        "-i",
        *name,
        container,
        "psql",
        "-X",
        "-q",
        "-At",
        "-v",
        "ON_ERROR_STOP=1",
        *conn_args(target, db),
        *extra,
    ]


def query(target: Target, container: str, db: str, sql: str) -> str:
    """SQL 하나를 조용히 치고 결과 글을 낸다. 실패하면 서버가 낸 첫 줄을 낸다."""
    ran = docker(psql_args(target, container, db), stdin=sql.encode(), secret="real")
    if ran.code != 0:
        lines = decode(ran.err).strip().splitlines()
        return "오류: " + (lines[0] if lines else f"종료 코드 {ran.code}")
    return decode(ran.out).strip()


def snapshot(target: Target, container: str, db: str) -> dict[str, str]:
    return {label: query(target, container, db, sql) for label, sql in SNAPSHOT}


def say_snapshot(
    title: str, taken: dict[str, str], first: dict[str, str] | None = None
) -> list[str]:
    """상태를 찍고, 처음 상태와 다른 항목의 이름을 낸다."""
    say(f"-- {title}")
    changed: list[str] = []
    for label, value in taken.items():
        mark = ""
        if first is not None:
            mark = " (처음과 같다)" if first[label] == value else " (처음과 다르다)"
            if first[label] != value:
                changed.append(label)
        say(f"  {label}{mark}")
        for line in value.splitlines() or ["(빈 결과)"]:
            say("    | " + line)
    return changed


# ------------------------------ 1 ------------------------------
def stage_environment(target: Target) -> None:
    head("1. 환경")
    say(f"잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
    say(f"운영체제: {platform.platform()}")
    say(f"파이썬: {platform.python_version()}, psycopg {psycopg.__version__}")
    show(
        [
            "version",
            "--format",
            "client {{.Client.Version}} / engine {{.Server.Version}}"
            " {{.Server.Os}}/{{.Server.Arch}}",
        ]
    )
    show(["compose", "version", "--short"])
    say(
        f"{COMPOSE_NAME}: 프로젝트 {target.project}, 서비스 {SERVICE}, 이미지 {target.image},"
        f" 사용자 {target.user}, 관리용 데이터베이스 {target.admin_db},"
        f" 호스트 포트 {target.host_port} -> 컨테이너 포트 {target.inner_port}"
    )


# ------------------------------ 2 ------------------------------
def stage_container(target: Target) -> str:
    head("2. 컨테이너를 찾는다(잴 것 1)")
    say(f"-- 가. compose 파일로 묻는다(작업 폴더는 저장소 루트, {COMPOSE_NAME} 가 있는 곳)")
    compose_ps = ["compose", "-f", COMPOSE_NAME, "ps", "-q", SERVICE]
    by_compose = decode(show(compose_ps, cwd=ROOT).out).split()
    if by_compose:
        note("컨테이너를 프로브가 띄웠는가", "아니다(이미 떠 있었다)")
    else:
        say("떠 있지 않아 띄운다")
        must(show(["compose", "-f", COMPOSE_NAME, "up", "-d", "--wait"], cwd=ROOT), "띄우기")
        by_compose = decode(show(compose_ps, cwd=ROOT).out).split()
        note("컨테이너를 프로브가 띄웠는가", "그렇다")
    if len(by_compose) != 1:
        say(f"compose 가 낸 ID 가 {len(by_compose)}개라 프로브를 멈춘다")
        raise SystemExit(1)
    container = by_compose[0]

    say("-- 나. compose 가 컨테이너에 붙인 라벨로 묻는다(compose 파일 없이)")
    by_label = decode(
        show(
            [
                "ps",
                "-q",
                "--no-trunc",
                "--filter",
                f"label=com.docker.compose.project={target.project}",
                "--filter",
                f"label=com.docker.compose.service={SERVICE}",
            ]
        ).out
    ).split()
    say("-- 다. 호스트에 연 포트로 묻는다(접속 주소의 포트만 알 때)")
    by_port = decode(
        show(["ps", "-q", "--no-trunc", "--filter", f"publish={target.host_port}"]).out
    ).split()
    note("가(docker compose ps -q)가 낸 ID 의 수와 길이", f"1개, {len(container)}자")
    note("나(라벨)가 낸 것이 가와 같은가", by_label == by_compose)
    note("다(연 포트)가 낸 것이 가와 같은가", by_port == by_compose)

    say("-- 찾은 컨테이너(이름|이미지|상태|건강|시작한 때|주소)")
    must(
        show(
            [
                "inspect",
                "--format",
                "{{.Name}}|{{.Config.Image}}|{{.State.Status}}|{{.State.Health.Status}}"
                "|{{.State.StartedAt}}|{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
                container,
            ]
        ),
        "컨테이너 읽기",
    )
    show(["image", "inspect", "--format", "{{json .RepoDigests}}", target.image])
    say("-- 컨테이너 안의 도구(docker exec 는 이미지의 PATH 로 찾는다)")
    must(
        show(
            [
                "exec",
                "-i",
                container,
                "sh",
                "-c",
                "id -u; for t in pg_dump pg_restore psql; do command -v $t; done;"
                " readlink -f /usr/bin/pg_dump; pg_dump --version; pg_restore --version;"
                " psql --version",
            ]
        ),
        "도구 읽기",
    )
    return container


def container_address(container: str) -> str:
    ran = docker(
        [
            "inspect",
            "--format",
            "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}",
            container,
        ]
    )
    found = decode(ran.out).split()
    return found[0] if found else ""


# ------------------------------ 3 ------------------------------
def host_rows(target: Target, db: str, table: str) -> str:
    """호스트의 포트로 붙어(psycopg) 표의 행 수와 내용의 md5 를 읽는다. 같은 서버인지 보는 데
    쓴다."""
    with psycopg.connect(
        host=LOOPBACK,
        port=target.host_port,
        user=target.user,
        password=target.password,
        dbname=db,
        connect_timeout=10,
    ) as conn:
        row = conn.execute(_ROWS.format(table=table).encode()).fetchone()
    return "" if row is None else "|".join(str(cell) for cell in row)


def stage_seed(target: Target, container: str, db: str) -> dict[str, str]:
    head("3. 프로브의 데이터베이스와 처음 상태")
    must(
        show(
            psql_args(target, container, target.admin_db),
            stdin=f"CREATE DATABASE {db};\n".encode(),
            secret="real",
        ),
        "데이터베이스 만들기",
    )
    say("-- 서버(판|인코딩|슈퍼유저인가|psql 의 client_encoding)")
    say(
        "  "
        + query(
            target,
            container,
            db,
            "SELECT current_setting('server_version'), current_setting('server_encoding'),"
            " current_setting('is_superuser'), current_setting('client_encoding')",
        )
    )
    must(
        show(psql_args(target, container, db), stdin=SEED_SQL.encode(), secret="real"),
        "처음 상태 만들기",
    )
    first = snapshot(target, container, db)
    say_snapshot("처음 상태", first)
    expected = f"256|{sha(bytes(range(256)))}"
    say(
        "byte_edges 1번 행이 호스트의 파이썬이 센 0x00~0xff 의 sha256 과 같은가:"
        f" {first['byte_edges 1번 행의 길이|sha256'] == expected}"
    )
    say("-- 같은 서버인지: 호스트의 포트로 붙어(psycopg) chunks 를 읽는다")
    seen = host_rows(target, db, "chunks")
    say(f"  호스트 포트 {target.host_port} 로 읽은 것: {seen}")
    note(
        "docker exec 로 읽은 chunks 와 호스트 포트로 읽은 chunks 가 같은가",
        seen == first["chunks 의 행 수|내용의 md5"],
    )
    return first


# ------------------------------ 4 ------------------------------
def diff_lines(left: bytes, right: bytes) -> list[str]:
    """두 SQL 에서 다른 줄을 `줄 번호: 왼쪽 / 오른쪽` 으로 낸다. 줄 수가 다르면 그 사실 한
    줄이다."""
    a, b = left.split(b"\n"), right.split(b"\n")
    if len(a) != len(b):
        return [f"줄 수가 다르다({len(a)}줄과 {len(b)}줄)"]
    return [
        f"{number}행: {decode(x)[:90]} / {decode(y)[:90]}"
        for number, (x, y) in enumerate(zip(a, b, strict=True), start=1)
        if x != y
    ]


def compare_dumps(piped: bytes, fetched: bytes) -> None:
    if len(piped) != len(fetched):
        say("두 덤프의 길이가 달라 바이트마다 견주지 않았다")
        return
    places = [index for index, (x, y) in enumerate(zip(piped, fetched, strict=True)) if x != y]
    if not places:
        say("두 덤프에서 값이 다른 바이트: 0개")
        return
    shown = " ".join(str(place) for place in places[:60])
    say(
        f"두 덤프에서 값이 다른 바이트: {len(places)}개, 자리(0부터) {places[0]}~{places[-1]}."
        f" 앞에서 60개까지: {shown}"
    )


def stage_dump(target: Target, container: str, db: str, tmp: Path) -> tuple[bytes, bytes]:
    """호스트의 파일에서 다시 읽은 덤프와, 그것을 `pg_restore -f -` 로 푼 SQL 을 낸다."""
    head("4. pg_dump -Fc 의 표준 출력을 호스트에서 바이트로 받는다(잴 것 2)")
    conn = conn_args(target, db)
    ran = must(
        show(
            ["exec", "-i", "-e", "PGPASSWORD", container, "pg_dump", "-Fc", *conn],
            secret="real",
            stdout="size",
        ),
        "pg_dump(표준 출력)",
    )
    piped = ran.out
    SUMMARY["pg_dump -Fc 를 표준 출력으로 받는 데 걸린 시간"] = f"{ran.ms:.0f}ms"
    say(f"받은 바이트 수 {len(piped)}, sha256 {sha(piped)}, 첫 5바이트 {piped[:5]!r}")
    say(
        "받은 바이트 안에 든 것: "
        + ", ".join(f"{name} {piped.count(pattern)}번" for name, pattern in PATTERNS)
    )
    host_file = tmp / f"{db}.dump"
    host_file.write_bytes(piped)
    back = host_file.read_bytes()
    say(
        f"호스트의 파일({host_file.name}, 임시 폴더)로 쓰고 다시 읽은 것: {len(back)}바이트,"
        f" 받은 바이트와 같은가 {back == piped}"
    )

    say("-- 컨테이너 안에서 pg_dump -f 로 파일에 쓴 것과 견준다")
    inner = f"/tmp/{db}.dump"
    must(
        show(
            ["exec", "-i", "-e", "PGPASSWORD", container, "pg_dump", "-Fc", *conn, "-f", inner],
            secret="real",
        ),
        "pg_dump(파일)",
    )
    stat = must(
        show(["exec", "-i", container, "sh", "-c", f"stat -c %s {inner}; sha256sum {inner}"]),
        "컨테이너 안의 파일 읽기",
    )
    cells = decode(stat.out).split()
    inner_size, inner_sha = int(cells[0]), cells[1]
    note(
        "호스트가 표준 출력으로 받은 덤프와 컨테이너 안의 파일의 크기",
        f"{len(piped)}바이트와 {inner_size}바이트, 같은가 {len(piped) == inner_size}",
    )
    say(f"두 덤프의 sha256 이 같은가: {sha(piped) == inner_sha}")

    say("-- 표준 출력이 바이트를 바꾸는지: 컨테이너 안의 파일을 cat 으로 꺼내 sha256 을 견준다")
    fetched = must(show(["exec", "-i", container, "cat", inner], stdout="size"), "파일 꺼내기").out
    note(
        "cat 으로 꺼낸 바이트의 sha256 이 컨테이너 안에서 센 것과 같은가",
        f"{sha(fetched) == inner_sha}({len(fetched)}바이트)",
    )
    compare_dumps(piped, fetched)

    say("-- 표준 입력이 바이트를 바꾸는지: 호스트의 덤프를 컨테이너 안의 파일로 넣어 견준다")
    up = f"/tmp/{db}.up"
    echoed = must(
        show(
            [
                "exec",
                "-i",
                container,
                "sh",
                "-c",
                f"cat > {up}; stat -c %s {up}; sha256sum {up}",
            ],
            stdin=back,
        ),
        "파일 넣기",
    )
    cells = decode(echoed.out).split()
    note(
        "표준 입력으로 넣은 바이트의 크기와 sha256 이 호스트의 것과 같은가",
        f"{int(cells[0]) == len(back) and cells[1] == sha(back)}({cells[0]}바이트)",
    )

    say("-- 두 덤프를 pg_restore -f - 로 푼 SQL 을 견준다")
    restore = ["exec", "-i", container, "pg_restore", "-f", "-"]
    from_piped = must(show(restore, stdin=back, stdout="size"), "pg_restore(표준 입력)")
    SUMMARY["pg_restore -f - 로 SQL 을 받는 데 걸린 시간"] = f"{from_piped.ms:.0f}ms"
    from_inner = must(show([*restore, inner], stdout="size"), "pg_restore(파일)")
    sql = from_piped.out
    say(
        f"받은 SQL {len(sql)}바이트, {sql.count(b'\n')}줄. 그 안의 CR(0x0d) {sql.count(b'\r')}번,"
        f" NUL(0x00) {sql.count(b'\x00')}번"
    )
    differing = diff_lines(sql, from_inner.out)
    say(f"두 SQL 이 글자까지 같은가: {sql == from_inner.out}. 다른 줄 {len(differing)}개")
    for line in differing[:10]:
        say("  " + line)
    pattern = re.compile(rb"^\\(un)?restrict \S+$", re.MULTILINE)
    same = pattern.sub(b"", sql) == pattern.sub(b"", from_inner.out)
    note("\\restrict 와 \\unrestrict 줄을 빼면 두 SQL 이 같은가", same)

    say("-- 같은 둘을 --restrict-key 를 주고 푼다")
    keyed = [*restore[:-2], f"--restrict-key={RESTRICT_KEY}", "-f", "-"]
    keyed_piped = must(show(keyed, stdin=back, stdout="size"), "pg_restore(키, 표준 입력)")
    keyed_inner = must(show([*keyed, inner], stdout="size"), "pg_restore(키, 파일)")
    note(
        "--restrict-key 를 주면 두 SQL 이 글자까지 같은가",
        f"{keyed_piped.out == keyed_inner.out}(sha256 {sha(keyed_piped.out)[:16]}…)",
    )
    return back, sql


# ------------------------------ 5 ------------------------------
def stage_restore(
    target: Target, container: str, db: str, sql: bytes, first: dict[str, str]
) -> None:
    head("5. 받은 SQL 을 psql --single-transaction 의 표준 입력에 넣어 복원한다(잴 것 3)")
    say("-- 복원 전에 데이터를 일부러 바꾼다")
    must(
        show(psql_args(target, container, db), stdin=MUTATE_SQL.encode(), secret="real"),
        "데이터 바꾸기",
    )
    changed = say_snapshot("바꾼 뒤의 상태", snapshot(target, container, db), first)
    say(f"바꾼 뒤 처음과 다른 항목 {len(changed)}개")

    say("-- DROP SCHEMA public CASCADE; CREATE SCHEMA public; 을 앞에 붙여 넣는다")
    script = DROP_SQL.encode() + sql
    ran = show(restore_args(target, container, db), stdin=script, secret="real", limit=12)
    note("복원하는 psql 의 종료 코드와 걸린 시간", f"{ran.code}, {ran.ms:.0f}ms")
    after = snapshot(target, container, db)
    changed = say_snapshot("복원한 뒤의 상태", after, first)
    rows_same = all(after[label] == first[label] for label in ROW_LABELS)
    note("복원한 뒤 표 셋의 행 수와 내용의 md5 가 처음과 같은가", rows_same)
    note("복원한 뒤 처음과 다른 항목", ", ".join(changed) or "없음")


def restore_args(target: Target, container: str, db: str) -> list[str]:
    return [
        "exec",
        "-i",
        "-e",
        "PGPASSWORD",
        container,
        "psql",
        "-X",
        "-q",
        "--single-transaction",
        "-v",
        "ON_ERROR_STOP=1",
        *conn_args(target, db),
    ]


def toc(container: str, dump: bytes) -> list[str]:
    """덤프의 목차(`pg_restore -l`)에서 항목마다 번호와 OID 를 뗀 `종류 스키마 이름 주인` 을
    낸다."""
    ran = docker(["exec", "-i", container, "pg_restore", "-l"], stdin=dump)
    entries: list[str] = []
    for line in decode(ran.out).splitlines():
        cells = line.split(" ", 3)
        if not line.startswith(";") and len(cells) == 4:
            entries.append(cells[3])
    return entries


def stage_again(
    target: Target, container: str, db: str, dump: bytes, first: dict[str, str]
) -> None:
    """잴 것 여섯 밖이다. 5 의 길로 복원한 데이터베이스에서 뜬 덤프가 처음 뜬 덤프와 무엇이 다른지,
    그 덤프도 같은 길로 복원되는지 본다."""
    head("5-덧. 복원한 데이터베이스를 다시 떠서 같은 길로 한 번 더 복원한다(잴 것 밖)")
    again = must(
        show(
            ["exec", "-i", "-e", "PGPASSWORD", container, "pg_dump", "-Fc", *conn_args(target, db)],
            secret="real",
            stdout="size",
        ),
        "pg_dump(복원한 뒤)",
    ).out
    note(
        "복원한 뒤에 다시 뜬 덤프의 크기",
        f"{len(again)}바이트(처음 뜬 덤프는 {len(dump)}바이트)",
    )
    before, after = toc(container, dump), toc(container, again)
    say(f"목차의 항목: 처음 뜬 덤프 {len(before)}개, 다시 뜬 덤프 {len(after)}개")
    added = [entry for entry in after if entry not in before]
    removed = [entry for entry in before if entry not in after]
    say(f"다시 뜬 덤프에만 있는 항목 {len(added)}개(종류 스키마 이름 주인):")
    for entry in added:
        say("  " + entry)
    say(f"처음 뜬 덤프에만 있는 항목 {len(removed)}개:")
    for entry in removed:
        say("  " + entry)

    sql = must(
        show(["exec", "-i", container, "pg_restore", "-f", "-"], stdin=again, stdout="size"),
        "pg_restore(다시 뜬 덤프)",
    ).out
    say("다시 뜬 덤프의 SQL 에서 public 스키마를 다루는 줄:")
    for line in decode(sql).splitlines():
        if "SCHEMA public" in line or "creating schema" in line:
            say("  sql| " + line)
    ran = show(
        restore_args(target, container, db),
        stdin=DROP_SQL.encode() + sql,
        secret="real",
        limit=12,
    )
    note("다시 뜬 덤프를 같은 길로 복원한 psql 의 종료 코드", ran.code)
    taken = snapshot(target, container, db)
    changed = say_snapshot("두 번째로 복원한 뒤의 상태", taken, first)
    rows_same = all(taken[label] == first[label] for label in ROW_LABELS)
    note("두 번째로 복원한 뒤 표 셋의 행 수와 내용의 md5 가 처음과 같은가", rows_same)
    note("두 번째로 복원한 뒤 처음과 다른 항목", ", ".join(changed) or "없음")


# ------------------------------ 6 ------------------------------
def host_command_lines() -> dict[int, str]:
    """호스트의 프로세스마다 운영체제가 보이는 명령줄. Windows 는 PowerShell 의 CIM 으로, 그 밖에는
    `/proc` 으로 읽는다."""
    found: dict[int, str] = {}
    if sys.platform == "win32":
        shell = shutil.which("powershell") or shutil.which("pwsh")
        if shell is None:
            return found
        script = (
            "Get-CimInstance Win32_Process |"
            " ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }"
        )
        done = subprocess.run(
            [shell, "-NoProfile", "-NonInteractive", "-Command", script],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=120,
            check=False,
        )
        for line in decode(done.stdout).splitlines():
            number, bar, command = line.partition("|")
            if bar and number.strip().isdigit():
                found[int(number)] = command.strip()
        return found
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                raw = (entry / "cmdline").read_bytes()
            except OSError:
                continue
            found[int(entry.name)] = decode(raw.replace(b"\0", b" ")).strip()
    return found


def stage_argv(target: Target, container: str, db: str) -> None:
    say("-- 도구가 도는 동안 호스트와 컨테이너의 프로세스 명령줄을 훑는다(무작위 값으로)")
    token = SECRETS["sentinel"]
    marker = f"pg_sleep({HOLD_SECONDS})"
    args = psql_args(target, container, db, "-c", f"select {marker}")
    say("$ docker " + quote(args))
    say(f"  호스트 환경의 PGPASSWORD: {SECRET_NAMES['sentinel']}")
    proc = subprocess.Popen(
        ["docker", *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env_for("sentinel"),
    )
    try:
        time.sleep(1.5)
        inner_cmd = docker(["exec", "-i", container, "sh", "-c", CMDLINE_SH])
        inner_env = docker(["exec", "-i", container, "sh", "-c", ENVIRON_SH])
        host = host_command_lines()
        alive = proc.poll() is None
    finally:
        _, err = proc.communicate(timeout=120)
    for line in decode(err).splitlines():
        say("  err| " + line)
    say(f"  종료 코드 {proc.returncode}")
    note("훑는 동안 그 docker 프로세스가 살아 있었는가", alive)

    mine = host.get(proc.pid)
    say(f"호스트에서 운영체제가 보인 그 docker 프로세스(번호 {proc.pid})의 명령줄:")
    say("  " + (mine if mine is not None else "(찾지 못했다)"))
    # 다른 프로세스의 명령줄은 찍지 않고 수만 센다. 다른 세션의 것일 수 있고, 그 명령줄에 접속
    # 주소가 들어 있을 수 있다(원칙 V).
    others = sum(marker in command for number, command in host.items() if number != proc.pid)
    say(f"호스트의 다른 프로세스 가운데 명령줄에 {marker} 가 든 것 {others}개")
    hits = sum(token in command for command in host.values())
    note(
        "호스트의 프로세스 명령줄에 무작위 값이 든 것",
        f"{hits}개(훑은 프로세스 {len(host)}개)",
    )

    inner_lines = decode(inner_cmd.out).splitlines()
    marked = [line for line in inner_lines if marker in line]
    say(f"컨테이너 안의 프로세스 가운데 명령줄에 {marker} 가 든 것:")
    # 이 실행이 지은 데이터베이스 이름이 든 줄만 찍는다. 그 이름이 없는 줄은 같은 컨테이너를 쓰는
    # 다른 세션의 것이라 수만 센다.
    for line in marked:
        if db in line:
            say("  " + line)
    foreign = sum(db not in line for line in marked)
    if foreign:
        say(f"  (이 실행의 데이터베이스 이름이 없는 줄 {foreign}개는 찍지 않는다)")
    note(
        "컨테이너 안의 프로세스 명령줄에 무작위 값이 든 것",
        f"{sum(token in line for line in inner_lines)}개(훑은 프로세스 {len(inner_lines)}개)",
    )
    expected = sha(f"PGPASSWORD={token}\n".encode())
    env_lines = decode(inner_env.out).splitlines()
    say(f"컨테이너 안에서 환경에 PGPASSWORD 가 든 프로세스 {len(env_lines)}개(번호|명령줄|값):")
    matched = 0
    for line in env_lines:
        number, _, rest = line.partition("|")
        command, _, digest = rest.rpartition("|")
        same = digest.split()[:1] == [expected]
        matched += same
        # 값이 이 실행의 무작위 값과 같은 프로세스만 이 실행이 띄운 것이다. 그 밖의 프로세스는
        # 다른 세션의 것이라 명령줄을 찍지 않는다(명령줄에 접속 주소가 들어 있을 수 있다).
        if same:
            say(f"  {number}|{command}|무작위 값과 같다")
        else:
            say(f"  {number}|(이 실행의 프로세스가 아니라 명령줄을 찍지 않는다)|다른 값이다")
    note("컨테이너 안에서 환경의 PGPASSWORD 가 무작위 값과 같은 프로세스", f"{matched}개")


def try_connect(
    label: str,
    target: Target,
    container: str,
    db: str,
    *,
    host: str | None,
    secret: str | None,
    with_env: bool,
) -> int:
    """`select current_user` 를 쳐 보고 종료 코드를 낸다. `host` 가 없으면 `-h` 와 `-p` 를 빼
    유닉스 소켓으로 붙는다."""
    say(f"-- {label}")
    name = ["-e", "PGPASSWORD"] if with_env else []
    where = (
        ["-w", "-U", target.user, "-d", db] if host is None else conn_args(target, db, host=host)
    )
    ran = show(
        ["exec", "-i", *name, container, "psql", "-X", "-q", "-At", *where],
        stdin=b"select current_user;\n",
        secret=secret,
    )
    return ran.code


def stage_password(target: Target, container: str, db: str) -> None:
    head("6. 비밀번호를 docker exec -e PGPASSWORD 로 넘긴다(잴 것 4)")
    say("-- 서버가 어느 주소에서 비밀번호를 묻는지(pg_hba.conf 의 규칙)")
    say("  번호|종류|데이터베이스|사용자|주소|마스크|방법")
    for line in query(target, container, db, HBA_SQL).splitlines():
        say("  " + line)
    address = container_address(container)
    say(f"컨테이너의 주소(루프백이 아닌 것): {address}")

    say("-- 이름만 준 -e PGPASSWORD 가 호스트 프로세스의 환경에서 값을 가져오는지")
    hash_sh = 'printf %s "$PGPASSWORD" | sha256sum'
    for secret in ("sentinel", "real"):
        say("$ docker " + quote(["exec", "-i", "-e", "PGPASSWORD", container, "sh", "-c", hash_sh]))
        say(f"  호스트 환경의 PGPASSWORD: {SECRET_NAMES[secret]}")
        ran = docker(
            ["exec", "-i", "-e", "PGPASSWORD", container, "sh", "-c", hash_sh], secret=secret
        )
        same = decode(ran.out).split()[:1] == [sha(SECRETS[secret].encode())]
        say(f"  종료 코드 {ran.code}, {ran.ms:.0f}ms (표준 출력은 찍지 않는다)")
        note(
            f"컨테이너 안의 PGPASSWORD 의 sha256 이 호스트의 값과 같은가({SECRET_NAMES[secret]})",
            same,
        )
    set_sh = 'echo "set=${PGPASSWORD+yes}"'
    show(["exec", "-i", "-e", "PGPASSWORD", container, "sh", "-c", set_sh])
    show(["exec", "-i", container, "sh", "-c", set_sh], secret="sentinel")

    stage_argv(target, container, db)

    say("-- 접속이 비밀번호에 따라 갈리는지(select current_user)")
    cases = (
        ("가. 컨테이너의 주소로, 진짜 비밀번호", address, "real", True),
        ("나. 컨테이너의 주소로, 틀린 값(무작위 값)", address, "sentinel", True),
        ("다. 컨테이너의 주소로, -e 없이", address, "real", False),
        ("라. 127.0.0.1 로, 진짜 비밀번호", LOOPBACK, "real", True),
        ("마. 127.0.0.1 로, 틀린 값(무작위 값)", LOOPBACK, "sentinel", True),
        ("바. 127.0.0.1 로, -e 없이", LOOPBACK, None, False),
        ("사. -h 와 -p 없이(유닉스 소켓), -e 없이", None, None, False),
    )
    codes = {
        label: try_connect(
            label, target, container, db, host=host, secret=secret, with_env=with_env
        )
        for label, host, secret, with_env in cases
    }
    for label, code in codes.items():
        note(f"psql 의 종료 코드({label})", code)

    say("-- 비밀번호를 묻는 주소로 pg_dump -Fc 를 뜬다(진짜 비밀번호)")
    ran = show(
        [
            "exec",
            "-i",
            "-e",
            "PGPASSWORD",
            container,
            "pg_dump",
            "-Fc",
            *conn_args(target, db, host=address),
        ],
        secret="real",
        stdout="size",
    )
    note(
        "컨테이너의 주소로 뜬 pg_dump 의 종료 코드와 받은 바이트",
        f"{ran.code}, {len(ran.out)}바이트",
    )

    say("-- 접속 정보를 넘기는 꼴")
    say("지금까지의 pg_dump 와 psql 은 모두 -h, -p, -U, -d 낱 인자로 붙었다(위의 명령 줄들)")
    if target.host_port != target.inner_port:
        ran = show(
            [
                "exec",
                "-i",
                "-e",
                "PGPASSWORD",
                container,
                "pg_dump",
                "-Fc",
                *conn_args(target, db, port=target.host_port),
            ],
            secret="real",
            stdout="size",
        )
        note(
            f"컨테이너 안에서 호스트의 포트({target.host_port})를 그대로 준 pg_dump 의 종료 코드",
            ran.code,
        )
    uri = f"postgresql://{target.user}@{LOOPBACK}:{target.inner_port}/{db}"
    ran = show(
        ["exec", "-i", "-e", "PGPASSWORD", container, "pg_dump", "-Fc", "-w", "-d", uri],
        secret="real",
        stdout="size",
    )
    note(
        "비밀번호를 뺀 접속 주소(URI)를 -d 로 준 pg_dump 의 종료 코드와 받은 바이트",
        f"{ran.code}, {len(ran.out)}바이트",
    )


# ------------------------------ 7 ------------------------------
def sample(
    label: str,
    args: list[str],
    *,
    count: int,
    secret: str | None = None,
    cwd: Path | None = None,
) -> None:
    say("$ docker " + quote(args) + f"  ({count}번)")
    runs = [docker(args, secret=secret, cwd=cwd) for _ in range(count)]
    times = [ran.ms for ran in runs]
    say("  밀리초: " + " ".join(f"{ms:.0f}" for ms in times))
    say(f"  종료 코드: {sorted({ran.code for ran in runs})}")
    note(
        f"{label}({count}번)",
        f"가운데값 {statistics.median(times):.0f}ms,"
        f" 가장 짧은 것 {min(times):.0f}ms, 가장 긴 것 {max(times):.0f}ms",
    )


def stage_timing(target: Target, container: str, db: str) -> None:
    head("7. docker exec 한 번에 드는 시간(잴 것 5)")
    say("시간은 호스트의 파이썬이 docker 프로세스를 띄운 때부터 출력을 다 받고 끝날 때까지다")
    sample("docker exec -i <컨테이너> true", ["exec", "-i", container, "true"], count=TIMING_COUNT)
    sample(
        "docker exec -i -e PGPASSWORD <컨테이너> pg_dump --version",
        ["exec", "-i", "-e", "PGPASSWORD", container, "pg_dump", "--version"],
        count=TIMING_COUNT,
        secret="real",
    )
    sample(
        "docker exec -i -e PGPASSWORD <컨테이너> psql … -c 'select 1'",
        psql_args(target, container, db, "-c", "select 1"),
        count=TIMING_COUNT,
        secret="real",
    )
    say("-- 컨테이너를 찾는 명령(시험 세션에서 한 번이면 된다)")
    sample(
        f"docker compose -f {COMPOSE_NAME} ps -q {SERVICE}",
        ["compose", "-f", COMPOSE_NAME, "ps", "-q", SERVICE],
        count=LOOKUP_COUNT,
        cwd=ROOT,
    )
    sample(
        "docker ps -q --filter publish=<호스트 포트>",
        ["ps", "-q", "--no-trunc", "--filter", f"publish={target.host_port}"],
        count=LOOKUP_COUNT,
    )


# ------------------------------ 8 ------------------------------
def stage_truncated(container: str, dump: bytes, sql: bytes) -> None:
    head("8. 끝을 뗀 덤프를 pg_restore 에 넣는다(잴 것 6)")
    cases = (
        ("온전한 덤프", dump),
        ("끝 40바이트를 뗀 덤프", dump[:-40]),
        ("앞 절반만 남긴 덤프", dump[: len(dump) // 2]),
    )
    for label, data in cases:
        say(f"-- {label}({len(data)}바이트)를 pg_restore -f /dev/null 에")
        ran = show(["exec", "-i", container, "pg_restore", "-f", "/dev/null"], stdin=data)
        note(f"pg_restore -f /dev/null 의 종료 코드({label})", ran.code)
    say("-- 끝 40바이트를 뗀 덤프를 pg_restore -f - 에(잴 것 3 의 길)")
    ran = show(["exec", "-i", container, "pg_restore", "-f", "-"], stdin=dump[:-40], stdout="size")
    note(
        "pg_restore -f - 의 종료 코드와 그때까지 낸 SQL(끝 40바이트를 뗀 덤프)",
        f"{ran.code}, {len(ran.out)}바이트(온전한 덤프의 SQL 은 {len(sql)}바이트)",
    )


# ------------------------------ 9 ------------------------------
def stage_cleanup(target: Target, container: str, db: str) -> None:
    head("9. 치우기")
    if not container:
        say("컨테이너를 찾지 못해 치울 것이 없다")
        return
    show(["exec", "-i", container, "rm", "-f", f"/tmp/{db}.dump", f"/tmp/{db}.up"])
    show(
        psql_args(target, container, target.admin_db),
        stdin=f"DROP DATABASE IF EXISTS {db} WITH (FORCE);\n".encode(),
        secret="real",
    )
    left = query(
        target,
        container,
        target.admin_db,
        f"SELECT count(*) FROM pg_database WHERE datname = '{db}'",
    )
    note("치운 뒤 남은 프로브의 데이터베이스", f"{left}개")
    listing = docker(["exec", "-i", container, "ls", "-A", "/tmp"])
    files = [name for name in decode(listing.out).split() if db in name]
    note("치운 뒤 컨테이너의 /tmp 에 남은 프로브의 파일", f"{len(files)}개")
    say("-- 컨테이너(상태|시작한 때). 시작한 때가 2 의 것과 같으면 다시 띄우지 않은 것이다")
    show(["inspect", "--format", "{{.State.Status}}|{{.State.StartedAt}}", container])


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    out: Path = parser.parse_args().out
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    target = read_compose()
    SECRETS["real"] = target.password
    SECRETS["sentinel"] = secrets.token_hex(16)
    db = f"probe_{secrets.token_hex(6)}"
    container = ""
    finished = False
    try:
        stage_environment(target)
        container = stage_container(target)
        first = stage_seed(target, container, db)
        with tempfile.TemporaryDirectory(prefix="pg-tools-docker-exec-") as tmp:
            dump, sql = stage_dump(target, container, db, Path(tmp))
        stage_restore(target, container, db, sql, first)
        stage_again(target, container, db, dump, first)
        stage_password(target, container, db)
        stage_timing(target, container, db)
        stage_truncated(container, dump, sql)
        finished = True
    finally:
        stage_cleanup(target, container, db)
        head("간추림")
        say(f"끝까지 돌았는가: {finished}")
        for label, value in SUMMARY.items():
            say(f"{label}: {value}")
        leaked = sum(SECRETS["sentinel"] in line for line in LINES)
        say(f"이 출력에서 무작위 값이 든 줄: {leaked}개")
        out.write_text("\n".join(LINES) + "\n", encoding="utf-8", newline="\n")
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
