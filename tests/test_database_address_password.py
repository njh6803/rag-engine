"""데이터베이스 주소의 모양이 틀려도 관리 명령이 비밀번호를 보이지 않는다(core 티켓 23, 원칙 V).

배포용 `compose.yaml`은 `.env`의 `POSTGRES_PASSWORD`를 주소에 그대로 끼운다. 비밀번호에 `@`가 들면
주소를 읽는 쪽이 비밀번호의 뒷부분을 호스트나 포트로 읽고, 그 오류의 글에 비밀번호의 조각이 든다.

관리 명령을 실제로 실행한다(명세 Testing Decisions ②). 명령이 예외를 놓치면 `main`이 그 예외를
그대로 올려 시험이 빨개지므로, 오류 추적 글을 내지 않는다는 것도 함께 본다. 지금 통하는 비밀번호는
테스트 PostgreSQL에 그 비밀번호의 사용자를 만들어 실제로 붙여 본다. 비밀번호는 모두 가짜다.
"""

import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from rag_engine.main import main

# `@`가 들어 어느 명령도 바르게 읽지 못하는 비밀번호. 지금 어디에서도 통하지 않는다.
BROKEN_PASSWORDS = [
    "pa@DUMMY",
    "pa@ss:DUMMY",
    "pa@ss/DUMMY",
    "pa@ss?DUMMY",
    "pa@ss?DUMMY=z",
    "pa@[DUMMY]x",
]
# 데이터베이스에 붙는 쪽은 바르게 읽고 백업 도구에 넘기는 쪽만 읽지 못하는 비밀번호. 첫머리가 숫자인
# 것은 그 숫자가 포트로 읽혀 오류 없이 다른 곳을 가리키는 꼴이고, 전각 골뱅이는 읽는 쪽의 오류 글에
# 비밀번호가 통째로 든다.
UNREADABLE_BY_TOOLS = [
    "pa/DUMMY",
    "pa#DUMMY",
    "pa?DUMMY",
    "50999/DUMMY",
    "/DUMMY",
    "pa＠DUMMY",
    "pa[DUMMY",
]
# 어느 쪽이든 바르게 읽는 비밀번호.
READABLE_PASSWORDS = ["pa:DUMMY", "pa%DUMMY", "pa%40DUMMY", "pa%2FDUMMY"]

BACKUP_NAME = "rag-engine-20261206T170000Z-now.backup"
COMMANDS = {
    "migrate": ["migrate"],
    "serve": ["serve"],
    "worker": ["worker"],
    "backup list": ["backup", "list"],
    "backup create": ["backup", "create"],
    "backup delete": ["backup", "delete", BACKUP_NAME],
    "backup restore": ["backup", "restore", BACKUP_NAME, "--yes"],
    "rotate-signing-key": ["rotate-signing-key"],
    "bootstrap-token": ["bootstrap-token"],
    "create-system-admin": ["create-system-admin", "kim"],
    "ingest": ["ingest", "."],
}
DATABASE_ONLY_COMMANDS = [
    "migrate",
    "serve",
    "backup list",
    "rotate-signing-key",
    "bootstrap-token",
]
TOOL_COMMANDS = ["worker", "backup create", "backup restore"]


def _shown_pieces(text: str, password: str) -> list[str]:
    """글에 낱말로 보이는 비밀번호의 조각. 낱말로 보는 까닭은 `pa`가 `packages` 같은 멀쩡한 말에도
    들어서다. 경계는 영문과 숫자로만 가른다. 한글까지 낱말로 세면 조사가 붙은 조각(`DUMMY은`)을
    놓친다. `%40`처럼 바꿔 적은 비밀번호는 푼 글자의 조각도 본다."""
    pieces = {*re.findall(r"\w+", password), *re.findall(r"\w+", unquote(password))}
    assert pieces, "비밀번호에서 조각을 하나도 찾지 못했다"
    return [piece for piece in pieces if re.search(rf"\b{re.escape(piece)}\b", text, re.ASCII)]


def _run(capfd: pytest.CaptureFixture[str], arguments: list[str]) -> tuple[int, str, str]:
    """명령을 돌려 종료 코드, 표준 출력, 표준 오류를 낸다."""
    try:
        main(arguments)
        code = 0
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    captured = capfd.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def launched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """서버와 작업자가 뜨는 자리. 실제로 뜨면 시험이 끝나지 않으므로 떴다는 것만 적고 돌아온다."""
    names: list[str] = []

    def serve_http(*args: object, **kwargs: object) -> None:
        names.append("serve")

    async def serve_jobs(*args: object, **kwargs: object) -> None:
        names.append("worker")

    monkeypatch.setattr("rag_engine.main.uvicorn.run", serve_http)
    monkeypatch.setattr("rag_engine.worker.assembly.serve", serve_jobs)
    return names


@pytest.fixture
def use_password(
    seeded_command_environment: str, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[str], None]]:
    """그 비밀번호의 사용자를 테스트 PostgreSQL에 만들고, 비밀번호를 주소에 글자 그대로 끼워 명령의
    환경에 둔다. `%40` 꼴은 주소를 읽는 쪽이 푸는 글자라 사용자는 푼 비밀번호로 만든다."""
    role = f"address_{uuid4().hex}"
    name = sql.Identifier(role)

    def use(password: str) -> None:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(
                sql.SQL("CREATE ROLE {} LOGIN SUPERUSER PASSWORD {}").format(
                    name, sql.Literal(unquote(password))
                )
            )
        place = seeded_command_environment.rpartition("@")[2]
        monkeypatch.setenv("RAG_DATABASE_URL", f"postgresql://{role}:{password}@{place}")

    yield use
    with psycopg.connect(seeded_command_environment, autocommit=True) as admin:
        admin.execute(sql.SQL("REASSIGN OWNED BY {} TO CURRENT_USER").format(name))
        admin.execute(sql.SQL("DROP ROLE {}").format(name))


@pytest.mark.parametrize("password", BROKEN_PASSWORDS)
@pytest.mark.parametrize("command", COMMANDS)
def test_비밀번호의_골뱅이가_주소를_깨뜨리면_어느_명령이든_설정_이름만_알리고_끝난다(
    command_environment: None,
    launched: list[str],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    command: str,
    password: str,
) -> None:
    monkeypatch.setenv("RAG_DATABASE_URL", f"postgresql://rag:{password}@127.0.0.1:1/ragdb")

    code, out, err = _run(capfd, COMMANDS[command])

    assert code == 1
    assert err.startswith("설정 오류: RAG_DATABASE_URL"), err
    assert _shown_pieces(out + err, password) == []
    # 서버를 띄우기 전의 확인이 이 오류를 서명 키의 글로 바꾸면 운영자가 엉뚱한 곳을 고친다.
    assert "서명 키" not in err
    assert launched == []


@pytest.mark.parametrize("password", UNREADABLE_BY_TOOLS + READABLE_PASSWORDS)
@pytest.mark.parametrize("command", DATABASE_ONLY_COMMANDS)
def test_골뱅이가_아닌_글자가_든_비밀번호는_데이터베이스만_쓰는_명령에서_그대로_통한다(
    use_password: Callable[[str], None],
    launched: list[str],
    capfd: pytest.CaptureFixture[str],
    command: str,
    password: str,
) -> None:
    use_password(password)

    code, out, err = _run(capfd, COMMANDS[command])

    assert code == 0, err
    assert launched == (["serve"] if command == "serve" else [])
    assert _shown_pieces(out + err, password) == []


@pytest.mark.parametrize("password", UNREADABLE_BY_TOOLS)
@pytest.mark.parametrize("command", TOOL_COMMANDS)
def test_백업_도구가_읽지_못하는_비밀번호면_그_도구를_쓰는_명령은_설정_이름만_알리고_끝난다(
    use_password: Callable[[str], None],
    launched: list[str],
    capfd: pytest.CaptureFixture[str],
    command: str,
    password: str,
) -> None:
    use_password(password)

    code, out, err = _run(capfd, COMMANDS[command])

    assert code == 1
    assert err.startswith("설정 오류: RAG_DATABASE_URL"), err
    assert _shown_pieces(out + err, password) == []
    assert launched == []


@pytest.mark.parametrize("password", READABLE_PASSWORDS)
def test_어느_쪽이든_바르게_읽는_비밀번호면_작업자가_그대로_뜬다(
    use_password: Callable[[str], None],
    launched: list[str],
    capfd: pytest.CaptureFixture[str],
    password: str,
) -> None:
    use_password(password)

    code, out, err = _run(capfd, COMMANDS["worker"])

    assert code == 0, err
    assert launched == ["worker"]
    assert _shown_pieces(out + err, password) == []


@pytest.mark.parametrize("password", BROKEN_PASSWORDS + UNREADABLE_BY_TOOLS)
def test_주소가_깨진_설치에서도_진단_묶음을_만들고_찍고_지운다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    password: str,
) -> None:
    folder = tmp_path / "diag"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))
    monkeypatch.setenv("RAG_DATABASE_URL", f"postgresql://rag:{password}@127.0.0.1:1/ragdb")
    # 이름을 푸는 일을 기다리지 않게 아무것도 듣지 않는 포트를 가리킨다.
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", "http://127.0.0.1:1")

    created, name, progress = _run(capfd, ["diag", "create"])
    bundle = (folder / name.strip()).read_text(encoding="utf-8")
    listed, lines, list_error = _run(capfd, ["diag", "list"])
    deleted, _, delete_error = _run(capfd, ["diag", "delete", name.strip()])

    assert (created, listed, deleted) == (0, 0, 0)
    assert lines.startswith(name.strip())
    assert os.listdir(folder) == []
    # 닿지 못한 것으로 적고, 마이그레이션은 확인하다 터진 것(`internal_error`)이 아니라 막힌 것이다.
    assert '"code": "database_unreachable"' in bundle
    assert '"code": "internal_error"' not in bundle
    everything = progress + bundle + list_error + delete_error
    assert _shown_pieces(everything, password) == []
