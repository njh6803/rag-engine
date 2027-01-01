"""백업의 관리 API(backup-upgrade 티켓 08, 명세 "관리 API", "권한", 스토리 19~23, 36, 37).

실제 uvicorn 서버와 실제 테스트 PostgreSQL, 서버 설정이 가리키는 실제 폴더 위에서 돈다. 로그인한
쿠키 요청만 쓴다(`alice`는 시스템 관리자, `bob`은 관리자). 디스크의 남은 자리는 정한 값을 내는
함수를 끼워 읽는다.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final
from urllib.parse import quote

import httpx
import psycopg
import pytest
from psycopg.types.json import Jsonb
from tests.harness import RunningServer
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.domain.backups import BackupFailureRecord, BackupStem
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorTier

LIST: Final = "/api/v1/admin/backups"
FREE: Final = 4_000_000
# 서버의 시계는 실제 시각이라 도는 작업의 시작과 기한은 한참 지난 때로 놓는다.
STARTED: Final = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
LEASE_ENDS: Final = STARTED + timedelta(minutes=10)
DAILY: Final = BackupStem(STARTED, "daily")
NOW: Final = BackupStem(STARTED + timedelta(hours=1), "now")
COMMAND: Final = BackupStem(STARTED + timedelta(hours=2), "command")


def _free_space(_: Path) -> int:
    return FREE


@pytest.fixture
def world(
    run_server: Callable[..., RunningServer], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> World:
    sources = tmp_path / "sources"
    sources.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(sources))
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, backup_free_space=_free_space)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


@pytest.fixture
def folder(world: World) -> Path:
    path = world.server.settings.backup_dir
    path.mkdir()
    return path


def _get(world: World, query: str = "") -> httpx.Response:
    return httpx.get(world.server.base_url + LIST + query, headers=logged_in_cookie(world, "alice"))


def _delete(world: World, name: str) -> httpx.Response:
    return httpx.delete(
        world.server.base_url + f"{LIST}/{name}", headers=logged_in_cookie(world, "alice")
    )


def _folder_leak(world: World) -> str:
    """응답에 있으면 폴더 경로가 샌 것으로 볼 글. JSON이 Windows 경로의 역슬래시를 두 배로 쓰므로
    전체 경로 대신 시험마다 다른 상위 폴더 이름을 쓴다."""
    return world.server.settings.backup_dir.parent.name


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


def _failure(
    folder: Path,
    stem: BackupStem,
    code: str = "interrupted",
    *,
    required: int | None = None,
    free: int | None = None,
) -> None:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=None,
        code=code,
        required_bytes=required,
        free_bytes=free,
    )
    (folder / stem.failure_name).write_bytes(record.to_json())


def _add_job(
    world: World,
    *,
    stem: BackupStem | None,
    trigger: str = "now",
    status: str = "running",
    schedule_id: str | None = None,
    lease_ends: datetime = LEASE_ENDS,
) -> str:
    options: dict[str, str] = {"trigger": trigger}
    if stem is not None:
        options["stem"] = stem.text
    if schedule_id is not None:
        options["schedule_id"] = schedule_id
    job_id = str(new_id())
    running = status == "running"
    with psycopg.connect(world.server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            (
                b"INSERT INTO jobs (id, kind, options, status, attempts, run_after, leased_until,"
                b" worker_id, request_id, created_at, started_at)"
                b" VALUES (%s, 'backup', %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            ),
            (
                job_id,
                Jsonb(options),
                status,
                1 if running else 0,
                STARTED,
                lease_ends if running else None,
                "만들던-작업자" if running else None,
                str(new_id()),
                STARTED,
                STARTED if running else None,
            ),
        )
    return job_id


def _add_schedule(world: World, name: str) -> str:
    schedule_id = str(new_id())
    with psycopg.connect(world.server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            (
                b"INSERT INTO backup_schedules (id, name, schedule, retention, enabled,"
                b" next_run_at, created_at, updated_at)"
                b" VALUES (%s, %s, '0 2 * * *', 7, true, %s, %s, %s)"
            ),
            (schedule_id, name, STARTED, STARTED, STARTED),
        )
    return schedule_id


def _job_status(world: World, job_id: str) -> tuple[str, str | None]:
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute(
            b"SELECT status, last_error_code FROM jobs WHERE id = %s", (job_id,)
        ).fetchone()
    assert row is not None
    return row[0], row[1]


def test_다_된_백업은_모든_칸이_있는_줄로_낸다(world: World, folder: Path) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x" * 10)
    _add_schedule(world, "daily")

    response = _get(world)

    assert response.status_code == 200
    body = response.json()
    assert body["backups"] == [
        {
            "name": DAILY.backup_name,
            "status": "complete",
            "started_at": "2026-12-06T17:00:00Z",
            "trigger": "schedule",
            "schedule_name": "daily",
            "size_bytes": 10,
            "failure": None,
        }
    ]
    assert (body["total"], body["total_bytes"], body["free_bytes"]) == (1, 10, FREE)
    assert "total_count" not in body
    assert isinstance(body["timezone"], str)
    assert body["timezone"] != ""


def test_백업_폴더를_훑지_못하면_500이고_응답에_폴더_경로가_없다(world: World) -> None:
    response = _get(world)

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert _folder_leak(world) not in response.text


def test_실패한_백업은_코드와_두_수를_낸다(world: World, folder: Path) -> None:
    _failure(folder, DAILY, "no_space", required=2200, free=1100)

    row = _get(world).json()["backups"][0]

    assert row["status"] == "failed"
    assert row["size_bytes"] is None
    assert row["failure"] == {"code": "no_space", "required_bytes": 2200, "free_bytes": 1100}


def test_자리_부족이_아닌_실패는_두_수가_빈_값이다(world: World, folder: Path) -> None:
    _failure(folder, NOW)

    row = _get(world).json()["backups"][0]

    assert row["failure"] == {"code": "interrupted", "required_bytes": None, "free_bytes": None}


def test_만드는_중인_파일은_백업_중으로_낸다(world: World, folder: Path) -> None:
    # 도는 작업이 없는 `.partial`은 목록 요청이 치우므로 기한이 남은 작업이 줄기를 쥐게 한다.
    _add_job(world, stem=NOW, lease_ends=datetime.now(UTC) + timedelta(days=1))
    (folder / NOW.partial_name).write_bytes(b"x" * 7)

    body = _get(world).json()

    assert [(row["name"], row["status"], row["size_bytes"]) for row in body["backups"]] == [
        (NOW.backup_name, "running", 7)
    ]
    assert body["total_bytes"] == 7


def test_최근_것부터_내고_쪽을_나눈다(world: World, folder: Path) -> None:
    for stem in (DAILY, NOW, COMMAND):
        (folder / stem.backup_name).write_bytes(b"x")

    first = _get(world, "?limit=2").json()
    last = _get(world, f"?limit=2&after={first['backups'][-1]['name']}").json()

    assert [row["name"] for row in first["backups"]] == [COMMAND.backup_name, NOW.backup_name]
    assert [row["name"] for row in last["backups"]] == [DAILY.backup_name]
    assert first["total"] == last["total"] == 3


def test_같은_줄기의_다_된_백업과_실패_기록은_한_줄이고_쪽을_넘길_수_있다(
    world: World, folder: Path
) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    _failure(folder, DAILY)
    (folder / NOW.backup_name).write_bytes(b"y")

    first = _get(world, "?limit=1").json()
    last = _get(world, f"?limit=1&after={first['backups'][0]['name']}").json()

    assert [(row["name"], row["status"]) for row in first["backups"]] == [
        (NOW.backup_name, "complete")
    ]
    assert [(row["name"], row["status"]) for row in last["backups"]] == [
        (DAILY.backup_name, "complete")
    ]
    assert first["total"] == 2


def test_파일이_아직_없는_작업의_줄은_첫_쪽_맨_앞에만_두고_limit에_세지_않는다(
    world: World, folder: Path
) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    # 기한이 앞으로 한참 남은 도는 작업이라 목록 요청이 닫지 않는다.
    _add_job(
        world,
        stem=None,
        trigger="command",
        lease_ends=datetime.now(UTC) + timedelta(days=1),
    )

    first = _get(world, "?limit=1").json()
    second = _get(world, f"?limit=1&after={DAILY.backup_name}").json()

    assert [(row["name"], row["status"], row["trigger"]) for row in first["backups"]] == [
        (None, "running", "command"),
        (DAILY.backup_name, "complete", "schedule"),
    ]
    assert first["total"] == 2
    assert second["backups"] == []


@pytest.mark.usefixtures("folder")
def test_예약이_만든_작업의_줄은_예약_이름을_낸다(world: World) -> None:
    schedule_id = _add_schedule(world, "nightly")
    _add_job(
        world,
        stem=None,
        trigger="schedule",
        schedule_id=schedule_id,
        lease_ends=datetime.now(UTC) + timedelta(days=1),
    )

    rows = _get(world).json()["backups"]

    assert [(row["trigger"], row["schedule_name"]) for row in rows] == [("schedule", "nightly")]


@pytest.mark.usefixtures("folder")
def test_지운_예약이_만든_작업의_줄은_예약_이름이_빈_값이다(world: World) -> None:
    _add_job(
        world,
        stem=None,
        trigger="schedule",
        schedule_id=str(new_id()),
        lease_ends=datetime.now(UTC) + timedelta(days=1),
    )

    rows = _get(world).json()["backups"]

    assert [(row["trigger"], row["schedule_name"]) for row in rows] == [("schedule", None)]


def test_기한이_지난_도는_백업_작업은_목록_요청이_닫고_남은_partial을_치운다(
    world: World, folder: Path
) -> None:
    job_id = _add_job(world, stem=NOW)
    (folder / NOW.partial_name).write_bytes(b"half")

    response = _get(world)

    assert response.status_code == 200
    assert _job_status(world, job_id) == ("failed", "interrupted")
    assert _names(folder) == [NOW.failure_name]
    assert [(row["name"], row["status"]) for row in response.json()["backups"]] == [
        (NOW.backup_name, "failed")
    ]


def test_partial을_지우지_못해_닫기가_멈춰도_목록은_200으로_답한다(
    world: World, folder: Path
) -> None:
    job_id = _add_job(world, stem=NOW)
    (folder / NOW.partial_name).mkdir()

    response = _get(world)

    assert response.status_code == 200
    assert _job_status(world, job_id) == ("running", None)


def test_도는_작업이_없이_남은_partial은_목록_요청이_치우고_interrupted_기록으로_바꾼다(
    world: World, folder: Path
) -> None:
    (folder / NOW.partial_name).write_bytes(b"half")

    response = _get(world)

    rows = response.json()["backups"]
    assert response.status_code == 200
    assert _names(folder) == [NOW.failure_name]
    assert [(row["name"], row["status"], row["failure"]["code"]) for row in rows] == [
        (NOW.backup_name, "failed", "interrupted")
    ]


def test_도는_작업의_줄기로_된_다_된_백업은_작업의_줄을_더하지_않고_한_줄이다(
    world: World, folder: Path
) -> None:
    _add_job(world, stem=NOW, lease_ends=datetime.now(UTC) + timedelta(days=1))
    (folder / NOW.backup_name).write_bytes(b"x" * 5)

    body = _get(world).json()

    assert [(row["name"], row["status"], row["size_bytes"]) for row in body["backups"]] == [
        (NOW.backup_name, "complete", 5)
    ]
    assert body["total"] == 1


@pytest.mark.parametrize(
    "query", ["?limit=0", "?limit=abc", "?after=nothing", "?after=../x.backup"]
)
def test_질의가_틀리면_422이다(world: World, query: str) -> None:
    assert _get(world, query).status_code == 422


def test_시각이_없는_날짜의_이름은_after에서_422이다(world: World) -> None:
    name = "rag-engine-20261340T250000Z-now.backup"

    assert _get(world, f"?after={name}").status_code == 422


def test_다_된_백업을_지우면_204이고_그_파일만_없어진다(world: World, folder: Path) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    (folder / NOW.backup_name).write_bytes(b"y")

    response = _delete(world, DAILY.backup_name)

    assert response.status_code == 204
    assert response.content == b""
    assert _names(folder) == [NOW.backup_name]


def test_같은_이름의_다_된_백업과_실패_기록을_함께_지운다(world: World, folder: Path) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    _failure(folder, DAILY)

    assert _delete(world, DAILY.backup_name).status_code == 204

    assert _names(folder) == []


def test_실패_기록만_있어도_이름으로_지운다(world: World, folder: Path) -> None:
    _failure(folder, DAILY)

    assert _delete(world, DAILY.backup_name).status_code == 204

    assert _names(folder) == []


def test_없는_백업을_지우면_404_backup_not_found이다(world: World, folder: Path) -> None:
    (folder / NOW.backup_name).write_bytes(b"y")

    response = _delete(world, DAILY.backup_name)

    assert response.status_code == 404
    assert response.json()["code"] == "backup_not_found"
    assert _names(folder) == [NOW.backup_name]


def test_백업_폴더를_훑지_못하면_지우기도_500이고_응답에_폴더_경로가_없다(world: World) -> None:
    response = _delete(world, DAILY.backup_name)

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert _folder_leak(world) not in response.text


def test_만드는_중인_백업은_409_backup_in_progress이고_아무것도_지우지_않는다(
    world: World, folder: Path
) -> None:
    _add_job(world, stem=DAILY, lease_ends=datetime.now(UTC) + timedelta(days=1))
    (folder / DAILY.partial_name).write_bytes(b"half")
    _failure(folder, DAILY)

    response = _delete(world, DAILY.backup_name)

    assert response.status_code == 409
    assert response.json()["code"] == "backup_in_progress"
    assert _names(folder) == [DAILY.partial_name, DAILY.failure_name]


def test_도는_작업의_줄기로_된_파일은_409이다(world: World, folder: Path) -> None:
    _add_job(world, stem=DAILY, lease_ends=datetime.now(UTC) + timedelta(days=1))
    (folder / DAILY.backup_name).write_bytes(b"x")

    response = _delete(world, DAILY.backup_name)

    assert response.status_code == 409
    assert _names(folder) == [DAILY.backup_name]


@pytest.mark.parametrize(
    "name",
    [
        "x.backup",
        "rag-engine-20261206T170000Z-daily.backup.partial",
        "rag-engine-20261206T170000Z-daily.failed.json",
        "rag-engine-20261206T170000Z-Daily.backup",
        "rag-engine-20261340T250000Z-daily.backup",
    ],
)
def test_이름_꼴이_아니면_파일_시스템에_닿기_전에_422이다(
    world: World, folder: Path, name: str
) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    before = _names(folder)

    response = _delete(world, name)

    assert response.status_code == 422
    assert _names(folder) == before


_SEPARATOR_NAMES: Final = [
    # 구분자(`%2F`)가 든 이름은 라우터가 경로로 풀어 어느 경로에도 맞지 않아 일반 404다.
    ("..%2Fsecret.backup", 404),
    ("%2E%2E%2Frag-engine-20261206T170000Z-daily.backup", 404),
    ("sub%2Frag-engine-20261206T170000Z-daily.backup", 404),
    ("rag-engine-20261206T170000Z-daily.backup%2F", 404),
    # 라우터가 풀지 않는 것은 이름 꼴 검사가 거절한다. 끝의 줄바꿈도 정규식의 `$`에 걸리지 않는다.
    ("..%5Csecret.backup", 422),
    ("rag-engine-20261206T170000Z-daily.backup%0A", 422),
]


@pytest.mark.parametrize(("name", "status"), _SEPARATOR_NAMES)
def test_경로_구분자나_줄바꿈이_든_이름은_폴더_밖의_파일을_지우지_못한다(
    world: World, folder: Path, name: str, status: int, tmp_path: Path
) -> None:
    outside = tmp_path / "secret.backup"
    outside.write_bytes(b"s")
    (folder / DAILY.backup_name).write_bytes(b"x")

    response = _delete(world, name)

    assert response.status_code == status
    if status == 404:
        assert response.text == "Not Found"
    else:
        assert response.json()["code"] == "validation_error"
    assert _names(folder) == [DAILY.backup_name]
    assert outside.read_bytes() == b"s"


@pytest.mark.usefixtures("folder")
def test_이름에_쓸_수_없는_글자가_있으면_422이다(world: World) -> None:
    name = quote("rag-engine-20261206T170000Z-일일.backup")

    assert _delete(world, name).status_code == 422


@pytest.mark.usefixtures("folder")
def test_폴더_밖의_파일은_이름이_맞아도_지우지_않는다(world: World, tmp_path: Path) -> None:
    outside = tmp_path / DAILY.backup_name
    outside.write_bytes(b"s")

    response = _delete(world, DAILY.backup_name)

    assert response.status_code == 404
    assert outside.read_bytes() == b"s"


def _job_rows(world: World) -> list[tuple[str, str, str | None, str | None, object]]:
    """백업 작업 행의 (ID, 상태, 마지막 오류 코드, 담당 작업자, 옵션)을 만든 차례로 낸다."""
    with psycopg.connect(world.server.settings.database_url) as connection:
        rows = connection.execute(
            b"SELECT id::text, status, last_error_code, worker_id, options FROM jobs"
            b" WHERE kind = 'backup' ORDER BY id"
        ).fetchall()
    return [(row[0], row[1], row[2], row[3], row[4]) for row in rows]


def _post(world: World) -> httpx.Response:
    return httpx.post(world.server.base_url + LIST, headers=logged_in_cookie(world, "alice"))


def test_지금_백업은_202와_작업의_ID를_내고_대기_중인_백업_작업_하나를_넣는다(
    world: World, folder: Path
) -> None:
    response = _post(world)

    assert response.status_code == 202
    rows = _job_rows(world)
    assert [(status, code, worker, options) for _, status, code, worker, options in rows] == [
        ("queued", None, None, {"trigger": "now"})
    ]
    assert response.json() == {"job_id": rows[0][0]}
    assert _names(folder) == []


def test_지금_백업이_넣은_작업은_작업_조회_경로에_백업_작업으로_보인다(world: World) -> None:
    job_id = _post(world).json()["job_id"]

    job = httpx.get(
        world.server.base_url + f"/api/v1/admin/jobs/{job_id}",
        headers={"Authorization": f"Bearer {world.server.admin_token}"},
    )

    assert job.status_code == 200
    body = job.json()["job"]
    assert (body["id"], body["kind"], body["status"]) == (job_id, "backup", "queued")


def test_작업이_꺼진_채_넣은_지금_백업은_목록에_이름이_빈_백업_중_줄로_보인다(
    world: World, folder: Path
) -> None:
    _post(world)

    rows = _get(world).json()["backups"]

    assert [(row["name"], row["status"], row["started_at"], row["trigger"]) for row in rows] == [
        (None, "running", None, "now")
    ]
    assert _names(folder) == []


def test_대기_중인_백업_작업이_있으면_409_backup_in_progress이고_새_작업을_넣지_않는다(
    world: World,
) -> None:
    first = _post(world)
    assert first.status_code == 202

    second = _post(world)

    assert second.status_code == 409, f"두 번째 요청의 상태 {second.status_code}"
    assert second.json()["code"] == "backup_in_progress"
    assert [row[0] for row in _job_rows(world)] == [first.json()["job_id"]]


def test_도는_백업_작업이_있으면_409_backup_in_progress이다(world: World, folder: Path) -> None:
    _add_job(world, stem=DAILY, lease_ends=datetime.now(UTC) + timedelta(days=1))

    response = _post(world)

    assert response.status_code == 409
    assert response.json()["code"] == "backup_in_progress"
    assert len(_job_rows(world)) == 1
    assert _names(folder) == []


def test_끝난_백업_작업만_있으면_지금_백업을_넣는다(world: World) -> None:
    _add_job(world, stem=DAILY, status="succeeded")

    response = _post(world)

    assert response.status_code == 202
    assert [status for _, status, *_ in _job_rows(world)] == ["succeeded", "queued"]


def test_기한이_지난_도는_백업_작업은_지금_백업이_먼저_닫고_새_작업을_넣는다(
    world: World, folder: Path
) -> None:
    old = _add_job(world, stem=DAILY)
    (folder / DAILY.partial_name).write_bytes(b"half")

    response = _post(world)

    assert response.status_code == 202
    assert _job_status(world, old) == ("failed", "interrupted")
    assert _names(folder) == [DAILY.failure_name]
    assert [status for _, status, *_ in _job_rows(world)] == ["failed", "queued"]


def test_도는_작업이_없이_남은_partial은_지금_백업이_치운다(world: World, folder: Path) -> None:
    (folder / NOW.partial_name).write_bytes(b"half")

    response = _post(world)

    assert response.status_code == 202
    assert _names(folder) == [NOW.failure_name]


def test_partial을_지우지_못해_닫기가_멈추면_그_작업은_도는_백업으로_쳐_409이고_500이_아니다(
    world: World, folder: Path
) -> None:
    old = _add_job(world, stem=DAILY)
    (folder / DAILY.partial_name).mkdir()

    response = _post(world)

    assert response.status_code == 409
    assert response.json()["code"] == "backup_in_progress"
    assert _job_status(world, old) == ("running", None)
    assert len(_job_rows(world)) == 1


def test_백업_폴더를_훑지_못해도_지금_백업은_작업을_넣는다(world: World) -> None:
    response = _post(world)

    assert response.status_code == 202
    assert [status for _, status, *_ in _job_rows(world)] == ["queued"]


def test_관리자의_쿠키는_세_경로가_403이다(world: World, folder: Path) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    cookie = logged_in_cookie(world, "bob")

    listed = httpx.get(world.server.base_url + LIST, headers=cookie)
    deleted = httpx.delete(world.server.base_url + f"{LIST}/{DAILY.backup_name}", headers=cookie)
    created = httpx.post(world.server.base_url + LIST, headers=cookie)

    assert (listed.status_code, deleted.status_code, created.status_code) == (403, 403, 403)
    assert _names(folder) == [DAILY.backup_name]
    assert _job_rows(world) == []


def test_토큰_요청은_시스템_관리자_역할이_아니어도_세_경로가_403이다(
    world: World, folder: Path
) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    headers = {"Authorization": f"Bearer {world.server.admin_token}"}

    listed = httpx.get(world.server.base_url + LIST, headers=headers)
    deleted = httpx.delete(world.server.base_url + f"{LIST}/{DAILY.backup_name}", headers=headers)
    created = httpx.post(world.server.base_url + LIST, headers=headers)

    assert (listed.status_code, deleted.status_code, created.status_code) == (403, 403, 403)
    assert _names(folder) == [DAILY.backup_name]
    assert _job_rows(world) == []


def test_reader_역할의_토큰_요청도_세_경로가_403이다(world: World, folder: Path) -> None:
    (folder / DAILY.backup_name).write_bytes(b"x")
    admin = {"Authorization": f"Bearer {world.server.admin_token}"}
    created = httpx.post(
        world.server.base_url + "/api/v1/admin/tokens",
        headers=admin,
        json={"name": "읽기", "role": "reader", "knowledge_bases": []},
    )
    assert created.status_code == 201
    headers = {"Authorization": f"Bearer {created.json()['token']}"}

    listed = httpx.get(world.server.base_url + LIST, headers=headers)
    deleted = httpx.delete(world.server.base_url + f"{LIST}/{DAILY.backup_name}", headers=headers)
    started = httpx.post(world.server.base_url + LIST, headers=headers)

    assert (listed.status_code, deleted.status_code, started.status_code) == (403, 403, 403)
    assert _names(folder) == [DAILY.backup_name]
    assert _job_rows(world) == []


def test_로그인하지_않으면_세_경로가_401이다(world: World) -> None:
    listed = httpx.get(world.server.base_url + LIST)
    deleted = httpx.delete(world.server.base_url + f"{LIST}/{DAILY.backup_name}")
    created = httpx.post(world.server.base_url + LIST)

    assert (listed.status_code, deleted.status_code, created.status_code) == (401, 401, 401)
    assert _job_rows(world) == []
