"""진단 묶음의 원천 폴더 점검과 사실 칸 `sources`의 판정과 모양(diag-bundle 명세 "점검과 결과 코드",
"사실 칸").

입출력이 없는 함수만 둔다. 연결 확인을 돌리고 원천을 읽는 일은 응용 층이 하고, 여기는 그 결과로
점검의 코드를 고르고 묶음에 싣는 칸을 짓는다.

사실 칸의 칸은 허용 목록으로 고른다. 원천은 이름, 종류, 커넥터, 일정, 다음 실행 시각, 일시 중지,
제외 패턴의 개수, 동기화 기록뿐이다. 원천의 설정(`config`)과 제외 패턴의 글은 싣지 않는다. 설치처가
만든 커넥터가 설정에 토큰을 받게 지어져도 서버는 그 값을 가려낼 수 없고 패턴에는 폴더나 파일의
이름이 들 수 있어서다(원칙 V). 동기화 기록은 `options`와 작업의 ID와 기록의 ID를 싣지 않는다. 기록의
표에 칸이 늘어도 아래 목록에 더하기 전에는 묶음에 실리지 않는다.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from rag_engine.domain.connectors import ConnectionCheckCode
from rag_engine.domain.diag_bundles import iso_utc
from rag_engine.domain.diag_checks import ResultCode
from rag_engine.domain.entities import (
    JsonValue,
    Source,
    SourceKind,
    SyncRecord,
    SyncRecordStatus,
)
from rag_engine.domain.errors import ErrorCode

# 원천마다 연결 확인에 기다리는 시간(초). 연결 확인이 이미 두는 값과 같다(명세 "점검의 한도").
SOURCE_CHECK_LIMIT_SECONDS: Final = 10.0
# 한 번에 함께 보는 원천의 수. 원천이 많아도 생성 전체의 한도 안에 되도록 많이 보려는 것이다.
SOURCE_CHECK_CONCURRENCY: Final = 8
# 사실 칸이 원천마다 싣는 동기화 기록의 건수. 최근 것부터 센다.
SYNC_RECORDS_PER_SOURCE: Final = 20

# 점검의 코드를 고르는 차례. 문제가 있는 원천이 여럿이면 앞의 코드가 점검의 코드다.
_PROBLEM_ORDER: Final = (
    ResultCode.SOURCE_UNREADABLE,
    ResultCode.SOURCE_PATH_REJECTED,
    ResultCode.CONNECTOR_UNAVAILABLE,
    ResultCode.CONNECTOR_ERROR,
    ResultCode.SOURCE_SYNC_UNREADABLE,
)
_FINISHED: Final = (SyncRecordStatus.SUCCEEDED, SyncRecordStatus.FAILED)


@dataclass(frozen=True, slots=True)
class SourceSnapshot:
    """지우지 않은 원천 하나와 그 원천의 동기화 기록. 기록은 최근 것부터다."""

    source: Source
    records: tuple[SyncRecord, ...]


def connection_result_code(code: ConnectionCheckCode | None) -> ResultCode | None:
    """연결 확인이 낸 사유 코드를 점검의 결과 코드로 옮긴다. 읽을 수 있으면 `None`이다. 글자가
    같은 코드를 쓴다(명세 "점검과 결과 코드")."""
    return None if code is None else ResultCode(code.value)


def pull_targets(snapshots: Iterable[SourceSnapshot]) -> list[SourceSnapshot]:
    """원천 폴더 점검의 대상. 가져오는 원천만, 이름 차례로 낸다. 일시 중지한 원천도 든다."""
    pulls = [snapshot for snapshot in snapshots if snapshot.source.kind is SourceKind.PULL]
    return sorted(pulls, key=lambda snapshot: snapshot.source.name)


def sync_failure_code(records: Sequence[SyncRecord]) -> ResultCode | None:
    """가장 최근에 끝난 동기화가 폴더를 읽지 못해 실패했으면 `source_sync_unreadable`을 낸다.
    `records`는 최근 것부터이고, 끝나지 않았거나 시작하지 않은 기록은 건너뛴다. 연결 확인을 지난
    원천에만 부른다."""
    for record in records:
        if record.status in _FINISHED:
            failed = (
                record.status is SyncRecordStatus.FAILED
                and record.failure_code == ErrorCode.SOURCE_UNREADABLE.value
            )
            return ResultCode.SOURCE_SYNC_UNREADABLE if failed else None
    return None


def worst_code(problems: Iterable[ResultCode]) -> ResultCode | None:
    """원천마다의 문제 코드에서 점검의 코드를 고른다. 차례에서 가장 앞의 것이고 문제가 없으면
    `None`이다."""
    present = set(problems)
    return next((code for code in _PROBLEM_ORDER if code in present), None)


def sources_fact(snapshots: Iterable[SourceSnapshot]) -> JsonValue:
    """사실 칸 `sources`. 지우지 않은 원천마다(가져오는 원천과 밀어 넣는 원천 모두) 이름 차례로
    적는다."""
    ordered = sorted(snapshots, key=lambda snapshot: snapshot.source.name)
    return [_source_fact(snapshot) for snapshot in ordered]


def _source_fact(snapshot: SourceSnapshot) -> dict[str, JsonValue]:
    source = snapshot.source
    return {
        "name": source.name,
        "kind": source.kind.value,
        "connector": source.connector,
        "schedule": source.schedule,
        "next_run_at": _moment(source.next_run_at),
        "paused": source.paused,
        "exclude_pattern_count": len(source.exclude_patterns),
        "sync_records": [_record_fact(record) for record in snapshot.records],
    }


def _record_fact(record: SyncRecord) -> dict[str, JsonValue]:
    return {
        "trigger": record.trigger.value,
        "status": record.status.value,
        "failure_code": record.failure_code,
        "created_at": _moment(record.created_at),
        "started_at": _moment(record.started_at),
        "finished_at": _moment(record.finished_at),
        "cancel_requested_at": _moment(record.cancel_requested_at),
        "listed": record.listed,
        "added": record.added,
        "updated": record.updated,
        "deleted": record.deleted,
        "unchanged": record.unchanged,
        "skipped": dict(record.skipped),
        "not_accepted": dict(record.not_accepted),
        "failed": dict(record.failed),
        "processed": record.processed,
    }


def _moment(moment: datetime | None) -> str | None:
    return None if moment is None else iso_utc(moment)
