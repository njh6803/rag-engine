"""역할 rag 가 뜬 덤프를 역할 rag_test 의 클러스터에 명세(커밋 a5c67ab) 289~292행의 길로 넣으면
어떻게 되는지 잰다.

명세 145행은 "복원하는 서버의 역할이 같다"를 전제로 주인과 권한을 빼는 옵션을 주지 않는다.
업그레이드 시험(466행)은 릴리스(역할 rag)가 만든 덤프를 시험 데이터베이스(compose.test.yml 과 CI 의
역할 rag_test)에 넣는다. 두 컨테이너를 같은 이미지로 띄우고, 하나(rag)에서 뜬 덤프를 다른
하나(rag_test)에 (가) 명세의 꼴, (나) pg_restore --no-owner 로 넣는다.
돌리기: uv run python .scratch/backup-upgrade/probes/cross-role-restore/run.py
"""

import random
import subprocess
import time

IMG = (
    "pgvector/pgvector:0.8.7-pg18-trixie"
    "@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2"
)
TAG = f"specreview-d-{random.randrange(10**6)}"
SRC = f"{TAG}-rag"
DST = f"{TAG}-ragtest"
PREFIX = (
    "DROP SCHEMA public CASCADE;\nCREATE SCHEMA public;\n"
    "ALTER SCHEMA public OWNER TO pg_database_owner;\nGRANT USAGE ON SCHEMA public TO PUBLIC;\n"
    "COMMENT ON SCHEMA public IS 'standard public schema';\n"
)
SEED = (
    "CREATE EXTENSION vector;\n"
    "CREATE TABLE probe_items (id int PRIMARY KEY, body text NOT NULL, v vector(3));\n"
    "INSERT INTO probe_items VALUES (1, 'a', '[1,2,3]'), (2, 'b', '[4,5,6]');\n"
)


def run(args: list[str], data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(args, input=data, capture_output=True, check=False)


def show(label: str, done: subprocess.CompletedProcess[bytes], *, keep_out: bool = True) -> None:
    print(f"== {label}: exit={done.returncode}")
    if keep_out and done.stdout:
        for line in done.stdout.decode("utf-8", "replace").splitlines()[:20]:
            print(f"   out| {line}")
    for line in done.stderr.decode("utf-8", "replace").splitlines()[:20]:
        print(f"   err| {line}")


def start(name: str, user: str) -> None:
    show(
        f"start {name} ({user})",
        run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                name,
                "-e",
                f"POSTGRES_USER={user}",
                "-e",
                "POSTGRES_PASSWORD=probe",
                "-e",
                f"POSTGRES_DB={user}",
                IMG,
            ]
        ),
        keep_out=False,
    )


def wait_ready(name: str, user: str) -> None:
    for _ in range(60):
        ok = run(["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", user, "-d", user])
        if ok.returncode == 0:
            time.sleep(2)  # 첫 기동의 init 단계가 끝나고 다시 뜨는 것을 넉넉히 기다린다
            ok = run(
                ["docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", user, "-d", user]
            )
            if ok.returncode == 0:
                return
        time.sleep(1)
    raise SystemExit(f"{name} 가 뜨지 않았다")


def psql(name: str, user: str, sql: bytes, *, single: bool) -> subprocess.CompletedProcess[bytes]:
    args = [
        "docker",
        "exec",
        "-i",
        name,
        "psql",
        "-X",
        "-q",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        user,
        "-d",
        user,
    ]
    if single:
        args.insert(6, "--single-transaction")
    return run(args, sql)


def restore(label: str, dump: bytes, extra: list[str]) -> None:
    sql = run(["docker", "exec", "-i", DST, "pg_restore", *extra, "-f", "-"], dump)
    show(f"{label}: pg_restore {' '.join(extra)} -f -", sql, keep_out=False)
    owner_lines = [ln for ln in sql.stdout.decode().splitlines() if "OWNER TO" in ln]
    print(f"   SQL 의 OWNER TO 줄 {len(owner_lines)}개: {owner_lines[:4]}")
    done = psql(DST, "rag_test", PREFIX.encode() + sql.stdout, single=True)
    show(f"{label}: psql --single-transaction", done)
    count = psql(DST, "rag_test", b"SELECT 'rows=' || count(*) FROM probe_items;\n", single=False)
    show(f"{label}: 넣은 뒤 probe_items", count)


def main() -> None:
    print(f"image={IMG}")
    try:
        start(SRC, "rag")
        start(DST, "rag_test")
        wait_ready(SRC, "rag")
        wait_ready(DST, "rag_test")
        show("seed rag", psql(SRC, "rag", SEED.encode(), single=True))
        roles = psql(
            DST,
            "rag_test",
            b"SELECT 'role=' || rolname FROM pg_roles WHERE rolname LIKE 'rag%';\n",
            single=False,
        )
        show("rag_test 클러스터의 rag 로 시작하는 역할", roles)
        dump = run(["docker", "exec", SRC, "pg_dump", "-Fc", "-U", "rag", "-d", "rag"])
        print(f"== pg_dump -Fc (rag): exit={dump.returncode} bytes={len(dump.stdout)}")
        restore("(가) 명세 289~292행의 꼴", dump.stdout, [])
        restore("(나) --no-owner", dump.stdout, ["--no-owner"])
    finally:
        for name in (SRC, DST):
            print(f"rm {name}: {run(['docker', 'rm', '-f', name]).returncode}")


if __name__ == "__main__":
    main()
