"""작업의 새 종류 `reconcile_knowledge_base`(맞추기 작업. group-kb 티켓 04, 명세 "데이터 모델과
마이그레이션"과 "맞추기 작업").

맞추기 작업은 지식베이스 하나의 색인을 그 지식베이스에 지금 든 그룹(소속)에 맞춘다. 문서도 원천도
가리키지 않고, 지식베이스의 UUID를 옵션의 `knowledge_base_id`에 담는다. 이 칸이 비면(키가 없다) 주인
없는 판만 비우는 작업이다(그 작업을 넣는 곳은 뒤 티켓이다).

- `jobs`의 종류 제약과 "종류가 가리키는 것" 제약에 새 종류를 더한다. 정리 작업(`cleanup`)과 백업
  작업(`backup`)처럼 원천도 문서도 가리키지 않는다.
- 원천 단위 작업의 "대기·실행 중인 것 하나" 부분 유일 색인(`uq_jobs_source_id_kind_active`)에서
  새 종류를 뺀다. 그 색인은 원천이 빈 값끼리도 같은 값으로 보므로, 빼지 않으면 지식베이스가 달라도
  실행 중인 맞추기 작업의 둘째가 막힌다.
- 맞추기 작업의 부분 유일 색인(`uq_jobs_reconcile_knowledge_base_queued`)을 새로 둔다. 옵션에 담은
  지식베이스 UUID마다 대기 중인 것 하나이고, UUID가 빈 작업끼리도 같은 것으로 센다
  (`NULLS NOT DISTINCT`. PostgreSQL 15 이상). 실행 중인 작업은 세지 않아 실행 중인 작업 옆에 대기
  작업 하나가 들어간다.

표의 모양만 고친다. 조각과 색인 판은 건드리지 않아 이 판으로 올린 설치에 재색인이 필요해지지 않는다.

내릴 때는 새 색인을 지우고 옛 제약과 옛 색인으로 되돌린다. 맞추기 작업이 남아 있으면 옛 종류 제약이
그 줄을 거부해 내리기가 멈추고 판은 그대로다(앞의 판들이 새 종류의 작업이 남았을 때 멈추는 것과
같다).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_BEFORE = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup')"
)
_KINDS_AFTER = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup', 'reconcile_knowledge_base')"
)
_REFERENCES_BEFORE = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup') AND source_id IS NULL AND document_id IS NULL)"
)
_REFERENCES_AFTER = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup', 'reconcile_knowledge_base')"
    " AND source_id IS NULL AND document_id IS NULL)"
)
_SOURCE_JOB_ACTIVE_BEFORE = "document_id IS NULL AND status IN ('queued', 'running')"
_SOURCE_JOB_ACTIVE_AFTER = (
    "document_id IS NULL AND status IN ('queued', 'running') AND kind <> 'reconcile_knowledge_base'"
)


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


def upgrade() -> None:
    _replace_job_constraints(_KINDS_AFTER, _REFERENCES_AFTER)
    _replace_source_job_index(_SOURCE_JOB_ACTIVE_AFTER)
    op.create_index(
        "uq_jobs_reconcile_knowledge_base_queued",
        "jobs",
        [sa.text("(options ->> 'knowledge_base_id')")],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("kind = 'reconcile_knowledge_base' AND status = 'queued'"),
    )


def downgrade() -> None:
    # 종류 제약을 먼저 되돌려, 맞추기 작업이 남아 있으면 이 자리에서 멈추게 한다.
    _replace_job_constraints(_KINDS_BEFORE, _REFERENCES_BEFORE)
    op.drop_index("uq_jobs_reconcile_knowledge_base_queued", "jobs")
    _replace_source_job_index(_SOURCE_JOB_ACTIVE_BEFORE)
