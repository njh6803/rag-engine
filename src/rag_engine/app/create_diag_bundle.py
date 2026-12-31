"""진단 묶음을 짓는 유스케이스(diag-bundle 명세 "층과 의존성", "묶음 파일", "점검의 한도").

서버의 생성 경로와 관리 명령(`diag create`)이 같은 유스케이스를 부른다. 다른 것은 만든 길과 생성
전체의 한도뿐이다. 포트만 부르고, 지금 시각을 내는 함수와 한도와 `--version`의 줄은 인자로 받는다.
시험이 작은 한도를 넣어 실제로 20초나 300초를 기다리지 않게 하려는 것이다. 시계는 `created_at`을
짓는 데만 쓰이고 기다림은 시계를 보지 않는다.

차례는 다음과 같다.

1. 낡은 `.partial`을 먼저 치운다. 치우지 못해도 묶음은 쓴다(쓰지 못해도 치운 것은 그대로다).
2. 점검과 사실 칸 읽기를 함께 돌린다. 데이터베이스 연결이 먼저이고 마이그레이션이 이어서 돌며,
   Qdrant 연결 점검(`app/diag_qdrant.py`)은 데이터베이스를 기다리지 않고 Qdrant에 먼저 묻고, 적힌
   까닭이 더 필요할 때만 지식베이스 보고를 기다린다.
   지식베이스 보고를 읽는 일(색인 점검, 사실 칸 `knowledge_bases`, Qdrant 연결 점검이 나눠
   쓴다)과 사실 칸 읽기
   셋(검색 지연, 로그인 기록, 작업 대기열)과 원천을 읽는 일은 그 둘의 결과를 기다려 읽어도 되는지
   본 뒤에 읽는다. 원천은 한 번만 읽고 원천 폴더 점검과 사실 칸 `sources`가 그 결과를 함께 쓴다.
   임베딩 서버와 리랭커 점검(`app/diag_service_checks.py`)도 그 둘의 결과를 받아 돌고, 막히면
   주소를 읽지 않고 설정의 주소로 물러난다. 관리자 페이지 컨테이너 점검(`app/diag_admin_page.py`)은
   데이터베이스를 읽지 않아 그 둘을 기다리지 않고 처음부터 함께 돈다. 사실 칸 `settings`는
   데이터베이스를 읽지 않으므로 분류를 거친 설정(`CreateDiagBundleDeps.settings`)을 그대로
   싣는다. 생성 전체의 한도가 지나면 끝내지 못한 점검과 사실 칸을 `timed_out`으로 적는다(원천
   폴더 점검은 그때까지 본 원천의 결과를 남긴다). 한도가 지난 호출은 취소하고 기다리지 않으며,
   취소가 듣지 않는 호출은 버려둔다. 뒤늦게 끝난 결과는 쓰지 않는다.
   점검하다 예상하지 못한 오류가 나면 그 점검은 `internal_error`다. 데이터베이스를 읽는 일은 읽기
   하나마다 한도가 따로 있고 (`app/diag_database_read.py`), 넘기면 그 점검이나 사실 칸만
   `timed_out`이다.
3. 점검 결과를 모두 모은 뒤 묶음 하나를 쓴다. 묶음은 늘 쓴다. 점검을 끝내지 못했거나 사실 칸을 읽지
   못해도 그 자리에 까닭을 적는다. 쓰는 일은 스레드에서 돌아 밖에서 취소할 수 없다. 쓰는 중에
   끊기면 끊겼다고 알려, 폴더 어댑터가 최종 이름을 걸기 전이면 임시 파일을 지우고 그만두게 한다.
   이름을 건 뒤에는 그만둘 수 없어 묶음이 남는다.

마이그레이션이 정상이 아니면 제품의 표를 읽지 않는다. 그 판정은 `domain/diag_checks.py`의
`table_read_block`이 낸다. 사실 칸 셋은 `_guarded_fact`가, 원천을 읽는 일은 `app/diag_sources.py`의
`read_sources`가 연결과 마이그레이션의 태스크를 받아 그 결과로 부른다. 지식베이스 보고를 읽는
`_read_knowledge_bases`도 같은 판정으로 읽을지 가르고, 읽은 결과(`KnowledgeBaseRead`)를 색인
점검(`_check_index`)과 사실 칸 `knowledge_bases`와 Qdrant 연결 점검(`check_qdrant`)이 나눠 쓴다.
보고를 한 번만 읽으므로 셋이 서로 다른 답을 내지 않는다. 읽지 못한 사실 칸에는 값 대신
까닭(`{"unavailable": ...}`)을 적는다. 임베딩 서버와 리랭커 점검은 `_read_block`으로 같은 판정을
받는다. 뒤에 더할 읽기와 점검이 같은 방식으로 부른다.

예외의 글은 묶음, 돌려주는 값, 로그 어디에도 싣지 않는다. 남기는 것은 점검의 이름과 예외의 클래스
이름뿐이다(원칙 V). 점검을 끝내지 못한 일의 로그는 부르는 쪽(어댑터 층)이 남긴다. 묶음을 썼으면
`DiagBundleCreated`가, 쓰지 못해 `DiagFolderError`가 올라오면 그 하위 `DiagBundleNotWrittenError`가
같은 정보(점검 결과, 예상하지 못한 오류로 끝난 점검, 치운 임시 파일, 치우지 못한 일)를 싣는다.
"""

import asyncio
import json
import threading
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from rag_engine.app.diag_activity_facts import (
    job_queue_document,
    login_events_document,
    search_latency_document,
    unavailable,
)
from rag_engine.app.diag_admin_page import check_admin_page
from rag_engine.app.diag_database_read import (
    DatabaseReadTimedOutError,
    discard_outcome,
    read_within_limit,
)
from rag_engine.app.diag_index import (
    KnowledgeBaseRead,
    KnowledgeBaseReports,
    ReadBlocked,
    ReadTimedOut,
    ReportsRead,
    index_check,
    knowledge_bases_fact_of,
)
from rag_engine.app.diag_qdrant import check_qdrant
from rag_engine.app.diag_service_checks import check_embedding, check_reranker
from rag_engine.app.diag_sources import SourcesCheck, SourcesRead, read_sources
from rag_engine.domain.diag_activity import (
    LOGIN_EVENTS_DAYS,
    LOGIN_EVENTS_ROW_LIMIT,
    FactName,
)
from rag_engine.domain.diag_bundles import (
    DIAG_BUNDLE_FORMAT,
    DiagBundleVia,
    DiagBundleWritten,
    DiagFolderError,
    iso_utc,
)
from rag_engine.domain.diag_checks import (
    DATABASE_READ_LIMIT_SECONDS,
    CheckName,
    CheckResult,
    CheckStatus,
    ResultCode,
    cause_sentence,
    database_read_timed_out_sentence,
    judge_migration,
    reportable_host,
    status_of,
    table_read_block,
    total_limit_seconds,
)
from rag_engine.domain.diag_settings import SettingsReport, settings_document
from rag_engine.domain.diag_sources import (
    SOURCE_CHECK_CONCURRENCY,
    SOURCE_CHECK_LIMIT_SECONDS,
    sources_fact,
)
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.ports import (
    ConnectionChecker,
    DiagActivityReader,
    DiagBundleFolder,
    SchemaRevisionReader,
    SearchCopyProbe,
    ServiceAddressReader,
    ServiceReach,
    SourceSnapshotReader,
)
from rag_engine.domain.service_reach import REACH_LIMIT_SECONDS

type CheckRunner = Callable[[], Awaitable[CheckResult]]
type FactReader = Callable[[], Awaitable[JsonValue]]
type CheckOutcome = tuple[CheckResult, CheckFailure | None]
type FactOutcome = tuple[JsonValue, CheckFailure | None]

# 사실 칸을 묶음에 적는 차례(명세 "묶음 파일"). 릴리스는 늘 첫째이고 나머지는 읽은 것만 이 차례로
# 적는다. 칸을 더하는 티켓이 자기 이름을 이 차례에 이미 둔 자리로 채운다.
SOURCES_FACT: Final = "sources"
SETTINGS_FACT: Final = "settings"
FACT_ORDER: Final = (
    "knowledge_bases",
    SOURCES_FACT,
    FactName.SEARCH_LATENCY.value,
    FactName.LOGIN_EVENTS.value,
    SETTINGS_FACT,
    FactName.JOB_QUEUE.value,
)


@dataclass(frozen=True, slots=True)
class CreateDiagBundleDeps:
    """묶음을 짓는 데 드는 포트와 설정에서 읽은 값. `database_url`은 닿아 볼 데이터베이스 주소이고
    묶음에는 호스트와 포트만 실린다. `schema`는 데이터베이스의 모양 번호를 읽는 포트이고
    `migration_chain`은 이 릴리스의 마이그레이션 번호를 오래된 것부터 끝까지 담은 목록이다.
    `activity`는 검색 지연, 로그인 기록, 작업 대기열을 읽는 포트다. `sources`는 원천과 원천마다의
    동기화 기록을 읽는 포트이고 `connectors`는 원천의 연결 확인을 돌리는 포트다(커넥터 레지스트리가
    그대로 맞는다). `knowledge_base_reports`는 지식베이스 보고를 읽는 일이다. 대시보드와
    지식베이스 화면과 같은 보고에 검색 사본을 더 읽는 유스케이스
    (`list_knowledge_base_reports_with_search_copy`)를 묶어 넘겨 화면과 묶음이 다른 답을 내지 않게
    한다. `addresses`는 임베딩 서버와 리랭커의 주소를 지식베이스에서
    읽는 포트이고, `search_copy`는 Qdrant에 물어 보는 검색 사본의 포트다(호스트와 포트와 버전만
    묶음에 실린다). `default_embedding_url`과 `default_reranker_url`은 그 주소를 읽지 못할 때 물러날
    설정의 주소다. `admin_page_url`은 서버에서 관리자 페이지 컨테이너에 닿는 설정의 주소이고
    `settings`는 분류를 거친 설정이다(`adapters/diag_settings.py`가 만든다). `release`는
    `--version`이 찍는 줄이다. `clock`은 지금 시각을 내는 함수다."""

    reach: ServiceReach
    folder: DiagBundleFolder
    schema: SchemaRevisionReader
    activity: DiagActivityReader
    sources: SourceSnapshotReader
    connectors: ConnectionChecker
    knowledge_base_reports: KnowledgeBaseReports
    migration_chain: Sequence[str]
    addresses: ServiceAddressReader
    search_copy: SearchCopyProbe
    database_url: str
    default_embedding_url: str | None
    default_reranker_url: str | None
    admin_page_url: str | None
    settings: SettingsReport
    release: Sequence[str]
    clock: Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class CheckFailure:
    """예상하지 못한 오류로 끝난 점검이나 사실 칸. 이름과 예외의 클래스 이름만 든다."""

    name: CheckName | FactName
    error_class: str


@dataclass(frozen=True, slots=True)
class DiagBundleCreated:
    """묶음을 쓴 결과. `size_bytes`는 쓴 파일의 크기이고 `removed_partials`는 이 생성이 시작하며
    치운 낡은 임시 파일의 이름이다. `partial_cleanup_failed`가 참이면 치우려다 폴더를 훑지
    못했다."""

    written: DiagBundleWritten
    size_bytes: int
    checks: tuple[CheckResult, ...]
    failures: tuple[CheckFailure, ...] = ()
    removed_partials: tuple[str, ...] = ()
    partial_cleanup_failed: bool = False


class DiagBundleNotWrittenError(DiagFolderError):
    """점검은 끝났으나 묶음을 쓰지 못했다. 부르는 쪽이 점검별 로그와 낡은 임시 파일을 치우지 못한
    일의 로그를 쓰지 못한 묶음에도 남기도록 점검 결과를 싣는다. 원인 문장과 `details`는 싣지 않고
    폴더 오류의 글도 옮기지 않는다(원칙 V). `DiagFolderError`이므로 쓰지 못한 일만 아는 쪽은 그대로
    받는다."""

    def __init__(
        self,
        *,
        checks: tuple[CheckResult, ...],
        failures: tuple[CheckFailure, ...],
        removed_partials: tuple[str, ...],
        partial_cleanup_failed: bool,
    ) -> None:
        super().__init__("진단 묶음을 쓰지 못했다")
        self.checks = checks
        self.failures = failures
        self.removed_partials = removed_partials
        self.partial_cleanup_failed = partial_cleanup_failed


async def create_diag_bundle(
    deps: CreateDiagBundleDeps,
    via: DiagBundleVia,
    *,
    total_limit: float | None = None,
    check_limit: float = REACH_LIMIT_SECONDS,
    read_limit: float = DATABASE_READ_LIMIT_SECONDS,
    source_limit: float = SOURCE_CHECK_LIMIT_SECONDS,
    source_concurrency: int = SOURCE_CHECK_CONCURRENCY,
) -> DiagBundleCreated:
    """묶음 하나를 짓고 묶음 폴더에 쓴다. `total_limit`(초)은 생성 전체의 한도이고 비우면 만든 길의
    기본값(화면 20초, 명령 300초)이다. `check_limit`은 다른 서비스에 닿아 보는 점검마다의 한도이고
    `read_limit`은 데이터베이스를 읽는 일 하나마다의 한도다. `source_limit`은 원천 하나의 연결
    확인을 기다리는 한도이고 `source_concurrency`는 한 번에 함께 보는 원천의 수다. 묶음을 쓰지
    못하면 점검 결과를 실은 `DiagBundleNotWrittenError`(`DiagFolderError`)를 올린다."""
    limits = _Limits(
        total=total_limit_seconds(via) if total_limit is None else total_limit,
        check=check_limit,
        read=read_limit,
        source=source_limit,
        source_concurrency=source_concurrency,
    )
    created_at = deps.clock()
    removed, cleanup_failed = await _remove_stale_partials(deps.folder)
    checks, facts, failures = await _run_checks(deps, via, created_at, limits)

    def render(moment: datetime) -> bytes:
        return render_bundle(moment, via, checks, deps.release, facts)

    # 쓰는 일은 스레드에서 돌아 밖에서 취소할 수 없다. 끊기면 그 사실을 알려, 어댑터가 최종 이름을
    # 걸기 전에 그만두게 한다(명세 "관리 명령").
    abandoned = threading.Event()
    try:
        written = await asyncio.to_thread(
            deps.folder.write, created_at, via, render, abandoned.is_set
        )
    except asyncio.CancelledError:
        abandoned.set()
        raise
    except DiagFolderError:
        # 폴더 오류의 글은 옮기지 않는다. 점검 결과는 쓰지 못한 묶음의 로그에 쓰이도록 싣는다.
        raise DiagBundleNotWrittenError(
            checks=checks,
            failures=failures,
            removed_partials=removed,
            partial_cleanup_failed=cleanup_failed,
        ) from None
    # 이름이 겹쳐 시각이 늦춰졌으면 늦춘 시각으로 지은 내용이 쓰였다. 같은 입력에서 같은 바이트가
    # 나오므로 그 시각으로 다시 지어 크기를 낸다.
    size_bytes = len(render(written.name.created_at))
    return DiagBundleCreated(
        written=written,
        size_bytes=size_bytes,
        checks=checks,
        failures=failures,
        removed_partials=removed,
        partial_cleanup_failed=cleanup_failed,
    )


def render_bundle(
    created_at: datetime,
    via: DiagBundleVia,
    checks: Sequence[CheckResult],
    release: Sequence[str],
    facts: Mapping[str, JsonValue],
) -> bytes:
    """묶음 파일의 내용. UTF-8이고 두 칸씩 들여쓴 JSON이며 한글을 `\\u` 꼴로 바꾸지 않는다. 맨 위
    칸의 차례는 `format`, `created_at`, `created_via`, `checks`이고 이어서 사실 칸이다. 사실 칸은
    릴리스가 먼저이고 `facts`에 든 것을 `FACT_ORDER`의 차례로 적는다. `created_at`은 파일 이름에 든
    시각이다. 같은 입력에서 같은 바이트가 나온다."""
    document: dict[str, JsonValue] = {
        "format": DIAG_BUNDLE_FORMAT,
        "created_at": iso_utc(created_at),
        "created_via": via.value,
        "checks": [_check_document(check) for check in checks],
        "release": list(release),
    }
    for name in FACT_ORDER:
        if name in facts:
            document[name] = facts[name]
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _check_document(check: CheckResult) -> dict[str, JsonValue]:
    return {
        "name": check.name.value,
        "status": check.status.value,
        "code": check.code.value,
        "message": check.message,
        "details": dict(check.details),
    }


async def _remove_stale_partials(folder: DiagBundleFolder) -> tuple[tuple[str, ...], bool]:
    """낡은 임시 파일을 치운다. 폴더를 훑지 못하면 치운 것 없이 실패를 알리고 넘어간다. 쓰기가
    가능하면 묶음은 써야 하기 때문이다."""
    try:
        return await asyncio.to_thread(folder.remove_stale_partials), False
    except DiagFolderError:
        return (), True


@dataclass(frozen=True, slots=True)
class _Limits:
    """점검에 거는 한도와 동시 수. `total`은 생성 전체, `check`는 다른 서비스에 닿아 보는 점검마다,
    `read`는 데이터베이스를 읽는 일 하나마다, `source`는 원천 하나의 연결 확인이다."""

    total: float
    check: float
    read: float
    source: float
    source_concurrency: int


type _CheckTask = asyncio.Task[tuple[CheckResult, CheckFailure | None]]


async def _run_checks(
    deps: CreateDiagBundleDeps, via: DiagBundleVia, created_at: datetime, limits: _Limits
) -> tuple[tuple[CheckResult, ...], dict[str, JsonValue], tuple[CheckFailure, ...]]:
    """점검과 데이터베이스를 읽는 사실 칸을 함께 돌려 결과를 모은다. 점검은 점검의 차례대로, 사실
    칸은 이름과 값의 짝으로 모은다. 데이터베이스 연결이 먼저이고 마이그레이션은 그 결과를 받아
    이어서 돌며, 사실 칸은 둘의 결과를 받아 읽어도 되는지 본 뒤 읽는다. 색인 점검과 사실 칸
    `knowledge_bases`와 Qdrant 연결 점검은 지식베이스 보고를 한 번 읽고 나눠 쓰고, 원천 폴더 점검과
    사실 칸 `sources`는 원천을 한 번 읽고 나눠 쓴다. 임베딩 서버와 리랭커 점검은 연결과
    마이그레이션의 결과를 받아 이어서 돈다. 생성 전체의 한도가 지나면 끝내지 못한 점검과 사실
    칸을 `timed_out`으로 적고 그 호출은 취소하되 기다리지 않는다. 원천 폴더 점검만은 그때까지 본
    원천의 결과를 남긴다."""
    database: _CheckTask = asyncio.create_task(
        _guarded(CheckName.DATABASE, lambda: _check_database(deps, limits.check))
    )
    migration: _CheckTask = asyncio.create_task(
        _guarded(CheckName.MIGRATION, lambda: _check_migration(deps, database, limits.read))
    )
    # 두 결과를 기다리는 일은 태스크로 띄운다. 읽기가 첫 기다림에서 끊겨도 코루틴이 기다려지지 않은
    # 채로 버려지지 않게 하려는 것이다.
    connection_result = asyncio.ensure_future(_result_of(database))
    migration_result = asyncio.ensure_future(_result_of(migration))
    sources_read = asyncio.create_task(
        read_sources(
            deps.sources,
            connection=connection_result,
            migration=migration_result,
            limit=limits.read,
        )
    )
    # 두 소비자가 모두 끊겨도 읽기의 오류를 어디에도 싣지 않는다.
    sources_read.add_done_callback(discard_outcome)
    sources_run = SourcesCheck(
        deps.connectors,
        via=via,
        concurrency=limits.source_concurrency,
        limit=limits.source,
    )
    sources: _CheckTask = asyncio.create_task(
        _guarded(CheckName.SOURCES, lambda: _check_sources(sources_run, sources_read))
    )
    sources_fact_task = asyncio.create_task(_sources_fact(sources_read))
    knowledge_bases = asyncio.create_task(
        _read_knowledge_bases(deps, database, migration, limits.read)
    )
    qdrant: _CheckTask = asyncio.create_task(
        _guarded(
            CheckName.QDRANT,
            lambda: check_qdrant(deps.search_copy, knowledge_bases, limit_seconds=limits.check),
        )
    )
    index: _CheckTask = asyncio.create_task(
        _guarded(CheckName.INDEX, lambda: _check_index(knowledge_bases))
    )
    embedding: _CheckTask = asyncio.create_task(
        _guarded(CheckName.EMBEDDING, lambda: _check_embedding(deps, database, migration, limits))
    )
    reranker: _CheckTask = asyncio.create_task(
        _guarded(CheckName.RERANKER, lambda: _check_reranker(deps, database, migration, limits))
    )
    # 관리자 페이지 컨테이너 점검은 데이터베이스를 읽지 않으므로 앞 점검을 기다리지 않고 처음부터
    # 함께 돈다.
    admin_page: _CheckTask = asyncio.create_task(
        _guarded(
            CheckName.ADMIN_PAGE,
            lambda: check_admin_page(deps.reach, deps.admin_page_url, limit=limits.check),
        )
    )
    activity = {
        name: asyncio.create_task(_guarded_fact(name, read, database, migration, limits.read))
        for name, read in _activity_readers(deps, created_at).items()
    }
    named = [
        (CheckName.DATABASE, database),
        (CheckName.MIGRATION, migration),
        (CheckName.QDRANT, qdrant),
        (CheckName.INDEX, index),
        (CheckName.EMBEDDING, embedding),
        (CheckName.RERANKER, reranker),
        (CheckName.SOURCES, sources),
        (CheckName.ADMIN_PAGE, admin_page),
    ]
    try:
        await asyncio.wait(
            [
                database,
                migration,
                knowledge_bases,
                qdrant,
                index,
                embedding,
                reranker,
                sources,
                admin_page,
                sources_fact_task,
                *activity.values(),
            ],
            timeout=limits.total,
        )
    finally:
        # 끊겼거나 한도가 지났다. 끝나지 않은 호출을 취소하고 기다리지 않는다.
        pending = (
            database,
            migration,
            knowledge_bases,
            qdrant,
            index,
            embedding,
            reranker,
            sources,
            admin_page,
            sources_fact_task,
            sources_read,
            connection_result,
            migration_result,
            *activity.values(),
        )
        for task in pending:
            if not task.done():
                task.cancel()
    finished = [
        task.result()
        if task.done() and not task.cancelled()
        else (_interrupted(name, via, sources_run), None)
        for name, task in named
    ]
    read_facts = {
        name.value: task.result()
        if task.done() and not task.cancelled()
        else (unavailable(ResultCode.TIMED_OUT), None)
        for name, task in activity.items()
    }
    results = tuple(result for result, _ in finished)
    sources_outcome: FactOutcome = (
        sources_fact_task.result()
        if sources_fact_task.done() and not sources_fact_task.cancelled()
        else (unavailable(ResultCode.TIMED_OUT), None)
    )
    failures = tuple(
        failure
        for _, failure in [*finished, *read_facts.values(), sources_outcome]
        if failure is not None
    )
    facts = {name: value for name, (value, _) in read_facts.items()}
    facts["knowledge_bases"] = _knowledge_bases_fact(knowledge_bases)
    facts[SOURCES_FACT] = sources_outcome[0]
    # 설정은 데이터베이스를 읽지 않고 이미 분류를 거친 값이라 늘 실린다.
    facts[SETTINGS_FACT] = settings_document(deps.settings)
    return results, facts, failures


def _activity_readers(
    deps: CreateDiagBundleDeps, created_at: datetime
) -> dict[FactName, FactReader]:
    """데이터베이스가 쌓은 활동 기록 셋을 읽어 묶음의 글로 바꾸는 읽기. 기간은 모두 묶음의
    `created_at`을 끝으로 센다."""

    async def search_latency() -> JsonValue:
        return search_latency_document(await deps.activity.read_search_latency(created_at))

    async def login_events() -> JsonValue:
        since = created_at - timedelta(days=LOGIN_EVENTS_DAYS)
        report = await deps.activity.read_login_events(since, LOGIN_EVENTS_ROW_LIMIT)
        return login_events_document(report)

    async def job_queue() -> JsonValue:
        return job_queue_document(await deps.activity.read_job_queue(created_at))

    return {
        FactName.SEARCH_LATENCY: search_latency,
        FactName.LOGIN_EVENTS: login_events,
        FactName.JOB_QUEUE: job_queue,
    }


async def _guarded_fact(
    name: FactName,
    read: FactReader,
    database: asyncio.Task[CheckOutcome],
    migration: asyncio.Task[CheckOutcome],
    read_limit: float,
) -> FactOutcome:
    """사실 칸 하나를 읽어 값과 실패를 낸다. 연결이나 마이그레이션이 정상이 아니면 읽지 않고 그
    까닭을 적는다. 읽는 일이 한도를 넘기면 `timed_out`이고, 예상하지 못한 오류는 `internal_error`로
    바꾸며 실패에 이름과 예외의 클래스 이름만 싣는다(예외의 글은 읽지 않는다). 앞 점검의 태스크는
    `shield`로 기다려, 이 칸만 취소돼도 다른 칸과 점검이 취소되지 않게 한다."""
    connection, _ = await asyncio.shield(database)
    migrated, _ = await asyncio.shield(migration)
    blocked = table_read_block(connection, migrated)
    if blocked is not None:
        return unavailable(blocked), None
    try:
        return await read_within_limit(read, read_limit), None
    except DatabaseReadTimedOutError:
        return unavailable(ResultCode.TIMED_OUT), None
    except Exception as error:
        return unavailable(ResultCode.INTERNAL_ERROR), CheckFailure(name, type(error).__name__)


async def _result_of(task: _CheckTask) -> CheckResult:
    """다른 점검의 태스크가 끝나기를 기다려 그 결과를 낸다. `shield`로 기다려, 기다리는 쪽이
    취소돼도 그 점검이 같이 취소되지 않게 한다."""
    result, _ = await asyncio.shield(task)
    return result


def _interrupted(name: CheckName, via: DiagBundleVia, sources_run: SourcesCheck) -> CheckResult:
    """끊긴 점검의 결과. 원천 폴더 점검은 그때까지 본 원천이 있으면 그 결과를 남긴다."""
    if name is CheckName.SOURCES:
        partial = sources_run.partial_result()
        if partial is not None:
            return partial
    return _timed_out(name, via)


def _knowledge_bases_fact(task: asyncio.Task[KnowledgeBaseRead]) -> JsonValue:
    """보고를 읽는 태스크의 결과가 사실 칸 `knowledge_bases`에 적는 값. 끝내지 못했으면 생성 전체의
    한도가 찬 것이고, 오류로 끝났으면 `internal_error`다. 읽기 자체가 실패한 오류는 점검 쪽이 같은
    읽기를 기다리다 예외의 클래스 이름으로 이미 기록하므로 여기서는 읽지 않고 까닭만 적는다. 읽은
    값을 칸으로 옮기다 예상하지 못한 오류가 나도 묶음은 써야 하므로 그 칸만 `internal_error`로
    적는다. 이 갈래의 오류는 칸에만 남고 점검의 실패 기록과 로그에는 오르지 않는다."""
    if not task.done() or task.cancelled():
        return unavailable(ResultCode.TIMED_OUT)
    if task.exception() is not None:
        return unavailable(ResultCode.INTERNAL_ERROR)
    try:
        return knowledge_bases_fact_of(task.result())
    except Exception:
        return unavailable(ResultCode.INTERNAL_ERROR)


async def _guarded(name: CheckName, runner: CheckRunner) -> tuple[CheckResult, CheckFailure | None]:
    """점검 하나를 돌려 결과와 실패를 낸다. 예상하지 못한 오류는 `internal_error`로 바꾸고 실패에
    점검의 이름과 예외의 클래스 이름만 싣는다. 예외의 글은 읽지 않는다."""
    try:
        return await runner(), None
    except Exception as error:
        result = CheckResult(
            name=name,
            status=CheckStatus.UNCHECKED,
            code=ResultCode.INTERNAL_ERROR,
            message=cause_sentence(ResultCode.INTERNAL_ERROR),
            details={},
        )
        return result, CheckFailure(name, type(error).__name__)


def _timed_out(name: CheckName, via: DiagBundleVia) -> CheckResult:
    return CheckResult(
        name=name,
        status=CheckStatus.UNCHECKED,
        code=ResultCode.TIMED_OUT,
        message=cause_sentence(ResultCode.TIMED_OUT, via=via),
        details={},
    )


def _blocked(name: CheckName, code: ResultCode) -> CheckResult:
    """앞 점검이 막아 제품의 표를 읽지 않은 점검의 결과. `code`는 `blocked_by_database`나
    `blocked_by_migration`이다. 읽어 본 사실이 없어 `details`는 빈 객체다."""
    return CheckResult(
        name=name, status=status_of(code), code=code, message=cause_sentence(code), details={}
    )


async def _check_sources(run: SourcesCheck, read_task: asyncio.Task[SourcesRead]) -> CheckResult:
    """원천 폴더 점검. 원천을 읽는 일의 결과를 `shield`로 기다린다(사실 칸과 함께 쓰는 읽기라 이
    점검이 취소돼도 읽기가 같이 취소되지 않게 한다). 제품의 표를 읽어도 되는지 본 판정이 막았으면
    읽지 않은 것으로 적고, 읽는 일이 한도를 넘겼으면 이 점검만 `timed_out`이다."""
    try:
        read = await asyncio.shield(read_task)
    except DatabaseReadTimedOutError:
        return _read_timed_out(CheckName.SOURCES)
    if read.block is not None:
        return _blocked(CheckName.SOURCES, read.block)
    return await run.run(read.snapshots)


async def _sources_fact(read_task: asyncio.Task[SourcesRead]) -> FactOutcome:
    """사실 칸 `sources`의 값과 실패. 읽지 못한 까닭이 있으면 `{"unavailable": 까닭}`을 낸다. 예외의
    글은 읽지 않는다. 읽는 일의 오류는 같은 읽기를 쓰는 원천 폴더 점검이 이미 실패로 남기므로
    여기서는 싣지 않고, 칸을 짓다 난 오류만 이름과 예외의 클래스 이름을 실패로 싣는다."""
    try:
        read = await asyncio.shield(read_task)
    except DatabaseReadTimedOutError:
        return unavailable(ResultCode.TIMED_OUT), None
    except Exception:
        return unavailable(ResultCode.INTERNAL_ERROR), None
    if read.block is not None:
        return unavailable(read.block), None
    try:
        return sources_fact(read.snapshots), None
    except Exception as error:
        return unavailable(ResultCode.INTERNAL_ERROR), CheckFailure(
            CheckName.SOURCES, type(error).__name__
        )


def _read_timed_out(name: CheckName) -> CheckResult:
    """데이터베이스를 읽는 일이 읽기 하나의 한도를 넘긴 점검의 결과."""
    code = ResultCode.TIMED_OUT
    return CheckResult(
        name=name,
        status=status_of(code),
        code=code,
        message=database_read_timed_out_sentence(),
        details={},
    )


async def _check_migration(
    deps: CreateDiagBundleDeps,
    database: asyncio.Task[tuple[CheckResult, CheckFailure | None]],
    read_limit: float,
) -> CheckResult:
    """데이터베이스에 적힌 모양 번호를 읽어 이 릴리스의 마이그레이션 사슬과 견준다. 데이터베이스
    연결이 정상이 아니면 읽지 않고 막힌 것으로 적는다. 읽는 일이 한도를 넘기면 이 점검만
    `timed_out`이다. `details`는 적힌 번호(없으면 `null`)와 사슬의 끝이다. 연결 점검 태스크는
    `shield`로 기다린다. 이 점검만 취소돼도 같이 기다리는 다른 점검과 연결 점검의 결과가 취소되지
    않게 하려는 것이다."""
    connection, _ = await asyncio.shield(database)
    if connection.status is not CheckStatus.OK:
        return _blocked(CheckName.MIGRATION, ResultCode.BLOCKED_BY_DATABASE)
    try:
        applied = await read_within_limit(deps.schema.read_schema_revision, read_limit)
    except DatabaseReadTimedOutError:
        return _read_timed_out(CheckName.MIGRATION)
    expected = deps.migration_chain[-1]
    code = judge_migration(applied, deps.migration_chain)
    return CheckResult(
        name=CheckName.MIGRATION,
        status=status_of(code),
        code=code,
        message=cause_sentence(code, applied=applied, expected=expected),
        details={"applied": applied, "expected": expected},
    )


async def _read_knowledge_bases(
    deps: CreateDiagBundleDeps,
    database: asyncio.Task[tuple[CheckResult, CheckFailure | None]],
    migration: asyncio.Task[tuple[CheckResult, CheckFailure | None]],
    read_limit: float,
) -> KnowledgeBaseRead:
    """연결과 마이그레이션 점검이 끝나기를 기다린 뒤, 제품의 표를 읽어도 되면 지식베이스 보고를
    한 번 읽는다. 색인 점검과 사실 칸과 Qdrant 연결 점검이 이 결과를 나눠 쓴다. 두 점검 태스크는
    `_check_migration`처럼 `shield`로 기다린다. 이 읽기만 취소돼도 다른 점검의 결과가 취소되지 않게
    하는 방어다. 지금은 생성 전체의 한도가 모든 태스크를 함께 취소하므로 있든 없든 결과가 같다. 읽는
    일이 한도를 넘기면 `ReadTimedOut`이고, 읽다 낸 오류는 그대로 올라온다."""
    connection, _ = await asyncio.shield(database)
    migrated, _ = await asyncio.shield(migration)
    blocked = table_read_block(connection, migrated)
    if blocked is not None:
        return ReadBlocked(blocked)
    try:
        reports = await read_within_limit(deps.knowledge_base_reports, read_limit)
    except DatabaseReadTimedOutError:
        return ReadTimedOut()
    return ReportsRead(tuple(reports))


async def _check_index(read: asyncio.Task[KnowledgeBaseRead]) -> CheckResult:
    """지식베이스 보고를 읽은 결과로 색인 점검의 결과를 낸다. 읽기를 `shield`로 기다려, 이 점검만
    취소돼도 같은 읽기를 나눠 쓰는 사실 칸이 취소되지 않게 하는 방어다. 지금은 한도가 모든 태스크를
    함께 취소하므로 있든 없든 결과가 같다."""
    outcome = await asyncio.shield(read)
    if isinstance(outcome, ReportsRead):
        return index_check(outcome.reports)
    if isinstance(outcome, ReadBlocked):
        return _blocked(CheckName.INDEX, outcome.code)
    return _read_timed_out(CheckName.INDEX)


async def _read_block(database: _CheckTask, migration: _CheckTask) -> ResultCode | None:
    """제품의 표를 읽어도 되는지의 판정. 앞 점검의 태스크를 `shield`로 기다려, 이 점검만 취소돼도
    같이 기다리는 다른 점검의 결과가 취소되지 않게 한다."""
    connection, _ = await asyncio.shield(database)
    schema, _ = await asyncio.shield(migration)
    return table_read_block(connection, schema)


async def _check_embedding(
    deps: CreateDiagBundleDeps, database: _CheckTask, migration: _CheckTask, limits: _Limits
) -> CheckResult:
    """임베딩 서버의 `/health`에 닿아 본다(`app/diag_service_checks.py`)."""
    return await check_embedding(
        block=await _read_block(database, migration),
        addresses=deps.addresses,
        reach=deps.reach,
        default_url=deps.default_embedding_url,
        check_limit=limits.check,
        read_limit=limits.read,
    )


async def _check_reranker(
    deps: CreateDiagBundleDeps, database: _CheckTask, migration: _CheckTask, limits: _Limits
) -> CheckResult:
    """리랭커의 `/health`에 닿아 본다(`app/diag_service_checks.py`)."""
    return await check_reranker(
        block=await _read_block(database, migration),
        addresses=deps.addresses,
        reach=deps.reach,
        default_url=deps.default_reranker_url,
        check_limit=limits.check,
        read_limit=limits.read,
    )


async def _check_database(deps: CreateDiagBundleDeps, check_limit: float) -> CheckResult:
    """설정의 데이터베이스 주소로 닿아 본다. 묶음에 싣는 것은 호스트와 포트와 갈래뿐이다. 사용자
    이름, 비밀번호, 데이터베이스 이름, 질의 인자는 싣지 않는다."""
    reached = await deps.reach.reach_database(deps.database_url, limit=check_limit)
    host = reportable_host(reached.host, url=deps.database_url)
    # 호스트를 싣지 못하는 주소는 비밀번호의 일부가 호스트와 포트로 읽힌 것일 수 있다
    # (`rag:pa@ss:6543/x@db`는 호스트 `ss`, 포트 `6543`). 호스트를 알 수 없을 때의 약속인
    # 빈 글자와 0을 따라 포트도 0으로 닫는다.
    port = reached.port if host else 0
    details: Mapping[str, JsonValue] = {
        "host": host,
        "port": port,
        "stage": None if reached.reason is None else reached.reason.value,
    }
    if reached.reason is None:
        return CheckResult(
            name=CheckName.DATABASE,
            status=CheckStatus.OK,
            code=ResultCode.OK,
            message=cause_sentence(ResultCode.OK),
            details=details,
        )
    return CheckResult(
        name=CheckName.DATABASE,
        status=CheckStatus.PROBLEM,
        code=ResultCode.DATABASE_UNREACHABLE,
        message=cause_sentence(
            ResultCode.DATABASE_UNREACHABLE,
            host=host,
            port=port,
            reason=reached.reason,
        ),
        details=details,
    )
