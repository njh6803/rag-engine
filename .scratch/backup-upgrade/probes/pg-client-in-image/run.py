"""backup-upgrade 설계의 프로브. 서버·작업자 이미지에 PostgreSQL 18 의 pg_dump 와 pg_restore 를 넣는
두 방법을 작은 이미지로 지어 실제로 돌려 본다.

    uv run python .scratch/backup-upgrade/probes/pg-client-in-image/run.py [--out <출력 파일>]
    [--keep]

- 방법 가: 데이터베이스 이미지에서 실행 파일과 바탕 이미지에 없는 공유 라이브러리를 `COPY --from=`
  으로 옮겨 온다(같은 폴더 `Dockerfile` 의 `copy` 단계).
- 방법 나: 바탕 이미지의 Debian 저장소에서 `apt-get install postgresql-client` 로 깐다(`apt` 단계).
  PGDG 저장소를 더하는 길은 재지 않는다.

두 바탕 이미지는 `Dockerfile` 의 `ARG` 가 적은 digest 다. 배포가 고정한 것과 같다
(`deploy/images/Dockerfile` 의 `PYTHON_IMAGE`, `deploy/standalone/compose.yaml` 의 postgres 서비스).

찍는 것(출력의 머리글 차례)
1. 환경: 날짜, Docker 의 판, 두 이미지의 digest.
2. 두 이미지의 Debian 버전(`/etc/os-release`, `/etc/debian_version`)과 함께 쓰는 패키지의 판.
3. 이미지 셋을 짓는다. `baseline`(견줄 바탕), `copy`(방법 가), `apt`(방법 나).
4. 옮길 파일의 목록. 데이터베이스 이미지에서 두 실행 파일의 `ldd` 가 든 라이브러리마다 진짜 파일,
   크기, 패키지를 찍고 견줄 바탕에 있는지 본다. 없는 것의 목록이 `Dockerfile` 이 옮기는 목록과
   같은지 찍는다.
5. 방법 가의 이미지: 운영과 같은 조건에서 `--version` 과 `ldd`, 옮긴 파일의 모양과 sha256, 이미지의
   크기.
6. 방법 가의 왕복: 데이터베이스 이미지로 서버를 띄워 확장, 표, HNSW 색인, 행을 만들고 `pg_dump -Fc`
   로 뜬 뒤, 같은 서버에서 `DROP SCHEMA public CASCADE; CREATE SCHEMA public;` 을 하고 `pg_restore`
   로 되돌린다. 빈 새 서버(새 볼륨)에도 복원한다. 복원한 뒤의 상태를 처음 상태와 항목마다 견준다.
7. 방법 나: 그날 Debian 저장소가 보인 후보 버전, 깔린 `pg_dump` 의 판, 그 `pg_dump` 로 18 서버를
   뜨려 할 때의 메시지, 그 `pg_restore` 가 6 의 덤프 파일을 읽으려 할 때의 메시지.
8. 치우기와 남은 것.

운영과 같은 조건은 `--user 10001:10001 --read-only --tmpfs /tmp` 이고 쓰는 자리는 `/data` 에 붙인
볼륨 하나다. 그 조건이 실제로 걸렸는지는 5 가 사용자 번호와 루트에 쓰기가 막히는지로 본다. 걸리지
않았으면 종료 코드가 1 이다. 그 밖의 결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 판정은
README 가 한다.

`pg_restore` 와 `pg_dump` 가 낸 글은 `  err| ` 와 `  out| ` 뒤에 글자 그대로 찍는다. 표준 출력과
표준 오류를 따로 받으므로 둘 사이의 차례는 남지 않는다.

필요한 것: Docker Engine. 바깥 네트워크는 두 바탕 이미지와 Dockerfile 문법 이미지를 받을 때, 그리고
`baseline` 과 `apt` 단계가 Debian 저장소에서 패키지를 받을 때 쓴다. 호스트 포트는 열지 않는다.

만드는 것의 이름은 모두 `bu-probe-` 로 시작한다(컨테이너, 볼륨, 네트워크, 이미지). 시작할 때 같은
이름의 남은 것을 지우고, 끝나면 `--keep` 이 아닌 한 모두 지운다. 데이터베이스 비밀번호는 실행마다
새로 지어 환경 변수로만 넘기고 출력에 찍지 않는다.
"""

import argparse
import io
import os
import re
import secrets
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
DOCKERFILE: Final = HERE / "Dockerfile"
REPO: Final = "bu-probe-pgclient"
TARGETS: Final = ("baseline", "copy", "apt")
NETWORK: Final = "bu-probe-net"
SERVER: Final = "bu-probe-pg"
NEW_SERVER: Final = "bu-probe-pg-new"
CLIENT: Final = "bu-probe-client"
SERVER_VOLUME: Final = "bu-probe-pgdata"
NEW_SERVER_VOLUME: Final = "bu-probe-pgdata-new"
DATA_VOLUME: Final = "bu-probe-data"
PG_BIN: Final = "/usr/lib/postgresql/18/bin"
LIB_DIR: Final = "/usr/lib/x86_64-linux-gnu"
BINARIES: Final = ("pg_dump", "pg_restore")
# 운영과 같은 조건. 사용자는 deploy/images/Dockerfile 의 USER, 나머지는
# deploy/standalone/compose.yaml 의 read_only 와 tmpfs 다.
PROD: Final = ("--user", "10001:10001", "--read-only", "--tmpfs", "/tmp")
DUMP: Final = "/data/rag.dump"
# deploy/standalone/compose.yaml 의 postgres 서비스가 쓰는 건강 확인이다.
HEALTH_CMD: Final = "pg_isready -h 127.0.0.1 -U rag -d rag"
SHARED_PACKAGES: Final = ("libc6", "libssl3t64", "zlib1g", "libzstd1", "liblz4-1", "libxxhash0")
INDEX_VERSION: Final = "019a0000-0000-7000-8000-000000000001"
QUERY_VECTOR: Final = "[1,0.5,0.25,0,0,0.25,0.5,1]"

# 표 둘을 만든다. items 는 차원을 적은 칸과 그 칸의 HNSW 색인이다. chunks_like 는 제품의 모양을 흉내
# 낸 것이다. 제품은 차원을 적지 않은 vector 칸에 판마다 식 색인을 부분 색인으로 건다
# (src/rag_engine/adapters/postgres/vector_index.py 의 create_version_index).
# 벡터의 값은 sin 으로 지어 행마다 다르게 한다. 같은 벡터가 둘 있으면 가까운 이웃 질의에서 거리가
# 같은 행의 차례가 색인을 지을 때마다 달라져, 복원 전후를 견주지 못한다(둘째 실행에서 그랬다.
# README).
SEED_SQL: Final = f"""\
CREATE EXTENSION vector;
CREATE TABLE items (
    id bigint PRIMARY KEY,
    body text NOT NULL,
    embedding vector(8) NOT NULL
);
INSERT INTO items (id, body, embedding)
SELECT g, 'row ' || g,
       (SELECT array_agg(sin(g * 1.7 + d * 0.9 + g * d * 0.31)::real ORDER BY d)
          FROM generate_series(1, 8) AS d)::vector(8)
  FROM generate_series(1, 20) AS g;
CREATE INDEX items_embedding_hnsw ON items USING hnsw (embedding vector_cosine_ops);
CREATE TABLE chunks_like (
    id bigint PRIMARY KEY,
    index_version_id uuid NOT NULL,
    embedding vector NOT NULL
);
INSERT INTO chunks_like (id, index_version_id, embedding)
SELECT id, '{INDEX_VERSION}', embedding FROM items;
CREATE INDEX ix_chunks_like_hnsw ON chunks_like
    USING hnsw ((embedding::vector(8)) vector_cosine_ops)
    WHERE index_version_id = '{INDEX_VERSION}';
"""
DROP_SQL: Final = "DROP SCHEMA public CASCADE; CREATE SCHEMA public;\n"

# 가까운 이웃 셋의 id 와 거리(소수 여섯 자리)를 낸다. 거리를 함께 찍어 같은 거리의 행이 없는지
# 보인다.
_ITEMS_NEAR: Final = (
    f"SELECT id, round((embedding <=> '{QUERY_VECTOR}')::numeric, 6) FROM items"
    f" ORDER BY embedding <=> '{QUERY_VECTOR}' LIMIT 3"
)
_CHUNKS_NEAR: Final = (
    f"SELECT id, round((embedding::vector(8) <=> '{QUERY_VECTOR}')::numeric, 6) FROM chunks_like"
    f" WHERE index_version_id = '{INDEX_VERSION}'"
    f" ORDER BY embedding::vector(8) <=> '{QUERY_VECTOR}' LIMIT 3"
)
_CONTENT_MD5: Final = (
    "SELECT md5(string_agg(id || '|' || {extra} || '|' || embedding::text, ',' ORDER BY id))"
    " FROM {table}"
)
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
    ("items 의 행 수", "SELECT count(*) FROM items"),
    ("items 내용의 md5", _CONTENT_MD5.format(extra="body", table="items")),
    ("chunks_like 의 행 수", "SELECT count(*) FROM chunks_like"),
    (
        "chunks_like 내용의 md5",
        _CONTENT_MD5.format(extra="index_version_id", table="chunks_like"),
    ),
    (
        "색인(이름|정의)",
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY indexname",
    ),
    (
        "색인의 상태(이름|indisvalid|indisready)",
        "SELECT c.relname, i.indisvalid, i.indisready FROM pg_index i"
        " JOIN pg_class c ON c.oid = i.indexrelid"
        " WHERE c.relnamespace = 'public'::regnamespace ORDER BY c.relname",
    ),
    (
        "items 의 가까운 이웃 질의의 계획(순차 읽기를 끄고)",
        f"SET enable_seqscan = off; EXPLAIN (COSTS OFF) {_ITEMS_NEAR}",
    ),
    ("items 의 가까운 이웃 질의의 결과", f"SET enable_seqscan = off; {_ITEMS_NEAR}"),
    (
        "chunks_like 의 가까운 이웃 질의의 계획(순차 읽기를 끄고)",
        f"SET enable_seqscan = off; EXPLAIN (COSTS OFF) {_CHUNKS_NEAR}",
    ),
    ("chunks_like 의 가까운 이웃 질의의 결과", f"SET enable_seqscan = off; {_CHUNKS_NEAR}"),
    (
        "public 스키마(주인|권한|설명)",
        "SELECT nspowner::regrole, coalesce(nspacl::text, '(없음)'),"
        " coalesce(obj_description(oid, 'pg_namespace'), '(없음)')"
        " FROM pg_namespace WHERE nspname = 'public'",
    ),
)

# 이미지 안에서 경로마다 한 줄을 찍는다. 칸은 경로, 그 경로 자체의 종류, 링크를 따라간 진짜 파일,
# 바이트 수, sha256, 그 파일을 가진 패키지와 패키지의 판이다. 없는 경로는 둘째 칸이 - 다.
DESCRIBE_SH: Final = (
    'for p in "$@"; do'
    ' if [ ! -e "$p" ]; then echo "$p|-"; continue; fi;'
    ' r=$(readlink -f "$p");'
    ' pkg=$(dpkg -S "$r" 2>/dev/null | cut -d: -f1);'
    " ver=$(dpkg-query -W -f '${Version}' \"$pkg\" 2>/dev/null);"
    ' sum=$(sha256sum "$r" | cut -d" " -f1);'
    ' echo "$p|$(stat -c %F "$p")|$r|$(stat -c %s "$r")|$sum|$pkg|$ver";'
    " done"
)

LINES: Final[list[str]] = []


def say(text: str = "") -> None:
    print(text, flush=True)
    LINES.append(text)


def head(text: str) -> None:
    say()
    say(f"== {text}")


@dataclass(frozen=True)
class Ran:
    code: int
    out: str
    err: str


@dataclass(frozen=True)
class FileInfo:
    path: str
    kind: str
    real: str
    size: int
    sha256: str
    package: str
    version: str


def docker(
    args: list[str],
    *,
    stdin: str | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 1200,
) -> Ran:
    done = subprocess.run(
        ["docker", *args],
        input=stdin,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    return Ran(done.returncode, done.stdout, done.stderr)


def show(
    args: list[str],
    *,
    stdin: str | None = None,
    env: dict[str, str] | None = None,
    quiet: bool = False,
) -> Ran:
    """명령과 그 출력을 찍는다. `quiet` 이면 성공한 명령의 출력은 찍지 않는다(이미지를 짓는 긴
    출력)."""
    say("$ docker " + " ".join(shlex.quote(arg) for arg in args))
    if stdin is not None:
        for line in stdin.splitlines():
            say("  stdin| " + line)
    ran = docker(args, stdin=stdin, env=env)
    if not quiet or ran.code != 0:
        for line in ran.out.splitlines():
            say("  out| " + line)
        for line in ran.err.splitlines():
            say("  err| " + line)
    say(f"  종료 코드 {ran.code}")
    return ran


def must(ran: Ran, what: str) -> Ran:
    if ran.code != 0:
        raise SystemExit(f"{what} 이(가) 실패해 프로브를 멈춘다(종료 코드 {ran.code})")
    return ran


def dockerfile_arg(name: str) -> str:
    text = DOCKERFILE.read_text(encoding="utf-8")
    match = re.search(rf"^ARG {name}=(\S+)$", text, re.MULTILINE)
    if match is None:
        raise SystemExit(f"Dockerfile 에 ARG {name} 이 없다")
    return match.group(1)


def dockerfile_copied_libs() -> list[str]:
    """`copy` 단계가 옮기는 라이브러리의 이름. 마지막 줄(받는 폴더)은 역슬래시가 없어 들지
    않는다."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    stage = text.split("FROM baseline AS copy", 1)[1].split("FROM baseline AS apt", 1)[0]
    return sorted(re.findall(rf"^\s+{re.escape(LIB_DIR)}/(\S+) \\$", stage, re.MULTILINE))


def tag(target: str) -> str:
    return f"{REPO}:{target}"


def describe(
    image: str, paths: list[str], *, flags: tuple[str, ...] = ()
) -> dict[str, FileInfo | None]:
    ran = must(
        docker(
            ["run", "--rm", *flags, "--entrypoint", "sh", image, "-c", DESCRIBE_SH, "sh", *paths]
        ),
        f"{image} 안의 파일 읽기",
    )
    found: dict[str, FileInfo | None] = {}
    for line in ran.out.splitlines():
        cells = line.split("|")
        if len(cells) == 7:
            found[cells[0]] = FileInfo(
                cells[0], cells[1], cells[2], int(cells[3]), cells[4], cells[5], cells[6]
            )
        else:
            found[cells[0]] = None
    return found


def image_size(target: str) -> int:
    ran = must(
        docker(["image", "inspect", "--format", "{{.Size}}", tag(target)]), "이미지 크기 읽기"
    )
    return int(ran.out.strip())


def mib(size: int) -> str:
    return f"{size / 1024 / 1024:.2f}MiB"


# ------------------------------ 1, 2 ------------------------------
def stage_environment(python_image: str, postgres_image: str) -> None:
    head("1. 환경")
    say(f"잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
    show(
        [
            "version",
            "--format",
            "client {{.Client.Version}} / engine {{.Server.Version}}"
            " {{.Server.Os}}/{{.Server.Arch}}",
        ]
    )
    show(["info", "--format", "storage driver {{.Driver}}"])
    for image in (python_image, postgres_image):
        if docker(["image", "inspect", image]).code != 0:
            must(show(["pull", image], quiet=True), f"{image} 받기")
        show(["image", "inspect", "--format", "{{json .RepoDigests}} {{.Id}}", image])


def stage_debian(python_image: str, postgres_image: str) -> None:
    head("2. 두 이미지의 Debian 버전")
    script = (
        "cat /etc/os-release; echo debian_version=$(cat /etc/debian_version);"
        " dpkg-query -W -f '${Package} ${Version}\\n' " + " ".join(SHARED_PACKAGES)
    )
    for name, image in (("바탕 이미지", python_image), ("데이터베이스 이미지", postgres_image)):
        say(f"-- {name}")
        must(show(["run", "--rm", "--entrypoint", "sh", image, "-c", script]), f"{name} 읽기")


# ------------------------------ 3 ------------------------------
def stage_build() -> None:
    head("3. 이미지 셋을 짓는다")
    for target in TARGETS:
        start = time.monotonic()
        ran = show(
            ["build", "--target", target, "-t", tag(target), "-f", str(DOCKERFILE), str(HERE)],
            quiet=True,
        )
        must(ran, f"{target} 짓기")
        say(f"  걸린 시간 {time.monotonic() - start:.0f}초")


# ------------------------------ 4 ------------------------------
def stage_closure(postgres_image: str) -> list[str]:
    """옮겨야 하는 라이브러리의 이름(soname)을 낸다."""
    head("4. 옮길 파일의 목록")
    say("-- 데이터베이스 이미지에서 두 실행 파일의 ldd")
    script = "; ".join(f"echo [{name}]; ldd {PG_BIN}/{name}" for name in BINARIES)
    ran = must(show(["run", "--rm", "--entrypoint", "sh", postgres_image, "-c", script]), "ldd")
    needed: dict[str, str] = {}
    for line in ran.out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "=>":
            needed[parts[0]] = parts[2]

    say("-- 데이터베이스 이미지의 실행 파일(경로|종류|진짜 파일|바이트|sha256|패키지|패키지의 판)")
    wrappers = [f"/usr/bin/{name}" for name in BINARIES]
    reals = [f"{PG_BIN}/{name}" for name in BINARIES]
    for path, info in describe(postgres_image, [*wrappers, *reals]).items():
        say("  " + (path + "|없음" if info is None else "|".join(_cells(info))))

    say("-- ldd 가 든 라이브러리마다. 데이터베이스 이미지의 진짜 파일과, baseline 에 있는지")
    sonames = sorted(needed)
    paths = [f"{LIB_DIR}/{name}" for name in sonames]
    in_db = describe(postgres_image, paths)
    in_base = describe(tag("baseline"), paths)
    missing: list[str] = []
    for name, path in zip(sonames, paths, strict=True):
        source = in_db[path]
        if source is None:
            say(f"  {name}: 데이터베이스 이미지의 {LIB_DIR} 에 없다(ldd 는 {needed[name]})")
            continue
        base = in_base[path]
        if base is None:
            verdict = "바탕에 없다"
            missing.append(name)
        elif base.sha256 == source.sha256:
            verdict = f"바탕에 있다(같은 파일. {base.package} {base.version})"
        else:
            verdict = f"바탕에 있다(다른 파일. {base.package} {base.version})"
        say(
            f"  {name} -> {source.real} {source.size}바이트"
            f" {source.package} {source.version}: {verdict}"
        )
    in_dockerfile = dockerfile_copied_libs()
    say(f"바탕에 없는 라이브러리 {len(missing)}개: {' '.join(missing)}")
    say(f"Dockerfile 의 copy 단계가 옮기는 것 {len(in_dockerfile)}개: {' '.join(in_dockerfile)}")
    say(f"두 목록이 같은가: {sorted(missing) == in_dockerfile}")
    return missing


def _cells(info: FileInfo) -> list[str]:
    return [
        info.path,
        info.kind,
        info.real,
        str(info.size),
        info.sha256,
        info.package,
        info.version,
    ]


# ------------------------------ 5 ------------------------------
def stage_copy_image(postgres_image: str, libs: list[str]) -> bool:
    """운영과 같은 조건이 실제로 걸렸는지를 낸다."""
    head("5. 방법 가의 이미지")
    say("-- 운영과 같은 조건이 걸렸는지(사용자 번호, 루트에 쓰기)")
    marker = show(
        [
            "run",
            "--rm",
            "--name",
            CLIENT,
            *PROD,
            tag("copy"),
            "sh",
            "-c",
            "id -u; id -g; touch /usr/local/bin/probe-write; echo touch=$?",
        ]
    )
    marker_lines = marker.out.split()
    conditions_hold = marker_lines[:2] == ["10001", "10001"] and "touch=1" in marker_lines
    say(f"사용자 10001:10001 이고 루트에 쓰지 못하는가: {conditions_hold}")

    say("-- 실행 파일의 판과 ldd(운영과 같은 조건)")
    script = (
        "command -v pg_dump pg_restore; pg_dump --version; pg_restore --version;"
        " echo [pg_dump]; ldd /usr/local/bin/pg_dump;"
        " echo [pg_restore]; ldd /usr/local/bin/pg_restore"
    )
    ran = show(["run", "--rm", "--name", CLIENT, *PROD, tag("copy"), "sh", "-c", script])
    not_found = [line.strip() for line in ran.out.splitlines() if "not found" in line]
    say(f"ldd 가 찾지 못한 라이브러리 {len(not_found)}개: {not_found}")

    say("-- 옮긴 파일이 원본과 같은지(경로|종류|바이트|sha256|원본과 견준 것)")
    originals = describe(
        postgres_image,
        [*(f"{PG_BIN}/{name}" for name in BINARIES), *(f"{LIB_DIR}/{name}" for name in libs)],
    )
    copied = describe(
        tag("copy"),
        [*(f"/usr/local/bin/{name}" for name in BINARIES), *(f"{LIB_DIR}/{name}" for name in libs)],
    )
    total = 0
    for (source_path, source), (path, info) in zip(originals.items(), copied.items(), strict=True):
        if info is None or source is None:
            say(f"  {path}|없음(원본 {source_path})")
            continue
        total += info.size
        same = "원본과 같다" if info.sha256 == source.sha256 else "원본과 다르다"
        say(f"  {path}|{info.kind}|{info.size}|{info.sha256}|{same}({source.real})")
    say(f"옮긴 파일 {len(copied)}개의 바이트 합: {total}({mib(total)})")

    say("-- 이미지의 크기(docker image inspect 의 Size)")
    sizes = {target: image_size(target) for target in TARGETS}
    for target, size in sizes.items():
        say(f"  {tag(target)} {size}바이트({mib(size)})")
    for target in ("copy", "apt"):
        grown = sizes[target] - sizes["baseline"]
        say(f"  {target} - baseline = {grown}바이트({mib(grown)})")
    return conditions_hold


# ------------------------------ 6 ------------------------------
def start_server(name: str, volume: str, postgres_image: str, env: dict[str, str]) -> None:
    must(show(["volume", "create", volume], quiet=True), f"볼륨 {volume} 만들기")
    ran = show(
        [
            "run",
            "-d",
            "--name",
            name,
            "--network",
            NETWORK,
            "-e",
            "POSTGRES_USER=rag",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=rag",
            "-v",
            f"{volume}:/var/lib/postgresql",
            "--health-cmd",
            HEALTH_CMD,
            "--health-interval",
            "1s",
            "--health-timeout",
            "3s",
            "--health-retries",
            "30",
            postgres_image,
        ],
        env=env,
        quiet=True,
    )
    must(ran, f"{name} 띄우기")
    start = time.monotonic()
    while (
        docker(["inspect", "--format", "{{.State.Health.Status}}", name]).out.strip() != "healthy"
    ):
        if time.monotonic() - start > 180:
            raise SystemExit(f"{name} 이 180초 안에 healthy 가 되지 않았다")
        time.sleep(1)
    say(f"  {name} 이 healthy 가 되기까지 {time.monotonic() - start:.0f}초")


def server_psql(server: str, sql: str) -> Ran:
    """서버 컨테이너 안의 psql 로 친다. 명령의 출력과 알림을 그대로 찍는다."""
    return show(
        ["exec", "-i", server, "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "rag", "-d", "rag"],
        stdin=sql,
    )


def snapshot(server: str) -> dict[str, str]:
    taken: dict[str, str] = {}
    for label, sql in SNAPSHOT:
        ran = docker(
            [
                "exec",
                server,
                "psql",
                "-X",
                "-q",
                "-At",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "rag",
                "-d",
                "rag",
                "-c",
                sql,
            ]
        )
        taken[label] = ran.out.strip() if ran.code == 0 else "오류: " + ran.err.strip()
    return taken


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


def client(target: str, command: list[str], env: dict[str, str]) -> Ran:
    """클라이언트 이미지를 운영과 같은 조건으로 돌린다. 쓰는 자리는 /data 에 붙인 볼륨 하나다."""
    return show(
        [
            "run",
            "--rm",
            "--name",
            CLIENT,
            "--network",
            NETWORK,
            *PROD,
            "-v",
            f"{DATA_VOLUME}:/data",
            "-e",
            "PGPASSWORD",
            tag(target),
            *command,
        ],
        env=env,
    )


def stage_roundtrip(postgres_image: str, env: dict[str, str]) -> dict[str, str]:
    head("6. 방법 가의 왕복")
    must(show(["network", "create", NETWORK], quiet=True), "네트워크 만들기")
    must(show(["volume", "create", DATA_VOLUME], quiet=True), "볼륨 만들기")
    say("-- 서버를 띄우고 확장, 표, 색인, 행을 만든다")
    start_server(SERVER, SERVER_VOLUME, postgres_image, env)
    must(server_psql(SERVER, SEED_SQL), "처음 상태 만들기")
    first = snapshot(SERVER)
    say_snapshot("처음 상태", first)

    say("-- 클라이언트 이미지에서 pg_dump -Fc 로 뜬다")
    dump = client(
        "copy", ["pg_dump", "-Fc", "-h", SERVER, "-U", "rag", "-d", "rag", "-f", DUMP], env
    )
    client("copy", ["sh", "-c", f"ls -ln /data; pg_restore --list {DUMP}"], env)

    say("-- 같은 서버에서 public 스키마를 지우고 다시 만든다")
    server_psql(SERVER, DROP_SQL)
    say_snapshot("지운 뒤의 상태", snapshot(SERVER), first)
    say("-- 같은 서버에 pg_restore 로 되돌린다")
    same = client("copy", ["pg_restore", "-h", SERVER, "-U", "rag", "-d", "rag", DUMP], env)
    same_changed = say_snapshot("같은 서버에 되돌린 뒤의 상태", snapshot(SERVER), first)

    say("-- 빈 새 서버(새 볼륨)를 띄워 pg_restore 로 복원한다")
    start_server(NEW_SERVER, NEW_SERVER_VOLUME, postgres_image, env)
    say_snapshot("새 서버의 복원 전 상태", snapshot(NEW_SERVER), first)
    new = client("copy", ["pg_restore", "-h", NEW_SERVER, "-U", "rag", "-d", "rag", DUMP], env)
    new_changed = say_snapshot("새 서버에 복원한 뒤의 상태", snapshot(NEW_SERVER), first)
    return {
        "방법 가 pg_dump 의 종료 코드": str(dump.code),
        "방법 가 같은 서버 pg_restore 의 종료 코드": str(same.code),
        "방법 가 같은 서버에 되돌린 뒤 처음과 다른 항목": ", ".join(same_changed) or "없음",
        "방법 가 새 서버 pg_restore 의 종료 코드": str(new.code),
        "방법 가 새 서버에 복원한 뒤 처음과 다른 항목": ", ".join(new_changed) or "없음",
    }


# ------------------------------ 7 ------------------------------
def stage_apt(env: dict[str, str]) -> dict[str, str]:
    head("7. 방법 나")
    say("-- 지은 날 Debian 저장소가 보인 후보(apt-cache policy 와 이름 검색)")
    show(
        [
            "run",
            "--rm",
            "--name",
            CLIENT,
            *PROD,
            tag("apt"),
            "sh",
            "-c",
            "cat /apt-policy.txt; echo [search]; cat /apt-search.txt",
        ]
    )
    say("-- 깔린 것")
    script = "readlink -f /usr/bin/pg_dump; pg_dump --version; pg_restore --version"
    show(["run", "--rm", "--name", CLIENT, *PROD, tag("apt"), "sh", "-c", script])
    packages = "dpkg-query -W -f '${Package} ${Version} ${Installed-Size}KiB\\n'"
    listed = {
        target: must(
            docker(["run", "--rm", "--name", CLIENT, *PROD, tag(target), "sh", "-c", packages]),
            f"{target} 의 패키지 목록 읽기",
        ).out.splitlines()
        for target in ("baseline", "apt")
    }
    added = sorted(set(listed["apt"]) - set(listed["baseline"]))
    kib = sum(int(line.split()[2].removesuffix("KiB")) for line in added)
    say(f"$ {packages} 를 baseline 과 apt 에서 쳐 견준 것")
    say(f"baseline 에 없던 패키지 {len(added)}개(Installed-Size 의 합 {kib}KiB):")
    for line in added:
        say("  " + line)

    say("-- 그 pg_dump 로 18 서버를 뜬다")
    target = "/data/rag-apt.dump"
    dump = client(
        "apt", ["pg_dump", "-Fc", "-h", SERVER, "-U", "rag", "-d", "rag", "-f", target], env
    )
    say("-- 그 pg_restore 로 방법 가가 뜬 덤프 파일을 읽는다")
    listing = client("apt", ["pg_restore", "--list", DUMP], env)
    return {
        "방법 나 pg_dump 의 종료 코드": str(dump.code),
        "방법 나 pg_restore --list 의 종료 코드": str(listing.code),
    }


# ------------------------------ 8 ------------------------------
def remove_everything() -> None:
    docker(["rm", "-f", "-v", SERVER, NEW_SERVER, CLIENT])
    docker(["volume", "rm", "-f", SERVER_VOLUME, NEW_SERVER_VOLUME, DATA_VOLUME])
    docker(["network", "rm", NETWORK])
    docker(["image", "rm", "-f", *(tag(target) for target in TARGETS)])


def stage_cleanup(*, keep: bool) -> None:
    head("8. 치우기")
    if keep:
        say("--keep 이라 지우지 않았다")
    else:
        remove_everything()
    listings = (
        ("컨테이너", ["ps", "-a", "--filter", "name=bu-probe-", "--format", "{{.Names}}"]),
        ("볼륨", ["volume", "ls", "--filter", "name=bu-probe-", "--format", "{{.Name}}"]),
        ("네트워크", ["network", "ls", "--filter", "name=bu-probe-", "--format", "{{.Name}}"]),
        ("이미지", ["image", "ls", REPO, "--format", "{{.Repository}}:{{.Tag}}"]),
    )
    for name, args in listings:
        left = docker(args).out.split()
        say(f"남은 {name} {len(left)}개: {' '.join(left)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--keep", action="store_true", help="끝난 뒤 만든 것을 지우지 않는다")
    args = parser.parse_args()
    out: Path = args.out
    keep: bool = args.keep
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    python_image = dockerfile_arg("PYTHON_IMAGE")
    postgres_image = dockerfile_arg("POSTGRES_IMAGE")
    password = secrets.token_hex(16)
    env = {**os.environ, "POSTGRES_PASSWORD": password, "PGPASSWORD": password}
    summary: dict[str, str] = {}
    conditions_hold = False
    remove_everything()
    try:
        stage_environment(python_image, postgres_image)
        stage_debian(python_image, postgres_image)
        stage_build()
        libs = stage_closure(postgres_image)
        conditions_hold = stage_copy_image(postgres_image, libs)
        summary.update(stage_roundtrip(postgres_image, env))
        summary.update(stage_apt(env))
    finally:
        stage_cleanup(keep=keep)
        head("간추림")
        say(f"운영과 같은 조건이 걸렸는가: {conditions_hold}")
        for label, value in summary.items():
            say(f"{label}: {value}")
        out.write_text("\n".join(LINES) + "\n", encoding="utf-8", newline="\n")
    return 0 if conditions_hold else 1


if __name__ == "__main__":
    sys.exit(main())
