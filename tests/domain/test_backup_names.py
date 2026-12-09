"""백업 이름의 꼴과 실패 기록에서 읽는 칸(backup-upgrade 티켓 08, 명세 "백업 파일").

관리 API와 명령은 받은 이름이 다 된 백업의 꼴(`<줄기>.backup`)에 이름 전체가 맞을 때만 쓴다.
"""

import re
from datetime import UTC, datetime

import pytest

from rag_engine.domain.backups import (
    BACKUP_NAME_PATTERN,
    BackupFailureDetail,
    BackupFailureRecord,
    BackupStem,
    BackupTrigger,
    parse_backup_name,
)

STEM = BackupStem(datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC), "daily")


def test_다_된_백업의_이름이면_줄기를_낸다() -> None:
    assert parse_backup_name("rag-engine-20261206T170000Z-daily.backup") == STEM


@pytest.mark.parametrize(
    "name",
    [
        "rag-engine-20261206T170000Z-daily.backup.partial",
        "rag-engine-20261206T170000Z-daily.failed.json",
        "rag-engine-20261206T170000Z-daily.backup\n",
        "rag-engine-20261206T170000Z-daily.backup/",
        "../rag-engine-20261206T170000Z-daily.backup",
        "sub/rag-engine-20261206T170000Z-daily.backup",
        "rag-engine-20261206T170000Z-Daily.backup",
        "rag-engine-20261306T170000Z-daily.backup",
        "rag-engine-20261206T170000Z-.backup",
        "",
    ],
)
def test_다_된_백업의_꼴이_아닌_이름은_받지_않는다(name: str) -> None:
    assert parse_backup_name(name) is None


def test_계약에_싣는_정규식도_다_된_백업의_이름만_받는다() -> None:
    pattern = re.compile(BACKUP_NAME_PATTERN)

    assert pattern.search("rag-engine-20261206T170000Z-daily.backup") is not None
    assert pattern.search("rag-engine-20261206T170000Z-daily.backup.partial") is None
    assert pattern.search("rag-engine-20261206T170000Z-daily.failed.json") is None


def test_실패_기록에서_코드와_두_수를_읽는다() -> None:
    record = BackupFailureRecord(
        name=STEM.backup_name,
        started_at=STEM.started_at,
        finished_at=STEM.started_at,
        trigger=BackupTrigger.SCHEDULE,
        schedule_id=None,
        schedule_name="daily",
        job_id=None,
        code="no_space",
        required_bytes=2_200,
        free_bytes=1_100,
    )

    assert BackupFailureRecord.parse_detail(record.to_json()) == BackupFailureDetail(
        "no_space", 2_200, 1_100
    )


def test_두_수가_없는_기록은_빈_값으로_읽는다() -> None:
    assert BackupFailureRecord.parse_detail(b'{"code": "dump_failed"}') == BackupFailureDetail(
        "dump_failed", None, None
    )


@pytest.mark.parametrize(
    "data",
    [b"[]", b"{}", b'{"code": 3}', b'{"code": "no_space", "required_bytes": "x"}', b"not json"],
)
def test_읽을_수_없는_기록은_값_오류다(data: bytes) -> None:
    with pytest.raises(ValueError):
        BackupFailureRecord.parse_detail(data)
