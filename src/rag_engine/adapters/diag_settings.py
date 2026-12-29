"""진단 묶음의 사실 칸 `settings`가 싣는 설정의 분류(diag-bundle 명세 "사실 칸", "층과 의존성").

설정을 읽는 어댑터(`adapters/settings.py`) 옆에 둔다. 설정마다 셋 가운데 하나다. "그대로 싣는다"는
이름과 값과 기본값을 싣고, "호스트와 포트만 싣는다"는 주소에서 `<호스트>:<포트>`만 싣고, "싣지
않는다"는 이름만 싣지 않은 목록(`withheld`)에 둔다. 분류가 없는 설정도 싣지 않는다. 새 설정을 더하고
분류를 잊어도 묶음에 실리지 않고, 시험(`tests/adapters/test_diag_settings.py`)이 그 빠뜨림을 잡는다.
응용 층은 설정 라이브러리를 import하지 못하므로 이 모듈이 분류를 거친 `SettingsReport`만 넘긴다.

싣는 값은 묶음을 만드는 프로세스가 읽은 값이다. 환경 변수는 설정의 목록 밖에서 `RAG_SOURCES_DIR`
하나만 허용 목록에 둔다. 서버 경로 커넥터가 환경 변수에서 직접 읽는 값이다. 그 밖의 환경 변수는
싣지 않고, `RAG_EVAL_`로 시작하는 평가 도구의 값도 싣지 않는다(원칙 V). 판정기의 설정 셋
(`RAG_JUDGE_`로 시작한다)은 제품의 설정이라 위의 분류를 따른다. 모델은 그대로, 주소는 호스트와
포트만 싣고 키는 싣지 않는다.
"""

from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Final

import httpx

from rag_engine.adapters.settings import Settings
from rag_engine.domain.diag_checks import reportable_host
from rag_engine.domain.diag_settings import SOURCES_DIR_VARIABLE, SettingsReport, SettingValue
from rag_engine.domain.entities import JsonValue

_DEFAULT_PORTS: Final = {"http": 80, "https": 443}


class Handling(StrEnum):
    """설정 하나를 묶음에 싣는 방법."""

    VERBATIM = "verbatim"
    HOST_PORT = "host_port"
    WITHHELD = "withheld"


_WITHHELD: Final = ("database_url", "pg_tools_prefix", "qdrant_api_key", "judge_api_key")
_HOST_PORT: Final = (
    "default_embedding_url",
    "default_reranker_url",
    "admin_page_url",
    "qdrant_url",
    "judge_url",
)
_VERBATIM: Final = (
    # 폴더
    "data_dir",
    "backup_dir",
    "diag_dir",
    "allowed_hosts",
    "log_format",
    # 보관 기간
    "deleted_retention_days",
    "sync_record_retention_days",
    "search_timing_retention_days",
    "evaluation_retention_days",
    # 검색 품질 평가
    "evaluation_max_queries",
    "judge_model",
    # MCP
    "mcp_stateless",
    "mcp_json_response",
    # 기본 지식베이스
    "default_embedding_model",
    "default_embedding_dimensions",
    "default_reranker_model",
    "default_min_score",
    "default_chunking_strategy",
    "default_chunk_tokens",
    "default_chunk_overlap_tokens",
    # 올리기 한도
    "max_upload_mb",
    # 작업자와 작업
    "worker_concurrency",
    "worker_poll_seconds",
    "job_lease_seconds",
    "source_read_timeout_seconds",
    "job_max_attempts",
    "job_backoff_base_seconds",
    # 시간대
    "schedule_timezone",
    # 임베딩 호출
    "tei_batch_size",
    "tei_timeout_seconds",
    # 파싱 한도
    "parse_timeout_seconds",
    "parse_memory_mb",
    "parse_max_pages",
    "parse_max_unzipped_mb",
    "parse_max_compression_ratio",
    "parse_max_text_mb",
    # 검색
    "search_candidates",
    "search_default_top_k",
    "search_max_top_k",
    "search_timeout_seconds",
    # 문서 전문 창
    "document_text_max_chars",
    # 로그인 유지 시간
    "login_token_minutes",
    "login_idle_minutes",
    "login_total_minutes",
)

SETTING_HANDLING: Final[Mapping[str, Handling]] = {
    **dict.fromkeys(_WITHHELD, Handling.WITHHELD),
    **dict.fromkeys(_HOST_PORT, Handling.HOST_PORT),
    **dict.fromkeys(_VERBATIM, Handling.VERBATIM),
}


def _variable_name(field: str) -> str:
    return f"RAG_{field.upper()}"


def _plain(value: object) -> JsonValue:
    """기본값을 묶음의 글로 쓸 수 있는 값으로 바꾼다. 경로는 `/`로 구분한 글이다. 기본값은 글자,
    정수, 소수, 참거짓, 비어 있음 가운데 하나다."""
    if isinstance(value, Path):
        return value.as_posix()
    if value is None or isinstance(value, bool | int | float | str):
        return value
    raise TypeError(f"묶음에 실을 수 없는 기본값이다: {type(value).__name__}")


def _current(settings: Settings, dumped: Mapping[str, JsonValue], field: str) -> JsonValue:
    """설정의 현재 값. 경로는 운영 체제와 상관없이 `/`로 구분한 글이다."""
    raw = getattr(settings, field)
    return raw.as_posix() if isinstance(raw, Path) else dumped[field]


def _host_port(address: JsonValue) -> str | None:
    """주소에서 `<호스트>:<포트>`만 낸다. 스킴이 `http`나 `https`가 아니거나, 주소로 읽히지 않거나
    호스트를 믿을 수 없으면 `None`이다. 포트는 적힌 그대로 싣고(`0`이나 65535를 넘는 값도 거르지
    않는다), 적지 않았으면 스킴의 기본 포트다. 사용자 이름, 비밀번호, 경로, 질의 인자는 싣지
    않는다(원칙 V)."""
    if not isinstance(address, str):
        return None
    try:
        parsed = httpx.URL(address)
        # 호스트 이름은 읽을 때 변환(IDNA)하므로 거절도 여기서 올라온다.
        raw_host = parsed.host
    except (httpx.InvalidURL, UnicodeError):
        # 설정이 받아 준 주소라도 변환이 거절하면 `UnicodeError`가 올라온다. 설정이 틀린 설치를
        # 진단하는 도구가 그 설정 때문에 죽지 않게 읽히지 않는 주소로 본다.
        return None
    default_port = _DEFAULT_PORTS.get(parsed.scheme)
    host = reportable_host(raw_host, url=address)
    if default_port is None or not host:
        return None
    port = default_port if parsed.port is None else parsed.port
    return f"{host}:{port}"


def _default_of(settings: Settings, field: str) -> JsonValue:
    """설정의 기본값. 기본값이 없는 설정(필수이거나 비어 있는 것이 기본인 것)은 `None`이다."""
    info = type(settings).model_fields[field]
    if info.is_required():
        return None
    return _plain(info.get_default(call_default_factory=True))


def _entry(
    settings: Settings, dumped: Mapping[str, JsonValue], field: str, handling: Handling
) -> SettingValue:
    raw = _current(settings, dumped, field)
    default = _default_of(settings, field)
    changed = None if default is None else raw != default
    if handling is Handling.HOST_PORT:
        return SettingValue(_variable_name(field), _host_port(raw), _host_port(default), changed)
    return SettingValue(_variable_name(field), raw, default, changed)


def diag_settings_report(
    settings: Settings,
    environ: Mapping[str, str],
    *,
    handling: Mapping[str, Handling] = SETTING_HANDLING,
) -> SettingsReport:
    """분류를 거친 설정. `settings`는 이 프로세스가 읽은 설정이고 `environ`은 환경 변수다.
    `handling`에 없는 설정은 싣지 않는다."""
    values: list[SettingValue] = []
    withheld: list[str] = []
    dumped: dict[str, JsonValue] = settings.model_dump(mode="json")
    for field in type(settings).model_fields:
        kind = handling.get(field, Handling.WITHHELD)
        if kind is Handling.WITHHELD:
            withheld.append(_variable_name(field))
        else:
            values.append(_entry(settings, dumped, field, kind))
    # 서버 경로 커넥터가 환경 변수에서 직접 읽는 값이다. 비어 있으면 그 커넥터가 `/sources`를 쓴다.
    sources_dir = environ.get(SOURCES_DIR_VARIABLE) or None
    values.append(SettingValue(SOURCES_DIR_VARIABLE, sources_dir, None, None))
    return SettingsReport(
        values=tuple(sorted(values, key=lambda entry: entry.name)),
        withheld=tuple(sorted(withheld)),
    )
