"""원천 폴더 점검의 판정과 사실 칸 `sources`의 모양(diag-bundle 티켓 09, 명세 "점검과 결과 코드",
"사실 칸").

입출력이 없는 순수 함수만 본다. 연결 확인을 돌리는 흐름은 `tests/app/test_diag_sources_check.py`가
본다.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from rag_engine.domain.connectors import ConnectionCheckCode
from rag_engine.domain.diag_checks import ResultCode
from rag_engine.domain.diag_sources import (
    SOURCE_CHECK_CONCURRENCY,
    SOURCE_CHECK_LIMIT_SECONDS,
    SYNC_RECORDS_PER_SOURCE,
    SourceSnapshot,
    connection_result_code,
    pull_targets,
    sources_fact,
    sync_failure_code,
    worst_code,
)
from rag_engine.domain.entities import (
    JsonValue,
    Source,
    SourceKind,
    SyncRecord,
    SyncRecordStatus,
    SyncTrigger,
)

NOW = datetime(2026, 12, 16, 5, 0, 0, tzinfo=UTC)
MARKER = "표지-ZXQ-비밀"


def _id(number: int) -> UUID:
    return UUID(int=number)


def _pull(name: str, **changes: object) -> Source:
    source = Source(
        _id(1),
        name,
        SourceKind.PULL,
        NOW,
        connector="server_path",
        config={"folder": MARKER},
        schedule="0 3 * * *",
        next_run_at=NOW + timedelta(hours=1),
        exclude_patterns=(MARKER, "*.tmp"),
    )
    return replace(source, **changes)


def _record(
    number: int,
    status: SyncRecordStatus,
    *,
    failure_code: str | None = None,
) -> SyncRecord:
    return SyncRecord(
        id=_id(number),
        source_id=_id(1),
        job_id=_id(900 + number),
        trigger=SyncTrigger.SCHEDULE,
        options={"reread": MARKER},
        status=status,
        failure_code=failure_code,
        created_at=NOW,
        started_at=NOW + timedelta(seconds=1),
        finished_at=NOW + timedelta(seconds=9),
        listed=7,
        added=2,
        updated=1,
        deleted=0,
        unchanged=4,
        skipped={"encrypted": 1},
        not_accepted={"excluded": 2},
        failed={"parse_failed": 1},
        cancel_requested_at=None,
        processed=7,
    )


def test_원천_한도와_동시_수와_기록의_건수는_명세가_정한_값이다() -> None:
    assert SOURCE_CHECK_LIMIT_SECONDS == 10.0
    assert SOURCE_CHECK_CONCURRENCY == 8
    assert SYNC_RECORDS_PER_SOURCE == 20


@pytest.mark.parametrize(
    ("check", "expected"),
    [
        (None, None),
        (ConnectionCheckCode.SOURCE_UNREADABLE, ResultCode.SOURCE_UNREADABLE),
        (ConnectionCheckCode.SOURCE_PATH_REJECTED, ResultCode.SOURCE_PATH_REJECTED),
        (ConnectionCheckCode.CONNECTOR_UNAVAILABLE, ResultCode.CONNECTOR_UNAVAILABLE),
        (ConnectionCheckCode.CONNECTOR_ERROR, ResultCode.CONNECTOR_ERROR),
    ],
)
def test_연결_확인의_사유_코드_넷은_같은_글자의_결과_코드가_된다(
    check: ConnectionCheckCode | None, expected: ResultCode | None
) -> None:
    assert connection_result_code(check) is expected


def test_가져오는_원천만_이름_차례로_점검_대상이_된다() -> None:
    pushed = SourceSnapshot(Source(_id(2), "api", SourceKind.PUSH, NOW), ())
    b = SourceSnapshot(_pull("b"), ())
    a = SourceSnapshot(_pull("a"), ())

    assert pull_targets([b, pushed, a]) == [a, b]


def test_가져오는_원천이_없으면_점검_대상이_없다() -> None:
    pushed = SourceSnapshot(Source(_id(2), "api", SourceKind.PUSH, NOW), ())

    assert pull_targets([pushed]) == []
    assert pull_targets([]) == []


def test_일시_중지한_원천도_점검_대상이다() -> None:
    paused = SourceSnapshot(_pull("paused", paused=True, next_run_at=None), ())

    assert pull_targets([paused]) == [paused]


def test_가장_최근에_끝난_동기화가_source_unreadable로_실패했으면_동기화_코드가_난다() -> None:
    records = (_record(3, SyncRecordStatus.FAILED, failure_code="source_unreadable"),)

    assert sync_failure_code(records) is ResultCode.SOURCE_SYNC_UNREADABLE


def test_가장_최근에_끝난_동기화가_성공했으면_옛_실패는_보지_않는다() -> None:
    records = (
        _record(3, SyncRecordStatus.SUCCEEDED),
        _record(2, SyncRecordStatus.FAILED, failure_code="source_unreadable"),
    )

    assert sync_failure_code(records) is None


def test_가장_최근에_끝난_동기화가_다른_코드로_실패했으면_동기화_코드가_나지_않는다() -> None:
    records = (_record(3, SyncRecordStatus.FAILED, failure_code="connector_unavailable"),)

    assert sync_failure_code(records) is None


@pytest.mark.parametrize(
    "status",
    [SyncRecordStatus.QUEUED, SyncRecordStatus.RUNNING, SyncRecordStatus.NOT_STARTED],
)
def test_끝나지_않았거나_시작하지_않은_기록은_건너뛰고_끝난_기록을_본다(
    status: SyncRecordStatus,
) -> None:
    records = (
        _record(4, status),
        _record(3, SyncRecordStatus.FAILED, failure_code="source_unreadable"),
    )

    assert sync_failure_code(records) is ResultCode.SOURCE_SYNC_UNREADABLE


def test_동기화_기록이_없으면_동기화_코드가_나지_않는다() -> None:
    assert sync_failure_code(()) is None


def test_점검의_코드는_정해_둔_차례에서_가장_앞의_것을_고른다() -> None:
    order = [
        ResultCode.SOURCE_UNREADABLE,
        ResultCode.SOURCE_PATH_REJECTED,
        ResultCode.CONNECTOR_UNAVAILABLE,
        ResultCode.CONNECTOR_ERROR,
        ResultCode.SOURCE_SYNC_UNREADABLE,
    ]
    for index, expected in enumerate(order):
        assert worst_code(reversed(order[index:])) is expected


def test_문제가_하나도_없으면_점검의_코드가_없다() -> None:
    assert worst_code([]) is None


# ------------------------------------------------ 사실 칸 sources


def test_사실_칸은_원천마다_정해_둔_칸을_이름_차례로_적는다() -> None:
    fact = sources_fact([SourceSnapshot(_pull("b"), ()), SourceSnapshot(_pull("a"), ())])

    assert isinstance(fact, list)
    assert [item["name"] for item in _items(fact)] == ["a", "b"]
    assert list(_items(fact)[0]) == [
        "name",
        "kind",
        "connector",
        "schedule",
        "next_run_at",
        "paused",
        "exclude_pattern_count",
        "sync_records",
    ]


def test_가져오는_원천과_밀어_넣는_원천을_모두_적고_밀어_넣는_원천의_커넥터는_비운다() -> None:
    pushed = Source(_id(2), "api", SourceKind.PUSH, NOW)

    fact = _items(sources_fact([SourceSnapshot(_pull("docs"), ()), SourceSnapshot(pushed, ())]))

    assert fact[0] == {
        "name": "api",
        "kind": "push",
        "connector": None,
        "schedule": None,
        "next_run_at": None,
        "paused": False,
        "exclude_pattern_count": 0,
        "sync_records": [],
    }
    assert fact[1] == {
        "name": "docs",
        "kind": "pull",
        "connector": "server_path",
        "schedule": "0 3 * * *",
        "next_run_at": "2026-12-16T06:00:00Z",
        "paused": False,
        "exclude_pattern_count": 2,
        "sync_records": [],
    }


def test_원천의_설정과_제외_패턴의_글은_싣지_않고_개수만_싣는다() -> None:
    fact = sources_fact([SourceSnapshot(_pull("docs"), ())])

    assert MARKER not in repr(fact)
    assert "*.tmp" not in repr(fact)


def test_동기화_기록은_허용_목록의_칸만_받은_차례대로_적는다() -> None:
    record = _record(3, SyncRecordStatus.FAILED, failure_code="source_unreadable")

    fact = _items(sources_fact([SourceSnapshot(_pull("docs"), (record,))]))

    assert fact[0]["sync_records"] == [
        {
            "trigger": "schedule",
            "status": "failed",
            "failure_code": "source_unreadable",
            "created_at": "2026-12-16T05:00:00Z",
            "started_at": "2026-12-16T05:00:01Z",
            "finished_at": "2026-12-16T05:00:09Z",
            "cancel_requested_at": None,
            "listed": 7,
            "added": 2,
            "updated": 1,
            "deleted": 0,
            "unchanged": 4,
            "skipped": {"encrypted": 1},
            "not_accepted": {"excluded": 2},
            "failed": {"parse_failed": 1},
            "processed": 7,
        }
    ]


def test_동기화_기록의_options와_작업의_ID는_싣지_않는다() -> None:
    record = _record(3, SyncRecordStatus.SUCCEEDED)

    fact = sources_fact([SourceSnapshot(_pull("docs"), (record,))])

    assert MARKER not in repr(fact)
    assert str(record.job_id) not in repr(fact)
    assert str(record.id) not in repr(fact)


def test_취소를_요청한_시각과_아직_세지_않은_칸은_있는_그대로_적는다() -> None:
    record = replace(
        _record(3, SyncRecordStatus.RUNNING),
        cancel_requested_at=NOW + timedelta(seconds=5),
        finished_at=None,
        listed=None,
        processed=None,
    )

    item = _items(sources_fact([SourceSnapshot(_pull("docs"), (record,))]))[0]
    only = _items(item["sync_records"])[0]

    assert only["cancel_requested_at"] == "2026-12-16T05:00:05Z"
    assert only["finished_at"] is None
    assert only["listed"] is None
    assert only["processed"] is None


def test_동기화_기록은_받은_차례_그대로_최근_것부터_적는다() -> None:
    records = tuple(_record(number, SyncRecordStatus.SUCCEEDED) for number in (5, 4, 3))
    records = tuple(replace(r, created_at=NOW - timedelta(hours=i)) for i, r in enumerate(records))

    item = _items(sources_fact([SourceSnapshot(_pull("docs"), records)]))[0]

    assert [r["created_at"] for r in _items(item["sync_records"])] == [
        "2026-12-16T05:00:00Z",
        "2026-12-16T04:00:00Z",
        "2026-12-16T03:00:00Z",
    ]


def _items(value: JsonValue) -> list[dict[str, JsonValue]]:
    assert isinstance(value, list)
    items: list[dict[str, JsonValue]] = []
    for item in value:
        assert isinstance(item, dict)
        items.append(item)
    return items
