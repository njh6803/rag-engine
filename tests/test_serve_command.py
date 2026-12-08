"""`rag-engine serve`는 설정이 어긋나면 서버를 띄우지 않고 종료 코드 1로 끝나고, 설정이 맞으면 같은
설정으로 앱을 띄워 우리 포매터로만 로그를 낸다(ADR 0014, 명세 "로그, 요청 ID, 지연 기록")."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psycopg
import pytest

from rag_engine.main import main

STARTUP_TIMEOUT_SECONDS = 30
SHUTDOWN_TIMEOUT_SECONDS = 15


def test_허용_호스트가_비면_종료_코드_1과_칸_이름을_내고_뜨지_않는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_ALLOWED_HOSTS", "")

    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    output = capsys.readouterr()
    assert caught.value.code == 1
    assert "RAG_ALLOWED_HOSTS" in output.err
    assert seeded_command_environment not in output.err + output.out


def test_모르는_시간대_이름이면_종료_코드_1과_칸_이름을_내고_뜨지_않는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_SCHEDULE_TIMEZONE", "Asia/Seol")

    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    output = capsys.readouterr()
    assert caught.value.code == 1
    assert "RAG_SCHEDULE_TIMEZONE" in output.err
    assert "Asia/Seol" not in output.err + output.out


def test_백업_폴더_설정이_없으면_종료_코드_1과_칸_이름을_내고_뜨지_않는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("RAG_BACKUP_DIR")

    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    output = capsys.readouterr()
    assert caught.value.code == 1
    assert "RAG_BACKUP_DIR" in output.err
    assert seeded_command_environment not in output.err + output.out


def test_백업_폴더가_없으면_종료_코드_1과_까닭을_내고_뜨지_않는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("RAG_BACKUP_DIR", str(tmp_path / "없는-폴더"))

    # 폴더 확인이 빠지면 서버가 실제로 떠 시험이 멈추므로, 뜨는 자리에서 바로 실패하게 한다.
    def launched(*args: object, **kwargs: object) -> None:
        raise AssertionError("백업 폴더가 없는데 서버를 띄웠다")

    monkeypatch.setattr("rag_engine.main.uvicorn.run", launched)

    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    output = capsys.readouterr()
    assert caught.value.code == 1
    assert "RAG_BACKUP_DIR" in output.err
    assert "폴더가 없다" in output.err
    assert seeded_command_environment not in output.err + output.out


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("RAG_LOGIN_TOKEN_MINUTES", "16"),
        ("RAG_LOGIN_IDLE_MINUTES", "4"),
        ("RAG_LOGIN_TOTAL_MINUTES", "44641"),
        ("RAG_LOGIN_TOKEN_MINUTES", "30"),  # 수명이 쉬는 시간(기본 30분)보다 짧지 않다
        ("RAG_LOGIN_TOTAL_MINUTES", "10"),  # 총 시간이 쉬는 시간(기본 30분)보다 짧다
    ],
)
def test_로그인_유지_시간이_범위를_벗어나면_종료_코드_1이고_뜨지_않는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
    value: str,
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    output = capsys.readouterr()
    assert caught.value.code == 1
    assert "설정 오류" in output.err
    assert seeded_command_environment not in output.err + output.out


def test_서명_키가_없으면_안내를_찍고_종료_코드_1이고_뜨지_않는다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute("DELETE FROM signing_keys")

    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    assert caught.value.code == 1
    assert "서명 키가 없다. `rag-engine migrate`를 먼저 돌린다" in capsys.readouterr().err


def test_표가_없는_데이터베이스도_migrate를_먼저_돌리라고_알리고_종료_코드_1이다(
    command_environment: None, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["serve"])

    assert caught.value.code == 1
    assert "rag-engine migrate" in capsys.readouterr().err


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def test_serve가_뜨면_JSON_Lines만_남기고_접근_로그에_쿼리_문자열을_싣지_않는다(
    seeded_command_environment: str,
) -> None:
    port = _free_port()
    # 자식은 부모 환경(`RAG_*`가 시험용으로 정리된 것)을 이어받는다. 파이프로 나가는 stdout이
    # UTF-8이고 버퍼 없이 나가야 강제로 끝내도 로그가 남는다.
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys; from rag_engine.main import main; main(sys.argv[1:])",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=environment,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while True:
            if process.poll() is not None:
                _, error = process.communicate(timeout=SHUTDOWN_TIMEOUT_SECONDS)
                pytest.fail(f"serve가 떠 있기 전에 끝났다: {error.decode()}")
            try:
                if httpx.get(f"{base_url}/health").status_code == 200:
                    break
            except httpx.TransportError:
                pass
            if time.monotonic() > deadline:
                pytest.fail(f"serve가 {STARTUP_TIMEOUT_SECONDS}초 안에 뜨지 않았다")
            time.sleep(0.2)
        httpx.get(f"{base_url}/health?key=비밀_문서_키")
        unauthenticated = httpx.get(f"{base_url}/api/v1/admin/tokens")
    finally:
        process.terminate()
        try:
            output, _ = process.communicate(timeout=SHUTDOWN_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate(timeout=SHUTDOWN_TIMEOUT_SECONDS)

    lines = [json.loads(line) for line in output.decode().splitlines() if line.strip()]
    assert unauthenticated.status_code == 401
    assert "uvicorn.access" not in {line["logger"] for line in lines}
    requests = [line for line in lines if line["event"] == "http_request"]
    assert [line["path"] for line in requests][-3:] == [
        "/health",
        "/health",
        "/api/v1/admin/tokens",
    ]
    assert "비밀" not in output.decode()
    assert seeded_command_environment not in output.decode()
