"""조각 표와 삭제 보관함에 "옛 설정의 조각" 칸을 더한다(qdrant-search 티켓 01, 명세 "데이터 모델과
마이그레이션").

- `chunks.old_settings`, `archived_chunks.old_settings`: 재색인에서 새 조각을 만들지 못한 문서가
  검색에서 빠지지 않게 현재 색인 버전에서 그대로 옮겨 담은 조각이면 참이다. 문서나 색인 상태가
  아니라 조각에 적는 것은 문서를 지웠다가 복구하거나 그룹을 옮겨도 값이 조각을 따라가야 해서다.

지금 있는 조각은 모두 거짓이다. 조각의 글, 벡터, 키워드와 색인 버전은 건드리지 않아 이 버전으로
올린 설치에 재색인이 필요해지지 않는다. 내릴 때는 두 칸을 지운다. 옮겨 담은 조각은 남고, 옛 설정의
조각이라는 표시만 사라진다.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("chunks", "archived_chunks")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column("old_settings", sa.Boolean, nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    for table in _TABLES:
        op.drop_column(table, "old_settings")
