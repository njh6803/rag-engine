"""검색에 걸린 시간의 표에 Qdrant에 후보를 물은 시간의 칸을 더한다(qdrant-search 티켓 18, 명세
"데이터 모델과 마이그레이션").

`qdrant_ms`는 되풀이까지 더한 시간이다. 이미 적힌 행은 빈 채로 두고, 묻지 않은 검색도 비운다. 빈
칸을 받는 칸을 더하기만 해서 표를 다시 쓰지 않는다. 색인 버전의 요소나 조각은 건드리지 않아, 이
버전으로 올린 설치에 재색인이 필요해지지 않는다. 내릴 때는 칸을 지운다.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("search_timings", sa.Column("qdrant_ms", sa.Double))


def downgrade() -> None:
    op.drop_column("search_timings", "qdrant_ms")
