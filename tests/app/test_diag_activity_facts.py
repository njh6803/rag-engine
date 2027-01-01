"""진단 묶음의 사실 칸 셋: 검색 지연, 로그인 기록, 작업 대기열(diag-bundle 티켓 10, 명세 "사실 칸",
"점검의 한도", "단위 시험").

닿아 보는 포트, 모양 번호를 읽는 포트, 활동 기록을 읽는 포트, 묶음 폴더의 포트에 가짜를 끼우고 작은
한도를 인자로 넣는다. 데이터베이스가 정상이 아니거나 한 칸을 읽는 일이 한도를 넘겨도 그 칸만
`{"unavailable": …}`이고 다른 칸과 점검은 끝까지 읽히는 것을 본다.
"""

import asyncio
import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Final

from tests.support.diag_activity import (
    FakeActivity,
    latency_report,
    login_report,
    never,
    queue_report,
)
from tests.support.diag_search_copy import ProbedSearchCopy
from tests.support.diag_source_fakes import FakeConnections, FakeSources

from rag_engine.app.admin_knowledge_bases import KnowledgeBaseReport
from rag_engine.app.create_diag_bundle import (
    CheckFailure,
    CreateDiagBundleDeps,
    DiagBundleCreated,
    create_diag_bundle,
)
from rag_engine.domain.diag_activity import (
    LOGIN_EVENTS_ROW_LIMIT,
    FactName,
    JobQueueReport,
    LoginEventsReport,
    SearchLatencyReport,
)
from rag_engine.domain.diag_bundles import (
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagBundleVia,
    DiagBundleWritten,
)
from rag_engine.domain.diag_settings import SettingsReport
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.ports import SchemaRevisionReader
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

NOW: Final = datetime(2026, 12, 16, 5, 0, 0, tzinfo=UTC)
CHAIN: Final = ["aa11", "bb22", "cc33"]
MARKER: Final = "표지-ZXQ-비밀"
# 이 파일이 다루는 사실 칸(`FactName`)과 묶음에 실리는 차례. 설정 칸은 로그인 기록과 작업 대기열
# 사이에 든다.
FACT_KEYS: Final = ["search_latency", "login_events", "job_queue"]
SMALL_LIMIT: Final = 0.05


class _Reach:
    def __init__(self, reason: UnreachableReason | None = None, *, hang: bool = False) -> None:
        self._reason = reason
        self._hang = hang

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        raise AssertionError("이 시험은 HTTP에 닿아 보지 않는다")

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        if self._hang:
            await asyncio.Event().wait()
        return ReachResult(reason=self._reason, host="postgres", port=5432)


class _Schema:
    def __init__(self, revision: str | None = "cc33") -> None:
        self._revision = revision

    async def read_schema_revision(self) -> str | None:
        return self._revision


class _NoAddresses:
    """이 시험은 사실 칸 셋만 본다. 임베딩 서버와 리랭커의 주소는 하나도 없다."""

    async def read_embedding_addresses(self) -> list[str]:
        return []

    async def read_reranker_addresses(self) -> list[str]:
        return []


class _Folder:
    """쓴 내용을 메모리에 두는 묶음 폴더의 가짜."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def check_writable(self) -> None: ...

    def scan(self) -> list[DiagBundleEntry]:
        raise NotImplementedError

    def write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None = None,
    ) -> DiagBundleWritten:
        name = DiagBundleName.at(created_at, via)
        self.files[name.text] = render(name.created_at)
        return DiagBundleWritten(name)

    def read(self, name: DiagBundleName) -> bytes:
        raise DiagBundleNotFoundError("없다")

    def delete(self, name: DiagBundleName) -> None:
        raise NotImplementedError

    def remove_stale_partials(self) -> tuple[str, ...]:
        return ()


async def _no_reports() -> Sequence[KnowledgeBaseReport]:
    """이 시험은 사실 칸 셋만 본다. 지식베이스는 하나도 없다."""
    return []


async def _create(
    activity: FakeActivity,
    *,
    reach: _Reach | None = None,
    schema: SchemaRevisionReader | None = None,
    total_limit: float | None = None,
    read_limit: float = SMALL_LIMIT,
) -> tuple[dict[str, JsonValue], DiagBundleCreated]:
    folder = _Folder()
    deps = CreateDiagBundleDeps(
        reach=reach or _Reach(),
        folder=folder,
        schema=schema or _Schema(),
        activity=activity,
        sources=FakeSources(),
        connectors=FakeConnections(),
        knowledge_base_reports=_no_reports,
        search_copy=ProbedSearchCopy(),
        migration_chain=CHAIN,
        addresses=_NoAddresses(),
        database_url="postgresql+psycopg://rag:SECRET@postgres:5432/ragdb",
        default_embedding_url=None,
        default_reranker_url=None,
        admin_page_url=None,
        settings=SettingsReport(values=(), withheld=()),
        release=["rag-engine 0.1.0"],
        clock=lambda: NOW,
    )
    created = await create_diag_bundle(
        deps,
        DiagBundleVia.COMMAND,
        total_limit=total_limit,
        check_limit=SMALL_LIMIT,
        read_limit=read_limit,
    )
    loaded: JsonValue = json.loads(next(iter(folder.files.values())).decode("utf-8"))
    assert isinstance(loaded, dict)
    return loaded, created


def _object(value: JsonValue) -> dict[str, JsonValue]:
    assert isinstance(value, dict)
    return value


def _list(value: JsonValue) -> list[JsonValue]:
    assert isinstance(value, list)
    return value


# ---------------------------------------------------------------- 묶음의 모양


async def test_사실_칸_셋은_릴리스_뒤에_정해_둔_차례로_실린다() -> None:
    document, _ = await _create(FakeActivity())

    assert list(document) == [
        "format",
        "created_at",
        "created_via",
        "checks",
        "release",
        "knowledge_bases",
        "sources",
        "search_latency",
        "login_events",
        "settings",
        "job_queue",
    ]


async def test_사실_칸_이름은_명세의_이름이다() -> None:
    assert [name.value for name in FactName] == FACT_KEYS


async def test_검색_지연은_기간_셋의_단계_다섯과_168줄의_추이다() -> None:
    document, _ = await _create(FakeActivity())

    latency = _object(document["search_latency"])
    assert list(latency) == ["windows", "hourly"]
    windows = _object(latency["windows"])
    assert list(windows) == ["1h", "24h", "7d"]
    assert list(_object(windows["1h"])) == ["total", "embedding", "qdrant", "sql", "rerank"]
    assert _object(_object(windows["1h"])["total"]) == {
        "count": 7,
        "p50_ms": 12.5,
        "p95_ms": 80.0,
        "max_ms": 95.5,
    }
    assert _object(_object(windows["24h"])["rerank"]) == {
        "count": 0,
        "p50_ms": None,
        "p95_ms": None,
        "max_ms": None,
    }
    hourly = _list(latency["hourly"])
    assert len(hourly) == 168
    assert hourly[0] == {"hour": "2026-12-09T06:00:00Z", "count": 3, "p95_ms": 42.0}
    assert hourly[1] == {"hour": "2026-12-09T07:00:00Z", "count": 0, "p95_ms": None}


async def test_로그인_기록은_30일_전부터의_줄과_빠진_줄의_수와_종류별_건수다() -> None:
    document, _ = await _create(FakeActivity())

    events = _object(document["login_events"])
    assert list(events) == ["since", "rows", "omitted_count", "counts_by_kind"]
    assert events["since"] == "2026-11-16T05:00:00Z"
    assert _list(events["rows"]) == [
        {
            "occurred_at": "2026-12-15T23:00:00Z",
            "kind": "login_failed",
            "target_account": "kim",
            "actor_account": None,
            "remote_address": "10.0.0.7",
        },
        {
            "occurred_at": "2026-12-15T22:00:00Z",
            "kind": "account_created",
            "target_account": "lee",
            "actor_account": "root",
            "remote_address": None,
        },
    ]
    assert events["omitted_count"] == 4, f"묶음에 적힌 빠진 줄의 수가 {events['omitted_count']}이다"
    counts = _object(events["counts_by_kind"])
    assert counts["login_failed"] == 5
    assert counts["account_created"] == 1
    assert counts["signing_key_rotated"] == 0
    assert len(counts) == 14


async def test_작업_대기열은_종류와_상태별_수와_오류_코드와_두_시각이다() -> None:
    document, _ = await _create(FakeActivity())

    assert _object(document["job_queue"]) == {
        "counts": [
            {"kind": "backup", "status": "queued", "count": 2},
            {"kind": "index_document", "status": "failed", "count": 1},
        ],
        "error_codes": [{"code": "parse_failed", "count": 1}],
        "oldest_queued_seconds": 3600,
        "last_started_at": "2026-12-16T04:30:00Z",
    }


async def _empty_queue() -> JobQueueReport:
    return JobQueueReport(
        counts=[], error_codes=[], oldest_queued_seconds=None, last_started_at=None
    )


async def _broken_queue() -> JobQueueReport:
    raise RuntimeError(MARKER)


async def test_작업이_없는_대기열은_두_시각이_null이고_목록이_비어_있다() -> None:
    document, _ = await _create(FakeActivity(job_queue=_empty_queue))

    assert _object(document["job_queue"]) == {
        "counts": [],
        "error_codes": [],
        "oldest_queued_seconds": None,
        "last_started_at": None,
    }


async def test_읽기에_넘기는_기준은_묶음의_created_at_30일_상한_2000줄이다() -> None:
    activity = FakeActivity()

    await _create(activity)

    assert activity.latency_ends == [NOW]
    assert activity.login_calls == [(datetime(2026, 11, 16, 5, 0, tzinfo=UTC), 2000)]
    assert LOGIN_EVENTS_ROW_LIMIT == 2000
    assert activity.queue_nows == [NOW]


# ---------------------------------------------------------------- 읽지 못한 칸


async def test_데이터베이스_연결이_정상이_아니면_세_칸이_그_까닭이고_읽지_않는다() -> None:
    activity = FakeActivity()

    document, _ = await _create(activity, reach=_Reach(UnreachableReason.REFUSED))

    for key in FACT_KEYS:
        assert document[key] == {"unavailable": "blocked_by_database"}, key
    assert activity.reads == 0


async def test_마이그레이션이_정상이_아니면_세_칸이_그_까닭이고_읽지_않는다() -> None:
    activity = FakeActivity()

    document, _ = await _create(activity, schema=_Schema("aa11"))

    for key in FACT_KEYS:
        assert document[key] == {"unavailable": "blocked_by_migration"}, key
    assert activity.reads == 0


class _BrokenSchema:
    async def read_schema_revision(self) -> str | None:
        raise RuntimeError(MARKER)


class _HangingSchema:
    async def read_schema_revision(self) -> str | None:
        await asyncio.Event().wait()


async def test_마이그레이션_점검이_오류로_끝나도_세_칸은_마이그레이션이_막았다고_적는다() -> None:
    activity = FakeActivity()

    document, _ = await _create(activity, schema=_BrokenSchema())

    for key in FACT_KEYS:
        assert document[key] == {"unavailable": "blocked_by_migration"}, key
    assert activity.reads == 0


async def test_마이그레이션_점검이_한도를_넘겨도_세_칸은_마이그레이션이_막았다고_적는다() -> None:
    activity = FakeActivity()

    document, _ = await _create(activity, schema=_HangingSchema())

    for key in FACT_KEYS:
        assert document[key] == {"unavailable": "blocked_by_migration"}, key
    assert activity.reads == 0


async def test_연결_점검이_시간_초과로_끝나도_세_칸은_연결이_막았다고_적는다() -> None:
    activity = FakeActivity()

    document, _ = await _create(activity, reach=_Reach(UnreachableReason.TIMEOUT))

    for key in FACT_KEYS:
        assert document[key] == {"unavailable": "blocked_by_database"}, key
    assert activity.reads == 0


async def test_한_칸을_읽는_일이_한도를_넘기면_그_칸만_timed_out이고_나머지는_읽힌다() -> None:
    activity = FakeActivity(login_events=never)

    document, created = await _create(activity)

    assert document["login_events"] == {"unavailable": "timed_out"}
    assert document["search_latency"] != {"unavailable": "timed_out"}
    assert document["job_queue"] != {"unavailable": "timed_out"}
    assert [check.status.value for check in created.checks] == [
        "ok",
        "ok",
        "ok",
        "ok",
        "unchecked",
        "unused",
        "ok",
        "unchecked",
    ]
    assert activity.cancelled == ["login_events"], "한도가 지난 읽기는 취소한다"


async def test_읽기가_오류로_끝나면_그_칸만_internal_error이고_오류의_글은_싣지_않는다() -> None:
    document, created = await _create(FakeActivity(job_queue=_broken_queue))

    assert document["job_queue"] == {"unavailable": "internal_error"}
    assert document["search_latency"] != {"unavailable": "internal_error"}
    assert created.failures == (CheckFailure(FactName.JOB_QUEUE, "RuntimeError"),)
    assert MARKER not in json.dumps(document, ensure_ascii=False)
    assert MARKER not in repr(created)


async def test_생성_전체의_한도가_차면_끝나지_않은_칸이_timed_out이다() -> None:
    document, _ = await _create(
        FakeActivity(), reach=_Reach(hang=True), total_limit=SMALL_LIMIT, read_limit=5.0
    )

    for key in FACT_KEYS:
        assert document[key] == {"unavailable": "timed_out"}, key


class _Meeting:
    """세 읽기가 모두 시작해야 어느 읽기든 끝난다. 차례로 읽으면 첫 읽기가 영원히 기다린다."""

    def __init__(self) -> None:
        self.arrived = 0
        self._all_here = asyncio.Event()

    async def wait(self) -> None:
        self.arrived += 1
        if self.arrived == len(FACT_KEYS):
            self._all_here.set()
        await self._all_here.wait()


async def test_세_칸은_함께_읽는다() -> None:
    meeting = _Meeting()

    async def latency() -> SearchLatencyReport:
        await meeting.wait()
        return latency_report()

    async def logins() -> LoginEventsReport:
        await meeting.wait()
        return login_report(NOW)

    async def queue() -> JobQueueReport:
        await meeting.wait()
        return queue_report()

    document, _ = await _create(
        FakeActivity(search_latency=latency, login_events=logins, job_queue=queue), read_limit=2.0
    )

    assert meeting.arrived == 3
    assert all(document[key] != {"unavailable": "timed_out"} for key in FACT_KEYS)
