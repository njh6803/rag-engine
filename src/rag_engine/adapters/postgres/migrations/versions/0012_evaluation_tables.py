"""검색 품질 평가의 표 아홉과 작업 종류 둘, 지식베이스의 "LLM으로 내보내기 허용" 칸을 더한다
(eval-screen 티켓 03, 명세 "데이터 모델과 마이그레이션"). eval-screen의 뒤 티켓은 마이그레이션을
더하지 않는 것이 전제라, 아직 쓰는 곳이 없는 칸도 여기서 만든다.

평가 작업(`run_evaluation`)과 판정 작업(`judge_evaluation`)은 문서도 원천도 가리키지 않고 평가
실행의 UUID를 `options`의 `run_id`에 든다. 원천 단위 작업의 부분 유일 색인에서 두 종류를 빼고, 같은
실행의 같은 종류가 **대기 중**에 하나만 있게 하는 색인을 따로 둔다. 취소한 판정의 작업이 아직 멈추는
중일 때 다시 건 판정의 작업이 그 옆에 설 수 있어야 해서 실행 중은 묶지 않는다.

문서, 조각, 색인은 건드리지 않아 이 버전으로 올린 설치에 재색인이 필요해지지 않는다. 내릴 때는
평가의 작업 행이 남아 있으면 옛 종류 제약에 걸려 멈추고, 그렇지 않으면 평가의 표를 내용과 함께
지운다.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_BEFORE = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup', 'reconcile_knowledge_base', 'move_source_group')"
)
_KINDS_AFTER = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup', 'reconcile_knowledge_base', 'move_source_group', 'run_evaluation',"
    " 'judge_evaluation')"
)
_REFERENCES_BEFORE = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source', 'move_source_group')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup', 'reconcile_knowledge_base')"
    " AND source_id IS NULL AND document_id IS NULL)"
)
_REFERENCES_AFTER = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source', 'move_source_group')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup', 'reconcile_knowledge_base', 'run_evaluation',"
    " 'judge_evaluation') AND source_id IS NULL AND document_id IS NULL)"
)
_SOURCE_JOB_ACTIVE_BEFORE = (
    "document_id IS NULL AND status IN ('queued', 'running') AND kind <> 'reconcile_knowledge_base'"
)
_SOURCE_JOB_ACTIVE_AFTER = (
    "document_id IS NULL AND status IN ('queued', 'running')"
    " AND kind NOT IN ('reconcile_knowledge_base', 'run_evaluation', 'judge_evaluation')"
)
_EVALUATION_QUEUED = "kind IN ('run_evaluation', 'judge_evaluation') AND status = 'queued'"


def _timestamp() -> sa.TIMESTAMP:
    return sa.TIMESTAMP(timezone=True)


def _id_column() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True)


def _parent(name: str, table: str, *, ondelete: str = "CASCADE") -> sa.Column[object]:
    return sa.Column(
        name,
        sa.Uuid,
        sa.ForeignKey(f"{table}.id", ondelete=ondelete),
        nullable=ondelete == "SET NULL",
    )


def _text_list(name: str) -> sa.Column[object]:
    return sa.Column(name, ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'"))


def _replace_job_constraints(kinds: str, references: str) -> None:
    op.drop_constraint("ck_jobs_references_match_kind", "jobs")
    op.drop_constraint("ck_jobs_kind", "jobs")
    op.create_check_constraint("kind", "jobs", kinds)
    op.create_check_constraint("references_match_kind", "jobs", references)


def _replace_source_job_index(predicate: str) -> None:
    op.drop_index("uq_jobs_source_id_kind_active", "jobs")
    op.create_index(
        "uq_jobs_source_id_kind_active",
        "jobs",
        ["source_id", "kind"],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text(predicate),
    )


def _create_sets_and_queries() -> None:
    op.create_table(
        "eval_sets",
        _id_column(),
        sa.Column("name", sa.Text, nullable=False, unique=True),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("modified_at", _timestamp(), nullable=False),
        sa.Column("created_at", _timestamp(), nullable=False),
    )
    op.create_table(
        "eval_queries",
        _id_column(),
        _parent("eval_set_id", "eval_sets"),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("query", sa.Text, nullable=False),
        sa.Column("style", sa.Text, nullable=False),
        sa.Column("style_auto", sa.Boolean, nullable=False),
        _text_list("tags"),
        sa.Column("fingerprint", sa.Text, nullable=False),
        sa.CheckConstraint("style IN ('sentence', 'keyword')", name="style"),
    )
    op.create_index(
        "ix_eval_queries_eval_set_id_position", "eval_queries", ["eval_set_id", "position"]
    )
    op.create_table(
        "eval_evidence",
        _id_column(),
        _parent("query_id", "eval_queries"),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("source_name", sa.Text, nullable=False),
        sa.Column("document_key", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("passage", sa.Text),
        sa.Column("page", sa.Integer),
        sa.Column("check_found", sa.Boolean),
        sa.Column("checked_parsed_at", _timestamp()),
        sa.CheckConstraint(
            "kind IN ('passage', 'page', 'document') AND (kind = 'passage') = (passage IS NOT NULL)"
            " AND (kind = 'page') = (page IS NOT NULL)",
            name="kind_fields",
        ),
    )
    op.create_index("ix_eval_evidence_query_id_position", "eval_evidence", ["query_id", "position"])


def _create_schedules() -> None:
    op.create_table(
        "eval_schedules",
        _id_column(),
        _parent("eval_set_id", "eval_sets"),
        _parent("knowledge_base_id", "knowledge_bases"),
        sa.Column("rerank", sa.Boolean, nullable=False),
        sa.Column("judge", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("schedule", sa.Text, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("next_run_at", _timestamp()),
        sa.Column("last_enabled_at", _timestamp(), nullable=False),
        sa.Column("drop_threshold", sa.Numeric(4, 3), nullable=False, server_default="0.02"),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.Column("updated_at", _timestamp(), nullable=False),
        sa.UniqueConstraint("eval_set_id", "knowledge_base_id"),
        sa.CheckConstraint("drop_threshold > 0 AND drop_threshold <= 1", name="drop_threshold"),
    )
    op.create_index("ix_eval_schedules_knowledge_base_id", "eval_schedules", ["knowledge_base_id"])


def _create_runs() -> None:
    op.create_table(
        "eval_runs",
        _id_column(),
        _parent("eval_set_id", "eval_sets"),
        _parent("knowledge_base_id", "knowledge_bases"),
        _parent("schedule_id", "eval_schedules", ondelete="SET NULL"),
        sa.Column("status", sa.Text, nullable=False),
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
        sa.Column("chunking", JSONB),
        sa.Column("embedding_model", sa.Text),
        sa.Column("reranker_enabled", sa.Boolean),
        sa.Column("reranker_model", sa.Text),
        sa.Column("min_score", sa.Float),
        sa.Column("candidates", sa.Integer),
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
    )
    op.create_index(
        "ix_eval_runs_eval_set_id_knowledge_base_id",
        "eval_runs",
        ["eval_set_id", "knowledge_base_id"],
    )
    op.create_index("ix_eval_runs_knowledge_base_id", "eval_runs", ["knowledge_base_id"])
    op.create_index("ix_eval_runs_schedule_id", "eval_runs", ["schedule_id"])
    op.create_index(
        "uq_eval_runs_baseline",
        "eval_runs",
        ["eval_set_id", "knowledge_base_id"],
        unique=True,
        postgresql_where=sa.text("is_baseline"),
    )


def _create_run_results() -> None:
    op.create_table(
        "eval_run_queries",
        _id_column(),
        _parent("run_id", "eval_runs"),
        sa.Column("query_id", sa.Uuid, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("query", sa.Text, nullable=False),
        sa.Column("style", sa.Text, nullable=False),
        _text_list("tags"),
        sa.Column("evidence", JSONB, nullable=False),
        sa.Column("fingerprint", sa.Text, nullable=False),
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
    )
    op.create_index(
        "ix_eval_run_queries_run_id_position", "eval_run_queries", ["run_id", "position"]
    )
    op.create_table(
        "eval_run_hits",
        _id_column(),
        _parent("run_query_id", "eval_run_queries"),
        sa.Column("document_id", sa.Uuid, nullable=False),
        sa.Column("source_name", sa.Text, nullable=False),
        sa.Column("document_key", sa.Text, nullable=False),
        sa.Column("document_name", sa.Text, nullable=False),
        # 문서가 완전히 삭제되면 절 경로와 글만 비운다.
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
        sa.Column("judgment_excluded", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_eval_run_hits_run_query_id", "eval_run_hits", ["run_query_id"])
    op.create_index("ix_eval_run_hits_document_id", "eval_run_hits", ["document_id"])


def _create_records() -> None:
    # 다시 계산하지 않으려고 두는 기록 둘이다. 글은 없고 해시만 있다.
    op.create_table(
        "eval_rerank_scores",
        _id_column(),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("query_sha256", sa.Text, nullable=False),
        sa.Column("text_sha256", sa.Text, nullable=False),
        sa.Column("score", sa.Float, nullable=False),
        sa.Column("last_used_at", _timestamp(), nullable=False),
        sa.UniqueConstraint("model", "query_sha256", "text_sha256"),
    )
    op.create_table(
        "eval_judgments",
        _id_column(),
        sa.Column("query_sha256", sa.Text, nullable=False),
        sa.Column("text_sha256", sa.Text, nullable=False),
        sa.Column("model", sa.Text, nullable=False),
        sa.Column("prompt_version", sa.Integer, nullable=False),
        sa.Column("relevant", sa.Boolean, nullable=False),
        sa.Column("last_used_at", _timestamp(), nullable=False),
        sa.UniqueConstraint("model", "prompt_version", "query_sha256", "text_sha256"),
    )


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column("llm_export_allowed", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    _create_sets_and_queries()
    _create_schedules()
    _create_runs()
    _create_run_results()
    _create_records()
    _replace_job_constraints(_KINDS_AFTER, _REFERENCES_AFTER)
    _replace_source_job_index(_SOURCE_JOB_ACTIVE_AFTER)
    op.create_index(
        "uq_jobs_evaluation_run_queued",
        "jobs",
        ["kind", sa.text("(options ->> 'run_id')")],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text(_EVALUATION_QUEUED),
    )


def downgrade() -> None:
    # 종류 제약을 먼저 되돌려, 평가의 작업이 남아 있으면 이 자리에서 멈추게 한다.
    _replace_job_constraints(_KINDS_BEFORE, _REFERENCES_BEFORE)
    op.drop_index("uq_jobs_evaluation_run_queued", "jobs")
    _replace_source_job_index(_SOURCE_JOB_ACTIVE_BEFORE)
    for table in (
        "eval_judgments",
        "eval_rerank_scores",
        "eval_run_hits",
        "eval_run_queries",
        "eval_runs",
        "eval_schedules",
        "eval_evidence",
        "eval_queries",
        "eval_sets",
    ):
        op.drop_table(table)
    op.drop_column("knowledge_bases", "llm_export_allowed")
