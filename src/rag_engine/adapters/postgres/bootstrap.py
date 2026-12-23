"""`migrate`, `bootstrap-token`, `create-system-admin`, `rotate-signing-key`의 조립(명세 "관리
명령"). `migrate`는 스키마를 올리고 기본 레코드(기본 원천과 지식베이스, 로그인 증표의 서명 키)를
보장한다.

관리 명령과 시험의 세션 픽스처가 같은 길을 쓴다. 이벤트 루프를 스스로 열므로 실행 중인 루프 안에서는
부를 수 없다(`migrate.upgrade_to_head`처럼 스레드로 넘겨 부른다).
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.password_hasher import Argon2PasswordHasher
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.migrate import upgrade_to_head
from rag_engine.adapters.postgres.token_store import PostgresTokenStore
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.settings import Settings
from rag_engine.app.admin_knowledge_bases import list_knowledge_base_reports
from rag_engine.app.default_records import DefaultKnowledgeBaseSettings, ensure_default_records
from rag_engine.app.signing_key import ensure_signing_key, require_signing_key, rotate_signing_key
from rag_engine.app.system_admin import SystemAdminOutcome, set_system_admin
from rag_engine.app.tokens import IssuedToken, bootstrap_admin_token
from rag_engine.domain.entities import ReindexReason

# 계정과 로그인 쪽 표 가운데 관리 명령 둘이 쓰는 것. 하나라도 없으면 `migrate`가 돌지 않은 것이다.
_OPERATOR_TABLES = ("operator_accounts", "login_sessions", "signing_keys", "login_events")


class OperatorSchemaNotReady(Exception):
    """계정과 로그인 쪽 표가 없다. `rag-engine migrate`를 먼저 돌려야 한다."""


async def _run_default_records_use_case(
    database_url: str, default_knowledge_base: DefaultKnowledgeBaseSettings
) -> None:
    engine = create_engine(database_url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        now = datetime.now(UTC)
        await ensure_default_records(
            unit_of_work, default_knowledge_base, compute_index_elements, now
        )
        await ensure_signing_key(unit_of_work, now)
    finally:
        await engine.dispose()


async def _operator_tables_ready(engine: AsyncEngine) -> bool:
    # 표 이름은 이 파일의 상수라 글자로 이어 붙여도 안전하다.
    present = " AND ".join(f"to_regclass('{name}') IS NOT NULL" for name in _OPERATOR_TABLES)
    async with engine.connect() as connection:
        result = await connection.execute(sa.text(f"SELECT {present}"))
        return bool(result.scalar_one())


async def _in_operator_database[T](
    database_url: str, run: Callable[[PostgresUnitOfWork], Awaitable[T]]
) -> T:
    """계정과 로그인 쪽 표가 있는지 보고 `run`을 돌린다. 없으면 `OperatorSchemaNotReady`다."""
    engine = create_engine(database_url)
    try:
        if not await _operator_tables_ready(engine):
            raise OperatorSchemaNotReady
        return await run(PostgresUnitOfWork(engine))
    finally:
        await engine.dispose()


async def _nothing(unit_of_work: PostgresUnitOfWork) -> None:
    return None


def ensure_operator_schema(settings: Settings) -> None:
    """계정과 로그인 쪽 표가 있는지만 본다. 없으면 `OperatorSchemaNotReady`를 올린다."""
    run_in_selector_loop(_in_operator_database(settings.database_url, _nothing))


def ensure_signing_key_present(settings: Settings) -> None:
    """`serve`가 뜨기 전에 서명 키가 있는지 본다. 없으면 `ConfigurationError`, 계정과 로그인 쪽 표가
    없으면 `OperatorSchemaNotReady`를 올린다."""
    run_in_selector_loop(_in_operator_database(settings.database_url, require_signing_key))


def set_system_admin_account(settings: Settings, name: str, password: str) -> SystemAdminOutcome:
    """`create-system-admin`의 조립. 규칙과 자리의 판정은 유스케이스(`set_system_admin`)가 올리는
    예외로 알린다."""
    hasher = Argon2PasswordHasher()

    async def run(unit_of_work: PostgresUnitOfWork) -> SystemAdminOutcome:
        return await set_system_admin(unit_of_work, hasher, name, password, datetime.now(UTC))

    return run_in_selector_loop(_in_operator_database(settings.database_url, run))


def rotate_signing_key_in_database(settings: Settings) -> None:
    """`rotate-signing-key`의 조립."""

    async def run(unit_of_work: PostgresUnitOfWork) -> None:
        await rotate_signing_key(unit_of_work, datetime.now(UTC))

    run_in_selector_loop(_in_operator_database(settings.database_url, run))


async def _bootstrap_admin_token(database_url: str, name: str) -> IssuedToken | None:
    engine = create_engine(database_url)
    try:
        return await bootstrap_admin_token(PostgresTokenStore(engine), name, datetime.now(UTC))
    finally:
        await engine.dispose()


def issue_bootstrap_token(settings: Settings, name: str) -> IssuedToken | None:
    """`bootstrap-token`의 조립. 살아 있는 `admin` 토큰이 있으면 `None`이다. `migrate_database`처럼
    이벤트 루프를 스스로 연다."""
    return run_in_selector_loop(_bootstrap_admin_token(settings.database_url, name))


async def _read_reindex_reasons(
    database_url: str,
) -> list[tuple[str, UUID, tuple[ReindexReason, ...]]]:
    engine = create_engine(database_url)
    try:
        reports = await list_knowledge_base_reports(
            PostgresUnitOfWork(engine), compute_index_elements
        )
    finally:
        await engine.dispose()
    return [
        (report.knowledge_base.name, report.knowledge_base.id, report.reindex_reasons)
        for report in reports
    ]


def read_reindex_reasons(
    settings: Settings,
) -> list[tuple[str, UUID, tuple[ReindexReason, ...]]]:
    """지식베이스마다 이름과 UUID와 다시 색인해야 하는 까닭을 읽는다(`migrate`가 끝날 때 찍는 한
    줄의 재료). 까닭이 없으면 빈 튜플이다. 이벤트 루프를 스스로 연다."""
    return run_in_selector_loop(_read_reindex_reasons(settings.database_url))


def migrate_database(settings: Settings) -> None:
    # 끝점처럼 설정이 비어 있으면 스키마를 올리기 전에 멈춘다. 차원 상한, 청킹 전략, 최소 점수와
    # 리랭커의 짝은 유스케이스가 판정하므로 스키마가 오른 뒤에 걸리고, 그때도 레코드는 만들지
    # 않는다.
    default_knowledge_base = settings.default_knowledge_base()
    upgrade_to_head(settings.database_url)
    run_in_selector_loop(
        _run_default_records_use_case(settings.database_url, default_knowledge_base)
    )
