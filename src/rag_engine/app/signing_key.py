"""로그인 증표의 서명 키를 보장하고 바꾸는 유스케이스(admin 명세 "서명 키와 로그인을 끊는
일").

키는 32바이트 난수이고 데이터베이스에 한 줄만 둔다. `migrate`가 스키마를 올린 뒤 기본 레코드를
보장하는 단계에서 키를 넣는다(있으면 그대로 둔다). `rotate-signing-key`는 새 키로 바꾼다. 이미 낸
증표는 도는 서버가 키를 다시 읽은 뒤부터 통하지 않게 되고, 로그인을 끊는 명령이 아니다. 키의 값은
로그에도 출력에도 남기지 않는다(원칙 V).
"""

import secrets
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Final

from rag_engine.domain.errors import ConfigurationError
from rag_engine.domain.operators import LoginEvent, LoginEventKind, SigningKey
from rag_engine.domain.ports import UnitOfWork

SIGNING_KEY_BYTES: Final = 32
SIGNING_KEY_MISSING_MESSAGE: Final = "서명 키가 없다. `rag-engine migrate`를 먼저 돌린다"

# 서버가 도는 동안 키를 다시 읽는 일. 저장된 키를 읽어 돌려주고 없으면 `None`이다. 시험이 읽기를
# 붙잡거나 실패시키는 가짜로 바꿔 끼운다.
type SigningKeyReader = Callable[[], Awaitable[SigningKey | None]]


class SigningKeyMissing(ConfigurationError):
    """저장된 서명 키가 없다. 서버를 띄우는 쪽이 다른 설정 오류와 갈라 알린다."""


def stored_signing_key_reader(unit_of_work: UnitOfWork) -> SigningKeyReader:
    """작업 단위의 읽기 트랜잭션 하나로 저장된 키를 읽는 읽기."""

    async def read() -> SigningKey | None:
        async with unit_of_work.begin() as transaction:
            return await transaction.operators.get_signing_key()

    return read


async def ensure_signing_key(
    unit_of_work: UnitOfWork,
    now: datetime,
    generate: Callable[[int], bytes] = secrets.token_bytes,
) -> None:
    """키가 없으면 새로 넣고 있으면 그대로 둔다. 겹쳐 돌아도 줄은 하나로 모인다."""
    async with unit_of_work.begin() as transaction:
        await transaction.operators.add_signing_key_if_absent(
            SigningKey(key=generate(SIGNING_KEY_BYTES), created_at=now)
        )


async def require_signing_key(unit_of_work: UnitOfWork) -> None:
    """키가 없으면 `SigningKeyMissing`을 올린다. 서버는 키가 없으면 뜨지 않는다."""
    async with unit_of_work.begin() as transaction:
        if await transaction.operators.get_signing_key() is None:
            raise SigningKeyMissing(SIGNING_KEY_MISSING_MESSAGE)


async def rotate_signing_key(
    unit_of_work: UnitOfWork,
    now: datetime,
    generate: Callable[[int], bytes] = secrets.token_bytes,
) -> None:
    """새 키를 저장하고 로그인 기록에 `signing_key_rotated` 한 줄을 남긴다. 관리 명령이 한 일이라
    대상 계정과 한 계정과 접속한 주소는 비운다."""
    async with unit_of_work.begin() as transaction:
        await transaction.operators.replace_signing_key(
            SigningKey(key=generate(SIGNING_KEY_BYTES), created_at=now)
        )
        await transaction.operators.add_login_event(
            LoginEvent(
                occurred_at=now,
                kind=LoginEventKind.SIGNING_KEY_ROTATED,
                target_account=None,
                actor_account=None,
                remote_address=None,
            )
        )
