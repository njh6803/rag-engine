"""HTTP 표면을 짓는다. REST 와 MCP 를 한 FastAPI 앱이 연다(ADR 0005).

`assemble_app`이 설정 객체를 받아 엔진, 작업 단위, 어댑터를 만들고 REST 경로와 MCP 하위 앱을 붙인다.
`create_app`이 그 앱 바깥에 순수 ASGI 미들웨어 둘(요청 문맥, 인증)을 씌운다(명세 "층, 패키지, 조립",
ADR 0014). 계약 파일을 내보내는 쪽(`server.contract`)은 미들웨어 없이 `assemble_app`만 쓴다.
"""

import asyncio
import logging
import os
import socket
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.routing import BaseRoute
from starlette.types import ASGIApp

from rag_engine.adapters import disk_space
from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.blob_store import LocalBlobStore
from rag_engine.adapters.claude_judge import PROMPT_VERSION
from rag_engine.adapters.connectors.registry import EntryPointConnectorRegistry
from rag_engine.adapters.diag_bundle_folder import LocalDiagBundleFolder
from rag_engine.adapters.diag_settings import diag_settings_report
from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.judge_settings import installed_judge_settings
from rag_engine.adapters.kiwi import estimate_query_style, tokenize_keywords
from rag_engine.adapters.log_format import configure_logging, log_event
from rag_engine.adapters.login_token_codec import PyJwtLoginTokenCodec
from rag_engine.adapters.password_hasher import Argon2PasswordHasher
from rag_engine.adapters.postgres.database_url import database_name
from rag_engine.adapters.postgres.diag_activity_reader import PostgresDiagActivityReader
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.adapters.postgres.migrate import revision_chain
from rag_engine.adapters.postgres.schema_revision import PostgresSchemaRevisionReader
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.adapters.postgres.service_addresses import PostgresServiceAddressReader
from rag_engine.adapters.postgres.source_snapshot import PostgresSourceSnapshotReader
from rag_engine.adapters.postgres.token_store import PostgresTokenStore
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.adapters.release_number import release_number
from rag_engine.adapters.schedule import CronsimScheduleCalculator
from rag_engine.adapters.service_reach import SocketServiceReach
from rag_engine.adapters.settings import Settings
from rag_engine.adapters.tei import TeiEmbedderPool, TeiRerankerPool, model_server_client
from rag_engine.app.admin_knowledge_bases import list_knowledge_base_reports_with_search_copy
from rag_engine.app.backup_schedules import BackupSchedules
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.app.create_diag_bundle import CreateDiagBundleDeps
from rag_engine.app.evaluation_schedules import EvaluationSchedules
from rag_engine.app.installation import RerankerServer
from rag_engine.app.login import LoginPolicy
from rag_engine.app.pull_sources import PullSources
from rag_engine.app.search import SearchDeps, settle_timing_writes
from rag_engine.app.signing_key import SigningKeyReader, stored_signing_key_reader
from rag_engine.app.source_folders import SourceFolders
from rag_engine.domain.errors import (
    CsvInvalidError,
    ErrorCode,
    EvaluationInProgressError,
    EvidenceRefusedError,
    GroupNotEmptyError,
    InvalidInput,
    RequestError,
    SearchUnavailable,
    TooManyQueriesError,
)
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.ports import (
    ConnectorRegistry,
    FreeSpaceReader,
    PasswordHasher,
    SearchTimingStore,
    ServiceReach,
    TokenStore,
)
from rag_engine.server.account_api import build_account_router
from rag_engine.server.admin_api import build_admin_query_router
from rag_engine.server.admin_backup_api import build_admin_backup_router
from rag_engine.server.admin_backup_schedule_api import build_admin_backup_schedule_router
from rag_engine.server.admin_dashboard_api import build_admin_dashboard_router
from rag_engine.server.admin_diag_bundle_api import build_admin_diag_bundle_router
from rag_engine.server.admin_document_api import build_admin_document_router
from rag_engine.server.admin_evaluation_attention_api import (
    build_admin_evaluation_attention_router,
)
from rag_engine.server.admin_evaluation_pair_api import build_admin_evaluation_pair_router
from rag_engine.server.admin_evaluation_query_api import (
    EvaluationOptions,
    build_admin_evaluation_query_router,
)
from rag_engine.server.admin_evaluation_run_api import build_admin_evaluation_run_router
from rag_engine.server.admin_evaluation_schedule_api import (
    build_admin_evaluation_schedule_router,
)
from rag_engine.server.admin_evaluation_set_api import build_admin_evaluation_set_router
from rag_engine.server.admin_group_api import build_admin_group_router
from rag_engine.server.admin_knowledge_base_api import build_admin_knowledge_base_router
from rag_engine.server.admin_release_api import build_admin_release_router
from rag_engine.server.admin_search_api import build_admin_search_router
from rag_engine.server.admin_source_api import build_admin_source_router
from rag_engine.server.auth import AuthMiddleware
from rag_engine.server.auth_api import build_auth_router
from rag_engine.server.ingest_api import build_ingest_router
from rag_engine.server.login_runtime import LoginRuntime
from rag_engine.server.openapi_problems import install_problem_contract
from rag_engine.server.permissions import check_permission
from rag_engine.server.problem_response import (
    csv_invalid_response,
    evaluation_in_progress_response,
    evidence_refused_response,
    group_not_empty_response,
    problem_response,
    search_unavailable_response,
    too_many_queries_response,
    validation_response,
)
from rag_engine.server.problems import ValidationIssue, validation_issue_of
from rag_engine.server.read_tools import register_read_tools
from rag_engine.server.release_info import read_release_info, version_lines
from rag_engine.server.request_context import RequestContextMiddleware, request_id_of
from rag_engine.server.request_names import check_request_names
from rag_engine.server.search_tool import register_search_tool
from rag_engine.server.signing_key_cache import DEFAULT_RELOAD_TIMEOUT_SECONDS, SigningKeyCache
from rag_engine.server.token_api import build_token_router

logger = logging.getLogger(__name__)

# 설정에 적지 않아도 늘 받는 호스트(ADR 0014).
_ALWAYS_ALLOWED_HOSTS = ("localhost", "127.0.0.1")
_BYTES_PER_MB = 1024 * 1024
# 계약 문서(`openapi.json`)의 앞머리. 이 API로 프로그램을 만드는 사람이 가장 먼저 읽는 글이다.
_API_DESCRIPTION = (
    "이 API의 버전은 주소의 `v1`이다. 같은 버전에서 응답의 칸이 늘 수 있고, 정해진 낱말만 오는 "
    "칸(예: `overall_status`, `skip_reason`, `code`)의 낱말도 늘 수 있다. 모르는 칸이나 낱말을 "
    "만나면 오류로 다루지 말고 넘긴다. 요청에는 이 문서에 적힌 이름만 쓴다. 적히지 않은 이름이 "
    "있으면 본문이든 주소 뒤에 붙는 값이든 422로 거절하고, 어느 이름인지 `errors[].loc`에 "
    "적는다. 본문을 받는다고 적히지 않은 요청에 본문을 싣거나, 폼이나 주소 뒤에서 하나만 받는 "
    "이름을 두 번 적거나, 문서 넣기의 칸을 빈 채로 보내도 422다. 이 문서에서 코드를 만들어 주는 "
    "도구는 낱말의 목록을 닫힌 것으로 만들기도 하므로, 그런 도구를 쓰면 모르는 낱말을 받을 "
    "자리를 따로 둔다."
)


def health() -> dict[str, str]:
    return {"status": "ok"}


def allowed_host_patterns(hosts: Sequence[str]) -> list[str]:
    """허용 호스트를 그대로와 `값:*`의 두 꼴로 펼친다. SDK의 `host:*`는 포트가 붙은 Host만 받아서
    기본 포트로 오는 포트 없는 `Host: host`가 421이 되기 때문이다(ADR 0014)."""
    patterns: list[str] = []
    for host in dict.fromkeys([*_ALWAYS_ALLOWED_HOSTS, *hosts]):
        patterns += [host, f"{host}:*"]
    return patterns


def _install_error_handlers(app: FastAPI) -> None:
    async def on_validation_error(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, RequestValidationError)
        # 입력 값(`input`)과 `ctx`는 싣지 않는다(ADR 0015).
        issues = [validation_issue_of(issue) for issue in error.errors()]
        return validation_response(request_id_of(request.scope), issues)

    async def on_invalid_input(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, InvalidInput)
        # 유스케이스는 입력 칸의 이름만 알고, 이 처리기는 그 칸을 요청 본문의 것으로 낸다. 질의 칸의
        # 모양 오류는 그 경로가 `RequestValidationError`(위치 `query`)로 바꿔 올린다.
        issue = ValidationIssue(loc=["body", *error.loc], type=error.kind, msg=str(error))
        return validation_response(request_id_of(request.scope), [issue])

    async def on_group_not_empty(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, GroupNotEmptyError)
        return group_not_empty_response(error, request_id_of(request.scope))

    async def on_too_many_queries(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, TooManyQueriesError)
        return too_many_queries_response(error, request_id_of(request.scope))

    async def on_csv_invalid(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, CsvInvalidError)
        return csv_invalid_response(error, request_id_of(request.scope))

    async def on_evidence_refused(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, EvidenceRefusedError)
        return evidence_refused_response(error, request_id_of(request.scope))

    async def on_evaluation_in_progress(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, EvaluationInProgressError)
        return evaluation_in_progress_response(error, request_id_of(request.scope))

    async def on_search_unavailable(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, SearchUnavailable)
        return search_unavailable_response(error, request_id_of(request.scope))

    async def on_request_error(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, RequestError)
        # 401에는 미들웨어의 401처럼 `WWW-Authenticate`를 싣는다. 글 없이 올린 오류는 `detail`이
        # 없다.
        challenge = (
            {"WWW-Authenticate": "Bearer"} if error.code is ErrorCode.UNAUTHENTICATED else None
        )
        return problem_response(
            error.code,
            request_id_of(request.scope),
            detail=str(error) or None,
            headers=challenge,
        )

    async def on_unhandled(request: Request, _error: Exception) -> JSONResponse:
        # 원인 예외는 요청 문맥 미들웨어가 타입과 프레임만 로그에 남긴다. 응답에는 싣지 않는다.
        return problem_response(ErrorCode.INTERNAL_ERROR, request_id_of(request.scope))

    app.add_exception_handler(RequestValidationError, on_validation_error)
    app.add_exception_handler(InvalidInput, on_invalid_input)
    app.add_exception_handler(GroupNotEmptyError, on_group_not_empty)
    app.add_exception_handler(TooManyQueriesError, on_too_many_queries)
    app.add_exception_handler(EvidenceRefusedError, on_evidence_refused)
    app.add_exception_handler(CsvInvalidError, on_csv_invalid)
    app.add_exception_handler(EvaluationInProgressError, on_evaluation_in_progress)
    app.add_exception_handler(SearchUnavailable, on_search_unavailable)
    app.add_exception_handler(RequestError, on_request_error)
    app.add_exception_handler(Exception, on_unhandled)


async def _warm_up_kiwi() -> None:
    """Kiwi 모델을 스레드에서 미리 적재한다. 실패해도 서버가 뜨도록 기록만 남긴다. 적재가 실패하면
    결과를 캐시하지 않으므로 첫 검색이 적재를 다시 시도한다."""
    try:
        await asyncio.to_thread(tokenize_keywords, "준비")
    except Exception as error:
        log_event(logger, "kiwi_warmup_failed", level=logging.ERROR, exception=error)


@dataclass(frozen=True)
class RestAssembly:
    """FastAPI 앱과 그 바깥에 씌울 미들웨어가 쓰는 것이다. 계약 파일은 `app`만 쓴다."""

    app: FastAPI
    token_store: TokenStore
    login: LoginRuntime
    routes: Sequence[BaseRoute]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(
    settings: Settings,
    *,
    connector_registry: ConnectorRegistry | None = None,
    clock: Callable[[], datetime] | None = None,
    hasher: PasswordHasher | None = None,
    signing_key_reader: SigningKeyReader | None = None,
    signing_key_reload_timeout: float | None = None,
    search_timing_store: SearchTimingStore | None = None,
    backup_free_space: FreeSpaceReader | None = None,
    service_reach: ServiceReach | None = None,
) -> ASGIApp:
    """시험이 바꿔 끼우는 자리는 여덟이다. `connector_registry`는 가짜 커넥터와 짧은 한도, `clock`은
    잠금과 유지 시간과 서명 키를 다시 읽는 간격을 움직이는 시계, `hasher`는 견줌에서 멈추거나 부른
    횟수를 세는 가짜 해셔, `signing_key_reader`는 서명 키를 다시 읽는 일을 붙잡거나 실패시키는 가짜,
    `signing_key_reload_timeout`은 그 읽기를 기다리는 한도(초), `search_timing_store`는 쓰지 못하는
    가짜 저장, `backup_free_space`는 백업 폴더의 남은 자리로 정한 값을 내는 함수, `service_reach`는
    진단 묶음의 점검이 데이터베이스에 닿아 보는 일을 붙잡거나 실패시키는 가짜다. 주지 않으면
    entry point로 커넥터를 찾는 레지스트리, 현재 시각(UTC), Argon2id, 저장된 키를 읽는 읽기, 5초,
    PostgreSQL의 검색 시간 표, 운영체제에 묻는 남은 자리, 소켓으로 닿아 보는 어댑터를 쓴다."""
    assembly = assemble_app(
        settings,
        connector_registry=connector_registry,
        clock=clock,
        hasher=hasher,
        signing_key_reader=signing_key_reader,
        signing_key_reload_timeout=signing_key_reload_timeout,
        search_timing_store=search_timing_store,
        backup_free_space=backup_free_space,
        service_reach=service_reach,
    )
    return RequestContextMiddleware(
        AuthMiddleware(assembly.app, assembly.token_store, assembly.login), assembly.routes
    )


def assemble_app(
    settings: Settings,
    *,
    connector_registry: ConnectorRegistry | None = None,
    clock: Callable[[], datetime] | None = None,
    hasher: PasswordHasher | None = None,
    signing_key_reader: SigningKeyReader | None = None,
    signing_key_reload_timeout: float | None = None,
    search_timing_store: SearchTimingStore | None = None,
    backup_free_space: FreeSpaceReader | None = None,
    service_reach: ServiceReach | None = None,
) -> RestAssembly:
    """엔진과 어댑터를 만들고 FastAPI 앱에 REST 경로와 MCP 하위 앱을 붙인다. 미들웨어는 씌우지
    않는다. 엔진은 연결을 늦게 열어서, 데이터베이스가 없어도 계약 파일을 내보낼 수 있다."""
    # MCPServer를 만들기 전에 부른다. 로거를 되찾는 일이라 나중에 만든 핸들러가 앞서지 못하게 한다.
    configure_logging(settings.log_format)
    engine = create_engine(settings.database_url)
    unit_of_work = PostgresUnitOfWork(engine)
    token_store = PostgresTokenStore(engine)
    timing_store = (
        search_timing_store
        if search_timing_store is not None
        else PostgresSearchTimingStore(engine)
    )
    login_clock = clock if clock is not None else _utc_now

    def tei_client(endpoint: str) -> httpx.AsyncClient:
        return model_server_client(endpoint, timeout_seconds=settings.tei_timeout_seconds)

    embedders = TeiEmbedderPool(tei_client, batch_size=settings.tei_batch_size)
    rerankers = TeiRerankerPool(tei_client, batch_size=settings.tei_batch_size)
    # 검색이 후보를 여기서 받고, 재색인 시작이 물러난 버전의 컬렉션을 지운다. 연결은 늦게 열어
    # Qdrant가 없어도 뜬다.
    search_copy = QdrantSearchCopy(
        settings.qdrant_url, settings.qdrant_api_key, database_name(settings.database_url)
    )
    release = release_number()
    mcp = MCPServer(name="rag-engine", version=release)
    search_deps = SearchDeps(
        unit_of_work=unit_of_work,
        embedder_for=embedders,
        reranker_for=rerankers,
        tokenize_keywords=tokenize_keywords,
        search_copy=search_copy,
        candidates=settings.search_candidates,
        max_top_k=settings.search_max_top_k,
        timeout_seconds=settings.search_timeout_seconds,
        timing_store=timing_store,
        now=login_clock,
    )
    register_search_tool(mcp, search_deps, default_top_k=settings.search_default_top_k)
    register_read_tools(mcp, unit_of_work, max_text_chars=settings.document_text_max_chars)
    mcp_app = mcp.streamable_http_app(
        stateless_http=settings.mcp_stateless,
        json_response=settings.mcp_json_response,
        transport_security=TransportSecuritySettings(
            allowed_hosts=allowed_host_patterns(settings.allowed_hosts)
        ),
    )

    login_runtime = LoginRuntime(
        unit_of_work=unit_of_work,
        hasher=hasher if hasher is not None else Argon2PasswordHasher(),
        codec=PyJwtLoginTokenCodec(),
        clock=login_clock,
        signing_keys=SigningKeyCache(
            signing_key_reader
            if signing_key_reader is not None
            else stored_signing_key_reader(unit_of_work),
            login_clock,
            reload_timeout=(
                signing_key_reload_timeout
                if signing_key_reload_timeout is not None
                else DEFAULT_RELOAD_TIMEOUT_SECONDS
            ),
        ),
        policy=LoginPolicy(
            token_lifetime=timedelta(minutes=settings.login_token_minutes),
            idle=timedelta(minutes=settings.login_idle_minutes),
            total=timedelta(minutes=settings.login_total_minutes),
        ),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        # 마운트한 하위 앱의 lifespan 은 돌지 않아 여기서 세션 관리자를 돌린다(ADR 0005). Kiwi 모델
        # 적재(약 1초)는 기동을 막지 않게 스레드에서 미리 한다. 첫 검색이 그 값을 쓴다. 로그인의
        # 부품(해시 전용 스레드, 가짜 해시, 서명 키의 첫 읽기)도 여기서 만들고 내릴 때 닫는다.
        try:
            try:
                await login_runtime.start()
                warmup = asyncio.create_task(_warm_up_kiwi())
                try:
                    async with mcp.session_manager.run():
                        yield
                finally:
                    await warmup
            finally:
                # 종료가 취소로 오거나 서명 키가 없어 `start`가 실패해도 아래 정리가 돈다.
                try:
                    # 끝나지 않은 검색 시간 쓰기를 엔진을 닫기 전에 기다린다(쓰기마다 한도가 있다).
                    await settle_timing_writes()
                    await embedders.aclose()
                finally:
                    try:
                        await rerankers.aclose()
                    finally:
                        try:
                            await search_copy.aclose()
                        finally:
                            await engine.dispose()
        finally:
            login_runtime.close()

    app = FastAPI(
        title="rag-engine", version=release, description=_API_DESCRIPTION, lifespan=lifespan
    )
    _install_error_handlers(app)
    install_problem_contract(app)
    app.add_api_route("/health", health, methods=["GET"], operation_id="get_health")
    token_router = build_token_router(token_store, unit_of_work)
    blob_store = LocalBlobStore(settings.data_dir)
    max_upload_bytes = settings.max_upload_mb * _BYTES_PER_MB
    ingest_router = build_ingest_router(unit_of_work, blob_store, max_upload_bytes)
    admin_query_router = build_admin_query_router(unit_of_work)
    knowledge_base_router = build_admin_knowledge_base_router(
        unit_of_work,
        PostgresIndexMaintenance(engine),
        search_copy,
        compute_index_elements,
        RerankerServer(
            settings.default_reranker_url,
            None if settings.default_reranker_url is None else settings.default_reranker_model,
        ),
        token_store,
    )
    auth_router = build_auth_router(
        login_runtime, unit_of_work, max_upload_mb=settings.max_upload_mb
    )
    account_router = build_account_router(login_runtime)
    # 모든 라우터에 권한 표 검사를 건다. 경로를 찾은 뒤 라우터의 의존성 하나가 표를 본다.
    # 이름 검사는 권한 검사 뒤에 둔다. 권한이 없는 요청에는 어떤 이름이 틀렸는지 알리지 않는다.
    guard = [Depends(check_permission), Depends(check_request_names)]
    app.include_router(token_router, dependencies=guard)
    app.include_router(auth_router, dependencies=guard)
    app.include_router(account_router, dependencies=guard)
    registry = (
        connector_registry if connector_registry is not None else EntryPointConnectorRegistry()
    )
    schedule_calculator = CronsimScheduleCalculator(ZoneInfo(settings.schedule_timezone))
    pull_sources = PullSources(unit_of_work, registry, schedule_calculator)
    admin_source_router = build_admin_source_router(
        unit_of_work,
        pull_sources,
        SourceFolders(unit_of_work, registry),
        settings.deleted_retention_days,
    )
    admin_document_router = build_admin_document_router(
        unit_of_work, blob_store, registry, max_upload_bytes
    )
    backup_folder = LocalBackupFolder(
        settings.backup_dir,
        backup_free_space if backup_free_space is not None else disk_space.free_bytes,
    )
    backup_closing = BackupClosingDeps(
        backup_folder, f"{socket.gethostname()}-{os.getpid()}", float(settings.job_lease_seconds)
    )
    admin_dashboard_router = build_admin_dashboard_router(
        unit_of_work,
        timing_store,
        login_clock,
        backup_closing,
        settings.schedule_timezone,
        search_copy,
    )
    admin_backup_router = build_admin_backup_router(
        unit_of_work, backup_folder, backup_closing, login_clock, settings.schedule_timezone
    )
    admin_backup_schedule_router = build_admin_backup_schedule_router(
        unit_of_work,
        backup_folder,
        BackupSchedules(unit_of_work, schedule_calculator),
        login_clock,
        settings.schedule_timezone,
    )
    # 서버는 판정기를 부르지 않는다. 설정됐는지와 모델의 이름만 화면에 알린다(판정은 작업자가 한다).
    judge_settings = installed_judge_settings(settings)
    admin_evaluation_set_router = build_admin_evaluation_set_router(
        unit_of_work,
        estimate_query_style,
        login_clock,
        max_queries=settings.evaluation_max_queries,
    )
    admin_evaluation_query_router = build_admin_evaluation_query_router(
        unit_of_work,
        estimate_query_style,
        login_clock,
        EvaluationOptions(
            max_queries=settings.evaluation_max_queries,
            retention_days=settings.evaluation_retention_days,
            reranker_installed=settings.default_reranker_url is not None,
            judge_model=None if judge_settings is None else judge_settings.model,
        ),
    )
    admin_evaluation_run_router = build_admin_evaluation_run_router(
        unit_of_work,
        login_clock,
        reranker_installed=settings.default_reranker_url is not None,
        judge_identity=None
        if judge_settings is None
        else JudgeIdentity(judge_settings.model, PROMPT_VERSION),
    )
    admin_evaluation_pair_router = build_admin_evaluation_pair_router(unit_of_work)
    admin_evaluation_schedule_router = build_admin_evaluation_schedule_router(
        EvaluationSchedules(
            unit_of_work, schedule_calculator, judge_configured=judge_settings is not None
        ),
        login_clock,
        settings.schedule_timezone,
    )
    admin_evaluation_attention_router = build_admin_evaluation_attention_router(unit_of_work)
    admin_release_router = build_admin_release_router()
    # 진단 묶음 폴더는 요청을 받을 때마다 보므로(기동 때 보지 않는다) 설정이 없어도 라우터는 선다.
    diag_folder = LocalDiagBundleFolder(settings.diag_dir)
    admin_diag_bundle_router = build_admin_diag_bundle_router(
        diag_folder,
        CreateDiagBundleDeps(
            reach=service_reach if service_reach is not None else SocketServiceReach(),
            folder=diag_folder,
            # 서버가 이미 가진 엔진을 쓴다. 엔진은 아래 lifespan이 닫으므로 읽기 쪽은 닫지 않는다.
            schema=PostgresSchemaRevisionReader(lambda: engine),
            activity=PostgresDiagActivityReader(lambda: engine),
            sources=PostgresSourceSnapshotReader(lambda: engine),
            connectors=registry,
            # 대시보드와 같은 보고를 읽어 화면과 묶음이 다른 답을 내지 않게 한다.
            knowledge_base_reports=lambda: list_knowledge_base_reports_with_search_copy(
                unit_of_work, compute_index_elements
            ),
            migration_chain=revision_chain(),
            addresses=PostgresServiceAddressReader(lambda: engine),
            search_copy=search_copy,
            database_url=settings.database_url,
            default_embedding_url=settings.default_embedding_url,
            default_reranker_url=settings.default_reranker_url,
            admin_page_url=settings.admin_page_url,
            # 돌고 있는 서버가 읽은 설정과 환경 변수다. 작업자의 값은 싣지 못한다.
            settings=diag_settings_report(settings, os.environ),
            release=version_lines(read_release_info()),
            clock=login_clock,
        ),
        settings.schedule_timezone,
    )
    app.include_router(admin_query_router, dependencies=guard)
    admin_group_router = build_admin_group_router(unit_of_work, settings.deleted_retention_days)
    app.include_router(admin_group_router, dependencies=guard)
    admin_search_router = build_admin_search_router(
        search_deps, default_top_k=settings.search_default_top_k
    )
    app.include_router(admin_dashboard_router, dependencies=guard)
    app.include_router(admin_backup_router, dependencies=guard)
    app.include_router(admin_backup_schedule_router, dependencies=guard)
    app.include_router(admin_evaluation_set_router, dependencies=guard)
    app.include_router(admin_evaluation_query_router, dependencies=guard)
    app.include_router(admin_evaluation_run_router, dependencies=guard)
    app.include_router(admin_evaluation_pair_router, dependencies=guard)
    app.include_router(admin_evaluation_schedule_router, dependencies=guard)
    app.include_router(admin_evaluation_attention_router, dependencies=guard)
    app.include_router(admin_release_router, dependencies=guard)
    app.include_router(admin_diag_bundle_router, dependencies=guard)
    app.include_router(admin_search_router, dependencies=guard)
    app.include_router(admin_document_router, dependencies=guard)
    app.include_router(admin_source_router, dependencies=guard)
    app.include_router(knowledge_base_router, dependencies=guard)
    app.include_router(ingest_router, dependencies=guard)
    # 하위 앱은 자기 안에 `/mcp` 경로를 둔다. "/" 마운트는 모든 경로를 받으므로 REST 경로 뒤에 둔다.
    app.mount("/", mcp_app)
    # FastAPI는 포함한 라우터를 `app.routes`에 평평하게 펼치지 않는다. 경로 템플릿을 로그에 남기려면
    # 라우터가 가진 접두사 포함 경로를 따로 넘겨야 한다.
    return RestAssembly(
        app=app,
        token_store=token_store,
        login=login_runtime,
        routes=[
            *app.routes,
            *token_router.routes,
            *auth_router.routes,
            *account_router.routes,
            *admin_query_router.routes,
            *admin_group_router.routes,
            *admin_dashboard_router.routes,
            *admin_backup_router.routes,
            *admin_backup_schedule_router.routes,
            *admin_evaluation_set_router.routes,
            *admin_evaluation_query_router.routes,
            *admin_evaluation_run_router.routes,
            *admin_evaluation_pair_router.routes,
            *admin_evaluation_schedule_router.routes,
            *admin_evaluation_attention_router.routes,
            *admin_release_router.routes,
            *admin_diag_bundle_router.routes,
            *admin_search_router.routes,
            *admin_document_router.routes,
            *admin_source_router.routes,
            *knowledge_base_router.routes,
            *ingest_router.routes,
        ],
    )
