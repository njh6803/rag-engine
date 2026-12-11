"""백업 경고(backup-upgrade 티켓 12, 명세 "백업 경고", "관리 API", "권한").

실제 uvicorn 서버와 실제 테스트 PostgreSQL, 서버 설정이 가리키는 실제 폴더 위에서 돈다. 서버의
시계는 시험이 돌리는 가짜 시계이고, 밀린 예약은 예약 행의 다음 실행 시각을 시계 기준으로 직접 놓아
만든다. `alice`는 시스템 관리자(백업 상태 경로를 읽는다), `bob`은 관리자(대시보드만 읽는다)다.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final
from uuid import UUID

import httpx
import psycopg
import pytest
from psycopg.types.json import Jsonb
from tests.harness import RunningServer
from tests.support.backup_world import write_backup
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.domain.backups import (
    BackupFailureRecord,
    BackupHeader,
    BackupStem,
    BackupTrigger,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import OperatorTier

SCHEDULES: Final = "/api/v1/admin/backup-schedules"
STATUS: Final = "/api/v1/admin/backup-status"
DASHBOARD: Final = "/api/v1/admin/dashboard"
TOKENS: Final = "/api/v1/admin/tokens"
HOUR: Final = timedelta(hours=1)
# 서버 시계가 이 시각이다. 실패한 백업과 밀린 예약은 이 시각 앞에 놓는다.
NOW: Final = datetime(2026, 12, 9, 12, 0, 0, tzinfo=UTC)


@pytest.fixture
def world(
    run_server: Callable[..., RunningServer], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> World:
    sources = tmp_path / "sources"
    sources.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(sources))
    clock = FakeClock(NOW)
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    seed_account(server.settings, "bob", STRONG_PASSWORD, tier=OperatorTier.ADMIN)
    return World(server, clock, hasher)


@pytest.fixture
def folder(world: World) -> Path:
    path = world.server.settings.backup_dir
    path.mkdir()
    return path


def _get(world: World, path: str, user: str = "alice") -> httpx.Response:
    return httpx.get(world.server.base_url + path, headers=logged_in_cookie(world, user))


def _status(world: World) -> list[dict[str, object]]:
    response = _get(world, STATUS)
    assert response.status_code == 200, response.text
    warnings: list[dict[str, object]] = response.json()["warnings"]
    return warnings


def _dashboard_backup(world: World, user: str = "bob") -> dict[str, object]:
    response = _get(world, DASHBOARD, user)
    assert response.status_code == 200, response.text
    backup: dict[str, object] = response.json()["backup"]
    return backup


def _dashboard(world: World, user: str = "bob") -> list[dict[str, object]]:
    response = _get(world, DASHBOARD, user)
    assert response.status_code == 200, response.text
    warnings: list[dict[str, object]] = response.json()["backup"]["warnings"]
    return warnings


def _create(world: World, name: str, **fields: object) -> str:
    """예약을 만들고 ID를 낸다. 다음 실행 시각은 시계보다 뒤이므로 밀리지 않은 예약이다."""
    response = httpx.post(
        world.server.base_url + SCHEDULES,
        headers=logged_in_cookie(world, "alice"),
        json={"name": name, "schedule": "0 2 * * *", **fields},
    )
    assert response.status_code == 201, response.text
    return _schedule_id(world, name)


def _schedule_id(world: World, name: str) -> str:
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute(
            b"SELECT id FROM backup_schedules WHERE name = %s", (name,)
        ).fetchone()
    assert row is not None
    return str(row[0])


def _sql(world: World, statement: str, *params: object) -> None:
    with psycopg.connect(world.server.settings.database_url, autocommit=True) as connection:
        connection.execute(statement.encode(), params)


def _due_at(world: World, name: str, due: datetime) -> None:
    """그 예약의 다음 실행 시각을 `due`로 놓는다."""
    _sql(world, "UPDATE backup_schedules SET next_run_at = %s WHERE name = %s", due, name)


def _stem(tail: str, minutes_ago: int) -> BackupStem:
    return BackupStem.at(NOW - timedelta(minutes=minutes_ago), tail)


def _complete(folder: Path, stem: BackupStem) -> None:
    """다 된 백업을 둔다. 경고는 머리 정보를 읽지 않으므로 예약의 ID를 적지 않는다."""
    header = BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None,
        schedule_name=stem.schedule_name,
        job_id=new_id(),
    )
    write_backup(folder / stem.backup_name, header.to_json())


def _failed(
    folder: Path,
    stem: BackupStem,
    schedule_id: str | None,
    *,
    code: str = "dump_failed",
    required: int | None = None,
    free: int | None = None,
) -> None:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None if schedule_id is None else UUID(schedule_id),
        schedule_name=stem.schedule_name,
        job_id=None,
        code=code,
        required_bytes=required,
        free_bytes=free,
    )
    (folder / stem.failure_name).write_bytes(record.to_json())


def _unrecorded_job(world: World, stem: BackupStem, schedule_id: str, *, marked: bool) -> None:
    """실패로 닫힌 그 예약의 작업 행. `marked`가 참이면 기록을 쓰지 못했다는 표시가 있다."""
    options: dict[str, object] = {
        "trigger": BackupTrigger.SCHEDULE.value,
        "schedule_id": schedule_id,
        "stem": stem.text,
    }
    if marked:
        options["record_unwritten"] = True
    _sql(
        world,
        "INSERT INTO jobs (id, kind, options, status, attempts, run_after, last_error_code,"
        " request_id, created_at, started_at, finished_at)"
        " VALUES (%s, 'backup', %s, 'failed', 1, %s, 'write_failed', %s, %s, %s, %s)",
        str(new_id()),
        Jsonb(options),
        stem.started_at,
        str(new_id()),
        stem.started_at,
        stem.started_at,
        stem.started_at,
    )


def _active_job(world: World, status: str, schedule_id: str | None, created_at: datetime) -> None:
    """대기 중이거나 도는 백업 작업 하나. 예약이 넣은 것이면 그 예약의 ID를 옵션 칸에 적는다."""
    options: dict[str, object] = {"trigger": "schedule" if schedule_id else "now"}
    if schedule_id is not None:
        options["schedule_id"] = schedule_id
    running = status == "running"
    _sql(
        world,
        "INSERT INTO jobs (id, kind, options, status, attempts, run_after, leased_until,"
        " worker_id, request_id, created_at, started_at)"
        " VALUES (%s, 'backup', %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        str(new_id()),
        Jsonb(options),
        status,
        1 if running else 0,
        created_at,
        NOW + HOUR if running else None,
        "작업자" if running else None,
        str(new_id()),
        created_at,
        created_at if running else None,
    )


def _failed_line(name: str, at: datetime, code: str = "dump_failed") -> dict[str, object]:
    return {
        "kind": "latest_failed",
        "schedule_name": name,
        "at": at.isoformat().replace("+00:00", "Z"),
        "code": code,
        "required_bytes": None,
        "free_bytes": None,
        "more": None,
    }


def _missed_line(name: str, at: datetime, more: int = 0) -> dict[str, object]:
    return {
        "kind": "missed",
        "schedule_name": name,
        "at": at.isoformat().replace("+00:00", "Z"),
        "code": None,
        "required_bytes": None,
        "free_bytes": None,
        "more": more,
    }


NONE_ENABLED: Final[dict[str, object]] = {
    "kind": "none_enabled",
    "schedule_name": None,
    "at": None,
    "code": None,
    "required_bytes": None,
    "free_bytes": None,
    "more": None,
}


# ---------- none_enabled ----------


def test_예약이_하나도_없으면_켜진_예약_없음_경고만_뜬다(world: World, folder: Path) -> None:
    assert _status(world) == [NONE_ENABLED]
    assert _dashboard(world) == [NONE_ENABLED]


def test_예약이_모두_꺼져_있어도_켜진_예약_없음_경고가_뜨고_예약을_켜면_사라진다(
    world: World, folder: Path
) -> None:
    _create(world, "daily", enabled=False)

    assert _status(world) == [NONE_ENABLED]

    _sql(world, "UPDATE backup_schedules SET enabled = true WHERE name = 'daily'")

    assert _status(world) == []
    assert _dashboard(world) == []


def test_경고가_없으면_두_경로의_목록이_비어_있고_시간대_이름이_같다(
    world: World, folder: Path
) -> None:
    _create(world, "daily")

    status = _get(world, STATUS).json()
    dashboard = _dashboard_backup(world)

    assert status == {"warnings": [], "timezone": "Asia/Seoul"}
    assert dashboard == status


# ---------- latest_failed ----------


def test_가장_최근_기록이_그_예약의_실패_기록이면_예약마다_한_줄이_뜬다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    weekly = _create(world, "weekly")
    _failed(folder, _stem("daily", 60), daily, code="dump_failed")
    _failed(folder, _stem("weekly", 30), weekly, code="write_failed")

    expected = [
        _failed_line("daily", NOW - timedelta(minutes=60), "dump_failed"),
        _failed_line("weekly", NOW - timedelta(minutes=30), "write_failed"),
    ]
    assert _status(world) == expected
    assert _dashboard(world) == expected


def test_실패_기록_뒤에_다_된_백업이_오면_줄이_사라진다(world: World, folder: Path) -> None:
    daily = _create(world, "daily")
    _failed(folder, _stem("daily", 60), daily)
    assert len(_status(world)) == 1

    _complete(folder, _stem("daily", 30))

    assert _status(world) == []


def test_같은_줄기의_다_된_백업과_실패_기록은_다_된_백업을_더_최근으로_본다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    stem = _stem("daily", 30)
    _failed(folder, stem, daily)
    _complete(folder, stem)

    assert _status(world) == []


def test_다른_예약의_다_된_백업은_이_예약의_실패_줄을_가리지_않는다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _create(world, "weekly")
    _failed(folder, _stem("daily", 60), daily)
    _complete(folder, _stem("weekly", 30))

    assert _status(world) == [_failed_line("daily", NOW - timedelta(minutes=60))]


def test_다른_예약의_기록을_쓰지_못한_작업은_이_예약의_줄을_띄우지_않는다(
    world: World, folder: Path
) -> None:
    _create(world, "daily")
    weekly = _create(world, "weekly")
    _complete(folder, _stem("daily", 90))
    _unrecorded_job(world, _stem("weekly", 30), weekly, marked=True)

    assert _status(world) == [_failed_line("weekly", NOW - timedelta(minutes=30), "write_failed")]


def test_다_된_백업_뒤에_실패하면_줄이_뜨고_실패한_예약을_끄거나_지우면_사라진다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _complete(folder, _stem("daily", 90))
    _failed(folder, _stem("daily", 30), daily)
    assert len(_status(world)) == 1

    _sql(world, "UPDATE backup_schedules SET enabled = false WHERE name = 'daily'")
    assert _status(world) == [NONE_ENABLED]

    _sql(world, "UPDATE backup_schedules SET enabled = true WHERE name = 'daily'")
    assert len(_status(world)) == 1
    _sql(world, "DELETE FROM backup_schedules WHERE name = 'daily'")

    assert _status(world) == [NONE_ENABLED]
    # 실패 기록은 폴더에 그대로 남는다.
    assert [path.name for path in folder.glob("*.failed.json")] == [_stem("daily", 30).failure_name]


def test_가장_최근_실패_기록_파일을_지우면_남은_파일로_다시_견준다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _complete(folder, _stem("daily", 120))
    _failed(folder, _stem("daily", 90), daily, code="write_failed")
    _failed(folder, _stem("daily", 30), daily, code="dump_failed")
    assert _status(world) == [_failed_line("daily", NOW - timedelta(minutes=30))]

    # 가장 최근 실패 기록을 지우면 그 예약의 다른 실패 기록이 가장 최근이다.
    (folder / _stem("daily", 30).failure_name).unlink()
    assert _status(world) == [_failed_line("daily", NOW - timedelta(minutes=90), "write_failed")]

    # 그 기록도 지우면 가장 최근 것이 다 된 백업이라 줄이 사라진다.
    (folder / _stem("daily", 90).failure_name).unlink()
    assert _status(world) == []


def test_같은_이름으로_다시_만든_예약에는_옛_예약의_실패_기록이_세지_않는다(
    world: World, folder: Path
) -> None:
    old = _create(world, "daily")
    _failed(folder, _stem("daily", 60), old)
    assert len(_status(world)) == 1
    _sql(world, "DELETE FROM backup_schedules WHERE name = 'daily'")

    _create(world, "daily")

    assert _status(world) == []


def test_예약의_ID가_빈_실패_기록은_가장_최근이어도_견줌에_들지_않는다(
    world: World, folder: Path
) -> None:
    _create(world, "daily")
    _complete(folder, _stem("daily", 90))
    _failed(folder, _stem("daily", 30), None)

    assert _status(world) == []


def test_실패_기록의_자리_두_칸은_백업_상태_경로에서만_차고_대시보드에서는_빈_값이다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _failed(
        folder,
        _stem("daily", 60),
        daily,
        code="no_space",
        required=2_362_232_013,
        free=1_181_116_006,
    )

    [on_status] = _status(world)
    [on_dashboard] = _dashboard(world)

    assert (on_status["code"], on_status["required_bytes"], on_status["free_bytes"]) == (
        "no_space",
        2_362_232_013,
        1_181_116_006,
    )
    assert (on_dashboard["code"], on_dashboard["required_bytes"], on_dashboard["free_bytes"]) == (
        "no_space",
        None,
        None,
    )


def test_대시보드_응답에_백업_파일의_이름이_없다(world: World, folder: Path) -> None:
    daily = _create(world, "daily")
    stem = _stem("daily", 60)
    _failed(folder, stem, daily)

    body = _get(world, DASHBOARD, "bob").text

    assert "rag-engine-" not in body
    assert ".failed.json" not in body


def test_실패_기록을_쓰지_못했다는_표시가_있는_실패한_작업이_가장_최근이면_줄이_뜬다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _complete(folder, _stem("daily", 90))
    _unrecorded_job(world, _stem("daily", 30), daily, marked=True)

    [line] = _status(world)

    assert line == _failed_line("daily", NOW - timedelta(minutes=30), "write_failed")
    assert _dashboard(world) == [line]


def test_표시가_있는_실패한_작업_뒤에_다_된_백업이_오면_줄이_사라진다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _unrecorded_job(world, _stem("daily", 60), daily, marked=True)
    assert len(_status(world)) == 1

    _complete(folder, _stem("daily", 30))

    assert _status(world) == []


def test_표시가_없는_실패한_작업은_줄을_띄우지_않는다(world: World, folder: Path) -> None:
    daily = _create(world, "daily")
    _unrecorded_job(world, _stem("daily", 30), daily, marked=False)

    assert _status(world) == []


def test_백업_폴더가_없어도_백업_상태와_대시보드는_200으로_답한다(world: World) -> None:
    _create(world, "daily")

    assert _status(world) == []
    assert _dashboard(world) == []


def test_백업_폴더를_훑지_못하면_기록을_쓰지_못한_작업도_줄을_띄우지_않는다(world: World) -> None:
    # 폴더가 없어 다 된 백업과 견줄 수 없다. 견줄 것 없이 실패한 작업이 가장 최근이 되어 거짓 경고가
    # 뜨면 안 된다.
    daily = _create(world, "daily")
    _unrecorded_job(world, _stem("daily", 30), daily, marked=True)

    assert _status(world) == []
    assert _dashboard(world) == []


# ---------- missed ----------


def test_다음_실행_시각이_30분_넘게_지났고_도는_작업이_없으면_밀린_줄이_뜬다(
    world: World, folder: Path
) -> None:
    _create(world, "daily")
    due = NOW - timedelta(minutes=31)
    _due_at(world, "daily", due)

    assert _status(world) == [_missed_line("daily", due)]
    assert _dashboard(world) == [_missed_line("daily", due)]


def test_다음_실행_시각이_30분_이내로_지났으면_밀린_줄이_뜨지_않는다(
    world: World, folder: Path
) -> None:
    _create(world, "daily")
    _due_at(world, "daily", NOW - timedelta(minutes=30))

    assert _status(world) == []


def test_대기_중인_작업만_있어도_첫째_조건으로_밀린_줄이_뜬다(world: World, folder: Path) -> None:
    _create(world, "daily")
    due = NOW - timedelta(minutes=45)
    _due_at(world, "daily", due)
    # 예약이 아닌 '지금 백업'이 대기 중이다. 작업자가 작업을 꺼내지 않고 있다는 뜻이다.
    _active_job(world, "queued", None, NOW - timedelta(minutes=5))

    assert _status(world) == [_missed_line("daily", due)]


def test_도는_백업_작업이_있으면_첫째_조건으로는_밀린_줄이_뜨지_않는다(
    world: World, folder: Path
) -> None:
    _create(world, "daily")
    _due_at(world, "daily", NOW - timedelta(hours=2))
    _active_job(world, "running", None, NOW - timedelta(hours=1))

    assert _status(world) == []


def test_켜진_예약이_넣은_작업이_30분_넘게_대기_중이면_넣은_때로_밀린_줄이_뜬다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    queued_at = NOW - timedelta(minutes=31)
    _active_job(world, "queued", daily, queued_at)

    assert _status(world) == [_missed_line("daily", queued_at)]


def test_켜진_예약이_넣은_작업이_30분_이내로_대기_중이면_밀린_줄이_뜨지_않는다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _active_job(world, "queued", daily, NOW - timedelta(minutes=29))

    assert _status(world) == []


def test_켜진_예약이_넣은_작업이_정확히_30분_대기_중이면_밀린_줄이_뜨지_않는다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _active_job(world, "queued", daily, NOW - timedelta(minutes=30))

    assert _status(world) == []


def test_한_예약이_두_조건_모두이면_이른_쪽_시각으로_뜬다(world: World, folder: Path) -> None:
    daily = _create(world, "daily")
    due = NOW - timedelta(hours=3)
    _due_at(world, "daily", due)
    # 같은 예약이 넣은 작업이 한 시간째 대기 중이다. 넣은 때(1시간 전)보다 다음 실행 시각(3시간
    # 전)이 이르다.
    _active_job(world, "queued", daily, NOW - timedelta(hours=1))

    assert _status(world) == [_missed_line("daily", due)]


def test_꺼진_예약이_넣은_작업이_대기_중이어도_밀린_줄은_뜨지_않는다(
    world: World, folder: Path
) -> None:
    daily = _create(world, "daily")
    _create(world, "other")
    _sql(world, "UPDATE backup_schedules SET enabled = false WHERE name = 'daily'")
    _active_job(world, "queued", daily, NOW - timedelta(hours=2))

    assert _status(world) == []


def test_밀린_예약이_여럿이면_가장_오래_밀린_예약의_이름과_더_밀린_예약의_수를_한_줄로_싣는다(
    world: World, folder: Path
) -> None:
    for name in ("alpha", "beta", "gamma"):
        _create(world, name)
    _due_at(world, "alpha", NOW - timedelta(hours=2))
    _due_at(world, "beta", NOW - timedelta(hours=5))
    _due_at(world, "gamma", NOW - timedelta(hours=3))

    assert _status(world) == [_missed_line("beta", NOW - timedelta(hours=5), more=2)]


def test_실패_줄과_밀린_줄이_함께_뜨면_실패_줄이_앞이다(world: World, folder: Path) -> None:
    daily = _create(world, "daily")
    _create(world, "weekly")
    _failed(folder, _stem("daily", 600), daily)
    due = NOW - timedelta(hours=2)
    _due_at(world, "weekly", due)

    kinds = [line["kind"] for line in _status(world)]

    assert kinds == ["latest_failed", "missed"]


# ---------- 권한 ----------


def _token(world: World, role: str) -> str:
    response = httpx.post(
        world.server.base_url + TOKENS,
        headers={"Authorization": f"Bearer {world.server.admin_token}"},
        json={"name": f"{role}-토큰", "role": role, "knowledge_bases": []},
    )
    assert response.status_code == 201, response.text
    raw: str = response.json()["token"]
    return raw


def test_백업_상태_경로는_시스템_관리자의_쿠키_요청에만_열린다(world: World, folder: Path) -> None:
    assert _get(world, STATUS, "alice").status_code == 200
    assert _get(world, STATUS, "bob").status_code == 403
    for role in ("admin", "reader"):
        headers = {"Authorization": f"Bearer {_token(world, role)}"}
        response = httpx.get(world.server.base_url + STATUS, headers=headers)
        assert response.status_code == 403, (role, response.status_code)


def test_대시보드는_관리자의_쿠키와_admin_토큰에_그대로_열려_있다(
    world: World, folder: Path
) -> None:
    assert _get(world, DASHBOARD, "bob").status_code == 200
    headers = {"Authorization": f"Bearer {_token(world, 'admin')}"}
    assert httpx.get(world.server.base_url + DASHBOARD, headers=headers).status_code == 200
