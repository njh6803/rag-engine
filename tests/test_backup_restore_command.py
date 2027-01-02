"""`rag-engine backup restore <이름> [--yes]`는 백업 파일로 서버 기계의 데이터베이스와 파일 저장소를
되돌린다(backup-upgrade 명세 "관리 명령", "복원", 스토리 23~38, 47, 48, 49, 50).

관리 명령을 실제로 실행한다(선례 `tests/test_backup_create_command.py`). 데이터베이스와 폴더는
진짜이고 도구는 설정 `RAG_PG_TOOLS_PREFIX`로 끼운다. 되돌리는 시험은 진짜 도구(테스트 데이터베이스
컨테이너 안)로 06의 `backup create`가 만든 백업을 쓰고, 거절과 도구 실패 시험은 가짜 도구와 손으로
짠 백업 파일을 쓴다. 같은지는 덤프의 해시가 아니라 표의 행으로 판정한다.
"""

import hashlib
import io
import json
import os
import socket
import sys
import threading
import time
import zipfile
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Final, LiteralString
from uuid import UUID

import httpx
import psycopg
import pytest
import uvicorn
from psycopg import sql
from tests.support.database_snapshot import CONTAINER_PREFIX
from tests.support.restore_files import BLOB_KEY, DOC, BackupSpec, write_backup
from tests.test_create_system_admin_command import OTHER_PASSWORD, PASSWORD

from rag_engine.adapters.settings import Settings
from rag_engine.domain.identifiers import new_id
from rag_engine.main import main
from rag_engine.server.app import create_app

FAKE_TOOL = Path(__file__).parent / "support" / "fake_pg_tool.py"
FAKE_PREFIX = json.dumps([sys.executable, str(FAKE_TOOL)])
MARKER = "표지-글-도구가-낸-비밀"
SERVER_SECONDS = 30
ORIGINAL = b"uploaded original"
CHANGED = b"changed after the backup"
EXTRA_BLOB_KEY = f"blobs/{DOC}/bbbbbbbb-0000-0000-0000-000000000002"
# 백업한 때와 되돌린 뒤를 견주는 것은 데이터베이스에 있는 모든 표다(release-0-1 명세 "업그레이드
# 견본과 백업 시험", 스토리 28). 표를 손으로 적지 않으므로 뒤에 더한 표가 백업에서 빠지면 여기서
# 걸린다. 빼는 것은 아래 둘뿐이고, 이름은 `스키마.표`다. 데이터베이스에 없는 이름이 남으면 시험이
# 실패한다.
#
# 복원이 일부러 바꾸는 칸(`adapters/postgres/restore_touch.py`). 표는 견주고 그 칸만 뺀다.
CHANGED_BY_RESTORE: Final = {
    # 일정이 있는 가져오는 원천을 일시 중지하고 다음 실행 시각을 비운다.
    "public.sources": ("paused", "next_run_at"),
    # 백업 예약을 모두 끈다.
    "public.backup_schedules": ("enabled", "next_run_at", "updated_at"),
    # 대기·실행 중인 동기화, 평가, 판정 작업을 닫는다. 백업 작업도 닫는데, 이 백업을 만든 작업은
    # 덤프를 뜨는 동안 도는 중이라 늘 걸린다.
    "public.jobs": ("status", "last_error_code", "finished_at", "leased_until"),
    # 대기·실행 중인 동기화 기록을 닫는다.
    "public.sync_records": ("status", "failure_code", "finished_at", "cancel_requested_at"),
    # 대기·실행 중인 평가와 판정을 닫는다.
    "public.eval_runs": (
        "status",
        "failure_code",
        "finished_at",
        "measured_count",
        "judgment_status",
        "judgment_failure_code",
        "judgment_failure_category",
        "judgment_finished_at",
    ),
    # 평가 일정을 모두 끈다.
    "public.eval_schedules": ("enabled", "next_run_at", "updated_at"),
}
# 백업이 내용을 일부러 담지 않는 표. 검색 사본의 상태라 비운 채 되돌려야 작업자가 사본을 새로
# 채운다. 제품의 목록(`adapters/pg_tools.py`의 `_UNDUMPED_DATA`)을 가져다 쓰지 않는다. 가져다 쓰면
# 거기에 잘못 더한 표가 여기서도 저절로 빠진다.
NOT_DUMPED: Final = ("public.search_copies", "public.search_copy_marks")
# 시험의 준비가 행을 채우지 못한 표와 그 까닭. 행이 없는 표가 이 목록과 다르면 시험이 실패한다.
LEFT_EMPTY: Final[dict[str, str]] = {}


@pytest.fixture
def backup_dir(seeded_command_environment: str) -> Path:
    return Path(os.environ["RAG_BACKUP_DIR"])


@pytest.fixture
def data_dir(seeded_command_environment: str, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = Path(os.environ["RAG_BACKUP_DIR"]).parent / "data"
    folder.mkdir()
    monkeypatch.setenv("RAG_DATA_DIR", str(folder))
    return folder


@pytest.fixture
def fake_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_PG_TOOLS_PREFIX", FAKE_PREFIX)


@pytest.fixture
def real_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAG_PG_TOOLS_PREFIX", json.dumps(CONTAINER_PREFIX))


def _call(capfd: pytest.CaptureFixture[str], arguments: list[str]) -> tuple[int, str, str]:
    """명령을 돌려 종료 코드, 표준 출력, 표준 오류를 낸다. 도구는 진짜 표준 오류(fd 2)에 쓰므로
    `capfd`로 받는다."""
    try:
        main(arguments)
        code = 0
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    captured = capfd.readouterr()
    return code, captured.out, captured.err


def _restore(
    capfd: pytest.CaptureFixture[str], name: str, *, yes: bool = True
) -> tuple[int, str, str]:
    return _call(capfd, ["backup", "restore", name, *(["--yes"] if yes else [])])


def _create(capfd: pytest.CaptureFixture[str]) -> str:
    """진짜 도구로 백업을 만들고 그 이름을 낸다."""
    code, out, err = _call(capfd, ["backup", "create"])
    assert code == 0, err
    # 앞서 띄운 서버가 표준 출력에 남긴 로그가 섞일 수 있어 마지막 줄을 이름으로 읽는다.
    return out.strip().splitlines()[-1]


def _scalar(url: str, query: LiteralString, *parameters: object) -> object:
    with psycopg.connect(url, autocommit=True) as connection:
        row = connection.execute(query, parameters).fetchone()
    assert row is not None
    return row[0]


def _digests(
    url: str,
    *,
    skipped: Collection[str] = (),
    dropped: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, tuple[int, str]]:
    """표마다 (행 수, 정렬한 행 글의 해시)를 낸다. 표는 데이터베이스에서 읽는다. 인자가 없으면 모든
    표의 모든 칸이다. `skipped`의 표와 `dropped`의 칸은 뺀다."""
    digests: dict[str, tuple[int, str]] = {}
    with psycopg.connect(url, autocommit=True) as connection:
        tables = connection.execute(
            "SELECT schemaname, tablename FROM pg_tables"
            " WHERE schemaname NOT IN ('pg_catalog', 'information_schema')"
        ).fetchall()
        for schema, table in sorted(tables):
            name = f"{schema}.{table}"
            if name in skipped:
                continue
            columns = connection.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
                [schema, table],
            ).fetchall()
            excluded = () if dropped is None else dropped.get(name, ())
            kept = [sql.Identifier(column) for (column,) in columns if column not in excluded]
            # 행 글(`ROW(...)::text`)은 SQL NULL과 jsonb의 `null`을 다르게 적는다.
            query = sql.SQL("SELECT ROW({})::text AS line FROM {} ORDER BY line").format(
                sql.SQL(", ").join(kept), sql.Identifier(schema, table)
            )
            rows = connection.execute(query).fetchall()
            joined = "\n".join(row[0] for row in rows)
            digests[name] = (len(rows), hashlib.sha256(joined.encode()).hexdigest())
    return digests


def _require_known_exclusions(url: str) -> None:
    """빼는 표와 칸이 데이터베이스에 있는지 본다. 이름이 바뀐 것이 옛 이름으로 남아 조용히 지나는
    일을 막는다."""
    with psycopg.connect(url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT table_schema || '.' || table_name, column_name FROM information_schema.columns"
        ).fetchall()
    columns = {(table, column) for table, column in rows}
    tables = {table for table, _ in columns}
    assert set(NOT_DUMPED) - tables == set()
    changed = {(table, column) for table, names in CHANGED_BY_RESTORE.items() for column in names}
    assert changed - columns == set()


def _comparable_digests(url: str) -> dict[str, tuple[int, str]]:
    """백업이 그대로 되돌려야 하는 것의 지금 요약. 모든 표에서 내용을 담지 않는 표와 복원이 바꾸는
    칸만 뺀다."""
    _require_known_exclusions(url)
    return _digests(url, skipped=NOT_DUMPED, dropped=CHANGED_BY_RESTORE)


def _digests_at_backup(url: str) -> dict[str, tuple[int, str]]:
    """되돌린 뒤와 견줄 백업한 때의 요약. 빈 표끼리 같은 것은 견준 것이 아니므로 표마다 행이 있어야
    한다."""
    digests = _comparable_digests(url)
    assert {table for table, (count, _) in digests.items() if count == 0} == set(LEFT_EMPTY)
    return digests


def _without_jobs(digests: Mapping[str, tuple[int, str]]) -> dict[str, tuple[int, str]]:
    """작업 표를 뺀 요약. 백업 만들기가 데이터베이스에 남기는 것은 자기 작업 행이다."""
    return {table: digest for table, digest in digests.items() if table != "public.jobs"}


def _other_jobs(url: str) -> list[str]:
    """백업 작업이 아닌 작업 행의 글. 백업 만들기는 이 행들을 건드리지 않는다."""
    with psycopg.connect(url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT ROW(jobs.*)::text AS line FROM jobs WHERE kind <> 'backup' ORDER BY line"
        ).fetchall()
    return [row[0] for row in rows]


def _blob_files(data_dir: Path) -> dict[str, bytes]:
    root = data_dir / "blobs"
    if not root.exists():
        return {}
    return {
        path.relative_to(data_dir).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _put_blob(data_dir: Path, key: str, data: bytes) -> None:
    path = data_dir / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _log_events(err: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for line in err.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def _seed_product_rows(url: str) -> UUID:
    """기본 레코드 위에 문서 하나를 두고, 나머지 모든 표에도 행이 있게 심는다. 뒤에 표를 더하면
    여기에 그 표의 행을 더한다(`_digests_at_backup`). 문서의 UUID를 낸다."""
    document = new_id()
    with psycopg.connect(url, autocommit=True) as connection:
        group = connection.execute("SELECT id FROM groups LIMIT 1").fetchone()
        version = connection.execute("SELECT id FROM index_versions LIMIT 1").fetchone()
        assert group is not None and version is not None
        source = new_id()
        connection.execute(
            "INSERT INTO sources (id, name, kind, created_at)"
            " VALUES (%s, '밀어넣기', 'push', now())",
            [source],
        )
        connection.execute(
            "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
            " content_hash, updated_at, status, generation, created_at, modified_at)"
            " VALUES (%s, %s, 'k', %s, '휴가 규정', 'text/plain', 1, 'h', now(), 'received', 1,"
            " now(), now())",
            [document, source, group[0]],
        )
        connection.execute(
            "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
            " location, embedding, keywords, source_content_hash, group_id, updated_at)"
            " VALUES (%s, %s, %s, 0, '연차는 열다섯 개다', 5, '{}'::jsonb,"
            " array_fill(0.5::real, ARRAY[1024])::vector, to_tsvector('simple', '연차'), 'h',"
            " %s, now())",
            [new_id(), document, version[0], group[0]],
        )
        session = new_id()
        connection.execute(
            "INSERT INTO operator_accounts (name, tier, password_hash, created_at)"
            " VALUES ('kim', 'admin', 'hash-kim', now())"
        )
        connection.execute(
            "INSERT INTO login_sessions (id, account_name, logged_in_at, last_refreshed_at)"
            " VALUES (%s, 'kim', now(), now())",
            [session],
        )
        connection.execute(
            "INSERT INTO refresh_tokens (token_hash, session_id, created_at)"
            " VALUES ('token-kim', %s, now())",
            [session],
        )
        connection.execute(
            "INSERT INTO password_links (token_hash, account_name, created_at, expires_at)"
            " VALUES ('link-kim', 'kim', now(), now() + interval '1 day')"
        )
        connection.execute(
            "INSERT INTO login_events (occurred_at, kind, target_account)"
            " VALUES (now(), 'account_created', 'kim')"
        )
        connection.execute(
            "INSERT INTO search_timings (searched_at, total_ms, embedding_ms, sql_ms)"
            " VALUES (now(), 12.5, 3.5, 4.5)"
        )
        connection.execute(
            "INSERT INTO search_copies (index_version_id, copy_id, format_version, fill_started_at)"
            " VALUES (%s, %s, 1, now())",
            [version[0], new_id()],
        )
        connection.execute(
            "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
            " left_by_chunk_change, first_marked_at) VALUES (%s, %s, false, true, now())",
            [document, version[0]],
        )
    _seed_touch_targets(url)
    _seed_evaluation_schedule(url)
    _seed_remaining_rows(url, document)
    return document


def _seed_remaining_rows(url: str, document: UUID) -> None:
    """나머지 표의 행을 심는다. 동기화 기록과 평가 실행은 대기 중으로 두어 복원이 바꾸는 칸이 실제로
    바뀌게 한다."""
    with psycopg.connect(url, autocommit=True) as connection:
        version = connection.execute("SELECT id FROM index_versions LIMIT 1").fetchone()
        source = connection.execute("SELECT id FROM sources WHERE name = 'docs'").fetchone()
        job = connection.execute("SELECT id FROM jobs WHERE kind = 'sync_source'").fetchone()
        eval_set = connection.execute("SELECT id FROM eval_sets").fetchone()
        assert version is not None and source is not None
        assert job is not None and eval_set is not None
        connection.execute(
            "INSERT INTO document_contents (document_id, parser_name, parser_interface_version,"
            " parser_library_version, blocks, parsed_content_hash, text_hash, parsed_at)"
            " VALUES (%s, 'text', '1', '1', '[]'::jsonb, 'h', 'h', now())",
            [document],
        )
        connection.execute(
            "INSERT INTO document_index_states (document_id, index_version_id, status,"
            " chunk_count, updated_at) VALUES (%s, %s, 'indexed', 1, now())",
            [document, version[0]],
        )
        connection.execute(
            "INSERT INTO reindex_misses (document_id, index_version_id, content_hash, by_model)"
            " VALUES (%s, %s, 'h', false)",
            [document, version[0]],
        )
        connection.execute(
            "INSERT INTO archived_chunks (id, document_id, index_version_id, ordinal, text,"
            " token_count, location, embedding, keywords, source_content_hash, group_id,"
            " updated_at, archived_at)"
            " SELECT %s, document_id, index_version_id, ordinal, text, token_count, location,"
            " embedding, keywords, source_content_hash, group_id, updated_at, now() FROM chunks",
            [new_id()],
        )
        connection.execute(
            "INSERT INTO sync_records (id, source_id, job_id, trigger, created_at, status)"
            " VALUES (%s, %s, %s, 'manual', now(), 'queued')",
            [new_id(), source[0], job[0]],
        )
        connection.execute(
            "INSERT INTO tokens (id, name, token_hash, role, created_at)"
            " VALUES (%s, 'reader', 'hash-reader', 'reader', now())",
            [new_id()],
        )
        query, run, run_query = new_id(), new_id(), new_id()
        connection.execute(
            "INSERT INTO eval_queries (id, eval_set_id, position, query, style, style_auto,"
            " fingerprint) VALUES (%s, %s, 0, '연차 며칠', 'sentence', true, 'f')",
            [query, eval_set[0]],
        )
        connection.execute(
            "INSERT INTO eval_evidence (id, query_id, position, source_name, document_key, kind)"
            " VALUES (%s, %s, 0, 'docs', 'k', 'document')",
            [new_id(), query],
        )
        connection.execute(
            "INSERT INTO eval_runs (id, eval_set_id, knowledge_base_id, status, judgment_status,"
            " rerank, started_by_kind, started_by_name, requested_at)"
            " SELECT %s, %s, id, 'queued', 'queued', false, 'account', 'kim', now()"
            " FROM knowledge_bases WHERE is_default",
            [run, eval_set[0]],
        )
        connection.execute(
            "INSERT INTO eval_run_queries (id, run_id, query_id, position, query, style, evidence,"
            " fingerprint) VALUES (%s, %s, %s, 0, '연차 며칠', 'sentence', '[]'::jsonb, 'f')",
            [run_query, run, query],
        )
        connection.execute(
            "INSERT INTO eval_run_hits (id, run_query_id, document_id, source_name, document_key,"
            " document_name) VALUES (%s, %s, %s, 'docs', 'k', '휴가 규정')",
            [new_id(), run_query, document],
        )
        connection.execute(
            "INSERT INTO eval_rerank_scores (id, model, query_sha256, text_sha256, score,"
            " last_used_at) VALUES (%s, 'reranker', 'q', 't', 0.5, now())",
            [new_id()],
        )
        connection.execute(
            "INSERT INTO eval_judgments (id, query_sha256, text_sha256, model, prompt_version,"
            " relevant, last_used_at) VALUES (%s, 'q', 't', 'judge', 1, true, now())",
            [new_id()],
        )


def _wreck_product_rows(url: str) -> None:
    """백업한 뒤에 일어난 변화를 흉내 낸다. 문서와 거기 딸린 행, 계정 쪽 행을 지우고 새 행을
    더한다."""
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("TRUNCATE documents CASCADE")
        connection.execute("DELETE FROM refresh_tokens")
        connection.execute("DELETE FROM login_sessions")
        connection.execute("DELETE FROM password_links")
        connection.execute("DELETE FROM operator_accounts")
        connection.execute("DELETE FROM login_events")
        connection.execute("DELETE FROM search_timings")
        connection.execute(
            "INSERT INTO operator_accounts (name, tier, created_at) VALUES ('lee', 'admin', now())"
        )
        connection.execute(
            "INSERT INTO login_events (occurred_at, kind) VALUES (now(), 'login_failed')"
        )


def _wait_until_alone(url: str) -> None:
    """이 데이터베이스에 다른 접속이 없어질 때까지 잠깐 기다린다. 끊은 접속이 목록에서 사라지는
    데 시간이 걸리기 때문이다."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        count = _scalar(
            url,
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
            " AND pid <> pg_backend_pid() AND backend_type = 'client backend'",
        )
        if count == 0:
            return
        time.sleep(0.1)
    pytest.fail("다른 접속이 남아 있다")


def test_진짜_백업으로_되돌리면_모든_표와_원본이_백업한_때와_같다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    _put_blob(data_dir, BLOB_KEY, ORIGINAL)
    before_blobs = _blob_files(data_dir)
    _require_known_exclusions(url)
    seeded = _digests(url)
    assert all(seeded[table][0] > 0 for table in NOT_DUMPED)
    other_jobs = _other_jobs(url)
    assert other_jobs
    name = _create(capfd)
    # 만들기가 끝난 뒤에 읽는다. 덤프에는 이 백업을 만든 작업의 행이 들어 있다.
    before_rows = _digests_at_backup(url)
    # 만들기가 자료를 지우거나 바꾸면 덤프와 위 요약이 함께 틀리므로 만들기 앞과도 견준다. 만들기는
    # 복원이 아니므로 작업 표 말고는 모든 칸을 견주고, 백업 작업이 아닌 작업 행은 그대로여야 한다.
    assert _without_jobs(_digests(url)) == _without_jobs(seeded)
    assert _other_jobs(url) == other_jobs
    _wreck_product_rows(url)
    _put_blob(data_dir, BLOB_KEY, CHANGED)
    _put_blob(data_dir, EXTRA_BLOB_KEY, b"added after the backup")
    assert _comparable_digests(url) != before_rows
    _wait_until_alone(url)

    code, out, err = _restore(capfd, name)

    assert code == 0, err
    assert _comparable_digests(url) == before_rows
    restored = _digests(url)
    assert {table: restored[table][0] for table in NOT_DUMPED} == dict.fromkeys(NOT_DUMPED, 0)
    assert _blob_files(data_dir) == before_blobs == {BLOB_KEY: ORIGINAL}
    assert out.startswith("확인할 것:")
    assert len(out.splitlines()) >= 5
    assert out.splitlines()[-1] == (
        "6. 검색 사본을 다시 채우는 동안에는 검색이 되지 않습니다. 작업자가 뜨면 저절로 채우고,"
        " 진행은 대시보드에서 봅니다."
    )
    assert "복원했습니다" in err
    assert list(path.name for path in backup_dir.iterdir()) == [name]


@contextmanager
def _server(settings: Settings) -> Generator[str]:
    """서버 하나를 띄우고 닫는다. 닫아야 데이터베이스의 다른 접속이 없어지므로 `run_server`
    고정물을 쓰지 않는다."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port: int = sock.getsockname()[1]
    config = uvicorn.Config(
        create_app(settings), log_config=None, access_log=False, loop="asyncio:SelectorEventLoop"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + SERVER_SECONDS
    while not server.started:
        if time.monotonic() > deadline:
            pytest.fail("서버가 제때 뜨지 않았다")
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(SERVER_SECONDS)
        sock.close()


def _cookie(response: httpx.Response) -> dict[str, str]:
    pairs = [line.split(";", 1)[0] for line in response.headers.get_list("set-cookie")]
    return {"Cookie": "; ".join(pairs)}


def test_되돌린_뒤에는_백업한_때의_비밀번호로_로그인되고_그_전에_받은_로그인_상태가_통한다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    monkeypatch.setattr(sys, "stdin", io.StringIO(PASSWORD + "\n"))
    assert _call(capfd, ["create-system-admin", "root"])[0] == 0
    settings = make_settings(url)
    with _server(settings) as base_url:
        first = httpx.post(
            base_url + "/api/v1/auth/login", json={"name": "root", "password": PASSWORD}
        )
        assert first.status_code == 204
    name = _create(capfd)
    monkeypatch.setattr(sys, "stdin", io.StringIO(OTHER_PASSWORD + "\n"))
    assert _call(capfd, ["create-system-admin", "root"])[0] == 0
    _wait_until_alone(url)

    code, _, err = _restore(capfd, name)

    assert code == 0, err
    _wait_until_alone(url)
    with _server(settings) as base_url:
        again = httpx.post(
            base_url + "/api/v1/auth/login", json={"name": "root", "password": PASSWORD}
        )
        renewed = httpx.post(base_url + "/api/v1/auth/refresh", headers=_cookie(first))
        other = httpx.post(
            base_url + "/api/v1/auth/login", json={"name": "root", "password": OTHER_PASSWORD}
        )
    assert (again.status_code, renewed.status_code, other.status_code) == (204, 204, 401)


def _seed_touch_targets(url: str) -> None:
    """손대기 넷의 대상을 심는다. 일정 있는 원천과 전부터 멈춘 원천, 켠 예약과 전부터 끈 예약,
    대기 중인 동기화 작업."""
    with psycopg.connect(url, autocommit=True) as connection:
        group = connection.execute("SELECT id FROM groups LIMIT 1").fetchone()
        assert group is not None
        docs = new_id()
        for source, name, paused in ((docs, "docs", False), (new_id(), "was-paused", True)):
            connection.execute(
                "INSERT INTO sources (id, name, kind, connector, config, group_id, schedule,"
                " next_run_at, paused, created_at) VALUES (%s, %s, 'pull', 'folder', %s, %s,"
                " '0 3 * * *', %s, %s, now())",
                [source, name, json.dumps({}), group[0], None if paused else "2030-01-01", paused],
            )
        for name, enabled in (("nightly", True), ("old", False)):
            connection.execute(
                "INSERT INTO backup_schedules (id, name, schedule, retention, enabled,"
                " next_run_at, created_at, updated_at) VALUES (%s, %s, '0 2 * * *', 7, %s, %s,"
                " now(), now())",
                [new_id(), name, enabled, "2030-01-01" if enabled else None],
            )
        connection.execute(
            "INSERT INTO jobs (id, kind, status, run_after, request_id, created_at, source_id)"
            " VALUES (%s, 'sync_source', 'queued', now(), %s, now(), %s)",
            [new_id(), new_id(), docs],
        )


def _seed_evaluation_schedule(url: str) -> None:
    """기본 지식베이스에 켜진 평가 일정 하나를 둔다."""
    with psycopg.connect(url, autocommit=True) as connection:
        set_id = new_id()
        connection.execute(
            "INSERT INTO eval_sets (id, name, modified_at, created_at)"
            " VALUES (%s, '규정 질의', now(), now())",
            [set_id],
        )
        connection.execute(
            "INSERT INTO eval_schedules (id, eval_set_id, knowledge_base_id, rerank, schedule,"
            " enabled, next_run_at, last_enabled_at, created_at, updated_at)"
            " SELECT %s, %s, id, false, '0 3 * * 1', true, '2030-01-01', now(), now(), now()"
            " FROM knowledge_bases WHERE is_default",
            [new_id(), set_id],
        )


def test_복원은_일정_있는_원천과_백업_예약을_멈추고_그_이름을_확인할_것에_찍는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_touch_targets(url)
    _seed_evaluation_schedule(url)
    name = _create(capfd)
    _wait_until_alone(url)

    code, out, err = _restore(capfd, name)

    assert code == 0, err
    assert "복원이 꺼 둔 평가 일정(평가 세트 / 지식베이스): 규정 질의 / default." in out
    assert "복원이 일시 중지한 원천: docs." in out
    assert "전부터 일시 중지였던 원천: was-paused." in out
    assert "복원이 꺼 둔 백업 예약: nightly." in out
    assert "전부터 꺼져 있던 백업 예약: old." in out
    # 백업한 뒤에 만든 토큰이 사라진다는 것과 다시 만드는 법(api-port-and-reader-token 명세 "백업을
    # 복원한 뒤").
    lines = out.splitlines()
    assert (
        "4. 백업한 뒤에 막은 계정과 회수한 인증 토큰은 되살아납니다. 다시 막거나 회수하세요."
        " 백업한 뒤에 발급한 인증 토큰은 사라졌습니다. 다시 발급해 그 토큰을 쓰던 프로그램에"
        " 적으세요. 읽기 토큰은 서버를 띄운 뒤"
        " `docker compose exec -T server rag-engine create-reader-token <이름> --replace`로 다시"
        " 만듭니다. 지식베이스 범위나 만료를 정했던 토큰은 이 명령 대신 관리자 페이지에서 다시"
        " 발급하세요."
    ) in lines
    assert (
        "5. 백업이 새었다고 보면 서버를 띄운 뒤 서명 키를 바꾸세요:"
        " `docker compose exec server rag-engine rotate-signing-key`"
    ) in lines
    with psycopg.connect(url, autocommit=True) as connection:
        sources = connection.execute(
            "SELECT name, paused, next_run_at FROM sources WHERE kind = 'pull' ORDER BY name"
        ).fetchall()
        schedules = connection.execute(
            "SELECT enabled, next_run_at FROM backup_schedules"
        ).fetchall()
        closed = connection.execute(
            "SELECT status, last_error_code FROM jobs WHERE kind = 'sync_source'"
        ).fetchall()
    assert sources == [("docs", True, None), ("was-paused", True, None)]
    assert schedules == [(False, None), (False, None)]
    assert closed == [("failed", "sync_cancelled")]


def test_표가_없는_빈_데이터베이스에도_되돌려_백업한_때와_같아진다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    empty_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    _seed_product_rows(seeded_command_environment)
    name = _create(capfd)
    before = _digests_at_backup(seeded_command_environment)
    monkeypatch.setenv("RAG_DATABASE_URL", empty_database_url)

    code, _, err = _restore(capfd, name)

    assert code == 0, err
    assert "비어 있음" in err
    assert _comparable_digests(empty_database_url) == before


def test_모양_번호가_다른_데이터베이스에도_되돌리고_번호는_백업의_것이_된다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    make_seeded_database: Callable[[], str],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    _seed_product_rows(seeded_command_environment)
    revision = _scalar(seeded_command_environment, "SELECT version_num FROM alembic_version")
    name = _create(capfd)
    before = _digests_at_backup(seeded_command_environment)
    other = make_seeded_database()
    with psycopg.connect(other, autocommit=True) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '0006'")
    monkeypatch.setenv("RAG_DATABASE_URL", other)

    code, _, err = _restore(capfd, name)

    assert code == 0, err
    assert "이 서버와 다른 모양(0006)" in err
    assert _comparable_digests(other) == before
    assert _scalar(other, "SELECT version_num FROM alembic_version") == revision


def _truncate(path: Path) -> None:
    path.write_bytes(path.read_bytes()[:-30])


def _flip_one_byte(path: Path) -> None:
    data = path.read_bytes()
    index = data.index(ORIGINAL)
    path.write_bytes(data[:index] + b"U" + data[index + 1 :])


@pytest.mark.parametrize(
    "spec",
    [
        BackupSpec(extra_members={"blobs/../evil": b"x"}),
        BackupSpec(format=2),
        BackupSpec(revision="9999"),
        BackupSpec(revision="0006"),
        BackupSpec(release="9.9.10"),
    ],
    ids=["상위_폴더_멤버", "더_큰_형식", "모르는_모양_번호", "0006_모양_번호", "더_새_릴리스"],
)
def test_거절되는_백업은_아무것도_바꾸지_않고_1로_끝난다(
    spec: BackupSpec,
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    marker_release_number: str,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    _put_blob(data_dir, EXTRA_BLOB_KEY, b"current")
    before_rows, before_blobs = _digests(url), _blob_files(data_dir)
    path = write_backup(backup_dir, spec)

    code, out, err = _restore(capfd, path.name)

    assert (code, out) == (1, "")
    assert "복원하지 않습니다" in err
    assert _digests(url) == before_rows
    assert _blob_files(data_dir) == before_blobs


@pytest.mark.parametrize(
    "damage", [_truncate, _flip_one_byte], ids=["끝이_잘림", "바이트_하나_변조"]
)
def test_깨진_백업은_아무것도_바꾸지_않고_1로_끝난다(
    damage: Callable[[Path], None],
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    _put_blob(data_dir, EXTRA_BLOB_KEY, b"current")
    before_rows, before_blobs = _digests(url), _blob_files(data_dir)
    path = write_backup(backup_dir)
    damage(path)

    code, out, err = _restore(capfd, path.name)

    assert (code, out) == (1, "")
    assert "복원하지 않습니다" in err
    assert _digests(url) == before_rows
    assert _blob_files(data_dir) == before_blobs


def test_끝에_줄바꿈이_붙은_이름은_파일이_있어도_거절한다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    path = write_backup(backup_dir)

    code, out, err = _restore(capfd, path.name + "\n")

    assert (code, out) == (1, "")
    assert "백업 파일의 이름이 아닙니다" in err
    assert _blob_files(data_dir) == {}


def test_터미널이_아닌데_yes도_없으면_묻지_못해_거절한다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    path = write_backup(backup_dir)

    code, out, err = _restore(capfd, path.name, yes=False)

    assert (code, out) == (1, "")
    assert "--yes" in err
    assert _blob_files(data_dir) == {}


class _Terminal(io.StringIO):
    """터미널로 보이는 표준 입력(`isatty`가 참)."""

    def isatty(self) -> bool:
        return True


def test_터미널에서는_y를_쳐야_되돌리고_다른_답이면_아무것도_바꾸지_않는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    path = write_backup(backup_dir)

    monkeypatch.setattr(sys, "stdin", _Terminal("n\n"))
    declined = _restore(capfd, path.name, yes=False)
    assert declined[0] == 1
    assert "복원하지 않았습니다" in declined[2]
    # 물음은 표준 오류로 간다. 표준 출력만 파일로 돌려도 사람이 물음을 본다.
    assert "y를 입력하세요" in declined[2]
    assert "y를 입력하세요" not in declined[1]
    assert _blob_files(data_dir) == {}

    monkeypatch.setattr(sys, "stdin", _Terminal("y\n"))
    accepted = _restore(capfd, path.name, yes=False)
    assert accepted[0] == 0, accepted[2]
    assert _blob_files(data_dir) == {BLOB_KEY: ORIGINAL}


def test_다른_접속이_있으면_거절하고_아무것도_바꾸지_않는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    before = _digests(url)
    path = write_backup(backup_dir)

    with psycopg.connect(url, autocommit=True):
        code, out, err = _restore(capfd, path.name)

    assert (code, out) == (1, "")
    assert "docker compose stop server worker admin" in err
    assert _digests(url) == before
    assert _blob_files(data_dir) == {}


def _rewrite_blob(backup: Path, replacement: bytes) -> None:
    """같은 멤버로 백업 파일을 다시 짠다. 원본 멤버의 바이트만 바꾸고 덤프와 확인값 파일은 그대로
    둔다. 읽기 확인을 지난 뒤 원본이 바뀐 파일을 진짜 파일로 만든다."""
    with zipfile.ZipFile(backup) as archive:
        members = [(info.filename, archive.read(info.filename)) for info in archive.infolist()]
    with zipfile.ZipFile(backup, "w", zipfile.ZIP_STORED, allowZip64=True) as archive:
        for name, data in members:
            archive.writestr(zipfile.ZipInfo(name), replacement if name == BLOB_KEY else data)


class _SwappingTerminal(_Terminal):
    """`y`를 받기 직전에 백업 파일의 원본 멤버를 바꾸는 터미널. 읽기 확인은 이미 끝났으므로
    데이터베이스 단계는 덤프가 그대로라 지나고, 원본을 채울 때 확인값이 어긋나 멈춘다."""

    def __init__(self, backup: Path) -> None:
        super().__init__()
        self._backup = backup

    def readline(self, size: int | None = -1, /) -> str:
        _rewrite_blob(self._backup, b"U" * len(ORIGINAL))
        return "y\n"


def test_원본_단계가_실패하면_데이터베이스는_복원되고_같은_명령을_다시_치면_맞춰진다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    _put_blob(data_dir, BLOB_KEY, ORIGINAL)
    name = _create(capfd)
    before = _digests_at_backup(url)
    _wreck_product_rows(url)
    _put_blob(data_dir, EXTRA_BLOB_KEY, b"added after the backup")
    _wait_until_alone(url)

    backup = backup_dir / name
    intact = backup.read_bytes()
    monkeypatch.setattr(sys, "stdin", _SwappingTerminal(backup))
    failed = _restore(capfd, name, yes=False)
    assert failed[0] == 1
    assert "복원을 끝내지 못했습니다" in failed[2]
    assert "같은 명령을 다시 돌리면" in failed[2]
    assert "확인할 것:" not in failed[1]
    assert _comparable_digests(url) == before
    assert _blob_files(data_dir) == {}

    backup.write_bytes(intact)
    again = _restore(capfd, name)

    assert again[0] == 0, again[2]
    assert _blob_files(data_dir) == {BLOB_KEY: ORIGINAL}
    assert _comparable_digests(url) == before


# 덤프를 푸는 `pg_restore`만 정한 바이트에서 죽게 하는 앞머리. 읽기 확인 6의
# `pg_restore -f /dev/null`은 죽이지 않아야 확인을 지나 데이터베이스 단계에서 죽는 장면이 된다.
DYING_TOOLS = """\
import os
import subprocess
import sys

CONTAINER_TOOLS = {container_tools!r}
arguments = sys.argv[1:]
environment = dict(os.environ)
unpacks = arguments[0] == "pg_restore" and "-f" in arguments
if unpacks and arguments[arguments.index("-f") + 1] != "-":
    environment.pop("PG_CONTAINER_TOOLS_DIE_AFTER_BYTES", None)
raise SystemExit(
    subprocess.run([sys.executable, CONTAINER_TOOLS, *arguments], env=environment).returncode
)
"""


def test_덤프를_풀다_도구가_죽으면_데이터베이스와_원본은_복원_전_그대로다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    _put_blob(data_dir, BLOB_KEY, ORIGINAL)
    monkeypatch.setenv("RAG_PG_TOOLS_PREFIX", json.dumps(CONTAINER_PREFIX))
    name = _create(capfd)
    _wreck_product_rows(url)
    _put_blob(data_dir, BLOB_KEY, CHANGED)
    wrecked, wrecked_blobs = _digests(url), _blob_files(data_dir)
    _wait_until_alone(url)
    wrapper = tmp_path / "dying_tools.py"
    wrapper.write_text(DYING_TOOLS.format(container_tools=str(CONTAINER_PREFIX[1])), "utf-8")
    monkeypatch.setenv("RAG_PG_TOOLS_PREFIX", json.dumps([sys.executable, str(wrapper)]))
    monkeypatch.setenv("PG_CONTAINER_TOOLS_DIE_AFTER_BYTES", "3000")

    code, out, err = _restore(capfd, name)

    assert (code, out) == (1, "")
    assert "복원하지 못했습니다" in err
    assert _digests(url) == wrecked
    assert _blob_files(data_dir) == wrecked_blobs


def test_성공하면_시작과_끝이_백업_이름과_함께_로그에_남는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    path = write_backup(backup_dir)

    code, _, err = _restore(capfd, path.name)

    assert code == 0, err
    events = [event for event in _log_events(err) if str(event["event"]).startswith("restore_")]
    assert [event["event"] for event in events] == ["restore_started", "restore_finished"]
    assert {event["backup"] for event in events} == {path.name}
    assert events[1]["blob_count"] == 1


def test_도구가_낸_글은_터미널에만_보이고_로그에는_없다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    path = write_backup(backup_dir)
    monkeypatch.setenv("FAKE_PG_PSQL_EXIT", "1")
    monkeypatch.setenv("FAKE_PG_STDERR", MARKER)

    code, out, err = _restore(capfd, path.name)

    assert (code, out) == (1, "")
    assert MARKER in err.splitlines()
    events = _log_events(err)
    assert all(MARKER not in json.dumps(event, ensure_ascii=False) for event in events)
    failed = [event for event in events if event["event"] == "restore_failed"]
    stages = [event["stage"] for event in failed]
    assert stages == ["database"], f"실패 로그의 단계 목록: {stages}"
    assert _blob_files(data_dir) == {}


def test_백업_폴더가_없으면_복원하기_전에_까닭을_알리고_1로_끝난다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_BACKUP_DIR", str(backup_dir / "없는-폴더"))

    code, out, err = _restore(capfd, "rag-engine-20261206T170000Z-command.backup")

    assert (code, out) == (1, "")
    assert "RAG_BACKUP_DIR" in err
    assert _blob_files(data_dir) == {}


def test_백업_폴더가_비울_원본_폴더_안에_있으면_거절하고_백업과_데이터를_그대로_둔다(
    seeded_command_environment: str,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    url = seeded_command_environment
    _seed_product_rows(url)
    before = _digests(url)
    inside = data_dir / "blobs" / "backups"
    inside.mkdir(parents=True)
    path = write_backup(inside)
    monkeypatch.setenv("RAG_BACKUP_DIR", str(inside))

    code, out, err = _restore(capfd, path.name)

    assert (code, out) == (1, "")
    assert "백업 폴더가 지울 원본 폴더(blobs) 안에 있다" in err
    assert path.is_file()
    assert _digests(url) == before


def test_인자가_틀리면_종료_코드_2다(
    seeded_command_environment: str, capfd: pytest.CaptureFixture[str]
) -> None:
    for arguments in (
        ["backup", "restore"],
        ["backup", "restore", "a.backup", "b.backup"],
        ["backup", "restore", "a.backup", "--force"],
    ):
        with pytest.raises(SystemExit) as caught:
            main(arguments)
        assert caught.value.code == 2
    assert capfd.readouterr().out == ""
