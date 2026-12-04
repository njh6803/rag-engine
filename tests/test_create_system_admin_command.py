"""`rag-engine create-system-admin <계정 이름>`은 서버 기계에서 첫 운영자 계정을 만들고, 같은
이름으로 다시 치면 비밀번호를 다시 정한다(admin 명세 "관리 명령", 스토리 3, 5).

관리 명령을 실제로 실행한다(명세 Testing Decisions ②). 계정은 저장소 포트로 읽고, 표의 줄을 직접
읽는 것은 로그인 기록과 로그인을 끊는 일을 보는 데에만 쓴다. 로그인은 04가 본다.
"""

import io
import sys
from collections.abc import Callable
from uuid import UUID

import httpx
import psycopg
import pytest
from tests.harness import RunningServer

from rag_engine.adapters.password_hasher import Argon2PasswordHasher
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorAccount, OperatorTier
from rag_engine.main import main

PASSWORD = "Abcdef1!"
OTHER_PASSWORD = "Zyxwvu9#"

type Stdin = Callable[[str], None]


@pytest.fixture
def stdin(monkeypatch: pytest.MonkeyPatch) -> Stdin:
    """터미널이 아닌 표준 입력(스크립트로 설치하는 길)에 글을 넣는다."""

    def feed(text: str) -> None:
        monkeypatch.setattr(sys, "stdin", io.StringIO(text))

    return feed


async def _read_account(database_url: str, name: str) -> OperatorAccount | None:
    engine = create_engine(database_url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            return await transaction.operators.get_account(name)
    finally:
        await engine.dispose()


def _account(database_url: str, name: str) -> OperatorAccount | None:
    return run_in_selector_loop(_read_account(database_url, name))


def _login_events(database_url: str) -> list[tuple[str, str | None, str | None, str | None]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        return connection.execute(
            "SELECT kind, target_account, actor_account, remote_address FROM login_events"
            " ORDER BY id"
        ).fetchall()


def _accounts_count(database_url: str) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute("SELECT count(*) FROM operator_accounts").fetchone()
    assert row is not None
    count: int = row[0]
    return count


def _run(arguments: list[str]) -> int:
    """명령을 돌리고 종료 코드를 낸다. 정상 종료는 0이다."""
    try:
        main(arguments)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else 1
    return 0


def _output(capsys: pytest.CaptureFixture[str]) -> str:
    captured = capsys.readouterr()
    return captured.out + captured.err


def test_표준_입력의_비밀번호로_시스템_관리자_계정을_만든다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")

    assert _run(["create-system-admin", "root"]) == 0

    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert account.tier is OperatorTier.SYSTEM_ADMIN
    assert account.password_hash is not None
    assert Argon2PasswordHasher().verify(account.password_hash, PASSWORD)
    assert (account.disabled_at, account.failed_attempts, account.locked_until) == (None, 0, None)


def test_이름의_영문_대문자는_소문자로_바꿔_만든다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")

    assert _run(["create-system-admin", "Root.Admin"]) == 0

    assert _account(seeded_command_environment, "root.admin") is not None


def test_표준_입력의_줄바꿈_앞뒤_공백은_비밀번호로_센다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + " \r\n")

    assert _run(["create-system-admin", "root"]) == 0

    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert account.password_hash is not None
    hasher = Argon2PasswordHasher()
    assert hasher.verify(account.password_hash, PASSWORD + " ")
    assert not hasher.verify(account.password_hash, PASSWORD)


def test_비밀번호는_정규화한_글로_해시한다(seeded_command_environment: str, stdin: Stdin) -> None:
    stdin("Ａbcdef1!\n")

    assert _run(["create-system-admin", "root"]) == 0

    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert account.password_hash is not None
    assert Argon2PasswordHasher().verify(account.password_hash, "Abcdef1!")


def test_만든_일이_로그인_기록에_한_계정과_접속_주소를_비운_채_한_줄_남는다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")

    _run(["create-system-admin", "root"])

    assert _login_events(seeded_command_environment) == [("system_admin_set", "root", None, None)]


def test_같은_이름으로_다시_치면_비밀번호가_바뀌고_옛_비밀번호는_맞지_않는다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    stdin(OTHER_PASSWORD + "\n")

    assert _run(["create-system-admin", "root"]) == 0

    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert account.password_hash is not None
    hasher = Argon2PasswordHasher()
    assert hasher.verify(account.password_hash, OTHER_PASSWORD)
    assert not hasher.verify(account.password_hash, PASSWORD)
    assert _accounts_count(seeded_command_environment) == 1


def test_다시_정하면_잠금과_틀린_횟수가_지워진다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(
            "UPDATE operator_accounts SET failed_attempts = 9,"
            " locked_until = '2099-01-01T00:00:00Z' WHERE name = 'root'"
        )
    stdin(OTHER_PASSWORD + "\n")

    _run(["create-system-admin", "root"])

    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert (account.failed_attempts, account.locked_until) == (0, None)


def test_다시_정하면_그_계정의_로그인이_모두_끊기고_다른_계정의_로그인은_남는다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO operator_accounts (name, tier, created_at) VALUES ('kim', 'admin', now())"
        )
        mine: list[UUID] = [new_id(), new_id()]
        others: UUID = new_id()
        for session_id, name in [(mine[0], "root"), (mine[1], "root"), (others, "kim")]:
            connection.execute(
                "INSERT INTO login_sessions (id, account_name, logged_in_at, last_refreshed_at)"
                " VALUES (%s, %s, now(), now())",
                [session_id, name],
            )
    stdin(OTHER_PASSWORD + "\n")

    _run(["create-system-admin", "root"])

    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        revoked = dict(
            connection.execute("SELECT id, revoked_at IS NOT NULL FROM login_sessions").fetchall()
        )
    assert revoked == {mine[0]: True, mine[1]: True, others: False}


def test_다시_정한_일도_로그인_기록에_한_줄_남는다(
    seeded_command_environment: str, stdin: Stdin
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    stdin(OTHER_PASSWORD + "\n")

    _run(["create-system-admin", "root"])

    assert _login_events(seeded_command_environment) == [
        ("system_admin_set", "root", None, None),
        ("system_admin_set", "root", None, None),
    ]


def test_다른_이름으로_치면_종료_코드_1이고_계정은_바뀌지_않는다(
    seeded_command_environment: str, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    before = _account(seeded_command_environment, "root")
    capsys.readouterr()
    stdin(OTHER_PASSWORD + "\n")

    assert _run(["create-system-admin", "someone"]) == 1

    assert _account(seeded_command_environment, "root") == before
    assert _account(seeded_command_environment, "someone") is None
    assert "시스템 관리자가 이미 있다" in _output(capsys)
    assert len(_login_events(seeded_command_environment)) == 1


def test_그_이름의_관리자가_이미_있으면_종료_코드_1이고_계정은_바뀌지_않는다(
    seeded_command_environment: str, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO operator_accounts (name, tier, created_at) VALUES ('kim', 'admin', now())"
        )
    before = _account(seeded_command_environment, "kim")
    stdin(PASSWORD + "\n")

    assert _run(["create-system-admin", "kim"]) == 1

    assert _account(seeded_command_environment, "kim") == before
    assert "관리자 계정이 이미 있다" in _output(capsys)
    assert _login_events(seeded_command_environment) == []


@pytest.mark.parametrize(
    "password",
    ["abc", "abcdefg1!", "Abcdefgh!", "Abcdefg12", "A1!" + "a" * 126, "Abcdef1!\x01", ""],
)
def test_규칙에_맞지_않는_비밀번호는_종료_코드_1이고_계정이_생기지_않는다(
    seeded_command_environment: str,
    stdin: Stdin,
    capsys: pytest.CaptureFixture[str],
    password: str,
) -> None:
    stdin(password + "\n")

    assert _run(["create-system-admin", "root"]) == 1

    assert _accounts_count(seeded_command_environment) == 0
    assert _login_events(seeded_command_environment) == []
    assert "규칙" in _output(capsys)


def test_표준_입력이_비어_있으면_읽지_못했다고_알리고_종료_코드_1이다(
    seeded_command_environment: str, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin("")

    assert _run(["create-system-admin", "root"]) == 1

    assert _accounts_count(seeded_command_environment) == 0
    output = _output(capsys)
    assert "읽지 못했다" in output
    assert "규칙" not in output


def test_표준_입력의_인코딩이_UTF_8이_아니어도_비밀번호를_UTF_8로_읽는다(
    seeded_command_environment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # PYTHONUTF8을 끈 윈도 한글판은 표준 입력을 cp949로 읽는다. 브라우저는 비밀번호를 UTF-8로
    # 보내므로 그렇게 읽으면 그 계정으로 로그인하지 못한다.
    password = "Abcdef1!한글"
    raw = io.BytesIO((password + "\n").encode("utf-8"))
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(raw, encoding="cp949"))

    assert _run(["create-system-admin", "root"]) == 0

    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert account.password_hash is not None
    assert Argon2PasswordHasher().verify(account.password_hash, password)


@pytest.mark.parametrize("name", ["ab", "a b", "-abc", "관리자계정"])
def test_이름이_규칙에_맞지_않으면_종료_코드_1이고_계정이_생기지_않는다(
    seeded_command_environment: str, stdin: Stdin, name: str
) -> None:
    stdin(PASSWORD + "\n")

    # `--`로 이름을 옵션과 가른다. `-abc`는 이름 규칙이 거절하지만 `--` 없이는 인자 해석기가 먼저
    # 옵션으로 읽는다.
    assert _run(["create-system-admin", "--", name]) == 1

    assert _accounts_count(seeded_command_environment) == 0


def test_명령의_출력에_비밀번호가_없다(
    seeded_command_environment: str, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    stdin(OTHER_PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    stdin("tooshort\n")
    _run(["create-system-admin", "root"])
    stdin(OTHER_PASSWORD + "\n")
    _run(["create-system-admin", "other"])

    output = _output(capsys)

    for secret in (PASSWORD, OTHER_PASSWORD, "tooshort"):
        assert secret not in output


def test_터미널이면_글자가_보이지_않게_두_번_묻고_같으면_계정을_만든다(
    seeded_command_environment: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = iter([PASSWORD, PASSWORD])
    prompts: list[str] = []

    def ask(prompt: str = "") -> str:
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("rag_engine.main.getpass.getpass", ask)
    monkeypatch.setattr(sys, "stdin", _Terminal())

    assert _run(["create-system-admin", "root"]) == 0

    assert len(prompts) == 2
    account = _account(seeded_command_environment, "root")
    assert account is not None
    assert account.password_hash is not None
    assert Argon2PasswordHasher().verify(account.password_hash, PASSWORD)


def test_터미널에서_두_번이_다르면_종료_코드_1이고_계정이_생기지_않는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    answers = iter([PASSWORD, OTHER_PASSWORD])
    monkeypatch.setattr("rag_engine.main.getpass.getpass", lambda prompt="": next(answers))
    monkeypatch.setattr(sys, "stdin", _Terminal())

    assert _run(["create-system-admin", "root"]) == 1

    assert _accounts_count(seeded_command_environment) == 0
    output = _output(capsys)
    assert "다르" in output
    assert PASSWORD not in output
    assert OTHER_PASSWORD not in output


def test_만든_계정으로_로그인하고_비밀번호를_다시_정하면_새_비밀번호만_통한다(
    seeded_command_environment: str, stdin: Stdin, run_server: Callable[..., RunningServer]
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    server = run_server()
    login_url = server.base_url + "/api/v1/auth/login"

    first = httpx.post(login_url, json={"name": "root", "password": PASSWORD})
    stdin(OTHER_PASSWORD + "\n")
    assert _run(["create-system-admin", "root"]) == 0
    renewed = httpx.post(login_url, json={"name": "root", "password": OTHER_PASSWORD})
    old = httpx.post(login_url, json={"name": "root", "password": PASSWORD})

    assert (first.status_code, renewed.status_code, old.status_code) == (204, 204, 401)


def test_비밀번호를_다시_정하면_이전_로그인의_갱신도_401이다(
    seeded_command_environment: str, stdin: Stdin, run_server: Callable[..., RunningServer]
) -> None:
    stdin(PASSWORD + "\n")
    _run(["create-system-admin", "root"])
    server = run_server()
    refresh_url = server.base_url + "/api/v1/auth/refresh"
    first = httpx.post(
        server.base_url + "/api/v1/auth/login", json={"name": "root", "password": PASSWORD}
    )
    cookie = "; ".join(line.split(";", 1)[0] for line in first.headers.get_list("set-cookie"))
    before = httpx.post(refresh_url, headers={"Cookie": cookie})
    # 갱신이 번호를 바꾸므로 그 뒤의 쿠키로 다시 부르려면 새 번호를 받아 둔다.
    renewed_cookie = "; ".join(
        line.split(";", 1)[0] for line in before.headers.get_list("set-cookie")
    )

    stdin(OTHER_PASSWORD + "\n")
    assert _run(["create-system-admin", "root"]) == 0
    after = httpx.post(refresh_url, headers={"Cookie": renewed_cookie})

    assert (first.status_code, before.status_code, after.status_code) == (204, 204, 401)


def test_표가_없으면_먼저_migrate를_돌리라고_알리고_종료_코드_1이다(
    command_environment: None, stdin: Stdin, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin(PASSWORD + "\n")

    assert _run(["create-system-admin", "root"]) == 1

    assert "rag-engine migrate" in _output(capsys)


class _Terminal(io.StringIO):
    """터미널로 보이는 표준 입력(`isatty`가 참)."""

    def isatty(self) -> bool:
        return True
