"""재색인에서 새 조각을 만들지 못한 문서의 표를 더한다(qdrant-search 티켓 04, 명세 "데이터 모델과
마이그레이션").

색인 버전과 문서가 함께 기본 키이고 둘 다 외래 키다. 가리키는 행이 지워지면 함께 지워진다. 나머지
칸은 그때의 내용 해시와, 임베딩 모델을 바꾼 재색인이라 옛 설정의 조각을 쓰지 못했는지다.

표를 더할 뿐이라 색인 버전의 요소나 조각은 건드리지 않아, 이 버전으로 올린 설치에 재색인이
필요해지지 않는다. 이 버전 전에 끝난 재색인은 목록이 비어 있다. 내릴 때는 표를 지워 목록이 사라진다.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reindex_misses",
        sa.Column("document_id", sa.Uuid, nullable=False),
        sa.Column("index_version_id", sa.Uuid, nullable=False),
        sa.Column("content_hash", sa.Text, nullable=False),
        sa.Column("by_model", sa.Boolean, nullable=False),
        sa.PrimaryKeyConstraint("document_id", "index_version_id"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["index_version_id"], ["index_versions.id"], ondelete="CASCADE"),
    )
    # 세는 일과 버전이 물러날 때 지우는 일이 색인 버전으로 찾는다.
    op.create_index("ix_reindex_misses_index_version_id", "reindex_misses", ["index_version_id"])


def downgrade() -> None:
    op.drop_table("reindex_misses")
