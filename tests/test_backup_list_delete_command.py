"""`rag-engine backup list`와 `rag-engine backup delete <이름>`(backup-upgrade 명세 "관리 명령",
"백업 파일", 스토리 21~23, 37, 44~46).

관리 명령을 실제로 실행한다(선례 `tests/test_backup_create_command.py`). 데이터베이스와 폴더는
진짜다. 표준 출력은 `list`가 찍는 줄만의 것이고, 까닭과 진행은 표준 오류로 간다.
"""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import psycopg
import pytest

from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.domain.backups import BackupFailureRecord, BackupStem
from rag_engine.domain.identifiers import new_id
from rag_engine.main import main

STARTED = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
DAILY = BackupStem(STARTED, "daily")
NOW = BackupStem(STARTED + timedelta(hours=1), "now")
COMMAND = BackupStem(STARTED + timedelta(hours=2), "command")


@pytest.fixture
def backup_dir(seeded_command_environment: str) -> Path:
    return Path(os.environ["RAG_BACKUP_DIR"])


def _run(capfd: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """명령을 돌려 종료 코드, 표준 출력, 표준 오류를 낸다."""
    try:
        main(["backup", *arguments])
        code = 0
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    captured = capfd.readouterr()
    return code, captured.out, captured.err


def _failure(backup_dir: Path, stem: BackupStem, code: str = "interrupted") -> bytes:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=None,
        code=code,
    ).to_json()
    (backup_dir / stem.failure_name).write_bytes(record)
    return record


def _insert_job(
    database_url: str, options: dict[str, object], *, status: str, lease_seconds: float = 0
) -> UUID:
    job_id = new_id()
    now = datetime.now(UTC)
    running = status == "running"
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO jobs (id, kind, options, status, attempts, run_after, leased_until,"
            " worker_id, request_id, created_at, started_at)"
            " VALUES (%s, 'backup', %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                job_id,
                json.dumps(options),
                status,
                1 if running else 0,
                now,
                now + timedelta(seconds=lease_seconds) if running else None,
                "다른-작업자" if running else None,
                new_id(),
                now,
                now if running else None,
            ),
        )
    return job_id


def _job_state(database_url: str, job_id: UUID) -> tuple[str, str | None]:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT status, last_error_code FROM jobs WHERE id = %s", (job_id,)
        ).fetchone()
    assert row is not None
    return row[0], row[1]


def _names(backup_dir: Path) -> list[str]:
    return sorted(path.name for path in backup_dir.iterdir())


def test_list는_줄마다_이름과_바이트_수와_상태를_탭으로_갈라_최근_것부터_찍는다(
    seeded_command_environment: str, backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x" * 10)
    record = _failure(backup_dir, COMMAND)
    (backup_dir / NOW.partial_name).write_bytes(b"y" * 7)
    # 이 줄기를 쥔 도는 작업이 없으면 목록이 `.partial`을 치우므로 기한이 남은 작업을 둔다.
    _insert_job(
        seeded_command_environment,
        {"trigger": "now", "stem": NOW.text},
        status="running",
        lease_seconds=3600,
    )

    code, out, err = _run(capfd, "list")

    assert code == 0
    assert out.splitlines() == [
        f"{COMMAND.backup_name}\t{len(record)}\tfailed",
        f"{NOW.backup_name}\t7\trunning",
        f"{DAILY.backup_name}\t10\tcomplete",
    ]
    assert "backup_closed" not in err


def test_list는_백업이_없으면_아무것도_찍지_않고_0으로_끝난다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = _run(capfd, "list")

    assert (code, out) == (0, "")


def test_list는_같은_줄기의_다_된_백업과_실패_기록을_한_줄만_찍는다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x" * 10)
    _failure(backup_dir, DAILY)

    code, out, _ = _run(capfd, "list")

    assert (code, out.splitlines()) == (0, [f"{DAILY.backup_name}\t10\tcomplete"])


def test_list는_파일이_아직_없는_대기_중인_작업의_줄을_찍지_않는다(
    seeded_command_environment: str, backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x")
    _insert_job(seeded_command_environment, {"trigger": "now"}, status="queued")

    code, out, _ = _run(capfd, "list")

    assert (code, out.splitlines()) == (0, [f"{DAILY.backup_name}\t1\tcomplete"])


def test_list는_백업_폴더_밖의_이름과_하위_폴더는_찍지_않는다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / "memo.txt").write_bytes(b"m")
    (backup_dir / "sub").mkdir()
    (backup_dir / DAILY.backup_name).write_bytes(b"x")

    code, out, _ = _run(capfd, "list")

    assert (code, out.splitlines()) == (0, [f"{DAILY.backup_name}\t1\tcomplete"])


def test_시작할_때_기한이_지난_도는_백업을_닫고_남은_partial을_치운_뒤_찍는다(
    seeded_command_environment: str, backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    job_id = _insert_job(
        seeded_command_environment, {"trigger": "now", "stem": NOW.text}, status="running"
    )
    (backup_dir / NOW.partial_name).write_bytes(b"half")

    code, out, _ = _run(capfd, "list")

    assert code == 0
    assert _job_state(seeded_command_environment, job_id) == ("failed", "interrupted")
    assert _names(backup_dir) == [NOW.failure_name]
    assert out.splitlines()[0].startswith(f"{NOW.backup_name}\t")
    assert out.splitlines()[0].endswith("\tfailed")


def test_delete는_다_된_백업을_지우고_다른_백업은_남긴다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x")
    (backup_dir / NOW.backup_name).write_bytes(b"y")

    code, out, err = _run(capfd, "delete", DAILY.backup_name)

    assert (code, out) == (0, "")
    assert DAILY.backup_name in err
    assert _names(backup_dir) == [NOW.backup_name]


def test_delete는_실패_기록을_이름으로_지운다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _failure(backup_dir, DAILY)

    code, out, _ = _run(capfd, "delete", DAILY.backup_name)

    assert (code, out) == (0, "")
    assert _names(backup_dir) == []


def test_delete는_같은_이름의_다_된_백업과_실패_기록을_함께_지운다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x")
    _failure(backup_dir, DAILY)

    code, _, _ = _run(capfd, "delete", DAILY.backup_name)

    assert code == 0
    assert _names(backup_dir) == []


def test_delete는_만드는_중인_백업을_거절하고_아무것도_지우지_않는다(
    seeded_command_environment: str, backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _insert_job(
        seeded_command_environment,
        {"trigger": "now", "stem": DAILY.text},
        status="running",
        lease_seconds=3600,
    )
    (backup_dir / DAILY.partial_name).write_bytes(b"half")
    (backup_dir / DAILY.backup_name).write_bytes(b"x")

    code, out, err = _run(capfd, "delete", DAILY.backup_name)

    assert (code, out) == (1, "")
    assert "지금 만들고 있는 백업은 지울 수 없습니다" in err
    assert _names(backup_dir) == [DAILY.backup_name, DAILY.partial_name]


def test_delete는_없는_이름이면_1로_끝나고_다른_파일을_건드리지_않는다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (backup_dir / NOW.backup_name).write_bytes(b"y")

    code, out, err = _run(capfd, "delete", DAILY.backup_name)

    assert (code, out) == (1, "")
    assert "그 이름의 백업이 없습니다" in err
    assert _names(backup_dir) == [NOW.backup_name]


@pytest.mark.parametrize(
    "name",
    [
        "x.backup",
        "../rag-engine-20261206T170000Z-daily.backup",
        "sub/rag-engine-20261206T170000Z-daily.backup",
        "rag-engine-20261206T170000Z-daily.backup.partial",
        "rag-engine-20261206T170000Z-daily.failed.json",
        "rag-engine-20261340T250000Z-daily.backup",
        "",
    ],
)
def test_delete는_꼴이_틀린_이름을_1로_거절하고_폴더를_건드리지_않는다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str], name: str
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x")
    outside = backup_dir.parent / DAILY.backup_name
    outside.write_bytes(b"s")

    code, out, err = _run(capfd, "delete", name)

    assert (code, out) == (1, "")
    assert "백업 이름의 꼴이 아닙니다" in err
    assert _names(backup_dir) == [DAILY.backup_name]
    assert outside.read_bytes() == b"s"


@pytest.mark.parametrize(
    "arguments",
    [
        ["delete"],
        ["delete", "a.backup", "b.backup"],
        ["list", "extra"],
        ["list", "--limit", "3"],
        ["delete", "--force", DAILY.backup_name],
    ],
)
def test_인자가_틀리면_종료_코드_2이고_아무것도_지우지_않는다(
    backup_dir: Path, capfd: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x")

    code, out, _ = _run(capfd, *arguments)

    assert (code, out) == (2, "")
    assert _names(backup_dir) == [DAILY.backup_name]


@pytest.mark.parametrize("arguments", [["list"], ["delete", DAILY.backup_name]])
def test_데이터베이스에_닿지_못하면_띄우라는_글을_찍고_1로_끝난다(
    seeded_command_environment: str,
    backup_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    (backup_dir / DAILY.backup_name).write_bytes(b"x")
    monkeypatch.setenv("RAG_DATABASE_URL", "postgresql://nobody:secret@127.0.0.1:1/none")

    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (1, "")
    assert "데이터베이스에 닿지 못했습니다" in err
    assert "docker compose up -d --wait postgres" in err
    assert "secret" not in err
    assert _names(backup_dir) == [DAILY.backup_name]


@pytest.mark.parametrize("arguments", [["list"], ["delete", DAILY.backup_name]])
def test_모양_번호가_다른_데이터베이스에서는_두_번호를_찍고_1로_끝난다(
    command_environment: None, capfd: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    backup_dir = Path(os.environ["RAG_BACKUP_DIR"])
    (backup_dir / DAILY.backup_name).write_bytes(b"x")

    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (1, "")
    assert head_revision() in err
    assert "없음" in err
    assert "`rag-engine migrate`를 먼저 돌리세요" in err
    assert _names(backup_dir) == [DAILY.backup_name]


@pytest.mark.parametrize("arguments", [["list"], ["delete", DAILY.backup_name]])
def test_백업_폴더가_없으면_까닭을_찍고_1로_끝난다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    monkeypatch.setenv("RAG_BACKUP_DIR", str(tmp_path / "nothing-here"))

    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (1, "")
    assert "RAG_BACKUP_DIR이 가리키는 폴더가 없다" in err
    assert "nothing-here" not in err


def test_delete는_폴더가_없어도_꼴이_틀린_이름을_먼저_거절한다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_BACKUP_DIR", str(tmp_path / "nothing-here"))

    code, out, err = _run(capfd, "delete", "x.backup")

    assert (code, out) == (1, "")
    assert "백업 이름의 꼴이 아닙니다" in err
    assert "RAG_BACKUP_DIR" not in err
