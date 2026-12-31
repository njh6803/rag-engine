"""진단 묶음을 짓는 유스케이스(diag-bundle 티켓 05, 명세 "묶음 파일", "점검의 한도", "예외의 글을
묶음에 싣지 않는다", "단위 시험").

닿아 보는 포트, 모양 번호를 읽는 포트, 주소를 읽는 포트, 묶음 폴더의 포트에 가짜를 끼우고 작은
한도를 인자로 넣는다. 20초나 300초를 실제로 기다리지 않는다. 시계는 `created_at`을 짓는 데만 쓰이고
기다림은 시계를 보지 않는다.
"""

import asyncio
import dataclasses
import inspect
import json
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import pytest
from tests.records import make_index_version, make_knowledge_base
from tests.support.diag_activity import FakeActivity
from tests.support.diag_search_copy import ProbedSearchCopy
from tests.support.diag_source_fakes import FakeConnections, FakeSources

from rag_engine.app.admin_knowledge_bases import KnowledgeBaseReport
from rag_engine.app.create_diag_bundle import (
    CheckFailure,
    CreateDiagBundleDeps,
    DiagBundleCreated,
    DiagBundleNotWrittenError,
    create_diag_bundle,
)
from rag_engine.domain.diag_bundles import (
    DiagBundleAbandonedError,
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagBundleVia,
    DiagBundleWritten,
    DiagFolderError,
)
from rag_engine.domain.diag_checks import (
    COMMAND_TOTAL_LIMIT_SECONDS,
    DATABASE_READ_LIMIT_SECONDS,
    SCREEN_TOTAL_LIMIT_SECONDS,
    CheckName,
    CheckResult,
    CheckStatus,
    ResultCode,
    table_read_block,
    total_limit_seconds,
)
from rag_engine.domain.diag_settings import SettingsReport
from rag_engine.domain.entities import IndexVersionStatus, JsonValue, ReindexReason
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

NOW = datetime(2026, 12, 16, 5, 0, 0, tzinfo=UTC)
RELEASE = ["rag-engine 0.1.0", "검색 도구의 형식 1.0.0", "색인 형식의 스키마 3"]
DATABASE_URL = "postgresql+psycopg://rag:SECRET-PASSWORD@postgres:5432/ragdb"
MARKER = "표지-ZXQ-비밀"
# 점검의 차례(명세 "점검과 결과 코드"의 `checks`).
ALL_CHECKS = [
    CheckName.DATABASE,
    CheckName.MIGRATION,
    CheckName.QDRANT,
    CheckName.INDEX,
    CheckName.EMBEDDING,
    CheckName.RERANKER,
    CheckName.SOURCES,
    CheckName.ADMIN_PAGE,
]

type Behavior = Callable[[], Awaitable[ReachResult]]


def _reached() -> ReachResult:
    return ReachResult(reason=None, host="postgres", port=5432)


def _unreachable(reason: UnreachableReason) -> ReachResult:
    return ReachResult(reason=reason, host="postgres", port=5432)


class FakeReach:
    """닿아 보는 포트의 가짜. 데이터베이스에 닿아 본 호출의 인자를 적어 두고 정해 둔 동작을 한다."""

    def __init__(
        self,
        behavior: Behavior | None = None,
        http_outcomes: dict[str, ReachResult] | None = None,
    ) -> None:
        self.calls: list[tuple[str, float]] = []
        self.http_calls: list[tuple[str, float]] = []
        self._behavior = behavior or self._reach_at_once
        self._http_outcomes = http_outcomes or {}

    @staticmethod
    async def _reach_at_once() -> ReachResult:
        return _reached()

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        """주소마다 정해 둔 결과를 낸다. 정해 두지 않은 주소는 200으로 닿는다."""
        self.http_calls.append((url, limit))
        parts = urlsplit(url)
        return self._http_outcomes.get(url) or ReachResult(
            None, parts.hostname or "", parts.port or 80, 200
        )

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        self.calls.append((database_url, limit))
        return await self._behavior()


class FakeFolder:
    """묶음 폴더의 가짜. 쓴 내용을 메모리에 둔다. `render`가 이름이 겹쳐 여러 번 불리는 경우를
    흉내 낼 수 있게 시각을 여럿 넘길 수 있다."""

    def __init__(
        self,
        *,
        delays: int = 0,
        write_error: DiagFolderError | None = None,
        cleanup_error: DiagFolderError | None = None,
        removed: tuple[str, ...] = (),
        gate: tuple[threading.Event, threading.Event] | None = None,
    ) -> None:
        self.events: list[str] = []
        self.finished = threading.Event()
        self._gate = gate
        self.files: dict[str, bytes] = {}
        self._delays = delays
        self._write_error = write_error
        self._cleanup_error = cleanup_error
        self._removed = removed

    def check_writable(self) -> None:
        self.events.append("check_writable")

    def scan(self) -> list[DiagBundleEntry]:
        raise NotImplementedError

    def write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None = None,
    ) -> DiagBundleWritten:
        try:
            return self._write(created_at, via, render, abandoned)
        finally:
            self.finished.set()

    def _write(
        self,
        created_at: datetime,
        via: DiagBundleVia,
        render: Callable[[datetime], bytes],
        abandoned: Callable[[], bool] | None,
    ) -> DiagBundleWritten:
        self.events.append("write")
        if self._gate is not None:
            # 쓰는 중에 멈춰 선다. 시험이 그 사이에 부르는 쪽을 끊을 수 있다.
            entered, release = self._gate
            entered.set()
            release.wait(5)
        if abandoned is not None and abandoned():
            self.events.append("abandoned")
            raise DiagBundleAbandonedError("끊어서 그만두었다")
        if self._write_error is not None:
            raise self._write_error
        # 이름이 겹쳐 시각을 늦출 때마다 `render`는 늦춘 시각으로 다시 불린다.
        final = DiagBundleName.at(created_at, via).delayed(self._delays)
        content = b""
        for delay in range(self._delays + 1):
            content = render(DiagBundleName.at(created_at, via).delayed(delay).created_at)
        self.files[final.text] = content
        return DiagBundleWritten(final)

    def read(self, name: DiagBundleName) -> bytes:
        raise DiagBundleNotFoundError("없다")

    def delete(self, name: DiagBundleName) -> None:
        raise NotImplementedError

    def remove_stale_partials(self) -> tuple[str, ...]:
        self.events.append("remove_stale_partials")
        if self._cleanup_error is not None:
            raise self._cleanup_error
        return self._removed


CHAIN = ["aa11", "bb22", "cc33"]

type RevisionBehavior = Callable[[], Awaitable[str | None]]


class FakeSchema:
    """데이터베이스에 적힌 모양 번호를 읽는 포트의 가짜. 읽은 횟수를 세고 정해 둔 동작을 한다."""

    def __init__(self, revision: str | None = "cc33", behavior: RevisionBehavior | None = None):
        self.reads = 0
        self.cancelled = 0
        self._revision = revision
        self._behavior = behavior

    async def read_schema_revision(self) -> str | None:
        self.reads += 1
        if self._behavior is None:
            return self._revision
        try:
            return await self._behavior()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise


def _report(
    name: str = "default", *, documents: int = 3, reasons: Sequence[ReindexReason] = ()
) -> KnowledgeBaseReport:
    """현재 버전이 있는 지식베이스의 보고 하나. `reasons`가 있으면 그 까닭으로 재색인이 필요하다."""
    knowledge_base = make_knowledge_base(name)
    current = make_index_version(knowledge_base, IndexVersionStatus.CURRENT)
    return KnowledgeBaseReport(
        knowledge_base=knowledge_base,
        document_count=documents,
        current=current,
        building=None,
        reindex_needed=bool(reasons),
        reindex_reasons=tuple(reasons),
        chunk_count=7,
        numbers={current.id: 1},
    )


type ReportsBehavior = Callable[[], Awaitable[Sequence[KnowledgeBaseReport]]]


class FakeReports:
    """지식베이스 보고를 읽는 일의 가짜. 읽은 횟수를 세고 정해 둔 동작을 한다."""

    def __init__(
        self,
        reports: Sequence[KnowledgeBaseReport] | None = None,
        behavior: ReportsBehavior | None = None,
    ) -> None:
        self.reads = 0
        self.cancelled = 0
        self._reports = [_report()] if reports is None else list(reports)
        self._behavior = behavior

    async def __call__(self) -> Sequence[KnowledgeBaseReport]:
        self.reads += 1
        if self._behavior is None:
            return self._reports
        try:
            return await self._behavior()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise


class FakeAddresses:
    """임베딩 서버와 리랭커의 주소를 읽는 포트의 가짜. 읽은 횟수를 세고 정해 둔 동작을 한다."""

    def __init__(
        self,
        embedding: list[str] | None = None,
        reranker: list[str] | None = None,
        behavior: Callable[[], Awaitable[list[str]]] | None = None,
    ) -> None:
        self.reads = 0
        self.cancelled = 0
        self._embedding = ["http://embedding:80"] if embedding is None else embedding
        self._reranker = [] if reranker is None else reranker
        self._behavior = behavior

    async def _read(self, addresses: list[str]) -> list[str]:
        self.reads += 1
        if self._behavior is None:
            return list(addresses)
        try:
            return await self._behavior()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise

    async def read_embedding_addresses(self) -> list[str]:
        return await self._read(self._embedding)

    async def read_reranker_addresses(self) -> list[str]:
        return await self._read(self._reranker)


def _deps(
    reach: FakeReach,
    folder: FakeFolder,
    schema: FakeSchema | None = None,
    reports: FakeReports | None = None,
    addresses: FakeAddresses | None = None,
    *,
    default_embedding_url: str | None = None,
    default_reranker_url: str | None = None,
    admin_page_url: str | None = None,
) -> CreateDiagBundleDeps:
    return CreateDiagBundleDeps(
        reach=reach,
        folder=folder,
        schema=schema or FakeSchema(),
        activity=FakeActivity(),
        sources=FakeSources(),
        connectors=FakeConnections(),
        knowledge_base_reports=reports or FakeReports(),
        search_copy=ProbedSearchCopy(),
        migration_chain=CHAIN,
        addresses=addresses or FakeAddresses(),
        database_url=DATABASE_URL,
        default_embedding_url=default_embedding_url,
        default_reranker_url=default_reranker_url,
        admin_page_url=admin_page_url,
        settings=SettingsReport(values=(), withheld=()),
        release=RELEASE,
        clock=lambda: NOW,
    )


def _document(folder: FakeFolder) -> dict[str, JsonValue]:
    """폴더에 쓰인 묶음 하나를 JSON으로 읽는다."""
    assert len(folder.files) == 1
    loaded: JsonValue = json.loads(next(iter(folder.files.values())).decode("utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _checks(document: dict[str, JsonValue]) -> list[dict[str, JsonValue]]:
    checks = document["checks"]
    assert isinstance(checks, list)
    result: list[dict[str, JsonValue]] = []
    for check in checks:
        assert isinstance(check, dict)
        result.append(check)
    return result


async def _never() -> ReachResult:
    await asyncio.Event().wait()
    raise AssertionError("끝나지 않는 가짜가 끝났다")


# ---------------------------------------------------------------- 묶음의 모양


async def test_데이터베이스에_닿으면_정상_점검과_릴리스가_든_묶음을_쓴다() -> None:
    reach = FakeReach()
    folder = FakeFolder()

    created = await create_diag_bundle(_deps(reach, folder), DiagBundleVia.COMMAND)

    document = _document(folder)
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
    assert document["format"] == 1
    assert document["created_at"] == "2026-12-16T05:00:00Z"
    assert document["created_via"] == "command"
    assert document["release"] == RELEASE
    assert _checks(document) == [
        {
            "name": "database",
            "status": "ok",
            "code": "ok",
            "message": "정상입니다.",
            "details": {"host": "postgres", "port": 5432, "stage": None},
        },
        {
            "name": "migration",
            "status": "ok",
            "code": "ok",
            "message": "정상입니다.",
            "details": {"applied": "cc33", "expected": "cc33"},
        },
        {
            "name": "qdrant",
            "status": "ok",
            "code": "ok",
            "message": "정상입니다.",
            "details": {"host": "qdrant", "port": 6333, "stage": None, "version": "1.20.0"},
        },
        {
            "name": "index",
            "status": "ok",
            "code": "ok",
            "message": "정상입니다.",
            "details": {"knowledge_bases": [{"name": "default", "code": "ok"}]},
        },
        {
            "name": "embedding",
            "status": "ok",
            "code": "ok",
            "message": "정상입니다.",
            "details": {
                "addresses": [
                    {
                        "host": "embedding",
                        "port": 80,
                        "stage": None,
                        "http_status": 200,
                        "address_from": "knowledge_base",
                    }
                ]
            },
        },
        {
            "name": "reranker",
            "status": "unused",
            "code": "unused",
            "message": "리랭커는 쓰지 않습니다.",
            "details": {},
        },
        {
            "name": "sources",
            "status": "ok",
            "code": "ok",
            "message": "정상입니다.",
            "details": {"checked": 0, "problems": 0, "unchecked": 0, "sources": []},
        },
        {
            "name": "admin_page",
            "status": "unchecked",
            "code": "not_configured",
            "message": (
                "설정에 관리자 페이지의 주소(RAG_ADMIN_PAGE_URL)가 없어 확인하지 못했습니다."
            ),
            "details": {},
        },
    ]
    assert document["sources"] == []
    assert created.written.name == DiagBundleName.at(NOW, DiagBundleVia.COMMAND)
    assert list(folder.files) == ["rag-engine-diag-20261216T050000Z-command.json"]


async def test_점검_하나의_칸은_정해_둔_차례다() -> None:
    folder = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.SCREEN)

    check = _checks(_document(folder))[0]
    assert list(check) == ["name", "status", "code", "message", "details"]


async def test_닿는_데이터베이스_주소를_설정에서_받은_그대로_한도와_함께_넘긴다() -> None:
    reach = FakeReach()

    await create_diag_bundle(
        _deps(reach, FakeFolder()), DiagBundleVia.COMMAND, check_limit=1.5, total_limit=30.0
    )

    assert reach.calls == [(DATABASE_URL, 1.5)]


async def test_점검마다의_한도의_기본값은_5초다() -> None:
    reach = FakeReach()

    await create_diag_bundle(_deps(reach, FakeFolder()), DiagBundleVia.COMMAND)

    assert reach.calls == [(DATABASE_URL, 5.0)]


def test_생성_전체의_한도는_화면이_20초_명령이_300초다() -> None:
    assert total_limit_seconds(DiagBundleVia.SCREEN) == SCREEN_TOTAL_LIMIT_SECONDS == 20.0
    assert total_limit_seconds(DiagBundleVia.COMMAND) == COMMAND_TOTAL_LIMIT_SECONDS == 300.0


# ---------------------------------------------------------------- 닿지 못한 갈래


@pytest.mark.parametrize(
    ("reason", "word"),
    [
        (UnreachableReason.NAME_NOT_FOUND, "이름을 찾지 못함"),
        (UnreachableReason.REFUSED, "연결 거부"),
        (UnreachableReason.TIMEOUT, "시간 초과"),
        (UnreachableReason.OTHER, "그 밖의 오류"),
    ],
)
async def test_데이터베이스에_닿지_못해도_묶음을_쓰고_갈래의_말을_문장에_든다(
    reason: UnreachableReason, word: str
) -> None:
    async def behave() -> ReachResult:
        return _unreachable(reason)

    folder = FakeFolder()

    created = await create_diag_bundle(_deps(FakeReach(behave), folder), DiagBundleVia.COMMAND)

    check = _checks(_document(folder))[0]
    assert check["status"] == "problem"
    assert check["code"] == "database_unreachable"
    assert check["message"] == (
        f"데이터베이스(postgres:5432)에 연결하지 못했습니다({word})."
        " `docker compose ps`로 postgres 컨테이너가 떠 있는지 보세요."
    )
    assert check["details"] == {"host": "postgres", "port": 5432, "stage": reason.value}
    assert created.checks[0].status is CheckStatus.PROBLEM


async def test_접속을_거절당하면_다른_문장이다() -> None:
    async def behave() -> ReachResult:
        return _unreachable(UnreachableReason.REJECTED)

    folder = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(behave), folder), DiagBundleVia.COMMAND)

    check = _checks(_document(folder))[0]
    assert check["code"] == "database_unreachable"
    message = check["message"]
    assert isinstance(message, str)
    assert message.startswith("데이터베이스(postgres:5432)가 접속을 받지 않았습니다(접속 거절).")
    assert check["details"] == {"host": "postgres", "port": 5432, "stage": "rejected"}


async def test_묶음에_주소의_사용자_이름과_비밀번호와_데이터베이스_이름을_싣지_않는다() -> None:
    folder = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)

    text = next(iter(folder.files.values())).decode("utf-8")
    assert "SECRET-PASSWORD" not in text
    assert "ragdb" not in text
    assert "rag:" not in text


# ---------------------------------------------------------------- 생성 전체의 한도


@pytest.mark.parametrize(
    ("via", "seconds"),
    [(DiagBundleVia.SCREEN, 20), (DiagBundleVia.COMMAND, 300)],
)
async def test_생성_전체의_한도가_지나면_끝내지_못한_점검을_timed_out으로_적고_묶음을_쓴다(
    via: DiagBundleVia, seconds: int
) -> None:
    folder = FakeFolder()
    started = time.monotonic()

    created = await create_diag_bundle(
        _deps(FakeReach(_never), folder), via, total_limit=0.05, check_limit=30.0
    )

    assert time.monotonic() - started < 2.0  # 끝나지 않는 호출을 기다리지 않는다
    check = _checks(_document(folder))[0]
    assert check["status"] == "unchecked"
    assert check["code"] == "timed_out"
    message = check["message"]
    assert isinstance(message, str)
    assert message.startswith(f"정해 둔 시간({seconds}초) 안에 끝나지 않아")
    assert check["details"] == {}
    assert created.checks[0].code is ResultCode.TIMED_OUT


async def test_한도가_지난_뒤_늦게_끝난_호출의_결과는_쓰이지_않는다() -> None:
    finished = asyncio.Event()

    async def stubborn() -> ReachResult:
        # 취소를 받아도 버티다 늦게 끝나는 호출이다. 버려둔 호출은 결과를 낼 곳이 없다.
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            await asyncio.sleep(0.2)
        finished.set()
        return _reached()

    folder = FakeFolder()

    await create_diag_bundle(
        _deps(FakeReach(stubborn), folder), DiagBundleVia.COMMAND, total_limit=0.05
    )
    written = dict(folder.files)
    await asyncio.wait_for(finished.wait(), timeout=5)
    await asyncio.sleep(0)

    check = _checks(_document(folder))[0]
    assert check["code"] == "timed_out"
    assert folder.files == written  # 늦게 끝난 결과로 다시 쓰지 않았다


async def test_한도가_지나면_취소할_수_있는_호출은_취소한다() -> None:
    cancelled = asyncio.Event()

    async def hang() -> ReachResult:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    await create_diag_bundle(
        _deps(FakeReach(hang), FakeFolder()), DiagBundleVia.COMMAND, total_limit=0.05
    )

    await asyncio.wait_for(cancelled.wait(), timeout=5)


async def test_한도_안에_끝난_점검의_결과는_그대로_쓴다() -> None:
    async def quick() -> ReachResult:
        await asyncio.sleep(0.01)
        return _reached()

    folder = FakeFolder()

    await create_diag_bundle(
        _deps(FakeReach(quick), folder), DiagBundleVia.COMMAND, total_limit=5.0
    )

    assert _checks(_document(folder))[0]["code"] == "ok"


# ---------------------------------------------------------------- 예상하지 못한 오류


async def test_예상하지_못한_오류는_internal_error이고_예외의_글을_어디에도_싣지_않는다() -> None:
    async def explode() -> ReachResult:
        raise RuntimeError(f"접속 실패 {MARKER} {DATABASE_URL}")

    folder = FakeFolder()

    created = await create_diag_bundle(_deps(FakeReach(explode), folder), DiagBundleVia.COMMAND)

    check = _checks(_document(folder))[0]
    assert check["status"] == "unchecked"
    assert check["code"] == "internal_error"
    assert check["message"] == (
        "점검하다 예상하지 못한 오류가 나 확인하지 못했습니다."
        " `docker compose logs --tail 200 server`를 보세요."
    )
    everything = repr(created) + next(iter(folder.files.values())).decode("utf-8")
    assert MARKER not in everything
    assert "SECRET-PASSWORD" not in everything
    assert [(failure.name, failure.error_class) for failure in created.failures] == [
        (CheckName.DATABASE, "RuntimeError")
    ]


# ---------------------------------------------------------------- 바이트


async def test_시각을_고정하면_같은_입력에서_같은_바이트가_나온다() -> None:
    first = FakeFolder()
    second = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(), first), DiagBundleVia.COMMAND)
    await create_diag_bundle(_deps(FakeReach(), second), DiagBundleVia.COMMAND)

    assert first.files == second.files


async def test_한글은_u_꼴이_아니라_글자_그대로_쓰고_두_칸_들여쓴다() -> None:
    folder = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)

    content = next(iter(folder.files.values()))
    text = content.decode("utf-8")
    assert "정상입니다." in text, f"글자 그대로 쓰지 않았다: {text[:1500]!r}"
    assert "\\u" not in text
    assert text.startswith('{\n  "format": 1,\n  "created_at"')
    assert text.endswith("}\n")


async def test_이름이_겹쳐_시각이_늦춰지면_묶음_안의_시각도_늦춘_값이다() -> None:
    folder = FakeFolder(delays=2)

    created = await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.SCREEN)

    document = _document(folder)
    assert document["created_at"] == "2026-12-16T05:00:02Z"
    assert created.written.name.created_at == NOW + timedelta(seconds=2)
    assert created.size_bytes == len(next(iter(folder.files.values())))


# ---------------------------------------------------------------- 폴더 다루기


async def test_생성이_시작할_때_낡은_임시_파일을_먼저_치운다() -> None:
    folder = FakeFolder(removed=("rag-engine-diag-20261201T000000Z-screen.json.partial",))

    created = await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)

    assert folder.events == ["remove_stale_partials", "write"]
    assert created.removed_partials == ("rag-engine-diag-20261201T000000Z-screen.json.partial",)


async def test_낡은_임시_파일을_치우지_못해도_묶음은_쓴다() -> None:
    folder = FakeFolder(cleanup_error=DiagFolderError("훑지 못했다"))

    created = await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)

    assert folder.events == ["remove_stale_partials", "write"]
    assert created.partial_cleanup_failed is True
    assert len(folder.files) == 1


async def test_쓰지_못하면_폴더_오류가_올라오고_점검_결과를_싣는다() -> None:
    partial = "rag-engine-diag-20261201T000000Z-screen.json.partial"
    folder = FakeFolder(
        write_error=DiagFolderError("진단 묶음 폴더에 쓰지 못했다"), removed=(partial,)
    )

    with pytest.raises(DiagBundleNotWrittenError) as caught:
        await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)

    error = caught.value
    assert isinstance(error, DiagFolderError), (
        "부르는 쪽의 `except DiagFolderError`가 그대로 받는다"
    )
    assert [(check.name, check.code) for check in error.checks] == [
        (CheckName.DATABASE, ResultCode.OK),
        (CheckName.MIGRATION, ResultCode.OK),
        (CheckName.QDRANT, ResultCode.OK),
        (CheckName.INDEX, ResultCode.OK),
        (CheckName.EMBEDDING, ResultCode.OK),
        (CheckName.RERANKER, ResultCode.UNUSED),
        (CheckName.SOURCES, ResultCode.OK),
        (CheckName.ADMIN_PAGE, ResultCode.NOT_CONFIGURED),
    ]
    assert error.failures == ()
    assert error.removed_partials == (partial,)
    assert error.partial_cleanup_failed is False


async def test_쓰지_못한_오류에도_예상하지_못한_오류와_치우지_못한_일이_실린다() -> None:
    folder = FakeFolder(
        write_error=DiagFolderError("진단 묶음 폴더에 쓰지 못했다"),
        cleanup_error=DiagFolderError("훑지 못했다"),
    )

    async def explode() -> ReachResult:
        raise RuntimeError(MARKER)

    with pytest.raises(DiagBundleNotWrittenError) as caught:
        await create_diag_bundle(_deps(FakeReach(explode), folder), DiagBundleVia.COMMAND)

    error = caught.value
    assert error.partial_cleanup_failed is True
    assert [(failure.name, failure.error_class) for failure in error.failures] == [
        (CheckName.DATABASE, "RuntimeError")
    ]
    # 데이터베이스 점검이 터지면 마이그레이션, 색인, 원천 폴더 점검은 읽지 않고 막힌 것으로 낸다
    # (티켓 06, 07, 09). 임베딩과 리랭커는 주소를 읽지 못해도 설정의 주소로 물러서고, 설정에
    # 없으면 설정되지 않음과 쓰지 않음으로 낸다(티켓 08). Qdrant 연결 점검은 데이터베이스를 읽지
    # 않고 물어서 아는 것까지 본다(qdrant-search 티켓 23).
    assert [check.code for check in error.checks] == [
        ResultCode.INTERNAL_ERROR,
        ResultCode.BLOCKED_BY_DATABASE,
        ResultCode.OK,
        ResultCode.BLOCKED_BY_DATABASE,
        ResultCode.NOT_CONFIGURED,
        ResultCode.UNUSED,
        ResultCode.BLOCKED_BY_DATABASE,
        ResultCode.NOT_CONFIGURED,
    ]
    assert MARKER not in str(error), "예외의 글을 옮기지 않는다"


async def test_점검을_하다_끊기면_아무것도_쓰지_않는다() -> None:
    folder = FakeFolder()
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def hang() -> ReachResult:
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    task = asyncio.create_task(
        create_diag_bundle(_deps(FakeReach(hang), folder), DiagBundleVia.COMMAND)
    )
    await asyncio.wait_for(started.wait(), timeout=5)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    await asyncio.wait_for(cancelled.wait(), timeout=5)  # 돌던 점검도 함께 취소한다
    assert "write" not in folder.events
    assert folder.files == {}


async def test_쓰는_도중에_끊기면_이름을_걸기_전에_그만두고_묶음을_남기지_않는다() -> None:
    entered = threading.Event()
    release = threading.Event()
    folder = FakeFolder(gate=(entered, release))
    task = asyncio.create_task(
        create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)
    )
    await asyncio.to_thread(entered.wait, 5)  # 쓰는 스레드가 들어섰다

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    release.set()
    await asyncio.to_thread(folder.finished.wait, 5)

    assert folder.events[-1] == "abandoned"
    assert folder.files == {}


async def test_끊기지_않으면_쓰는_스레드에_그만두라고_알리지_않는다() -> None:
    entered = threading.Event()
    release = threading.Event()
    release.set()
    folder = FakeFolder(gate=(entered, release))

    await create_diag_bundle(_deps(FakeReach(), folder), DiagBundleVia.COMMAND)

    assert "abandoned" not in folder.events
    assert len(folder.files) == 1


async def test_돌려주는_값에_점검의_결과와_크기가_든다() -> None:
    folder = FakeFolder()

    created: DiagBundleCreated = await create_diag_bundle(
        _deps(FakeReach(), folder), DiagBundleVia.COMMAND
    )

    assert [check.name for check in created.checks] == ALL_CHECKS
    assert created.size_bytes == len(next(iter(folder.files.values())))
    assert created.failures == ()
    assert created.partial_cleanup_failed is False
    assert created.removed_partials == ()


async def test_주소를_읽는_쪽이_비밀번호_뒷부분을_호스트로_내도_묶음에_싣지_않는다() -> None:
    async def leaked() -> ReachResult:
        return ReachResult(reason=UnreachableReason.NAME_NOT_FOUND, host="ss@db", port=5432)

    folder = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(leaked), folder), DiagBundleVia.COMMAND)

    check = _checks(_document(folder))[0]
    assert check["details"] == {"host": "", "port": 0, "stage": "name_not_found"}
    assert "ss@db" not in next(iter(folder.files.values())).decode()


@pytest.mark.parametrize("tail", ["/x@db/rag", "?x@db/rag", "#x@db"])
async def test_비밀번호_안의_구분자가_뒷부분을_멀쩡한_호스트로_만들어도_묶음에_싣지_않는다(
    tail: str,
) -> None:
    # `rag:pa@ss/x@db`는 주소를 읽는 쪽이 호스트 `ss`로 읽는다. 글자만 보는 거르기로는 못 거른다.
    async def leaked() -> ReachResult:
        return ReachResult(reason=UnreachableReason.NAME_NOT_FOUND, host="ss", port=5432)

    folder = FakeFolder()
    deps = dataclasses.replace(
        _deps(FakeReach(leaked), folder), database_url=f"postgresql+psycopg://rag:pa@ss{tail}"
    )

    created = await create_diag_bundle(deps, DiagBundleVia.COMMAND)

    check = _checks(_document(folder))[0]
    assert check["details"] == {"host": "", "port": 0, "stage": "name_not_found"}
    assert "(ss:" not in created.checks[0].message


async def test_호스트를_싣지_못하는_주소는_비밀번호에서_읽힌_포트도_싣지_않는다() -> None:
    # `rag:pa@ss:6543/x@db:5432/rag`의 비밀번호는 `pa@ss:6543/x`다. 읽는 쪽은 호스트 `ss`와
    # 포트 `6543`으로 읽는다.
    async def leaked() -> ReachResult:
        return ReachResult(reason=UnreachableReason.REFUSED, host="ss", port=6543)

    folder = FakeFolder()
    deps = dataclasses.replace(
        _deps(FakeReach(leaked), folder),
        database_url="postgresql+psycopg://rag:pa@ss:6543/x@db:5432/rag",
    )

    await create_diag_bundle(deps, DiagBundleVia.COMMAND)

    check = _checks(_document(folder))[0]
    assert check["details"] == {"host": "", "port": 0, "stage": "refused"}
    assert "6543" not in next(iter(folder.files.values())).decode()


# ---------------------------------------------------------------- 마이그레이션 점검(티켓 06)


def _migration(created: DiagBundleCreated) -> CheckResult:
    assert [check.name for check in created.checks] == ALL_CHECKS
    return created.checks[1]


@pytest.mark.parametrize(
    ("revision", "code", "applied", "sentence_start"),
    [
        (
            None,
            ResultCode.MIGRATION_NOT_RUN,
            None,
            "데이터베이스에 마이그레이션이 적용되지 않았습니다.",
        ),
        ("aa11", ResultCode.MIGRATION_BEHIND, "aa11", "데이터베이스가 이 릴리스가 기대하는 것보다"),
        ("zz99", ResultCode.MIGRATION_UNKNOWN, "zz99", "데이터베이스에 이 릴리스가 모르는"),
    ],
)
async def test_모양_번호가_사슬의_끝이_아니면_문제로_적고_번호를_싣는다(
    revision: str | None, code: ResultCode, applied: str | None, sentence_start: str
) -> None:
    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, FakeSchema(revision)), DiagBundleVia.COMMAND
    )

    migration = _migration(created)
    assert migration.status is CheckStatus.PROBLEM
    assert migration.code is code
    assert migration.message.startswith(sentence_start)
    assert migration.details == {"applied": applied, "expected": "cc33"}
    assert _checks(_document(folder))[1]["details"] == {"applied": applied, "expected": "cc33"}


async def test_번호가_모르는_번호여도_문장에_든_값은_모양_번호와_안내뿐이다() -> None:
    created = await create_diag_bundle(
        _deps(FakeReach(), FakeFolder(), FakeSchema("zz99")), DiagBundleVia.COMMAND
    )

    assert _migration(created).message == (
        "데이터베이스에 이 릴리스가 모르는 마이그레이션(zz99)이 적용돼 있습니다."
        " 더 새 릴리스가 쓰던 데이터베이스에 옛 릴리스를 띄웠을 수 있습니다."
        " 설치 안내의 '되돌리기'를 보세요."
    )


async def test_데이터베이스_연결이_문제이면_마이그레이션은_읽지_않고_막힌_것으로_적는다() -> None:
    schema = FakeSchema()
    folder = FakeFolder()

    async def refused() -> ReachResult:
        return _unreachable(UnreachableReason.REFUSED)

    created = await create_diag_bundle(
        _deps(FakeReach(refused), folder, schema), DiagBundleVia.COMMAND
    )

    migration = _migration(created)
    assert schema.reads == 0, f"연결이 문제인데 모양 번호를 읽은 횟수: {schema.reads}"
    assert migration.status is CheckStatus.UNCHECKED
    assert migration.code is ResultCode.BLOCKED_BY_DATABASE
    assert migration.message == "데이터베이스에 연결하지 못해 확인하지 못했습니다."
    assert migration.details == {}
    assert table_read_block(created.checks[0], migration) is ResultCode.BLOCKED_BY_DATABASE


async def test_데이터베이스_연결을_확인하지_못해도_마이그레이션은_막힌_것이다() -> None:
    schema = FakeSchema()

    async def broken() -> ReachResult:
        raise RuntimeError(MARKER)

    created = await create_diag_bundle(
        _deps(FakeReach(broken), FakeFolder(), schema), DiagBundleVia.COMMAND
    )

    assert created.checks[0].code is ResultCode.INTERNAL_ERROR
    assert _migration(created).code is ResultCode.BLOCKED_BY_DATABASE
    assert schema.reads == 0


async def test_데이터베이스_연결이_정상일_때만_모양_번호를_한_번_읽는다() -> None:
    schema = FakeSchema()

    await create_diag_bundle(_deps(FakeReach(), FakeFolder(), schema), DiagBundleVia.COMMAND)

    assert schema.reads == 1


async def test_데이터베이스_연결_점검이_끝난_뒤에_마이그레이션을_읽는다() -> None:
    events: list[str] = []

    async def slow_reach() -> ReachResult:
        await asyncio.sleep(0.05)
        events.append("연결 점검 끝")
        return _reached()

    async def read() -> str | None:
        events.append("모양 번호 읽기")
        return "cc33"

    await create_diag_bundle(
        _deps(FakeReach(slow_reach), FakeFolder(), FakeSchema(behavior=read)),
        DiagBundleVia.COMMAND,
    )

    assert events == ["연결 점검 끝", "모양 번호 읽기"]


async def test_마이그레이션이_문제이면_제품의_표를_읽지_않는_판정이_나온다() -> None:
    created = await create_diag_bundle(
        _deps(FakeReach(), FakeFolder(), FakeSchema(None)), DiagBundleVia.COMMAND
    )

    assert table_read_block(created.checks[0], _migration(created)) is (
        ResultCode.BLOCKED_BY_MIGRATION
    )


async def test_마이그레이션이_정상이면_제품의_표를_읽어도_된다() -> None:
    created = await create_diag_bundle(_deps(FakeReach(), FakeFolder()), DiagBundleVia.COMMAND)

    assert table_read_block(created.checks[0], _migration(created)) is None


# ---------------------------------------------------------------- 데이터베이스를 읽는 일의 한도


async def _never_read() -> str | None:
    await asyncio.Event().wait()
    raise AssertionError("끝나지 않는 가짜가 끝났다")


async def test_읽기가_한도를_넘기면_그_점검만_timed_out이고_나머지는_끝까지_돈다() -> None:
    schema = FakeSchema(behavior=_never_read)
    folder = FakeFolder()
    started = time.monotonic()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, schema), DiagBundleVia.COMMAND, read_limit=0.05
    )

    assert time.monotonic() - started < 3.0  # 끝나지 않는 읽기를 기다리지 않는다
    assert created.checks[0].code is ResultCode.OK  # 데이터베이스 연결 점검은 그대로 정상이다
    migration = _migration(created)
    assert migration.status is CheckStatus.UNCHECKED
    assert migration.code is ResultCode.TIMED_OUT
    assert migration.message == (
        "데이터베이스가 5초 안에 답하지 않아 확인하지 못했습니다."
        " `docker compose logs --tail 200 postgres`를 보세요."
    )
    assert migration.details == {}
    assert len(folder.files) == 1  # 묶음은 그래도 쓴다
    assert table_read_block(created.checks[0], migration) is ResultCode.BLOCKED_BY_MIGRATION


async def test_한도를_넘긴_읽기는_취소해서_쥐고_있던_것을_돌려주게_한다() -> None:
    schema = FakeSchema(behavior=_never_read)

    await create_diag_bundle(
        _deps(FakeReach(), FakeFolder(), schema), DiagBundleVia.COMMAND, read_limit=0.05
    )

    assert schema.cancelled == 1


async def test_읽기의_한도는_점검마다의_한도와_따로_받는다() -> None:
    reach = FakeReach()

    await create_diag_bundle(
        _deps(reach, FakeFolder()), DiagBundleVia.COMMAND, check_limit=1.5, read_limit=0.05
    )

    assert reach.calls == [(DATABASE_URL, 1.5)]


def test_읽기_한도의_기본값은_5초다() -> None:
    default = inspect.signature(create_diag_bundle).parameters["read_limit"].default

    assert default == DATABASE_READ_LIMIT_SECONDS == 5.0


async def test_읽기가_예상하지_못한_오류를_내면_internal_error이고_예외의_글을_싣지_않는다() -> (
    None
):
    async def broken() -> str | None:
        raise RuntimeError(MARKER)

    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, FakeSchema(behavior=broken)), DiagBundleVia.COMMAND
    )

    migration = _migration(created)
    assert migration.status is CheckStatus.UNCHECKED
    assert migration.code is ResultCode.INTERNAL_ERROR
    assert created.failures == (CheckFailure(CheckName.MIGRATION, "RuntimeError"),)
    assert MARKER not in next(iter(folder.files.values())).decode("utf-8")
    assert table_read_block(created.checks[0], migration) is ResultCode.BLOCKED_BY_MIGRATION


async def test_생성_전체의_한도가_먼저_차면_데이터베이스를_기다리는_여섯_점검만_timed_out이다() -> (
    None
):
    schema = FakeSchema()

    created = await create_diag_bundle(
        _deps(FakeReach(_never), FakeFolder(), schema, admin_page_url="http://admin:3000"),
        DiagBundleVia.SCREEN,
        total_limit=0.05,
        check_limit=30.0,
    )

    # 관리자 페이지 점검은 데이터베이스를 기다리지 않아 한도 안에 끝난다(티켓 11).
    assert [check.code for check in created.checks] == [*[ResultCode.TIMED_OUT] * 7, ResultCode.OK]
    # 끝내지 못한 일곱은 모두 생성 전체의 한도 문장이다.
    assert {check.message for check in created.checks[:7]} == {created.checks[0].message}
    assert schema.reads == 0


async def test_읽는_중에_생성_전체의_한도가_차면_읽기를_취소하고_timed_out으로_적는다() -> None:
    schema = FakeSchema(behavior=_never_read)

    created = await create_diag_bundle(
        _deps(FakeReach(), FakeFolder(), schema),
        DiagBundleVia.COMMAND,
        total_limit=0.1,
        read_limit=30.0,
    )

    assert created.checks[0].code is ResultCode.OK
    assert _migration(created).code is ResultCode.TIMED_OUT
    assert _migration(created).message.startswith("정해 둔 시간(300초) 안에 끝나지 않아")
    assert schema.cancelled == 1


# ---------------------------------------------------------------- 색인 점검과 사실 칸(티켓 07)


def _index(created: DiagBundleCreated) -> CheckResult:
    assert created.checks[3].name is CheckName.INDEX
    return created.checks[3]


def _facts(folder: FakeFolder) -> JsonValue:
    return _document(folder)["knowledge_bases"]


async def _never_reports() -> Sequence[KnowledgeBaseReport]:
    await asyncio.Event().wait()
    raise AssertionError("끝나지 않는 가짜가 끝났다")


async def test_문서가_없는_설치는_색인_점검이_문서_없음이고_사실_칸에_지식베이스가_든다() -> None:
    folder = FakeFolder()
    reports = FakeReports([_report("default", documents=0)])

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, reports=reports), DiagBundleVia.SCREEN
    )

    index = _index(created)
    assert (index.status, index.code) == (CheckStatus.PROBLEM, ResultCode.NO_DOCUMENTS)
    assert index.message == "설치에 문서가 하나도 없습니다. 문서를 올리거나 원천을 동기화하세요."
    fact = _facts(folder)
    assert isinstance(fact, list)
    entry = fact[0]
    assert isinstance(entry, dict)
    assert (entry["name"], entry["document_count"], entry["current_version"]) == ("default", 0, 1)


async def test_다시_색인해야_하는_설치는_재색인_필요와_까닭을_적는다() -> None:
    reports = FakeReports([_report(reasons=[ReindexReason.EMBEDDING_CHANGED])])

    created = await create_diag_bundle(
        _deps(FakeReach(), FakeFolder(), reports=reports), DiagBundleVia.COMMAND
    )

    index = _index(created)
    assert index.code is ResultCode.REINDEX_NEEDED
    assert index.message == (
        "default 지식베이스를 다시 색인해야 합니다(embedding_changed)."
        " 대시보드에서 '재색인 시작'을 누르세요."
    )


async def test_지식베이스_보고는_한_번만_읽어_점검과_사실_칸이_나눠_쓴다() -> None:
    reports = FakeReports([_report("a"), _report("b", documents=0)])
    folder = FakeFolder()

    await create_diag_bundle(_deps(FakeReach(), folder, reports=reports), DiagBundleVia.COMMAND)

    assert reports.reads == 1
    fact = _facts(folder)
    assert isinstance(fact, list)
    assert [entry["name"] for entry in fact if isinstance(entry, dict)] == ["a", "b"]


async def test_보고는_연결과_마이그레이션_점검이_끝난_뒤에_읽는다() -> None:
    events: list[str] = []

    async def slow_revision() -> str | None:
        await asyncio.sleep(0.05)
        events.append("migration_read")
        return "cc33"

    async def read_reports() -> Sequence[KnowledgeBaseReport]:
        events.append("reports_read")
        return [_report()]

    await create_diag_bundle(
        _deps(
            FakeReach(),
            FakeFolder(),
            FakeSchema(behavior=slow_revision),
            FakeReports(behavior=read_reports),
        ),
        DiagBundleVia.COMMAND,
    )

    assert events == ["migration_read", "reports_read"]


async def test_데이터베이스_연결이_문제이면_보고를_읽지_않고_막힌_것으로_적는다() -> None:
    async def refused() -> ReachResult:
        return _unreachable(UnreachableReason.REFUSED)

    folder = FakeFolder()
    reports = FakeReports()

    created = await create_diag_bundle(
        _deps(FakeReach(refused), folder, reports=reports), DiagBundleVia.COMMAND
    )

    index = _index(created)
    assert (index.status, index.code) == (CheckStatus.UNCHECKED, ResultCode.BLOCKED_BY_DATABASE)
    assert index.message == "데이터베이스에 연결하지 못해 확인하지 못했습니다."
    assert index.details == {}
    assert reports.reads == 0
    assert _facts(folder) == {"unavailable": "blocked_by_database"}


@pytest.mark.parametrize("revision", ["aa11", "zz99", None])
async def test_마이그레이션이_문제이면_보고를_읽지_않고_사실_칸이_읽지_못한_것으로_적힌다(
    revision: str | None,
) -> None:
    folder = FakeFolder()
    reports = FakeReports()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, FakeSchema(revision), reports), DiagBundleVia.COMMAND
    )

    index = _index(created)
    assert (index.status, index.code) == (CheckStatus.UNCHECKED, ResultCode.BLOCKED_BY_MIGRATION)
    assert index.message == "마이그레이션이 정상으로 확인되지 않아 확인하지 못했습니다."
    assert reports.reads == 0
    assert _facts(folder) == {"unavailable": "blocked_by_migration"}


async def test_마이그레이션을_확인하지_못해도_보고를_읽지_않는다() -> None:
    folder = FakeFolder()
    reports = FakeReports()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, FakeSchema(behavior=_never_read), reports),
        DiagBundleVia.COMMAND,
        read_limit=0.05,
    )

    assert _migration(created).code is ResultCode.TIMED_OUT
    assert _index(created).code is ResultCode.BLOCKED_BY_MIGRATION
    assert reports.reads == 0
    assert _facts(folder) == {"unavailable": "blocked_by_migration"}


async def test_보고를_읽는_일이_한도를_넘기면_색인_점검과_사실_칸만_timed_out이다() -> None:
    folder = FakeFolder()
    reports = FakeReports(behavior=_never_reports)
    started = time.monotonic()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, reports=reports), DiagBundleVia.COMMAND, read_limit=0.05
    )

    assert time.monotonic() - started < 3.0  # 끝나지 않는 읽기를 기다리지 않는다
    assert created.checks[0].code is ResultCode.OK
    assert _migration(created).code is ResultCode.OK
    index = _index(created)
    assert (index.status, index.code) == (CheckStatus.UNCHECKED, ResultCode.TIMED_OUT)
    assert index.message == (
        "데이터베이스가 5초 안에 답하지 않아 확인하지 못했습니다."
        " `docker compose logs --tail 200 postgres`를 보세요."
    )
    assert index.details == {}
    assert reports.cancelled == 1  # 쥐고 있던 연결을 돌려주게 취소한다
    assert _facts(folder) == {"unavailable": "timed_out"}
    assert len(folder.files) == 1  # 묶음은 그래도 쓴다


async def test_보고_읽기가_오류를_내면_internal_error이고_예외의_글을_싣지_않는다() -> None:
    async def broken() -> Sequence[KnowledgeBaseReport]:
        raise RuntimeError(MARKER)

    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, reports=FakeReports(behavior=broken)), DiagBundleVia.COMMAND
    )

    index = _index(created)
    assert (index.status, index.code) == (CheckStatus.UNCHECKED, ResultCode.INTERNAL_ERROR)
    assert created.failures == (CheckFailure(CheckName.INDEX, "RuntimeError"),)
    assert _facts(folder) == {"unavailable": "internal_error"}
    assert MARKER not in next(iter(folder.files.values())).decode("utf-8")


async def test_읽은_보고를_칸으로_옮기다_오류가_나도_묶음은_쓰고_그_칸만_internal_error다() -> None:
    # 현재 버전이 있는데 그 번호가 표에 없는 어긋난 보고다. 점검은 번호를 쓰지 않아 정상이다.
    broken = dataclasses.replace(_report(), numbers={})
    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, reports=FakeReports([broken])), DiagBundleVia.COMMAND
    )

    assert _index(created).code is ResultCode.OK
    assert _facts(folder) == {"unavailable": "internal_error"}
    assert len(folder.files) == 1


async def test_생성_전체의_한도가_먼저_차면_색인_점검과_사실_칸이_timed_out이다() -> None:
    folder = FakeFolder()
    reports = FakeReports()

    created = await create_diag_bundle(
        _deps(FakeReach(_never), folder, reports=reports),
        DiagBundleVia.SCREEN,
        total_limit=0.05,
        check_limit=30.0,
    )

    index = _index(created)
    assert index.code is ResultCode.TIMED_OUT
    assert index.message == created.checks[0].message  # 생성 전체의 한도 문장
    assert reports.reads == 0
    assert _facts(folder) == {"unavailable": "timed_out"}


async def test_보고를_읽는_중_생성_전체의_한도가_차면_취소하고_timed_out이다() -> None:
    folder = FakeFolder()
    reports = FakeReports(behavior=_never_reports)

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, reports=reports),
        DiagBundleVia.COMMAND,
        total_limit=0.1,
        read_limit=30.0,
    )

    assert _index(created).code is ResultCode.TIMED_OUT
    assert _index(created).message.startswith("정해 둔 시간(300초) 안에 끝나지 않아")
    assert reports.cancelled == 1
    assert _facts(folder) == {"unavailable": "timed_out"}


# ------------------------------------------------ 임베딩 서버와 리랭커 점검(티켓 08)


def _services(created: DiagBundleCreated) -> tuple[CheckResult, CheckResult]:
    assert [check.name for check in created.checks] == ALL_CHECKS
    return created.checks[4], created.checks[5]


def _refused(url: str) -> dict[str, ReachResult]:
    parts = urlsplit(url)
    result = ReachResult(UnreachableReason.REFUSED, parts.hostname or "", parts.port or 80)
    return {f"{url}/health": result}


async def test_임베딩_서버에_닿지_못해도_묶음을_쓰고_다른_점검은_끝까지_돈다() -> None:
    folder = FakeFolder()
    reach = FakeReach(http_outcomes=_refused("http://embedding:80"))

    created = await create_diag_bundle(_deps(reach, folder), DiagBundleVia.COMMAND)

    embedding, reranker = _services(created)
    assert embedding.status is CheckStatus.PROBLEM
    assert embedding.code is ResultCode.EMBEDDING_UNREACHABLE
    assert embedding.message.startswith("임베딩 서버(embedding:80)에 닿지 못했습니다(연결 거부).")
    assert reranker.code is ResultCode.UNUSED
    assert [check.code for check in created.checks[:2]] == [ResultCode.OK, ResultCode.OK]
    assert _checks(_document(folder))[4]["code"] == "embedding_unreachable"


async def test_데이터베이스_연결과_마이그레이션이_정상일_때만_지식베이스에서_주소를_읽는다() -> (
    None
):
    addresses = FakeAddresses(embedding=["http://kb-tei:80"], reranker=["http://kb-rer:80"])
    reach = FakeReach()

    created = await create_diag_bundle(
        _deps(
            reach,
            FakeFolder(),
            addresses=addresses,
            default_embedding_url="http://settings-tei:80",
            default_reranker_url="http://settings-rer:80",
        ),
        DiagBundleVia.COMMAND,
    )

    assert [url for url, _ in reach.http_calls] == [
        "http://kb-tei:80/health",
        "http://kb-rer:80/health",
    ]
    embedding, reranker = _services(created)
    assert embedding.details == {
        "addresses": [
            {
                "host": "kb-tei",
                "port": 80,
                "stage": None,
                "http_status": 200,
                "address_from": "knowledge_base",
            }
        ]
    }
    assert reranker.code is ResultCode.OK


async def test_데이터베이스_연결이_문제이면_주소를_읽지_않고_설정의_주소로_두_점검을_한다() -> None:
    addresses = FakeAddresses()
    reach_refused = FakeReach(behavior=_refuse_database)

    created = await create_diag_bundle(
        _deps(
            reach_refused,
            FakeFolder(),
            addresses=addresses,
            default_embedding_url="http://tei:80",
            default_reranker_url="http://rer:80",
        ),
        DiagBundleVia.COMMAND,
    )

    embedding, reranker = _services(created)
    assert addresses.reads == 0, f"연결이 문제인데 주소를 읽은 횟수: {addresses.reads}"
    assert [url for url, _ in reach_refused.http_calls] == [
        "http://tei:80/health",
        "http://rer:80/health",
    ]
    assert (embedding.code, reranker.code) == (ResultCode.OK, ResultCode.OK)
    assert embedding.details == {
        "addresses": [
            {
                "host": "tei",
                "port": 80,
                "stage": None,
                "http_status": 200,
                "address_from": "settings",
            }
        ]
    }


async def _refuse_database() -> ReachResult:
    return _unreachable(UnreachableReason.REFUSED)


@pytest.mark.parametrize("revision", [None, "aa11", "zz99"])
async def test_마이그레이션이_정상이_아니면_주소를_읽지_않고_설정의_주소로_점검한다(
    revision: str | None,
) -> None:
    addresses = FakeAddresses()
    reach = FakeReach()

    created = await create_diag_bundle(
        _deps(
            reach,
            FakeFolder(),
            FakeSchema(revision),
            addresses=addresses,
            default_embedding_url="http://tei:80",
        ),
        DiagBundleVia.COMMAND,
    )

    embedding, reranker = _services(created)
    assert _migration(created).status is CheckStatus.PROBLEM
    assert addresses.reads == 0
    assert [url for url, _ in reach.http_calls] == ["http://tei:80/health"]
    assert embedding.code is ResultCode.OK
    assert (reranker.status, reranker.code) == (CheckStatus.UNUSED, ResultCode.UNUSED)


async def test_마이그레이션을_확인하지_못해도_주소를_읽지_않고_설정의_주소로_점검한다() -> None:
    addresses = FakeAddresses()

    created = await create_diag_bundle(
        _deps(
            FakeReach(),
            FakeFolder(),
            FakeSchema(behavior=_never_read),
            addresses=addresses,
            default_embedding_url="http://tei:80",
        ),
        DiagBundleVia.COMMAND,
        read_limit=0.05,
    )

    embedding, _ = _services(created)
    assert _migration(created).code is ResultCode.TIMED_OUT
    assert addresses.reads == 0
    assert embedding.code is ResultCode.OK


async def test_주소를_읽는_일이_한도를_넘기면_timed_out이_아니라_설정의_주소로_점검한다() -> None:
    async def never() -> list[str]:
        await asyncio.Event().wait()
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    addresses = FakeAddresses(behavior=never)
    folder = FakeFolder()
    started = time.monotonic()

    created = await create_diag_bundle(
        _deps(
            FakeReach(),
            folder,
            addresses=addresses,
            default_embedding_url="http://tei:80",
            default_reranker_url="http://rer:80",
        ),
        DiagBundleVia.COMMAND,
        read_limit=0.05,
    )

    embedding, reranker = _services(created)
    assert time.monotonic() - started < 3.0  # 끝나지 않는 읽기를 기다리지 않는다
    assert (embedding.code, reranker.code) == (ResultCode.OK, ResultCode.OK)
    assert [check.code for check in created.checks[:2]] == [ResultCode.OK, ResultCode.OK]
    assert addresses.cancelled == 2
    assert len(folder.files) == 1


async def test_설정에도_주소가_없으면_임베딩_서버는_확인_못_함이고_리랭커는_쓰지_않음이다() -> None:
    created = await create_diag_bundle(
        _deps(FakeReach(behavior=_refuse_database), FakeFolder()), DiagBundleVia.COMMAND
    )

    embedding, reranker = _services(created)
    assert (embedding.status, embedding.code) == (CheckStatus.UNCHECKED, ResultCode.NOT_CONFIGURED)
    assert (reranker.status, reranker.code) == (CheckStatus.UNUSED, ResultCode.UNUSED)


async def test_주소마다_닿아_보는_한도는_점검마다의_한도로_받는다() -> None:
    reach = FakeReach()

    await create_diag_bundle(
        _deps(reach, FakeFolder(), addresses=FakeAddresses(reranker=["http://rer:80"])),
        DiagBundleVia.COMMAND,
        check_limit=1.5,
    )

    assert [limit for _, limit in reach.http_calls] == [1.5, 1.5]


async def test_주소를_읽기_전에_데이터베이스_연결과_마이그레이션이_끝나기를_기다린다() -> None:
    events: list[str] = []

    async def slow_reach() -> ReachResult:
        await asyncio.sleep(0.05)
        events.append("연결 점검 끝")
        return _reached()

    async def read_revision() -> str | None:
        await asyncio.sleep(0.05)
        events.append("모양 번호 읽기 끝")
        return "cc33"

    async def read_addresses() -> list[str]:
        events.append("주소 읽기")
        return ["http://embedding:80"]

    await create_diag_bundle(
        _deps(
            FakeReach(slow_reach),
            FakeFolder(),
            FakeSchema(behavior=read_revision),
            addresses=FakeAddresses(behavior=read_addresses),
        ),
        DiagBundleVia.COMMAND,
    )

    assert events == ["연결 점검 끝", "모양 번호 읽기 끝", "주소 읽기", "주소 읽기"]


async def test_생성_전체의_한도가_차면_임베딩_서버와_리랭커도_timed_out이다() -> None:
    async def never_http() -> list[str]:
        await asyncio.Event().wait()
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    addresses = FakeAddresses(behavior=never_http)

    created = await create_diag_bundle(
        _deps(FakeReach(), FakeFolder(), addresses=addresses),
        DiagBundleVia.SCREEN,
        total_limit=0.1,
        read_limit=30.0,
    )

    embedding, reranker = _services(created)
    assert (embedding.code, reranker.code) == (ResultCode.TIMED_OUT, ResultCode.TIMED_OUT)
    assert embedding.message.startswith("정해 둔 시간(20초) 안에 끝나지 않아")
    assert addresses.cancelled == 2


async def test_닿아_보다_오류가_나면_그_점검만_internal_error이고_글을_싣지_않는다() -> None:
    class Exploding(FakeReach):
        async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
            del url, limit
            raise RuntimeError(MARKER)

    folder = FakeFolder()

    created = await create_diag_bundle(_deps(Exploding(), folder), DiagBundleVia.COMMAND)

    embedding, _ = _services(created)
    assert (embedding.status, embedding.code) == (CheckStatus.UNCHECKED, ResultCode.INTERNAL_ERROR)
    assert created.failures == (CheckFailure(CheckName.EMBEDDING, "RuntimeError"),)
    assert created.checks[0].code is ResultCode.OK
    assert MARKER not in next(iter(folder.files.values())).decode("utf-8")


async def test_주소를_읽다_오류가_나면_두_점검이_internal_error이고_글을_싣지_않는다() -> None:
    async def broken() -> list[str]:
        raise RuntimeError(MARKER)

    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(FakeReach(), folder, addresses=FakeAddresses(behavior=broken)),
        DiagBundleVia.COMMAND,
    )

    embedding, reranker = _services(created)
    assert (embedding.code, reranker.code) == (ResultCode.INTERNAL_ERROR, ResultCode.INTERNAL_ERROR)
    assert MARKER not in next(iter(folder.files.values())).decode("utf-8")
