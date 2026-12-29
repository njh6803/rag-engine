"""데이터베이스를 뜨고 되돌리는 도구 셋(`pg_dump`, `pg_restore`, `psql`)의 어댑터(`DatabaseTools`).

프로세스를 띄우는 일은 이 모듈만 안다(backup-upgrade 명세 "층과 의존성"). 부르는 동안 스레드가
막히므로 이벤트 루프 밖에서 부른다.

- 비밀번호는 환경 변수 `PGPASSWORD`로만 넘기고 명령의 인자에 싣지 않는다. 접속 주소, 포트, 사용자,
  데이터베이스 이름은 `RAG_DATABASE_URL`에서 갈라 낱 인자로 넘기고, 비밀번호를 묻는 입력을 기다리지
  않게 `-w`를 준다("백업을 만드는 차례").
- 뜰 때는 주인과 권한을 빼는 옵션을 주지 않는다. 풀 때만 `--no-owner`를 준다("백업 파일", "복원").
- 도구가 표준 오류에 낸 글은 이 모듈이 읽지 않는다. 부르는 쪽이 고른 곳(`ToolStderr`)으로 바로
  간다. 예외와 로그에는 도구의 이름과 종료 코드만 남는다("오류 코드와 로그").
- 접속 주소의 질의 칸은 연결의 목적지를 바꾸지 않는 것(`sslmode`, `sslrootcert`, `sslcert`,
  `sslkey`, `connect_timeout`, `application_name`)만 받아 `PG*` 환경 변수로 넘긴다. 그 밖의 칸이
  있으면 값 없이 칸 이름만 담은 `ConfigurationError`로 거절한다. 조용히 버리면
  `sslmode=verify-full`을 쓴 설치에서도 도구가 암호화 없이 붙을 수 있다(원칙 V).
- 이 모듈이 바르게 가르지 못하는 주소(비밀번호에 `/`, `?`, `#` 같은 글자가 인코딩하지 않은 채 든
  주소)는 설정의 이름만 담은 `ConfigurationError`로 거절한다. 갈린 조각을 쓰면 비밀번호의 일부가
  도구의 인자나 문구에 실린다(원칙 V).
- 도구나 기존 엔진이 다른 데이터베이스로 읽을 수 있는 이름(조각 `#`이 든 주소, `=`가 들었거나
  접속 주소꼴로 시작하는 이름)은 `ConfigurationError`로 거절한다. 이름이 바뀌면 복원이 다른
  데이터베이스의 `public`을 지운다(원칙 V).
- 도구를 띄우는 명령의 앞에 붙일 낱말들(`prefix`)을 받는다. 운영에서는 비어 있고 시험은 도구를
  테스트 데이터베이스 컨테이너 안에서 띄우는 도우미를 넣는다("층과 의존성").
"""

import os
import subprocess
import threading
from collections.abc import Generator, Iterable, Sequence
from typing import IO, Final
from urllib.parse import SplitResult, parse_qsl, unquote, urlsplit

from rag_engine.adapters.postgres.database_url import malformed_database_url, read_database_url
from rag_engine.domain.errors import ConfigurationError, DatabaseToolError
from rag_engine.domain.ports import ToolStderr

# 뜰 때 내용을 빼는 표(qdrant-search 명세 "백업, 복원, 업그레이드"). 표의 모양은 담는다. 검색
# 사본의 상태와 반영 대기 표시는 백업에 담지 않는 Qdrant의 컬렉션을 가리킨다. 비운 채 되돌리면
# 사본이 없는 것으로 읽혀, 복원 전의 사본으로 답하지 않고 조각 표로 새로 채우게 된다.
_UNDUMPED_DATA: Final = ("public.search_copies", "public.search_copy_marks")
_CHUNK_BYTES: Final = 1 << 20
# 되돌리기가 `psql`의 표준 출력에서 남기는 바이트 수의 상한. 끝쪽만 남긴다.
_OUTPUT_LIMIT: Final = 1 << 20
# 덤프를 읽는 동안 취소 알림이 섰는지 지켜보는 스레드가 덤프가 끝났는지 다시 보는 간격(초).
_CANCEL_POLL_SECONDS: Final = 0.2
# 복원이 표를 지우려고 잠금을 기다리는 한도. 설정으로 열지 않는 상수다("복원").
_LOCK_TIMEOUT_SQL: Final = "SET lock_timeout = '10s';\n"
# `public` 스키마를 지우고 처음 모양대로 다시 만드는 다섯 문장("복원").
_RESET_PUBLIC_SQL: Final = (
    "DROP SCHEMA public CASCADE;\n"
    "CREATE SCHEMA public;\n"
    "ALTER SCHEMA public OWNER TO pg_database_owner;\n"
    "GRANT USAGE ON SCHEMA public TO PUBLIC;\n"
    "COMMENT ON SCHEMA public IS 'standard public schema';\n"
)
# 접속 주소의 질의 칸 가운데 도구에 넘기는 것과 그 칸을 받는 환경 변수. 목적지(데이터베이스, 호스트,
# 포트, 서비스 파일)를 바꾸는 칸은 받지 않는다. `eval_environment.py`가 같은 기준으로 안전한 칸을
# 고른다. 거부 목록으로 짜면 libpq가 받는 칸이 늘 때마다 새 우회가 생긴다.
_QUERY_ENVIRONMENT: Final = {
    "sslmode": "PGSSLMODE",
    "sslrootcert": "PGSSLROOTCERT",
    "sslcert": "PGSSLCERT",
    "sslkey": "PGSSLKEY",
    "connect_timeout": "PGCONNECT_TIMEOUT",
    "application_name": "PGAPPNAME",
}
# `pg_restore`가 실패한 채 끝났을 때나 덤프를 내는 쪽이 실패했을 때만 SQL 흐름 끝에 붙인다.
# `\.`는 흐름이 `COPY`의 데이터 한가운데서 끊겼을 때 `COPY`를 닫아 뒤의 문장이 데이터 줄로 읽히지
# 않게 하고, 뒤의 문장은 일부러 실패해 `psql`이 실패로 끝나게 한다. 이 장치가 없으면 끝이 잘린
# 덤프가 반쯤 된 상태로 커밋된다(프로브 `standalone-bundle`).
_GUARD_SQL: Final = (
    "\n\\.\nDO $$ BEGIN RAISE EXCEPTION 'restore guard: pg_restore exited nonzero'; END $$;\n"
)


class PgTools:
    def __init__(self, database_url: str, *, prefix: Sequence[str] = ()) -> None:
        parts, port = _split_address(database_url)
        self._prefix = list(prefix)
        self._environment = _connection_environment(parts.password, parts.query)
        self._connection = _connection_arguments(
            parts.hostname, port, parts.username, _database_name(parts.path, parts.fragment)
        )

    def dump(
        self, *, stderr: ToolStderr = ToolStderr.DISCARD, cancel: threading.Event | None = None
    ) -> Generator[bytes, None, None]:
        excluded = [f"--exclude-table-data={table}" for table in _UNDUMPED_DATA]
        process = self._start(
            "pg_dump", ["-Fc", *excluded, *self._connection], stderr, stdout=subprocess.PIPE
        )
        assert process.stdout is not None
        finished = threading.Event()
        if cancel is not None:
            threading.Thread(
                target=_kill_when_cancelled, args=(process, cancel, finished), daemon=True
            ).start()
        try:
            while chunk := _read_available(process.stdout):
                yield chunk
            exit_code = process.wait()
        finally:
            finished.set()
            _stop(process)
        if exit_code != 0:
            raise DatabaseToolError("pg_dump", exit_code)

    def verify(self, dump: Iterable[bytes], *, stderr: ToolStderr = ToolStderr.DISCARD) -> None:
        process = self._start("pg_restore", ["-f", "/dev/null"], stderr, stdin=subprocess.PIPE)
        try:
            _feed(process, dump)
            exit_code = process.wait()
        finally:
            _stop(process)
        if exit_code != 0:
            raise DatabaseToolError("pg_restore", exit_code)

    def restore(
        self,
        dump: Iterable[bytes],
        *,
        after_dump_sql: str | None = None,
        stderr: ToolStderr = ToolStderr.DISCARD,
    ) -> bytes:
        psql = self._start(
            "psql",
            ["-X", "-q", "--single-transaction", "-v", "ON_ERROR_STOP=1", *self._connection],
            stderr,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        try:
            unpacker = self._start(
                "pg_restore",
                ["--no-owner", "-f", "-"],
                stderr,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
            )
        except DatabaseToolError:
            _stop(psql)
            raise
        feeder = _Feeder(unpacker, dump)
        collector = _OutputCollector(psql)
        unpacker_stopped_by_us = False
        try:
            collector.start()
            feeder.start()
            unpacker_stopped_by_us = _relay(unpacker, psql)
            unpacker_code = unpacker.wait()
            if not unpacker_stopped_by_us:
                # 덤프를 내는 쪽이 마지막 바이트 뒤에 실패해도(끝의 검사 같은 것) `pg_restore`는
                # 온전한 덤프를 읽고 0으로 끝난다. 그 실패를 본 뒤에 꼬리를 정한다.
                feeder.join()
                broken = unpacker_code != 0 or feeder.failed
                tail = _GUARD_SQL if broken else _terminated(after_dump_sql)
                _write_if_open(psql.stdin, tail.encode())
            _close(psql.stdin)
            psql_code = psql.wait()
        finally:
            _stop(unpacker)
            # 출력을 읽는 스레드가 아직 읽고 있을 수 있어 그 스레드가 끝난 뒤에 표준 출력을 닫는다.
            # 읽는 중에 닫으면 다른 곳이 재사용한 파일 번호를 읽을 수 있다.
            _stop_keeping_stdout(psql)
            if collector.ident is not None:
                collector.join()
            _close(psql.stdout)
            if feeder.ident is not None:
                feeder.join()
        feeder.raise_if_failed()
        if unpacker_code != 0 and not unpacker_stopped_by_us:
            raise DatabaseToolError("pg_restore", unpacker_code)
        if psql_code != 0:
            raise DatabaseToolError("psql", psql_code)
        return collector.output()

    def _start(
        self,
        tool: str,
        arguments: list[str],
        stderr: ToolStderr,
        *,
        stdin: int = subprocess.DEVNULL,
        stdout: int = subprocess.DEVNULL,
    ) -> "subprocess.Popen[bytes]":
        command = [*self._prefix, tool, *arguments]
        try:
            return subprocess.Popen(
                command,
                stdin=stdin,
                stdout=stdout,
                stderr=None if stderr is ToolStderr.TERMINAL else subprocess.DEVNULL,
                env={**os.environ, **self._environment},
            )
        except OSError:
            raise DatabaseToolError(tool, None) from None


def _split_address(database_url: str) -> tuple[SplitResult, int | None]:
    """접속 주소를 가른 조각과 포트를 낸다. 바르게 가르지 못하는 주소는 값 없이 거절한다.

    `urlsplit`은 인코딩하지 않은 `/`, `?`, `#`이 든 비밀번호를 그 글자에서 끊는다. 그러면 비밀번호의
    앞부분은 포트로, 뒷부분은 데이터베이스나 질의 칸의 이름으로 읽혀 거절 문구나 도구의 인자에
    실린다. 엔진 쪽은 그런 주소를 바르게 읽으므로, 두 쪽이 읽은 사용자 이름이 다르면 끊긴 것으로
    본다.
    """
    engine_url = read_database_url(database_url)
    try:
        parts = urlsplit(database_url)
        port = parts.port
    except ValueError:
        # 이 오류의 글에는 비밀번호의 조각이나 주소가 통째로 든다.
        raise malformed_database_url() from None
    if (parts.username and unquote(parts.username)) != engine_url.username:
        raise malformed_database_url()
    return parts, port


def _database_name(path: str, fragment: str) -> str | None:
    """접속 주소의 데이터베이스 이름. 도구나 기존 엔진이 다른 이름으로 읽을 수 있으면 거절한다.

    거절 문구에는 이름을 싣지 않는다. 거절하지 않으면 백업이 다른 데이터베이스를 담거나 복원이 다른
    데이터베이스의 `public`을 지울 수 있다(원칙 V).
    """
    # SQLAlchemy(`postgres/engine.py`)는 `#` 뒤도 이름으로 읽지만 `urlsplit`은 조각으로 떼어
    # 버린다.
    if fragment:
        raise ConfigurationError(
            "접속 주소에 `#`이 든 주소는 도구가 다른 데이터베이스로 읽을 수 있어 넘기지 않는다"
        )
    name = unquote(path.removeprefix("/"))
    # libpq는 `-d` 값에 `=`가 있거나 `postgresql://`, `postgres://`로 시작하면 이름이 아니라 접속
    # 문자열로 다시 읽는다.
    if "=" in name or name.startswith(("postgresql://", "postgres://")):
        raise ConfigurationError(
            "접속 주소의 데이터베이스 이름이 `=`를 담았거나 접속 주소꼴로 시작하는 주소는"
            " 백업 도구에 넘기지 않는다"
        )
    return name or None


def _connection_arguments(
    host: str | None, port: int | None, user: str | None, database: str | None
) -> list[str]:
    # `-w`는 비밀번호를 묻는 입력을 기다리지 않게 한다. 접속하지 않는 `pg_restore`에는 주지 않는다.
    arguments: list[str] = ["-w"]
    for flag, value in (
        ("-h", host),
        ("-p", None if port is None else str(port)),
        ("-U", None if user is None else unquote(user)),
        ("-d", database),
    ):
        if value is not None:
            arguments += [flag, value]
    return arguments


def _connection_environment(password: str | None, query: str) -> dict[str, str]:
    """비밀번호(`PGPASSWORD`)와 받는 질의 칸의 환경 변수. 받지 않는 칸은 이름만 담아 거절한다."""
    environment: dict[str, str] = {}
    unknown: list[str] = []
    for key, value in parse_qsl(query, keep_blank_values=True):
        variable = _QUERY_ENVIRONMENT.get(key.lower())
        if variable is None:
            unknown.append(key)
        else:
            environment[variable] = value
    if unknown:
        raise ConfigurationError(
            f"접속 주소의 질의 칸 {', '.join(unknown)}은(는) 백업 도구에 넘기지 않는다."
            f" 받는 칸은 {', '.join(_QUERY_ENVIRONMENT)}이다"
        )
    if password is not None:
        environment["PGPASSWORD"] = unquote(password)
    return environment


def _read_available(stream: IO[bytes]) -> bytes:
    """읽을 수 있는 만큼(최대 `_CHUNK_BYTES`) 읽는다. 끝이면 빈 바이트다. 버퍼를 채울 때까지
    기다리지 않아서, 도구가 천천히 내도 받은 만큼 바로 넘긴다."""
    return os.read(stream.fileno(), _CHUNK_BYTES)


def _terminated(sql: str | None) -> str:
    if not sql:
        return ""
    return sql if sql.endswith("\n") else sql + "\n"


class _ReceiverClosed(Exception):
    """쓰려는 도구가 이미 입력을 닫았다(끝났다)."""


def _write(stream: IO[bytes] | None, data: bytes) -> None:
    """바이트를 쓴다. 받는 쪽이 이미 끝났으면 `_ReceiverClosed`를 올린다."""
    if stream is None:
        raise _ReceiverClosed
    try:
        stream.write(data)
        stream.flush()
    except (OSError, ValueError):
        # `ValueError`는 이쪽이 이미 닫은 파이프에 쓸 때(도구가 먼저 끝나 입력을 닫은 뒤)다.
        raise _ReceiverClosed from None


def _write_if_open(stream: IO[bytes] | None, data: bytes) -> None:
    """받는 쪽이 이미 끝났으면 쓰지 않고 넘어간다. 그 도구의 종료 코드가 실패를 알린다."""
    try:
        _write(stream, data)
    except _ReceiverClosed:
        pass


def _relay(unpacker: "subprocess.Popen[bytes]", psql: "subprocess.Popen[bytes]") -> bool:
    """`pg_restore`가 푼 SQL을 `psql`에 넘기고, 처음의 다섯 문장을 앞에 붙인다. `psql`이 먼저 끝나
    `pg_restore`를 우리가 멈췄으면 참이다."""
    assert unpacker.stdout is not None
    try:
        _write(psql.stdin, (_LOCK_TIMEOUT_SQL + _RESET_PUBLIC_SQL).encode())
        while chunk := _read_available(unpacker.stdout):
            _write(psql.stdin, chunk)
    except _ReceiverClosed:
        unpacker.kill()
        return True
    return False


def _close(stream: IO[bytes] | None) -> None:
    if stream is None:
        return
    try:
        stream.close()
    except OSError:
        pass


def _feed(process: "subprocess.Popen[bytes]", chunks: Iterable[bytes]) -> None:
    """덤프를 도구의 표준 입력에 흘려 넣고 닫는다. 도구가 먼저 끝나면 쓰기를 그만둔다.

    도구가 0으로 끝났으면 남은 덤프를 끝까지 읽어 버린다. 도구는 필요한 만큼만 읽고 0으로 끝날 수
    있고, 덤프를 내는 쪽의 마지막 청크 뒤 실패(끝의 검사 같은 것)가 그 뒤에 있으면 그 예외를 놓친다.
    도구가 실패로 끝났거나 우리가 멈췄으면 읽지 않는다. 큰 덤프를 헛되이 읽지 않으려는 것이다.
    """
    receiver_closed = False
    try:
        # 반복자를 만들다(백업 파일을 열다) 실패해도 도구의 입력이 닫히도록 `try` 안에서 만든다.
        iterator = iter(chunks)
        for chunk in iterator:
            try:
                _write(process.stdin, chunk)
            except _ReceiverClosed:
                receiver_closed = True
                break
        if receiver_closed and process.wait() == 0:
            for _ in iterator:
                pass
    finally:
        _close(process.stdin)


def _kill_when_cancelled(
    process: "subprocess.Popen[bytes]", cancel: threading.Event, finished: threading.Event
) -> None:
    """`cancel`이 서면 도구를 죽인다. 도구가 조각을 내지 않으면 읽는 스레드가 `os.read`에서 막혀
    알림을 볼 수 없으므로 따로 지켜본다. 죽으면 읽던 쪽이 끝(EOF)을 받아 도구의 실패를 올린다.
    덤프가 끝나면(`finished`) 지켜보기를 멈춰 스레드가 남지 않게 한다."""
    while not finished.is_set():
        if cancel.wait(_CANCEL_POLL_SECONDS):
            if process.poll() is None:
                process.kill()
            return


def _stop(process: "subprocess.Popen[bytes]") -> None:
    _stop_keeping_stdout(process)
    _close(process.stdout)


def _stop_keeping_stdout(process: "subprocess.Popen[bytes]") -> None:
    """프로세스를 끝내고 표준 입력만 닫는다. 표준 출력은 부르는 쪽이 읽는 스레드가 끝난 뒤
    닫는다."""
    if process.poll() is None:
        process.kill()
    process.wait()
    _close(process.stdin)


class _OutputCollector(threading.Thread):
    """`psql`의 표준 출력을 끝까지 비우고 끝쪽 `_OUTPUT_LIMIT` 바이트만 남기는 스레드. 덤프의 SQL이
    내는 군더더기가 파이프를 채워 `psql`이 막히는 일을 막는다. 손댄 이름은 맨 끝에 찍히므로 끝쪽을
    남긴다."""

    def __init__(self, process: "subprocess.Popen[bytes]") -> None:
        super().__init__(daemon=True)
        self._stream = process.stdout
        self._kept = bytearray()

    def run(self) -> None:
        if self._stream is None:
            return
        try:
            while chunk := _read_available(self._stream):
                self._kept += chunk
                if len(self._kept) > 2 * _OUTPUT_LIMIT:
                    del self._kept[:-_OUTPUT_LIMIT]
        except (OSError, ValueError):
            # 도구가 죽으며 파이프가 끊긴 경우다. 읽은 만큼만 남기고 종료 코드가 실패를 알린다.
            pass

    def output(self) -> bytes:
        return bytes(self._kept[-_OUTPUT_LIMIT:])


class _Feeder(threading.Thread):
    """덤프를 `pg_restore`의 표준 입력에 흘려 넣는 스레드. 덤프를 내는 쪽이 올린 예외를 모았다가
    부르는 쪽에 넘긴다. 예외가 나면 입력이 끊겨 `pg_restore`가 실패하고 가드가 걸린다."""

    def __init__(self, process: "subprocess.Popen[bytes]", dump: Iterable[bytes]) -> None:
        super().__init__(daemon=True)
        self._process = process
        self._dump = dump
        self._error: BaseException | None = None

    def run(self) -> None:
        try:
            _feed(self._process, self._dump)
        except BaseException as error:
            self._error = error

    @property
    def failed(self) -> bool:
        return self._error is not None

    def raise_if_failed(self) -> None:
        if self._error is not None:
            raise self._error
