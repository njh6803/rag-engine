"""경로마다 필요한 권한을 적은 표와 그것으로 검사하는 의존성(admin 명세 "권한 표").

표의 열쇠는 오퍼레이션의 `operationId`다. 줄마다 쿠키 요청에 필요한 것과 토큰 요청으로 열리는지를
적는다. 시스템 관리자는 모든 일과 계정 관리와 백업 다루기와 시스템 화면을, 관리자는 계정 관리와
백업 다루기와 시스템 화면만 빼고 모든 일을 한다. 권한의 이름은 넷이다. `operate`는 계정 관리와 백업
다루기와 시스템 화면 밖의 모든 일이고 `manage_accounts`는 계정 관리이며 `manage_backups`는 백업
다루기이고(backup-upgrade 명세 "권한") `manage_system`은 시스템 화면, 곧 진단 묶음과 릴리스 정보다
(diag-bundle 명세 "권한").

검사는 경로를 찾은 뒤 라우터에 건 의존성(`check_permission`) 하나가 한다. 자격(토큰 요청과 쿠키
요청의 짧은 JWT)은 그 앞에서 인증 미들웨어가 가려 두었다. `/mcp`는 하위 앱이라 표에 없다(판정 차례
2). 표에 없는 오퍼레이션이 있거나 표에만 있는 이름이 있으면
`tests/server/test_permission_table.py`가 실패한다. 그래서 경로를 더하는 티켓은 이 표에 줄을 함께
더한다.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from fastapi import Request

from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.operators import OperatorTier
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.principal import login_claims_of, token_of

FORBIDDEN_FOR_ACCOUNT = "이 계정으로는 할 수 없습니다"


class CookieAccess(StrEnum):
    PUBLIC = "public"  # 로그인 없이 연다
    LOGGED_IN = "logged_in"  # 로그인만 하면 된다
    OPERATE = "operate"  # 계정 관리와 백업 다루기와 시스템 화면 밖의 모든 일
    MANAGE_ACCOUNTS = "manage_accounts"  # 계정 관리(시스템 관리자만)
    MANAGE_BACKUPS = "manage_backups"  # 백업 다루기(시스템 관리자만)
    MANAGE_SYSTEM = "manage_system"  # 시스템 화면(진단 묶음과 릴리스 정보. 시스템 관리자만)


@dataclass(frozen=True, slots=True)
class Permission:
    cookie: CookieAccess
    # 인증 토큰(역할 `admin`)으로 열리는가. 아니면 맞는 토큰이어도 403이다.
    token: bool


_OPERATE_BY_ANY: Final = Permission(CookieAccess.OPERATE, token=True)
_OPERATE_BY_COOKIE_ONLY: Final = Permission(CookieAccess.OPERATE, token=False)
_PUBLIC_ONLY_COOKIE: Final = Permission(CookieAccess.PUBLIC, token=False)
_LOGGED_IN_COOKIE: Final = Permission(CookieAccess.LOGGED_IN, token=False)
_MANAGE_ACCOUNTS_COOKIE: Final = Permission(CookieAccess.MANAGE_ACCOUNTS, token=False)
_MANAGE_BACKUPS_COOKIE: Final = Permission(CookieAccess.MANAGE_BACKUPS, token=False)
_MANAGE_SYSTEM_COOKIE: Final = Permission(CookieAccess.MANAGE_SYSTEM, token=False)

PERMISSIONS: Final[dict[str, Permission]] = {
    "get_health": Permission(CookieAccess.PUBLIC, token=True),
    # 로그인과 계정 경로
    "log_in": _PUBLIC_ONLY_COOKIE,
    "refresh_login": _PUBLIC_ONLY_COOKIE,
    "get_setup": _PUBLIC_ONLY_COOKIE,
    "log_out": _LOGGED_IN_COOKIE,
    "get_me": _LOGGED_IN_COOKIE,
    "set_password_by_link": _PUBLIC_ONLY_COOKIE,
    "change_my_password": _LOGGED_IN_COOKIE,
    # 계정 관리(시스템 관리자만, 토큰은 403)
    "list_accounts": _MANAGE_ACCOUNTS_COOKIE,
    "create_account": _MANAGE_ACCOUNTS_COOKIE,
    "create_password_link": _MANAGE_ACCOUNTS_COOKIE,
    "set_account_active": _MANAGE_ACCOUNTS_COOKIE,
    "unlock_account": _MANAGE_ACCOUNTS_COOKIE,
    # 그 밖의 관리 API와 수집 API
    # 백업 다루기(시스템 관리자만, 토큰은 403). 목록에 파일 이름과 디스크의 남은 자리가 들기 때문에
    # 읽기 경로도 같다(backup-upgrade 명세 "권한"). 뒤에 백업 경로를 더하는 티켓도 이 권한으로 줄을
    # 더한다.
    "list_backups": _MANAGE_BACKUPS_COOKIE,
    "create_backup": _MANAGE_BACKUPS_COOKIE,
    "delete_backup": _MANAGE_BACKUPS_COOKIE,
    "list_backup_schedules": _MANAGE_BACKUPS_COOKIE,
    "create_backup_schedule": _MANAGE_BACKUPS_COOKIE,
    "update_backup_schedule": _MANAGE_BACKUPS_COOKIE,
    "enable_backup_schedule": _MANAGE_BACKUPS_COOKIE,
    "disable_backup_schedule": _MANAGE_BACKUPS_COOKIE,
    "delete_backup_schedule": _MANAGE_BACKUPS_COOKIE,
    "preview_backup_schedule": _MANAGE_BACKUPS_COOKIE,
    "get_backup_status": _MANAGE_BACKUPS_COOKIE,
    # 시스템 화면(시스템 관리자만, 토큰은 403). 권한의 이름이 하는 일을 가리키게 하고, 뒤에 백업만
    # 맡는 단계가 생겨도 로그인 기록이 든 진단 묶음이 딸려 가지 않게 백업의 권한에 얹지 않는다.
    # 릴리스 정보와 진단 묶음 경로 넷도 쓰는 곳이 시스템 화면 하나뿐이라 같은 권한이다(diag-bundle
    # 명세 "권한").
    "get_release_info": _MANAGE_SYSTEM_COOKIE,
    "list_diagnostic_bundles": _MANAGE_SYSTEM_COOKIE,
    "create_diagnostic_bundle": _MANAGE_SYSTEM_COOKIE,
    "download_diagnostic_bundle": _MANAGE_SYSTEM_COOKIE,
    "delete_diagnostic_bundle": _MANAGE_SYSTEM_COOKIE,
    "list_tokens": _OPERATE_BY_ANY,
    "create_token": _OPERATE_BY_ANY,
    "delete_token": _OPERATE_BY_ANY,
    "get_job": _OPERATE_BY_ANY,
    "list_jobs": _OPERATE_BY_ANY,
    "get_dashboard": _OPERATE_BY_ANY,
    "search_documents": _OPERATE_BY_ANY,
    "list_groups": _OPERATE_BY_ANY,
    "create_group": _OPERATE_BY_ANY,
    "get_group": _OPERATE_BY_ANY,
    "update_group": _OPERATE_BY_ANY,
    "delete_group": _OPERATE_BY_ANY,
    "get_document": _OPERATE_BY_ANY,
    "list_documents": _OPERATE_BY_ANY,
    "restore_document": _OPERATE_BY_ANY,
    "reingest_document": _OPERATE_BY_ANY,
    "reingest_failed_documents": _OPERATE_BY_ANY,
    # 원본은 쿠키 요청으로만 연다. 관리 토큰을 든 프로그램이 서버 폴더의 파일을 통째로 받아 갈 길을
    # 더하지 않으려는 것이다(admin 명세 "권한 표").
    "get_document_original": _OPERATE_BY_COOKIE_ONLY,
    "list_document_chunks": _OPERATE_BY_ANY,
    "get_document_content": _OPERATE_BY_ANY,
    "list_source_folders": _OPERATE_BY_ANY,
    "create_source": _OPERATE_BY_ANY,
    "list_sources": _OPERATE_BY_ANY,
    "get_source": _OPERATE_BY_ANY,
    "delete_source": _OPERATE_BY_ANY,
    "update_source": _OPERATE_BY_ANY,
    "restore_source": _OPERATE_BY_ANY,
    "check_source": _OPERATE_BY_ANY,
    "sync_source": _OPERATE_BY_ANY,
    "list_sync_records": _OPERATE_BY_ANY,
    "get_sync_record": _OPERATE_BY_ANY,
    "cancel_sync": _OPERATE_BY_ANY,
    "pause_source": _OPERATE_BY_ANY,
    "resume_source": _OPERATE_BY_ANY,
    "list_knowledge_bases": _OPERATE_BY_ANY,
    "create_knowledge_base": _OPERATE_BY_ANY,
    "get_knowledge_base": _OPERATE_BY_ANY,
    "update_knowledge_base": _OPERATE_BY_ANY,
    "add_knowledge_base_group": _OPERATE_BY_ANY,
    "delete_knowledge_base": _OPERATE_BY_ANY,
    "remove_knowledge_base_group": _OPERATE_BY_ANY,
    "reindex_knowledge_base": _OPERATE_BY_ANY,
    "ingest_document": _OPERATE_BY_ANY,
    "delete_ingested_document": _OPERATE_BY_ANY,
    "list_evaluation_queries": _OPERATE_BY_ANY,
    "create_evaluation_query": _OPERATE_BY_ANY,
    "get_evaluation_query": _OPERATE_BY_ANY,
    "update_evaluation_query": _OPERATE_BY_ANY,
    "delete_evaluation_query": _OPERATE_BY_ANY,
    "preview_evaluation_query_style": _OPERATE_BY_ANY,
    "get_evaluation_options": _OPERATE_BY_ANY,
    "start_evaluation_judgment": _OPERATE_BY_ANY,
    "cancel_evaluation_judgment": _OPERATE_BY_ANY,
    "list_evaluation_sets": _OPERATE_BY_ANY,
    "create_evaluation_set": _OPERATE_BY_ANY,
    "get_evaluation_set": _OPERATE_BY_ANY,
    "update_evaluation_set": _OPERATE_BY_ANY,
    "delete_evaluation_set": _OPERATE_BY_ANY,
    "import_evaluation_set": _OPERATE_BY_ANY,
    "import_evaluation_queries": _OPERATE_BY_ANY,
    "export_evaluation_set": _OPERATE_BY_ANY,
    "start_evaluation": _OPERATE_BY_ANY,
    "list_evaluation_runs": _OPERATE_BY_ANY,
    "get_evaluation_run": _OPERATE_BY_ANY,
    "cancel_evaluation": _OPERATE_BY_ANY,
    "delete_evaluation_run": _OPERATE_BY_ANY,
    "list_evaluation_run_queries": _OPERATE_BY_ANY,
    "get_evaluation_run_query": _OPERATE_BY_ANY,
    "list_evaluation_candidates": _OPERATE_BY_ANY,
    "add_evaluation_candidate_evidence": _OPERATE_BY_ANY,
    "set_evaluation_baseline": _OPERATE_BY_ANY,
    "list_evaluation_pairs": _OPERATE_BY_ANY,
    "get_evaluation_pair": _OPERATE_BY_ANY,
    "compare_evaluations": _OPERATE_BY_ANY,
    "create_evaluation_schedule": _OPERATE_BY_ANY,
    "update_evaluation_schedule": _OPERATE_BY_ANY,
    "delete_evaluation_schedule": _OPERATE_BY_ANY,
    "preview_evaluation_schedule": _OPERATE_BY_ANY,
    "list_evaluation_attention": _OPERATE_BY_ANY,
}

# 쿠키 요청이 로그인 없이 여는 경로 넷(로그인, 갱신, 링크로 비밀번호 정하기, 첫 계정 확인).
_AUTH_PREFIX: Final = f"/api/{API_VERSION}/auth"
PUBLIC_ENDPOINTS: Final = frozenset(
    {
        ("POST", f"{_AUTH_PREFIX}/login"),
        ("POST", f"{_AUTH_PREFIX}/refresh"),
        ("POST", f"{_AUTH_PREFIX}/set-password"),
        ("GET", f"{_AUTH_PREFIX}/setup"),
    }
)


# 시스템 관리자만 지나는 권한. 새 권한을 더하면 여기에 넣는다(빠뜨리면 관리자도 지난다).
_SYSTEM_ADMIN_ONLY: Final = frozenset(
    {CookieAccess.MANAGE_ACCOUNTS, CookieAccess.MANAGE_BACKUPS, CookieAccess.MANAGE_SYSTEM}
)


def _allows_tier(access: CookieAccess, tier: OperatorTier) -> bool:
    if access in _SYSTEM_ADMIN_ONLY:
        return tier is OperatorTier.SYSTEM_ADMIN
    return True


def _operation_id_of(request: Request) -> str | None:
    operation_id: object = getattr(request.scope.get("route"), "operation_id", None)
    return operation_id if isinstance(operation_id, str) else None


async def check_permission(request: Request) -> None:
    """라우터에 건 의존성. 표에서 이 오퍼레이션의 줄을 찾아 요청의 자격이 그 줄을 채우는지 본다.
    표에 없는 오퍼레이션은 열지 않는다(기본이 닫힘, 원칙 V)."""
    permission = PERMISSIONS.get(_operation_id_of(request) or "")
    if permission is None:
        raise RequestError(ErrorCode.FORBIDDEN, FORBIDDEN_FOR_ACCOUNT)
    if token_of(request.scope) is not None:
        if not permission.token:
            # 토큰 요청의 403은 문구 없이 지금 그대로다.
            raise RequestError(ErrorCode.FORBIDDEN, "")
        return
    if permission.cookie is CookieAccess.PUBLIC:
        return
    claims = login_claims_of(request.scope)
    if claims is None:
        raise RequestError(ErrorCode.UNAUTHENTICATED, "")
    if not _allows_tier(permission.cookie, claims.tier):
        raise RequestError(ErrorCode.FORBIDDEN, FORBIDDEN_FOR_ACCOUNT)
