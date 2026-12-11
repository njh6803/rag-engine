"""백업의 이름과 줄기, 머리 정보, 실패 기록, 작업 옵션의 꼴(backup-upgrade 티켓 05).

원천은 명세의 "백업 파일", "백업 폴더에 두는 것", "한 번에 하나와 끊긴 백업"이다.
"""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from rag_engine.domain.backups import (
    BackupFailureRecord,
    BackupHeader,
    BackupHeaderError,
    BackupJobOptions,
    BackupShape,
    BackupStem,
    BackupTrigger,
    MemberDigest,
    job_error_code,
    parse_backup_file_name,
    render_checksums,
    required_free_bytes,
)
from rag_engine.domain.errors import BACKUP_FAILURE_CODES, JOB_ERROR_CODES, ErrorCode

STARTED = datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC)
JOB_ID = UUID("01990000-0000-7000-8000-000000000001")
SCHEDULE_ID = UUID("01990000-0000-7000-8000-000000000002")


def test_이름은_시각과_꼬리와_확장자로_이루어진_세_꼴을_알아본다() -> None:
    backup = parse_backup_file_name("rag-engine-20261206T170000Z-daily.backup")
    partial = parse_backup_file_name("rag-engine-20261206T170000Z-daily.backup.partial")
    failed = parse_backup_file_name("rag-engine-20261206T170000Z-daily.failed.json")

    stem = BackupStem(STARTED, "daily")
    assert backup == (stem, BackupShape.BACKUP)
    assert partial == (stem, BackupShape.PARTIAL)
    assert failed == (stem, BackupShape.FAILED)


@pytest.mark.parametrize(
    "name",
    [
        "rag-engine-20261206T170000Z-daily.backup\n",
        "rag-engine-20261206T170000Z-daily.backup.partial\n",
        "rag-engine-20261206T170000Z-daily.failed.json\n",
        "rag-engine-20261206T170000Z-daily.backup.bak",
        "rag-engine-20261206T170000Z-daily.backup.partial.tmp",
        "rag-engine-20261206T170000Z-Daily.backup",
        "rag-engine-20261206T170000Z--daily.backup",
        "rag-engine-20261206T170000Z-.backup",
        "rag-engine-20261206T170000Z-" + "a" * 33 + ".backup",
        "rag-engine-20261206T1700Z-daily.backup",
        "rag-engine-20261306T170000Z-daily.backup",
        "rag-engine-20261206T250000Z-daily.backup",
        "other-20261206T170000Z-daily.backup",
        "../rag-engine-20261206T170000Z-daily.backup",
        "sub/rag-engine-20261206T170000Z-daily.backup",
        "rag-engine-20261206T170000Z-daily.failed.json.tmp",
        "daily.backup",
        "",
    ],
)
def test_꼴에_맞지_않는_이름은_거절한다(name: str) -> None:
    assert parse_backup_file_name(name) is None


def test_꼬리는_서른두_글자까지_받는다() -> None:
    name = "rag-engine-20261206T170000Z-" + "a" * 32 + ".backup"

    assert parse_backup_file_name(name) == (BackupStem(STARTED, "a" * 32), BackupShape.BACKUP)


def test_줄기는_세_꼴의_이름을_짓는다() -> None:
    stem = BackupStem(STARTED, "now")

    assert stem.text == "rag-engine-20261206T170000Z-now"
    assert stem.backup_name == "rag-engine-20261206T170000Z-now.backup"
    assert stem.partial_name == "rag-engine-20261206T170000Z-now.backup.partial"
    assert stem.failure_name == "rag-engine-20261206T170000Z-now.failed.json"


def test_줄기를_늦추면_시각만_일_초_늦어진다() -> None:
    stem = BackupStem(STARTED, "daily")

    later = stem.delayed(2)

    assert later == BackupStem(STARTED + timedelta(seconds=2), "daily")
    assert later.text == "rag-engine-20261206T170002Z-daily"


def test_줄기의_시각은_초_단위의_UTC로_맞춘다() -> None:
    seoul = datetime(2026, 12, 7, 2, 0, 0, 999_999, tzinfo=ZoneInfo("Asia/Seoul"))

    stem = BackupStem.at(seoul, "daily")

    assert stem.started_at == STARTED
    assert stem.text == "rag-engine-20261206T170000Z-daily"


def test_꼬리가_now와_command면_그_방법이고_그_밖이면_예약이다() -> None:
    assert BackupStem(STARTED, "now").trigger is BackupTrigger.NOW
    assert BackupStem(STARTED, "now").schedule_name is None
    assert BackupStem(STARTED, "command").trigger is BackupTrigger.COMMAND
    assert BackupStem(STARTED, "command").schedule_name is None
    assert BackupStem(STARTED, "daily").trigger is BackupTrigger.SCHEDULE
    assert BackupStem(STARTED, "daily").schedule_name == "daily"


def test_줄기는_꼴에_맞지_않는_꼬리를_받지_않는다() -> None:
    with pytest.raises(ValueError, match="꼬리"):
        BackupStem(STARTED, "Bad Tail")


def test_머리_정보는_JSON을_거쳐_같은_값으로_돌아온다() -> None:
    header = BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=STARTED,
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=SCHEDULE_ID,
        schedule_name="daily",
        job_id=JOB_ID,
    )

    assert BackupHeader.parse(header.to_json()) == header


def test_머리_정보의_예약_칸은_예약이_만들지_않았으면_비운다() -> None:
    header = BackupHeader(
        format=1,
        product="rag-engine",
        release="1.2.0",
        schema_revision="0007",
        started_at=STARTED,
        trigger=BackupTrigger.NOW,
        schedule_id=None,
        schedule_name=None,
        job_id=JOB_ID,
    )

    written = json.loads(header.to_json())

    assert "schedule_id" not in written
    assert "schedule_name" not in written
    assert BackupHeader.parse(header.to_json()) == header


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"not json",
        b"[]",
        b'{"format": 1}',
        json.dumps(
            {
                "format": "1",
                "product": "rag-engine",
                "release": "1",
                "schema_revision": "0007",
                "started_at": "2026-12-06T17:00:00Z",
                "trigger": "now",
                "job_id": str(JOB_ID),
            }
        ).encode(),
        json.dumps(
            {
                "format": 1,
                "product": "rag-engine",
                "release": "1",
                "schema_revision": "0007",
                "started_at": "2026-12-06T17:00:00Z",
                "trigger": "weekly",
                "job_id": str(JOB_ID),
            }
        ).encode(),
        json.dumps(
            {
                "format": 1,
                "product": "rag-engine",
                "release": "1",
                "schema_revision": "0007",
                "started_at": "yesterday",
                "trigger": "now",
                "job_id": str(JOB_ID),
            }
        ).encode(),
    ],
)
def test_머리_정보로_읽을_수_없는_글은_머리_정보_오류다(data: bytes) -> None:
    with pytest.raises(BackupHeaderError):
        BackupHeader.parse(data)


def test_실패_기록은_자리가_모자란_수와_예약_칸을_알_때만_적는다() -> None:
    interrupted = BackupFailureRecord(
        name="rag-engine-20261206T170000Z-now.backup",
        started_at=STARTED,
        finished_at=STARTED + timedelta(minutes=10),
        trigger=BackupTrigger.NOW,
        schedule_id=None,
        schedule_name=None,
        job_id=JOB_ID,
        code="interrupted",
    )

    assert json.loads(interrupted.to_json()) == {
        "format": 1,
        "name": "rag-engine-20261206T170000Z-now.backup",
        "started_at": "2026-12-06T17:00:00Z",
        "finished_at": "2026-12-06T17:10:00Z",
        "trigger": "now",
        "job_id": str(JOB_ID),
        "code": "interrupted",
    }


def test_실패_기록은_예약과_자리의_칸이_있으면_함께_적는다() -> None:
    record = BackupFailureRecord(
        name="rag-engine-20261206T170000Z-daily.backup",
        started_at=STARTED,
        finished_at=STARTED,
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=SCHEDULE_ID,
        schedule_name="daily",
        job_id=None,
        code="no_space",
        required_bytes=2_200_000_000,
        free_bytes=1_100_000_000,
    )

    written = json.loads(record.to_json())

    assert written["schedule_id"] == str(SCHEDULE_ID)
    assert written["schedule_name"] == "daily"
    assert written["job_id"] is None
    assert written["required_bytes"] == 2_200_000_000
    assert written["free_bytes"] == 1_100_000_000


def test_작업_옵션은_매핑을_거쳐_같은_값으로_돌아온다() -> None:
    options = BackupJobOptions(
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=SCHEDULE_ID,
        stem="rag-engine-20261206T170000Z-daily",
        close_stopped=True,
        record_unwritten=True,
    )

    assert BackupJobOptions.from_mapping(options.to_mapping()) == options


def test_작업_옵션의_줄기와_표시는_비어_있어도_읽는다() -> None:
    options = BackupJobOptions.from_mapping({"trigger": "now"})

    assert options == BackupJobOptions(trigger=BackupTrigger.NOW)
    assert options.stem is None
    assert not options.close_stopped
    assert not options.record_unwritten


@pytest.mark.parametrize(
    "mapping",
    [{}, {"trigger": "weekly"}, {"trigger": "schedule", "schedule_id": "not-a-uuid"}],
)
def test_작업_옵션으로_읽을_수_없는_값은_값_오류다(mapping: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="옵션"):
        BackupJobOptions.from_mapping(mapping)


def test_확인값_파일은_끝난_때와_멤버마다의_sha256과_바이트_수를_차례대로_적는다() -> None:
    digests = [
        MemberDigest("manifest.json", "a" * 64, 85),
        MemberDigest("database.pgdump", "b" * 64, 3_687_130),
    ]

    written = json.loads(render_checksums(STARTED, digests))

    assert written["finished_at"] == "2026-12-06T17:00:00Z"
    assert written["members"] == [
        {"name": "manifest.json", "sha256": "a" * 64, "bytes": 85},
        {"name": "database.pgdump", "sha256": "b" * 64, "bytes": 3_687_130},
    ]


def test_자리_미리_보기의_필요한_자리는_가장_최근_백업_크기에_십_퍼센트를_더한_값이다() -> None:
    assert required_free_bytes(1_000_000_000) == 1_100_000_000
    # 나누어떨어지지 않으면 올린다. 모자란 쪽으로 틀리지 않게 한다.
    assert required_free_bytes(11) == 13
    assert required_free_bytes(0) == 0


def test_작업의_오류_코드는_기록의_코드_가운데_작업_칸에_들어가는_것만_받는다() -> None:
    assert job_error_code("no_space") is ErrorCode.NO_SPACE
    assert job_error_code("interrupted") is ErrorCode.INTERRUPTED
    # 사람이 둔 기록의 모르는 코드나 작업 칸에 못 들어가는 코드는 내부 오류다.
    assert job_error_code("document_not_found") is ErrorCode.INTERNAL_ERROR
    assert job_error_code("nonsense") is ErrorCode.INTERNAL_ERROR


def test_백업의_실패_코드_여섯은_작업_칸에_들어가는_코드다() -> None:
    assert {code.value for code in BACKUP_FAILURE_CODES} == {
        "database_unreachable",
        "dump_failed",
        "blob_copy_failed",
        "no_space",
        "write_failed",
        "interrupted",
    }
    assert BACKUP_FAILURE_CODES <= JOB_ERROR_CODES
