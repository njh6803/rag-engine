"""설정 객체. 환경 변수 `RAG_*`, `.env`, 비밀 파일에서 읽는다(ADR 0015, 명세 "설정").

바깥 환경을 읽는 일이라 `adapters`에 둔다. `app`과 `domain`은 이 모듈을 import하지 않고, 기본
지식베이스의 설정만 값 객체(`default_knowledge_base`)로 넘겨받는다.

필수는 `RAG_DATABASE_URL`, `RAG_DATA_DIR`, `RAG_BACKUP_DIR`, `RAG_ALLOWED_HOSTS`, `RAG_QDRANT_URL`,
`RAG_QDRANT_API_KEY` 여섯이고 없으면 시작하지 않는다. 백업
폴더가 있고 쓸 수 있는지는 서버와 작업자가 뜰 때 `backup_folder_check`가 본다.
검증 오류의 메시지는 입력 값을 싣는다(연결 문자열의 비밀번호가 들 수 있다). 그래서 `load_settings`가
오류를 `ConfigurationError`로 바꿔 값이 아니라 칸 이름과 오류 종류(머리에 실을 수 없는 키는 고정
글의 까닭)만 싣고, `rag_engine.main`은 그 메시지만 찍는다.
"""

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Final, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    Field,
    SecretStr,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from rag_engine.app.default_records import DefaultKnowledgeBaseSettings
from rag_engine.domain.entities import ChunkingConfig
from rag_engine.domain.errors import ConfigurationError

# 도커의 비밀 파일 자리. 없는 폴더를 가리키면 pydantic-settings가 경고를 내므로 있을 때만 쓴다.
_SECRETS_DIR: Final = Path("/run/secrets")
# HTTP 머리의 값으로 실을 수 있는 글자(보이는 ASCII)만으로 된 글. 공백도 뺀다.
_HEADER_VALUE: Final = re.compile(r"[\x21-\x7e]+")
# 이 유형의 검증 오류만 `load_settings`가 까닭까지 싣는다. 까닭은 입력 값을 담지 않는 고정 글이다.
_HEADER_UNSAFE: Final = "header_unsafe"
_HEADER_UNSAFE_REASON: Final = "비었거나 HTTP 머리에 실을 수 없는 글자(공백, 한글 등)가 들었다"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RAG_",
        env_file=".env",
        env_file_encoding="utf-8",
        secrets_dir=_SECRETS_DIR if _SECRETS_DIR.is_dir() else None,
        extra="ignore",
    )

    if TYPE_CHECKING:
        # pydantic가 필드에서 지어 내는 생성자 시그니처는 필수 칸을 인자로 요구하고 `_env_file` 같은
        # 설정 읽기 인자를 모른다. 필수 칸은 환경에서 읽으므로 타입 검사에는 키워드 인자만 받는다고
        # 알린다. 실행에는 `BaseSettings.__init__`이 쓰인다.
        def __init__(self, **values: object) -> None: ...

    database_url: str
    data_dir: Path
    # 백업을 두는 폴더(백업 볼륨이 붙는 자리). 기본값이 없다. 백업이 조용히 만들어지지 않는 설치를
    # 두지 않으려는 것이다(backup-upgrade 명세 "설정").
    backup_dir: Path
    # 쉼표로 여럿을 준다. 기본의 JSON 해석을 끈다(`NoDecode`).
    allowed_hosts: Annotated[list[str], NoDecode]
    # 검색 저장소(Qdrant)의 주소와 비밀 키(ADR 0046). 주소가 `http`면 키와 벡터가 암호화되지 않은
    # 채 네트워크를 지난다. 안쪽 네트워크 밖의 Qdrant에는 `https` 주소를 쓴다.
    qdrant_url: str
    qdrant_api_key: str

    log_format: Literal["json", "text"] = "json"
    deleted_retention_days: int = Field(default=30, gt=0)
    # 끝난 동기화 기록을 남기는 날수. 지나면 정리 작업이 지운다. 원천마다 가장 최근 기록 하나는
    # 남긴다(source-sync 명세 "설정").
    sync_record_retention_days: int = Field(default=90, gt=0)
    # 검색에 걸린 시간의 줄을 남기는 날수. 지나면 작업자가 하루에 한 번 정리 작업이 도는 때에 함께
    # 지운다(admin 명세 "검색에 걸린 시간의 표").
    search_timing_retention_days: int = Field(default=30, gt=0)
    # 검색 품질 평가(eval-screen 명세 "설정"). 평가 세트 하나에 담는 질의의 상한과, 평가
    # 실행, 리랭크 점수와 판정의 기록을 남기는 날수다.
    evaluation_max_queries: int = Field(default=1000, gt=0)
    evaluation_retention_days: int = Field(default=90, gt=0)
    mcp_stateless: bool = True
    mcp_json_response: bool = False

    # 명세가 기본값을 정하지 않았다. 필수 칸에도 들지 않아 서버는 없이 뜨고, 기본 지식베이스를
    # 만드는 `migrate`가 없으면 설정 오류로 끝낸다(`default_knowledge_base`).
    default_embedding_url: str | None = None
    default_embedding_model: str = "BAAI/bge-m3"
    default_embedding_dimensions: int = Field(default=1024, gt=0)
    # 기본 설치는 리랭커를 켜지 않는다(ADR 0010 이력 2026-11-17). 켜는 설치가 끝점을 적는다.
    default_reranker_url: str | None = None
    default_reranker_model: str = "BAAI/bge-reranker-v2-m3"
    # 기본 지식베이스의 검색 최소 점수. 비우면 거르지 않는다. 범위 밖과 `nan`·`inf`는 설정 오류다.
    # 값을 정하는 것은 운영자의 몫이고 기본으로 정해 두지 않는다(ADR 0017 이력 2026-11-16).
    default_min_score: float | None = Field(default=None, ge=0, le=1)
    default_chunking_strategy: str = "structure_first"
    default_chunk_tokens: int = Field(default=512, gt=0)
    default_chunk_overlap_tokens: int = Field(default=64, ge=0)

    max_upload_mb: int = Field(default=100, gt=0)
    worker_concurrency: int = Field(default=2, gt=0)
    worker_poll_seconds: int = Field(default=5, gt=0)
    # 일정 표현식의 시각을 읽는 시간대(IANA 이름). 설치 전체에 하나이고 서버와 작업자가 같은 값을
    # 읽는다. 모르는 이름이면 기동을 거부한다(source-sync 명세 "설정"). 저장하는 시각은 모두 UTC다.
    schedule_timezone: str = "Asia/Seoul"
    job_lease_seconds: int = Field(default=600, gt=0)
    # 작업자가 커넥터 호출 하나(목록의 다음 항목 하나, 파일 하나 읽기)를 기다리는 한도(source-sync
    # 명세 "설정"). 작업 담당 기록의 기한과 따로 둔다.
    source_read_timeout_seconds: int = Field(default=600, gt=0)
    job_max_attempts: int = Field(default=6, gt=0)
    job_backoff_base_seconds: float = Field(default=30.0, gt=0)
    tei_batch_size: int = Field(default=32, gt=0)
    tei_timeout_seconds: int = Field(default=60, gt=0)

    parse_timeout_seconds: int = Field(default=300, gt=0)
    parse_memory_mb: int = Field(default=2048, gt=0)
    parse_max_pages: int = Field(default=1000, gt=0)
    parse_max_unzipped_mb: int = Field(default=512, gt=0)
    parse_max_compression_ratio: int = Field(default=100, gt=0)
    parse_max_text_mb: int = Field(default=64, gt=0)

    # pgvector의 `hnsw.ef_search`는 1부터 1000까지만 받고, 검색이 이 값을 그대로 그 설정에 넣는다.
    search_candidates: int = Field(default=50, gt=0, le=1000)
    search_default_top_k: int = Field(default=10, gt=0)
    search_max_top_k: int = Field(default=50, gt=0)
    search_timeout_seconds: int = Field(default=20, gt=0)
    # `get_document`가 한 번에 내는 전문 창의 최대 글자 수(코드 포인트). 클라이언트마다 도구 출력의
    # 상한이 있어, 전문 전체를 한 번에 내지 않고 이 크기로 나눠 낸다(명세 "MCP 도구").
    document_text_max_chars: int = Field(default=20000, gt=0)

    # 로그인 유지 시간 셋(분. admin 명세 "로그인 상태"). 짧은 JWT의 수명은 쉬는 시간보다 짧아야 하고
    # 총 시간은 쉬는 시간 이상이어야 한다. 순서를 어긴 칸을 `loc`에 드러내려고 칸마다 검증한다.
    login_token_minutes: int = Field(default=5, ge=1, le=15)
    login_idle_minutes: int = Field(default=30, ge=5, le=1440)
    login_total_minutes: int = Field(default=480, ge=5, le=43200)

    # 데이터베이스 도구(`pg_dump`, `pg_restore`, `psql`)를 띄우는 명령 앞에 붙일 낱말들의 JSON 목록.
    # 개발과 시험에서만 쓴다. 운영에서는 비어 있어 도구를 바로 띄운다. 설치 안내에 적지 않고 단독
    # compose도 주지 않는다(backup-upgrade 명세 "설정"). 기본의 JSON 해석을 끄고(`NoDecode`) 잘못된
    # 값의 메시지가 입력을 싣지 않게 직접 읽는다.
    pg_tools_prefix: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # 진단 묶음을 두는 폴더(묶음 볼륨이 붙는 자리)와, 서버에서 관리자 페이지 컨테이너에 닿는 주소.
    # 둘 다 기본값이 없는 선택 설정이라 없어도 서버와 작업자와 `migrate`가 뜬다. 서버는 뜰 때 폴더를
    # 보지 않는다. 폴더를 보는 일은 진단 묶음 요청이 짓는다(diag-bundle 명세 "설정", "묶음 폴더가
    # 없거나 쓸 수 없을 때"). 단독 compose는 둘을 서버 서비스에만 준다.
    diag_dir: Path | None = None
    admin_page_url: str | None = None

    # 관련성을 판정할 LLM의 주소, 모델, 키(eval-screen 명세 "설정"). 이름은 평가 도구가 환경에서
    # 직접 읽는 것과 같다. 셋이 모두 있을 때만 판정기를 조립한다(`judge_settings.py`의
    # `installed_judge_settings`). 일부만 있거나 주소가 틀려도 설정 오류로 막지 않는다. 키는 글로
    # 바꾸어도 가려지는 형식으로 든다(원칙 V).
    judge_url: str | None = None
    judge_model: str | None = None
    judge_api_key: SecretStr | None = None

    @field_validator("login_idle_minutes")
    @classmethod
    def _require_idle_longer_than_token(cls, idle: int, info: ValidationInfo) -> int:
        token = info.data.get("login_token_minutes")
        if token is not None and idle <= token:
            raise ValueError("쉬는 시간은 짧은 JWT의 수명보다 길어야 한다")
        return idle

    @field_validator("login_total_minutes")
    @classmethod
    def _require_total_not_shorter_than_idle(cls, total: int, info: ValidationInfo) -> int:
        idle = info.data.get("login_idle_minutes")
        if idle is not None and total < idle:
            raise ValueError("총 시간은 쉬는 시간 이상이어야 한다")
        return total

    @field_validator("pg_tools_prefix", mode="before")
    @classmethod
    def _read_pg_tools_prefix(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        if not value.strip():
            return []
        try:
            return json.loads(value)
        except ValueError:
            # 입력 값을 메시지에 싣지 않는다(원칙 V. `load_settings`가 칸 이름과 종류만 싣는다).
            raise ValueError("JSON 목록이 아니다. 낱말의 JSON 목록을 적어야 한다") from None

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_allowed_hosts(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return [host.strip() for host in value.split(",") if host.strip()]

    @field_validator("allowed_hosts")
    @classmethod
    def _require_allowed_hosts(cls, hosts: list[str]) -> list[str]:
        if not hosts:
            raise ValueError("RAG_ALLOWED_HOSTS가 비어 있다. 하나 이상 적어야 기동한다(ADR 0014)")
        return hosts

    @field_validator("qdrant_api_key")
    @classmethod
    def _require_header_safe_key(cls, key: str) -> str:
        # 키는 요청의 HTTP 머리에 실린다. 실을 수 없는 글자면 첫 요청에서야 실패하므로 기동 때
        # 거른다.
        if not _HEADER_VALUE.fullmatch(key):
            raise PydanticCustomError(_HEADER_UNSAFE, _HEADER_UNSAFE_REASON)
        return key

    @field_validator("schedule_timezone")
    @classmethod
    def _require_known_timezone(cls, name: str) -> str:
        try:
            ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            # 입력 값을 메시지에 싣지 않는다(원칙 V. `load_settings`가 칸 이름과 종류만 싣는다).
            raise ValueError("모르는 시간대 이름이다. IANA 이름을 적어야 한다") from None
        return name

    @field_validator(
        "default_reranker_url", "default_min_score", "diag_dir", "admin_page_url", mode="before"
    )
    @classmethod
    def _empty_means_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("judge_url", "judge_model", "judge_api_key", mode="before")
    @classmethod
    def _strip_judge_value(cls, value: object) -> object:
        # 공백만 든 값은 없는 것으로 본다(평가 도구와 같다). 앞뒤 공백도 뗀다. 값에 딸려 온 줄
        # 끝(`\r`)이 남으면 주소로 읽히지 않고, 키는 요청의 헤더에 실리지 못한다.
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def _require_default_top_k_within_max(self) -> "Settings":
        # 검색이 `top_k`의 상한을 강제하므로, 기본값이 상한을 넘으면 `top_k`를 주지 않은 모든 검색이
        # 요청 때마다 `invalid_argument`가 된다. 기동 때 걸러 설정 오류를 바로 드러낸다.
        if self.search_default_top_k > self.search_max_top_k:
            raise ValueError(
                f"RAG_SEARCH_DEFAULT_TOP_K({self.search_default_top_k})가 "
                f"RAG_SEARCH_MAX_TOP_K({self.search_max_top_k})보다 크다"
            )
        return self

    def default_knowledge_base(self) -> DefaultKnowledgeBaseSettings:
        has_reranker = self.default_reranker_url is not None
        if self.default_embedding_url is None:
            raise ConfigurationError("RAG_DEFAULT_EMBEDDING_URL이 없다. 임베딩 끝점을 적어야 한다")
        # 최소 점수 값과 리랭커 주소의 짝은 여기서 가르지 않는다. 그 값은 기본 지식베이스를 처음
        # 만들 때만 쓰이므로 만드는 유스케이스(`ensure_default_records`)가 그때만 거부한다.
        return DefaultKnowledgeBaseSettings(
            embedding_url=self.default_embedding_url,
            embedding_model=self.default_embedding_model,
            embedding_dimensions=self.default_embedding_dimensions,
            reranker_url=self.default_reranker_url,
            reranker_model=self.default_reranker_model if has_reranker else None,
            chunking=ChunkingConfig(
                strategy=self.default_chunking_strategy,
                max_tokens=self.default_chunk_tokens,
                overlap_tokens=self.default_chunk_overlap_tokens,
            ),
            min_score=self.default_min_score,
        )


def load_settings() -> Settings:
    """환경에서 설정을 읽는다. 검증 오류의 메시지는 입력 값(연결 문자열의 비밀번호)을 싣고 원인
    사슬에도 남으므로, 칸 이름과 오류 유형(머리에 실을 수 없는 키는 고정 글의 까닭)만 담은
    `ConfigurationError`로 바꾸고 사슬을 끊는다."""
    try:
        return Settings()
    except ValidationError as error:
        prefix = Settings.model_config.get("env_prefix", "")
        problems = (
            f"{prefix}{'.'.join(str(part) for part in problem['loc']).upper()}: "
            f"{problem['msg'] if problem['type'] == _HEADER_UNSAFE else problem['type']}"
            for problem in error.errors()
        )
        raise ConfigurationError("; ".join(problems)) from None
