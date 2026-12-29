"""`rag-engine create-reader-token`은 검색만 할 수 있는 토큰을 만들고 `--replace`로 바꾼다
(api-port-and-reader-token 명세 "명령의 모양").

표준 출력은 토큰 한 줄뿐이고 안내와 거절의 까닭은 표준 오류로 간다. 명세의 안내 글 표를 그대로
옮겨 적어 글과 종료 코드를 함께 본다.
"""

import hashlib
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Coroutine, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from tests.harness import RunningServer
from tests.support.round_trip import TOKEN_PATH, RoundTrip, output, wire_stubs

from rag_engine.adapters.backup_command import UNREACHABLE, schema_mismatch_text
from rag_engine.adapters.postgres import token_store
from rag_engine.adapters.postgres.engine import run_in_selector_loop
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.domain.identifiers import new_id
from rag_engine.main import main

COMMAND: Final = "create-reader-token"
TOKEN_PATTERN: Final = re.compile(r"rag_[A-Za-z0-9_-]{43}")

CREATED: Final = (
    "읽기 토큰을 만들었습니다. 이 토큰은 다시 볼 수 없으니 지금 적어 두세요. 잃어버렸으면 같은"
    " 명령에 `--replace`를 붙여 다시 만드세요."
)
CREATED_NOTHING_REPLACED: Final = (
    "읽기 토큰을 만들었습니다. 지금 통하는 같은 이름의 읽기 토큰이 없어 회수한 것은 없습니다. 이"
    " 토큰은 다시 볼 수 없으니 지금 적어 두세요. 잃어버렸으면 같은 명령을 다시 치세요."
)
EXISTS: Final = (
    "같은 이름의 읽기 토큰이 이미 있어 아무것도 바꾸지 않았습니다. 그 토큰을 잃어버렸거나 새로"
    " 바꾸려면 `--replace`를 붙여 다시 치세요. 그러면 지금 쓰는 토큰은 바로 거부됩니다."
)
RESTRICTED: Final = (
    "같은 이름의 읽기 토큰 가운데 지식베이스 범위나 만료를 정한 것이 있어 아무것도 바꾸지"
    " 않았습니다. 이 명령이 만드는 토큰은 모든 지식베이스를 검색하고 만료가 없습니다. 그 토큰을"
    " 계속 쓰려면 다른 이름으로 만들고, 더 쓰지 않으려면 관리자 페이지의 '토큰' 화면에서 회수한 뒤"
    " 다시 치세요."
)
CHANGED: Final = (
    "그사이 다른 곳에서 같은 이름의 읽기 토큰을 만들거나 회수해 아무것도 바꾸지 않았습니다. 같은"
    " 명령이 두 번 돌지 않았는지 본 뒤 다시 치세요. `--replace`를 붙여 다시 치면 그사이 만든"
    " 토큰도 거부됩니다."
)
UNKNOWN: Final = (
    "데이터베이스가 오류를 냈거나 연결이 끊겨 토큰을 만들었는지 알 수 없습니다. 데이터베이스의"
    " 로그와 디스크에 남은 자리를 본 뒤 같은 명령을 다시 치고, 같은 이름의 토큰이 있다고 거절되면"
    " `--replace`를 붙이세요."
)
INTERRUPTED: Final = (
    "끊어서 멈췄습니다. 토큰을 만들었는지 알 수 없습니다. 같은 명령을 다시 치고, 같은 이름의 토큰이"
    " 있다고 거절되면 `--replace`를 붙이세요."
)
WRITE_FAILED: Final = (
    "토큰을 만들었지만 표준 출력에 쓰지 못했습니다. 그 토큰은 다시 볼 수 없으니 `--replace`를 붙여"
    " 다시 치세요."
)
BAD_NAME: Final = "이름은 UTF-8 글자로 1자에서 200자까지 적으세요"


def replaced_text(count: int) -> str:
    return (
        f"같은 이름의 읽기 토큰 {count}개를 회수하고 새로 만들었습니다. 회수한 토큰을 쓰던"
        " 프로그램은 새 토큰을 적을 때까지 검색이 거부됩니다. 새 토큰은 다시 볼 수 없으니 지금"
        " 적어 두세요."
    )


@dataclass(frozen=True, slots=True)
class Stored:
    name: str
    role: str
    token_hash: str
    knowledge_base_ids: tuple[UUID, ...]
    expires_at: datetime | None
    revoked_at: datetime | None

    @property
    def live(self) -> bool:
        return self.revoked_at is None and (
            self.expires_at is None or self.expires_at > datetime.now(UTC)
        )


def _stored(database_url: str) -> list[Stored]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT name, role, token_hash, knowledge_base_ids, expires_at, revoked_at"
            " FROM tokens ORDER BY id"
        ).fetchall()
    return [Stored(row[0], row[1], row[2], tuple(row[3]), row[4], row[5]) for row in rows]


def _insert(
    database_url: str,
    name: str,
    *,
    role: str = "reader",
    knowledge_base_ids: tuple[UUID, ...] = (),
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
) -> str:
    """관리자 페이지가 만든 것 같은 토큰 행 하나를 넣고 그 해시를 낸다."""
    token_hash = hashlib.sha256(f"rag_{uuid4().hex}".encode()).hexdigest()
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO tokens (id, name, token_hash, role, knowledge_base_ids, expires_at,"
            " revoked_at, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, now())",
            [new_id(), name, token_hash, role, list(knowledge_base_ids), expires_at, revoked_at],
        )
    return token_hash


@dataclass(frozen=True, slots=True)
class Ran:
    code: object
    out: str
    err: str


def _exit_code(arguments: list[str]) -> object:
    try:
        main(arguments)
    except SystemExit as exit_:
        return exit_.code
    return 0


def _run(capsys: pytest.CaptureFixture[str], *arguments: str) -> Ran:
    capsys.readouterr()
    code = _exit_code([COMMAND, *arguments])
    captured = capsys.readouterr()
    # 어느 실패에서도 트레이스백, 토큰, 접속 주소를 표준 오류에 싣지 않는다.
    assert "Traceback" not in captured.err
    assert TOKEN_PATTERN.search(captured.err) is None
    assert "postgresql" not in captured.err
    assert "secretpw" not in captured.err
    return Ran(code, captured.out, captured.err)


def _printed_token(ran: Ran) -> str:
    """표준 출력이 토큰 한 줄뿐인 것을 보고 그 토큰을 낸다."""
    token = ran.out.removesuffix("\n")
    assert TOKEN_PATTERN.fullmatch(token) is not None, f"토큰 한 줄이 아니다: {ran!r}"
    return token


def test_새_읽기_토큰을_찍고_그_해시만_저장한다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    ran = _run(capsys, "검색 앱")

    assert (ran.code, ran.err) == (0, CREATED + "\n")
    raw = _printed_token(ran)
    assert _stored(seeded_command_environment) == [
        Stored("검색 앱", "reader", hashlib.sha256(raw.encode()).hexdigest(), (), None, None)
    ]


def test_회수할_것이_없이_replace를_붙이면_새로_만들고_회수한_것이_없다고_알린다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    ran = _run(capsys, "검색 앱", "--replace")

    assert (ran.code, ran.err) == (0, CREATED_NOTHING_REPLACED + "\n")
    _printed_token(ran)
    assert [stored.live for stored in _stored(seeded_command_environment)] == [True]


def test_같은_이름의_읽기_토큰이_있으면_아무것도_바꾸지_않고_1로_끝난다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "검색 앱")
    before = _stored(seeded_command_environment)

    ran = _run(capsys, "검색 앱")

    assert ran == Ran(1, "", EXISTS + "\n")
    assert _stored(seeded_command_environment) == before


def test_replace는_옛_토큰을_회수하고_새_토큰을_만든다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    old = _printed_token(_run(capsys, "검색 앱"))

    ran = _run(capsys, "검색 앱", "--replace")

    assert (ran.code, ran.err) == (0, replaced_text(1) + "\n")
    new = _printed_token(ran)
    assert [(s.token_hash, s.live) for s in _stored(seeded_command_environment)] == [
        (hashlib.sha256(old.encode()).hexdigest(), False),
        (hashlib.sha256(new.encode()).hexdigest(), True),
    ]


def test_replace는_같은_이름의_읽기_토큰이_둘이면_둘_다_회수하고_2개라고_알린다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _insert(seeded_command_environment, "검색 앱")
    _insert(seeded_command_environment, "검색 앱")

    ran = _run(capsys, "검색 앱", "--replace")

    assert (ran.code, ran.err) == (0, replaced_text(2) + "\n")
    assert [s.live for s in _stored(seeded_command_environment)] == [False, False, True]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [([], CREATED), (["--replace"], CREATED_NOTHING_REPLACED)],
    ids=["새로", "replace"],
)
def test_회수되거나_만료된_읽기_토큰과_admin_토큰은_보지_않고_그대로_둔다(
    seeded_command_environment: str,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    message: str,
) -> None:
    past = datetime.now(UTC) - timedelta(hours=1)
    _insert(seeded_command_environment, "검색 앱", revoked_at=past)
    _insert(seeded_command_environment, "검색 앱", expires_at=past)
    _insert(seeded_command_environment, "검색 앱", role="admin")
    before = _stored(seeded_command_environment)

    ran = _run(capsys, "검색 앱", *arguments)

    assert (ran.code, ran.err) == (0, message + "\n")
    after = _stored(seeded_command_environment)
    assert after[:-1] == before
    assert (after[-1].role, after[-1].live) == ("reader", True)


@pytest.mark.parametrize("arguments", [[], ["--replace"]], ids=["새로", "replace"])
@pytest.mark.parametrize("restriction", ["범위", "만료"])
@pytest.mark.parametrize("plain_tokens", [0, 1], ids=["하나", "범위_없는_것과_함께"])
def test_범위나_만료를_정한_같은_이름의_읽기_토큰이_있으면_거절한다(
    seeded_command_environment: str,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
    restriction: str,
    plain_tokens: int,
) -> None:
    for _ in range(plain_tokens):
        _insert(seeded_command_environment, "검색 앱")
    _insert(
        seeded_command_environment,
        "검색 앱",
        knowledge_base_ids=(uuid4(),) if restriction == "범위" else (),
        expires_at=datetime.now(UTC) + timedelta(days=1) if restriction == "만료" else None,
    )
    before = _stored(seeded_command_environment)

    ran = _run(capsys, "검색 앱", *arguments)

    assert ran == Ran(1, "", RESTRICTED + "\n")
    assert _stored(seeded_command_environment) == before


def test_이름은_다듬지_않고_글자_그대로_견준다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "app")

    codes = [_run(capsys, name).code for name in (" app", "app ", "App")]

    assert codes == [0, 0, 0]
    assert [s.name for s in _stored(seeded_command_environment)] == ["app", " app", "app ", "App"]


@pytest.mark.parametrize("name", ["a", "가" * 200], ids=["1자", "200자"])
def test_1자와_200자_이름은_받는다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    assert _run(capsys, name).code == 0
    assert [s.name for s in _stored(seeded_command_environment)] == [name]


@pytest.mark.parametrize(
    "name", ["", "a" * 201, "앱\udcff"], ids=["빈_이름", "201자", "UTF-8로_못_옮기는_글자"]
)
def test_틀린_이름은_데이터베이스에_닿기_전에_종료_코드_2로_거절한다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    # 닿지 않는 주소라 데이터베이스를 먼저 보는 구현은 1로 끝난다.
    monkeypatch.setenv("RAG_DATABASE_URL", "postgresql://rag:secretpw@127.0.0.1:1/rag")

    ran = _run(capsys, name)

    assert (ran.code, ran.out) == (2, "")
    assert f"usage: rag-engine {COMMAND}" in ran.err
    assert BAD_NAME in ran.err
    assert _stored(seeded_command_environment) == []


def test_데이터베이스에_닿지_못하면_띄우라고_알리고_1로_끝난다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_DATABASE_URL", "postgresql://rag:secretpw@127.0.0.1:1/rag")

    assert _run(capsys, "검색 앱") == Ran(1, "", UNREACHABLE + "\n")


def test_모양_번호가_다르면_두_번호를_알리고_1로_끝난다(
    command_environment: None, capsys: pytest.CaptureFixture[str]
) -> None:
    ran = _run(capsys, "검색 앱")

    assert ran == Ran(1, "", schema_mismatch_text(None, head_revision()) + "\n")


def test_설정이_틀리면_값을_찍지_않고_1로_끝난다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("RAG_ALLOWED_HOSTS")

    ran = _run(capsys, "검색 앱")

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.startswith("설정 오류: ")
    assert "RAG_ALLOWED_HOSTS" in ran.err


_REFUSE_INSERT: Final = (
    "CREATE FUNCTION refuse_token() RETURNS trigger LANGUAGE plpgsql AS"
    " $$ BEGIN RAISE EXCEPTION 'refused'; END $$;"
    " CREATE TRIGGER refuse_token BEFORE INSERT ON tokens"
    " FOR EACH ROW EXECUTE FUNCTION refuse_token()"
)


def test_저장하는_동안_데이터베이스가_오류를_내면_옛_토큰이_남는다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _run(capsys, "검색 앱")
    before = _stored(seeded_command_environment)
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(_REFUSE_INSERT)

    ran = _run(capsys, "검색 앱", "--replace")

    assert ran == Ran(1, "", UNKNOWN + "\n")
    assert _stored(seeded_command_environment) == before


def test_모양_번호를_본_뒤_토큰을_읽다가_난_오류도_알_수_없다고_알린다(
    seeded_command_environment: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute("ALTER TABLE tokens RENAME COLUMN name TO renamed")

    assert _run(capsys, "검색 앱") == Ran(1, "", UNKNOWN + "\n")


@contextmanager
def _held_lock(database_url: str) -> Generator[Callable[[], None]]:
    """다른 연결이 토큰을 저장하는 잠금을 먼저 쥔다. 낸 함수를 부르거나 블록을 나가면 푼다."""
    with psycopg.connect(database_url, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", [token_store.READER_TOKEN_LOCK_KEY])

        def release() -> None:
            holder.execute("SELECT pg_advisory_unlock_all()")

        yield release


def _advisory_waiters(database_url: str) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
            " AND wait_event_type = 'Lock' AND wait_event = 'advisory'"
        ).fetchone()
    assert row is not None
    count: int = row[0]
    return count


def test_잠금을_한도까지_얻지_못하면_옛_토큰이_남고_알_수_없다고_알린다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _run(capsys, "검색 앱")
    before = _stored(seeded_command_environment)
    monkeypatch.setattr(token_store, "LOCK_TIMEOUT_SECONDS", 0.2)

    with _held_lock(seeded_command_environment):
        ran = _run(capsys, "검색 앱", "--replace")

    assert ran == Ran(1, "", UNKNOWN + "\n")
    assert _stored(seeded_command_environment) == before


@pytest.mark.parametrize("arguments", [[], ["--replace"]], ids=["새로", "replace"])
def test_같은_명령_둘이_겹치면_하나만_성공하고_살아_있는_토큰은_하나다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    if arguments:
        _run(capsys, "검색 앱")
    # 두 명령이 모두 기다리기 시작할 때까지 잠금을 쥐므로 기본 한도 안에 풀지 못할 수 있다.
    monkeypatch.setattr(token_store, "LOCK_TIMEOUT_SECONDS", 120)
    codes: list[object] = []
    command = [COMMAND, "검색 앱", *arguments]
    threads = [
        threading.Thread(target=lambda: codes.append(_exit_code(command)), daemon=True)
        for _ in range(2)
    ]
    capsys.readouterr()

    with _held_lock(seeded_command_environment) as release:
        # 하나씩 띄워, 앞 명령이 잠금을 기다리는 것을 본 뒤에 다음 명령을 띄운다.
        for started, thread in enumerate(threads, start=1):
            thread.start()
            deadline = time.monotonic() + 60
            while _advisory_waiters(seeded_command_environment) < started:
                assert thread.is_alive(), (
                    f"명령이 잠금을 기다리지 않고 끝났다: {codes} {capsys.readouterr()}"
                )
                assert time.monotonic() < deadline, "명령이 잠금을 기다리지 않는다"
                time.sleep(0.02)
        release()
        for thread in threads:
            thread.join(60)

    captured = capsys.readouterr()
    assert sorted(str(code) for code in codes) == ["0", "1"]
    assert captured.err.count(CHANGED) == 1
    assert len(TOKEN_PATTERN.findall(captured.out)) == 1
    assert [s.live for s in _stored(seeded_command_environment)].count(True) == 1


def test_Ctrl_C로_끊으면_알_수_없다고_알리고_1로_끝난다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def interrupted(coroutine: Coroutine[object, object, object]) -> int:
        coroutine.close()  # 돌지 않은 코루틴을 닫아 경고가 나지 않게 한다
        raise KeyboardInterrupt

    monkeypatch.setattr("rag_engine.main.run_in_selector_loop", interrupted)

    assert _run(capsys, "검색 앱") == Ran(1, "", INTERRUPTED + "\n")


def test_표준_출력에_쓰지_못하면_1로_끝나고_토큰은_저장돼_있어_replace로_다시_만든다(
    seeded_command_environment: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stderr = tmp_path / "stderr.txt"
    # 버퍼를 둔 표준 출력이어야 끝날 때 남은 글을 다시 쓰려다 종료 코드가 바뀌는 길까지 본다.
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONUNBUFFERED"}
    environment["PYTHONUTF8"] = "1"
    program = "import sys; from rag_engine.main import main; main(sys.argv[1:])"

    with stderr.open("wb") as errors:
        process = subprocess.Popen(
            [sys.executable, "-c", program, COMMAND, "검색 앱"],
            cwd=tmp_path,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=errors,
        )
        assert process.stdout is not None
        process.stdout.close()  # 토큰을 쓰기 전에 읽는 쪽을 닫는다
        code = process.wait(timeout=120)

    assert (code, stderr.read_text(encoding="utf-8").splitlines()) == (1, [WRITE_FAILED])
    assert [s.live for s in _stored(seeded_command_environment)] == [True]
    again = _run(capsys, "검색 앱", "--replace")
    assert (again.code, again.err) == (0, replaced_text(1) + "\n")


def _search_status(server: RunningServer, token: str) -> int:
    """그 토큰으로 `/mcp`에 `search` 호출을 보냈을 때의 HTTP 상태."""
    response = httpx.post(
        server.mcp_url,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search", "arguments": {"query": "연차휴가"}},
        },
        headers={
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
        },
    )
    return response.status_code


def _search(round_trip: RoundTrip, token: str) -> None:
    """공식 MCP 클라이언트의 검색이 결과를 내는 것을 본다. 시험이 이벤트 루프 밖이라 여기서 돈다."""

    async def search() -> None:
        output(await round_trip.search("연차휴가", token=token))

    run_in_selector_loop(search())


def test_만든_토큰은_검색만_되고_replace와_회수로_거부된다(
    server: RunningServer,
    seeded_command_environment: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    admin = {"Authorization": f"Bearer {server.admin_token}"}
    admin_url = server.base_url + TOKEN_PATH
    with wire_stubs(server) as round_trip:
        first = _printed_token(_run(capsys, "검색 앱"))
        _search(round_trip, first)

        reading = {"Authorization": f"Bearer {first}"}
        assert httpx.get(admin_url, headers=reading).status_code == 403
        [listed] = [
            item
            for item in httpx.get(admin_url, headers=admin).json()["tokens"]
            if item["name"] == "검색 앱"
        ]
        assert (listed["role"], listed["knowledge_bases"], listed["expires_at"]) == (
            "reader",
            [],
            None,
        )

        second = _printed_token(_run(capsys, "검색 앱", "--replace"))
        assert _search_status(server, first) == 401
        _search(round_trip, second)

        [current] = [
            item
            for item in httpx.get(admin_url, headers=admin).json()["tokens"]
            if item["name"] == "검색 앱" and item["revoked_at"] is None
        ]
        assert httpx.delete(f"{admin_url}/{current['id']}", headers=admin).status_code == 204
        assert _search_status(server, second) == 401
