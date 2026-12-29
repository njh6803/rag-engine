"""설정 객체는 명세 "설정" 절의 `RAG_*` 를 모두 읽는다(ADR 0015).

환경 변수는 시험마다 `monkeypatch` 로 두고, `.env` 는 읽지 않는다(`_env_file=None`).
"""

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError
from tests.support.claude_stub import JUDGE_API_KEY

from rag_engine.adapters.settings import Settings, load_settings
from rag_engine.domain.errors import ConfigurationError

REQUIRED = {
    "RAG_DATABASE_URL": "postgresql://u:p@db:5432/rag",
    "RAG_DATA_DIR": "/data",
    "RAG_BACKUP_DIR": "/backups",
    "RAG_ALLOWED_HOSTS": "rag.example.org",
    "RAG_QDRANT_URL": "http://qdrant:6333",
    "RAG_QDRANT_API_KEY": "qdrant-key",
}

JUDGE_FIELDS = {
    "RAG_JUDGE_URL": "judge_url",
    "RAG_JUDGE_MODEL": "judge_model",
    "RAG_JUDGE_API_KEY": "judge_api_key",
}

# (환경 변수, 값, 칸 이름, 읽은 값). 기본값과 다른 값을 줘서 읽었는지 가린다.
OPTIONAL_SETTINGS = [
    ("RAG_LOG_FORMAT", "text", "log_format", "text"),
    ("RAG_DELETED_RETENTION_DAYS", "7", "deleted_retention_days", 7),
    ("RAG_SYNC_RECORD_RETENTION_DAYS", "14", "sync_record_retention_days", 14),
    ("RAG_SEARCH_TIMING_RETENTION_DAYS", "10", "search_timing_retention_days", 10),
    ("RAG_EVALUATION_MAX_QUERIES", "20", "evaluation_max_queries", 20),
    ("RAG_EVALUATION_RETENTION_DAYS", "7", "evaluation_retention_days", 7),
    ("RAG_MCP_STATELESS", "false", "mcp_stateless", False),
    ("RAG_MCP_JSON_RESPONSE", "true", "mcp_json_response", True),
    ("RAG_DEFAULT_EMBEDDING_URL", "http://emb:80", "default_embedding_url", "http://emb:80"),
    ("RAG_DEFAULT_EMBEDDING_MODEL", "org/model", "default_embedding_model", "org/model"),
    ("RAG_DEFAULT_EMBEDDING_DIMENSIONS", "768", "default_embedding_dimensions", 768),
    ("RAG_DEFAULT_RERANKER_URL", "http://rr:80", "default_reranker_url", "http://rr:80"),
    ("RAG_DEFAULT_RERANKER_MODEL", "org/rr", "default_reranker_model", "org/rr"),
    ("RAG_DEFAULT_MIN_SCORE", "0.3", "default_min_score", 0.3),
    ("RAG_DEFAULT_CHUNKING_STRATEGY", "other", "default_chunking_strategy", "other"),
    ("RAG_DEFAULT_CHUNK_TOKENS", "256", "default_chunk_tokens", 256),
    ("RAG_DEFAULT_CHUNK_OVERLAP_TOKENS", "32", "default_chunk_overlap_tokens", 32),
    ("RAG_MAX_UPLOAD_MB", "10", "max_upload_mb", 10),
    ("RAG_WORKER_CONCURRENCY", "4", "worker_concurrency", 4),
    ("RAG_WORKER_POLL_SECONDS", "9", "worker_poll_seconds", 9),
    ("RAG_SCHEDULE_TIMEZONE", "America/New_York", "schedule_timezone", "America/New_York"),
    ("RAG_JOB_LEASE_SECONDS", "60", "job_lease_seconds", 60),
    ("RAG_JOB_MAX_ATTEMPTS", "3", "job_max_attempts", 3),
    ("RAG_JOB_BACKOFF_BASE_SECONDS", "0.5", "job_backoff_base_seconds", 0.5),
    ("RAG_TEI_BATCH_SIZE", "8", "tei_batch_size", 8),
    ("RAG_TEI_TIMEOUT_SECONDS", "15", "tei_timeout_seconds", 15),
    ("RAG_PARSE_TIMEOUT_SECONDS", "30", "parse_timeout_seconds", 30),
    ("RAG_PARSE_MEMORY_MB", "256", "parse_memory_mb", 256),
    ("RAG_PARSE_MAX_PAGES", "50", "parse_max_pages", 50),
    ("RAG_PARSE_MAX_UNZIPPED_MB", "64", "parse_max_unzipped_mb", 64),
    ("RAG_PARSE_MAX_COMPRESSION_RATIO", "20", "parse_max_compression_ratio", 20),
    ("RAG_PARSE_MAX_TEXT_MB", "8", "parse_max_text_mb", 8),
    ("RAG_SEARCH_CANDIDATES", "30", "search_candidates", 30),
    ("RAG_SEARCH_DEFAULT_TOP_K", "5", "search_default_top_k", 5),
    ("RAG_SEARCH_MAX_TOP_K", "20", "search_max_top_k", 20),
    ("RAG_SEARCH_TIMEOUT_SECONDS", "10", "search_timeout_seconds", 10),
    ("RAG_DOCUMENT_TEXT_MAX_CHARS", "5000", "document_text_max_chars", 5000),
    ("RAG_LOGIN_TOKEN_MINUTES", "3", "login_token_minutes", 3),
    ("RAG_LOGIN_IDLE_MINUTES", "10", "login_idle_minutes", 10),
    ("RAG_LOGIN_TOTAL_MINUTES", "600", "login_total_minutes", 600),
    ("RAG_PG_TOOLS_PREFIX", '["python", "도우미.py"]', "pg_tools_prefix", ["python", "도우미.py"]),
    ("RAG_DIAG_DIR", "/diag", "diag_dir", Path("/diag")),
    ("RAG_ADMIN_PAGE_URL", "http://admin:3000", "admin_page_url", "http://admin:3000"),
    ("RAG_JUDGE_URL", "https://llm.example.org", "judge_url", "https://llm.example.org"),
    ("RAG_JUDGE_MODEL", "claude-test", "judge_model", "claude-test"),
    ("RAG_JUDGE_API_KEY", JUDGE_API_KEY, "judge_api_key", SecretStr(JUDGE_API_KEY)),
]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [*REQUIRED, *(entry[0] for entry in OPTIONAL_SETTINGS)]:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def required_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)


def test_필수_여섯만_주면_나머지는_명세의_기본값이다(required_environment: None) -> None:
    settings = Settings(_env_file=None)

    assert settings.database_url == "postgresql://u:p@db:5432/rag"
    assert settings.data_dir == Path("/data")
    assert settings.backup_dir == Path("/backups")
    assert settings.allowed_hosts == ["rag.example.org"]
    assert settings.log_format == "json"
    assert settings.deleted_retention_days == 30
    assert settings.sync_record_retention_days == 90
    assert settings.search_timing_retention_days == 30
    assert settings.evaluation_max_queries == 1000
    assert settings.evaluation_retention_days == 90
    assert settings.mcp_stateless is True
    assert settings.mcp_json_response is False
    assert settings.default_embedding_url is None
    assert settings.default_embedding_model == "BAAI/bge-m3"
    assert settings.default_embedding_dimensions == 1024
    assert settings.default_reranker_url is None
    assert settings.default_reranker_model == "BAAI/bge-reranker-v2-m3"
    assert settings.default_min_score is None
    assert settings.default_chunking_strategy == "structure_first"
    assert (settings.default_chunk_tokens, settings.default_chunk_overlap_tokens) == (512, 64)
    assert settings.max_upload_mb == 100
    assert settings.worker_concurrency == 2
    assert settings.worker_poll_seconds == 5
    assert settings.schedule_timezone == "Asia/Seoul"
    assert settings.job_lease_seconds == 600
    assert settings.job_max_attempts == 6
    assert settings.job_backoff_base_seconds == 30
    assert settings.tei_batch_size == 32
    assert settings.tei_timeout_seconds == 60
    assert settings.parse_timeout_seconds == 300
    assert settings.parse_memory_mb == 2048
    assert settings.parse_max_pages == 1000
    assert settings.parse_max_unzipped_mb == 512
    assert settings.parse_max_compression_ratio == 100
    assert settings.parse_max_text_mb == 64
    assert settings.search_candidates == 50
    assert settings.search_default_top_k == 10
    assert settings.search_max_top_k == 50
    assert settings.search_timeout_seconds == 20
    assert settings.document_text_max_chars == 20000
    assert settings.login_token_minutes == 5
    assert settings.login_idle_minutes == 30
    assert settings.login_total_minutes == 480
    assert settings.pg_tools_prefix == []
    assert settings.diag_dir is None
    assert settings.admin_page_url is None
    assert settings.judge_url is None
    assert settings.judge_model is None
    assert settings.judge_api_key is None


@pytest.mark.parametrize("blank", ["", "  ", "\r"], ids=["빈 글", "빈칸", "줄바꿈"])
@pytest.mark.parametrize("name", JUDGE_FIELDS)
def test_판정기의_설정은_비었거나_공백만_들었으면_없는_것으로_읽는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, name: str, blank: str
) -> None:
    monkeypatch.setenv(name, blank)

    assert getattr(Settings(_env_file=None), JUDGE_FIELDS[name]) is None


def test_판정기의_설정은_앞뒤_공백을_떼고_읽는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 값에 딸려 온 줄 끝(`\r`)이 주소에 남으면 주소로 읽히지 않아 판정기가 없는 설치가 된다.
    monkeypatch.setenv("RAG_JUDGE_URL", "https://llm.example.org\r")
    monkeypatch.setenv("RAG_JUDGE_API_KEY", f" {JUDGE_API_KEY}\r")

    settings = Settings(_env_file=None)

    assert settings.judge_url == "https://llm.example.org"
    assert settings.judge_api_key == SecretStr(JUDGE_API_KEY)


def test_판정기의_키는_비밀_파일로도_읽는다(required_environment: None, tmp_path: Path) -> None:
    (tmp_path / "RAG_JUDGE_API_KEY").write_text(f"{JUDGE_API_KEY}\n", encoding="utf-8")

    settings = Settings(_env_file=None, _secrets_dir=tmp_path)

    assert settings.judge_api_key == SecretStr(JUDGE_API_KEY)


def test_판정기의_키는_설정_객체를_글로_바꾸어도_보이지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_JUDGE_API_KEY", JUDGE_API_KEY)

    settings = Settings(_env_file=None)

    assert settings.judge_api_key is not None
    for text in (repr(settings), str(settings), str(settings.model_dump())):
        assert JUDGE_API_KEY not in text
    assert JUDGE_API_KEY not in settings.model_dump_json()


@pytest.mark.parametrize(
    "name", ["RAG_DIAG_DIR", "RAG_ADMIN_PAGE_URL"], ids=["묶음 폴더", "관리자 페이지 주소"]
)
def test_진단_묶음_설정은_비워_주어도_없는_것으로_읽고_시작한다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # 빈 값을 폴더 경로로 읽으면 현재 폴더(`.`)가 되어 "설정이 없다"가 "현재 폴더에 쓴다"로 바뀐다.
    monkeypatch.setenv(name, "")

    settings = Settings(_env_file=None)

    assert settings.diag_dir is None
    assert settings.admin_page_url is None


@pytest.mark.parametrize(
    ("variable", "value", "field", "expected"),
    OPTIONAL_SETTINGS,
    ids=[entry[0] for entry in OPTIONAL_SETTINGS],
)
def test_환경_변수_RAG_는_해당_칸으로_읽힌다(
    required_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
    value: str,
    field: str,
    expected: object,
) -> None:
    monkeypatch.setenv(variable, value)

    settings = Settings(_env_file=None)

    assert getattr(settings, field) == expected


@pytest.mark.parametrize("missing", sorted(REQUIRED))
def test_필수_설정이_하나라도_없으면_시작하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)

    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)

    assert [error["loc"] for error in caught.value.errors()] == [
        (missing.removeprefix("RAG_").lower(),)
    ]


def test_허용_호스트가_비어_있으면_시작하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_ALLOWED_HOSTS", " , ")

    with pytest.raises(ValidationError, match="RAG_ALLOWED_HOSTS"):
        Settings(_env_file=None)


def test_허용_호스트는_쉼표로_여럿을_준다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_ALLOWED_HOSTS", "rag.example.org, internal:8000")

    assert Settings(_env_file=None).allowed_hosts == ["rag.example.org", "internal:8000"]


def test_작업_재시도_백오프의_바탕은_실수를_받는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_JOB_BACKOFF_BASE_SECONDS", "0.01")

    assert Settings(_env_file=None).job_backoff_base_seconds == 0.01


def test_리랭커_끝점을_비우면_리랭커가_없다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", "")

    assert Settings(_env_file=None).default_reranker_url is None


def test_모르는_로그_형식은_거부한다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_LOG_FORMAT", "xml")

    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)

    assert [(error["loc"], error["type"]) for error in caught.value.errors()] == [
        (("log_format",), "literal_error")
    ]


@pytest.mark.parametrize("value", ["Asia/Seol", "서울", "", "../etc/passwd", "UTC+9"])
def test_모르는_시간대_이름은_값을_싣지_않고_거부한다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, value: str
) -> None:
    monkeypatch.chdir(tmp_path)  # `load_settings`는 작업 폴더의 `.env`도 읽는다
    monkeypatch.setenv("RAG_SCHEDULE_TIMEZONE", value)

    with pytest.raises(ConfigurationError) as caught:
        load_settings()

    assert "RAG_SCHEDULE_TIMEZONE" in str(caught.value)
    if value:
        assert value not in str(caught.value)


def test_임베딩_끝점이_없으면_기본_지식베이스를_만들_설정이_모자라다(
    required_environment: None,
) -> None:
    settings = Settings(_env_file=None)

    with pytest.raises(ConfigurationError, match="RAG_DEFAULT_EMBEDDING_URL"):
        settings.default_knowledge_base()


def test_기본_지식베이스의_설정을_묶어_낸다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", "http://emb:80")
    monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", "")

    default = Settings(_env_file=None).default_knowledge_base()

    assert default.embedding_url == "http://emb:80"
    assert default.embedding_model == "BAAI/bge-m3"
    assert default.embedding_dimensions == 1024
    assert (default.reranker_url, default.reranker_model) == (None, None)
    assert (default.chunking.strategy, default.chunking.max_tokens) == ("structure_first", 512)
    assert default.chunking.overlap_tokens == 64


def test_기본_지식베이스의_최소_점수는_리랭커가_있으면_실리고_빈_값은_거르지_않음이다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", "http://emb:80")
    monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", "http://rr:80")
    monkeypatch.setenv("RAG_DEFAULT_MIN_SCORE", "0.3")
    given = Settings(_env_file=None).default_knowledge_base().min_score
    monkeypatch.setenv("RAG_DEFAULT_MIN_SCORE", "")

    empty = Settings(_env_file=None).default_knowledge_base().min_score

    assert (given, empty) == (0.3, None)


def test_리랭커가_없는데_최소_점수가_있어도_설정을_읽는_자리는_거부하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 이 짝의 거부는 기본 지식베이스를 처음 만들 때만 한다. 그 뒤에는 설정의 최소 점수 값이 쓰이지
    # 않으므로 리랭커를 뺀 운영자가 쓰이지도 않는 값 때문에 서버가 뜨지 않으면 안 된다(그 거부는
    # `tests/test_migrate_command.py`가 본다).
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", "http://emb:80")
    monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", "")
    monkeypatch.setenv("RAG_DEFAULT_MIN_SCORE", "0.37")

    default = Settings(_env_file=None).default_knowledge_base()

    assert (default.reranker_url, default.min_score) == (None, 0.37)


@pytest.mark.parametrize("name", ["RAG_EVALUATION_MAX_QUERIES", "RAG_EVALUATION_RETENTION_DAYS"])
@pytest.mark.parametrize("value", ["0", "-1", "1.5", "abc"])
def test_평가_설정이_1_이상의_정수가_아니면_시작하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("value", ["-0.01", "1.01", "nan", "inf", "-inf", "abc"])
def test_최소_점수가_범위_밖이거나_유한하지_않거나_수가_아니면_시작하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_MIN_SCORE", value)

    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)

    assert [error["loc"] for error in caught.value.errors()] == [("default_min_score",)]


@pytest.mark.parametrize("value", ["0", "1"])
def test_최소_점수의_양_끝_값은_받는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("RAG_DEFAULT_MIN_SCORE", value)

    assert Settings(_env_file=None).default_min_score == float(value)


def test_후보_수는_pgvector가_받는_ef_search_상한까지만_받는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_SEARCH_CANDIDATES", "1000")
    accepted = Settings(_env_file=None).search_candidates
    monkeypatch.setenv("RAG_SEARCH_CANDIDATES", "1001")

    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)

    assert accepted == 1000
    assert [error["loc"] for error in caught.value.errors()] == [("search_candidates",)]


def test_기본_top_k가_최대_top_k를_넘으면_시작하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_SEARCH_MAX_TOP_K", "50")
    monkeypatch.setenv("RAG_SEARCH_DEFAULT_TOP_K", "50")
    accepted = Settings(_env_file=None).search_default_top_k
    monkeypatch.setenv("RAG_SEARCH_DEFAULT_TOP_K", "51")

    with pytest.raises(ValidationError, match="RAG_SEARCH_DEFAULT_TOP_K"):
        Settings(_env_file=None)

    assert accepted == 50


# (토큰 분, 쉬는 분, 총 분, 어긴 칸). 각 줄은 범위나 순서를 하나만 어긴다.
LOGIN_MINUTES_VIOLATIONS = [
    ("0", "30", "480", "login_token_minutes"),
    ("16", "30", "480", "login_token_minutes"),
    ("5", "4", "480", "login_idle_minutes"),
    ("5", "1441", "43200", "login_idle_minutes"),
    ("5", "30", "29", "login_total_minutes"),
    ("5", "30", "43201", "login_total_minutes"),
    ("10", "10", "480", "login_idle_minutes"),
    ("15", "10", "480", "login_idle_minutes"),
]


@pytest.mark.parametrize(("token", "idle", "total", "field"), LOGIN_MINUTES_VIOLATIONS)
def test_로그인_유지_시간이_범위를_벗어나거나_수명이_쉬는_시간_이상이면_시작하지_않는다(
    required_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    token: str,
    idle: str,
    total: str,
    field: str,
) -> None:
    monkeypatch.setenv("RAG_LOGIN_TOKEN_MINUTES", token)
    monkeypatch.setenv("RAG_LOGIN_IDLE_MINUTES", idle)
    monkeypatch.setenv("RAG_LOGIN_TOTAL_MINUTES", total)

    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)

    assert [error["loc"] for error in caught.value.errors()] == [(field,)]


def test_로그인_유지_시간의_양_끝_값은_받는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_LOGIN_TOKEN_MINUTES", "15")
    monkeypatch.setenv("RAG_LOGIN_IDLE_MINUTES", "16")
    monkeypatch.setenv("RAG_LOGIN_TOTAL_MINUTES", "16")
    low = Settings(_env_file=None)
    monkeypatch.setenv("RAG_LOGIN_TOKEN_MINUTES", "1")
    monkeypatch.setenv("RAG_LOGIN_IDLE_MINUTES", "1440")
    monkeypatch.setenv("RAG_LOGIN_TOTAL_MINUTES", "43200")
    high = Settings(_env_file=None)

    assert (low.login_token_minutes, low.login_idle_minutes, low.login_total_minutes) == (
        15,
        16,
        16,
    )
    assert (high.login_idle_minutes, high.login_total_minutes) == (1440, 43200)


def test_도구_앞머리를_비워_주면_빈_목록이다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_PG_TOOLS_PREFIX", "")

    assert Settings(_env_file=None).pg_tools_prefix == []


@pytest.mark.parametrize("value", ["python helper.py", '{"a": 1}', "[1, 2]", '["a", ["b"]]'])
def test_도구_앞머리가_낱말의_JSON_목록이_아니면_시작하지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("RAG_PG_TOOLS_PREFIX", value)

    with pytest.raises(ConfigurationError) as caught:
        load_settings()

    # 입력 값을 메시지에 싣지 않는다(칸 이름과 오류 종류만 싣는다).
    assert "RAG_PG_TOOLS_PREFIX" in str(caught.value)
    assert value not in str(caught.value)


# ------------------------------------------------ Qdrant 비밀 키


@pytest.mark.parametrize(
    "value",
    ["", "two words", " leading", "trailing ", "비밀키", "key\twith-tab", "line\nbreak", "é"],
)
def test_Qdrant_비밀_키가_비었거나_HTTP_머리에_실을_수_없으면_까닭을_적고_값은_싣지_않는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, value: str
) -> None:
    monkeypatch.chdir(tmp_path)  # `load_settings`는 작업 폴더의 `.env`도 읽는다
    monkeypatch.setenv("RAG_QDRANT_API_KEY", value)

    with pytest.raises(ConfigurationError) as caught:
        load_settings()

    message = str(caught.value)
    assert "RAG_QDRANT_API_KEY" in message
    assert "HTTP 머리" in message
    if value.strip():
        assert value.strip() not in message


def test_Qdrant_비밀_키는_보이는_ASCII_글자를_모두_받는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    visible = "".join(chr(code) for code in range(0x21, 0x7F))
    monkeypatch.setenv("RAG_QDRANT_API_KEY", visible)

    assert Settings(_env_file=None).qdrant_api_key == visible


def test_Qdrant_비밀_키는_비밀_파일로도_읽는다(
    required_environment: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("RAG_QDRANT_API_KEY")
    (tmp_path / "RAG_QDRANT_API_KEY").write_text("key-from-file\n", encoding="utf-8")

    assert Settings(_env_file=None, _secrets_dir=tmp_path).qdrant_api_key == "key-from-file"
