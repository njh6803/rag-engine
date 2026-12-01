"""관리자 페이지 기능의 스키마(admin 티켓 03, 명세 "데이터 모델과 스키마").

이 판 하나가 이 기능의 스키마를 모두 담는다. 마이그레이션은 저마다 바로 앞의 것을 가리켜 한 줄로
이어지므로 나란히 도는 티켓이 저마다 더하면 서로 부딪친다.
- 로그인 쪽 표 여섯: `operator_accounts`(이름이 기본 키. 시스템 관리자인 줄에만 거는 부분 유일
  색인으로 하나만 있게 한다), `login_sessions`(로그인 한 건), `refresh_tokens`(갱신용 번호의 해시.
  로그인 한 건을 지우면 함께 지워진다), `password_links`, `signing_keys`(한 줄), `login_events`
  (로그인 기록. 계정으로 가는 외래 키가 없다. 계정은 지우지 않고 없는 이름으로 온 실패와 관리
  명령이 한 일은 계정 칸이 비기 때문이다).
- `search_timings`: 검색 한 번의 시각과 걸린 시간 넷(ms). 지식베이스 이름도 질의도 담지 않는다.
- `sync_records`: 취소 표시(`cancel_requested_at`)와 처리한 파일의 수(`processed`)를 더한다. 이
  칸이 생기기 전의 기록은 둘 다 비어 있다.

이 마이그레이션은 줄을 넣거나 바꾸지 않는다. 서명 키는 `migrate`가 스키마를 올린 뒤 기본 레코드를
보장하는 단계에서 넣는다. 어댑터가 적는 시각은 모두 주입한 시계에서 읽으므로 시각 칸에 기본값을
두지 않는다(저장하는 시각은 UTC다. ADR 0015).

`login_sessions.account_name`, `refresh_tokens.session_id`, `password_links.account_name`에 색인을
둔다. 계정마다 로그인을 모두 끊는 갱신과 끝난 로그인을 지우는 질의, 갱신용 번호를 로그인 한 건으로
찾는 질의가 이 칸으로 거른다.

`SCHEMA_VERSION`(색인 형식)은 올리지 않는다. 색인 판의 요소를 고치지 않아 재색인이 필요 없다.

내릴 때는 이 판이 더한 표 일곱을 그 안의 줄과 함께 지우고 동기화 기록의 칸 둘을 지운다. 계정,
로그인, 서명 키, 로그인 기록, 검색에 걸린 시간, 취소 표시는 되돌릴 수 없다.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamp() -> sa.TIMESTAMP:
    return sa.TIMESTAMP(timezone=True)


def _create_operator_accounts() -> None:
    op.create_table(
        "operator_accounts",
        sa.Column("name", sa.Text, primary_key=True),
        sa.Column("tier", sa.Text, nullable=False),
        sa.Column("password_hash", sa.Text),
        sa.Column("disabled_at", _timestamp()),
        sa.Column("failed_attempts", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("locked_until", _timestamp()),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.CheckConstraint("tier IN ('system_admin', 'admin')", name="tier"),
    )
    op.create_index(
        "uq_operator_accounts_system_admin",
        "operator_accounts",
        ["tier"],
        unique=True,
        postgresql_where=sa.text("tier = 'system_admin'"),
    )


def _create_login_tables() -> None:
    op.create_table(
        "login_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("account_name", sa.Text, sa.ForeignKey("operator_accounts.name"), nullable=False),
        sa.Column("logged_in_at", _timestamp(), nullable=False),
        sa.Column("last_refreshed_at", _timestamp(), nullable=False),
        sa.Column("revoked_at", _timestamp()),
    )
    op.create_index("ix_login_sessions_account_name", "login_sessions", ["account_name"])

    op.create_table(
        "refresh_tokens",
        sa.Column("token_hash", sa.Text, primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid,
            sa.ForeignKey("login_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.Column("used_at", _timestamp()),
    )
    op.create_index("ix_refresh_tokens_session_id", "refresh_tokens", ["session_id"])

    op.create_table(
        "password_links",
        sa.Column("token_hash", sa.Text, primary_key=True),
        sa.Column("account_name", sa.Text, sa.ForeignKey("operator_accounts.name"), nullable=False),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.Column("expires_at", _timestamp(), nullable=False),
        sa.Column("used_at", _timestamp()),
        sa.Column("revoked_at", _timestamp()),
    )
    op.create_index("ix_password_links_account_name", "password_links", ["account_name"])


def _create_signing_keys_and_events() -> None:
    op.create_table(
        "signing_keys",
        # 한 줄뿐이라 `id`는 부르는 쪽이 1로 넣는다. 기본 키가 시퀀스(SMALLSERIAL)가 되지 않게 한다.
        sa.Column("id", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column("key", sa.LargeBinary, nullable=False),
        sa.Column("created_at", _timestamp(), nullable=False),
        sa.CheckConstraint("id = 1", name="single_row"),
        sa.CheckConstraint("octet_length(key) = 32", name="key_length"),
    )

    op.create_table(
        "login_events",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("occurred_at", _timestamp(), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("target_account", sa.Text),
        sa.Column("actor_account", sa.Text),
        sa.Column("remote_address", sa.Text),
        sa.CheckConstraint(
            "kind IN ('login_succeeded', 'login_failed', 'locked', 'unlocked', 'logged_out',"
            " 'refresh_reused', 'account_created', 'account_disabled', 'account_enabled',"
            " 'link_created', 'password_set_by_link', 'password_changed', 'system_admin_set',"
            " 'signing_key_rotated')",
            name="kind",
        ),
    )


def _create_search_timings() -> None:
    op.create_table(
        "search_timings",
        sa.Column("searched_at", _timestamp(), nullable=False),
        sa.Column("total_ms", sa.Double, nullable=False),
        sa.Column("embedding_ms", sa.Double, nullable=False),
        sa.Column("sql_ms", sa.Double, nullable=False),
        sa.Column("rerank_ms", sa.Double),
    )
    # 최근 24시간 범위만 읽는 집계와 보관 기간이 지난 줄을 지우는 질의를 받는다.
    op.create_index("ix_search_timings_searched_at", "search_timings", ["searched_at"])


def upgrade() -> None:
    _create_operator_accounts()
    _create_login_tables()
    _create_signing_keys_and_events()
    _create_search_timings()
    op.add_column("sync_records", sa.Column("cancel_requested_at", _timestamp()))
    op.add_column("sync_records", sa.Column("processed", sa.Integer))


def downgrade() -> None:
    op.drop_column("sync_records", "processed")
    op.drop_column("sync_records", "cancel_requested_at")
    op.drop_table("search_timings")
    op.drop_table("login_events")
    op.drop_table("signing_keys")
    op.drop_table("password_links")
    op.drop_table("refresh_tokens")
    op.drop_table("login_sessions")
    op.drop_table("operator_accounts")
