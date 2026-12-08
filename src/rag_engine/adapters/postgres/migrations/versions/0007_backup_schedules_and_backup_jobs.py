"""백업 예약의 표와 작업의 새 종류 `backup`(backup-upgrade 티켓 01, 명세 "데이터 모델과 스키마").

- `backup_schedules`: 백업 예약. 칸은 `id`, `name`(유일), `schedule`, `retention`, `enabled`,
  `next_run_at`(꺼져 있으면 빈 값), `created_at`, `updated_at`이다. 마지막 백업의 결과는 이 표에
  두지 않는다. 백업 폴더가 원천이다.
- `jobs`: 종류의 제약에 `backup`을 더하고, 종류와 가리키는 것의 짝을 정한 제약에 "`backup`은 원천도
  문서도 가리키지 않는다"를 더한다. 정리 작업(`cleanup`)과 같은 모양이다. 같은 종류의 대기·실행 중인
  작업이 하나뿐이게 하는 부분 유일 색인(`uq_jobs_source_id_kind_active`)은 그대로 쓴다.

색인 판의 표, 지식베이스의 표, 색인의 형식(`SCHEMA_VERSION`)은 바꾸지 않는다. 그래서 이 판으로 올린
설치에 이 기능 때문에 재색인이 필요해지지 않는다.

내릴 때는 `backup_schedules`를 줄과 함께 지우고 제약을 옛것으로 되돌린다. `backup` 작업이 남아
있으면 옛 제약이 그 줄을 거부해 내리기가 멈추고 판은 그대로다(앞의 판들이 색인 아닌 작업이 남았을 때
멈추는 것과 같다).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_BEFORE = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup')"
)
_KINDS_AFTER = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup')"
)
_REFERENCES_BEFORE = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind = 'cleanup' AND source_id IS NULL AND document_id IS NULL)"
)
_REFERENCES_AFTER = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup') AND source_id IS NULL AND document_id IS NULL)"
)


def _timestamp() -> sa.TIMESTAMP:
    return sa.TIMESTAMP(timezone=True)


def _replace_job_constraints(kinds: str, references: str) -> None:
    op.drop_constraint("ck_jobs_references_match_kind", "jobs")
    op.drop_constraint("ck_jobs_kind", "jobs")
    op.create_check_constraint("kind", "jobs", kinds)
    op.create_check_constraint("references_match_kind", "jobs", references)


def upgrade() -> None:
    op.create_table(
        "backup_schedules",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text, nullable=False, unique=True),
        sa.Column("schedule", sa.Text, nullable=False),
        sa.Column("retention", sa.Integer, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("next_run_at", _timestamp()),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.Column("updated_at", _timestamp(), nullable=False),
    )
    _replace_job_constraints(_KINDS_AFTER, _REFERENCES_AFTER)


def downgrade() -> None:
    _replace_job_constraints(_KINDS_BEFORE, _REFERENCES_BEFORE)
    op.drop_table("backup_schedules")
