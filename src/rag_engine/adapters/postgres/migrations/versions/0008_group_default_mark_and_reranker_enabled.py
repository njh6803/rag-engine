"""그룹의 "기본" 표시와 지식베이스의 "리랭커 사용" 칸(group-kb 티켓 03, 명세 "데이터 모델과
마이그레이션").

- `groups.is_default`: 기본 그룹의 표시. 지금 이름이 `default`인 그룹에 표시를 세운다. 표시가 선
  그룹은 하나뿐이게 부분 유일 색인(`uq_groups_is_default`)을 둔다. 지식베이스의
  `uq_knowledge_bases_is_default`와 같은 꼴이다. 이 판부터 기본 그룹은 이름이 아니라 표시로
  찾으므로, 뒤에 그룹의 이름을 고쳐도 준비 명령이 `default` 그룹을 하나 더 만들지 않는다.
- `knowledge_bases.reranker_enabled`: 지식베이스마다 리랭커를 쓰기로 했는지. 지금까지는 리랭커
  주소가 적혀 있는지가 곧 쓰는지였다. 준비 명령이 주소를 설치의 값으로 맞추게 되면 주소 칸만으로는
  쓰기로 한 선택을 기억할 수 없다. 지금 행에서 리랭커 주소가 있거나 최소 점수 기본값이 있으면 참으로
  둔다. 최소 점수 기본값만 남은 행을 참으로 두는 까닭은 저장된 두 값이 서로 맞는 상태로 시작하게
  하려는 것이다.

표의 모양과 지금 행의 값만 고친다. 조각과 색인 판은 건드리지 않아 이 판으로 올린 설치에 재색인이
필요해지지 않는다.

내릴 때는 두 칸과 색인을 지운다. 지식베이스에 남은 "리랭커 사용"의 값은 사라지고, 리랭커 주소가
있는 행만 옛 규칙대로 리랭커를 쓴다.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("is_default", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE groups SET is_default = true WHERE name = 'default'")
    op.create_index(
        "uq_groups_is_default",
        "groups",
        ["is_default"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )
    op.add_column(
        "knowledge_bases",
        sa.Column("reranker_enabled", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.execute(
        "UPDATE knowledge_bases SET reranker_enabled = true"
        " WHERE reranker_endpoint IS NOT NULL OR min_score IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("knowledge_bases", "reranker_enabled")
    op.drop_index("uq_groups_is_default", table_name="groups")
    op.drop_column("groups", "is_default")
