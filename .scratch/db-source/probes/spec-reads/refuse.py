"""db-source 명세의 작은 프로브. 명세의 셀프 리뷰가 "재지 않고 티켓에 넘겼다"고 짚은 둘을 잰다.

    uv run --no-project --with sqlalchemy==2.1.8 --with pymysql==1.2.4 --with pymssql==2.4.8
        --with "psycopg[binary]==3.3.8" --with oracledb==26.2.0 --with cryptography
        python .scratch/db-source/probes/spec-reads/refuse.py [--with-sqlserver] [--out <파일>]

N. 암호화를 받지 않는 서버에 암호화 접속을 켠 채 붙으면 드라이버가 접속을 거절하는지, 암호화 없이
   붙어 버리는지. MariaDB 와 MySQL 은 TLS 를 끄고 띄운 진짜 서버에 붙는다. SQL Server 는 뜰 때
   스스로 인증서를 만들어 TLS 를 끌 수 없으므로, 첫 인사(PRELOGIN)에 "암호화를 지원하지 않음"으로
   답하는 서버를 소켓으로 흉내 낸다. PostgreSQL 은 같은 폴더의 `probe.py` 가 이미 쟀다(G).
O. 정수 칼럼(32비트)에 그 범위를 넘는 번호나 숫자가 아닌 글자를 값으로 넘겨 물으면 0행인지
   오류인지. 명세의 "지우기 전에 다시 묻기"가 옛 키를 글자로 넘겨 묻기 때문이다.

같은 폴더의 `run.py` 와 달리 드라이버를 이 기계의 파이썬에 깔아 돌리고(위 명령의 `--with`),
데이터베이스 컨테이너의 포트를 127.0.0.1 의 빈 포트에 연다. 드라이버의 버전은 `run.py` 의 판정
실행과 같다. 이미지는 받지 않는다. 없으면 멈춘다.

SQL Server 는 `--with-sqlserver` 를 줄 때만 띄운다. 그것을 주는 것이 Microsoft 의 사용 계약에
동의하는 것이다(`ACCEPT_EULA=Y`). 동의의 범위는 `run.py` 의 독스트링에 적은 것과 같다.

만드는 컨테이너의 이름은 모두 `dbs-spec-refuse-` 로 시작하고, 끝나면 볼륨과 함께 지운다. 비밀번호는
실행마다 새로 짓고 출력에는 `(비밀번호)` 로만 찍는다.
"""

import argparse
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Final

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool

PREFIX: Final = "dbs-spec-refuse-"
HERE: Final = Path(__file__).resolve().parent
IMAGES: Final[Mapping[str, str]] = {
    "postgresql": "pgvector/pgvector:0.8.7-pg18-trixie",
    "mariadb": "mariadb:lts",
    "mysql": "mysql:lts",
    "sqlserver": "mcr.microsoft.com/mssql/server:2022-latest",
    "oracle": "gvenzl/oracle-free:slim",
}
DRIVERS: Final = ("sqlalchemy", "psycopg", "pymysql", "pymssql", "oracledb", "cryptography")
WAIT_SECONDS: Final = 420.0
ONE_SQL: Final = "SELECT q.id FROM (SELECT id, title FROM narrow_ids) q WHERE q.id = :v"
IN_SQL: Final = "SELECT q.id FROM (SELECT id, title FROM narrow_ids) q WHERE q.id IN (:v1, :v2)"
ASKED: Final = (
    ("있는 번호", "2"),
    ("32비트 정수의 범위를 넘는 번호", "9000000000"),
    ("64비트 정수의 범위를 넘는 번호", "99999999999999999999"),
    ("숫자가 아닌 글자", "abc"),
)


class Out:
    """출력을 모아 두었다가 파일로 쓴다. 비밀번호는 찍기 전에 가린다."""

    def __init__(self) -> None:
        self._lines: list[str] = []
        self._secrets: list[str] = []

    def hide(self, secret: str) -> None:
        self._secrets.append(secret)

    def line(self, value: str) -> None:
        for secret in self._secrets:
            value = value.replace(secret, "(비밀번호)")
        self._lines.append(value)
        print(value, flush=True)

    def write(self, path: Path) -> None:
        path.write_text("\n".join(self._lines) + "\n", encoding="utf-8", newline="\n")


def docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"docker {args[0]} 이 실패했다: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def remove_ours() -> None:
    names = docker("ps", "-a", "--filter", f"name={PREFIX}", "--format", "{{.Names}}").split()
    for name in names:
        docker("rm", "-f", "-v", name)


def start(server: str, env: Mapping[str, str], port: int, args: Sequence[str]) -> int:
    """컨테이너를 띄우고 127.0.0.1 에 열린 호스트 포트를 돌려준다."""
    command = ["run", "-d", "--name", PREFIX + server, "-p", f"127.0.0.1::{port}"]
    for key, value in env.items():
        command += ["-e", f"{key}={value}"]
    docker(*command, IMAGES[server], *args)
    return int(docker("port", PREFIX + server, f"{port}/tcp").splitlines()[0].rsplit(":", 1)[1])


def short(error: BaseException) -> str:
    return f"{type(error).__name__}: {' '.join(str(error).split())[:260]}"


def ask(url: URL, connect_args: Mapping[str, object], sql: str, values: Mapping[str, str]) -> str:
    """새 접속 하나로 SQL 문 하나를 실행해 받은 행이나 오류를 글자로 돌려준다."""
    engine = create_engine(url, connect_args=dict(connect_args), poolclass=NullPool)
    try:
        with engine.connect() as connection:
            rows = [tuple(row) for row in connection.execute(text(sql), dict(values))]
    except Exception as error:  # 드라이버마다 다른 오류를 그대로 적는다
        return f"오류({short(error)})"
    finally:
        engine.dispose()
    return f"{len(rows)}행 {rows}"


def wait_ready(out: Out, server: str, try_once: Callable[[], str]) -> None:
    began = time.monotonic()
    while True:
        answer = try_once()
        if not answer.startswith("오류("):
            out.line(f"- {server} 가 접속을 받기까지 {time.monotonic() - began:.0f}초: {answer}")
            return
        if time.monotonic() - began > WAIT_SECONDS:
            raise RuntimeError(f"{server} 가 {WAIT_SECONDS:.0f}초 안에 뜨지 않았다: {answer}")
        time.sleep(3)


def narrow_ids(out: Out, server: str, url: URL, connect_args: Mapping[str, object]) -> None:
    """O. 정수 칼럼에 범위를 넘는 번호와 숫자가 아닌 글자를 값으로 넘겨 묻는다."""
    kind = "NUMBER(10)" if server == "oracle" else "INT"
    engine = create_engine(url, connect_args=dict(connect_args), poolclass=NullPool)
    with engine.begin() as connection:
        connection.execute(
            text(f"CREATE TABLE narrow_ids (id {kind} PRIMARY KEY, title VARCHAR(20))")
        )
        for number in (1, 2, 3):
            connection.execute(text(f"INSERT INTO narrow_ids (id, title) VALUES ({number}, 't')"))
    engine.dispose()
    out.line(f"- O.표 narrow_ids 의 id 칼럼은 {kind} 이고 1, 2, 3 세 행을 넣었다")
    for label, value in ASKED:
        answer = ask(url, connect_args, ONE_SQL, {"v": value})
        out.line(f"- O1.q.id = :v 에 {label} '{value}' 를 글자로 넘김: {answer}")
    for label, value in ASKED[1:]:
        answer = ask(url, connect_args, IN_SQL, {"v1": "2", "v2": value})
        out.line(f"- O2.q.id IN (:v1, :v2) 에 '2' 와 {label} '{value}' 를 글자로 넘김: {answer}")


def unchecked_tls() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def refused_tls(out: Out, server: str, url: URL, state_sql: Sequence[str]) -> None:
    """N. TLS 를 끄고 띄운 MariaDB 나 MySQL 에 암호화 접속을 켠 채 붙는다."""
    plain: Mapping[str, object] = {"ssl_disabled": True}
    for sql in state_sql:
        out.line(f"- N.서버의 상태 {sql}: {ask(url, plain, sql, {})}")
    cipher = "SHOW STATUS LIKE 'Ssl_cipher'"
    out.line(f"- N1.접속 인자 ssl_disabled=True 로 붙어 {cipher}: {ask(url, plain, cipher, {})}")
    context: Mapping[str, object] = {"ssl": unchecked_tls()}
    out.line(
        "- N2.접속 인자 ssl=<check_hostname=False, verify_mode=ssl.CERT_NONE 인 SSLContext> 로"
        f" 붙어 {cipher}: {ask(url, context, cipher, {})}"
    )
    loose: Mapping[str, object] = {"ssl": {"verify_mode": "none"}}
    out.line(
        f"- N3.접속 인자 ssl={{'verify_mode': 'none'}} 로 붙어 {cipher}:"
        f" {ask(url, loose, cipher, {})}"
    )


def prelogin_reply(encryption: int) -> bytes:
    """TDS 의 PRELOGIN 답. 암호화 칸에 `encryption` 을 적는다(2 는 "지원하지 않음")."""
    options = (
        (0x00, bytes((16, 0, 0x10, 0xEF, 0, 0))),
        (0x01, bytes((encryption,))),
        (0x02, b"\x00"),
        (0x03, b""),
        (0x04, b"\x00"),
    )
    head, data = b"", b""
    for token, value in options:
        head += struct.pack(">BHH", token, 5 * len(options) + 1 + len(data), len(value))
        data += value
    payload = head + b"\xff" + data
    return struct.pack(">BBHHBB", 0x04, 0x01, 8 + len(payload), 0, 1, 0) + payload


def read_packet(peer: socket.socket) -> int | None:
    """TDS 패킷 하나를 읽어 종류(첫 바이트)를 돌려준다. 닫혔으면 None 이다."""
    head = b""
    while len(head) < 8:
        chunk = peer.recv(8 - len(head))
        if not chunk:
            return None
        head += chunk
    left = struct.unpack(">H", head[2:4])[0] - 8
    while left > 0:
        chunk = peer.recv(left)
        if not chunk:
            return None
        left -= len(chunk)
    return head[0]


def fake_sqlserver(listener: socket.socket, seen: list[str]) -> None:
    """접속 하나를 받아 PRELOGIN 에 "암호화를 지원하지 않음"으로 답하고 그 뒤에 온 것을 적는다."""
    names = {0x12: "PRELOGIN(0x12)", 0x10: "LOGIN7(0x10. 암호화하지 않은 로그인)"}
    peer, _ = listener.accept()
    with peer:
        peer.settimeout(5)
        try:
            first = read_packet(peer)
            seen.append(f"처음 온 패킷 {names.get(first or 0, str(first))}")
            if first != 0x12:
                return
            peer.sendall(prelogin_reply(2))
            second = read_packet(peer)
        except TimeoutError:
            seen.append("그 뒤 5초 동안 아무것도 오지 않았다")
            return
        if second is None:
            seen.append("답을 받은 클라이언트가 아무것도 보내지 않고 접속을 닫았다")
        else:
            seen.append(f"답을 받은 뒤 온 패킷 {names.get(second, hex(second))}")


def refused_tds(out: Out, encryption: str, password: str) -> None:
    """N. 암호화를 지원하지 않는다고 답하는 흉내 낸 SQL Server 에 pymssql 로 붙는다."""
    seen: list[str] = []
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = int(listener.getsockname()[1])
        server = threading.Thread(target=fake_sqlserver, args=(listener, seen), daemon=True)
        server.start()
        url = URL.create("mssql+pymssql", "sa", password, "127.0.0.1", port, "master")
        arguments: Mapping[str, object] = {"encryption": encryption, "login_timeout": 8}
        answer = ask(url, arguments, "SELECT 1", {})
        server.join(timeout=10)
    out.line(
        "- N4.흉내 낸 서버(PRELOGIN 에 암호화 칸 2 로 답한다)에 접속 인자"
        f" encryption={encryption!r}:"
        f" 드라이버는 {answer}. 서버가 본 것: {', '.join(seen)}"
    )


def header(out: Out, servers: Sequence[str]) -> None:
    out.line("# refuse: 암호화를 받지 않는 서버와 범위를 넘는 번호")
    out.line(f"잰 때: {datetime.now(UTC):%Y-%m-%d %H:%M %z}")
    out.line(f"- Docker: {docker('version', '--format', '{{.Server.Version}}')}")
    versions = ", ".join(f"{name} {metadata.version(name)}" for name in DRIVERS)
    out.line(f"- 드라이버: {versions}")
    for server in servers:
        image = IMAGES[server]
        digest = docker("image", "inspect", "--format", "{{index .RepoDigests 0}}", image)
        out.line(f"- 이미지 {image}: {digest}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-sqlserver", action="store_true")
    parser.add_argument("--out", type=Path, default=HERE / "refuse_out.txt")
    options = parser.parse_args()
    with_sqlserver: bool = options.with_sqlserver
    servers = [
        "mariadb",
        "mysql",
        "postgresql",
        *(["sqlserver"] if with_sqlserver else []),
        "oracle",
    ]
    out = Out()
    password = "Aa1!" + secrets.token_hex(12)
    out.hide(password)
    remove_ours()
    try:
        header(out, servers)
        run(out, servers, password)
    finally:
        remove_ours()
        out.write(options.out)


def run(out: Out, servers: Sequence[str], password: str) -> None:
    plain: Mapping[str, object] = {"ssl_disabled": True}
    my_env = ("ROOT_PASSWORD", "DATABASE", "USER", "PASSWORD")
    my_values = (password, "probe", "probe", password)
    for server, word, off, state in (
        (
            "mariadb",
            "MARIADB",
            "--skip-ssl",
            ("SELECT VERSION()", "SHOW VARIABLES LIKE 'have_ssl'"),
        ),
        ("mysql", "MYSQL", "--tls-version=", ("SELECT VERSION()", "SELECT @@tls_version")),
    ):
        out.line(f"\n# {server}(TLS 를 끄는 인자 {off} 를 주고 띄웠다)")
        env = {f"{word}_{key}": value for key, value in zip(my_env, my_values, strict=True)}
        port = start(server, env, 3306, [off])
        url = URL.create("mysql+pymysql", "probe", password, "127.0.0.1", port, "probe")
        wait_ready(out, server, lambda url=url: ask(url, plain, "SELECT 1", {}))
        refused_tls(out, server, url, state)
        narrow_ids(out, server, url, plain)
        docker("rm", "-f", "-v", PREFIX + server)

    out.line("\n# sqlserver-fake(소켓으로 흉내 낸 서버. 데이터베이스는 없다)")
    for encryption in ("off", "require"):
        refused_tds(out, encryption, password)

    rest: Mapping[str, tuple[Mapping[str, str], int, URL]] = {
        "postgresql": (
            {"POSTGRES_PASSWORD": password},
            5432,
            URL.create("postgresql+psycopg", "postgres", password, "127.0.0.1", 0, "postgres"),
        ),
        "sqlserver": (
            {"ACCEPT_EULA": "Y", "MSSQL_SA_PASSWORD": password},
            1433,
            URL.create("mssql+pymssql", "sa", password, "127.0.0.1", 0, "tempdb"),
        ),
        "oracle": (
            {"ORACLE_PASSWORD": password},
            1521,
            URL.create(
                "oracle+oracledb",
                "system",
                password,
                "127.0.0.1",
                0,
                query={"service_name": "FREEPDB1"},
            ),
        ),
    }
    for server in servers:
        if server not in rest:
            continue
        env, inner, template = rest[server]
        out.line(f"\n# {server}")
        url = template.set(port=start(server, env, inner, []))
        probe_sql = "SELECT 1 FROM DUAL" if server == "oracle" else "SELECT 1"
        wait_ready(out, server, lambda url=url, sql=probe_sql: ask(url, {}, sql, {}))
        narrow_ids(out, server, url, {})
        docker("rm", "-f", "-v", PREFIX + server)


if __name__ == "__main__":
    main()
