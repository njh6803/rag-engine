"""검색 사본의 상태와 반영 대기 표시의 표를 더한다(qdrant-search 티켓 10, 명세 "데이터 모델과
마이그레이션").

`search_copies`는 색인 버전마다 한 줄이고, `search_copy_marks`는 문서와 색인 버전마다 하나다. 둘 다
색인 버전을 외래 키로 가리켜 버전 행이 지워지면 함께 지워진다. 표시는 문서를 외래 키로 가리키지
않는다. 정리 작업이 조각과 문서 행을 한 작업 단위에서 지울 때에도 표시가 남아야 사본의 조각을
지운다.

빈 표만 만들고 줄은 넣지 않는다. 줄이 없으면 사본이 없는 것으로 읽는다. 색인 버전의 요소나 조각은
건드리지 않아, 이 버전으로 올린 설치에 재색인이 필요해지지 않는다. 내릴 때는 두 표를 지운다. 사본은
조각 표로 다시 채울 수 있다.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "search_copies",
        sa.Column("index_version_id", sa.Uuid, nullable=False),
        sa.Column("copy_id", sa.Uuid, nullable=False),
        sa.Column("format_version", sa.Integer, nullable=False),
        sa.Column("fill_started_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("collection_created_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("filled_at", sa.TIMESTAMP(timezone=True)),
        sa.Column("rejection_code", sa.Text),
        sa.Column("rejected_at", sa.TIMESTAMP(timezone=True)),
        sa.PrimaryKeyConstraint("index_version_id"),
        sa.ForeignKeyConstraint(["index_version_id"], ["index_versions.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "search_copy_marks",
        sa.Column("document_id", sa.Uuid, nullable=False),
        sa.Column("index_version_id", sa.Uuid, nullable=False),
        sa.Column("number", sa.BigInteger, sa.Identity(), nullable=False),
        sa.Column("left_by_filling", sa.Boolean, nullable=False),
        sa.Column("left_by_chunk_change", sa.Boolean, nullable=False),
        sa.Column("first_marked_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("failure_code", sa.Text),
        sa.Column("failed_at", sa.TIMESTAMP(timezone=True)),
        sa.PrimaryKeyConstraint("document_id", "index_version_id"),
        sa.ForeignKeyConstraint(["index_version_id"], ["index_versions.id"], ondelete="CASCADE"),
    )
    # 버전이 물러날 때 그 버전의 표시를 지우는 일과 버전 행의 외래 키 검사가 색인 버전으로 찾는다.
    op.create_index(
        "ix_search_copy_marks_index_version_id", "search_copy_marks", ["index_version_id"]
    )


def downgrade() -> None:
    op.drop_table("search_copy_marks")
    op.drop_table("search_copies")
