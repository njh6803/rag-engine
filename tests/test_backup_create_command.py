"""`rag-engine backup create`는 서버 기계에서 백업 파일 하나를 만들고 이름 한 줄을 찍는다
(backup-upgrade 명세 "관리 명령", "백업을 만드는 차례", 스토리 22, 39, 41, 44, 45, 46, 70).

관리 명령을 실제로 실행한다(선례 `tests/test_create_system_admin_command.py`). 데이터베이스와 폴더는
진짜이고, 도구는 설정 `RAG_PG_TOOLS_PREFIX`로 끼운다. 진짜 덤프는 테스트 데이터베이스 컨테이너 안의
도구로 뜨고(`pg_container_tools.py`), 실패와 느린 덤프는 가짜 도구가 만든다. 종료 신호는 프로세스를
실제로 띄워 보낸다(플랫폼 갈래이고 skip이 아니다).
"""

import json
import os
import signal
import subprocess
import sys
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import psycopg
import pytest
from tests.support.backup_schedule_world import put_scheduled_backup
from tests.support.database_snapshot import CONTAINER_PREFIX

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.identifiers import new_id
from rag_engine.main import main

FAKE_TOOL = Path(__file__).parent / "support" / "fake_pg_tool.py"
FAKE_PREFIX = json.dumps([sys.executable, str(FAKE_TOOL)])
DOC = "11111111-1111-1111-1111-111111111111"
BLOB = f"blobs/{DOC}/aaaaaaaa-0000-0000-0000-000000000001"
NAME_PATTERN = r"rag-engine-\d{8}T\d{6}Z-command\.backup"
MARKER = "표지-글-도구가-낸-비밀"
WAIT_SECONDS = 90.0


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


def _run(capfd: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """명령을 돌려 종료 코드, 표준 출력, 표준 오류를 낸다. 도구는 진짜 표준 오류(fd 2)에 쓰므로
    `capfd`로 받는다."""
    try:
        main(["backup", "create", *arguments])
        code = 0
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    captured = capfd.readouterr()
    return code, captured.out, captured.err


def _jobs(database_url: str) -> list[tuple[UUID, str, str | None, dict[str, object]]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT id, status, last_error_code, options FROM jobs WHERE kind = 'backup'"
            " ORDER BY id"
        ).fetchall()
    return [(row[0], row[1], row[2], row[3]) for row in rows]


def _insert_job(
    database_url: str,
    options: dict[str, object],
    *,
    status: str,
    leased_seconds_from_now: float | None = None,
) -> UUID:
    job_id = new_id()
    now = datetime.now(UTC)
    running = status == "running"
    lease = now + timedelta(seconds=leased_seconds_from_now or 0) if running else None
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
                lease,
                "다른-작업자" if running else None,
                new_id(),
                now,
                now if running else None,
            ),
        )
    return job_id


def _log_events(err: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for line in err.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def test_성공하면_표준_출력에_이름_한_줄만_찍고_0으로_끝난다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    original = data_dir / BLOB
    original.parent.mkdir(parents=True)
    original.write_bytes(b"uploaded original")

    code, out, err = _run(capfd)

    assert code == 0
    lines = out.splitlines()
    assert len(lines) == 1
    assert lines[0].endswith("-command.backup")
    assert [path.name for path in backup_dir.iterdir()] == [lines[0]]
    assert "백업을 만드는 중" in err
    ((_, status, error_code, _),) = _jobs(seeded_command_environment)
    assert (status, error_code) == ("succeeded", None)


def test_만든_파일은_zip이고_멤버의_차례와_머리_정보와_확인값이_맞다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    real_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    original = data_dir / BLOB
    original.parent.mkdir(parents=True)
    original.write_bytes(b"uploaded original")

    _, out, _ = _run(capfd)

    ((job_id, _, _, _),) = _jobs(seeded_command_environment)
    with zipfile.ZipFile(backup_dir / out.strip()) as archive:
        assert archive.namelist() == ["manifest.json", "database.pgdump", BLOB, "checksums.json"]
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["format"] == 1
        assert manifest["product"] == "rag-engine"
        assert manifest["schema_revision"] == head_revision()
        assert manifest["trigger"] == "command"
        assert manifest["job_id"] == str(job_id)
        assert archive.read("database.pgdump").startswith(b"PGDMP")
        assert archive.read(BLOB) == b"uploaded original"
        checksums = json.loads(archive.read("checksums.json"))
        assert [member["name"] for member in checksums["members"]] == [
            "manifest.json",
            "database.pgdump",
            BLOB,
        ]


def test_백업의_시작과_끝이_이름과_함께_로그에_남는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    _, out, err = _run(capfd)

    names = [str(event["event"]) for event in _log_events(err)]
    assert [name for name in names if name.startswith("backup_")] == [
        "backup_started",
        "backup_finished",
    ]
    started, finished = (
        event for event in _log_events(err) if str(event["event"]).startswith("backup_")
    )
    assert started["backup"] == finished["backup"] == out.strip()
    assert started["job_id"] == finished["job_id"]


def test_파일은_주인만_읽고_쓰는_모드다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    _, out, _ = _run(capfd)

    if os.name != "nt":
        assert (backup_dir / out.strip()).stat().st_mode & 0o777 == 0o600


def test_인자가_틀리면_종료_코드_2다(
    seeded_command_environment: str, capfd: pytest.CaptureFixture[str]
) -> None:
    for arguments in (["backup"], ["backup", "create", "--dir", "/tmp"], ["backup", "크게"]):
        with pytest.raises(SystemExit) as caught:
            main(arguments)
        assert caught.value.code == 2
    assert capfd.readouterr().out == ""


def test_도구가_실패하면_표준_출력이_비고_1이며_실패_기록이_남는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")

    code, out, err = _run(capfd)

    assert (code, out) == (1, "")
    (name,) = [path.name for path in backup_dir.iterdir()]
    assert name.endswith("-command.failed.json")
    record = json.loads((backup_dir / name).read_bytes())
    assert record["code"] == "dump_failed"
    assert "dump_failed" in err or "덤프" in err
    ((_, status, error_code, _),) = _jobs(seeded_command_environment)
    assert (status, error_code) == ("failed", "dump_failed")


def test_도구가_낸_글은_터미널에만_보이고_로그와_실패_기록에는_없다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("FAKE_PG_DUMP_EXIT", "1")
    monkeypatch.setenv("FAKE_PG_STDERR", MARKER)

    _, _, err = _run(capfd)

    assert MARKER in err.splitlines()
    events = _log_events(err)
    assert events
    assert all(MARKER not in json.dumps(event, ensure_ascii=False) for event in events)
    failed = [event for event in events if event["event"] == "backup_failed"]
    assert [(event["error_code"], event["tool"], event["tool_exit_code"]) for event in failed] == [
        ("dump_failed", "pg_dump", 1)
    ]
    (record_file,) = backup_dir.iterdir()
    assert MARKER not in record_file.read_text(encoding="utf-8")


def test_기한이_지나지_않은_도는_백업이_있으면_남은_초를_찍고_1로_끝난다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    _insert_job(
        seeded_command_environment,
        {"trigger": "now"},
        status="running",
        leased_seconds_from_now=300,
    )

    code, out, err = _run(capfd)

    assert (code, out) == (1, "")
    assert "백업이 도는 중입니다" in err
    assert any(f"{seconds}초" in err for seconds in range(290, 301))
    assert list(backup_dir.iterdir()) == []
    assert len(_jobs(seeded_command_environment)) == 1


def test_기한이_지난_도는_백업은_닫고_새로_만든다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    old = _insert_job(
        seeded_command_environment,
        {"trigger": "now"},
        status="running",
        leased_seconds_from_now=-3600,
    )

    code, out, _ = _run(capfd)

    assert code == 0
    jobs = {
        job_id: (status, error_code)
        for job_id, status, error_code, _ in _jobs(seeded_command_environment)
    }
    assert jobs[old] == ("failed", "interrupted")
    assert len(jobs) == 2
    assert (backup_dir / out.strip()).exists()


def test_대기_중인_백업_작업이_있으면_그_작업을_맡아_그_꼬리로_만든다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    queued = _insert_job(seeded_command_environment, {"trigger": "now"}, status="queued")

    code, out, err = _run(capfd)

    assert code == 0
    assert out.strip().endswith("-now.backup")
    assert "대기 중이던 백업을 이 명령이 대신 만듭니다" in err
    ((job_id, status, _, options),) = _jobs(seeded_command_environment)
    assert (job_id, status) == (queued, "succeeded")
    assert options["trigger"] == "now"
    assert options["stem"] == out.strip().removesuffix(".backup")


def test_맡은_작업이_켜진_예약의_것이면_예약의_이름으로_만들고_보관_정리까지_한다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    nightly = BackupSchedule(
        id=new_id(),
        name="nightly",
        schedule="0 2 * * *",
        retention=2,
        enabled=True,
        next_run_at=now + timedelta(days=1),
        created_at=now,
        updated_at=now,
    )
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO backup_schedules (id, name, schedule, retention, enabled, next_run_at,"
            " created_at, updated_at) VALUES (%s, %s, %s, %s, true, %s, %s, %s)",
            (nightly.id, "nightly", nightly.schedule, 2, nightly.next_run_at, now, now),
        )
    folder = LocalBackupFolder(backup_dir)
    old = [
        put_scheduled_backup(folder, backup_dir, nightly, now - timedelta(days=days))
        for days in (1, 2, 3)
    ]
    queued = _insert_job(
        seeded_command_environment,
        {"trigger": "schedule", "schedule_id": str(nightly.id)},
        status="queued",
    )

    code, out, err = _run(capfd)

    assert code == 0
    assert out.strip().endswith("-nightly.backup")
    assert sorted(path.name for path in backup_dir.iterdir()) == sorted(
        [out.strip(), old[0].backup_name]
    )
    deleted = [
        event["backup"]
        for event in _log_events(err)
        if event["event"] == "backup_retention_deleted"
    ]
    assert sorted(str(name) for name in deleted) == sorted(stem.backup_name for stem in old[1:])
    jobs = {job_id: status for job_id, status, _, _ in _jobs(seeded_command_environment)}
    assert jobs[queued] == "succeeded"


def test_맡은_작업이_꺼진_예약의_것이면_백업_없이_닫고_command_꼬리로_만든다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    schedule_id = new_id()
    now = datetime.now(UTC)
    with psycopg.connect(seeded_command_environment, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO backup_schedules (id, name, schedule, retention, enabled, next_run_at,"
            " created_at, updated_at) VALUES (%s, 'nightly', '0 2 * * *', 7, false, %s, %s, %s)",
            (schedule_id, now, now, now),
        )
    skipped = _insert_job(
        seeded_command_environment,
        {"trigger": "schedule", "schedule_id": str(schedule_id)},
        status="queued",
    )

    code, out, err = _run(capfd)

    assert code == 0
    assert out.strip().endswith("-command.backup")
    assert "대기 중이던 예약 백업은 예약이 꺼졌거나 삭제되어 건너뜁니다" in err
    assert "대신 만듭니다" not in err
    jobs = {
        job_id: (status, error_code)
        for job_id, status, error_code, _ in _jobs(seeded_command_environment)
    }
    assert jobs[skipped] == ("succeeded", None)
    assert len(jobs) == 2
    assert [path.name for path in backup_dir.iterdir()] == [out.strip()]


def test_데이터베이스에_닿지_못하면_띄우라는_글을_찍고_1로_끝난다(
    seeded_command_environment: str,
    backup_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_DATABASE_URL", "postgresql://nobody:secret@127.0.0.1:1/none")

    code, out, err = _run(capfd)

    assert (code, out) == (1, "")
    assert "데이터베이스에 닿지 못했습니다" in err
    assert "docker compose up -d --wait postgres" in err
    assert "secret" not in err
    assert list(backup_dir.iterdir()) == []


def test_모양_번호가_다른_데이터베이스에서는_두_번호를_찍고_1로_끝난다(
    command_environment: None,
    fake_tools: None,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # 표가 하나도 없는 빈 데이터베이스도 번호가 다른 것이다.
    code, out, err = _run(capfd)

    assert (code, out) == (1, "")
    assert head_revision() in err
    assert "없음" in err
    # 데이터베이스가 서버보다 새 모양일 때는 migrate가 답이 아니므로 안내가 둘로 갈린다.
    assert "`rag-engine migrate`를 먼저 돌리세요" in err
    assert "더 새 모양이면" in err
    assert list(Path(os.environ["RAG_BACKUP_DIR"]).iterdir()) == []


def test_백업_폴더가_없으면_까닭을_찍고_1로_끝난다(
    seeded_command_environment: str,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_BACKUP_DIR", str(tmp_path / "없는-폴더"))

    code, out, err = _run(capfd)

    assert (code, out) == (1, "")
    assert "RAG_BACKUP_DIR" in err
    assert _jobs(seeded_command_environment) == []


def _spawn(work_dir: Path, stdout: Path, stderr: Path) -> subprocess.Popen[bytes]:
    environment = dict(os.environ)
    environment |= {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    # Windows는 `CTRL_BREAK_EVENT`를 새 프로세스 그룹의 우두머리에게만 보낼 수 있다.
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    code = "import sys; from rag_engine.main import main; main(sys.argv[1:])"
    with stdout.open("wb") as out_file, stderr.open("wb") as err_file:
        return subprocess.Popen(
            [sys.executable, "-c", code, "backup", "create"],
            stdout=out_file,
            stderr=err_file,
            env=environment,
            cwd=work_dir,
            creationflags=creationflags,
        )


def _request_stop(process: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        process.send_signal(signal.CTRL_BREAK_EVENT)
    else:
        process.send_signal(signal.SIGTERM)


def _wait_until(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while not condition():
        assert time.monotonic() < deadline, f"{what}가 {WAIT_SECONDS}초 안에 오지 않았다"
        time.sleep(0.1)


def test_끊으라는_신호를_받으면_interrupted로_닫고_1로_끝나며_다시_쳐도_거절되지_않는다(
    seeded_command_environment: str,
    backup_dir: Path,
    data_dir: Path,
    fake_tools: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    gate = tmp_path / "dump-gate"
    monkeypatch.setenv("FAKE_PG_DUMP_GATE", str(gate))
    stdout, stderr = tmp_path / "child-out.txt", tmp_path / "child-err.txt"
    process = _spawn(tmp_path, stdout, stderr)
    try:
        _wait_until(lambda: any(backup_dir.glob("*.partial")), "만드는 중인 파일")
        _request_stop(process)
        assert process.wait(WAIT_SECONDS) == 1
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()

    assert stdout.read_bytes() == b""
    ((_, status, error_code, _),) = _jobs(seeded_command_environment)
    assert (status, error_code) == ("failed", "interrupted")
    (record_file,) = backup_dir.iterdir()
    assert record_file.name.endswith(".failed.json")
    assert json.loads(record_file.read_bytes())["code"] == "interrupted"

    monkeypatch.delenv("FAKE_PG_DUMP_GATE")
    code, out, _ = _run(capfd)
    assert code == 0
    assert out.strip().endswith("-command.backup")
