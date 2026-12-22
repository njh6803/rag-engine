"""색인 버전이 지식베이스를 가리키는 칸(`index_versions.knowledge_base_id`)을 비울 수 있게 한다
(group-kb 티켓 10, 명세 "데이터 모델과 마이그레이션"과 "지식베이스 삭제").

지식베이스를 삭제하는 요청은 그 지식베이스의 색인 버전을 지우지 않고 이 칸을 비워 주인 없는 버전으로
남긴다. 조각과 벡터 색인은 작업자의 맞추기 작업이 나중에 치우고, 버전 행도 그때 지운다. 칸을 비우지
못하면 지식베이스 행을 지우는 요청이 외래 키에 걸린다.

칸의 `NOT NULL` 제약만 푼다. 조각과 벡터 색인은 건드리지 않아 이 버전으로 올린 설치에 재색인이
필요해지지 않는다.

내릴 때는 제약을 다시 건다. 주인 없는 버전이 남아 있으면 `ALTER`가 빈 값에 걸려 내리기가 멈추고
버전은 그대로다. 작업자의 맞추기 작업이 그 버전을 비우고 나면 내릴 수 있다.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("index_versions", "knowledge_base_id", nullable=True)


def downgrade() -> None:
    op.alter_column("index_versions", "knowledge_base_id", nullable=False)
