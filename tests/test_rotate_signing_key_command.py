"""`rag-engine rotate-signing-key`는 로그인 증표의 서명 키를 새로 바꾸고, `rag-engine migrate`는
키를 넣어 두되 있으면 그대로 둔다(admin 명세 "서명 키와 로그인을 끊는 일", "관리 명령").

관리 명령을 실제로 실행한다(명세 Testing Decisions ②). 로그인 기록의 줄은 표에서 읽어 종류와 비운
칸을 본다.
"""

import psycopg
import pytest

from rag_engine.main import main

ROTATED_NOTICE = (
    "도는 서버는 키를 다시 읽으면 길어야 10초 안에 새 키를 씁니다."
    " 다시 읽지 못하는 동안은 옛 키를 쓰고 서버 로그에 경고를 남깁니다"
)


def _keys(database_url: str) -> list[bytes]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        return [bytes(key) for (key,) in connection.execute("SELECT key FROM signing_keys")]


def _events(database_url: str) -> list[tuple[str, str | None, str | None, str | None]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        return connection.execute(
            "SELECT kind, target_account, actor_account, remote_address FROM login_events"
            " ORDER BY id"
        ).fetchall()


def _run(arguments: list[str]) -> int:
    try:
        main(arguments)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else 1
    return 0


def test_migrate는_빈_데이터베이스에_32바이트_서명_키_하나를_넣는다(
    command_environment: None, empty_database_url: str
) -> None:
    assert _run(["migrate"]) == 0

    (key,) = _keys(empty_database_url)
    assert len(key) == 32


def test_migrate를_두_번_돌려도_서명_키가_그대로다(
    command_environment: None, empty_database_url: str
) -> None:
    _run(["migrate"])
    (before,) = _keys(empty_database_url)

    assert _run(["migrate"]) == 0

    assert _keys(empty_database_url) == [before]


def test_서명_키를_바꾼_뒤_migrate를_돌려도_바꾼_키가_남는다(
    command_environment: None, empty_database_url: str
) -> None:
    _run(["migrate"])
    _run(["rotate-signing-key"])
    (rotated,) = _keys(empty_database_url)

    _run(["migrate"])

    assert _keys(empty_database_url) == [rotated]


def test_서명_키를_바꾸면_새_32바이트_키로_한_줄만_남는다(
    seeded_command_environment: str,
) -> None:
    (before,) = _keys(seeded_command_environment)

    assert _run(["rotate-signing-key"]) == 0

    (after,) = _keys(seeded_command_environment)
    assert len(after) == 32
    assert after != before


def test_서명_키를_바꾸면_도는_서버가_다시_읽는_시간을_알린다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(["rotate-signing-key"])

    assert ROTATED_NOTICE in capsys.readouterr().out


def test_명령의_출력에_서명_키가_없다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(["rotate-signing-key"])
    (key,) = _keys(seeded_command_environment)

    output = capsys.readouterr()

    assert key.hex() not in output.out + output.err
    assert key.decode("latin-1") not in output.out + output.err


def test_서명_키를_바꾼_일이_로그인_기록에_계정과_접속_주소를_비운_채_한_줄_남는다(
    seeded_command_environment: str,
) -> None:
    _run(["rotate-signing-key"])
    _run(["rotate-signing-key"])

    assert _events(seeded_command_environment) == [
        ("signing_key_rotated", None, None, None),
        ("signing_key_rotated", None, None, None),
    ]


def test_서명_키를_바꿔도_로그인은_끊지_않는다(seeded_command_environment: str) -> None:
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO operator_accounts (name, tier, created_at) VALUES ('kim', 'admin', now())"
        )
        connection.execute(
            "INSERT INTO login_sessions (id, account_name, logged_in_at, last_refreshed_at)"
            " VALUES (gen_random_uuid(), 'kim', now(), now())"
        )

    _run(["rotate-signing-key"])

    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        assert connection.execute("SELECT revoked_at FROM login_sessions").fetchall() == [(None,)]


def test_표가_없으면_먼저_migrate를_돌리라고_알리고_종료_코드_1이다(
    command_environment: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(["rotate-signing-key"]) == 1

    assert "rag-engine migrate" in capsys.readouterr().err
