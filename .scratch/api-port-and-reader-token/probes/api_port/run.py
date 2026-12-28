"""API 포트의 번호와 여는 주소를 설정으로 받을 때 단독 compose가 어떻게 뜨는지 잰다.

배포 파일 묶음(`deploy/standalone/`)을 임시 폴더에 베끼고 두 곳만 바꾼다. 프록시의 `ports` 첫 줄을
이 기능이 적을 줄로 바꾸고, 설정 파일의 이름을 `settings.env`로 바꾼다. 나머지 서비스는
`stubs.yaml`의 대역이라, 여기서 재는 것은 Docker와 compose와 프록시가 포트를 어떻게 여는지이고
서버의 동작이 아니다.

- H: 설정을 적지 않은 설치에서 compose가 푼 결과가 지금과 같은가, 설정을 더하면 어느 서비스의
  정의가 달라지는가(다시 만들어지는 서비스).
- U: 실제로 띄워 어느 주소에서 닿는가. 443을 다른 프로그램이 쥐고 있을 때, 관리 포트와 번호가
  겹칠 때 어떻게 되는가.
- V: 빈 값과 틀린 값을 적으면 compose가 무엇이라고 하는가.
- E: `docker compose exec`가 표준 출력과 표준 오류를 가르는가(`-T`가 있을 때와 없을 때). 둘이
  한 화면에 찍히는 차례는 돌릴 때마다 다를 수 있다.
- E2: 스크립트를 파이프로 먹여 돌릴 때 `docker compose exec -T` 뒤의 줄이 도는가.

"바깥쪽 주소"는 이 기계의 Docker 브리지 주소다. 루프백이 아닌 주소로 부르는 것을 흉내 낸 것이고,
다른 기계에서 부른 것이 아니다.

실행(저장소 루트, 리눅스. Docker가 떠 있고 443, 8443, 9443이 비어 있어야 한다):
    uv run python .scratch/api-port-and-reader-token/probes/api_port/run.py \
        > .scratch/api-port-and-reader-token/probes/api_port/run_out.txt
"""

import http.client
import os
import pty
import re
import shutil
import ssl
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

HERE: Final = Path(__file__).resolve().parent
BUNDLE: Final = HERE.parents[3] / "deploy" / "standalone"
PROJECT: Final = "rag-port-probe"
OCCUPANT: Final = "rag-port-probe-occupant"
SERVER_NAME: Final = "rag.example.com"
PIPED_TRIES: Final = 10

TODAY_LINE: Final = '      - "0.0.0.0:443:8443"\n'
PLANNED_LINE: Final = '      - "${RAG_ENGINE_API_BIND:-0.0.0.0}:${RAG_ENGINE_API_PORT:-443}:8443"\n'

BASE_SETTINGS: Final = {
    "RAG_ENGINE_NAMESPACE": "example",
    "RAG_ENGINE_VERSION": "0.0.0",
    "RAG_ALLOWED_HOSTS": SERVER_NAME,
    "POSTGRES_PASSWORD": "probe",
}
CLOSED: Final = {"RAG_ENGINE_API_PORT": "9443", "RAG_ENGINE_API_BIND": "127.0.0.1"}

STUB: Final = """pid /tmp/nginx.pid;
error_log /dev/stderr;
events {{}}
http {{
    client_body_temp_path /tmp/a; proxy_temp_path /tmp/b; fastcgi_temp_path /tmp/c;
    uwsgi_temp_path /tmp/d; scgi_temp_path /tmp/e;
    server {{
        listen {port};
        location / {{ default_type text/plain; return 200 "{who}, Host=$http_host"; }}
    }}
}}
"""


def run(command: Sequence[str], folder: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)


def last_error(result: subprocess.CompletedProcess[str]) -> str:
    """오류 글의 마지막 줄. 회차마다 달라지는 컨테이너 번호와 임시 폴더는 가린다."""
    lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
    text = lines[-1] if lines else "(없음)"
    text = re.sub(r"[0-9a-f]{12,64}", "<번호>", text)
    return re.sub(r"/tmp/[\w.-]+", "<폴더>", text)


class Install:
    """묶음을 베낀 설치 폴더 하나."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        shutil.copytree(BUNDLE, folder)
        text = (folder / "compose.yaml").read_text(encoding="utf-8")
        assert text.count(TODAY_LINE) == 1
        assert text.count("    env_file: .env\n") == 3
        self._bundle = text.replace("    env_file: .env\n", "    env_file: settings.env\n")
        self.port_line(PLANNED_LINE)
        shutil.copy(HERE / "stubs.yaml", folder / "stubs.yaml")
        stub = folder / "stub"
        stub.mkdir()
        (stub / "server.conf").write_text(STUB.format(port=8000, who="server"), encoding="utf-8")
        (stub / "admin.conf").write_text(STUB.format(port=3000, who="admin"), encoding="utf-8")
        self._make_certificate()
        self.settings({})

    def _make_certificate(self) -> None:
        names = f"subjectAltName=DNS:{SERVER_NAME},DNS:localhost,IP:127.0.0.1"
        made = run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
            + ["-keyout", "tls/privkey.pem", "-out", "tls/fullchain.pem"]
            + ["-subj", f"/CN={SERVER_NAME}", "-addext", names],
            self.folder,
        )
        assert made.returncode == 0, made.stderr
        (self.folder / "tls" / "privkey.pem").chmod(0o644)

    def port_line(self, line: str) -> None:
        """프록시의 `ports` 첫 줄을 바꿔 쓴다."""
        text = self._bundle.replace(TODAY_LINE, line)
        (self.folder / "compose.yaml").write_text(text, encoding="utf-8")

    def settings(self, extra: Mapping[str, str]) -> None:
        lines = [f"{name}={value}\n" for name, value in {**BASE_SETTINGS, **extra}.items()]
        (self.folder / "settings.env").write_text("".join(lines), encoding="utf-8")

    def compose(self, *arguments: str, stubs: bool = True) -> subprocess.CompletedProcess[str]:
        files = ["-f", "compose.yaml"] + (["-f", "stubs.yaml"] if stubs else [])
        head = ["docker", "compose", "-p", PROJECT, "--env-file", "settings.env"]
        return run([*head, *files, *arguments], self.folder)

    def up(self) -> subprocess.CompletedProcess[str]:
        """띄운다. 뜨지 못하면 뒤 회차가 측정이 아니므로 멈춘다."""
        result = self.compose("up", "-d", "--wait")
        assert result.returncode == 0, result.stderr
        return result

    def hashes(self) -> dict[str, str]:
        result = self.compose("config", "--hash", "*", stubs=False)
        assert result.returncode == 0, result.stderr
        pairs = (line.split() for line in result.stdout.splitlines() if line.strip())
        return {name: value for name, value in pairs}

    def resolved(self) -> str:
        result = self.compose("config", stubs=False)
        assert result.returncode == 0, result.stderr
        return result.stdout

    def proxy_ports(self) -> str:
        shown = run(
            ["docker", "inspect", f"{PROJECT}-proxy-1"]
            + ["--format", "{{.State.Status}} {{json .HostConfig.PortBindings}}"]
        )
        return shown.stdout.strip() or "프록시 컨테이너가 없다"

    def ask(self, address: str, port: int, path: str = "/health") -> str:
        """`address:port`에 TLS로 접속해 서버 이름을 단 요청 하나를 보낸다."""
        context = ssl.create_default_context(cafile=str(self.folder / "tls" / "fullchain.pem"))
        context.check_hostname = False
        connection = http.client.HTTPSConnection(address, port, timeout=5, context=context)
        try:
            connection.request("GET", path, headers={"Host": f"{SERVER_NAME}:{port}"})
            response = connection.getresponse()
            return f"{response.status} {response.read().decode()[:60].strip()!r}"
        except OSError as error:
            return type(error).__name__
        finally:
            connection.close()


def actions(result: subprocess.CompletedProcess[str]) -> str:
    """`up`이 컨테이너마다 새로 만들었는지 다시 만들었는지 그대로 두었는지."""
    pattern = rf"Container {PROJECT}-(\w+)-1\s+(Created|Recreated|Running)\b"
    done = dict(re.findall(pattern, result.stderr))
    return ", ".join(f"{name} {state}" for name, state in sorted(done.items()))


def outward_address() -> str:
    """Docker 브리지 주소. 읽지 못하면 멈춘다. 빈 주소로 부르면 루프백에 닿아, 바깥에서 닿은
    것처럼 찍힌다."""
    shown = run(
        ["docker", "network", "inspect", "bridge"]
        + ["--format", "{{(index .IPAM.Config 0).Gateway}}"]
    )
    address = shown.stdout.strip()
    assert shown.returncode == 0 and address, shown.stderr or "브리지 주소가 비어 있다"
    return address


def reach(install: Install, outward: str, ports: Sequence[int]) -> None:
    for port in ports:
        for label, address in (("127.0.0.1", "127.0.0.1"), ("바깥쪽 주소", outward)):
            print(f"  {label}:{port} /health → {install.ask(address, port)}")


def measure_hashes(install: Install) -> None:
    print("\n[H1] 두 설정을 적지 않은 설치에서, 지금의 포트 줄과 이 기능이 적을 포트 줄을 견준다")
    install.port_line(TODAY_LINE)
    whole, before = install.resolved(), install.hashes()
    install.port_line(PLANNED_LINE)
    print(f"  compose가 푼 설정 전체가 글자까지 같다: {whole == install.resolved()}")
    print(f"  서비스마다의 해시가 모두 같다: {before == install.hashes()}")

    print("\n[H2] 두 설정을 더했을 때 해시가 달라지는 서비스")
    install.settings(CLOSED)
    after = install.hashes()
    print(f"  달라진다: {sorted(name for name in before if before[name] != after[name])}")
    print(f"  그대로다: {sorted(name for name in before if before[name] == after[name])}")
    install.settings({})


def measure_up(planned: Install, outward: str) -> None:
    print("\n[U1] 두 설정을 적지 않고 띄운다")
    planned.up()
    print(f"  떴다. 프록시: {planned.proxy_ports()}")
    reach(planned, outward, (443, 8443))

    print("\n[U2] 떠 있는 채로 9443과 127.0.0.1을 적고 up을 다시 친다")
    planned.settings(CLOSED)
    result = planned.up()
    print(f"  떴다. {actions(result)}")
    print(f"  프록시: {planned.proxy_ports()}")
    reach(planned, outward, (443, 9443, 8443))
    print(
        f"  로그인 경로 /api/v1/auth/login → {planned.ask('127.0.0.1', 9443, '/api/v1/auth/login')}"
    )
    planned.compose("down", "-v")

    print("\n[U3] 443을 다른 컨테이너가 쥐고 있을 때")
    image = re.search(r"nginx@sha256:\w+", (HERE / "stubs.yaml").read_text(encoding="utf-8"))
    assert image
    held = run(["docker", "run", "-d", "--name", OCCUPANT, "-p", "0.0.0.0:443:80", image[0]])
    assert held.returncode == 0, held.stderr
    planned.settings({})
    result = planned.compose("up", "-d", "--wait")
    print(f"  두 설정을 적지 않으면: up의 종료 코드 {result.returncode}")
    print(f"    {last_error(result)}")
    planned.settings(CLOSED)
    result = planned.compose("up", "-d", "--wait")
    print(f"  9443과 127.0.0.1을 적고 다시 치면: up의 종료 코드 {result.returncode}")
    reach(planned, outward, (9443,))
    run(["docker", "rm", "-f", OCCUPANT])


def measure_same_number(planned: Install, outward: str) -> None:
    cases = {
        "U4": ("둘 다 0.0.0.0의 8443", {"RAG_ENGINE_API_PORT": "8443"}),
        "U5": (
            "API 포트는 127.0.0.1의 8443, 관리 포트는 0.0.0.0의 8443",
            {"RAG_ENGINE_API_PORT": "8443", "RAG_ENGINE_API_BIND": "127.0.0.1"},
        ),
    }
    for code, (label, settings) in cases.items():
        print(f"\n[{code}] 떠 있는 설치에서 관리 포트와 같은 번호를 적고 up을 다시 친다. {label}")
        planned.settings(CLOSED)
        planned.up()
        print(f"  치기 전 프록시: {planned.proxy_ports()}")
        planned.settings(settings)
        result = planned.compose("up", "-d", "--wait")
        print(f"  up의 종료 코드 {result.returncode}")
        print(f"    {last_error(result)}")
        print(f"  프록시: {planned.proxy_ports()}")
        reach(planned, outward, (9443, 8443))
        planned.settings(CLOSED)
        result = planned.compose("up", "-d", "--wait")
        print(f"  번호를 되돌리고 다시 친 up의 종료 코드 {result.returncode}")
        reach(planned, outward, (9443, 8443))


def measure_values(planned: Install) -> None:
    print("\n[V] 빈 값과 틀린 값(compose가 설정을 푸는 데까지만 본다. 띄우지 않는다)")
    ports = ["", "abc", "70000", "0", "9443-9444"]
    binds = ["", "localhost", "::1", "[::1]"]
    cases = [("RAG_ENGINE_API_PORT", value) for value in ports]
    cases += [("RAG_ENGINE_API_BIND", value) for value in binds]
    opened = re.compile(r'host_ip: (\S+)\n\s+target: 8443\n\s+published: "?([^"\n]+)')
    for name, value in cases:
        planned.settings({name: value})
        result = planned.compose("config", stubs=False)
        if result.returncode == 0:
            found = opened.search(result.stdout)
            assert found
            print(f"  {name}={value} → 받는다: 주소 {found[1]}, 번호 {found[2]}")
        else:
            print(f"  {name}={value} → 종료 코드 {result.returncode}: {last_error(result)}")


def in_terminal(command: str, folder: Path) -> str:
    """가짜 터미널에서 셸 명령 하나를 돌리고, 그 명령이 `captured`에 남긴 바이트를 낸다."""
    captured = folder / "captured"
    captured.unlink(missing_ok=True)
    leader, follower = pty.openpty()
    try:
        subprocess.run(
            ["sh", "-c", command], cwd=folder, stdin=follower, stdout=follower, stderr=follower
        )
    finally:
        os.close(follower)
        os.close(leader)
    return repr(captured.read_bytes().decode()) if captured.exists() else "(남긴 것이 없다)"


def piped(script: str, folder: Path) -> subprocess.CompletedProcess[str]:
    """`curl … | bash`처럼 스크립트의 글을 bash의 표준 입력으로 준다."""
    return subprocess.run(
        ["bash"], input=script, cwd=folder, capture_output=True, text=True, check=False
    )


def measure_exec(planned: Install) -> None:
    print("\n[E] exec가 표준 출력(TOKEN)과 표준 오류(안내)를 가르는가")
    planned.settings(CLOSED)
    planned.up()
    head = f"docker compose -p {PROJECT} --env-file settings.env -f compose.yaml -f stubs.yaml"
    for label, option in (("-T 없이", ""), ("-T를 붙여", " -T")):
        call = f"{head} exec{option} server sh -c 'echo TOKEN; echo 안내 >&2'\n"
        (planned.folder / "call.sh").write_text(call, encoding="utf-8")
        into_variable = in_terminal(
            'value=$(sh call.sh); printf %s "$value" > captured', planned.folder
        )
        print(f"  터미널에서 {label} 치고 변수에 담으면: {into_variable}")
        as_terminal = in_terminal('script -qec "sh call.sh" /dev/null > captured', planned.folder)
        print(f"  표준 출력이 터미널인 채 {label} 치면 터미널에 나오는 것: {as_terminal}")
        no_input = in_terminal(
            'script -qec "sh call.sh </dev/null" /dev/null > captured', planned.folder
        )
        print(f"  거기에 표준 입력까지 막고 {label} 치면: {no_input}")

    print("\n[E2] 스크립트를 파이프로 먹여 돌리면(bash의 표준 입력) exec 뒤의 줄이 도는가")
    guards = (("-T만 붙이면", ""), ("-T를 붙이고 표준 입력을 /dev/null로 막으면", " </dev/null"))
    for label, guard in guards:
        script = f'value=$({head} exec -T server echo TOKEN{guard})\nprintf %s "$value"\n'
        tries = [piped(script, planned.folder) for _ in range(PIPED_TRIES)]
        reached = sum(result.stdout == "TOKEN" for result in tries)
        codes = sorted({result.returncode for result in tries})
        print(
            f"  {label}: {PIPED_TRIES}번 가운데 뒤 줄이 받은 값을 찍은 것 {reached}번,"
            f" 종료 코드 {codes}"
        )


def main() -> None:
    versions = [
        run(["docker", "version", "--format", "{{.Server.Version}}"]).stdout.strip(),
        run(["docker", "compose", "version", "--short"]).stdout.strip(),
    ]
    print(f"Docker Engine {versions[0]}, Docker Compose {versions[1]}")
    outward = outward_address()
    with tempfile.TemporaryDirectory(prefix="rag-port-probe-") as root:
        planned = Install(Path(root) / "install")
        try:
            measure_hashes(planned)
            measure_up(planned, outward)
            measure_same_number(planned, outward)
            measure_values(planned)
            measure_exec(planned)
        finally:
            run(["docker", "rm", "-f", OCCUPANT])
            planned.settings({})
            planned.compose("down", "-v")


if __name__ == "__main__":
    main()
