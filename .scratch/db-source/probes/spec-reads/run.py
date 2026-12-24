"""db-source 명세의 프로브. 명세가 정할 것 가운데 진짜 데이터베이스에 붙여야 아는 것을 잰다.

    uv run python .scratch/db-source/probes/spec-reads/run.py [--with-sqlserver]
        [--server <서버>]... [--sections <절 글자>] [--out <파일>]

이 스크립트는 컨테이너를 띄우고 치우는 쪽이고, 재는 일은 같은 폴더의 `probe.py` 가 컨테이너 안에서
한다. 무엇을 재는지는 `probe.py` 의 독스트링에 있다. 짜임은 설계 때의 프로브(`../sql-drivers`)를
따랐다.

차례
1. 환경: 날짜, Docker 의 판과 기계, 이미지마다 digest.
2. 드라이버를 깐 이미지 셋을 짓는다. `Dockerfile` 은 제품과 같은 파이썬 바탕 이미지에 드라이버를
   깐다. `Dockerfile.odbc` 는 Ubuntu 24.04 에 ODBC 부품을 깐 것(`odbc`)과 드라이버 관리자만 깐 것
   (`bare`) 둘을 낸다. ODBC 로 붙는 대상만 여기서 돈다(까닭은 그 파일의 머리에 있다).
3. 이미지에 깔린 꾸러미를 임시 폴더로 꺼내, 이 저장소의 pyright 가 `probe.py` 를 strict 로 보게
   한다. 꺼낸 꾸러미는 읽기만 하고 실행하지 않는다.
4. 데이터베이스를 하나씩 띄우고, 거기에 붙는 대상을 차례로 재고, 치운 뒤 다음으로 간다. `odbc` 는
   PostgreSQL 에 붙는다. PostgreSQL 은 두 대상을 다 잰 뒤 서버 컨테이너 안에서 자체 서명 인증서를
   만들어 TLS 를 켜고, 암호화만 하는 접속(G)을 한 번 더 잰다. MariaDB, MySQL, SQL Server 는
   이미지가 뜰 때 스스로 만든 인증서를 그대로 쓴다. 그 뒤 PostgreSQL 을 띄워 둔 채로 ODBC 드라이버
   파일을 Docker 볼륨 하나에 넣고, 그 볼륨을 붙인 컨테이너에서 폴더로 등록한 드라이버(H)를 잰다.
5. 데이터베이스 없이 도는 `sockets`(소켓으로 흉내 낸 서버에 pymssql 로 붙는다)를 잰다.
6. 치우기.

`--server` 를 주면 그 서버만 돈다(`postgresql`, `mariadb`, `mysql`, `sqlserver`, `oracle`,
`sockets`). `--sections` 는 잴 절의 글자(`ABCDEFGHIJKLM` 가운데)다. 둘 다 프로브를 고칠 때 쓰는
것이고, 판정할 실행은 둘 다 주지 않고 `--with-sqlserver` 만 준 것이다.

SQL Server 는 기본으로 띄우지 않는다. `--with-sqlserver`(또는 `--server sqlserver`)를 주는 것이
Microsoft 의 사용 계약에 동의하는 것이다(`ACCEPT_EULA=Y`). 사용자가 2026-12-24 에 이 클라우드 세션의
컨테이너 안에서 SQL Server 의 시험용 이미지를 띄우는 데 동의했다. 범위는 그 세션의 컨테이너 안에서만
쓰고 측정이 끝나면 컨테이너와 볼륨을 지우는 것까지다. 다른 기계에서 돌리려면 그 기계의 주인이 다시
동의해야 한다.

필요한 것: Docker Engine, 메모리 3GB 쯤의 여유. 데이터베이스 이미지와 바탕 이미지 둘을 먼저 받아
두어야 한다. 이 스크립트는 받지 않고 없으면 멈춘다. 바깥 네트워크는 이미지를 지을 때 PyPI 와 Ubuntu
의 꾸러미 저장소에서 받는 데만 쓴다. PyPI 로 가는 길에서 TLS 를 다시 맺는 환경이면 환경 변수
`SSL_CERT_FILE` 이 가리키는 CA 묶음을 빌드 비밀로 넘긴다. 호스트 포트는 열지 않는다.

만드는 것의 이름은 모두 `dbs-spec-` 로 시작한다(컨테이너, 네트워크, 볼륨, 이미지). 시작할 때 같은
이름의 남은 것을 지우고, 끝나면 컨테이너와 그 볼륨, 네트워크, 지은 이미지를 지운다. 받아 둔
데이터베이스 이미지와 바탕 이미지는 지우지 않는다. 비밀번호는 실행마다 새로 지어 환경 변수로만
넘기고 찍지 않는다.
"""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
CLIENT_IMAGE: Final = "dbs-spec-client"
ODBC_IMAGE: Final = "dbs-spec-client-odbc"
BARE_IMAGE: Final = "dbs-spec-client-bare"
NETWORK: Final = "dbs-spec-net"
DRIVERS_VOLUME: Final = "dbs-spec-drivers"
DRIVERS_FOLDER: Final = "/opt/odbc-drivers"
UBUNTU_IMAGE: Final = (
    "ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09"
)
SECTIONS: Final = "ABCDEFGHIJKLM"
# `probe.py` 가 import 하는 꾸러미와 그것이 기대는 것. 타입 검사에만 쓴다. 이미지와 그 안의 경로다.
TYPED_PACKAGES: Final = (
    (CLIENT_IMAGE, "/usr/local/lib/python3.12/site-packages/sqlalchemy"),
    (CLIENT_IMAGE, "/usr/local/lib/python3.12/site-packages/pymssql"),
    (CLIENT_IMAGE, "/usr/local/lib/python3.12/site-packages/typing_extensions.py"),
    (ODBC_IMAGE, "/opt/venv/lib/python3.12/site-packages/pyodbc.pyi"),
)
# 이미지 안의 운영 체제와 파이썬, ODBC 부품의 판을 찍는 셸 글. 없는 꾸러미는 줄이 나오지 않는다.
SHOW_VERSIONS: Final = (
    '. /etc/os-release; echo "운영 체제 $PRETTY_NAME"; python --version;'
    " dpkg-query --show --showformat '${Package} ${Version}\\n'"
    " odbc-postgresql unixodbc libodbc2 libpq5 2>/dev/null; true"
)
# PostgreSQL 컨테이너 안에서 자체 서명 인증서를 만들고 TLS 를 켠다. 설정을 다시 읽힐 뿐 서버를
# 다시 띄우지 않는다.
ENABLE_POSTGRESQL_TLS: Final = (
    'openssl req -new -x509 -days 2 -nodes -subj "/CN=dbs-spec-pg"'
    ' -keyout "$PGDATA/server.key" -out "$PGDATA/server.crt" 2>/dev/null'
    ' && chmod 600 "$PGDATA/server.key"'
    " && psql --username probe --dbname probe --quiet --tuples-only"
    ' --command "ALTER SYSTEM SET ssl = on" --command "SELECT pg_reload_conf()" >/dev/null'
    ' && openssl x509 -in "$PGDATA/server.crt" -noout -subject -issuer'
)
_MOUNT: Final = f"{DRIVERS_VOLUME}:{DRIVERS_FOLDER}"
_SYSINI: Final = ("--env", f"ODBCSYSINI={DRIVERS_FOLDER}")
_LOCKED: Final = ("--volume", f"{_MOUNT}:ro", "--read-only", *_SYSINI)
# 폴더로 등록한 드라이버(H)를 재는 컨테이너들. 머리글, 이미지, `docker run` 에 더하는 인자, 프로브의
# `--part` 다.
FOLDER_RUNS: Final = (
    (
        "ODBC 부품을 apt 로 깐 이미지에 폴더를 읽고 쓰게 붙였을 때",
        ODBC_IMAGE,
        ("--volume", _MOUNT, *_SYSINI),
        "main",
    ),
    (
        "같은 이미지에 폴더를 읽기 전용으로 붙이고(:ro) 컨테이너의 파일 시스템도 읽기 전용일 때"
        "(--read-only)",
        ODBC_IMAGE,
        _LOCKED,
        "main",
    ),
    (
        "PostgreSQL 의 ODBC 드라이버와 libpq 를 깔지 않은 이미지에 폴더를 읽기 전용으로 붙였을 때",
        BARE_IMAGE,
        _LOCKED,
        "load",
    ),
    (
        f"같은 이미지에 환경 변수 LD_LIBRARY_PATH={DRIVERS_FOLDER}/lib 를 더했을 때",
        BARE_IMAGE,
        (*_LOCKED, "--env", f"LD_LIBRARY_PATH={DRIVERS_FOLDER}/lib"),
        "load",
    ),
)


@dataclass(frozen=True, slots=True)
class Database:
    """`targets` 는 이 서버에 붙는 대상이고 첫째가 표를 짓는다. `secret_names` 는 비밀번호를 넘길
    환경 변수의 이름, `settings` 는 그 밖의 환경 변수다."""

    targets: tuple[str, ...]
    container: str
    image: str
    secret_names: tuple[str, ...]
    settings: tuple[str, ...] = ()


DATABASES: Final = (
    Database(
        ("postgresql", "odbc"),
        "dbs-spec-pg",
        "pgvector/pgvector:0.8.7-pg18-trixie",
        ("POSTGRES_PASSWORD",),
        ("POSTGRES_USER=probe", "POSTGRES_DB=probe"),
    ),
    Database(
        ("mariadb",),
        "dbs-spec-mariadb",
        "mariadb:lts",
        ("MARIADB_ROOT_PASSWORD", "MARIADB_PASSWORD"),
        ("MARIADB_USER=probe", "MARIADB_DATABASE=probe"),
    ),
    Database(
        ("mysql",),
        "dbs-spec-mysql",
        "mysql:lts",
        ("MYSQL_ROOT_PASSWORD", "MYSQL_PASSWORD"),
        ("MYSQL_USER=probe", "MYSQL_DATABASE=probe"),
    ),
    Database(
        ("sqlserver",),
        "dbs-spec-mssql",
        "mcr.microsoft.com/mssql/server:2022-latest",
        ("MSSQL_SA_PASSWORD",),
        ("ACCEPT_EULA=Y", "MSSQL_MEMORY_LIMIT_MB=2048"),
    ),
    Database(
        ("oracle",),
        "dbs-spec-oracle",
        "gvenzl/oracle-free:slim",
        ("ORACLE_PASSWORD", "APP_USER_PASSWORD"),
        ("APP_USER=probe",),
    ),
)
SERVERS: Final = (*(database.targets[0] for database in DATABASES), "sockets")
TARGETS: Final = (
    *(name for database in DATABASES for name in database.targets),
    *("odbc-folder", "sockets"),
)

LINES: Final[list[str]] = []


def say(text: str = "") -> None:
    print(text, flush=True)
    LINES.append(text)


def docker(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        env=None if env is None else os.environ | env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def must(done: subprocess.CompletedProcess[str], what: str) -> str:
    if done.returncode != 0:
        raise SystemExit(f"{what} 이(가) 실패했다: {done.stderr.strip()[-1500:]}")
    return done.stdout.strip()


def clean(*, image: bool) -> None:
    names = [database.container for database in DATABASES]
    names += [f"{CLIENT_IMAGE}-{name}" for name in TARGETS]
    docker("rm", "--force", "--volumes", *names)
    docker("volume", "rm", DRIVERS_VOLUME)
    docker("network", "rm", NETWORK)
    if image:
        docker("image", "rm", CLIENT_IMAGE, ODBC_IMAGE, BARE_IMAGE)


def python_image() -> str:
    text = (ROOT / "deploy/images/Dockerfile").read_text(encoding="utf-8")
    found = re.search(r"^ARG PYTHON_IMAGE=(\S+)$", text, re.MULTILINE)
    if found is None:
        raise SystemExit("deploy/images/Dockerfile 에 ARG PYTHON_IMAGE 가 없다")
    return found.group(1)


def show_environment(databases: list[Database], servers: list[str], sections: str) -> None:
    say("# 환경")
    say(f"- 잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
    say(f"- 고른 서버: {', '.join(servers)}. 고른 절: {sections}")
    versions = must(
        docker("version", "--format", "클라이언트 {{.Client.Version}}, 엔진 {{.Server.Version}}"),
        "docker version",
    )
    say(f"- Docker: {versions}")
    shape = "{{.OperatingSystem}}, 커널 {{.KernelVersion}}, CPU {{.NCPU}}개"
    shape += ", 메모리 {{.MemTotal}}바이트"
    say(f"- Docker 가 도는 기계: {must(docker('info', '--format', shape), 'docker info')}")
    say(f"- 바탕 이미지: {python_image()}")
    say(f"- ODBC 로 붙는 대상의 바탕 이미지: {UBUNTU_IMAGE}")
    for database in databases:
        digest = must(
            docker("image", "inspect", database.image, "--format", "{{index .RepoDigests 0}}"),
            f"{database.image} 확인(먼저 받아 두어야 한다)",
        )
        say(f"- {database.image}: {digest}")


def build() -> None:
    say()
    say("# 드라이버를 깐 이미지")
    started = time.monotonic()
    secret: list[str] = []
    bundle = os.environ.get("SSL_CERT_FILE", "")
    if bundle and Path(bundle).is_file():
        secret = ["--secret", f"id=ca,src={bundle}"]
    ubuntu = f"UBUNTU_IMAGE={UBUNTU_IMAGE}"
    images = (
        (CLIENT_IMAGE, "Dockerfile", f"PYTHON_IMAGE={python_image()}", ()),
        (ODBC_IMAGE, "Dockerfile.odbc", ubuntu, ("--target", "odbc")),
        (BARE_IMAGE, "Dockerfile.odbc", ubuntu, ("--target", "bare")),
    )
    for tag, file, argument, stage in images:
        must(
            docker(
                *("build", "--quiet", "--file", str(HERE / file), "--build-arg", argument),
                *(*stage, *secret, "--tag", tag, str(HERE)),
            ),
            f"이미지 짓기({file})",
        )
        shown = must(docker("run", "--rm", tag, "sh", "-c", SHOW_VERSIONS), "이미지의 판 읽기")
        say(f"- {tag}({' '.join((file, *stage))}): {', '.join(shown.splitlines())}")
    say(f"(이미지 셋을 짓는 데 {time.monotonic() - started:.0f}초)")


def take_packages(packages: Path) -> None:
    """두 이미지에서 타입 정보가 든 꾸러미를 꺼낸다. 만든 컨테이너는 꺼내다 멈춰도 지운다."""
    for image in (CLIENT_IMAGE, ODBC_IMAGE):
        created = must(docker("create", image), "꾸러미를 꺼낼 컨테이너 만들기")
        try:
            for source in (path for owner, path in TYPED_PACKAGES if owner == image):
                name = source.rsplit("/", 1)[1]
                must(docker("cp", f"{created}:{source}", str(packages / name)), f"{name} 꺼내기")
        finally:
            docker("rm", created)


def check_types() -> None:
    """깔린 꾸러미의 타입 정보로 `probe.py` 를 본다. 제품의 타입 검사와 같은 strict 다."""
    say()
    say("# 타입 검사(pyright strict)")
    with tempfile.TemporaryDirectory(prefix="dbs-spec-", ignore_cleanup_errors=True) as folder:
        # 가상 환경 모양으로 두어 pyright 가 설치한 꾸러미로 보게 한다. `include` 는 상대 경로만
        # 받는다. 절대 경로를 적으면 폴더 전체, 곧 꾸러미까지 strict 로 검사한다.
        packages = Path(folder) / "venv/Lib/site-packages"
        packages.mkdir(parents=True)
        take_packages(packages)
        shutil.copy(HERE / "probe.py", folder)
        config = Path(folder) / "pyrightconfig.json"
        settings = {
            "include": ["probe.py"],
            "venvPath": folder,
            "venv": "venv",
            "pythonVersion": "3.12",
            "pythonPlatform": "Linux",
            "typeCheckingMode": "strict",
        }
        config.write_text(json.dumps(settings), encoding="utf-8")
        done = subprocess.run(
            ["uv", "run", "pyright", "--project", str(config)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    for line in done.stdout.strip().splitlines():
        say(f"  {re.sub(re.escape(folder + os.sep), '', line, flags=re.IGNORECASE)}")
    say(f"- 종료 코드 {done.returncode}")


def start(database: Database, password: str) -> None:
    flags: list[str] = []
    for setting in (*database.settings, *database.secret_names):
        flags += ["--env", setting]
    must(
        docker(
            *("run", "--detach", "--name", database.container, "--network", NETWORK),
            *flags,
            database.image,
            env=dict.fromkeys(database.secret_names, password),
        ),
        f"{database.container} 띄우기",
    )


def probe(
    image: str, name: str, command: Sequence[str], password: str, flags: Sequence[str] = ()
) -> None:
    """이미지 하나에서 `probe.py` 를 돌리고 그 출력을 옮긴다. 비밀번호는 가린다."""
    done = docker(
        *("run", "--rm", "--name", f"{CLIENT_IMAGE}-{name}", "--network", NETWORK),
        *("--env", "PROBE_PASSWORD", *flags, image, "python", "/probe.py", *command),
        env={"PROBE_PASSWORD": password},
    )
    shown = done.stdout.strip()
    if done.returncode != 0:
        shown += f"\n멈췄다(종료 코드 {done.returncode}). {done.stderr.strip()[-1500:]}"
    for line in shown.replace(password, "(비밀번호)").splitlines():
        say(line)


def measure(target: str, password: str, sections: str, part: str = "main") -> None:
    image = ODBC_IMAGE if target == "odbc" else CLIENT_IMAGE
    command = ("measure", "--target", target, "--part", part, "--sections", sections)
    probe(image, target, command, password)


def enable_postgresql_tls(container: str) -> None:
    say()
    say("# PostgreSQL 에 TLS 켜기(run.py 가 서버 컨테이너 안에서 한다)")
    command = ("exec", "--user", "postgres", container, "sh", "-c")
    shown = must(docker(*command, ENABLE_POSTGRESQL_TLS), "PostgreSQL 에 TLS 켜기")
    say(f"- openssl 로 만든 인증서: {', '.join(shown.splitlines())}")
    state = ""
    for _ in range(20):
        state = must(docker(*command, "psql -U probe -d probe -Atc 'SHOW ssl'"), "ssl 설정 읽기")
        if state == "on":
            break
        time.sleep(0.5)
    say(f"- ALTER SYSTEM SET ssl = on 과 pg_reload_conf() 뒤의 SHOW ssl: {state}")


def measure_driver_folder(password: str) -> None:
    """ODBC 드라이버 파일을 볼륨 하나에 넣고, 그 볼륨을 폴더로 붙인 컨테이너들에서 잰다."""
    must(docker("volume", "create", DRIVERS_VOLUME), "볼륨 만들기")
    say()
    say(f"# odbc-folder(드라이버 파일을 폴더 {DRIVERS_FOLDER} 에 넣기)")
    fill = ("fill-drivers", "--folder", DRIVERS_FOLDER)
    probe(ODBC_IMAGE, "odbc-folder", fill, password, ("--volume", _MOUNT))
    for title, image, flags, part in FOLDER_RUNS:
        say()
        say(f"# odbc-folder({title})")
        command = ("measure", "--target", "odbc-folder", "--part", part)
        probe(image, "odbc-folder", command, password, flags)


def run_database(database: Database, password: str, sections: str) -> None:
    start(database, password)
    try:
        for target in database.targets:
            say()
            say(f"# {target}")
            measure(target, password, sections)
        if database.targets[0] != "postgresql":
            return
        if "G" in sections:
            enable_postgresql_tls(database.container)
            for target in database.targets:
                say()
                say(f"# {target}(TLS 를 켠 뒤)")
                measure(target, password, sections, "tls")
        if "H" in sections:
            measure_driver_folder(password)
    finally:
        docker("rm", "--force", "--volumes", database.container)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--server", action="append", choices=SERVERS)
    parser.add_argument("--with-sqlserver", action="store_true")
    parser.add_argument("--sections", default=SECTIONS)
    arguments = parser.parse_args()
    servers: list[str] = arguments.server or [
        name for name in SERVERS if name != "sqlserver" or arguments.with_sqlserver
    ]
    chosen = [database for database in DATABASES if database.targets[0] in servers]
    # SQL Server 가 대문자, 소문자, 숫자를 모두 요구한다.
    password = f"Aa1{secrets.token_hex(12)}"
    clean(image=False)
    try:
        show_environment(chosen, servers, arguments.sections)
        build()
        check_types()
        must(docker("network", "create", NETWORK), "네트워크 만들기")
        for database in chosen:
            run_database(database, password, arguments.sections)
        if "sockets" in servers and "F" in arguments.sections:
            say()
            say("# sockets")
            measure("sockets", password, arguments.sections)
    finally:
        clean(image=True)
        arguments.out.write_text("\n".join(LINES) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
