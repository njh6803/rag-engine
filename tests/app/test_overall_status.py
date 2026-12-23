"""화면이 보이는 문서 상태 `overall_status`(명세 "화면이 쓰는 조회", admin 티켓 08).

문서 응답이 내는 상태(파이썬)와 문서 목록이 거르는 상태(SQL)가 같은 규칙인지를 한 표로 본다.
문서마다 기대하는 상태와 오류 코드를 적고, 문서 조회가 그 값을 내는지와 목록을 그 상태로 걸렀을 때
그 문서가 들고 다른 상태에서는 빠지는지를 함께 판정한다. 실제 테스트 PostgreSQL 위에서 돈다.
"""

from dataclasses import dataclass, replace
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from tests.records import (
    NOW,
    make_document,
    make_index_version,
    make_knowledge_base,
    seed_source_and_group,
)

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.app.admin_queries import get_document_report, list_document_reports
from rag_engine.domain.entities import (
    Document,
    DocumentStatus,
    Group,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    JobStatus,
    OverallStatus,
    SkipReason,
    Source,
    SourceKind,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import JobOutcome

DIMENSIONS = 3
INDEXED = IndexStateStatus.INDEXED
PENDING = IndexStateStatus.PENDING
FAILED = IndexStateStatus.FAILED


@dataclass(frozen=True)
class Case:
    """문서 하나. `states`는 버전의 이름(`k1`, `k1+`, `k2`, `k3+`)에 칸마다 색인 상태를 짝지은
    것이다. `k1+`처럼 `+`가 붙은 이름은 그 지식베이스의 만드는 중인 버전이다."""

    key: str
    group: str
    expected: OverallStatus
    status: DocumentStatus = DocumentStatus.PARSED
    states: tuple[tuple[str, IndexStateStatus], ...] = ()
    error_code: ErrorCode | None = None
    job: JobStatus | None = None
    deleted: bool = False
    source: str = "default"
    expected_error_code: ErrorCode | None = None


CASES = (
    Case("대기", "g1", OverallStatus.WAITING, status=DocumentStatus.RECEIVED),
    # 작업 꺼내기는 실행 시각과 ID 순이라서, 꺼내는 쪽(끝남, 실행 중)이 대기 작업보다 앞서야
    # 시드가 제 문서의 작업을 꺼낸다.
    Case(
        "작업 끝난 뒤 받음",
        "g1",
        OverallStatus.WAITING,
        status=DocumentStatus.RECEIVED,
        job=JobStatus.SUCCEEDED,
    ),
    Case(
        "작업 실행 중",
        "g1",
        OverallStatus.INGESTING,
        status=DocumentStatus.RECEIVED,
        job=JobStatus.RUNNING,
    ),
    Case(
        "작업 대기 중",
        "g1",
        OverallStatus.WAITING,
        status=DocumentStatus.RECEIVED,
        job=JobStatus.QUEUED,
    ),
    Case("상태 행 없음", "g1", OverallStatus.INGESTING),
    Case("색인 대기", "g1", OverallStatus.INGESTING, states=(("k1", PENDING),)),
    Case("성공", "g1", OverallStatus.INDEXED, states=(("k1", INDEXED),)),
    Case(
        "버전 실패",
        "g1",
        OverallStatus.FAILED,
        states=(("k1", FAILED),),
        expected_error_code=ErrorCode.EMBEDDING_UNAVAILABLE,
    ),
    Case("재색인 중 대기", "g1", OverallStatus.INDEXED, states=(("k1", INDEXED), ("k1+", PENDING))),
    Case("재색인 중 실패", "g1", OverallStatus.INDEXED, states=(("k1", INDEXED), ("k1+", FAILED))),
    # 현재 버전의 상태가 먼저고 만드는 중인 버전이 성공이어도 그것을 가리지 못한다.
    Case(
        "현재 버전 실패 만드는 중 성공",
        "g1",
        OverallStatus.FAILED,
        states=(("k1", FAILED), ("k1+", INDEXED)),
        expected_error_code=ErrorCode.EMBEDDING_UNAVAILABLE,
    ),
    Case(
        "현재 버전 대기 만드는 중 성공",
        "g1",
        OverallStatus.INGESTING,
        states=(("k1", PENDING), ("k1+", INDEXED)),
    ),
    Case(
        "한쪽 실패 한쪽 성공",
        "g2",
        OverallStatus.FAILED,
        states=(("k1", INDEXED), ("k2", FAILED)),
        expected_error_code=ErrorCode.EMBEDDING_UNAVAILABLE,
    ),
    Case("실패와 대기", "g2", OverallStatus.INGESTING, states=(("k1", FAILED), ("k2", PENDING))),
    Case("한쪽 행 없음", "g2", OverallStatus.INGESTING, states=(("k1", INDEXED),)),
    Case("만드는 중인 버전뿐 성공", "g3", OverallStatus.INDEXED, states=(("k3+", INDEXED),)),
    Case("만드는 중인 버전뿐 행 없음", "g3", OverallStatus.INGESTING),
    # 그룹이 어느 지식베이스에도 들지 않으면 볼 버전이 없다. 파싱을 마친 문서만 "지식베이스
    # 없음"이고, 파싱에서 건너뛰었거나 실패한 문서와 대기 중인 문서, 지운 문서는 제 상태 그대로다.
    Case("지식베이스 없음", "g4", OverallStatus.NO_KNOWLEDGE_BASE),
    Case("현재 버전 없는 지식베이스만 든 그룹", "g5", OverallStatus.NO_KNOWLEDGE_BASE),
    Case("폐기된 버전뿐인 지식베이스만 든 그룹", "g7", OverallStatus.NO_KNOWLEDGE_BASE),
    # 지식베이스 둘에 든 그룹은 버전이 있는 쪽만 본다. 버전이 없는 쪽은 색인할 행도 없다.
    Case("버전 있는 쪽만 성공", "g6", OverallStatus.INDEXED, states=(("k2", INDEXED),)),
    Case("버전 있는 쪽 행 없음", "g6", OverallStatus.INGESTING),
    Case("지식베이스 없음 건너뜀", "g4", OverallStatus.SKIPPED, status=DocumentStatus.SKIPPED),
    Case(
        "지식베이스 없음 문서 실패",
        "g4",
        OverallStatus.FAILED,
        status=DocumentStatus.FAILED,
        error_code=ErrorCode.PARSE_FAILED,
        expected_error_code=ErrorCode.PARSE_FAILED,
    ),
    Case("지식베이스 없음 대기", "g4", OverallStatus.WAITING, status=DocumentStatus.RECEIVED),
    Case("지식베이스 없음 지움", "g4", OverallStatus.DELETED, deleted=True),
    Case("지식베이스 없음 지운 원천", "g4", OverallStatus.DELETED, source="지운 원천"),
    Case(
        "문서 실패",
        "g1",
        OverallStatus.FAILED,
        status=DocumentStatus.FAILED,
        error_code=ErrorCode.PARSE_FAILED,
        expected_error_code=ErrorCode.PARSE_FAILED,
    ),
    Case(
        "오류 코드 없는 문서 실패",
        "g1",
        OverallStatus.FAILED,
        status=DocumentStatus.FAILED,
        expected_error_code=ErrorCode.INTERNAL_ERROR,
    ),
    Case("건너뜀", "g1", OverallStatus.SKIPPED, status=DocumentStatus.SKIPPED),
    Case("지움", "g1", OverallStatus.DELETED, deleted=True),
    Case(
        "실패하고 지움",
        "g1",
        OverallStatus.DELETED,
        status=DocumentStatus.FAILED,
        error_code=ErrorCode.PARSE_FAILED,
        deleted=True,
    ),
    Case("지운 원천의 문서", "g1", OverallStatus.DELETED, source="지운 원천"),
)


async def _seed(engine: AsyncEngine) -> tuple[PostgresUnitOfWork, dict[str, UUID]]:
    unit_of_work = PostgresUnitOfWork(engine)
    source, g1 = await seed_source_and_group(unit_of_work, "g1")
    removed = Source(new_id(), "지운 원천", SourceKind.PUSH, NOW)
    groups = {"g1": g1}
    versions: dict[str, IndexVersion] = {}
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_source(removed)
        await transaction.catalog.mark_source_deleted(removed.id, NOW)
        for name in ("g2", "g3", "g4", "g5", "g6", "g7"):
            groups[name] = Group(new_id(), name, "")
            await transaction.catalog.add_group(groups[name])
        # k1: g1과 g2, 현재 버전과 만드는 중인 버전. k2: g2와 g6, 현재 버전. k3: g3, 만드는 중인
        # 버전뿐.
        # k4: g5와 g6, 버전이 하나도 없다. k5: g7, 폐기된 버전뿐이다.
        # g4는 어느 지식베이스에도 들지 않는다.
        # 현재 버전이 아닌 버전은 이름 뒤에 +를 붙여 담는다(k5+는 폐기된 버전이고 시험이 부르지
        # 않는다).
        for name, members, live in (
            ("k1", ("g1", "g2"), (IndexVersionStatus.CURRENT, IndexVersionStatus.BUILDING)),
            ("k2", ("g2", "g6"), (IndexVersionStatus.CURRENT,)),
            ("k3", ("g3",), (IndexVersionStatus.BUILDING,)),
            ("k4", ("g5", "g6"), ()),
            ("k5", ("g7",), (IndexVersionStatus.RETIRED,)),
        ):
            knowledge_base = replace(make_knowledge_base(name), embedding_dimensions=DIMENSIONS)
            await transaction.catalog.add_knowledge_base(knowledge_base)
            for member in members:
                await transaction.catalog.add_group_to_knowledge_base(
                    knowledge_base.id, groups[member].id
                )
            for status in live:
                version = replace(
                    make_index_version(knowledge_base, status), embedding_dimensions=DIMENSIONS
                )
                await transaction.catalog.add_index_version(version)
                await transaction.index.create_version_index(version)
                if status is IndexVersionStatus.CURRENT:
                    await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
                versions[name if status is IndexVersionStatus.CURRENT else name + "+"] = version
    sources = {"default": source, "지운 원천": removed}
    ids: dict[str, UUID] = {}
    for case in CASES:
        document = make_document(
            sources[case.source],
            groups[case.group],
            case.key,
            status=case.status,
            error_code=case.error_code,
            deleted_at=NOW if case.deleted else None,
            skip_reason=SkipReason.NO_TEXT if case.status is DocumentStatus.SKIPPED else None,
        )
        ids[case.key] = document.id
        async with unit_of_work.begin() as transaction:
            await transaction.documents.add(document)
            for name, state in case.states:
                await transaction.index.save_state(_state(document, versions[name], state))
            if case.job is not None:
                await transaction.jobs.enqueue(document.id, new_id(), NOW)
        if case.job in (JobStatus.RUNNING, JobStatus.SUCCEEDED):
            async with unit_of_work.begin() as transaction:
                job = await transaction.jobs.claim("작업자", NOW, 60.0)
                assert job is not None and job.document_id == document.id
                if case.job is JobStatus.SUCCEEDED:
                    await transaction.jobs.finish(job, JobOutcome(JobStatus.SUCCEEDED, None), NOW)
    return unit_of_work, ids


def _state(document: Document, version: IndexVersion, status: IndexStateStatus) -> IndexState:
    return IndexState(
        document_id=document.id,
        index_version_id=version.id,
        status=status,
        chunk_count=0,
        built_content_hash=document.content_hash if status is INDEXED else None,
        error_code=ErrorCode.EMBEDDING_UNAVAILABLE if status is FAILED else None,
        updated_at=NOW,
    )


async def test_문서_조회는_표의_상태와_오류_코드를_낸다(engine: AsyncEngine) -> None:
    unit_of_work, ids = await _seed(engine)

    reports = {case.key: await get_document_report(unit_of_work, ids[case.key]) for case in CASES}

    assert {key: report.overall_status for key, report in reports.items()} == {
        case.key: case.expected for case in CASES
    }
    assert {key: report.overall_error_code for key, report in reports.items()} == {
        case.key: case.expected_error_code for case in CASES
    }


@pytest.mark.parametrize("status", list(OverallStatus))
async def test_목록은_그_상태의_문서만_내고_수도_같다(
    engine: AsyncEngine, status: OverallStatus
) -> None:
    unit_of_work, _ = await _seed(engine)

    page = await list_document_reports(
        unit_of_work,
        state=None,
        overall_statuses=(status,),
        text=None,
        group=None,
        source=None,
        key=None,
        limit=50,
        after=None,
    )

    expected = sorted(case.key for case in CASES if case.expected is status)
    assert sorted(report.document.key for report in page.reports) == expected
    assert {report.overall_status for report in page.reports} == {status}
    assert page.total == len(expected)


@pytest.mark.parametrize(
    "statuses",
    [
        pytest.param(
            tuple(status for status in OverallStatus if status is not OverallStatus.DELETED),
            id="지운 문서를 뺀 여섯",
        ),
        pytest.param(tuple(OverallStatus), id="일곱 모두"),
        pytest.param((OverallStatus.INDEXED, OverallStatus.NO_KNOWLEDGE_BASE), id="둘만"),
    ],
)
async def test_상태를_여럿_고르면_그_상태_문서의_합집합과_수를_낸다(
    engine: AsyncEngine, statuses: tuple[OverallStatus, ...]
) -> None:
    """여섯을 모두 고르는 "모든 상태"는 조건을 이어 붙이지 않고 하나로
    줄이므로(`overall_statuses_condition`) 줄인 길과 상태마다 이은 길이 같은 문서를 내는지 본다."""
    unit_of_work, _ = await _seed(engine)

    page = await list_document_reports(
        unit_of_work,
        state=None,
        overall_statuses=statuses,
        text=None,
        group=None,
        source=None,
        key=None,
        limit=50,
        after=None,
    )

    expected = sorted(case.key for case in CASES if case.expected in statuses)
    assert sorted(report.document.key for report in page.reports) == expected
    assert page.total == len(expected)
