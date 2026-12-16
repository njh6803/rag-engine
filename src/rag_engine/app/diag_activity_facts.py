"""진단 묶음의 사실 칸 가운데 활동 기록 셋(검색 지연, 로그인 기록, 작업 대기열)의 글(diag-bundle
명세 "사실 칸").

읽는 일은 포트(`DiagActivityReader`)가 하고 이 모듈은 읽은 값을 묶음의 JSON 값으로 바꾼다. 칸의
차례는 명세가 정한 그대로다. 읽지 못한 칸은 값 대신 `{"unavailable": "<까닭>"}`이고(`unavailable`),
빈 목록과 0은 "읽었는데 없다"는 뜻으로만 쓴다.
"""

from rag_engine.domain.diag_activity import (
    JobQueueReport,
    LatencyStage,
    LatencyWindow,
    LoginEventsReport,
    SearchLatencyReport,
    StageLatency,
)
from rag_engine.domain.diag_bundles import iso_utc
from rag_engine.domain.diag_checks import ResultCode
from rag_engine.domain.entities import JsonValue

# 사실 칸을 읽지 못한 까닭의 닫힌 목록(명세 "사실 칸"). 값은 결과 코드와 같은 글자다.
UNAVAILABLE_REASONS = (
    ResultCode.BLOCKED_BY_DATABASE,
    ResultCode.BLOCKED_BY_MIGRATION,
    ResultCode.TIMED_OUT,
    ResultCode.INTERNAL_ERROR,
)


def unavailable(reason: ResultCode) -> dict[str, JsonValue]:
    """읽지 못한 사실 칸의 값. 까닭은 닫힌 목록 안이어야 한다."""
    if reason not in UNAVAILABLE_REASONS:
        raise ValueError(f"사실 칸을 읽지 못한 까닭이 아닌 코드다: {reason.value}")
    return {"unavailable": reason.value}


def _stage(stage: StageLatency) -> dict[str, JsonValue]:
    return {
        "count": stage.count,
        "p50_ms": stage.p50_ms,
        "p95_ms": stage.p95_ms,
        "max_ms": stage.max_ms,
    }


def search_latency_document(report: SearchLatencyReport) -> dict[str, JsonValue]:
    windows: dict[str, JsonValue] = {
        window.value: {stage.value: _stage(report.windows[window][stage]) for stage in LatencyStage}
        for window in LatencyWindow
    }
    hourly: list[JsonValue] = [
        {"hour": iso_utc(row.hour), "count": row.count, "p95_ms": row.p95_ms}
        for row in report.hourly
    ]
    return {"windows": windows, "hourly": hourly}


def login_events_document(report: LoginEventsReport) -> dict[str, JsonValue]:
    rows: list[JsonValue] = [
        {
            "occurred_at": iso_utc(row.occurred_at),
            "kind": row.kind.value,
            "target_account": row.target_account,
            "actor_account": row.actor_account,
            "remote_address": row.remote_address,
        }
        for row in report.rows
    ]
    counts: dict[str, JsonValue] = {
        kind.value: count for kind, count in report.counts_by_kind.items()
    }
    return {
        "since": iso_utc(report.since),
        "rows": rows,
        "omitted_count": report.omitted_count,
        "counts_by_kind": counts,
    }


def job_queue_document(report: JobQueueReport) -> dict[str, JsonValue]:
    counts: list[JsonValue] = [
        {"kind": row.kind.value, "status": row.status.value, "count": row.count}
        for row in report.counts
    ]
    error_codes: list[JsonValue] = [
        {"code": row.code, "count": row.count} for row in report.error_codes
    ]
    started = report.last_started_at
    return {
        "counts": counts,
        "error_codes": error_codes,
        "oldest_queued_seconds": report.oldest_queued_seconds,
        "last_started_at": None if started is None else iso_utc(started),
    }
