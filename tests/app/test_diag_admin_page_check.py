"""진단 묶음의 관리자 페이지 컨테이너 점검(diag-bundle 티켓 11, 명세 "점검과 결과 코드").

닿아 보는 포트에 가짜를 끼운다. 점검이 보내는 주소와 한도, 갈래마다의 결과와 문장, 설정이 없을 때의
`not_configured`, 묶음 전체에서 데이터베이스를 기다리지 않고 도는 것을 본다.
"""

import asyncio
import json
from urllib.parse import urlsplit

import pytest
from tests.app.test_create_diag_bundle import (
    CHAIN,
    DATABASE_URL,
    NOW,
    RELEASE,
    FakeAddresses,
    FakeFolder,
    FakeReports,
    FakeSchema,
)
from tests.support.diag_activity import FakeActivity
from tests.support.diag_search_copy import ProbedSearchCopy
from tests.support.diag_source_fakes import FakeConnections, FakeSources

from rag_engine.app.create_diag_bundle import CreateDiagBundleDeps, create_diag_bundle
from rag_engine.app.diag_admin_page import check_admin_page
from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import CheckName, CheckStatus, ResultCode
from rag_engine.domain.diag_settings import SettingsReport
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS, ReachResult, UnreachableReason

ADMIN_URL = "http://admin:3000"


class _Reach:
    """닿아 보는 포트의 가짜. HTTP로 받은 주소와 한도를 적어 두고 정해 둔 결과를 낸다. 정해 두지
    않으면 200으로 닿는다. 데이터베이스는 `database`로 정한 결과를 낸다."""

    def __init__(
        self, outcome: ReachResult | None = None, database: ReachResult | None = None
    ) -> None:
        self.calls: list[tuple[str, float]] = []
        self._outcome = outcome
        self._database = database or ReachResult(None, "postgres", 5432)

    async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
        self.calls.append((url, limit))
        if self._outcome is not None:
            return self._outcome
        parts = urlsplit(url)
        return ReachResult(None, parts.hostname or "", parts.port or 80, 200)

    async def reach_database(
        self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
    ) -> ReachResult:
        return self._database


def _deps(reach: _Reach, folder: FakeFolder, *, admin_page_url: str | None) -> CreateDiagBundleDeps:
    return CreateDiagBundleDeps(
        reach=reach,
        folder=folder,
        schema=FakeSchema(),
        activity=FakeActivity(),
        sources=FakeSources(),
        connectors=FakeConnections(),
        knowledge_base_reports=FakeReports(),
        search_copy=ProbedSearchCopy(),
        migration_chain=CHAIN,
        addresses=FakeAddresses(),
        database_url=DATABASE_URL,
        default_embedding_url=None,
        default_reranker_url=None,
        admin_page_url=admin_page_url,
        settings=SettingsReport(values=(), withheld=()),
        release=RELEASE,
        clock=lambda: NOW,
    )


def _checks(folder: FakeFolder) -> list[dict[str, JsonValue]]:
    """폴더에 쓰인 묶음 하나의 `checks`."""
    assert len(folder.files) == 1
    loaded: JsonValue = json.loads(next(iter(folder.files.values())).decode("utf-8"))
    assert isinstance(loaded, dict)
    checks = loaded["checks"]
    assert isinstance(checks, list)
    result: list[dict[str, JsonValue]] = []
    for check in checks:
        assert isinstance(check, dict)
        result.append(check)
    return result


async def test_로그인_화면이_200으로_답하면_정상이고_호스트와_포트만_적는다() -> None:
    reach = _Reach()

    result = await check_admin_page(reach, ADMIN_URL, limit=5.0)

    assert result.name is CheckName.ADMIN_PAGE
    assert result.status is CheckStatus.OK
    assert result.code is ResultCode.OK
    assert result.message == "정상입니다."
    assert result.details == {"host": "admin", "port": 3000, "stage": None, "http_status": 200}


@pytest.mark.parametrize(
    "configured", ["http://admin:3000", "http://admin:3000/", " http://admin:3000/ "]
)
async def test_설정의_주소_뒤에_로그인_경로를_붙여_한도와_함께_닿아_본다(configured: str) -> None:
    reach = _Reach()

    await check_admin_page(reach, configured, limit=2.5)

    assert reach.calls == [("http://admin:3000/login", 2.5)]


@pytest.mark.parametrize(
    ("reason", "word"),
    [
        (UnreachableReason.NAME_NOT_FOUND, "이름을 찾지 못함"),
        (UnreachableReason.REFUSED, "연결 거부"),
        (UnreachableReason.TIMEOUT, "시간 초과"),
        (UnreachableReason.OTHER, "그 밖의 오류"),
    ],
)
async def test_닿지_못한_갈래마다_문제로_적고_갈래의_말을_든_문장을_짓는다(
    reason: UnreachableReason, word: str
) -> None:
    reach = _Reach(ReachResult(reason, "admin", 3000))

    result = await check_admin_page(reach, ADMIN_URL, limit=5.0)

    assert result.status is CheckStatus.PROBLEM
    assert result.code is ResultCode.ADMIN_PAGE_UNREACHABLE
    assert result.message == (
        f"관리자 페이지(admin:3000)에 닿지 못했습니다({word})."
        " `docker compose ps`로 admin 컨테이너가 떠 있는지 보세요."
    )
    assert result.details == {
        "host": "admin",
        "port": 3000,
        "stage": reason.value,
        "http_status": None,
    }


async def test_200이_아닌_상태로_답하면_그_상태_코드를_든_문장을_짓는다() -> None:
    reach = _Reach(ReachResult(UnreachableReason.BAD_STATUS, "admin", 3000, 502))

    result = await check_admin_page(reach, ADMIN_URL, limit=5.0)

    assert result.status is CheckStatus.PROBLEM
    assert result.code is ResultCode.ADMIN_PAGE_UNREACHABLE
    assert result.message == (
        "관리자 페이지(admin:3000)가 로그인 화면에 502로 답했습니다."
        " `docker compose logs --tail 200 admin`을 보세요."
    )
    assert result.details == {
        "host": "admin",
        "port": 3000,
        "stage": "bad_status",
        "http_status": 502,
    }


@pytest.mark.parametrize("configured", [None, "", "   "])
async def test_주소가_설정에_없으면_닿아_보지_않고_확인_못_함으로_적는다(
    configured: str | None,
) -> None:
    reach = _Reach()

    result = await check_admin_page(reach, configured, limit=5.0)

    assert reach.calls == []
    assert result.status is CheckStatus.UNCHECKED
    assert result.code is ResultCode.NOT_CONFIGURED
    assert result.message == (
        "설정에 관리자 페이지의 주소(RAG_ADMIN_PAGE_URL)가 없어 확인하지 못했습니다."
    )
    assert result.details == {}


@pytest.mark.parametrize(
    "configured",
    [
        "http://rag:pa@ss@admin:3000",
        "http://rag:123/abc@admin:3000",
    ],
)
async def test_비밀번호가_든_주소라도_호스트를_읽을_수_없으면_호스트와_포트를_싣지_않는다(
    configured: str,
) -> None:
    reach = _Reach(ReachResult(UnreachableReason.OTHER, "ss", 3000))

    result = await check_admin_page(reach, configured, limit=5.0)

    assert {key: result.details[key] for key in ("host", "port")} == {"host": "", "port": 0}
    assert "ss" not in result.message
    assert "pa@" not in result.message


# ------------------------------------------------ 묶음 안에서 도는 모양


async def test_관리자_페이지_점검은_묶음의_여덟째_점검으로_실린다() -> None:
    folder = FakeFolder()

    await create_diag_bundle(
        _deps(_Reach(), folder, admin_page_url=ADMIN_URL), DiagBundleVia.COMMAND
    )

    last = _checks(folder)[-1]
    assert last["name"] == "admin_page"
    assert last["code"] == "ok"


async def test_데이터베이스에_닿지_못해도_관리자_페이지는_닿아_보고_정상으로_적는다() -> None:
    folder = FakeFolder()
    reach = _Reach(database=ReachResult(UnreachableReason.REFUSED, "postgres", 5432))

    await create_diag_bundle(_deps(reach, folder, admin_page_url=ADMIN_URL), DiagBundleVia.COMMAND)

    codes = {check["name"]: check["code"] for check in _checks(folder)}
    assert codes["database"] == "database_unreachable"
    assert codes["admin_page"] == "ok"
    assert ("http://admin:3000/login", 5.0) in reach.calls


async def test_관리자_페이지_점검은_데이터베이스_점검을_기다리지_않고_처음부터_함께_돈다() -> None:
    database_gate = asyncio.Event()
    admin_reached = asyncio.Event()

    class SlowDatabase(_Reach):
        async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
            admin_reached.set()
            return await super().reach_http(url, limit=limit)

        async def reach_database(
            self, database_url: str, *, limit: float = REACH_LIMIT_SECONDS
        ) -> ReachResult:
            # 관리자 페이지 점검이 닿아 본 뒤에야 데이터베이스 점검이 끝난다.
            await asyncio.wait_for(admin_reached.wait(), timeout=2)
            database_gate.set()
            return ReachResult(None, "postgres", 5432)

    folder = FakeFolder()

    await create_diag_bundle(
        _deps(SlowDatabase(), folder, admin_page_url=ADMIN_URL), DiagBundleVia.COMMAND
    )

    assert database_gate.is_set()


async def test_생성_전체의_한도가_차면_관리자_페이지_점검도_확인_못_함으로_적고_묶음은_쓴다() -> (
    None
):
    class NeverAnswers(_Reach):
        async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
            if url.endswith("/login"):
                await asyncio.Event().wait()
            return await super().reach_http(url, limit=limit)

    folder = FakeFolder()

    await create_diag_bundle(
        _deps(NeverAnswers(), folder, admin_page_url=ADMIN_URL),
        DiagBundleVia.SCREEN,
        total_limit=0.2,
    )

    last = _checks(folder)[-1]
    assert last["name"] == "admin_page"
    assert last["status"] == "unchecked"
    assert last["code"] == "timed_out"


async def test_예상하지_못한_오류가_나면_관리자_페이지_점검만_내부_오류로_적는다() -> None:
    class Broken(_Reach):
        async def reach_http(self, url: str, *, limit: float = REACH_LIMIT_SECONDS) -> ReachResult:
            if url.endswith("/login"):
                raise RuntimeError("표지-ZXQ-비밀")
            return await super().reach_http(url, limit=limit)

    folder = FakeFolder()

    created = await create_diag_bundle(
        _deps(Broken(), folder, admin_page_url=ADMIN_URL), DiagBundleVia.COMMAND
    )

    admin = [check for check in created.checks if check.name is CheckName.ADMIN_PAGE]
    assert [(check.code, check.status) for check in admin] == [
        (ResultCode.INTERNAL_ERROR, CheckStatus.UNCHECKED)
    ]
    assert [(f.name, f.error_class) for f in created.failures] == [
        (CheckName.ADMIN_PAGE, "RuntimeError")
    ]
    assert "표지-ZXQ-비밀" not in next(iter(folder.files.values())).decode("utf-8")
