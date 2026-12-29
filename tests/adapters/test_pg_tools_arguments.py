"""데이터베이스 도구 어댑터가 띄우는 명령과 흘려 넣는 글(backup-upgrade 티켓 03).

도구는 앞머리 낱말에 끼운 가짜 도구(`tests/support/fake_pg_tool.py`)다. 가짜 도구가 받은 인자와
환경과 표준 입력을 파일로 남기므로, 비밀번호가 인자에 실리지 않는다는 것(스토리 40)과 `psql`에
들어간 글의 차례와 가드를 그 파일로 판정한다. 진짜 도구로 뜨고 되돌리는 시험은
`test_pg_tools_round_trip.py`다.
"""

import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import pytest
from pydantic import BaseModel
from tests.support.fake_pg_tool import DEFAULT_DUMP

from rag_engine.adapters.pg_tools import PgTools
from rag_engine.domain.errors import ConfigurationError, DatabaseToolError
from rag_engine.domain.ports import ToolStderr

FAKE_TOOL = Path(__file__).parents[1] / "support" / "fake_pg_tool.py"
PREFIX = [sys.executable, str(FAKE_TOOL)]
PASSWORD = "p/w:@rd%7!"
URL = f"postgresql://rag%40user:{quote(PASSWORD, safe='')}@db.internal:5433/rag%20db"
FAKE_DUMP = DEFAULT_DUMP
# 복원이 가장 먼저 넣는 글. 잠금 기한 한 문장과 `public` 스키마를 다시 만드는 다섯 문장이다.
HEADER_SQL = (
    "SET lock_timeout = '10s';\n"
    "DROP SCHEMA public CASCADE;\n"
    "CREATE SCHEMA public;\n"
    "ALTER SCHEMA public OWNER TO pg_database_owner;\n"
    "GRANT USAGE ON SCHEMA public TO PUBLIC;\n"
    "COMMENT ON SCHEMA public IS 'standard public schema';\n"
)
CONNECTION = ["-w", "-h", "db.internal", "-p", "5433", "-U", "rag@user", "-d", "rag db"]
# 뜨기의 접속 정보 앞에 오는 옵션. 검색 사본의 두 표는 모양만 담고 내용은 담지 않는다.
DUMP_OPTIONS = [
    "-Fc",
    "--exclude-table-data=public.search_copies",
    "--exclude-table-data=public.search_copy_marks",
]


@pytest.fixture
def log_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "fake-log"
    directory.mkdir()
    monkeypatch.setenv("FAKE_PG_DIR", str(directory))
    return directory


class Recorded(BaseModel):
    """가짜 도구가 남긴 인자 목록과 `PGPASSWORD`의 값."""

    args: list[str]
    password: str | None
    pg_environment: dict[str, str]


def recorded(log_dir: Path, tool: str) -> Recorded:
    return Recorded.model_validate_json((log_dir / f"{tool}.json").read_text(encoding="utf-8"))


def recorded_arguments(log_dir: Path, tool: str) -> list[str]:
    return recorded(log_dir, tool).args


def make_tools() -> PgTools:
    return PgTools(URL, prefix=PREFIX)


def test_뜨기는_접속_정보를_낱_인자로_넘기고_흐름으로_바이트를_그대로_낸다(log_dir: Path) -> None:
    streamed = b"".join(make_tools().dump())

    assert streamed == FAKE_DUMP
    assert recorded_arguments(log_dir, "pg_dump") == [*DUMP_OPTIONS, *CONNECTION]


def test_뜰_때는_주인과_권한을_빼는_옵션을_주지_않는다(log_dir: Path) -> None:
    b"".join(make_tools().dump())

    arguments = recorded_arguments(log_dir, "pg_dump")
    assert not {"-O", "--no-owner", "-x", "--no-acl", "--no-privileges"} & set(arguments)


def test_비밀번호는_환경_변수로만_넘기고_어느_도구의_인자에도_싣지_않는다(log_dir: Path) -> None:
    tools = make_tools()
    dump = list(tools.dump())
    tools.verify(dump)
    tools.restore(dump)

    for tool in ("pg_dump", "pg_restore", "psql"):
        arguments = recorded_arguments(log_dir, tool)
        assert all(PASSWORD not in argument for argument in arguments), tool
        assert all(quote(PASSWORD, safe="") not in argument for argument in arguments), tool
    assert recorded(log_dir, "pg_dump").password == PASSWORD
    assert recorded(log_dir, "psql").password == PASSWORD


def test_풀어_보기는_덤프를_표준_입력으로_받아_끝까지_푼다(log_dir: Path) -> None:
    make_tools().verify([FAKE_DUMP[:5], FAKE_DUMP[5:]])

    assert recorded_arguments(log_dir, "pg_restore") == ["-f", "/dev/null"]
    assert (log_dir / "pg_restore.stdin").read_bytes() == FAKE_DUMP


def test_풀어_보기는_도구가_0이_아닌_코드로_끝나면_실패한다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_PG_RESTORE_EXIT", "1")

    with pytest.raises(DatabaseToolError) as caught:
        make_tools().verify([FAKE_DUMP])

    assert (caught.value.tool, caught.value.exit_code) == ("pg_restore", 1)


def test_되돌리기는_psql을_한_번_한_트랜잭션으로_띄우고_덤프를_주인_없이_푼다(
    log_dir: Path,
) -> None:
    make_tools().restore([FAKE_DUMP])

    assert recorded_arguments(log_dir, "psql") == [
        "-X",
        "-q",
        "--single-transaction",
        "-v",
        "ON_ERROR_STOP=1",
        *CONNECTION,
    ]
    assert recorded_arguments(log_dir, "pg_restore") == ["--no-owner", "-f", "-"]
    assert (log_dir / "pg_restore.stdin").read_bytes() == FAKE_DUMP


def test_되돌리기는_잠금_기한_다섯_문장_덤프의_SQL_부르는_쪽의_SQL_차례로_넣는다(
    log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_SQL", "CREATE TABLE a ();\nCOPY a FROM stdin;\n\\.\n")

    make_tools().restore([FAKE_DUMP], after_dump_sql="UPDATE a SET b = 1;")

    entered = (log_dir / "psql.stdin").read_bytes().decode()
    assert entered == (
        HEADER_SQL + "CREATE TABLE a ();\nCOPY a FROM stdin;\n\\.\n" + "UPDATE a SET b = 1;\n"
    )


def test_pg_restore가_실패하면_SQL_끝에_가드를_붙이고_부르는_쪽의_SQL은_넣지_않는다(
    log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_RESTORE_EXIT", "2")
    monkeypatch.setenv("FAKE_PG_SQL", "COPY a FROM stdin;\n1\t")

    with pytest.raises(DatabaseToolError) as caught:
        make_tools().restore([FAKE_DUMP], after_dump_sql="UPDATE a SET b = 1;")

    assert (caught.value.tool, caught.value.exit_code) == ("pg_restore", 2)
    entered = (log_dir / "psql.stdin").read_bytes().decode()
    assert entered.startswith(HEADER_SQL + "COPY a FROM stdin;\n1\t\n\\.\nDO $$ BEGIN RAISE")
    assert entered.endswith("END $$;\n")
    assert "UPDATE a" not in entered


def test_pg_restore가_성공하면_가드를_붙이지_않는다(log_dir: Path) -> None:
    make_tools().restore([FAKE_DUMP])

    assert "RAISE" not in (log_dir / "psql.stdin").read_bytes().decode()


def test_psql이_0이_아닌_코드로_끝나면_실패한다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_PG_PSQL_EXIT", "3")

    with pytest.raises(DatabaseToolError) as caught:
        make_tools().restore([FAKE_DUMP])

    assert (caught.value.tool, caught.value.exit_code) == ("psql", 3)


def test_덤프를_내는_쪽이_도중에_실패하면_그_예외를_올린다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 입력이 끊긴 진짜 `pg_restore`는 0이 아닌 코드로 끝난다. 가짜가 그 코드를 낸다.
    monkeypatch.setenv("FAKE_PG_RESTORE_EXIT", "1")

    def broken_dump() -> Iterator[bytes]:
        yield b"PGDMP"
        raise RuntimeError("덤프를 읽다 끊겼다")

    with pytest.raises(RuntimeError, match="덤프를 읽다 끊겼다"):
        make_tools().restore(broken_dump())


def test_덤프를_내는_쪽이_마지막_바이트_뒤에_실패하면_가드를_붙이고_부르는_쪽의_SQL은_넣지_않는다(
    log_dir: Path,
) -> None:
    # `pg_restore`는 온전한 덤프를 읽고 0으로 끝난다. 그래도 `psql`이 커밋하면 안 된다.
    def broken_after_last_byte() -> Iterator[bytes]:
        yield FAKE_DUMP
        raise RuntimeError("끝의 검사가 실패했다")

    with pytest.raises(RuntimeError, match="끝의 검사가 실패했다"):
        make_tools().restore(broken_after_last_byte(), after_dump_sql="UPDATE a SET b = 1;")

    entered = (log_dir / "psql.stdin").read_bytes().decode()
    assert entered.startswith(HEADER_SQL)
    assert "\n\\.\nDO $$ BEGIN RAISE" in entered
    assert entered.endswith("END $$;\n")
    assert "UPDATE a" not in entered


def _fails_after_tool_left(*, size: int = 1 << 20) -> Iterator[bytes]:
    # 도구가 입력을 읽지 않고 끝나면 이 큰 덩어리를 쓰다 파이프가 끊긴다. 그 뒤의 예외도 보여야
    # 한다.
    yield b"x" * size
    raise RuntimeError("끊긴 뒤의 검사가 실패했다")


def test_도구가_입력을_다_읽지_않고_0으로_끝나도_그_뒤의_예외를_올리고_가드를_붙인다(
    log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_NO_READ", "1")

    with pytest.raises(RuntimeError, match="끊긴 뒤의 검사가 실패했다"):
        make_tools().restore(_fails_after_tool_left(), after_dump_sql="UPDATE a SET b = 1;")

    entered = (log_dir / "psql.stdin").read_bytes().decode()
    assert "\n\\.\nDO $$ BEGIN RAISE" in entered
    assert "UPDATE a" not in entered


def test_도구가_입력을_다_읽지_않고_0으로_끝나도_풀어_보기가_그_뒤의_예외를_올린다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_PG_NO_READ", "1")

    with pytest.raises(RuntimeError, match="끊긴 뒤의 검사가 실패했다"):
        make_tools().verify(_fails_after_tool_left())


class _Unopenable:
    """반복자를 만들 때(백업 파일을 열 때) 실패하는 덤프."""

    def __iter__(self) -> Iterator[bytes]:
        raise OSError("백업 파일을 열 수 없다")


def test_덤프의_반복자를_만들다_실패해도_도구의_입력을_닫고_그_예외를_올린다(
    log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 입력을 닫지 않으면 가짜 `pg_restore`는 끝(EOF)을 못 보고 기록 없이 종료 코드 7로 끝난다.
    monkeypatch.setenv("FAKE_PG_READ_TIMEOUT", "20")

    with pytest.raises(OSError, match="백업 파일을 열 수 없다"):
        make_tools().restore(_Unopenable())

    assert (log_dir / "pg_restore.stdin").exists(), "입력의 끝을 " + "못 봤다"


def test_도구가_실패로_끝나면_남은_덤프를_읽지_않는다(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PG_NO_READ", "1")
    monkeypatch.setenv("FAKE_PG_RESTORE_EXIT", "2")

    def dump() -> Iterator[bytes]:
        yield b"x" * (1 << 20)
        # 도구가 실패로 끝났으면 여기까지 읽지 않는다. 읽으면 이 오류가 올라와 시험이 빨개진다.
        raise AssertionError("남은 덤프를 " + "읽었다")

    with pytest.raises(DatabaseToolError):
        make_tools().verify(dump())


def test_뜨다가_도구가_죽으면_흐름을_끝까지_읽은_뒤_도구의_이름과_종료_코드를_올린다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_DIE_AFTER", "4")
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "3")
    received: list[bytes] = []

    with pytest.raises(DatabaseToolError) as caught:
        for chunk in make_tools().dump():
            received.append(chunk)

    assert b"".join(received) == FAKE_DUMP[:4]
    assert (caught.value.tool, caught.value.exit_code) == ("pg_dump", 3)


def test_접속_주소의_질의_칸은_환경_변수로_넘기고_인자에는_싣지_않는다(log_dir: Path) -> None:
    url = (
        f"{URL}?sslmode=verify-full&sslrootcert=/etc/ca.pem&connect_timeout=5&application_name=rag"
    )

    b"".join(PgTools(url, prefix=PREFIX).dump())

    seen = recorded(log_dir, "pg_dump")
    assert seen.args == [*DUMP_OPTIONS, *CONNECTION]
    assert seen.pg_environment["PGSSLMODE"] == "verify-full"
    assert seen.pg_environment["PGSSLROOTCERT"] == "/etc/ca.pem"
    assert seen.pg_environment["PGCONNECT_TIMEOUT"] == "5"
    assert seen.pg_environment["PGAPPNAME"] == "rag"


def test_목적지를_바꾸는_질의_칸은_값_없이_칸_이름만_담아_거절한다() -> None:
    url = f"{URL}?host=/var/run/postgresql&service=SECRET-SERVICE"

    with pytest.raises(ConfigurationError) as caught:
        PgTools(url, prefix=PREFIX)

    assert "host, service" in str(caught.value)
    assert "SECRET-SERVICE" not in str(caught.value)
    assert PASSWORD not in str(caught.value)


@pytest.mark.parametrize(
    "name",
    [
        "dbname%3Dsecretdb",
        "postgresql%3A%2F%2Fother%2Fsecretdb",
        "postgres%3A%2F%2Fother%2Fsecretdb",
    ],
)
def test_도구가_접속_문자열로_다시_읽는_데이터베이스_이름은_이름을_싣지_않고_거절한다(
    name: str,
) -> None:
    with pytest.raises(ConfigurationError) as caught:
        PgTools(f"postgresql://u:{quote(PASSWORD, safe='')}@db:5432/{name}", prefix=PREFIX)

    assert "secretdb" not in str(caught.value)
    assert PASSWORD not in str(caught.value)


def test_조각이_든_접속_주소는_다른_데이터베이스로_읽히지_않게_거절한다() -> None:
    with pytest.raises(ConfigurationError) as caught:
        PgTools("postgresql://u:pw@db:5432/rag#secretdb", prefix=PREFIX)

    assert "secretdb" not in str(caught.value)


def test_도구를_띄우지_못하면_종료_코드_없이_실패한다() -> None:
    tools = PgTools(URL, prefix=["rag-engine-no-such-program"])

    with pytest.raises(DatabaseToolError) as caught:
        b"".join(tools.dump())

    assert (caught.value.tool, caught.value.exit_code) == ("pg_dump", None)


def test_덤프를_푸는_도구를_띄우지_못하면_먼저_띄운_psql을_멈추고_pg_restore의_실패를_올린다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[subprocess.Popen[bytes]] = []

    class RefusePgRestore(subprocess.Popen[bytes]):
        def __init__(
            self,
            command: list[str],
            *,
            stdin: int,
            stdout: int,
            stderr: int | None,
            env: dict[str, str],
        ) -> None:
            if "pg_restore" in command:
                raise FileNotFoundError("pg_restore")
            super().__init__(command, stdin=stdin, stdout=stdout, stderr=stderr, env=env)
            started.append(self)

    monkeypatch.setattr(subprocess, "Popen", RefusePgRestore)

    with pytest.raises(DatabaseToolError) as caught:
        make_tools().restore([FAKE_DUMP])

    assert (caught.value.tool, caught.value.exit_code) == ("pg_restore", None)
    # 가짜 psql은 표준 입력이 닫힐 때까지 살아 있다. 멈추지 않았으면 아직 도는 중이다.
    assert [process.poll() is not None for process in started] == [True]


def test_표준_오류의_글은_버리기를_고르면_어디에도_남지_않고_예외에도_싣지_않는다(
    capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_STDERR", "SECRET-MARKER host=db.internal")
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")

    with pytest.raises(DatabaseToolError) as caught:
        b"".join(make_tools().dump(stderr=ToolStderr.DISCARD))

    assert "SECRET-MARKER" not in capfd.readouterr().err
    assert "SECRET-MARKER" not in str(caught.value)
    assert "db.internal" not in str(caught.value)


def test_표준_오류의_글은_터미널을_고르면_그대로_보이고_예외에는_싣지_않는다(
    capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_STDERR", "SECRET-MARKER host=db.internal")
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")

    with pytest.raises(DatabaseToolError) as caught:
        b"".join(make_tools().dump(stderr=ToolStderr.TERMINAL))

    assert "SECRET-MARKER host=db.internal" in capfd.readouterr().err
    assert "SECRET-MARKER" not in str(caught.value)


def test_복원과_풀어_보기도_표준_오류를_고른_곳으로_보낸다(
    capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PG_STDERR", "SECRET-MARKER")
    tools = make_tools()

    tools.verify([FAKE_DUMP])
    tools.restore([FAKE_DUMP])
    assert "SECRET-MARKER" not in capfd.readouterr().err

    tools.verify([FAKE_DUMP], stderr=ToolStderr.TERMINAL)
    tools.restore([FAKE_DUMP], stderr=ToolStderr.TERMINAL)
    assert capfd.readouterr().err.count("SECRET-MARKER") == 3


def test_취소_알림이_서면_조각을_기다리며_막힌_덤프도_도구를_멈추고_실패로_끝난다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_SILENT", "1")
    cancel = threading.Event()
    stream = make_tools().dump(cancel=cancel)
    assert next(stream) == FAKE_DUMP[:5]
    timer = threading.Timer(0.5, cancel.set)
    timer.start()

    started = time.monotonic()
    with pytest.raises(DatabaseToolError) as caught:
        next(stream)  # 도구가 조각을 내지 않아 여기서 막혀 있다.

    timer.join()
    assert caught.value.tool == "pg_dump"
    assert caught.value.exit_code != 8  # 8은 가짜 도구가 60초를 기다린 끝에 스스로 끝낸 코드다.
    # 도구가 조용히 기다리는 60초를 기다리지 않는다. 한도는 홀로 돌린 시간의 넉넉한 배수다.
    assert time.monotonic() - started < 30


def test_취소_알림이_서지_않으면_덤프는_그대로_끝난다() -> None:
    streamed = b"".join(make_tools().dump(cancel=threading.Event()))

    assert streamed == FAKE_DUMP


def test_취소_알림을_지켜보는_스레드는_덤프가_끝나면_남지_않는다() -> None:
    before = set(threading.enumerate())

    b"".join(make_tools().dump(cancel=threading.Event()))

    # 앞 시험이 남긴 스레드는 판정에 넣지 않으려고 이번 호출이 만든 스레드만 본다.
    created = set(threading.enumerate()) - before
    deadline = time.monotonic() + 10
    while any(thread.is_alive() for thread in created) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not any(thread.is_alive() for thread in created)


def test_흐름을_닫으면_도는_도구를_멈춘다(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PG_SLEEP", "120")
    stream = make_tools().dump()
    assert next(stream) == FAKE_DUMP

    started = time.monotonic()
    stream.close()

    # 도구가 자는 120초를 기다리지 않는다. 한도는 홀로 돌린 시간의 넉넉한 배수다.
    assert time.monotonic() - started < 30
