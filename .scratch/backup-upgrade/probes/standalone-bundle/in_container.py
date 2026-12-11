"""서버 이미지의 컨테이너 안에서 도는 도우미. 같은 폴더의 run.py 가 이 파일의 글을 통째로
`python -c` 의 인자로 넘겨 부른다(컨테이너에 파일을 붙이지 않으려는 것이다).

    python -c <이 파일의 글> <하위 명령> [인자 ...]

제품이 지을 백업·복원 명령이 할 일을 흉내 낸다. 접속 정보는 컨테이너의 환경 변수 `RAG_DATABASE_URL`
에서 읽는다. 비밀번호는 자식 프로세스의 환경 변수 `PGPASSWORD` 로만 넘기고, 호스트·포트·계정·
데이터베이스는 낱 인자(`-h -p -U -d`)로 넘긴다. 비밀번호와 연결 문자열 전체는 찍지 않는다.

표준 라이브러리만 쓴다(`psycopg` 하위 명령만 이미지의 가상 환경에 든 psycopg 를 쓴다). 찍는 줄의
머리말은 ASCII 다. run.py 가 한국어 머리말을 붙여 다시 찍는다.

하위 명령
- `whoami`: 사용자 번호와, 루트 파일 시스템에 쓰기가 막히는지.
- `conninfo`: 접속 정보에서 비밀번호를 뺀 부분과 `RAG_DATA_DIR`.
- `versions`: 세 도구의 경로, `--version`, `ldd` 가 찾지 못한 라이브러리 수.
- `psycopg`: psycopg 가 쓰는 libpq 의 구현과 판, `select 1`.
- `query <SQL>`: `psql -X -q -At` 로 SQL 하나를 친다.
- `sha <경로>...`: 파일마다 소유, 모드, 크기, 읽을 수 있는지, sha256.
- `dump <경로>`: `pg_dump -Fc` 로 뜬다.
- `schema`: `pg_dump --schema-only` 의 글을 표준 출력으로 낸다. 실행마다 달라지는 `\\restrict` 와
  `\\unrestrict` 줄은 뺀다(뺀 줄 수는 표준 오류에 찍는다).
- `list <경로>`: `pg_restore --list`.
- `null <경로>`: `pg_restore -f /dev/null`.
- `truncate <원본> <대상> <바이트 수>`: 원본의 끝에서 그 바이트 수를 뗀 사본을 만든다.
- `garbage <대상>`: 덤프가 아닌 글 파일을 만든다.
- `restore <경로> [--no-guard] [--lock-timeout <값>] [--kill-after <줄 머리>]`: 아래 "복원".

복원
`pg_restore -f - <경로>` 가 낸 SQL 앞에 `PREFIX_SQL` 을 붙여 `psql --single-transaction -v
ON_ERROR_STOP=1` 의 표준 입력에 넣는다. 가드는 `pg_restore` 가 0 이 아닌 코드로 끝났을 때 흐름 끝에
`GUARD_SQL` 을 붙이는 것이다. `GUARD_SQL` 의 첫 줄 `\\.` 은 흐름이 COPY 의 데이터 한가운데서 끊겼을
때 COPY 를 닫아, 뒤의 실패하는 문장이 데이터 줄로 읽히지 않게 한다. COPY 가 아닌 자리에서는 `\\.`
자체가 psql 의 오류다. 어느 쪽이든 psql 이 0 이 아닌 코드로 끝나 트랜잭션이 되돌려지는지를 run.py 가
본다.

`--kill-after <줄 머리>` 는 `pg_restore` 가 그 글로 시작하는 줄을 낸 바로 뒤에 `pg_restore` 를
죽인다 (SIGKILL). 흐름이 고른 자리에서 끊기게 해, 가드의 `RAISE` 문까지 닿는 경우를 만들려는 것이다.
글 칸 하나뿐인 표 `alembic_version` 의 COPY 머리 뒤에서 끊으면 가드의 빈 줄이 오류 없는 데이터 한
줄이 되고 `\\.` 이 COPY 를 닫아 `RAISE` 문이 돈다.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import unquote, urlsplit

PREFIX_SQL = (
    "DROP SCHEMA public CASCADE;\n"
    "CREATE SCHEMA public;\n"
    "ALTER SCHEMA public OWNER TO pg_database_owner;\n"
    "GRANT USAGE ON SCHEMA public TO PUBLIC;\n"
    "COMMENT ON SCHEMA public IS 'standard public schema';\n"
)
GUARD_SQL = "\n\\.\nDO $$ BEGIN RAISE EXCEPTION 'probe guard: pg_restore exited nonzero'; END $$;\n"
TOOLS = ("pg_dump", "pg_restore", "psql")
# 복원 SQL 에서 이 글로 시작하는 줄을 찍는다. 확장과 스키마를 다시 만드는 문장이 있는지 보려는
# 것이다.
MARKS = (
    b"CREATE EXTENSION",
    b"COMMENT ON EXTENSION",
    b"CREATE SCHEMA",
    b"ALTER SCHEMA",
    b"COMMENT ON SCHEMA",
)
STDERR_LINES = 40
STDERR_WIDTH = 300


def connection() -> tuple[list[str], dict[str, str]]:
    """도구에 넘길 낱 인자와, `PGPASSWORD` 를 더한 환경."""
    url = urlsplit(os.environ["RAG_DATABASE_URL"])
    arguments = [
        "-h",
        url.hostname or "",
        "-p",
        str(url.port or 5432),
        "-U",
        unquote(url.username or ""),
        "-d",
        url.path.lstrip("/"),
    ]
    return arguments, {**os.environ, "PGPASSWORD": unquote(url.password or "")}


def show_stderr(name: str, text: str) -> None:
    lines = text.splitlines()
    for line in lines[:STDERR_LINES]:
        print(f"{name}_stderr| {line[:STDERR_WIDTH]}")
    if len(lines) > STDERR_LINES:
        print(f"{name}_stderr| ... ({len(lines) - STDERR_LINES} more lines)")


def whoami() -> int:
    print(f"uid={os.getuid()} gid={os.getgid()}")
    try:
        with open("/usr/local/bin/probe-write", "w", encoding="utf-8"):
            pass
    except OSError as error:
        print(f"root_write=fail {type(error).__name__}: {error.strerror}")
    else:
        print("root_write=ok")
    return 0


def conninfo() -> int:
    url = urlsplit(os.environ["RAG_DATABASE_URL"])
    print(
        f"RAG_DATABASE_URL: scheme={url.scheme} user={url.username} host={url.hostname}"
        f" port={url.port} dbname={url.path.lstrip('/')}"
        f" password=(not printed, {len(url.password or '')} chars)"
    )
    print(f"RAG_DATA_DIR={os.environ.get('RAG_DATA_DIR')}")
    return 0


def versions() -> int:
    for tool in TOOLS:
        path = shutil.which(tool)
        if path is None:
            print(f"{tool}: not found")
            continue
        version = subprocess.run([tool, "--version"], capture_output=True, text=True, check=False)
        linked = subprocess.run(["ldd", path], capture_output=True, text=True, check=False)
        missing = sum("not found" in line for line in linked.stdout.splitlines())
        print(f"{tool}: path={path} version={version.stdout.strip()} ldd_not_found={missing}")
    return 0


def psycopg_check() -> int:
    import psycopg

    print(f"psycopg={psycopg.__version__} impl={psycopg.pq.__impl__} libpq={psycopg.pq.version()}")
    with psycopg.connect(os.environ["RAG_DATABASE_URL"], connect_timeout=5) as connected:
        print(f"select_1={connected.execute('select 1').fetchone()}")
    return 0


def query(sql: str) -> int:
    arguments, env = connection()
    command = ["psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", *arguments, "-c", sql]
    return subprocess.run(command, env=env, check=False).returncode


def sha(paths: list[str]) -> int:
    for path in paths:
        try:
            status = os.stat(path)
        except OSError as error:
            print(f"{path}|missing {type(error).__name__}")
            continue
        head = f"{path}|owner={status.st_uid}:{status.st_gid}|mode={status.st_mode & 0o7777:o}"
        head += f"|size={status.st_size}"
        try:
            with open(path, "rb") as opened:
                digest = hashlib.file_digest(opened, "sha256").hexdigest()
        except OSError as error:
            print(f"{head}|read=fail {type(error).__name__}: {error.strerror}")
        else:
            print(f"{head}|read=ok|sha256={digest}")
    return 0


def dump(path: str) -> int:
    arguments, env = connection()
    command = ["pg_dump", "-Fc", *arguments, "-f", path]
    print("argv=" + " ".join(command))
    print("password=PGPASSWORD in the child environment (not printed)")
    started = time.monotonic()
    done = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    print(f"pg_dump_exit={done.returncode}")
    print(f"pg_dump_stderr_lines={len(done.stderr.splitlines())}")
    show_stderr("pg_dump", done.stderr)
    print(f"elapsed_seconds={time.monotonic() - started:.2f}")
    sha([path])
    return done.returncode


def schema() -> int:
    arguments, env = connection()
    command = ["pg_dump", "--schema-only", *arguments]
    done = subprocess.run(command, env=env, capture_output=True, check=False)
    lines = done.stdout.splitlines(keepends=True)
    kept = [line for line in lines if not line.startswith((b"\\restrict ", b"\\unrestrict "))]
    sys.stdout.buffer.write(b"".join(kept))
    sys.stdout.buffer.flush()
    sys.stderr.write(f"dropped_restrict_lines={len(lines) - len(kept)}\n")
    sys.stderr.write(done.stderr.decode("utf-8", "replace"))
    return done.returncode


def list_archive(path: str) -> int:
    done = subprocess.run(
        ["pg_restore", "--list", path], capture_output=True, text=True, check=False
    )
    print(f"pg_restore_list_exit={done.returncode}")
    entries = [line for line in done.stdout.splitlines() if line and not line.startswith(";")]
    print(f"toc_entries_listed={len(entries)}")
    for line in done.stdout.splitlines():
        header = line.startswith(";") and any(
            word in line for word in ("TOC Entries", "Format:", "Compression", "Dumped ")
        )
        named = any(f" {kind} " in line for kind in ("EXTENSION", "SCHEMA", "ACL"))
        if header or (not line.startswith(";") and named):
            print("toc| " + line)
    show_stderr("pg_restore_list", done.stderr)
    return done.returncode


def to_null(path: str) -> int:
    done = subprocess.run(
        ["pg_restore", "-f", "/dev/null", path], capture_output=True, text=True, check=False
    )
    print(f"pg_restore_null_exit={done.returncode}")
    show_stderr("pg_restore_null", done.stderr)
    return done.returncode


def truncate(source: str, target: str, count: int) -> int:
    with open(source, "rb") as opened:
        data = opened.read()
    with open(target, "wb") as opened:
        opened.write(data[:-count])
    print(f"source_bytes={len(data)} target_bytes={len(data) - count} removed_tail_bytes={count}")
    return 0


def garbage(target: str) -> int:
    with open(target, "w", encoding="utf-8") as opened:
        opened.write("this is not a pg_dump archive\n" * 100)
    print(f"target_bytes={os.stat(target).st_size}")
    return 0


def feed(target: subprocess.Popen[bytes], data: bytes) -> bool:
    """psql 의 표준 입력에 쓴다. psql 이 이미 끝나 관이 닫혔으면 False 다."""
    if target.stdin is None:
        return False
    try:
        target.stdin.write(data)
    except (BrokenPipeError, OSError):
        return False
    return True


def close_input(target: subprocess.Popen[bytes]) -> None:
    if target.stdin is None:
        return
    try:
        target.stdin.close()
    except (BrokenPipeError, OSError):
        pass


def restore(path: str, *, guard: bool, lock_timeout: str | None, kill_after: str | None) -> int:
    arguments, env = connection()
    prefix = PREFIX_SQL
    if lock_timeout is not None:
        prefix = f"SET lock_timeout = '{lock_timeout}';\n" + prefix
    restore_command = ["pg_restore", "-f", "-", path]
    psql_command = ["psql", "-X", "-q", "--single-transaction", "-v", "ON_ERROR_STOP=1", *arguments]
    for line in prefix.splitlines():
        print("prefix_sql| " + line)
    print("argv_pg_restore=" + " ".join(restore_command))
    print("argv_psql=" + " ".join(psql_command))
    print(f"guard={'on' if guard else 'off'}")
    if kill_after is not None:
        print(f"kill_pg_restore_after_line_starting_with={kill_after!r}")
    started = time.monotonic()
    with tempfile.TemporaryFile() as psql_errors, tempfile.TemporaryFile() as restore_errors:
        psql = subprocess.Popen(
            psql_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=psql_errors,
            env=env,
        )
        source = subprocess.Popen(restore_command, stdout=subprocess.PIPE, stderr=restore_errors)
        open_pipe = feed(psql, prefix.encode())
        sql_bytes = 0
        copy_statements = 0
        marks: list[bytes] = []
        killed = False
        for line in source.stdout or ():
            sql_bytes += len(line)
            if line.startswith(MARKS):
                marks.append(line.rstrip(b"\n"))
            if line.startswith(b"COPY "):
                copy_statements += 1
            open_pipe = open_pipe and feed(psql, line)
            if kill_after is not None and line.startswith(kill_after.encode()):
                source.kill()
                killed = True
                break
        restore_code = source.wait()
        appended = guard and restore_code != 0
        if appended:
            feed(psql, GUARD_SQL.encode())
        close_input(psql)
        psql_code = psql.wait()
        elapsed = time.monotonic() - started
        psql_errors.seek(0)
        restore_errors.seek(0)
        psql_text = psql_errors.read().decode("utf-8", "replace")
        restore_text = restore_errors.read().decode("utf-8", "replace")
    print(f"sql_bytes_from_pg_restore={sql_bytes}")
    print(f"copy_statements_in_sql={copy_statements}")
    for mark in marks:
        print("sql_mark| " + mark.decode("utf-8", "replace")[:STDERR_WIDTH])
    if kill_after is not None:
        print(f"pg_restore_killed={'yes' if killed else 'no (line not found)'}")
    print(f"pg_restore_exit={restore_code}")
    show_stderr("pg_restore", restore_text)
    print(f"guard_appended={'yes' if appended else 'no'}")
    print(f"psql_exit={psql_code}")
    show_stderr("psql", psql_text)
    print(f"elapsed_seconds={elapsed:.2f}")
    return 0 if restore_code == 0 and psql_code == 0 else 1


def restore_from_arguments(arguments: list[str]) -> int:
    lock_timeout = None
    if "--lock-timeout" in arguments:
        lock_timeout = arguments[arguments.index("--lock-timeout") + 1]
    kill_after = None
    if "--kill-after" in arguments:
        kill_after = arguments[arguments.index("--kill-after") + 1]
    return restore(
        arguments[0],
        guard="--no-guard" not in arguments,
        lock_timeout=lock_timeout,
        kill_after=kill_after,
    )


def main(arguments: list[str]) -> int:
    command, rest = arguments[0], arguments[1:]
    simple = {
        "whoami": whoami,
        "conninfo": conninfo,
        "versions": versions,
        "psycopg": psycopg_check,
        "schema": schema,
    }
    if command in simple:
        return simple[command]()
    one_path = {"dump": dump, "list": list_archive, "null": to_null, "garbage": garbage}
    if command in one_path:
        return one_path[command](rest[0])
    if command == "query":
        return query(rest[0])
    if command == "sha":
        return sha(rest)
    if command == "truncate":
        return truncate(rest[0], rest[1], int(rest[2]))
    if command == "restore":
        return restore_from_arguments(rest)
    print(f"unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
