"""tools/run_checks.py 의 시험용 Qdrant 준비(qdrant-search 티켓 07).

데이터베이스 준비(`test_run_checks_database.py`)와 같은 모양이다. 답하는지는 TCP 연결이 아니라
`/readyz` 의 200 으로 본다. Docker 의 포트 전달은 안쪽 서버가 없어도 연결을 받기 때문이다. 진짜
Docker 로 띄우는 길은 커밋 훅을 돌려 확인한다.
"""

from __future__ import annotations

import contextlib
import os
import re
import socket
import subprocess
import sys
import threading
from collections.abc import Callable, Generator
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from tools.run_checks import (
    CHECKS,
    COMPOSE_FILE,
    TEST_DATABASE_ENV,
    TEST_QDRANT_API_KEY,
    TEST_QDRANT_API_KEY_ENV,
    TEST_QDRANT_URL,
    TEST_QDRANT_URL_ENV,
    DatabaseNotReady,
    Outcome,
    prepare_test_database,
    prepare_test_qdrant,
    qdrant_answers,
    qdrant_problem,
)

from tools import run_checks

ROOT = Path(__file__).resolve().parents[2]


@contextlib.contextmanager
def _답하는_서버(reply: bytes | None) -> Generator[int]:
    """연결마다 요청을 읽고 `reply` 로 답하는 서버. `reply` 가 None 이면 읽지 않고 끊는다."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    server.settimeout(0.2)
    stop = threading.Event()

    def serve() -> None:
        while not stop.is_set():
            try:
                conn, _ = server.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with conn:
                if reply is None:
                    continue
                conn.settimeout(2)
                with contextlib.suppress(OSError):
                    conn.recv(1024)
                    conn.sendall(reply)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield server.getsockname()[1]
    finally:
        stop.set()
        server.close()
        thread.join(timeout=5)


def _닫힌_포트() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _글(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def _CI_잡(name: str) -> str:
    match = re.search(
        rf"^  {re.escape(name)}:\n(.*?)(?=^ {{0,2}}[^\s#]|\Z)",
        _글(".github", "workflows", "ci.yml"),
        re.DOTALL | re.MULTILINE,
    )
    assert match is not None, f"{name} 잡을 찾지 못했다"
    return match.group(1)


def test_readyz_에_200_으로_답하는_서버는_답하는_Qdrant다() -> None:
    with _답하는_서버(b"HTTP/1.1 200 OK\r\ncontent-length: 0\r\n\r\n") as port:
        assert qdrant_answers("127.0.0.1", port)


@pytest.mark.parametrize(
    "reply",
    [b"HTTP/1.1 503 Service Unavailable\r\n\r\n", b"N", b""],
)
def test_200_이_아닌_답은_답하는_Qdrant가_아니다(reply: bytes) -> None:
    with _답하는_서버(reply) as port:
        assert not qdrant_answers("127.0.0.1", port)


def test_연결을_받고_바로_끊는_포트는_답하는_Qdrant가_아니다() -> None:
    with _답하는_서버(None) as port:
        assert not qdrant_answers("127.0.0.1", port)


def test_닫힌_포트는_답하는_Qdrant가_아니다() -> None:
    assert not qdrant_answers("127.0.0.1", _닫힌_포트())


def test_기본_주소와_키는_compose_의_포트와_키를_가리킨다() -> None:
    compose = _글(COMPOSE_FILE)
    parts = urlsplit(TEST_QDRANT_URL)

    assert parts.scheme == "http" and parts.hostname == "127.0.0.1"
    assert f'"127.0.0.1:{parts.port}:6333"' in compose
    assert f"QDRANT__SERVICE__API_KEY: {TEST_QDRANT_API_KEY}" in compose


@pytest.mark.parametrize("job_name", ["python", "e2e"])
def test_CI_잡은_Qdrant를_서비스_컨테이너로_띄우고_주소와_키를_넘긴다(job_name: str) -> None:
    job = _CI_잡(job_name)
    parts = urlsplit(TEST_QDRANT_URL)

    assert re.search(r"^ {6}qdrant:\n", job, re.MULTILINE), "services 에 qdrant 가 없다"
    assert f"QDRANT__SERVICE__API_KEY: {TEST_QDRANT_API_KEY}" in job
    assert "- 6333:6333" not in job, "서비스의 포트는 127.0.0.1 에만 연다"
    assert "- 127.0.0.1:6333:6333" in job
    assert f"{TEST_QDRANT_URL_ENV}: {parts.scheme}://127.0.0.1:6333" in job
    assert f"{TEST_QDRANT_API_KEY_ENV}: {TEST_QDRANT_API_KEY}" in job


def _순서대로_답하는(sequence: list[bool]) -> Callable[[str, int], bool]:
    calls = iter(sequence)
    last = sequence[-1]

    def answers(host: str, port: int) -> bool:
        return next(calls, last)

    return answers


def _띄우기_기록() -> tuple[list[str], Callable[[], None]]:
    started: list[str] = []
    return started, lambda: started.append("띄움")


def test_준비는_주소가_없고_기본_서버가_답하면_기본_주소와_키를_돌려준다() -> None:
    started, start = _띄우기_기록()

    result = prepare_test_qdrant({}, start_server=start, is_up=_순서대로_답하는([True]))

    assert result == (TEST_QDRANT_URL, TEST_QDRANT_API_KEY)
    assert started == []


def test_준비는_넘긴_주소와_키를_그대로_돌려준다() -> None:
    environ = {
        TEST_QDRANT_URL_ENV: "http://qdrant.example:9999",
        TEST_QDRANT_API_KEY_ENV: "given-key",
    }

    result = prepare_test_qdrant(environ, start_server=lambda: None, is_up=_순서대로_답하는([True]))

    assert result == ("http://qdrant.example:9999", "given-key")


def test_준비는_기본_서버가_안_보이면_compose_로_띄운다() -> None:
    started, start = _띄우기_기록()

    result = prepare_test_qdrant({}, start_server=start, is_up=_순서대로_답하는([False, True]))

    assert result == (TEST_QDRANT_URL, TEST_QDRANT_API_KEY)
    assert started == ["띄움"]


def test_준비는_띄웠는데도_서버가_안_보이면_실패다() -> None:
    _, start = _띄우기_기록()

    with pytest.raises(DatabaseNotReady) as info:
        prepare_test_qdrant({}, start_server=start, is_up=_순서대로_답하는([False, False]))

    assert "127.0.0.1:56333" in str(info.value)


def test_준비는_다른_주소가_안_보이면_띄우지_않고_알린다() -> None:
    started, start = _띄우기_기록()
    environ = {
        TEST_QDRANT_URL_ENV: "http://qdrant.example:9999",
        TEST_QDRANT_API_KEY_ENV: "secret-key",
    }

    with pytest.raises(DatabaseNotReady) as info:
        prepare_test_qdrant(environ, start_server=start, is_up=_순서대로_답하는([False]))

    assert started == []
    assert "qdrant.example:9999" in str(info.value)
    assert "secret-key" not in str(info.value)
    assert "\n" not in str(info.value)


def test_준비는_모양이_틀린_주소의_값을_밝히지_않고_실패한다() -> None:
    with pytest.raises(DatabaseNotReady) as info:
        prepare_test_qdrant(
            {TEST_QDRANT_URL_ENV: "ftp://u:secret@h/x"},
            start_server=lambda: None,
            is_up=_순서대로_답하는([True]),
        )

    assert "secret" not in str(info.value)
    assert TEST_QDRANT_URL_ENV in str(info.value)


def test_https_주소는_받지_않는다() -> None:
    """준비 판정은 평문 소켓으로 `/readyz`를 묻는다. 시험용 Qdrant는 http로만 띄운다."""
    environ = {
        TEST_QDRANT_URL_ENV: "https://127.0.0.1:56333",
        TEST_QDRANT_API_KEY_ENV: "key",
    }

    problem = qdrant_problem(environ)

    assert problem is not None
    assert "http://" in problem


@pytest.mark.parametrize("missing", [TEST_QDRANT_URL_ENV, TEST_QDRANT_API_KEY_ENV])
def test_주소나_키가_없으면_띄우는_길을_한_줄로_알린다(missing: str) -> None:
    environ = {TEST_QDRANT_URL_ENV: TEST_QDRANT_URL, TEST_QDRANT_API_KEY_ENV: "key"}
    del environ[missing]

    problem = qdrant_problem(environ)

    assert problem is not None
    assert "\n" not in problem
    assert missing in problem
    assert COMPOSE_FILE in problem


def test_Qdrant가_답하지_않으면_주소를_알린다() -> None:
    port = _닫힌_포트()
    environ = {
        TEST_QDRANT_URL_ENV: f"http://127.0.0.1:{port}",
        TEST_QDRANT_API_KEY_ENV: "key",
    }

    problem = qdrant_problem(environ)

    assert problem is not None
    assert f"127.0.0.1:{port}" in problem


def test_Qdrant가_답하면_문제가_없다() -> None:
    with _답하는_서버(b"HTTP/1.1 200 OK\r\n\r\n") as port:
        environ = {
            TEST_QDRANT_URL_ENV: f"http://127.0.0.1:{port}",
            TEST_QDRANT_API_KEY_ENV: "key",
        }

        assert qdrant_problem(environ) is None


def test_준비는_키가_그_서버의_것인지_보지_않는다() -> None:
    # 못 보는 것 (1). 틀린 키도 그대로 넘긴다.
    environ = {TEST_QDRANT_API_KEY_ENV: "wrong-key"}

    url, key = prepare_test_qdrant(environ, is_up=lambda _host, _port: True)

    assert (url, key) == (TEST_QDRANT_URL, "wrong-key")


def test_러너가_Qdrant를_띄울_때는_qdrant_서비스만_띄운다(monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[tuple[str, ...]] = []

    def run_one(check: run_checks.Check, cwd: Path) -> Outcome:
        commands.append(check.command)
        return Outcome(check, passed=True, output=b"", seconds=0.0)

    monkeypatch.setattr(run_checks, "run_one", run_one)

    def which(_name: str) -> str:
        return "docker"

    monkeypatch.setattr(run_checks.shutil, "which", which)
    answers = iter([False, True])

    prepare_test_qdrant({}, is_up=lambda _host, _port: next(answers))

    assert commands == [("docker", "compose", "-f", COMPOSE_FILE, "up", "-d", "--wait", "qdrant")]


def test_러너가_PostgreSQL을_띄울_때는_postgres_서비스만_띄운다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[tuple[str, ...]] = []

    def run_one(check: run_checks.Check, cwd: Path) -> Outcome:
        commands.append(check.command)
        return Outcome(check, passed=True, output=b"", seconds=0.0)

    monkeypatch.setattr(run_checks, "run_one", run_one)

    def which(_name: str) -> str:
        return "docker"

    monkeypatch.setattr(run_checks.shutil, "which", which)
    answers = iter([False, True])

    prepare_test_database({}, is_up=lambda _host, _port: next(answers))

    assert commands == [("docker", "compose", "-f", COMPOSE_FILE, "up", "-d", "--wait", "postgres")]


def test_CLI_는_Qdrant가_안_보이면_test_qdrant_실패를_찍고_1로_끝난다(tmp_path: Path) -> None:
    port = _닫힌_포트()
    skips = [check.id for check in CHECKS if check.id != "pytest"]
    env = {
        **os.environ,
        "PATH": str(tmp_path),
        "SKIP": ",".join(skips),
        TEST_DATABASE_ENV: f"postgresql://u:p@localhost:{port}/x",
        TEST_QDRANT_URL_ENV: f"http://localhost:{port}",
    }

    process = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "run_checks.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env=env,
        check=False,
        timeout=120,
    )

    assert process.returncode == 1, process.stdout + process.stderr
    assert any(
        line.startswith("test-qdrant") and "Failed" in line for line in process.stdout.splitlines()
    ), process.stdout
    assert f"{TEST_QDRANT_URL_ENV} 가 가리키는 localhost:{port} 가 답하지 않는다" in process.stdout


def _중첩_pytest(extra: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Qdrant 시험 파일 하나로 pytest 를 한 번 더 띄워 픽스처가 skip 대신 실패하는지 본다."""
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in (TEST_QDRANT_URL_ENV, TEST_QDRANT_API_KEY_ENV)
        and not key.startswith("PYTEST_XDIST")
    }
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_test_qdrant.py",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env={**env, **extra},
        check=False,
        timeout=300,
    )


def test_주소가_없으면_Qdrant_시험은_skip_이_아니라_실패하고_띄우는_길을_알린다() -> None:
    process = _중첩_pytest({})

    assert process.returncode == 1, process.stdout + process.stderr
    assert "skipped" not in process.stdout
    assert f"{TEST_QDRANT_URL_ENV} 가 없다" in process.stdout
    assert COMPOSE_FILE in process.stdout
