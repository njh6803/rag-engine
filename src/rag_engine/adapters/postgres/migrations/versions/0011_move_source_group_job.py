"""작업 종류 `move_source_group`(그룹 옮기기)를 더한다(group-kb 티켓 11, 명세 "가져오는 원천의 그룹
바꾸기").

가져오는 원천의 그룹을 바꾸면 그 원천의 문서를 새 그룹으로 옮기는 원천 단위 작업이다. 원천과 작업
종류마다 대기·실행 중인 것이 하나라는 부분 유일 색인(`uq_jobs_source_id_kind_active`)은 원천을
가리키는 작업에 이미 걸려 있어 바꾸지 않는다. 작업 표의 제약 둘만 새 종류를 받게 한다. 문서, 조각,
색인은 건드리지 않아 이 버전으로 올린 설치에 재색인이 필요해지지 않는다.

내릴 때는 제약을 옛 모양으로 되돌린다. 이 종류의 작업 행이 남아 있으면 제약에 걸려 내리기가
멈춘다.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_BEFORE = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup', 'reconcile_knowledge_base')"
)
_KINDS_AFTER = (
    "kind IN ('index_document', 'sync_source', 'delete_source', 'restore_source', 'cleanup',"
    " 'backup', 'reconcile_knowledge_base', 'move_source_group')"
)
_REFERENCES_BEFORE = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup', 'reconcile_knowledge_base')"
    " AND source_id IS NULL AND document_id IS NULL)"
)
_REFERENCES_AFTER = (
    "(kind = 'index_document' AND document_id IS NOT NULL AND source_id IS NULL)"
    " OR (kind IN ('sync_source', 'delete_source', 'restore_source', 'move_source_group')"
    " AND source_id IS NOT NULL AND document_id IS NULL)"
    " OR (kind IN ('cleanup', 'backup', 'reconcile_knowledge_base')"
    " AND source_id IS NULL AND document_id IS NULL)"
)


def _replace_job_constraints(kinds: str, references: str) -> None:
    op.drop_constraint("ck_jobs_references_match_kind", "jobs")
    op.drop_constraint("ck_jobs_kind", "jobs")
    op.create_check_constraint("kind", "jobs", kinds)
    op.create_check_constraint("references_match_kind", "jobs", references)


def upgrade() -> None:
    _replace_job_constraints(_KINDS_AFTER, _REFERENCES_AFTER)


def downgrade() -> None:
    _replace_job_constraints(_KINDS_BEFORE, _REFERENCES_BEFORE)
