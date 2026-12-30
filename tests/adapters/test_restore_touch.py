"""복원이 덤프를 넣은 같은 트랜잭션에서 하는 손대기의 SQL과 그 출력 읽기(backup-upgrade 티켓 07).

손대기는 일정이 있는 가져오는 원천을 일시 중지로 돌리고, 대기 중이거나 도는 동기화를 취소하고, 백업
예약과 평가 일정을 모두 끄고, 백업에 든 `backup` 작업을 닫고, 대기 중이거나 도는 평가를
닫는다(eval-screen
10). 멈춘 것과 전부터 멈춰 있던 것을 가르는 이름을
끝 문장이 찍는다. SQL은 덤프의 모양(마이그레이션 0007)에 대고 돌므로 실제 표에 넣어 확인한다.
`psql`의 메타 명령(`\\pset`)이 든 전체 글은 명령 시험이 진짜 도구로 확인한다.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import LiteralString
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql

from rag_engine.adapters.postgres.migrate import (
    MIGRATIONS_DIRECTORY,
    async_database_url,
    upgrade_to_head,
)
from rag_engine.adapters.postgres.restore_touch import PostgresRestoreTouch
from rag_engine.domain.backup_restore import RestoreTouched
from rag_engine.domain.identifiers import new_id

NOW = datetime(2026, 12, 6, 17, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 7, 2, 0, tzinfo=UTC)
BACKUP_JOB = UUID("01990000-0000-7000-8000-0000000000aa")


@pytest.fixture
def connection(empty_database_url: str) -> Iterator[psycopg.Connection]:
    upgrade_to_head(empty_database_url)
    with psycopg.connect(empty_database_url, autocommit=True) as opened:
        yield opened


def _insert(connection: psycopg.Connection, table: str, **values: object) -> UUID:
    row = {"id": new_id(), **values}
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(column) for column in row),
        sql.SQL(", ").join(sql.Placeholder() for _ in row),
    )
    connection.execute(query, list(row.values()))
    identifier = row["id"]
    assert isinstance(identifier, UUID)
    return identifier


def _group(connection: psycopg.Connection) -> UUID:
    return _insert(connection, "groups", name="g")


def _pull_source(
    connection: psycopg.Connection,
    group: UUID,
    name: str,
    *,
    schedule: str | None = "0 3 * * *",
    paused: bool = False,
    deleted_at: datetime | None = None,
) -> UUID:
    return _insert(
        connection,
        "sources",
        name=name,
        kind="pull",
        connector="folder",
        config=json.dumps({}),
        group_id=group,
        schedule=schedule,
        next_run_at=None if paused or schedule is None else LATER,
        paused=paused,
        deleted_at=deleted_at,
        created_at=NOW,
    )


def _job(
    connection: psycopg.Connection,
    kind: str,
    status: str,
    *,
    source_id: UUID | None = None,
    job_id: UUID | None = None,
) -> UUID:
    values: dict[str, object] = {
        "kind": kind,
        "status": status,
        "run_after": NOW,
        "request_id": new_id(),
        "created_at": NOW,
        "source_id": source_id,
        "leased_until": LATER if status == "running" else None,
    }
    if job_id is not None:
        values["id"] = job_id
    return _insert(connection, "jobs", **values)


def _record(
    connection: psycopg.Connection, source_id: UUID, job_id: UUID | None, status: str
) -> UUID:
    return _insert(
        connection,
        "sync_records",
        source_id=source_id,
        job_id=job_id,
        trigger="manual",
        created_at=NOW,
        status=status,
    )


def _schedule(connection: psycopg.Connection, name: str, *, enabled: bool) -> UUID:
    return _insert(
        connection,
        "backup_schedules",
        name=name,
        schedule="0 2 * * *",
        retention=7,
        enabled=enabled,
        next_run_at=LATER if enabled else None,
        created_at=NOW,
        updated_at=NOW,
    )


def _touch(connection: psycopg.Connection, backup_job_id: UUID = BACKUP_JOB) -> RestoreTouched:
    """`sql`이 돌리는 차례대로 손대기 문장들을 돌리고 끝 문장의 출력을 `read`로 읽는다."""
    *before, last = PostgresRestoreTouch().statements(backup_job_id)
    for statement in before:
        connection.execute(statement.encode())
    row = connection.execute(last.encode()).fetchone()
    assert row is not None
    return PostgresRestoreTouch().read((row[0] + "\n").encode())


def _value(connection: psycopg.Connection, query: LiteralString, *params: object) -> object:
    row = connection.execute(query, list(params)).fetchone()
    assert row is not None
    return row[0]


def test_일정이_있는_가져오는_원천은_일시_중지로_돌리고_다음_실행_시각을_비운다(
    connection: psycopg.Connection,
) -> None:
    group = _group(connection)
    _pull_source(connection, group, "docs")

    touched = _touch(connection)

    assert touched.paused_sources == ("docs",)
    row = connection.execute("SELECT paused, next_run_at FROM sources WHERE name = 'docs'")
    assert row.fetchone() == (True, None)


def test_전부터_일시_중지였던_원천은_바꾸지_않고_따로_낸다(connection: psycopg.Connection) -> None:
    group = _group(connection)
    _pull_source(connection, group, "was-paused", paused=True)
    _pull_source(connection, group, "docs")

    touched = _touch(connection)

    assert touched.paused_sources == ("docs",)
    assert touched.already_paused_sources == ("was-paused",)


def test_지움_표시가_있는_원천도_일정이_있으면_일시_중지로_돌린다(
    connection: psycopg.Connection,
) -> None:
    group = _group(connection)
    _pull_source(connection, group, "gone", deleted_at=NOW)

    touched = _touch(connection)

    assert touched.paused_sources == ("gone",)


def test_일정이_없는_원천과_밀어_넣는_원천은_건드리지_않는다(
    connection: psycopg.Connection,
) -> None:
    group = _group(connection)
    _pull_source(connection, group, "manual-only", schedule=None)
    _insert(connection, "sources", name="pushed", kind="push", created_at=NOW)

    touched = _touch(connection)

    assert touched == RestoreTouched()
    paused = connection.execute("SELECT name FROM sources WHERE paused ORDER BY name")
    assert paused.fetchall() == []


def test_원천의_이름들은_이름_순서로_낸다(connection: psycopg.Connection) -> None:
    group = _group(connection)
    for name in ("b", "c", "a"):
        _pull_source(connection, group, name)

    assert _touch(connection).paused_sources == ("a", "b", "c")


def test_대기_중이거나_도는_동기화는_작업과_기록을_sync_cancelled로_닫는다(
    connection: psycopg.Connection,
) -> None:
    group = _group(connection)
    source = _pull_source(connection, group, "docs")
    other = _pull_source(connection, group, "other")
    queued = _job(connection, "sync_source", "queued", source_id=source)
    running = _job(connection, "sync_source", "running", source_id=other)
    queued_record = _record(connection, source, queued, "queued")
    running_record = _record(connection, other, running, "running")

    _touch(connection)

    for job in (queued, running):
        row = connection.execute(
            "SELECT status, last_error_code, leased_until, finished_at IS NOT NULL"
            " FROM jobs WHERE id = %s",
            [job],
        )
        assert row.fetchone() == ("failed", "sync_cancelled", None, True)
    for record in (queued_record, running_record):
        row = connection.execute(
            "SELECT status, failure_code, finished_at IS NOT NULL, cancel_requested_at IS NOT NULL"
            " FROM sync_records WHERE id = %s",
            [record],
        )
        assert row.fetchone() == ("failed", "sync_cancelled", True, True)


def test_이미_끝난_동기화는_그대로_둔다(connection: psycopg.Connection) -> None:
    group = _group(connection)
    source = _pull_source(connection, group, "docs")
    done = _job(connection, "sync_source", "succeeded", source_id=source)
    record = _record(connection, source, done, "succeeded")

    _touch(connection)

    assert _value(connection, "SELECT status FROM jobs WHERE id = %s", done) == "succeeded"
    assert _value(connection, "SELECT status FROM sync_records WHERE id = %s", record) == (
        "succeeded"
    )


def test_백업한_순간_돌던_백업_작업은_성공으로_닫는다(connection: psycopg.Connection) -> None:
    _job(connection, "backup", "running", job_id=BACKUP_JOB)

    _touch(connection)

    row = connection.execute(
        "SELECT status, last_error_code, leased_until, finished_at IS NOT NULL"
        " FROM jobs WHERE id = %s",
        [BACKUP_JOB],
    )
    assert row.fetchone() == ("succeeded", None, None, True)


def test_이_백업을_만든_작업이_아닌_백업_작업은_restore_cancelled로_닫는다(
    connection: psycopg.Connection,
) -> None:
    other = _job(connection, "backup", "queued")

    _touch(connection)

    row = connection.execute(
        "SELECT status, last_error_code, finished_at IS NOT NULL FROM jobs WHERE id = %s", [other]
    )
    assert row.fetchone() == ("failed", "restore_cancelled", True)


def test_이미_끝난_백업_작업은_그대로_둔다(connection: psycopg.Connection) -> None:
    finished = _job(connection, "backup", "failed")

    _touch(connection)

    assert _value(connection, "SELECT status FROM jobs WHERE id = %s", finished) == "failed"
    assert _value(connection, "SELECT last_error_code FROM jobs WHERE id = %s", finished) is None


def test_그_밖의_작업은_백업한_때_그대로_둔다(connection: psycopg.Connection) -> None:
    group = _group(connection)
    source = _pull_source(connection, group, "docs")
    cleanup = _job(connection, "cleanup", "queued")
    deleting = _job(connection, "delete_source", "running", source_id=source)

    _touch(connection)

    assert _value(connection, "SELECT status FROM jobs WHERE id = %s", cleanup) == "queued"
    assert _value(connection, "SELECT status FROM jobs WHERE id = %s", deleting) == "running"


def test_켜진_백업_예약을_끄고_다음_실행_시각을_비운다(connection: psycopg.Connection) -> None:
    schedule = _schedule(connection, "daily", enabled=True)

    touched = _touch(connection)

    assert touched.disabled_schedules == ("daily",)
    row = connection.execute(
        "SELECT enabled, next_run_at, updated_at > %s FROM backup_schedules WHERE id = %s",
        [NOW, schedule],
    )
    assert row.fetchone() == (False, None, True)


def test_전부터_꺼져_있던_예약은_바꾸지_않고_따로_낸다(connection: psycopg.Connection) -> None:
    schedule = _schedule(connection, "off", enabled=False)
    _schedule(connection, "daily", enabled=True)

    touched = _touch(connection)

    assert touched.disabled_schedules == ("daily",)
    assert touched.already_disabled_schedules == ("off",)
    row = connection.execute("SELECT updated_at FROM backup_schedules WHERE id = %s", [schedule])
    assert row.fetchone() == (NOW,)


def test_손댈_것이_하나도_없는_데이터베이스는_빈_결과를_낸다(
    connection: psycopg.Connection,
) -> None:
    assert _touch(connection) == RestoreTouched()


def test_이름에_줄바꿈과_따옴표가_들어도_한_줄로_읽는다(connection: psycopg.Connection) -> None:
    group = _group(connection)
    _pull_source(connection, group, 'we"ird\nname\\')

    assert _touch(connection).paused_sources == ('we"ird\nname\\',)


def test_전체_글은_출력_모양을_맞추는_메타_명령_뒤에_문장을_둔다() -> None:
    text = PostgresRestoreTouch().sql(BACKUP_JOB)

    assert text.startswith("\\pset tuples_only on\n\\pset format unaligned\n")
    assert text.endswith("".join(PostgresRestoreTouch().statements(BACKUP_JOB)))
    assert str(BACKUP_JOB) in text


def _line(payload: object, prefix: str = "RESTORE-TOUCH ") -> str:
    # PostgreSQL의 JSON은 비ASCII와 U+2028 같은 문자를 이스케이프하지 않고 그대로 낸다.
    return prefix + json.dumps(payload, ensure_ascii=False)


def _output(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode()


FULL = {
    "paused_sources": ["a"],
    "already_paused_sources": ["b"],
    "disabled_schedules": ["c"],
    "already_disabled_schedules": ["d"],
    "disabled_evaluation_schedules": ["e"],
}


def test_출력의_표식_줄에서_다섯_이름_목록을_읽는다() -> None:
    read = PostgresRestoreTouch().read(_output("set_config", "-----", _line(FULL)))

    assert read == RestoreTouched(("a",), ("b",), ("c",), ("d",), ("e",))


def test_표식_줄이_여럿이면_마지막_것을_읽는다() -> None:
    forged = {**FULL, "paused_sources": ["forged"]}

    read = PostgresRestoreTouch().read(_output(_line(forged), _line(FULL)))

    assert read.paused_sources == ("a",)


@pytest.mark.parametrize(
    "output",
    [
        b"",
        b"no marker here\n",
        _output("RESTORE-TOUCH not json"),
        _output(_line([])),
        _output(_line({"paused_sources": ["a"]})),
        _output(_line({**FULL, "paused_sources": "a"})),
        _output(_line({**FULL, "paused_sources": [1]})),
        b"\xff\xfe RESTORE-TOUCH {}\n",
    ],
)
def test_읽을_수_없는_출력은_ValueError다(output: bytes) -> None:
    with pytest.raises(ValueError, match="손댄"):
        PostgresRestoreTouch().read(output)


@pytest.mark.parametrize("separator", [chr(c) for c in (0x2028, 0x2029, 0x85)])
def test_이름에_유니코드_줄_경계_문자가_들어도_표식_줄을_쪼개지_않는다(separator: str) -> None:
    named = {**FULL, "paused_sources": [f"a{separator}b"]}

    read = PostgresRestoreTouch().read(_output(_line(named)))

    assert read.paused_sources == (f"a{separator}b",)


def test_줄_앞에_다른_글이_붙은_줄은_표식_줄이_아니다() -> None:
    forged = _line({**FULL, "paused_sources": ["forged"]}, prefix="x RESTORE-TOUCH ")

    read = PostgresRestoreTouch().read(_output(_line(FULL), forged))

    assert read.paused_sources == ("a",)


def _evaluation_run(connection: psycopg.Connection, name: str, status: str) -> UUID:
    knowledge_base = _insert(
        connection,
        "knowledge_bases",
        name=f"지식베이스 {name}",
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=1024,
        chunking_strategy="structure_first",
        chunk_tokens=512,
        chunk_overlap_tokens=64,
        is_default=False,
    )
    evaluation_set = _insert(
        connection, "eval_sets", name=f"세트 {name}", modified_at=NOW, created_at=NOW
    )
    return _insert(
        connection,
        "eval_runs",
        eval_set_id=evaluation_set,
        knowledge_base_id=knowledge_base,
        status=status,
        rerank=False,
        started_by_kind="account",
        started_by_name="kim",
        requested_at=NOW,
    )


def _measured_query(connection: psycopg.Connection, run_id: UUID, outcome: str | None) -> None:
    _insert(
        connection,
        "eval_run_queries",
        run_id=run_id,
        query_id=new_id(),
        position=0,
        query="질의",
        style="keyword",
        evidence=json.dumps([]),
        fingerprint="지문",
        outcome=outcome,
    )


def test_대기_중이거나_도는_평가와_그_작업은_restore_cancelled로_닫는다(
    connection: psycopg.Connection,
) -> None:
    queued = _evaluation_run(connection, "대기", "queued")
    running = _evaluation_run(connection, "도는", "running")
    _measured_query(connection, running, "found")
    _measured_query(connection, running, None)
    _job(connection, "run_evaluation", "queued")
    _job(connection, "run_evaluation", "running")

    _touch(connection)

    runs = connection.execute(
        "SELECT id, status, failure_code, finished_at IS NOT NULL, measured_count"
        " FROM eval_runs ORDER BY id"
    ).fetchall()
    assert runs == [
        (queued, "failed", "restore_cancelled", True, 0),
        (running, "failed", "restore_cancelled", True, 1),
    ]
    jobs = connection.execute(
        "SELECT status, last_error_code, finished_at IS NOT NULL, leased_until FROM jobs"
    ).fetchall()
    assert jobs == [("failed", "restore_cancelled", True, None)] * 2


def test_끝난_평가와_그_작업은_건드리지_않는다(connection: psycopg.Connection) -> None:
    _evaluation_run(connection, "끝난", "completed")
    _job(connection, "run_evaluation", "succeeded")

    _touch(connection)

    run = connection.execute("SELECT status, failure_code, finished_at FROM eval_runs")
    assert run.fetchone() == ("completed", None, None)
    assert _value(connection, "SELECT status FROM jobs") == "succeeded"


@pytest.mark.parametrize("judgment", ["queued", "running"])
def test_대기_중이거나_도는_판정과_그_작업은_restore_cancelled로_닫는다(
    connection: psycopg.Connection, judgment: str
) -> None:
    run = _evaluation_run(connection, "끝난", "completed")
    connection.execute(
        "UPDATE eval_runs SET judgment_status = %s, judge_job_id = %s WHERE id = %s",
        (judgment, new_id(), run),
    )
    _job(connection, "judge_evaluation", judgment)

    _touch(connection)

    found = connection.execute(
        "SELECT status, judgment_status, judgment_failure_code, judgment_finished_at IS NOT NULL"
        " FROM eval_runs"
    )
    assert found.fetchone() == ("completed", "failed", "restore_cancelled", True)
    job = connection.execute("SELECT status, last_error_code FROM jobs").fetchone()
    assert job == ("failed", "restore_cancelled")


def test_평가의_표가_없는_옛_백업에서도_끝까지_돈다(empty_database_url: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.attributes["url"] = async_database_url(empty_database_url)
    command.upgrade(config, "0011")

    with psycopg.connect(empty_database_url, autocommit=True) as connection:
        group = _group(connection)
        _pull_source(connection, group, "docs")

        touched = _touch(connection)

    assert touched.paused_sources == ("docs",)


def _evaluation_schedule(connection: psycopg.Connection, name: str, *, enabled: bool) -> UUID:
    knowledge_base = _insert(
        connection,
        "knowledge_bases",
        name=f"지식 {name}",
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=1024,
        chunking_strategy="structure_first",
        chunk_tokens=512,
        chunk_overlap_tokens=64,
        is_default=False,
    )
    evaluation_set = _insert(
        connection, "eval_sets", name=f"세트 {name}", modified_at=NOW, created_at=NOW
    )
    return _insert(
        connection,
        "eval_schedules",
        eval_set_id=evaluation_set,
        knowledge_base_id=knowledge_base,
        rerank=False,
        schedule="0 3 * * 1",
        enabled=enabled,
        next_run_at=LATER if enabled else None,
        last_enabled_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )


def test_켜진_평가_일정을_끄고_다음_실행_시각을_비우고_짝의_이름을_낸다(
    connection: psycopg.Connection,
) -> None:
    second = _evaluation_schedule(connection, "나", enabled=True)
    first = _evaluation_schedule(connection, "가", enabled=True)
    off = _evaluation_schedule(connection, "꺼짐", enabled=False)

    touched = _touch(connection)

    assert touched.disabled_evaluation_schedules == ("세트 가 / 지식 가", "세트 나 / 지식 나")
    rows = connection.execute(
        "SELECT id, enabled, next_run_at, last_enabled_at, updated_at > %s FROM eval_schedules",
        [NOW],
    ).fetchall()
    assert {row[0]: row[1:] for row in rows} == {
        first: (False, None, NOW, True),
        second: (False, None, NOW, True),
        off: (False, None, NOW, False),
    }
