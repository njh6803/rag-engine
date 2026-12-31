"""`rag-engine diag create`의 조립(diag-bundle 명세 "관리 명령", "묶음 폴더가 없거나 쓸 수 없을
때").

서버 기계에서 진단 묶음 하나를 만든다. 서버와 같은 유스케이스(`create_diag_bundle`)를 부르고, 다른
것은 생성 전체의 한도가 300초이고 `created_via`가 `command`이며 서버 프로세스 안의 잠금에 걸리지
않는 것이다. 데이터베이스에 붙지 못해도 닿지 못한 사실을 묶음에 적고 나머지를 마저 하므로
데이터베이스 연결의 실패로 1로 끝나지 않는다(백업 명령과 다른 자리다). 백업 폴더는 보지 않는다.

표준 출력은 만든 묶음의 이름 한 줄뿐이고 실패하면 비어 있다. 시작 문구와 점검 결과(점검마다
`[<상태의 말>] <점검의 화면 이름>: <원인 문장>` 한 줄)와 로그는 표준 오류로 간다. 종료 코드는 묶음을
썼으면 0(점검에 문제가 있어도 0), 묶음을 쓰지 못했거나 설정을 읽지 못하면 1, 인자가 틀린 2는 인자
해석이 낸다. 도중에 끊는 것(Ctrl+C)은 입구(`main`)가 잡아 1로 끝낸다. 점검을 하는 동안 끊으면
아무것도 쓰지 않는다. 묶음을 쓰는 동안 끊으면 쓰는 스레드가 끝나기를 기다리되(`asyncio.Runner`가
닫을 때 기다린다) 그 스레드는 최종 이름을 걸기 직전에 끊겼는지 보고 그만둔다. 이름을 건 묶음은
지우지 않는다. 이름을 건 뒤 출력 직전에 끊기면 묶음은 있는데 종료 코드는 1이고 표준 출력은
비어 있으므로, 끊김 안내문이 `diag list`로 확인하라고 알린다. Windows의 이벤트 루프는 시그널로
깨지 않아 끊기가 다음에 깰 때(점검의 한도 5초와 끊은 읽기를 정리하는 1초 안)에야 먹는다. 명령은
서버의 Linux 컨테이너에서 도는 것이 주 경로라 두었다.
"""

import logging
import os
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Final

import httpx
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.connectors.registry import EntryPointConnectorRegistry
from rag_engine.adapters.diag_bundle_log import log_created, log_write_failed
from rag_engine.adapters.diag_manage_command import EXIT_FAILED, EXIT_OK, note, writable_folder
from rag_engine.adapters.diag_settings import diag_settings_report
from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.log_format import configure_logging
from rag_engine.adapters.postgres.database_url import database_name
from rag_engine.adapters.postgres.diag_activity_reader import PostgresDiagActivityReader
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import revision_chain
from rag_engine.adapters.postgres.schema_revision import PostgresSchemaRevisionReader
from rag_engine.adapters.postgres.service_addresses import PostgresServiceAddressReader
from rag_engine.adapters.postgres.source_snapshot import PostgresSourceSnapshotReader
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.adapters.service_reach import SocketServiceReach
from rag_engine.adapters.settings import Settings
from rag_engine.app.admin_knowledge_bases import list_knowledge_base_reports_with_search_copy
from rag_engine.app.create_diag_bundle import CreateDiagBundleDeps, create_diag_bundle
from rag_engine.domain.diag_bundles import DiagBundleVia, DiagFolderError
from rag_engine.domain.diag_checks import CHECK_SCREEN_NAMES, STATUS_WORDS, CheckResult
from rag_engine.domain.errors import ConfigurationError, CopyFailureReason
from rag_engine.domain.search_copy import CopyStoreProbe
from rag_engine.domain.service_reach import UnreachableReason

START_TEXT: Final = "설치를 점검하는 중입니다. 5분까지 걸릴 수 있습니다."
# 폴더 오류의 글은 옮기지 않는다. 하드 링크를 못 쓰는 파일시스템도 이 한 줄로 뭉뚱그려진다.
WRITE_FAILED: Final = "진단 묶음 파일을 쓰지 못했습니다. 서버의 디스크에 남은 자리가 있는지 보세요."
INTERRUPTED: Final = (
    "끊어서 멈췄습니다. 만들던 진단 묶음이 남았는지 `rag-engine diag list`로 보세요."
)
_LOGGER = logging.getLogger(__name__)


def check_line(check: CheckResult) -> str:
    """점검 하나를 터미널에 찍는 줄. `[<상태의 말>] <점검의 화면 이름>: <원인 문장>`이다."""
    return f"[{STATUS_WORDS[check.status]}] {CHECK_SCREEN_NAMES[check.name]}: {check.message}"


def _now() -> datetime:
    return datetime.now(UTC)


class _SharedEngine:
    """데이터베이스 엔진을 처음 쓸 때 한 번 만들어 점검들이 나눠 쓰게 하고, 끝에 한 번 닫는다.
    만들지 못하면 그 오류가 읽는 쪽으로 올라가 그 점검이 `internal_error`가 된다."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._engine: AsyncEngine | None = None

    def get(self) -> AsyncEngine:
        if self._engine is None:
            self._engine = create_engine(self._database_url)
        return self._engine

    async def dispose(self) -> None:
        """만든 엔진이 있으면 닫는다. 만든 적이 없으면 할 일이 없다."""
        if self._engine is not None:
            await self._engine.dispose()


def interrupted() -> int:
    """끊긴 것을 알리고 종료 코드를 낸다. 표준 출력에는 아무것도 찍지 않는다."""
    note(INTERRUPTED)
    return EXIT_FAILED


class _UnbuildableSearchCopy:
    """설정 때문에 묻는 객체를 만들지 못한 설치의 자리. 서버는 이런 설정으로 뜨지 못하지만 진단
    묶음은 써야 한다."""

    async def probe(self, *, limit_seconds: float) -> CopyStoreProbe:
        return CopyStoreProbe("", 0, CopyFailureReason.UNREACHABLE, UnreachableReason.OTHER, None)

    async def aclose(self) -> None:
        return


def _search_copy(settings: Settings) -> QdrantSearchCopy | _UnbuildableSearchCopy:
    """설정의 Qdrant에 묻는 사본. 묻는 일은 컬렉션 이름의 앞머리를 쓰지 않으므로 데이터베이스 주소를
    읽지 못해도 빈 이름으로 만든다."""
    try:
        name = database_name(settings.database_url)
    except ConfigurationError:
        name = ""
    try:
        return QdrantSearchCopy(settings.qdrant_url, settings.qdrant_api_key, name)
    except (httpx.InvalidURL, OSError):
        # 주소를 읽지 못하거나, `SSL_CERT_FILE`이 없는 파일이거나 PEM이 아니다(`ssl.SSLError`도
        # `OSError`다).
        return _UnbuildableSearchCopy()


async def create_diag_command(settings: Settings, release: Sequence[str]) -> int:
    """`diag create`를 돌려 종료 코드를 낸다. `release`는 `rag-engine --version`이 찍는 줄이다(줄을
    짓는 일은 서버 층의 몫이라 입구가 넘긴다)."""
    configure_logging(settings.log_format, stream="stderr")
    folder = writable_folder(settings)
    if folder is None:
        return EXIT_FAILED
    note(START_TEXT)
    # 엔진은 점검이 처음 읽을 때 만든다. 주소를 읽지 못하는 설치에서도 묶음은 써야 한다. 모양 번호,
    # 주소, 활동 사실 칸, 원천, 지식베이스 보고를 읽는 일이 같은 엔진을 나눠 쓰므로 읽는 쪽의
    # `dispose`는 부르지 않고 끝에 이 엔진을 한 번 닫는다.
    engine = _SharedEngine(settings.database_url)
    search_copy = _search_copy(settings)
    deps = CreateDiagBundleDeps(
        reach=SocketServiceReach(),
        folder=folder,
        schema=PostgresSchemaRevisionReader(engine.get),
        activity=PostgresDiagActivityReader(engine.get),
        sources=PostgresSourceSnapshotReader(engine.get),
        connectors=EntryPointConnectorRegistry(),
        knowledge_base_reports=lambda: list_knowledge_base_reports_with_search_copy(
            PostgresUnitOfWork(engine.get()), compute_index_elements
        ),
        migration_chain=revision_chain(),
        addresses=PostgresServiceAddressReader(engine.get),
        search_copy=search_copy,
        database_url=settings.database_url,
        default_embedding_url=settings.default_embedding_url,
        default_reranker_url=settings.default_reranker_url,
        admin_page_url=settings.admin_page_url,
        # 명령을 띄운 컨테이너가 읽은 설정과 환경 변수다. 작업자의 값은 싣지 못한다.
        settings=diag_settings_report(settings, os.environ),
        release=release,
        clock=_now,
    )
    started = time.monotonic()
    try:
        created = await create_diag_bundle(deps, DiagBundleVia.COMMAND)
    except DiagFolderError as error:
        log_write_failed(
            _LOGGER,
            via=DiagBundleVia.COMMAND,
            duration_ms=(time.monotonic() - started) * 1000,
            error=error,
        )
        note(WRITE_FAILED)
        return EXIT_FAILED
    finally:
        await search_copy.aclose()
        await engine.dispose()
    log_created(
        _LOGGER,
        created,
        via=DiagBundleVia.COMMAND,
        duration_ms=(time.monotonic() - started) * 1000,
    )
    for check in created.checks:
        note(check_line(check))
    print(created.written.name.text, flush=True)
    return EXIT_OK
