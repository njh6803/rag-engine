"""색인 버전에 재색인 기록의 칸을 더한다(qdrant-search 티켓 03, 명세 "데이터 모델과 마이그레이션").

재색인을 시작할 때 `reindex_reasons`(까닭)와 `changed_chunking`(바뀐 청킹 설정의 칸 이름)을, 새
버전으로 바꾸거나 물릴 때 `finished_at`, `outcome`, 실패의 두 수, 가장 많은 오류 코드를 적는다.

모두 비어 있을 수 있고 이미 있는 버전의 행은 빈 채로 둔다. 색인 버전의 요소나 조각은 건드리지
않아 이 버전으로 올린 설치에 재색인이 필요해지지 않는다. 내릴 때는 칸을 지워 기록이 사라진다.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = (
    "reindex_reasons",
    "changed_chunking",
    "finished_at",
    "outcome",
    "failed_searchable",
    "failed_missing",
    "top_failure_code",
)


def upgrade() -> None:
    op.add_column("index_versions", sa.Column("reindex_reasons", ARRAY(sa.Text)))
    op.add_column("index_versions", sa.Column("changed_chunking", ARRAY(sa.Text)))
    op.add_column("index_versions", sa.Column("finished_at", sa.TIMESTAMP(timezone=True)))
    op.add_column("index_versions", sa.Column("outcome", sa.Text))
    op.add_column("index_versions", sa.Column("failed_searchable", sa.Integer))
    op.add_column("index_versions", sa.Column("failed_missing", sa.Integer))
    op.add_column("index_versions", sa.Column("top_failure_code", sa.Text))
    op.create_check_constraint("outcome", "index_versions", "outcome IN ('switched', 'kept')")


def downgrade() -> None:
    # 칸을 지우면 그 칸에 건 제약도 함께 사라진다.
    for column in _COLUMNS:
        op.drop_column("index_versions", column)
