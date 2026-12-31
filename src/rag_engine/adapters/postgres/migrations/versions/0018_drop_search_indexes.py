"""PostgreSQL에서 검색에 쓰던 색인을 지운다(qdrant-search 티켓 19, 명세 "데이터 모델과
마이그레이션").

검색의 후보는 Qdrant에서 찾으므로 조각 표의 키워드 GIN 색인과 HNSW 색인은 읽는 곳이 없다. HNSW
색인은 색인 버전마다 이름이 달라, 조각 표에 걸린 것을 데이터베이스의 목록에서 모두 찾아 지운다. 조각
표의 벡터 칸과 키워드 칸은 그대로 둔다. 색인 버전의 요소나 조각의 내용은 달라지지 않아, 이 버전으로
올린 설치에 재색인이 필요해지지 않는다.

내릴 때는 GIN 색인만 다시 만든다. HNSW 색인은 앞 버전의 서버가 맞추기 작업에서 색인이 없는 살아 있는
버전에 다시 만든다.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_HNSW_INDEXES = sa.text(
    "SELECT class.relname FROM pg_index AS entry"
    " JOIN pg_class AS class ON class.oid = entry.indexrelid"
    " JOIN pg_am AS method ON method.oid = class.relam"
    " WHERE entry.indrelid = 'chunks'::regclass AND method.amname = 'hnsw'"
)


def upgrade() -> None:
    op.drop_index("ix_chunks_keywords", table_name="chunks")
    for name in op.get_bind().execute(_HNSW_INDEXES).scalars().all():
        op.drop_index(name, table_name="chunks")


def downgrade() -> None:
    op.create_index("ix_chunks_keywords", "chunks", ["keywords"], postgresql_using="gin")
