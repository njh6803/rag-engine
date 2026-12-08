"""데이터베이스 도구를 테스트 데이터베이스 컨테이너 안에서 띄우는 시험 도우미(backup-upgrade 명세
"Testing Decisions").

개발 PC와 CI의 러너에는 PostgreSQL 18의 도구가 없을 수 있어서, 어댑터가 도구를 띄우는 명령의 앞머리
낱말(`[파이썬, 이 파일]`)에 이 도우미를 끼운다. 어댑터는 운영과 같은 접속 인자를 붙인다. 도우미는 그
인자에서 `-h`의 값을 컨테이너의 주소로, `-p`의 값을 5432로 바꾼 뒤 `docker exec -i -e PGPASSWORD
<컨테이너> <도구> …`로 띄운다. 주소를 `127.0.0.1`로 두면 그 주소의 인증 방법이 `trust`라 틀린
비밀번호로도 접속되므로 컨테이너의 주소를 준다(프로브 `pg-tools-docker-exec`).

컨테이너는 환경 변수 `RAG_TEST_DATABASE_CONTAINER`가 있으면 그 값으로, 없으면 `-p`로 받은 호스트의
포트로 찾는다(`docker ps -q --no-trunc --filter publish=<포트>`). `-p`가 없으면
`RAG_TEST_DATABASE_URL`의 포트를 쓴다.

시험이 환경 변수 `PG_CONTAINER_TOOLS_DIE_AFTER_BYTES`를 주면 `pg_restore`가 그 바이트 수만큼 SQL을
낸 뒤 죽는다(종료 코드 1). 도구가 되돌리는 도중에 죽는 경우를 흉내 낸다. 그만큼 내기 전에 도구가
끝났으면 종료 코드 97을 낸다(시험의 가정이 어긋난 것을 가리려는 것이다).
"""

import os
import subprocess
import sys
from urllib.parse import urlsplit

CONTAINER_ENV = "RAG_TEST_DATABASE_CONTAINER"
TEST_URL_ENV = "RAG_TEST_DATABASE_URL"
DIE_AFTER_ENV = "PG_CONTAINER_TOOLS_DIE_AFTER_BYTES"
CONTAINER_PORT = "5432"
SHORT_OUTPUT_EXIT = 97


def _docker(*arguments: str) -> str:
    done = subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, check=False, timeout=60
    )
    if done.returncode != 0:
        raise SystemExit(f"docker {arguments[0]} 실패: {done.stderr.strip()}")
    return done.stdout.strip()


def find_container(arguments: list[str]) -> str:
    named = os.environ.get(CONTAINER_ENV)
    if named:
        return named
    port = host_port(arguments)
    found = _docker("ps", "-q", "--no-trunc", "--filter", f"publish={port}").split()
    if len(found) != 1:
        raise SystemExit(f"포트 {port}를 연 컨테이너가 {len(found)}개다. 하나여야 한다")
    return found[0]


def container_address(container: str) -> str:
    template = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
    address = _docker("inspect", "-f", template, container)
    if not address:
        raise SystemExit("컨테이너의 주소를 찾지 못했다")
    return address


def rewrite_connection(arguments: list[str], container: str) -> list[str]:
    """`-h`의 값을 컨테이너의 주소로, `-p`의 값을 5432로 바꾼다."""
    rewritten = list(arguments)
    for index, argument in enumerate(rewritten[:-1]):
        if argument == "-h":
            rewritten[index + 1] = container_address(container)
        elif argument == "-p":
            rewritten[index + 1] = CONTAINER_PORT
    return rewritten


def host_port(arguments: list[str]) -> str:
    """컨테이너를 찾는 호스트의 포트. 접속하지 않는 `pg_restore`는 `-p`를 받지 못하므로 그때는
    테스트 데이터베이스의 접속 주소(`RAG_TEST_DATABASE_URL`)에 든 포트를 쓴다."""
    if "-p" in arguments:
        return arguments[arguments.index("-p") + 1]
    port = urlsplit(os.environ.get(TEST_URL_ENV, "")).port
    if port is None:
        raise SystemExit(f"-p도 {TEST_URL_ENV}도 없어 컨테이너를 찾을 수 없다")
    return str(port)


def main() -> int:
    tool, *arguments = sys.argv[1:]
    container = find_container(arguments)
    command = [
        "docker",
        "exec",
        "-i",
        "-e",
        "PGPASSWORD",
        container,
        tool,
        *rewrite_connection(arguments, container),
    ]
    die_after = os.environ.get(DIE_AFTER_ENV)
    if tool != "pg_restore" or die_after is None:
        return subprocess.run(command, check=False).returncode
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    assert process.stdout is not None
    wanted = int(die_after)
    data = process.stdout.read(wanted)
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    process.kill()
    process.wait()
    # 정한 바이트만큼 내기 전에 끝났으면 중간에 죽은 것이 아니므로 다른 코드로 알려 시험이 가린다.
    return 1 if len(data) == wanted else SHORT_OUTPUT_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
