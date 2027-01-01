"""진단 묶음의 'Qdrant 연결' 점검과 색인 점검의 `search_copy_not_ready`(qdrant-search 23, 명세
"진단 묶음과 로그").

Qdrant에 물어 본 답은 `ProbedSearchCopy`가, 사본의 줄과 표시에 적힌 까닭은 지식베이스 보고가 낸다.
진짜 Qdrant의 답을 읽는 것은 `tests/adapters/test_qdrant_probe.py`가, 데이터베이스에 적힌 값과
같은지는 `tests/adapters/test_diag_search_copy_facts.py`가 본다.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from tests.app.test_create_diag_bundle import (
    CHAIN,
    DATABASE_URL,
    NOW,
    RELEASE,
    FakeAddresses,
    FakeFolder,
    FakeReach,
    FakeReports,
    FakeSchema,
)
from tests.records import make_index_version, make_knowledge_base
from tests.support.diag_activity import FakeActivity
from tests.support.diag_search_copy import HEALTHY_PROBE, ProbedSearchCopy
from tests.support.diag_source_fakes import FakeConnections, FakeSources

from rag_engine.app.admin_knowledge_bases import KnowledgeBaseCopy, KnowledgeBaseReport
from rag_engine.app.create_diag_bundle import CreateDiagBundleDeps, create_diag_bundle
from rag_engine.app.diag_index import KnowledgeBaseRead, knowledge_bases_fact
from rag_engine.app.diag_qdrant import check_qdrant
from rag_engine.domain.diag_bundles import DiagBundleVia
from rag_engine.domain.diag_checks import CheckName, CheckResult, CheckStatus, ResultCode
from rag_engine.domain.diag_settings import SettingsReport
from rag_engine.domain.entities import IndexVersionStatus, ReindexReason
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.search_copy import (
    SEARCH_COPY_FORMAT_VERSION,
    CopyStoreProbe,
    CopyVersionReport,
)
from rag_engine.domain.service_reach import (
    REACH_LIMIT_SECONDS,
    ReachResult,
    UnreachableReason,
)

WHEN = datetime(2026, 12, 16, 4, 0, tzinfo=UTC)

NOT_READY_SENTENCE = (
    "default 지식베이스는 검색 사본을 다 채우지 못해 아직 검색되지 않습니다. 작업자가 저절로"
    " 채웁니다. Qdrant 연결이 정상인데 대시보드의 진행이 늘지 않으면"
    " `docker compose logs --tail 200 worker`를 보세요."
)


def _report(name: str = "default", *, reasons: Sequence[ReindexReason] = ()) -> KnowledgeBaseReport:
    """현재 버전에 조각 일곱 개가 든 지식베이스의 보고."""
    knowledge_base = make_knowledge_base(name)
    current = make_index_version(knowledge_base, IndexVersionStatus.CURRENT)
    return KnowledgeBaseReport(
        knowledge_base=knowledge_base,
        document_count=3,
        current=current,
        building=None,
        reindex_needed=bool(reasons),
        reindex_reasons=tuple(reasons),
        chunk_count=7,
        numbers={current.id: 1},
    )


def _deps(
    copy: ProbedSearchCopy, reports: FakeReports, reach: FakeReach | None = None
) -> CreateDiagBundleDeps:
    return CreateDiagBundleDeps(
        reach=reach or FakeReach(),
        folder=FakeFolder(),
        schema=FakeSchema(),
        activity=FakeActivity(),
        sources=FakeSources(),
        connectors=FakeConnections(),
        knowledge_base_reports=reports,
        migration_chain=CHAIN,
        addresses=FakeAddresses(),
        search_copy=copy,
        database_url=DATABASE_URL,
        default_embedding_url=None,
        default_reranker_url=None,
        admin_page_url=None,
        settings=SettingsReport(values=(), withheld=()),
        release=RELEASE,
        clock=lambda: NOW,
    )


def _copy_version(
    *,
    format_version: int | None = SEARCH_COPY_FORMAT_VERSION,
    filled: bool = True,
    rejection: CopyFailureReason | None = None,
    marks: dict[CopyFailureReason | None, int] | None = None,
    chunks: int = 7,
) -> CopyVersionReport:
    return CopyVersionReport(
        format_version=format_version,
        fill_started_at=None if format_version is None else WHEN,
        collection_created_at=None if format_version is None else WHEN,
        filled_at=WHEN if filled and format_version is not None else None,
        rejection=rejection,
        chunk_count=chunks,
        unfilled_chunk_count=0 if filled else chunks,
        marks=marks or {},
        oldest_marked_at=WHEN if marks else None,
    )


def _with_copy(
    current: CopyVersionReport | None,
    *,
    building: CopyVersionReport | None = None,
    name: str = "default",
    reasons: Sequence[ReindexReason] = (),
) -> KnowledgeBaseReport:
    return replace(
        _report(name, reasons=reasons),
        search_copy=KnowledgeBaseCopy(current=current, building=building),
    )


async def _create(
    probe: CopyStoreProbe = HEALTHY_PROBE,
    reports: Sequence[KnowledgeBaseReport] | None = None,
    reach: FakeReach | None = None,
) -> tuple[CheckResult, CheckResult, ProbedSearchCopy]:
    """묶음 하나를 지어 Qdrant 점검과 색인 점검의 결과를 낸다."""
    copy = ProbedSearchCopy(probe)
    deps = _deps(copy, FakeReports(reports), reach)
    created = await create_diag_bundle(deps, DiagBundleVia.COMMAND)
    by_name = {check.name: check for check in created.checks}
    return by_name[CheckName.QDRANT], by_name[CheckName.INDEX], copy


async def test_Qdrant가_정상이면_호스트와_포트와_버전을_적는다() -> None:
    qdrant, _, copy = await _create()

    assert (qdrant.status, qdrant.code, qdrant.message) == (
        CheckStatus.OK,
        ResultCode.OK,
        "정상입니다.",
    )
    assert qdrant.details == {"host": "qdrant", "port": 6333, "stage": None, "version": "1.20.0"}
    assert copy.limits == [REACH_LIMIT_SECONDS]


@pytest.mark.parametrize(
    ("reason", "message"),
    [
        (
            UnreachableReason.NAME_NOT_FOUND,
            "Qdrant(qdrant:6333)에 닿지 못했습니다(이름을 찾지 못함)."
            " `docker compose ps`로 qdrant 컨테이너가 떠 있는지 보세요.",
        ),
        (
            UnreachableReason.REFUSED,
            "Qdrant(qdrant:6333)에 닿지 못했습니다(연결 거부)."
            " `docker compose ps`로 qdrant 컨테이너가 떠 있는지 보세요.",
        ),
        (
            UnreachableReason.OTHER,
            "Qdrant(qdrant:6333)에 닿지 못했습니다(그 밖의 오류)."
            " `docker compose ps`로 qdrant 컨테이너가 떠 있는지 보세요.",
        ),
        (
            UnreachableReason.TIMEOUT,
            "Qdrant(qdrant:6333)가 5초 안에 답하지 않았습니다(시간 초과)."
            " `docker compose logs --tail 200 qdrant`를 보세요.",
        ),
    ],
)
async def test_닿지_못하면_갈래의_말을_적는다(reason: UnreachableReason, message: str) -> None:
    probe = CopyStoreProbe("qdrant", 6333, CopyFailureReason.UNREACHABLE, reason, None)

    # 적힌 까닭이 있어도 지금 닿지 못하면 닿지 못함이다.
    reports = [_with_copy(_copy_version(marks={CopyFailureReason.NO_SPACE: 1}))]
    qdrant, _, _ = await _create(probe, reports)

    assert (qdrant.status, qdrant.code) == (CheckStatus.PROBLEM, ResultCode.QDRANT_UNREACHABLE)
    assert qdrant.message == message
    assert qdrant.details == {
        "host": "qdrant",
        "port": 6333,
        "stage": reason.value,
        "version": None,
    }


async def test_키를_받지_않으면_비밀_키를_확인하라고_적는다() -> None:
    probe = CopyStoreProbe("qdrant", 6333, CopyFailureReason.BAD_KEY, None, "1.20.0")

    reports = [_with_copy(_copy_version(marks={CopyFailureReason.NO_SPACE: 1}))]
    qdrant, _, _ = await _create(probe, reports)

    assert (qdrant.status, qdrant.code) == (CheckStatus.PROBLEM, ResultCode.QDRANT_BAD_KEY)
    assert qdrant.message == (
        "Qdrant(qdrant:6333)가 비밀 키를 받지 않았습니다. Qdrant와 서버, 작업자에 적은 비밀 키가"
        " 같은지 확인한 뒤 다시 띄우세요."
    )


NO_SPACE_SENTENCE = (
    "Qdrant의 디스크에 남은 자리가 없어 새 조각을 받지 못하고 있습니다. 자리를 늘리면 저절로"
    " 이어서 마칩니다."
)
REJECTED_SENTENCE = (
    "Qdrant(qdrant:6333)가 요청을 거절했습니다. `docker compose logs --tail 200 qdrant`를 보세요."
)


@pytest.mark.parametrize(
    ("current", "building", "code", "message"),
    [
        (
            _copy_version(marks={CopyFailureReason.NO_SPACE: 2, None: 1}),
            None,
            ResultCode.QDRANT_NO_SPACE,
            NO_SPACE_SENTENCE,
        ),
        (
            _copy_version(rejection=CopyFailureReason.NO_SPACE),
            None,
            ResultCode.QDRANT_NO_SPACE,
            NO_SPACE_SENTENCE,
        ),
        (
            _copy_version(),
            _copy_version(marks={CopyFailureReason.INVALID: 1}),
            ResultCode.QDRANT_REJECTED,
            REJECTED_SENTENCE,
        ),
        (
            _copy_version(rejection=CopyFailureReason.REJECTED),
            None,
            ResultCode.QDRANT_REJECTED,
            REJECTED_SENTENCE,
        ),
    ],
)
async def test_물어서는_드러나지_않는_까닭은_적힌_것으로_안다(
    current: CopyVersionReport,
    building: CopyVersionReport | None,
    code: ResultCode,
    message: str,
) -> None:
    qdrant, _, _ = await _create(reports=[_with_copy(current, building=building)])

    assert (qdrant.status, qdrant.code, qdrant.message) == (CheckStatus.PROBLEM, code, message)


async def test_적힌_까닭이_둘이면_키_다름을_먼저_고른다() -> None:
    marks: dict[CopyFailureReason | None, int] = {
        CopyFailureReason.NO_SPACE: 1,
        CopyFailureReason.BAD_KEY: 1,
    }

    qdrant, _, _ = await _create(reports=[_with_copy(_copy_version(marks=marks))])

    assert qdrant.code is ResultCode.QDRANT_BAD_KEY


async def test_지난번에_적힌_닿지_못함은_돌아온_뒤에는_치지_않는다() -> None:
    marks: dict[CopyFailureReason | None, int] = {CopyFailureReason.UNREACHABLE: 1}

    qdrant, _, _ = await _create(reports=[_with_copy(_copy_version(marks=marks))])

    assert qdrant.code is ResultCode.OK


async def test_데이터베이스에_닿지_못해도_물어서_아는_것까지는_본다() -> None:
    async def refused() -> ReachResult:
        return ReachResult(UnreachableReason.REFUSED, "postgres", 5432)

    probe = CopyStoreProbe("qdrant", 6333, CopyFailureReason.BAD_KEY, None, "1.20.0")
    qdrant, index, _ = await _create(probe, reach=FakeReach(refused))

    assert qdrant.code is ResultCode.QDRANT_BAD_KEY
    assert index.code is ResultCode.BLOCKED_BY_DATABASE


async def test_지식베이스_보고를_읽다_오류가_나도_물어서_아는_것까지는_본다() -> None:
    async def fail() -> Sequence[KnowledgeBaseReport]:
        raise RuntimeError("읽지 못한다")

    deps = _deps(ProbedSearchCopy(), FakeReports(behavior=fail))
    created = await create_diag_bundle(deps, DiagBundleVia.COMMAND)
    by_name = {check.name: check.code for check in created.checks}

    assert by_name[CheckName.QDRANT] is ResultCode.OK
    assert by_name[CheckName.INDEX] is ResultCode.INTERNAL_ERROR


async def test_이_점검만_취소돼도_보고를_읽는_일은_취소되지_않는다() -> None:
    reading: asyncio.Task[KnowledgeBaseRead] = asyncio.create_task(_never_read())
    check = asyncio.create_task(check_qdrant(ProbedSearchCopy(), reading, limit_seconds=5.0))
    for _ in range(3):  # 점검이 보고를 기다리는 자리까지 간다.
        await asyncio.sleep(0)

    check.cancel()
    with pytest.raises(asyncio.CancelledError):
        await check

    assert not reading.cancelled() and reading.cancelling() == 0
    reading.cancel()


async def _never_read() -> KnowledgeBaseRead:
    await asyncio.Event().wait()
    raise AssertionError("끝나지 않아야 한다")


@pytest.mark.parametrize(
    "current",
    [
        _copy_version(format_version=None, filled=False),
        _copy_version(filled=False),
        _copy_version(format_version=0),
    ],
    ids=["줄이 없다", "채우는 중", "형식 버전이 다르다"],
)
async def test_조각이_있는데_사본을_쓸_수_없으면_색인이_문제다(
    current: CopyVersionReport,
) -> None:
    _, index, _ = await _create(reports=[_with_copy(current)])

    assert (index.status, index.code) == (CheckStatus.PROBLEM, ResultCode.SEARCH_COPY_NOT_READY)
    assert index.message == NOT_READY_SENTENCE
    assert index.details == {
        "knowledge_bases": [{"name": "default", "code": "search_copy_not_ready"}]
    }


async def test_조각이_없으면_채우지_못한_사본을_문제로_치지_않는다() -> None:
    report = replace(_with_copy(_copy_version(filled=False, chunks=0)), chunk_count=0)

    _, index, _ = await _create(reports=[report])

    assert index.code is ResultCode.OK


async def test_만드는_중인_버전의_사본이_덜_찬_것은_검색을_막지_않는다() -> None:
    report = _with_copy(_copy_version(), building=_copy_version(filled=False))

    _, index, _ = await _create(reports=[report])

    assert index.code is ResultCode.OK


async def test_한_지식베이스에_여럿이_맞으면_사본이_재색인보다_앞선다() -> None:
    both = _with_copy(
        _copy_version(filled=False), reasons=[ReindexReason.EMBEDDING_CHANGED], name="default"
    )
    other = _with_copy(_copy_version(), reasons=[ReindexReason.EMBEDDING_CHANGED], name="other")

    _, index, _ = await _create(reports=[both, other])

    assert index.code is ResultCode.SEARCH_COPY_NOT_READY
    assert index.message == f"{NOT_READY_SENTENCE} 다른 문제가 있는 것이 1개 더 있습니다."


async def test_현재_버전이_없는_지식베이스가_사본보다_앞선다() -> None:
    missing = replace(
        _with_copy(None, reasons=[ReindexReason.NO_CURRENT_VERSION], name="empty"),
        current=None,
        chunk_count=0,
    )
    filling = _with_copy(_copy_version(filled=False))

    _, index, _ = await _create(reports=[filling, missing])

    assert index.code is ResultCode.NO_CURRENT_VERSION


def test_남은_표시는_현재_버전과_만드는_중인_버전의_것을_합쳐_센다() -> None:
    current = _copy_version(marks={CopyFailureReason.NO_SPACE: 2})
    building = _copy_version(marks={CopyFailureReason.NO_SPACE: 1, None: 4})

    (fact,) = knowledge_bases_fact([_with_copy(current, building=building)])

    assert isinstance(fact, dict)
    assert fact["copy_marks"] == {
        "count": 7,
        "by_reason": {"no_space": 3},
        "oldest_marked_at": "2026-12-16T04:00:00Z",
    }


def test_사본을_읽지_않은_보고의_사실_칸에는_사본의_칸이_없다() -> None:
    (fact,) = knowledge_bases_fact([_report()])

    assert isinstance(fact, dict)
    assert "search_copy" not in fact
    assert "copy_marks" not in fact
