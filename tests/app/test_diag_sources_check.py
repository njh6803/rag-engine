"""진단 묶음의 원천 폴더 점검과 사실 칸 `sources`(diag-bundle 티켓 09, 명세 "점검과 결과 코드",
"점검의 한도", "사실 칸", "단위 시험").

원천과 동기화 기록을 읽는 포트와 연결 확인을 돌리는 포트에 가짜를 끼우고 작은 한도를 인자로
넣는다. 10초나 20초를 실제로 기다리지 않는다.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from tests.app.test_create_diag_bundle import (
    CHAIN,
    DATABASE_URL,
    RELEASE,
    FakeAddresses,
    FakeFolder,
    FakeReach,
    FakeReports,
    FakeSchema,
)
from tests.support.diag_activity import FakeActivity
from tests.support.diag_search_copy import ProbedSearchCopy
from tests.support.diag_source_fakes import CheckBehavior, FakeConnections, FakeSources

from rag_engine.app.create_diag_bundle import (
    CheckFailure,
    CreateDiagBundleDeps,
    DiagBundleCreated,
    create_diag_bundle,
)
from rag_engine.domain.connectors import (
    ConnectorBrokenError,
    ConnectorCallBlockedError,
    ConnectorCallTimedOutError,
    ConnectorError,
    ConnectorFailureReason,
    ConnectorUnavailableError,
)
from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import (
    DATABASE_READ_LIMIT_SECONDS,
    CheckName,
    CheckStatus,
    database_read_timed_out_sentence,
)
from rag_engine.domain.diag_settings import SettingsReport
from rag_engine.domain.diag_sources import (
    SOURCE_CHECK_CONCURRENCY,
    SOURCE_CHECK_LIMIT_SECONDS,
    SourceSnapshot,
)
from rag_engine.domain.entities import (
    JsonValue,
    Source,
    SourceKind,
    SyncRecord,
    SyncRecordStatus,
    SyncTrigger,
)
from rag_engine.domain.service_reach import ReachResult, UnreachableReason

NOW = datetime(2026, 12, 16, 5, 0, 0, tzinfo=UTC)
MARKER = "표지-ZXQ-비밀"


def _id(number: int) -> UUID:
    return UUID(int=number)


def _unreachable(reason: UnreachableReason) -> ReachResult:
    return ReachResult(reason=reason, host="postgres", port=5432)


def _pull(name: str, *, paused: bool = False) -> Source:
    return Source(
        _id(1),
        name,
        SourceKind.PULL,
        NOW,
        connector="server_path",
        config={"folder": f"{MARKER}/{name}"},
        schedule="0 3 * * *",
        next_run_at=None if paused else NOW + timedelta(hours=1),
        paused=paused,
        exclude_patterns=(MARKER,),
    )


def _record(
    status: SyncRecordStatus, *, failure_code: str | None = None, number: int = 1
) -> SyncRecord:
    return SyncRecord(
        id=_id(number),
        source_id=_id(1),
        job_id=_id(500 + number),
        trigger=SyncTrigger.SCHEDULE,
        options={"reread": MARKER},
        status=status,
        failure_code=failure_code,
        created_at=NOW,
        started_at=NOW,
        finished_at=NOW + timedelta(seconds=3),
        listed=1,
        added=0,
        updated=0,
        deleted=0,
        unchanged=1,
        skipped={},
        not_accepted={},
        failed={},
    )


def _snapshot(name: str, *records: SyncRecord, source: Source | None = None) -> SourceSnapshot:
    return SourceSnapshot(source or _pull(name), tuple(records))


def _deps(
    sources: FakeSources,
    connections: FakeConnections,
    *,
    reach: FakeReach | None = None,
    schema: FakeSchema | None = None,
    folder: FakeFolder | None = None,
) -> CreateDiagBundleDeps:
    return CreateDiagBundleDeps(
        reach=reach or FakeReach(),
        folder=folder or FakeFolder(),
        schema=schema or FakeSchema(),
        activity=FakeActivity(),
        sources=sources,
        connectors=connections,
        knowledge_base_reports=FakeReports(),
        search_copy=ProbedSearchCopy(),
        migration_chain=CHAIN,
        addresses=FakeAddresses(),
        database_url=DATABASE_URL,
        default_embedding_url=None,
        default_reranker_url=None,
        admin_page_url=None,
        settings=SettingsReport(values=(), withheld=()),
        release=RELEASE,
        clock=lambda: NOW,
    )


async def _run(
    snapshots: Sequence[SourceSnapshot],
    behaviors: dict[str, CheckBehavior] | None = None,
    *,
    via: DiagBundleVia = DiagBundleVia.COMMAND,
    reach: FakeReach | None = None,
    schema: FakeSchema | None = None,
    total_limit: float | None = None,
    read_limit: float = DATABASE_READ_LIMIT_SECONDS,
    source_limit: float = SOURCE_CHECK_LIMIT_SECONDS,
    source_concurrency: int = SOURCE_CHECK_CONCURRENCY,
) -> tuple[DiagBundleCreated, dict[str, JsonValue], FakeConnections, FakeSources]:
    folder = FakeFolder()
    sources = FakeSources(snapshots)
    connections = FakeConnections(behaviors)
    created = await create_diag_bundle(
        _deps(sources, connections, reach=reach, schema=schema, folder=folder),
        via,
        total_limit=total_limit,
        read_limit=read_limit,
        source_limit=source_limit,
        source_concurrency=source_concurrency,
    )
    return created, _document(folder), connections, sources


def _document(folder: FakeFolder) -> dict[str, JsonValue]:
    assert len(folder.files) == 1
    loaded: JsonValue = json.loads(next(iter(folder.files.values())).decode("utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _check(document: dict[str, JsonValue], name: str) -> dict[str, JsonValue]:
    checks = document["checks"]
    assert isinstance(checks, list)
    for check in checks:
        assert isinstance(check, dict)
        if check["name"] == name:
            return check
    raise AssertionError(f"{name} 점검이 없다")


def _raises(error: Exception) -> CheckBehavior:
    async def behave() -> None:
        raise error

    return behave


async def _never() -> None:
    await asyncio.Event().wait()


# ---------------------------------------------------------------- 묶음에서 점검의 자리


async def test_원천_폴더_점검은_리랭커_뒤에_오고_사실_칸은_릴리스_뒤에_온다() -> None:
    _, document, _, _ = await _run([])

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
    checks = document["checks"]
    assert isinstance(checks, list)
    assert [check["name"] for check in checks if isinstance(check, dict)] == [
        "database",
        "migration",
        "qdrant",
        "index",
        "embedding",
        "reranker",
        "sources",
        "admin_page",
    ]


# ---------------------------------------------------------------- 점검할 원천


async def test_가져오는_원천이_없으면_정상이다() -> None:
    _, document, connections, _ = await _run([])

    assert _check(document, "sources") == {
        "name": "sources",
        "status": "ok",
        "code": "ok",
        "message": "정상입니다.",
        "details": {"checked": 0, "problems": 0, "unchecked": 0, "sources": []},
    }
    assert connections.calls == []


async def test_밀어_넣는_원천은_점검하지_않고_사실_칸에는_든다() -> None:
    pushed = Source(_id(7), "api", SourceKind.PUSH, NOW)

    _, document, connections, _ = await _run([_snapshot("api", source=pushed)])

    assert connections.calls == []
    assert _check(document, "sources")["code"] == "ok"
    fact = document["sources"]
    assert isinstance(fact, list)
    assert [item["name"] for item in fact if isinstance(item, dict)] == ["api"]


async def test_일시_중지한_원천도_연결을_확인한다() -> None:
    paused = _pull("paused", paused=True)

    _, _, connections, _ = await _run(
        [_snapshot("paused", source=paused)], {"paused": _raises(ConnectorUnavailableError())}
    )

    assert [call[2] for call in connections.calls] == ["paused"]


async def test_연결_확인에_커넥터_이름과_저장해_둔_설정과_원천_이름을_넘긴다() -> None:
    source = _pull("docs")

    _, _, connections, _ = await _run([_snapshot("docs", source=source)])

    assert connections.calls == [("server_path", source.config, "docs")]


async def test_동기화_기록은_원천마다_스무_건씩_읽는다() -> None:
    _, _, _, sources = await _run([])

    assert sources.reads == [20]


# ---------------------------------------------------------------- 연결 확인의 사유 코드


@pytest.mark.parametrize(
    ("error", "code", "sentence"),
    [
        (
            ConnectorError(ConnectorFailureReason.UNREADABLE),
            "source_unreadable",
            "원천 docs의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요.",
        ),
        (
            ConnectorCallTimedOutError(),
            "source_unreadable",
            "원천 docs의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요.",
        ),
        (
            ConnectorCallBlockedError(),
            "source_unreadable",
            "원천 docs의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요.",
        ),
        (
            ConnectorError(ConnectorFailureReason.REJECTED),
            "source_path_rejected",
            "원천 docs의 폴더가 허용된 자리 밖을 가리킵니다. 원천 화면에서 폴더를 고치세요.",
        ),
        (
            ConnectorUnavailableError(),
            "connector_unavailable",
            "원천 docs이 쓰는 커넥터를 이 서버에서 쓸 수 없습니다. 커넥터가 설치돼 있는지 보세요.",
        ),
        (
            ConnectorBrokenError(),
            "connector_error",
            "원천 docs의 커넥터가 연결 확인에서 오류를 냈습니다."
            " `docker compose logs --tail 200 server`를 보세요.",
        ),
    ],
)
async def test_연결_확인의_사유가_점검의_코드와_문장이_된다(
    error: Exception, code: str, sentence: str
) -> None:
    created, document, _, _ = await _run([_snapshot("docs")], {"docs": _raises(error)})

    check = _check(document, "sources")
    assert check["status"] == "problem"
    assert check["code"] == code
    assert check["message"] == sentence
    assert check["details"] == {
        "checked": 1,
        "problems": 1,
        "unchecked": 0,
        "sources": [{"name": "docs", "connector": "server_path", "code": code}],
    }
    assert created.checks[6].name is CheckName.SOURCES
    assert created.checks[6].status is CheckStatus.PROBLEM


async def test_연결이_정상인_원천은_정상으로_적는다() -> None:
    _, document, _, _ = await _run([_snapshot("docs"), _snapshot("wiki")])

    check = _check(document, "sources")
    assert check["code"] == "ok"
    assert check["details"] == {
        "checked": 2,
        "problems": 0,
        "unchecked": 0,
        "sources": [
            {"name": "docs", "connector": "server_path", "code": "ok"},
            {"name": "wiki", "connector": "server_path", "code": "ok"},
        ],
    }


# ---------------------------------------------------------------- 가장 최근 동기화


async def test_연결은_되는데_가장_최근_동기화가_폴더를_읽지_못했으면_동기화_코드다() -> None:
    failed = _record(SyncRecordStatus.FAILED, failure_code="source_unreadable")

    _, document, _, _ = await _run([_snapshot("docs", failed)])

    check = _check(document, "sources")
    assert check["code"] == "source_sync_unreadable"
    assert check["status"] == "problem"
    assert str(check["message"]).startswith("원천 docs의 폴더는 지금 서버에서 읽히지만,")


async def test_가장_최근에_끝난_동기화가_성공했으면_옛_실패를_보지_않는다() -> None:
    records = (
        _record(SyncRecordStatus.SUCCEEDED, number=3),
        _record(SyncRecordStatus.FAILED, failure_code="source_unreadable", number=2),
    )

    _, document, _, _ = await _run([_snapshot("docs", *records)])

    assert _check(document, "sources")["code"] == "ok"


async def test_연결_확인이_실패한_원천은_동기화_기록을_보지_않고_연결의_코드를_쓴다() -> None:
    failed = _record(SyncRecordStatus.FAILED, failure_code="source_unreadable")

    _, document, _, _ = await _run(
        [_snapshot("docs", failed)], {"docs": _raises(ConnectorUnavailableError())}
    )

    assert _check(document, "sources")["code"] == "connector_unavailable"


# ---------------------------------------------------------------- 점검의 코드와 문장


async def test_문제가_여럿이면_정해_둔_차례에서_앞의_코드를_고르고_다른_문제의_수를_붙인다() -> (
    None
):
    _, document, _, _ = await _run(
        [_snapshot("a"), _snapshot("b"), _snapshot("c")],
        {
            "a": _raises(ConnectorBrokenError()),
            "b": _raises(ConnectorError(ConnectorFailureReason.REJECTED)),
            "c": _raises(ConnectorError(ConnectorFailureReason.UNREADABLE)),
        },
    )

    check = _check(document, "sources")
    assert check["code"] == "source_unreadable"
    assert check["message"] == (
        "원천 c의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요."
        " 다른 문제가 있는 것이 2개 더 있습니다."
    )
    details = check["details"]
    assert isinstance(details, dict)
    assert details["problems"] == 3
    assert details["sources"] == [
        {"name": "a", "connector": "server_path", "code": "connector_error"},
        {"name": "b", "connector": "server_path", "code": "source_path_rejected"},
        {"name": "c", "connector": "server_path", "code": "source_unreadable"},
    ]


async def test_같은_코드의_원천은_이름_차례로_셋까지_문장에_들고_외_N개를_붙인다() -> None:
    names = ["e", "d", "c", "b", "a"]

    _, document, _, _ = await _run(
        [_snapshot(name) for name in names],
        {name: _raises(ConnectorError(ConnectorFailureReason.UNREADABLE)) for name in names},
    )

    assert _check(document, "sources")["message"] == (
        "원천 a, b, c 외 2개의 폴더를 읽을 수 없습니다."
        " 공유 폴더가 서버와 작업자에 붙었는지 보세요."
    )


async def test_연결_코드와_동기화_코드가_섞이면_연결_코드가_앞선다() -> None:
    failed = _record(SyncRecordStatus.FAILED, failure_code="source_unreadable")

    _, document, _, _ = await _run(
        [_snapshot("a", failed), _snapshot("b")],
        {"b": _raises(ConnectorBrokenError())},
    )

    check = _check(document, "sources")
    assert check["code"] == "connector_error"
    assert str(check["message"]).endswith("다른 문제가 있는 것이 1개 더 있습니다.")


# ---------------------------------------------------------------- 함께 보는 수와 한도


async def test_한_번에_여덟_원천까지_함께_본다() -> None:
    names = [f"s{number:02d}" for number in range(20)]

    async def slow() -> None:
        await asyncio.sleep(0.02)

    _, _, connections, _ = await _run(
        [_snapshot(name) for name in names], dict.fromkeys(names, slow)
    )

    assert connections.most_running == 8
    assert len(connections.calls) == 20


async def test_함께_보는_수는_인자로_바꾼다() -> None:
    names = [f"s{number}" for number in range(7)]

    async def slow() -> None:
        await asyncio.sleep(0.02)

    _, _, connections, _ = await _run(
        [_snapshot(name) for name in names], dict.fromkeys(names, slow), source_concurrency=3
    )

    assert connections.most_running == 3


async def test_원천마다의_한도를_넘기면_폴더를_읽을_수_없는_것으로_적고_호출을_취소한다() -> None:
    _, document, connections, _ = await _run(
        [_snapshot("slow"), _snapshot("fast")], {"slow": _never}, source_limit=0.05
    )

    check = _check(document, "sources")
    assert check["code"] == "source_unreadable"
    details = check["details"]
    assert isinstance(details, dict)
    assert details["sources"] == [
        {"name": "fast", "connector": "server_path", "code": "ok"},
        {"name": "slow", "connector": "server_path", "code": "source_unreadable"},
    ]
    assert connections.running == 0


async def test_생성_전체의_한도가_차면_보지_못한_원천을_세고_문제가_없으면_시간_초과다() -> None:
    names = ["a", "b", "c", "d"]

    _, document, connections, _ = await _run(
        [_snapshot(name) for name in names],
        {"b": _never, "c": _never, "d": _never},
        via=DiagBundleVia.SCREEN,
        total_limit=0.2,
        source_concurrency=2,
    )

    check = _check(document, "sources")
    assert check["status"] == "unchecked"
    assert check["code"] == "timed_out"
    assert check["message"] == (
        "정해 둔 시간(20초) 안에 끝나지 않아 확인하지 못했습니다."
        " 서버에서 명령으로 생성하면 더 오래 기다립니다."
    )
    assert check["details"] == {
        "checked": 1,
        "problems": 0,
        "unchecked": 3,
        "sources": [
            {"name": "a", "connector": "server_path", "code": "ok"},
            {"name": "b", "connector": "server_path", "code": "timed_out"},
            {"name": "c", "connector": "server_path", "code": "timed_out"},
            {"name": "d", "connector": "server_path", "code": "timed_out"},
        ],
    }
    # a가 끝나 자리가 나면 c가 들어서고, 자리가 둘이라 d는 시작도 하지 못한다.
    assert [call[2] for call in connections.calls] == ["a", "b", "c"]
    assert _check(document, "database")["code"] == "ok"


async def test_생성_전체의_한도가_차도_이미_찾은_문제의_코드를_남긴다() -> None:
    _, document, _, _ = await _run(
        [_snapshot("a"), _snapshot("b")],
        {"a": _raises(ConnectorError(ConnectorFailureReason.UNREADABLE)), "b": _never},
        total_limit=0.2,
    )

    check = _check(document, "sources")
    assert check["code"] == "source_unreadable"
    assert check["status"] == "problem"
    details = check["details"]
    assert isinstance(details, dict)
    assert (details["checked"], details["problems"], details["unchecked"]) == (1, 1, 1)


async def test_생성_전체의_한도가_차기_전에_읽지_못한_원천_목록은_시간_초과로_적는다() -> None:
    folder = FakeFolder()
    sources = FakeSources(behavior=_never_snapshots)

    created = await create_diag_bundle(
        _deps(sources, FakeConnections(), folder=folder),
        DiagBundleVia.COMMAND,
        total_limit=0.1,
        read_limit=60,
    )

    document = _document(folder)
    check = _check(document, "sources")
    assert check["code"] == "timed_out"
    assert check["details"] == {}
    assert document["sources"] == {"unavailable": "timed_out"}
    assert created.checks[6].status is CheckStatus.UNCHECKED
    # 끊긴 읽기를 기다리지 않고 취소만 걸므로 취소가 닿을 틈을 준다.
    await asyncio.sleep(0.1)
    assert sources.cancelled == 1


async def _never_snapshots() -> list[SourceSnapshot]:
    await asyncio.Event().wait()
    return []


# ---------------------------------------------------------------- 확인 못 함의 규칙


async def test_데이터베이스_연결이_정상이_아니면_읽지_않고_막힌_것으로_적는다() -> None:
    async def unreachable() -> ReachResult:
        return _unreachable(UnreachableReason.REFUSED)

    _, document, connections, sources = await _run(
        [_snapshot("docs")], reach=FakeReach(unreachable)
    )

    check = _check(document, "sources")
    assert check["status"] == "unchecked"
    assert check["code"] == "blocked_by_database"
    assert check["message"] == "데이터베이스에 연결하지 못해 확인하지 못했습니다."
    assert check["details"] == {}
    assert document["sources"] == {"unavailable": "blocked_by_database"}
    assert sources.reads == []
    assert connections.calls == []


@pytest.mark.parametrize("revision", [None, "aa11"])
async def test_마이그레이션이_정상이_아니면_읽지_않고_막힌_것으로_적는다(
    revision: str | None,
) -> None:
    _, document, connections, sources = await _run([_snapshot("docs")], schema=FakeSchema(revision))

    check = _check(document, "sources")
    assert check["status"] == "unchecked"
    assert check["code"] == "blocked_by_migration"
    assert check["message"] == "마이그레이션이 정상으로 확인되지 않아 확인하지 못했습니다."
    assert document["sources"] == {"unavailable": "blocked_by_migration"}
    assert sources.reads == []
    assert connections.calls == []


async def test_읽는_일이_한도를_넘기면_이_점검과_칸만_시간_초과이고_다른_점검은_끝까지_돈다() -> (
    None
):
    folder = FakeFolder()
    sources = FakeSources(behavior=_never_snapshots)
    connections = FakeConnections()

    created = await create_diag_bundle(
        _deps(sources, connections, folder=folder),
        DiagBundleVia.COMMAND,
        read_limit=0.05,
    )

    document = _document(folder)
    check = _check(document, "sources")
    assert check["status"] == "unchecked"
    assert check["code"] == "timed_out"
    assert check["message"] == database_read_timed_out_sentence()
    assert check["details"] == {}
    assert document["sources"] == {"unavailable": "timed_out"}
    assert _check(document, "database")["code"] == "ok"
    assert _check(document, "migration")["code"] == "ok"
    assert sources.cancelled == 1
    assert connections.calls == []
    assert created.failures == ()


# ---------------------------------------------------------------- 예상하지 못한 오류


async def _never_revision() -> str | None:
    await asyncio.Event().wait()
    return None


async def _failing_revision() -> str | None:
    raise RuntimeError(MARKER)


@pytest.mark.parametrize("behavior", [_never_revision, _failing_revision])
async def test_마이그레이션을_읽다_한도를_넘기거나_오류가_나도_원천은_읽지_않고_막힌_것으로_적는다(
    behavior: Callable[[], Awaitable[str | None]],
) -> None:
    _, document, connections, sources = await _run(
        [_snapshot("docs")], schema=FakeSchema(behavior=behavior), read_limit=0.05
    )

    check = _check(document, "sources")
    assert check["status"] == "unchecked"
    assert check["code"] == "blocked_by_migration"
    assert document["sources"] == {"unavailable": "blocked_by_migration"}
    assert sources.reads == []
    assert connections.calls == []


async def test_한도_뒤에_뒤늦게_오류를_내는_연결_확인의_글은_어디에도_싣지_않는다() -> None:
    loop = asyncio.get_running_loop()
    reported: list[str] = []
    loop.set_exception_handler(lambda _loop, context: reported.append(str(context)))

    async def stubborn() -> None:
        # 취소를 받고도 한참 뒤에 오류로 끝나는 연결 확인이다.
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await asyncio.sleep(0.2)
            raise RuntimeError(MARKER) from None

    created, document, _, _ = await _run([_snapshot("docs")], {"docs": stubborn}, source_limit=0.05)
    await asyncio.sleep(0.4)

    assert _check(document, "sources")["code"] == "source_unreadable"
    assert created.failures == ()
    assert MARKER not in json.dumps(document, ensure_ascii=False)
    assert reported == []


async def test_사실_칸을_짓다_예상하지_못한_오류가_나도_묶음은_쓰이고_그_칸만_내부_오류다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(snapshots: object) -> JsonValue:
        raise RuntimeError(MARKER)

    monkeypatch.setattr("rag_engine.app.create_diag_bundle.sources_fact", broken)

    created, document, _, _ = await _run([_snapshot("docs")])

    assert document["sources"] == {"unavailable": "internal_error"}
    assert _check(document, "sources")["code"] == "ok"
    assert MARKER not in json.dumps(document, ensure_ascii=False)
    # 사실 칸이 internal_error로 끝나도 로그에 이름과 예외의 클래스 이름이 남는다.
    assert created.failures == (CheckFailure(CheckName.SOURCES, "RuntimeError"),)
    assert MARKER not in repr(created)


async def _failing_read() -> list[SourceSnapshot]:
    raise RuntimeError(MARKER)


async def test_원천을_읽다_예상하지_못한_오류가_나면_점검과_칸이_내부_오류다() -> None:
    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(FakeSources(behavior=_failing_read), FakeConnections(), folder=folder),
        DiagBundleVia.COMMAND,
    )

    document = _document(folder)
    check = _check(document, "sources")
    assert check["status"] == "unchecked"
    assert check["code"] == "internal_error"
    assert document["sources"] == {"unavailable": "internal_error"}
    assert created.failures == (CheckFailure(CheckName.SOURCES, "RuntimeError"),)
    assert MARKER not in json.dumps(document, ensure_ascii=False)


async def test_연결_확인이_예상하지_못한_오류를_내면_점검만_내부_오류이고_사실_칸은_남는다() -> (
    None
):
    created, document, _, _ = await _run(
        [_snapshot("a"), _snapshot("b")], {"a": _raises(RuntimeError(MARKER))}
    )

    assert _check(document, "sources")["code"] == "internal_error"
    fact = document["sources"]
    assert isinstance(fact, list)
    assert len(fact) == 2
    assert created.failures == (CheckFailure(CheckName.SOURCES, "RuntimeError"),)
    assert MARKER not in json.dumps(
        {key: value for key, value in document.items() if key != "sources"}, ensure_ascii=False
    )


# ---------------------------------------------------------------- 사실 칸과 비밀


async def test_사실_칸에는_원천마다_정해_둔_칸과_동기화_기록이_든다() -> None:
    record = _record(SyncRecordStatus.SUCCEEDED)

    _, document, _, _ = await _run([_snapshot("docs", record)])

    fact = document["sources"]
    assert isinstance(fact, list)
    item = fact[0]
    assert isinstance(item, dict)
    assert list(item) == [
        "name",
        "kind",
        "connector",
        "schedule",
        "next_run_at",
        "paused",
        "exclude_pattern_count",
        "sync_records",
    ]
    assert item["exclude_pattern_count"] == 1
    records = item["sync_records"]
    assert isinstance(records, list)
    assert len(records) == 1


async def test_원천의_설정과_제외_패턴의_글과_기록의_options는_묶음_어디에도_싣지_않는다() -> None:
    failed = replace(
        _record(SyncRecordStatus.FAILED, failure_code="source_unreadable"),
        options={"reread": MARKER, "token": MARKER},
    )
    folder = FakeFolder()
    sources = FakeSources([_snapshot("docs", failed)])

    created = await create_diag_bundle(
        _deps(sources, FakeConnections(), folder=folder), DiagBundleVia.COMMAND
    )

    text = next(iter(folder.files.values())).decode("utf-8")
    assert MARKER not in text
    assert MARKER not in repr(created.checks)
