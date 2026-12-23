"""db-source 설계의 프로브. SQL 원천이 쓸 파이썬 드라이버의 길 여섯을 진짜 데이터베이스에 붙여 잰다.

    uv run python .scratch/db-source/probes/sql-drivers/run.py [--server <서버>]... [--out <파일>]

이 스크립트는 컨테이너를 띄우고 치우는 쪽이고, 재는 일은 같은 폴더의 `probe.py` 가 컨테이너 안에서
한다. 제품이 리눅스 컨테이너에서 돌기 때문이다. 무엇을 재는지는 `probe.py` 의 독스트링에 있다.

차례
1. 환경: 날짜, Docker 의 판, 이미지마다 digest.
2. `Dockerfile` 로 드라이버를 깐 이미지를 짓고 층마다 크기를 찍는다.
3. 그 이미지에 깔린 꾸러미를 임시 폴더로 꺼내, 이 저장소의 pyright 가 `probe.py` 를 strict 로 보게
   한다. 꺼낸 꾸러미는 읽기만 하고 실행하지 않는다.
4. 데이터베이스 넷(PostgreSQL, MariaDB, SQL Server, Oracle)을 하나씩 띄우고, 거기에 붙는 대상을
   차례로 재고, 치운 뒤 다음으로 간다. 넷을 한꺼번에 띄우면 서로 디스크를 다퉈 Oracle 이 4분 안에
   뜨지 못했고, 잰 시간에 다른 서버의 부하가 섞인다. `odbc` 는 PostgreSQL 에, `sqlserver-odbc` 는
   SQL Server 에 붙는다. `--server` 를 주면 그 서버만 돈다.
5. 치우기.

필요한 것: Docker Engine, 메모리 3GB 쯤의 여유(SQL Server 와 Oracle 이 2GB 씩 쓴다). 데이터베이스
이미지를 먼저 받아 두어야 한다. 이 스크립트는 받지 않고 없으면 멈춘다. 바깥 네트워크는
`Dockerfile` 이 Debian 과 PyPI 에서 꾸러미를 받을 때만 쓴다. 호스트 포트는 열지 않는다. SQL Server
를 띄우면 Microsoft 의 사용 계약에 동의하는 것이다(`ACCEPT_EULA=Y`). 2026-12-23 에 사용자의 동의를
받고 돌렸다.

만드는 것의 이름은 모두 `dbs-probe-` 로 시작한다(컨테이너, 네트워크, 이미지). 시작할 때 같은 이름의
남은 것을 지우고, 끝나면 컨테이너와 그 볼륨, 네트워크, 지은 이미지를 지운다. 받아 둔 데이터베이스
이미지는 지우지 않는다. 비밀번호는 실행마다 새로 지어 환경 변수로만 넘기고 찍지 않는다.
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
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
CLIENT_IMAGE: Final = "dbs-probe-client"
NETWORK: Final = "dbs-probe-net"
# `probe.py` 가 import 하는 꾸러미와 그것이 기대는 것. 타입 검사에만 쓴다.
TYPED_PACKAGES: Final = ("sqlalchemy", "oracledb", "pyodbc.pyi", "typing_extensions.py")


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
        "dbs-probe-pg",
        "pgvector/pgvector:0.8.7-pg18-trixie",
        ("POSTGRES_PASSWORD",),
        ("POSTGRES_USER=probe", "POSTGRES_DB=probe"),
    ),
    Database(
        ("mariadb",),
        "dbs-probe-mariadb",
        "mariadb:lts",
        ("MARIADB_ROOT_PASSWORD", "MARIADB_PASSWORD"),
        ("MARIADB_USER=probe", "MARIADB_DATABASE=probe"),
    ),
    Database(
        ("sqlserver", "sqlserver-odbc"),
        "dbs-probe-mssql",
        "mcr.microsoft.com/mssql/server:2022-latest",
        ("MSSQL_SA_PASSWORD",),
        ("ACCEPT_EULA=Y", "MSSQL_MEMORY_LIMIT_MB=2048"),
    ),
    Database(
        ("oracle",),
        "dbs-probe-oracle",
        "gvenzl/oracle-free:slim",
        ("ORACLE_PASSWORD", "APP_USER_PASSWORD"),
        ("APP_USER=probe",),
    ),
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
    names += [f"{CLIENT_IMAGE}-{name}" for database in DATABASES for name in database.targets]
    docker("rm", "--force", "--volumes", *names)
    docker("network", "rm", NETWORK)
    if image:
        docker("image", "rm", CLIENT_IMAGE)


def python_image() -> str:
    text = (ROOT / "deploy/images/Dockerfile").read_text(encoding="utf-8")
    found = re.search(r"^ARG PYTHON_IMAGE=(\S+)$", text, re.MULTILINE)
    if found is None:
        raise SystemExit("deploy/images/Dockerfile 에 ARG PYTHON_IMAGE 가 없다")
    return found.group(1)


def show_environment(databases: list[Database]) -> None:
    say("# 환경")
    say(f"- 잰 때: {datetime.now(UTC).astimezone().strftime('%Y-%m-%d %H:%M %z')}")
    versions = must(
        docker("version", "--format", "클라이언트 {{.Client.Version}}, 엔진 {{.Server.Version}}"),
        "docker version",
    )
    say(f"- Docker: {versions}")
    say(f"- 바탕 이미지: {python_image()}")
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
    argument = f"PYTHON_IMAGE={python_image()}"
    must(
        docker("build", "--quiet", "--build-arg", argument, "--tag", CLIENT_IMAGE, str(HERE)),
        "이미지 짓기",
    )
    history = must(
        docker("history", "--no-trunc", "--format", "{{.Size}}\t{{.CreatedBy}}", CLIENT_IMAGE),
        "이미지의 층 읽기",
    )
    for line in history.splitlines():
        size, _, command = line.partition("\t")
        for what in ("unixodbc", "sqlalchemy", "PyMySQL"):
            if what in command:
                say(f"- 층 하나의 크기 {size}: {' '.join(command.split())[:170]}")
                break
    say(f"(이미지를 짓는 데 {time.monotonic() - started:.0f}초)")


def check_types() -> None:
    """깔린 꾸러미의 타입 정보로 `probe.py` 를 본다. 제품의 타입 검사와 같은 strict 다."""
    say()
    say("# 타입 검사(pyright strict)")
    created = must(docker("create", CLIENT_IMAGE), "꾸러미를 꺼낼 컨테이너 만들기")
    with tempfile.TemporaryDirectory(prefix="dbs-probe-", ignore_cleanup_errors=True) as folder:
        # 가상 환경 모양으로 두어 pyright 가 설치한 꾸러미로 보게 한다. `include` 는 상대 경로만
        # 받는다. 절대 경로를 적으면 폴더 전체, 곧 꾸러미까지 strict 로 검사한다.
        packages = Path(folder) / "venv/Lib/site-packages"
        packages.mkdir(parents=True)
        for name in TYPED_PACKAGES:
            source = f"{created}:/usr/local/lib/python3.12/site-packages/{name}"
            must(docker("cp", source, str(packages / name)), f"{name} 꺼내기")
        docker("rm", created)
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


def measure(target: str, password: str) -> str:
    done = docker(
        *("run", "--rm", "--name", f"{CLIENT_IMAGE}-{target}", "--network", NETWORK),
        *("--env", "PROBE_PASSWORD", CLIENT_IMAGE),
        *("python", "/probe.py", "measure", "--target", target),
        env={"PROBE_PASSWORD": password},
    )
    shown = done.stdout.strip()
    if done.returncode != 0:
        shown += f"\n멈췄다(종료 코드 {done.returncode}). {done.stderr.strip()[-1500:]}"
    return shown.replace(password, "(비밀번호)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    parser.add_argument("--server", action="append", choices=[d.targets[0] for d in DATABASES])
    arguments = parser.parse_args()
    chosen = [d for d in DATABASES if d.targets[0] in (arguments.server or [d.targets[0]])]
    # SQL Server 가 대문자, 소문자, 숫자를 모두 요구한다.
    password = f"Aa1{secrets.token_hex(12)}"
    clean(image=False)
    try:
        show_environment(chosen)
        build()
        check_types()
        must(docker("network", "create", NETWORK), "네트워크 만들기")
        for database in chosen:
            start(database, password)
            for target in database.targets:
                say()
                say(f"# {target}")
                for line in measure(target, password).splitlines():
                    say(line)
            docker("rm", "--force", "--volumes", database.container)
    finally:
        clean(image=True)
        arguments.out.write_text("\n".join(LINES) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
