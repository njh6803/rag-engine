"""백업 예약의 관리 API(backup-upgrade 티켓 10, 명세 "백업 예약", "관리 API", "권한").

실제 uvicorn 서버와 실제 테스트 PostgreSQL, 서버 설정이 가리키는 실제 폴더 위에서 돈다. 로그인한
쿠키 요청만 쓰고(`alice`는 시스템 관리자, `bob`은 관리자) 서버의 시계는 시험이 앞으로 돌린다. 일정의
시간대는 설정의 기본인 `Asia/Seoul`이다.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final
from uuid import UUID
from zoneinfo import ZoneInfo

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
PREVIEWS: Final = "/api/v1/admin/backup-schedule-previews"
AT_TWO: Final = "0 2 * * *"
AT_THREE: Final = "0 3 * * *"
SEOUL: Final = ZoneInfo("Asia/Seoul")
STARTED: Final = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
LATER: Final = STARTED + timedelta(hours=5)


@pytest.fixture
def world(
    run_server: Callable[..., RunningServer], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> World:
    sources = tmp_path / "sources"
    sources.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(sources))
    clock = FakeClock()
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


def _call(
    world: World, method: str, path: str, body: dict[str, object] | None = None
) -> httpx.Response:
    return httpx.request(
        method,
        world.server.base_url + path,
        headers=logged_in_cookie(world, "alice"),
        json=body,
    )


def _create(world: World, name: str = "daily", **fields: object) -> httpx.Response:
    return _call(world, "POST", SCHEDULES, {"name": name, "schedule": AT_TWO, **fields})


def _listed(world: World) -> list[dict[str, object]]:
    response = _call(world, "GET", SCHEDULES)
    assert response.status_code == 200
    rows: list[dict[str, object]] = response.json()["backup_schedules"]
    return rows


def _next_at(after: datetime, *, hour: int = 2) -> datetime:
    """`after`보다 뒤인 첫 서울의 `hour`시 정각을 UTC로 낸다(서울에는 서머타임이 없다)."""
    local = after.astimezone(SEOUL)
    candidate = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate <= local:
        candidate += timedelta(days=1)
    return candidate.astimezone(UTC)


def _time(value: object) -> datetime:
    assert isinstance(value, str), f"다음 실행 시각이 문자열이 아니다: {value!r}"
    assert value.endswith("Z")
    return datetime.fromisoformat(value)


def _errors(response: httpx.Response) -> list[tuple[object, object]]:
    return [(issue["loc"][-1], issue["type"]) for issue in response.json()["errors"]]


def _schedule_id(world: World, name: str) -> str:
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute(
            b"SELECT id FROM backup_schedules WHERE name = %s", (name,)
        ).fetchone()
    assert row is not None
    return str(row[0])


def _row_count(world: World) -> int:
    with psycopg.connect(world.server.settings.database_url) as connection:
        row = connection.execute(b"SELECT count(*) FROM backup_schedules").fetchone()
    assert row is not None
    count: int = row[0]
    return count


def _backup(folder: Path, stem: BackupStem, schedule_id: str | None) -> None:
    """머리 정보가 그 예약의 ID를 적은 다 된 백업을 둔다."""
    header = BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None if schedule_id is None else UUID(schedule_id),
        schedule_name=stem.schedule_name,
        job_id=new_id(),
    )
    write_backup(folder / stem.backup_name, header.to_json())


def _failure_record(folder: Path, stem: BackupStem, schedule_id: str | None) -> None:
    record = BackupFailureRecord(
        name=stem.backup_name,
        started_at=stem.started_at,
        finished_at=stem.started_at,
        trigger=stem.trigger,
        schedule_id=None if schedule_id is None else UUID(schedule_id),
        schedule_name=stem.schedule_name,
        job_id=None,
        code="dump_failed",
    )
    (folder / stem.failure_name).write_bytes(record.to_json())


def _unrecorded_failure(world: World, stem: BackupStem, schedule_id: str) -> None:
    """실패 기록을 쓰지 못해 옵션 칸에 표시를 적고 실패로 닫힌 그 예약의 작업 행을 둔다."""
    options = {
        "trigger": BackupTrigger.SCHEDULE.value,
        "schedule_id": schedule_id,
        "stem": stem.text,
        "record_unwritten": True,
    }
    with psycopg.connect(world.server.settings.database_url, autocommit=True) as connection:
        connection.execute(
            (
                b"INSERT INTO jobs (id, kind, options, status, attempts, run_after,"
                b" last_error_code, request_id, created_at, started_at, finished_at)"
                b" VALUES (%s, 'backup', %s, 'failed', 1, %s, 'write_failed', %s, %s, %s, %s)"
            ),
            (
                str(new_id()),
                Jsonb(options),
                stem.started_at,
                str(new_id()),
                stem.started_at,
                stem.started_at,
                stem.started_at,
            ),
        )


# ---------- 만들기 ----------


def test_예약을_만들면_201과_모든_칸이_있는_응답을_낸다(world: World, folder: Path) -> None:
    now = world.clock()

    response = _create(world)

    assert response.status_code == 201
    assert response.json() == {
        "name": "daily",
        "schedule": AT_TWO,
        "retention": 7,
        "enabled": True,
        "next_run_at": _next_at(now).isoformat().replace("+00:00", "Z"),
    }


def test_일정_0_2시로_만든_예약의_다음_실행_시각은_그_시간대의_다음_2시를_UTC로_적은_값이다(
    world: World, folder: Path
) -> None:
    now = world.clock()

    created = _create(world).json()

    moment = _time(created["next_run_at"])
    assert moment == _next_at(now)
    assert moment.astimezone(SEOUL).hour == 2
    assert now < moment <= now + timedelta(days=1)


def test_꺼진_채_만든_예약의_다음_실행_시각은_빈_값이다(world: World, folder: Path) -> None:
    created = _create(world, enabled=False).json()

    assert created["enabled"] is False
    assert created["next_run_at"] is None


def test_보관_개수를_적으면_그_값으로_만든다(world: World, folder: Path) -> None:
    assert _create(world, "one", retention=1).json()["retention"] == 1
    assert _create(world, "hundred", retention=100).json()["retention"] == 100


@pytest.mark.parametrize("retention", [0, 101, -1, "7", 7.5, None])
def test_보관_개수가_1에서_100_사이의_정수가_아니면_422이고_예약을_만들지_않는다(
    world: World, folder: Path, retention: object
) -> None:
    response = _create(world, retention=retention)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert [location for location, _ in _errors(response)] == ["retention"]
    assert _row_count(world) == 0


@pytest.mark.parametrize(
    "name",
    ["", "Daily", "-daily", "daily_1", "a" * 33, "일일", "daily name", "daily\n", "../x"],
)
def test_이름의_꼴이_틀리면_422이고_예약을_만들지_않는다(
    world: World, folder: Path, name: str
) -> None:
    response = _create(world, name)

    assert response.status_code == 422, (
        f"꼴이 틀린 이름 {name!r}을 받았다(상태 {response.status_code})"
    )
    assert response.json()["code"] == "validation_error"
    assert [location for location, _ in _errors(response)] == ["name"]
    assert _row_count(world) == 0


def test_이름이_1자나_32자이거나_숫자로_시작해도_꼴에_맞으면_만든다(
    world: World, folder: Path
) -> None:
    assert _create(world, "a").status_code == 201
    assert _create(world, "9" + "-" * 31).status_code == 201
    assert _create(world, "0" * 32).status_code == 201


@pytest.mark.parametrize("name", ["now", "command"])
def test_now와_command는_꼴에_맞아도_이름으로_쓰지_못한다(
    world: World, folder: Path, name: str
) -> None:
    response = _create(world, name)

    assert response.status_code == 422, (
        f"{name}을 예약의 이름으로 받았다(상태 {response.status_code})"
    )
    assert response.json()["code"] == "validation_error"
    assert [location for location, _ in _errors(response)] == ["name"]
    assert _row_count(world) == 0


def test_now나_command로_시작하거나_끝나는_이름은_쓸_수_있다(world: World, folder: Path) -> None:
    for name in ("now-2", "command-x", "snow", "mycommand"):
        assert _create(world, name).status_code == 201


def test_이름이_겹치면_409_backup_schedule_name_taken이다(world: World, folder: Path) -> None:
    first = _create(world).json()

    response = _create(world, schedule=AT_THREE, retention=3)

    assert response.status_code == 409
    assert response.json()["code"] == "backup_schedule_name_taken"
    assert _listed(world)[0]["schedule"] == first["schedule"]
    assert _row_count(world) == 1


@pytest.mark.parametrize("expression", ["0 0 2 * * *", "61 * * * *", "0 0 31 2 *", "매일", ""])
def test_일정이_틀리면_422_invalid_schedule이고_예약을_만들지_않는다(
    world: World, folder: Path, expression: str
) -> None:
    response = _create(world, schedule=expression)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert _errors(response) == [("schedule", "invalid_schedule")]
    assert "cronsim" not in response.text.lower()
    assert _row_count(world) == 0


def test_일정이_글이_아니면_422다(world: World, folder: Path) -> None:
    response = _create(world, schedule=5)

    assert response.status_code == 422
    assert [location for location, _ in _errors(response)] == ["schedule"]


def test_일정이_없으면_422다(world: World, folder: Path) -> None:
    response = _call(world, "POST", SCHEDULES, {"name": "daily"})

    assert response.status_code == 422
    assert [location for location, _ in _errors(response)] == ["schedule"]


def test_모르는_칸을_보내면_422다(world: World, folder: Path) -> None:
    response = _create(world, surprise=1)

    assert response.status_code == 422
    assert _row_count(world) == 0


def test_예약의_수에는_상한이_없다(world: World, folder: Path) -> None:
    for number in range(12):
        assert _create(world, f"s{number}").status_code == 201

    assert len(_listed(world)) == 12


def test_지운_예약의_이름은_다시_쓸_수_있다(world: World, folder: Path) -> None:
    _create(world)
    assert _call(world, "DELETE", f"{SCHEDULES}/daily").status_code == 204

    assert _create(world).status_code == 201


# ---------- 고치기 ----------


def test_일정과_보관_개수를_고친다(world: World, folder: Path) -> None:
    _create(world)

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {"schedule": AT_THREE, "retention": 30})

    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["schedule"], body["retention"], body["enabled"]) == (
        "daily",
        AT_THREE,
        30,
        True,
    )
    row = _listed(world)[0]
    assert (row["schedule"], row["retention"]) == (AT_THREE, 30)


def test_하나만_보내면_그_칸만_고친다(world: World, folder: Path) -> None:
    created = _create(world, retention=5).json()

    only_retention = _call(world, "PATCH", f"{SCHEDULES}/daily", {"retention": 9}).json()
    only_schedule = _call(world, "PATCH", f"{SCHEDULES}/daily", {"schedule": AT_THREE}).json()

    assert (only_retention["schedule"], only_retention["retention"]) == (AT_TWO, 9)
    assert only_retention["next_run_at"] == created["next_run_at"]
    assert (only_schedule["schedule"], only_schedule["retention"]) == (AT_THREE, 9)


def test_빈_본문은_아무것도_바꾸지_않고_200이다(world: World, folder: Path) -> None:
    created = _create(world).json()

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {})

    assert response.status_code == 200
    assert response.json() == created


def test_켜진_예약의_일정을_고치면_고친_때보다_뒤의_첫_때로_다시_잡는다(
    world: World, folder: Path
) -> None:
    _create(world)
    world.clock.advance(timedelta(hours=3))
    changed_at = world.clock()

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {"schedule": AT_THREE})

    assert _time(response.json()["next_run_at"]) == _next_at(changed_at, hour=3)
    assert _time(_listed(world)[0]["next_run_at"]) == _next_at(changed_at, hour=3)


def test_꺼진_예약의_일정을_고쳐도_다음_실행_시각은_빈_값이다(world: World, folder: Path) -> None:
    _create(world, enabled=False)

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {"schedule": AT_THREE})

    assert response.status_code == 200
    assert response.json()["schedule"] == AT_THREE
    assert response.json()["next_run_at"] is None


def test_이름을_보내면_422이고_아무것도_바뀌지_않는다(world: World, folder: Path) -> None:
    created = _create(world).json()

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {"name": "weekly", "schedule": AT_THREE})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert [location for location, _ in _errors(response)] == ["name"]
    assert _listed(world) == [{**created, "backup_count": 0, "last_backup": None}]


def test_고칠_때_일정이_틀리면_422이고_예약은_그대로다(world: World, folder: Path) -> None:
    created = _create(world).json()

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {"schedule": "61 * * * *"})

    assert response.status_code == 422
    assert _errors(response) == [("schedule", "invalid_schedule")]
    assert _listed(world) == [{**created, "backup_count": 0, "last_backup": None}]


@pytest.mark.parametrize("retention", [0, 101])
def test_고칠_때_보관_개수가_범위_밖이면_422다(world: World, folder: Path, retention: int) -> None:
    _create(world)

    response = _call(world, "PATCH", f"{SCHEDULES}/daily", {"retention": retention})

    assert response.status_code == 422
    assert _listed(world)[0]["retention"] == 7


def test_없는_예약을_고치면_404_backup_schedule_not_found이다(world: World, folder: Path) -> None:
    response = _call(world, "PATCH", f"{SCHEDULES}/ghost", {"retention": 3})

    assert response.status_code == 404
    assert response.json()["code"] == "backup_schedule_not_found"


# ---------- 켜고 끄기 ----------


def test_끄면_다음_실행_시각을_비운다(world: World, folder: Path) -> None:
    _create(world)

    response = _call(world, "POST", f"{SCHEDULES}/daily/disable")

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["next_run_at"] is None
    assert _listed(world)[0]["next_run_at"] is None


def test_다시_켜면_꺼져_있던_동안_지난_때를_건너뛰고_켠_때보다_뒤의_첫_때로_잡는다(
    world: World, folder: Path
) -> None:
    created = _create(world).json()
    _call(world, "POST", f"{SCHEDULES}/daily/disable")
    # 꺼져 있는 동안 원래의 다음 실행 시각이 지나고도 사흘이 더 흐른다.
    world.clock.advance(timedelta(days=3, hours=4))
    enabled_at = world.clock()

    response = _call(world, "POST", f"{SCHEDULES}/daily/enable")

    assert response.status_code == 200
    assert response.json()["enabled"] is True
    moment = _time(response.json()["next_run_at"])
    assert moment > _time(created["next_run_at"])
    assert moment == _next_at(enabled_at)
    assert enabled_at < moment <= enabled_at + timedelta(days=1)


def test_이미_그_상태여도_200이다(world: World, folder: Path) -> None:
    _create(world)
    _call(world, "POST", f"{SCHEDULES}/daily/disable")

    assert _call(world, "POST", f"{SCHEDULES}/daily/disable").status_code == 200
    assert _call(world, "POST", f"{SCHEDULES}/daily/enable").status_code == 200
    assert _call(world, "POST", f"{SCHEDULES}/daily/enable").status_code == 200


def test_켜진_예약을_다시_켜도_다음_실행_시각은_그대로다(world: World, folder: Path) -> None:
    created = _create(world).json()
    # 다음 실행 시각이 지나고도 일정 확인이 아직 돌지 않은 때다. 다시 켜도 그 때를 건너뛰지 않는다.
    world.clock.advance(timedelta(days=2))

    response = _call(world, "POST", f"{SCHEDULES}/daily/enable")

    assert response.json()["next_run_at"] == created["next_run_at"]


def test_없는_예약을_켜거나_끄면_404다(world: World, folder: Path) -> None:
    for action in ("enable", "disable"):
        response = _call(world, "POST", f"{SCHEDULES}/ghost/{action}")

        assert response.status_code == 404
        assert response.json()["code"] == "backup_schedule_not_found"


# ---------- 지우기 ----------


def test_예약을_지우면_204이고_목록에서_사라진다(world: World, folder: Path) -> None:
    _create(world)

    response = _call(world, "DELETE", f"{SCHEDULES}/daily")

    assert response.status_code == 204
    assert response.content == b""
    assert _listed(world) == []


def test_없는_예약을_지우면_404다(world: World, folder: Path) -> None:
    response = _call(world, "DELETE", f"{SCHEDULES}/ghost")

    assert response.status_code == 404
    assert response.json()["code"] == "backup_schedule_not_found"


def test_예약을_지워도_그_예약이_만든_백업과_실패_기록은_폴더에_남는다(
    world: World, folder: Path
) -> None:
    _create(world)
    schedule_id = _schedule_id(world, "daily")
    done = BackupStem(STARTED, "daily")
    failed = BackupStem(STARTED + timedelta(days=1), "daily")
    _backup(folder, done, schedule_id)
    _failure_record(folder, failed, schedule_id)

    assert _call(world, "DELETE", f"{SCHEDULES}/daily").status_code == 204

    assert sorted(path.name for path in folder.iterdir()) == [done.backup_name, failed.failure_name]


@pytest.mark.parametrize(
    "path", [f"{SCHEDULES}/Daily", f"{SCHEDULES}/-x", f"{SCHEDULES}/{'a' * 33}"]
)
def test_경로의_이름_꼴이_틀리면_422다(world: World, folder: Path, path: str) -> None:
    for method in ("DELETE", "PATCH"):
        response = _call(world, method, path, {} if method == "PATCH" else None)

        assert response.status_code == 422, (method, path)
    assert _call(world, "POST", f"{path}/enable").status_code == 422
    assert _call(world, "POST", f"{path}/disable").status_code == 422


# ---------- 목록 ----------


def test_빈_목록은_빈_배열과_시간대_이름을_낸다(world: World, folder: Path) -> None:
    response = _call(world, "GET", SCHEDULES)

    assert response.status_code == 200
    assert response.json() == {"backup_schedules": [], "timezone": "Asia/Seoul"}


def test_목록은_이름_차례이고_쪽을_나누지_않는다(world: World, folder: Path) -> None:
    for name in ("weekly", "daily", "monthly", "a1"):
        _create(world, name)

    names = [row["name"] for row in _listed(world)]

    assert names == ["a1", "daily", "monthly", "weekly"]


def test_목록의_이름_차례는_하이픈을_건너뛰지_않고_글자_코드_순서이다(
    world: World, folder: Path
) -> None:
    for name in ("ab", "a-c", "a-b"):
        _create(world, name)

    names = [row["name"] for row in _listed(world)]

    assert names == ["a-b", "a-c", "ab"]


def test_목록의_줄은_모든_칸이_있고_백업이_없으면_수는_0이고_마지막_백업은_빈_값이다(
    world: World, folder: Path
) -> None:
    created = _create(world, retention=3).json()

    assert _listed(world) == [{**created, "backup_count": 0, "last_backup": None}]


def test_꺼진_예약의_줄은_다음_실행_시각이_빈_값이다(world: World, folder: Path) -> None:
    _create(world, enabled=False)

    assert _listed(world)[0]["next_run_at"] is None
    assert _listed(world)[0]["enabled"] is False


def test_예약이_만든_다_된_백업의_수를_머리_정보의_예약_ID로_센다(
    world: World, folder: Path
) -> None:
    _create(world)
    _create(world, "weekly")
    daily = _schedule_id(world, "daily")
    weekly = _schedule_id(world, "weekly")
    _backup(folder, BackupStem(STARTED, "daily"), daily)
    _backup(folder, BackupStem(STARTED + timedelta(days=1), "daily"), daily)
    _backup(folder, BackupStem(STARTED + timedelta(days=2), "weekly"), weekly)
    _backup(folder, BackupStem(STARTED, "now"), None)
    _backup(folder, BackupStem(STARTED, "command"), None)

    rows = {row["name"]: row for row in _listed(world)}

    assert rows["daily"]["backup_count"] == 2
    assert rows["weekly"]["backup_count"] == 1


def test_마지막_백업은_가장_최근_다_된_백업의_시작_시각과_complete다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    _backup(folder, BackupStem(STARTED, "daily"), daily)
    _backup(folder, BackupStem(STARTED + timedelta(days=1), "daily"), daily)

    row = _listed(world)[0]

    assert row["last_backup"] == {"started_at": "2026-12-07T17:00:00Z", "status": "complete"}


def test_실패_기록이_다_된_백업보다_나중이면_마지막_백업은_failed다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    _backup(folder, BackupStem(STARTED, "daily"), daily)
    _failure_record(folder, BackupStem(STARTED + timedelta(days=1), "daily"), daily)

    row = _listed(world)[0]

    assert row["last_backup"] == {"started_at": "2026-12-07T17:00:00Z", "status": "failed"}
    assert row["backup_count"] == 1


def test_다_된_백업이_실패_기록보다_나중이면_마지막_백업은_complete다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    _failure_record(folder, BackupStem(STARTED, "daily"), daily)
    _backup(folder, BackupStem(STARTED + timedelta(days=1), "daily"), daily)

    assert _listed(world)[0]["last_backup"] == {
        "started_at": "2026-12-07T17:00:00Z",
        "status": "complete",
    }


def test_같은_줄기의_다_된_백업과_실패_기록은_다_된_백업을_더_최근으로_본다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    stem = BackupStem(STARTED, "daily")
    _failure_record(folder, stem, daily)
    _backup(folder, stem, daily)

    assert _listed(world)[0]["last_backup"] == {
        "started_at": "2026-12-06T17:00:00Z",
        "status": "complete",
    }


def test_실패_기록만_있으면_수는_0이고_마지막_백업은_failed다(world: World, folder: Path) -> None:
    _create(world)
    _failure_record(folder, BackupStem(STARTED, "daily"), _schedule_id(world, "daily"))

    row = _listed(world)[0]

    assert row["backup_count"] == 0
    assert row["last_backup"] == {"started_at": "2026-12-06T17:00:00Z", "status": "failed"}


def test_만드는_중인_파일은_세지_않는다(world: World, folder: Path) -> None:
    _create(world)
    stem = BackupStem(STARTED, "daily")
    (folder / stem.partial_name).write_bytes(b"partial")

    row = _listed(world)[0]

    assert row["backup_count"] == 0
    assert row["last_backup"] is None


def test_실패_기록을_쓰지_못했다는_표시가_있는_실패한_작업은_실패_기록처럼_센다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    _backup(folder, BackupStem(STARTED, "daily"), daily)
    _unrecorded_failure(world, BackupStem(STARTED + timedelta(days=1), "daily"), daily)

    row = _listed(world)[0]

    assert row["last_backup"] == {"started_at": "2026-12-07T17:00:00Z", "status": "failed"}
    assert row["backup_count"] == 1


def test_표시가_있는_실패한_작업의_시각이_다_된_백업보다_앞서면_마지막_백업은_complete다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    _unrecorded_failure(world, BackupStem(STARTED, "daily"), daily)
    _backup(folder, BackupStem(STARTED + timedelta(days=1), "daily"), daily)

    assert _listed(world)[0]["last_backup"] == {
        "started_at": "2026-12-07T17:00:00Z",
        "status": "complete",
    }


def test_다른_예약의_표시가_있는_작업은_이_예약의_기록이_아니다(world: World, folder: Path) -> None:
    _create(world)
    _create(world, "weekly")
    _unrecorded_failure(world, BackupStem(STARTED, "weekly"), _schedule_id(world, "weekly"))

    rows = {row["name"]: row for row in _listed(world)}

    assert rows["daily"]["last_backup"] is None
    assert rows["weekly"]["last_backup"] == {
        "started_at": "2026-12-06T17:00:00Z",
        "status": "failed",
    }


def test_옛_예약이_만든_백업은_같은_이름의_새_예약의_것으로_세지_않는다(
    world: World, folder: Path
) -> None:
    _create(world)
    old_id = _schedule_id(world, "daily")
    _backup(folder, BackupStem(STARTED, "daily"), old_id)
    _failure_record(folder, BackupStem(STARTED + timedelta(days=1), "daily"), old_id)
    assert _call(world, "DELETE", f"{SCHEDULES}/daily").status_code == 204

    _create(world)

    row = _listed(world)[0]
    assert _schedule_id(world, "daily") != old_id
    assert row["backup_count"] == 0, (
        f"옛 예약의 백업을 새 예약의 것으로 셌다(수 {row['backup_count']})"
    )
    assert row["last_backup"] is None


def test_표시가_있는_옛_예약의_작업도_같은_이름의_새_예약의_기록이_아니다(
    world: World, folder: Path
) -> None:
    _create(world)
    old_id = _schedule_id(world, "daily")
    _unrecorded_failure(world, BackupStem(STARTED, "daily"), old_id)
    _call(world, "DELETE", f"{SCHEDULES}/daily")

    _create(world)

    assert _listed(world)[0]["last_backup"] is None


def test_백업_파일의_머리_정보를_읽을_수_없어도_목록은_성공하고_그_파일은_세지_않는다(
    world: World, folder: Path
) -> None:
    _create(world)
    daily = _schedule_id(world, "daily")
    _backup(folder, BackupStem(STARTED, "daily"), daily)
    (folder / BackupStem(STARTED + timedelta(days=1), "daily").backup_name).write_bytes(
        "zip 아님".encode()
    )

    row = _listed(world)[0]

    assert row["backup_count"] == 1


def test_백업_폴더가_없어도_예약을_만들고_고치고_지울_수_있다(world: World) -> None:
    assert not world.server.settings.backup_dir.exists()

    assert _create(world).status_code == 201
    assert _call(world, "PATCH", f"{SCHEDULES}/daily", {"retention": 3}).status_code == 200
    assert _call(world, "POST", f"{SCHEDULES}/daily/disable").status_code == 200
    assert _call(world, "POST", f"{SCHEDULES}/daily/enable").status_code == 200
    assert _call(world, "DELETE", f"{SCHEDULES}/daily").status_code == 204


# ---------- 미리 보기 ----------


def test_미리_보기는_지금보다_뒤의_실행_시각_셋과_시간대_이름을_낸다(
    world: World, folder: Path
) -> None:
    now = world.clock()

    response = _call(world, "POST", PREVIEWS, {"schedule": AT_TWO})

    assert response.status_code == 200
    body = response.json()
    assert body["timezone"] == "Asia/Seoul"
    runs = [_time(value) for value in body["next_runs"]]
    first = _next_at(now)
    assert runs == [first, first + timedelta(days=1), first + timedelta(days=2)]


def test_미리_보기는_아무것도_저장하지_않는다(world: World, folder: Path) -> None:
    assert _call(world, "POST", PREVIEWS, {"schedule": AT_TWO}).status_code == 200

    assert _listed(world) == []
    assert _row_count(world) == 0


@pytest.mark.parametrize("expression", ["0 0 2 * * *", "61 * * * *", "0 0 31 2 *", ""])
def test_미리_볼_일정이_틀리면_422_invalid_schedule이다(
    world: World, folder: Path, expression: str
) -> None:
    response = _call(world, "POST", PREVIEWS, {"schedule": expression})

    assert response.status_code == 422
    assert _errors(response) == [("schedule", "invalid_schedule")]


def test_미리_보기는_이름을_받지_않는다(world: World, folder: Path) -> None:
    response = _call(world, "POST", PREVIEWS, {"schedule": AT_TWO, "name": "daily"})

    assert response.status_code == 422


# ---------- 권한 ----------


def _seven_requests() -> list[tuple[str, str, dict[str, object] | None]]:
    return [
        ("GET", SCHEDULES, None),
        ("POST", SCHEDULES, {"name": "daily", "schedule": AT_TWO}),
        ("PATCH", f"{SCHEDULES}/daily", {"retention": 3}),
        ("POST", f"{SCHEDULES}/daily/enable", None),
        ("POST", f"{SCHEDULES}/daily/disable", None),
        ("DELETE", f"{SCHEDULES}/daily", None),
        ("POST", PREVIEWS, {"schedule": AT_TWO}),
    ]


def _send(
    world: World, headers: dict[str, str], request: tuple[str, str, dict[str, object] | None]
) -> int:
    method, path, body = request
    return httpx.request(
        method, world.server.base_url + path, headers=headers, json=body
    ).status_code


def test_일곱_경로는_시스템_관리자의_쿠키_요청에만_열린다(world: World, folder: Path) -> None:
    headers = logged_in_cookie(world, "alice")
    statuses = [_send(world, headers, request) for request in _seven_requests()]

    # 만들기 201, 고치기·켜기·끄기·미리 보기 200, 지우기 204, 목록 200.
    assert statuses == [200, 201, 200, 200, 200, 204, 200]


def test_관리자의_쿠키_요청은_일곱_경로가_모두_403이다(world: World, folder: Path) -> None:
    headers = logged_in_cookie(world, "bob")

    assert [_send(world, headers, request) for request in _seven_requests()] == [403] * 7
    assert _row_count(world) == 0


def test_로그인하지_않은_요청은_일곱_경로가_모두_401이다(world: World, folder: Path) -> None:
    assert [_send(world, {}, request) for request in _seven_requests()] == [401] * 7


def test_admin_역할의_토큰_요청은_일곱_경로가_모두_403이다(world: World, folder: Path) -> None:
    headers = {"Authorization": f"Bearer {world.server.admin_token}"}

    assert [_send(world, headers, request) for request in _seven_requests()] == [403] * 7
    assert _row_count(world) == 0


def test_reader_역할의_토큰_요청도_일곱_경로가_모두_403이다(world: World, folder: Path) -> None:
    admin = {"Authorization": f"Bearer {world.server.admin_token}"}
    created = httpx.post(
        world.server.base_url + "/api/v1/admin/tokens",
        headers=admin,
        json={"name": "읽기", "role": "reader", "knowledge_bases": []},
    )
    assert created.status_code == 201
    headers = {"Authorization": f"Bearer {created.json()['token']}"}

    assert [_send(world, headers, request) for request in _seven_requests()] == [403] * 7
    assert _row_count(world) == 0
