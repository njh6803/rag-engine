"""표 서른셋의 정의(SQLAlchemy Core). 색인 형식의 원천은 alembic 마이그레이션이고 이 파일은 그
모양을 코드에 둔다.

칸과 제약은 명세 "데이터 모델과 스키마" 절이다. 마이그레이션과 표·칸의 이름, 널 허용, 색인·유일·
외래 키가 어긋나지 않는지는 시험이 대 본다(`tests/adapters/test_migrations.py`). 칸의 타입, 서버
기본값, CHECK 제약은 그 비교가 보지 않으므로 마이그레이션을 고칠 때 이 파일도 손으로 맞춘다.

제약 이름의 규칙(`NAMING_CONVENTION`)은 마이그레이션이 이름을 짓는 데도 쓰인다. 이미 적용된 버전과
이름이 달라지므로 바꾸지 않는다.

벡터 열은 차원을 적지 않은 `vector`이고 버전마다의 HNSW 부분 색인은 버전을 만드는 쪽이 만든다(명세).
키워드 열의 GIN 색인은 표 전체에 하나다.
"""

from typing import Final
from uuid import UUID

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR

NAMING_CONVENTION: Final = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)


def _timestamp() -> sa.TIMESTAMP:
    return sa.TIMESTAMP(timezone=True)


def _id_column() -> sa.Column[UUID]:
    return sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True)


sources = sa.Table(
    "sources",
    metadata,
    _id_column(),
    sa.Column("name", sa.Text, nullable=False, unique=True),
    sa.Column("kind", sa.Text, nullable=False),
    # 아래 일곱 칸은 가져오는(`pull`) 원천만 쓴다(마이그레이션 0004).
    sa.Column("connector", sa.Text),
    sa.Column("config", JSONB),
    sa.Column("group_id", sa.Uuid, sa.ForeignKey("groups.id")),
    sa.Column("schedule", sa.Text),
    sa.Column("next_run_at", _timestamp()),
    sa.Column("paused", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("exclude_patterns", ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'")),
    sa.Column("deleted_at", _timestamp()),
    sa.Column("created_at", _timestamp(), nullable=False, server_default=sa.text("now()")),
    sa.CheckConstraint("kind IN ('push', 'pull')", name="kind"),
    sa.CheckConstraint(
        "kind <> 'push' OR (connector IS NULL AND config IS NULL AND group_id IS NULL"
        " AND schedule IS NULL AND next_run_at IS NULL AND paused = false"
        " AND exclude_patterns = '{}')",
        name="push_columns_empty",
    ),
    sa.CheckConstraint(
        "kind <> 'pull' OR (connector IS NOT NULL AND config IS NOT NULL AND group_id IS NOT NULL)",
        name="pull_columns_present",
    ),
    sa.CheckConstraint(
        "config IS NULL OR jsonb_typeof(config) = 'object'", name="config_is_object"
    ),
)

groups = sa.Table(
    "groups",
    metadata,
    _id_column(),
    sa.Column("name", sa.Text, nullable=False, unique=True),
    sa.Column("description", sa.Text, nullable=False, server_default=""),
    # 기본 그룹의 표시(마이그레이션 0008). 기본 그룹은 이름이 아니라 이 표시로 찾는다.
    sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false()),
    # 기본 그룹 표시가 참인 행은 하나뿐이다.
    sa.Index(
        "uq_groups_is_default",
        "is_default",
        unique=True,
        postgresql_where=sa.text("is_default"),
    ),
)

knowledge_bases = sa.Table(
    "knowledge_bases",
    metadata,
    _id_column(),
    sa.Column("name", sa.Text, nullable=False, unique=True),
    sa.Column("description", sa.Text, nullable=False, server_default=""),
    sa.Column("embedding_endpoint", sa.Text, nullable=False),
    sa.Column("embedding_model", sa.Text, nullable=False),
    sa.Column("embedding_dimensions", sa.Integer, nullable=False),
    sa.Column("reranker_endpoint", sa.Text),
    sa.Column("reranker_model", sa.Text),
    sa.Column("chunking_strategy", sa.Text, nullable=False),
    sa.Column("chunk_tokens", sa.Integer, nullable=False),
    sa.Column("chunk_overlap_tokens", sa.Integer, nullable=False),
    sa.Column(
        "current_index_version_id",
        sa.Uuid,
        sa.ForeignKey("index_versions.id", use_alter=True),
    ),
    sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false()),
    # 검색의 최소 점수 기본값. 널이면 거르지 않는다(마이그레이션 0003).
    sa.Column("min_score", sa.Float),
    # 이 지식베이스가 리랭커를 쓰기로 했는지(마이그레이션 0008). 설치에서 리랭커를 뺐다가 다시
    # 넣어도 이 선택을 기억한다. 리랭커 주소는 설치가 정하고 이 칸이 참일 때만 적힌다.
    sa.Column("reranker_enabled", sa.Boolean, nullable=False, server_default=sa.false()),
    # 이 지식베이스의 조각을 설치 밖의 LLM에 보내도 되는지(마이그레이션 0012). 기본은 거짓이다.
    sa.Column("llm_export_allowed", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.CheckConstraint("min_score >= 0 AND min_score <= 1", name="min_score_in_unit_range"),
    # 기본 지식베이스 표시가 참인 행은 하나뿐이다.
    sa.Index(
        "uq_knowledge_bases_is_default",
        "is_default",
        unique=True,
        postgresql_where=sa.text("is_default"),
    ),
)

knowledge_base_groups = sa.Table(
    "knowledge_base_groups",
    metadata,
    sa.Column("knowledge_base_id", sa.Uuid, sa.ForeignKey("knowledge_bases.id"), primary_key=True),
    sa.Column("group_id", sa.Uuid, sa.ForeignKey("groups.id"), primary_key=True),
)

index_versions = sa.Table(
    "index_versions",
    metadata,
    _id_column(),
    # 비면 주인 없는 버전이다(삭제한 지식베이스의 버전. 작업자가 조각을 비운 뒤 행을 지운다).
    sa.Column("knowledge_base_id", sa.Uuid, sa.ForeignKey("knowledge_bases.id")),
    sa.Column("schema_version", sa.Integer, nullable=False),
    sa.Column("embedding_endpoint", sa.Text, nullable=False),
    sa.Column("embedding_model", sa.Text, nullable=False),
    sa.Column("embedding_dimensions", sa.Integer, nullable=False),
    sa.Column("chunking_config", JSONB, nullable=False),
    sa.Column("chunking_hash", sa.Text, nullable=False),
    sa.Column("tokenizer_version", sa.Text, nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("retired_at", _timestamp()),
    # 아래 일곱은 재색인 기록이다. 지식베이스를 만들 때의 첫 색인과 기록이 생기기 전에 끝난 버전은
    # 모두 비어 있다.
    sa.Column("reindex_reasons", ARRAY(sa.Text)),
    sa.Column("changed_chunking", ARRAY(sa.Text)),
    sa.Column("finished_at", _timestamp()),
    sa.Column("outcome", sa.Text),
    sa.Column("failed_searchable", sa.Integer),
    sa.Column("failed_missing", sa.Integer),
    sa.Column("top_failure_code", sa.Text),
    sa.CheckConstraint("status IN ('building', 'current', 'retired')", name="status"),
    sa.CheckConstraint("outcome IN ('switched', 'kept')", name="outcome"),
)

documents = sa.Table(
    "documents",
    metadata,
    _id_column(),
    sa.Column("source_id", sa.Uuid, sa.ForeignKey("sources.id"), nullable=False),
    sa.Column("key", sa.Text, nullable=False),
    sa.Column("group_id", sa.Uuid, sa.ForeignKey("groups.id"), nullable=False),
    sa.Column("title", sa.Text, nullable=False),
    sa.Column("mime", sa.Text, nullable=False),
    sa.Column("size_bytes", sa.BigInteger, nullable=False),
    sa.Column("content_hash", sa.Text, nullable=False),
    # 가져오는 원천의 문서는 원본을 따로 보관하지 않아 비어 있다(마이그레이션 0004).
    sa.Column("blob_path", sa.Text),
    sa.Column("metadata", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    sa.Column("updated_at", _timestamp(), nullable=False),
    sa.Column("effective_date", sa.Date),
    sa.Column("access_groups", ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'")),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("error_code", sa.Text),
    sa.Column("generation", sa.BigInteger, nullable=False),
    sa.Column("deleted_at", _timestamp()),
    sa.Column("purged_at", _timestamp()),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("modified_at", _timestamp(), nullable=False),
    sa.Column("change_marker", sa.Text),
    sa.Column("skip_reason", sa.Text),
    sa.Column("deleted_with_source", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.UniqueConstraint("source_id", "key"),
    sa.CheckConstraint("status IN ('received', 'parsed', 'failed', 'skipped')", name="status"),
    sa.CheckConstraint(
        "skip_reason IS NULL OR (status = 'skipped' AND skip_reason IN ('encrypted', 'no_text'))",
        name="skip_reason",
    ),
    sa.CheckConstraint("jsonb_typeof(metadata) = 'object'", name="metadata_is_object"),
)

document_contents = sa.Table(
    "document_contents",
    metadata,
    sa.Column("document_id", sa.Uuid, sa.ForeignKey("documents.id"), primary_key=True),
    sa.Column("parser_name", sa.Text, nullable=False),
    sa.Column("parser_interface_version", sa.Text, nullable=False),
    sa.Column("parser_library_version", sa.Text, nullable=False),
    sa.Column("blocks", JSONB, nullable=False),
    sa.Column("parsed_content_hash", sa.Text, nullable=False),
    sa.Column("text_hash", sa.Text, nullable=False),
    sa.Column("parsed_at", _timestamp(), nullable=False),
)

document_index_states = sa.Table(
    "document_index_states",
    metadata,
    sa.Column("document_id", sa.Uuid, sa.ForeignKey("documents.id"), primary_key=True),
    sa.Column("index_version_id", sa.Uuid, sa.ForeignKey("index_versions.id"), primary_key=True),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("chunk_count", sa.Integer, nullable=False),
    sa.Column("built_content_hash", sa.Text),
    sa.Column("error_code", sa.Text),
    sa.Column("updated_at", _timestamp(), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'indexed', 'failed')", name="status"),
)

# 재색인에서 새 조각을 만들지 못한 문서다(마이그레이션 0015). 색인 상태의 행에 적지 않는 것은 문서를
# 다시 맡을 때 앞의 실패가 적힌 행을 지우기 때문이다.
reindex_misses = sa.Table(
    "reindex_misses",
    metadata,
    sa.Column(
        "document_id",
        sa.Uuid,
        sa.ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column(
        "index_version_id",
        sa.Uuid,
        sa.ForeignKey("index_versions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column("content_hash", sa.Text, nullable=False),
    sa.Column("by_model", sa.Boolean, nullable=False),
    sa.Index("ix_reindex_misses_index_version_id", "index_version_id"),
)


# 검색 사본의 상태. 색인 버전마다 한 줄이고, 줄이 없으면 그 버전의 사본이 없다(마이그레이션 0016).
search_copies = sa.Table(
    "search_copies",
    metadata,
    sa.Column(
        "index_version_id",
        sa.Uuid,
        sa.ForeignKey("index_versions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column("copy_id", sa.Uuid, nullable=False),
    sa.Column("format_version", sa.Integer, nullable=False),
    sa.Column("fill_started_at", _timestamp(), nullable=False),
    sa.Column("collection_created_at", _timestamp()),
    sa.Column("filled_at", _timestamp()),
    sa.Column("rejection_code", sa.Text),
    sa.Column("rejected_at", _timestamp()),
)

# 반영 대기 표시. 문서의 조각은 바뀌었는데 사본에는 아직 반영하지 않았다는 줄이다(마이그레이션
# 0016). 문서 행은 가리키지 않는다. 문서 행이 지워진 뒤에도 남아 사본의 조각을 지우게 한다.
search_copy_marks = sa.Table(
    "search_copy_marks",
    metadata,
    sa.Column("document_id", sa.Uuid, primary_key=True),
    sa.Column(
        "index_version_id",
        sa.Uuid,
        sa.ForeignKey("index_versions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column("number", sa.BigInteger, sa.Identity(), nullable=False),
    sa.Column("left_by_filling", sa.Boolean, nullable=False),
    sa.Column("left_by_chunk_change", sa.Boolean, nullable=False),
    sa.Column("first_marked_at", _timestamp(), nullable=False),
    sa.Column("failure_code", sa.Text),
    sa.Column("failed_at", _timestamp()),
    sa.Index("ix_search_copy_marks_index_version_id", "index_version_id"),
)


def _chunk_columns() -> list[sa.Column[object]]:
    """조각과 보관 조각이 함께 쓰는 칸. 복사한 칸(그룹, 갱신일, 시행일, 접근 그룹)을 든다."""
    return [
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("document_id", sa.Uuid, sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("index_version_id", sa.Uuid, sa.ForeignKey("index_versions.id"), nullable=False),
        sa.Column("ordinal", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("token_count", sa.Integer, nullable=False),
        sa.Column("location", JSONB, nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column("keywords", TSVECTOR, nullable=False),
        sa.Column("source_content_hash", sa.Text, nullable=False),
        sa.Column("group_id", sa.Uuid, sa.ForeignKey("groups.id"), nullable=False),
        sa.Column("updated_at", _timestamp(), nullable=False),
        sa.Column("effective_date", sa.Date),
        sa.Column("access_groups", ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'")),
        # 재색인에서 새 조각을 만들지 못해 앞 색인 버전에서 옮겨 담은 조각이면 참이다(마이그레이션
        # 0013).
        sa.Column("old_settings", sa.Boolean, nullable=False, server_default=sa.false()),
    ]


chunks = sa.Table(
    "chunks",
    metadata,
    *_chunk_columns(),
    sa.UniqueConstraint("index_version_id", "document_id", "ordinal"),
    sa.Index("ix_chunks_document_id", "document_id"),
    # 키워드의 GIN 색인은 표 전체에 하나다. 조건에 색인 버전 참조가 함께 들어 GIN 뒤의 필터로
    # 좁혀진다.
    sa.Index("ix_chunks_keywords", "keywords", postgresql_using="gin"),
)

# 삭제 보관함은 같은 칸에 보관 시각을 더한 것이고 벡터·키워드 색인은 없다.
archived_chunks = sa.Table(
    "archived_chunks",
    metadata,
    *_chunk_columns(),
    sa.Column("archived_at", _timestamp(), nullable=False),
    sa.Index("ix_archived_chunks_document_id", "document_id"),
)

jobs = sa.Table(
    "jobs",
    metadata,
    _id_column(),
    sa.Column("kind", sa.Text, nullable=False),
    # 색인 작업만 문서를 가리키고 원천 단위 작업은 원천을 가리킨다(마이그레이션 0004).
    sa.Column("document_id", sa.Uuid, sa.ForeignKey("documents.id")),
    sa.Column("source_id", sa.Uuid, sa.ForeignKey("sources.id")),
    sa.Column("options", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("attempts", sa.Integer, nullable=False, server_default=sa.text("0")),
    sa.Column("run_after", _timestamp(), nullable=False),
    sa.Column("leased_until", _timestamp()),
    sa.Column("worker_id", sa.Text),
    sa.Column("raised_generation", sa.BigInteger),
    sa.Column("last_error_code", sa.Text),
    sa.Column("request_id", sa.Uuid, nullable=False),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("started_at", _timestamp()),
    sa.Column("finished_at", _timestamp()),
    sa.CheckConstraint(
        "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
        " 'backup', 'reconcile_knowledge_base', 'move_source_group', 'run_evaluation',"
        " 'judge_evaluation')",
        name="kind",
    ),
    sa.CheckConstraint("status IN ('queued', 'running', 'succeeded', 'failed')", name="status"),
    sa.CheckConstraint(
        "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
        " OR (kind IN ('sync_source', 'delete_source', 'restore_source', 'move_source_group')"
        " AND source_id IS NOT NULL AND document_id IS NULL)"
        " OR (kind IN ('cleanup', 'backup', 'reconcile_knowledge_base', 'run_evaluation',"
        " 'judge_evaluation') AND source_id IS NULL AND document_id IS NULL)",
        name="references_match_kind",
    ),
    sa.CheckConstraint("jsonb_typeof(options) = 'object'", name="options_is_object"),
    # 같은 문서의 대기 작업은 하나다(ADR 0009).
    sa.Index(
        "uq_jobs_document_id_queued",
        "document_id",
        unique=True,
        postgresql_where=sa.text("status = 'queued'"),
    ),
    # 문서에 대기·실행 중인 작업이 있는지 묻는 질의(`has_active_job`)를 받는다. 술어가 질의의
    # `IN` 목록과 같아야 플래너가 쓴다.
    sa.Index(
        "ix_jobs_document_id_active",
        "document_id",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    ),
    # 같은 원천의 같은 종류 작업은 대기 중이거나 실행 중일 때 하나뿐이다. 원천이 빈 정리 작업도
    # 하나로 보려고 빈 값끼리 같은 값으로 친다. 맞추기 작업은 실행 중인 것 옆에 대기 작업이 하나
    # 있을 수 있어 뺀다(바로 아래 색인이 맡는다). 평가와 판정의 작업은 실행마다 따로라서 뺀다.
    sa.Index(
        "uq_jobs_source_id_kind_active",
        "source_id",
        "kind",
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text(
            "document_id IS NULL AND status IN ('queued', 'running')"
            " AND kind NOT IN ('reconcile_knowledge_base', 'run_evaluation', 'judge_evaluation')"
        ),
    ),
    # 같은 지식베이스의 대기 중인 맞추기 작업은 하나다. 지식베이스 UUID는 옵션에 담겨 있고, UUID가
    # 빈 작업(주인 없는 버전만 비우는 것)끼리도 같은 것으로 센다.
    sa.Index(
        "uq_jobs_reconcile_knowledge_base_queued",
        sa.text("(options ->> 'knowledge_base_id')"),
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("kind = 'reconcile_knowledge_base' AND status = 'queued'"),
    ),
    # 같은 평가 실행의 대기 중인 작업은 종류마다 하나다. 실행 UUID는 옵션에 담겨 있다.
    sa.Index(
        "uq_jobs_evaluation_run_queued",
        "kind",
        sa.text("(options ->> 'run_id')"),
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text(
            "kind IN ('run_evaluation', 'judge_evaluation') AND status = 'queued'"
        ),
    ),
    # 색인 작업이 아닌 작업을 꺼내는 질의를 받는다.
    sa.Index(
        "ix_jobs_not_index_document_run_after",
        "run_after",
        "id",
        postgresql_where=sa.text("kind <> 'index_document' AND status IN ('queued', 'running')"),
    ),
)

# 동기화 한 번의 기록(마이그레이션 0004).
sync_records = sa.Table(
    "sync_records",
    metadata,
    _id_column(),
    sa.Column("source_id", sa.Uuid, sa.ForeignKey("sources.id"), nullable=False),
    # 작업 행을 지워도(원천 삭제가 대기 중인 동기화 작업을 지운다) 기록은 남는다.
    sa.Column("job_id", sa.Uuid, sa.ForeignKey("jobs.id", ondelete="SET NULL")),
    sa.Column("trigger", sa.Text, nullable=False),
    sa.Column("options", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("started_at", _timestamp()),
    sa.Column("finished_at", _timestamp()),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("failure_code", sa.Text),
    # 목록을 받지 못한 실패에서는 비어 있고 받았는데 0건이면 0이다(명세 "동기화 기록").
    sa.Column("listed", sa.Integer),
    sa.Column("added", sa.Integer, nullable=False, server_default=sa.text("0")),
    sa.Column("updated", sa.Integer, nullable=False, server_default=sa.text("0")),
    sa.Column("deleted", sa.Integer, nullable=False, server_default=sa.text("0")),
    sa.Column("unchanged", sa.Integer, nullable=False, server_default=sa.text("0")),
    sa.Column("skipped", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    sa.Column("not_accepted", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    sa.Column("failed", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    # 운영자가 취소를 요청한 시각과 처리를 마친 파일의 수(마이그레이션 0006). 이 칸이 생기기 전의
    # 기록은 둘 다 비어 있다.
    sa.Column("cancel_requested_at", _timestamp()),
    sa.Column("processed", sa.Integer),
    sa.CheckConstraint(
        "status IN ('queued', 'running', 'succeeded', 'failed', 'not_started')", name="status"
    ),
    sa.CheckConstraint("trigger IN ('schedule', 'manual')", name="trigger"),
    sa.CheckConstraint("jsonb_typeof(options) = 'object'", name="options_is_object"),
    sa.CheckConstraint("jsonb_typeof(skipped) = 'object'", name="skipped_is_object"),
    sa.CheckConstraint("jsonb_typeof(not_accepted) = 'object'", name="not_accepted_is_object"),
    sa.CheckConstraint("jsonb_typeof(failed) = 'object'", name="failed_is_object"),
    # 원천마다 가장 최근 기록을 찾는다.
    sa.Index("ix_sync_records_source_id_created_at", "source_id", "created_at"),
    # 작업 행을 지우면 `ON DELETE SET NULL`이 그 작업의 기록을 찾는다.
    sa.Index("ix_sync_records_job_id", "job_id"),
)

tokens = sa.Table(
    "tokens",
    metadata,
    _id_column(),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("token_hash", sa.Text, nullable=False, unique=True),
    sa.Column("role", sa.Text, nullable=False),
    sa.Column("knowledge_base_ids", ARRAY(sa.Uuid), nullable=False, server_default=sa.text("'{}'")),
    sa.Column("expires_at", _timestamp()),
    sa.Column("revoked_at", _timestamp()),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.CheckConstraint("role IN ('admin', 'reader')", name="role"),
)

# 운영자 계정과 로그인 쪽 표 여섯과 검색에 걸린 시간의 표(마이그레이션 0006). 시각 칸은 기본값이
# 없다. 어댑터가 쓰는 시각은 모두 주입한 시계에서 읽는다(명세 "데이터 모델과 스키마").
operator_accounts = sa.Table(
    "operator_accounts",
    metadata,
    sa.Column("name", sa.Text, primary_key=True),
    sa.Column("tier", sa.Text, nullable=False),
    sa.Column("password_hash", sa.Text),
    sa.Column("disabled_at", _timestamp()),
    sa.Column("failed_attempts", sa.Integer, nullable=False, server_default=sa.text("0")),
    sa.Column("locked_until", _timestamp()),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.CheckConstraint("tier IN ('system_admin', 'admin')", name="tier"),
    # 시스템 관리자는 하나뿐이다.
    sa.Index(
        "uq_operator_accounts_system_admin",
        "tier",
        unique=True,
        postgresql_where=sa.text("tier = 'system_admin'"),
    ),
)

login_sessions = sa.Table(
    "login_sessions",
    metadata,
    _id_column(),
    sa.Column("account_name", sa.Text, sa.ForeignKey("operator_accounts.name"), nullable=False),
    sa.Column("logged_in_at", _timestamp(), nullable=False),
    sa.Column("last_refreshed_at", _timestamp(), nullable=False),
    sa.Column("revoked_at", _timestamp()),
    sa.Index("ix_login_sessions_account_name", "account_name"),
)

refresh_tokens = sa.Table(
    "refresh_tokens",
    metadata,
    sa.Column("token_hash", sa.Text, primary_key=True),
    sa.Column(
        "session_id",
        sa.Uuid,
        sa.ForeignKey("login_sessions.id", ondelete="CASCADE"),
        nullable=False,
    ),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("used_at", _timestamp()),
    sa.Index("ix_refresh_tokens_session_id", "session_id"),
)

password_links = sa.Table(
    "password_links",
    metadata,
    sa.Column("token_hash", sa.Text, primary_key=True),
    sa.Column("account_name", sa.Text, sa.ForeignKey("operator_accounts.name"), nullable=False),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("expires_at", _timestamp(), nullable=False),
    sa.Column("used_at", _timestamp()),
    sa.Column("revoked_at", _timestamp()),
    sa.Index("ix_password_links_account_name", "account_name"),
)

# 한 줄뿐이다(`id`는 언제나 1).
signing_keys = sa.Table(
    "signing_keys",
    metadata,
    sa.Column("id", sa.SmallInteger, primary_key=True, autoincrement=False),
    sa.Column("key", sa.LargeBinary, nullable=False),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.CheckConstraint("id = 1", name="single_row"),
    sa.CheckConstraint("octet_length(key) = 32", name="key_length"),
)

# 계정으로 가는 외래 키가 없다. 계정은 지우지 않고, 없는 이름으로 온 실패와 관리 명령이 한 일은
# 계정 칸이 빈다.
login_events = sa.Table(
    "login_events",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("occurred_at", _timestamp(), nullable=False),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("target_account", sa.Text),
    sa.Column("actor_account", sa.Text),
    sa.Column("remote_address", sa.Text),
    sa.CheckConstraint(
        "kind IN ('login_succeeded', 'login_failed', 'locked', 'unlocked', 'logged_out',"
        " 'refresh_reused', 'account_created', 'account_disabled', 'account_enabled',"
        " 'link_created', 'password_set_by_link', 'password_changed', 'system_admin_set',"
        " 'signing_key_rotated')",
        name="kind",
    ),
)

search_timings = sa.Table(
    "search_timings",
    metadata,
    sa.Column("searched_at", _timestamp(), nullable=False),
    sa.Column("total_ms", sa.Double, nullable=False),
    sa.Column("embedding_ms", sa.Double, nullable=False),
    sa.Column("sql_ms", sa.Double, nullable=False),
    sa.Column("rerank_ms", sa.Double),
    # 마이그레이션 0017. 칸이 생기기 전의 행은 비어 있다.
    sa.Column("qdrant_ms", sa.Double),
    sa.Index("ix_search_timings_searched_at", "searched_at"),
)

# 백업 예약의 표(마이그레이션 0007). 마지막 백업의 결과는 이 표에 두지 않는다. 백업 폴더가 원천이다
# (backup-upgrade 명세 "데이터 모델과 스키마"). 꺼진 예약의 `next_run_at`은 비어 있다.
backup_schedules = sa.Table(
    "backup_schedules",
    metadata,
    _id_column(),
    sa.Column("name", sa.Text, nullable=False, unique=True),
    sa.Column("schedule", sa.Text, nullable=False),
    sa.Column("retention", sa.Integer, nullable=False),
    sa.Column("enabled", sa.Boolean, nullable=False),
    sa.Column("next_run_at", _timestamp()),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("updated_at", _timestamp(), nullable=False),
)


def _parent(name: str, table: str, *, ondelete: str = "CASCADE") -> sa.Column[object]:
    """딸린 행의 부모 칸. 부모를 삭제하면 함께 삭제되고, `SET NULL`이면 그 칸만 빈다."""
    return sa.Column(
        name,
        sa.Uuid,
        sa.ForeignKey(f"{table}.id", ondelete=ondelete),
        nullable=ondelete == "SET NULL",
    )


def _text_list(name: str) -> sa.Column[object]:
    return sa.Column(name, ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'"))


# 여기부터 검색 품질 평가의 표 아홉이다(마이그레이션 0012, eval-screen 명세).
eval_sets = sa.Table(
    "eval_sets",
    metadata,
    _id_column(),
    sa.Column("name", sa.Text, nullable=False, unique=True),
    sa.Column("description", sa.Text, nullable=False, server_default=""),
    # 화면의 "수정한 때". 질의나 기대 근거가 바뀐 때만 바꾼다.
    sa.Column("modified_at", _timestamp(), nullable=False),
    sa.Column("created_at", _timestamp(), nullable=False),
)

eval_queries = sa.Table(
    "eval_queries",
    metadata,
    _id_column(),
    _parent("eval_set_id", "eval_sets"),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("query", sa.Text, nullable=False),
    sa.Column("style", sa.Text, nullable=False),
    sa.Column("style_auto", sa.Boolean, nullable=False),
    _text_list("tags"),
    sa.Column("fingerprint", sa.Text, nullable=False),
    sa.CheckConstraint("style IN ('sentence', 'keyword')", name="style"),
    sa.Index("ix_eval_queries_eval_set_id_position", "eval_set_id", "position"),
)

eval_evidence = sa.Table(
    "eval_evidence",
    metadata,
    _id_column(),
    _parent("query_id", "eval_queries"),
    sa.Column("position", sa.Integer, nullable=False),
    # 문서를 외래 키로 가리키지 않는다. 원천 이름과 키가 같은 문서가 다시 들어오면 그 문서다.
    sa.Column("source_name", sa.Text, nullable=False),
    sa.Column("document_key", sa.Text, nullable=False),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("passage", sa.Text),
    sa.Column("page", sa.Integer),
    # 글귀나 쪽이 문서에 있는지의 지난 확인 결과와 그때 읽은 파싱 결과의 파싱한 때.
    sa.Column("check_found", sa.Boolean),
    sa.Column("checked_parsed_at", _timestamp()),
    sa.CheckConstraint(
        "kind IN ('passage', 'page', 'document') AND (kind = 'passage') = (passage IS NOT NULL)"
        " AND (kind = 'page') = (page IS NOT NULL)",
        name="kind_fields",
    ),
    sa.Index("ix_eval_evidence_query_id_position", "query_id", "position"),
)

eval_schedules = sa.Table(
    "eval_schedules",
    metadata,
    _id_column(),
    _parent("eval_set_id", "eval_sets"),
    _parent("knowledge_base_id", "knowledge_bases"),
    sa.Column("rerank", sa.Boolean, nullable=False),
    sa.Column("judge", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("schedule", sa.Text, nullable=False),
    sa.Column("enabled", sa.Boolean, nullable=False),
    sa.Column("next_run_at", _timestamp()),
    sa.Column("last_enabled_at", _timestamp(), nullable=False),
    # 지표가 기준 실행보다 이만큼 떨어지면 알린다.
    sa.Column("drop_threshold", sa.Numeric(4, 3), nullable=False, server_default="0.02"),
    sa.Column("created_at", _timestamp(), nullable=False),
    sa.Column("updated_at", _timestamp(), nullable=False),
    sa.UniqueConstraint("eval_set_id", "knowledge_base_id"),
    sa.CheckConstraint("drop_threshold > 0 AND drop_threshold <= 1", name="drop_threshold"),
    sa.Index("ix_eval_schedules_knowledge_base_id", "knowledge_base_id"),
)

eval_runs = sa.Table(
    "eval_runs",
    metadata,
    _id_column(),
    _parent("eval_set_id", "eval_sets"),
    _parent("knowledge_base_id", "knowledge_bases"),
    _parent("schedule_id", "eval_schedules", ondelete="SET NULL"),
    sa.Column("status", sa.Text, nullable=False),
    # 그때의 이름과 세트의 상태. 뒤에 고쳐도 이 값이 남는다.
    sa.Column("eval_set_name", sa.Text),
    sa.Column("knowledge_base_name", sa.Text),
    sa.Column("eval_set_modified_at", _timestamp()),
    sa.Column("eval_set_fingerprint", sa.Text),
    sa.Column("rerank", sa.Boolean, nullable=False),
    sa.Column("judge", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("started_by_kind", sa.Text, nullable=False),
    sa.Column("started_by_name", sa.Text, nullable=False),
    sa.Column("cancelled_by_kind", sa.Text),
    sa.Column("cancelled_by_name", sa.Text),
    sa.Column("requested_at", _timestamp(), nullable=False),
    sa.Column("started_at", _timestamp()),
    sa.Column("finished_at", _timestamp()),
    sa.Column("cancelled_at", _timestamp()),
    # 작업자가 돌기 시작할 때의 지식베이스 설정.
    sa.Column("chunking", JSONB),
    sa.Column("embedding_model", sa.Text),
    sa.Column("reranker_enabled", sa.Boolean),
    sa.Column("reranker_model", sa.Text),
    sa.Column("min_score", sa.Float),
    sa.Column("candidates", sa.Integer),
    # 외래 키가 아니다. 색인 버전은 정리되어도 실행에 적힌 값은 남는다.
    sa.Column("index_version_id", sa.Uuid),
    sa.Column("index_version_number", sa.Integer),
    sa.Column("changed_index_version_number", sa.Integer),
    sa.Column("failure_code", sa.Text),
    sa.Column("measured_count", sa.Integer),
    sa.Column("not_started_reason", sa.Text),
    sa.Column("is_baseline", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("baseline_set_at", _timestamp()),
    sa.Column("judge_job_id", sa.Uuid),
    sa.Column("judgment_status", sa.Text, nullable=False, server_default="none"),
    sa.Column("judgment_skip_reason", sa.Text),
    sa.Column("judge_model", sa.Text),
    sa.Column("judge_prompt_version", sa.Integer),
    # 판정이 닫힌 때. `finished_at`은 평가가 끝난 때라 따로 둔다.
    sa.Column("judgment_finished_at", _timestamp()),
    sa.Column("judgment_failure_code", sa.Text),
    sa.Column("judgment_failure_category", sa.Text),
    sa.Column("metrics", JSONB),
    sa.CheckConstraint(
        "status IN ('queued', 'running', 'completed', 'failed', 'cancelled', 'not_started')",
        name="status",
    ),
    sa.CheckConstraint(
        "judgment_status IN ('none', 'queued', 'running', 'completed', 'failed', 'skipped',"
        " 'stopped', 'cancelled')",
        name="judgment_status",
    ),
    sa.CheckConstraint(
        "started_by_kind IN ('account', 'token', 'schedule')", name="started_by_kind"
    ),
    sa.CheckConstraint(
        "cancelled_by_kind IN ('account', 'token', 'schedule')", name="cancelled_by_kind"
    ),
    sa.Index("ix_eval_runs_eval_set_id_knowledge_base_id", "eval_set_id", "knowledge_base_id"),
    sa.Index("ix_eval_runs_knowledge_base_id", "knowledge_base_id"),
    sa.Index("ix_eval_runs_schedule_id", "schedule_id"),
    # 같은 평가 세트와 지식베이스의 기준 실행은 하나다.
    sa.Index(
        "uq_eval_runs_baseline",
        "eval_set_id",
        "knowledge_base_id",
        unique=True,
        postgresql_where=sa.text("is_baseline"),
    ),
)

eval_run_queries = sa.Table(
    "eval_run_queries",
    metadata,
    _id_column(),
    _parent("run_id", "eval_runs"),
    # 시작할 때의 질의 사본. 원래 질의는 값으로만 가리킨다.
    sa.Column("query_id", sa.Uuid, nullable=False),
    sa.Column("position", sa.Integer, nullable=False),
    sa.Column("query", sa.Text, nullable=False),
    sa.Column("style", sa.Text, nullable=False),
    _text_list("tags"),
    sa.Column("evidence", JSONB, nullable=False),
    sa.Column("fingerprint", sa.Text, nullable=False),
    # 아래는 잰 결과라 재기 전에는 비어 있다.
    sa.Column("outcome", sa.Text),
    sa.Column("unevaluable_evidence", JSONB),
    sa.Column("miss_cause", sa.Text),
    sa.Column("stage_scores", JSONB),
    sa.CheckConstraint("style IN ('sentence', 'keyword')", name="style"),
    sa.CheckConstraint(
        "miss_cause IN ('no_matching_chunk', 'not_in_candidates', 'lost_in_fusion',"
        " 'lost_in_rerank')",
        name="miss_cause",
    ),
    sa.Index("ix_eval_run_queries_run_id_position", "run_id", "position"),
)

eval_run_hits = sa.Table(
    "eval_run_hits",
    metadata,
    _id_column(),
    _parent("run_query_id", "eval_run_queries"),
    # 문서는 값으로만 가리킨다. 완전히 삭제한 문서의 글을 비울 때 이 값으로 찾는다.
    sa.Column("document_id", sa.Uuid, nullable=False),
    sa.Column("source_name", sa.Text, nullable=False),
    sa.Column("document_key", sa.Text, nullable=False),
    sa.Column("document_name", sa.Text, nullable=False),
    sa.Column("section_path", ARRAY(sa.Text)),
    sa.Column("content", sa.Text),
    sa.Column("vector_rank", sa.Integer),
    sa.Column("vector_score", sa.Float),
    sa.Column("keyword_rank", sa.Integer),
    sa.Column("keyword_score", sa.Float),
    sa.Column("fused_rank", sa.Integer),
    sa.Column("fused_score", sa.Float),
    sa.Column("rerank_rank", sa.Integer),
    sa.Column("rerank_score", sa.Float),
    sa.Column(
        "matched_evidence", ARRAY(sa.Integer), nullable=False, server_default=sa.text("'{}'")
    ),
    sa.Column("relevant", sa.Boolean),
    sa.Column("evidence_added_at", _timestamp()),
    sa.Column("evidence_added_by_kind", sa.Text),
    sa.Column("evidence_added_by_name", sa.Text),
    # 보내기 전에 본 문서가 지금은 그 지식베이스의 것이 아니라 판정에서 뺀 조각. 판정값이
    # 아직 없는 조각과 가려, 진행의 분모가 뒤의 문서 변경에 흔들리지 않게 한다.
    sa.Column("judgment_excluded", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Index("ix_eval_run_hits_run_query_id", "run_query_id"),
    sa.Index("ix_eval_run_hits_document_id", "document_id"),
)

# 다시 계산하지 않으려고 두는 기록 둘. 글은 없고 해시만 있다.
eval_rerank_scores = sa.Table(
    "eval_rerank_scores",
    metadata,
    _id_column(),
    sa.Column("model", sa.Text, nullable=False),
    sa.Column("query_sha256", sa.Text, nullable=False),
    sa.Column("text_sha256", sa.Text, nullable=False),
    sa.Column("score", sa.Float, nullable=False),
    sa.Column("last_used_at", _timestamp(), nullable=False),
    sa.UniqueConstraint("model", "query_sha256", "text_sha256"),
)

eval_judgments = sa.Table(
    "eval_judgments",
    metadata,
    _id_column(),
    sa.Column("query_sha256", sa.Text, nullable=False),
    sa.Column("text_sha256", sa.Text, nullable=False),
    sa.Column("model", sa.Text, nullable=False),
    sa.Column("prompt_version", sa.Integer, nullable=False),
    sa.Column("relevant", sa.Boolean, nullable=False),
    sa.Column("last_used_at", _timestamp(), nullable=False),
    sa.UniqueConstraint("model", "prompt_version", "query_sha256", "text_sha256"),
)
