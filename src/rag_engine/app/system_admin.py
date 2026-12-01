"""시스템 관리자 계정을 만들거나 비밀번호를 다시 정하는 유스케이스(admin 명세 "관리 명령",
`create-system-admin`).

시스템 관리자가 없으면 그 이름으로 만든다. 그 이름의 시스템 관리자가 이미 있으면 비밀번호를 다시
정하고, 잠금과 틀린 횟수를 지우고, 그 계정의 로그인을 모두 끊는다. 그 이름의 관리자가 있거나 다른
이름의 시스템 관리자가 있으면 아무것도 바꾸지 않는다. 어느 쪽이든 로그인 기록에 `system_admin_set`
한 줄을 남기고, 관리 명령이 한 일이라 한 계정과 접속한 주소는 비운다.

비밀번호의 해시는 CPU를 오래 쓰므로 트랜잭션 밖에서 짓는다. 비밀번호는 정규화하고 규칙에 댄 뒤에만
해시하고, 어떤 오류 메시지에도 싣지 않는다(원칙 V).
"""

import asyncio
from datetime import datetime
from enum import StrEnum

from rag_engine.domain.operators import (
    LoginEvent,
    LoginEventKind,
    OperatorAccount,
    OperatorTier,
    validate_account_name,
    validate_password,
)
from rag_engine.domain.ports import PasswordHasher, UnitOfWork


class SystemAdminOutcome(StrEnum):
    CREATED = "created"
    PASSWORD_RESET = "password_reset"


class SystemAdminConflictReason(StrEnum):
    # 같은 이름의 (시스템 관리자가 아닌) 관리자 계정이 이미 있다.
    NAME_TAKEN_BY_ADMIN = "name_taken_by_admin"
    # 다른 이름의 시스템 관리자가 이미 있다.
    OTHER_SYSTEM_ADMIN_EXISTS = "other_system_admin_exists"


class SystemAdminConflict(Exception):
    """계정을 바꾸지 않고 멈춘 까닭. `existing_name`은 그 자리를 차지한 계정의 이름이다."""

    def __init__(self, reason: SystemAdminConflictReason, existing_name: str) -> None:
        super().__init__(reason.value)
        self.reason = reason
        self.existing_name = existing_name


async def set_system_admin(
    unit_of_work: UnitOfWork,
    hasher: PasswordHasher,
    raw_name: str,
    raw_password: str,
    now: datetime,
) -> SystemAdminOutcome:
    """이름이 규칙에 어긋나면 `InvalidAccountName`을, 비밀번호가 규칙에 어긋나면
    `PasswordRuleViolation`을, 자리가 막혀 있으면 `SystemAdminConflict`를 올린다. 올리면 아무것도
    바꾸지 않는다."""
    name = validate_account_name(raw_name)
    password = validate_password(raw_password)
    password_hash = await asyncio.to_thread(hasher.hash, password)
    async with unit_of_work.begin() as transaction:
        operators = transaction.operators
        system_admin = await operators.lock_system_admin()
        if system_admin is None:
            if await operators.lock_account(name) is not None:
                raise SystemAdminConflict(SystemAdminConflictReason.NAME_TAKEN_BY_ADMIN, name)
            await operators.add_account(
                OperatorAccount(
                    name=name,
                    tier=OperatorTier.SYSTEM_ADMIN,
                    password_hash=password_hash,
                    disabled_at=None,
                    failed_attempts=0,
                    locked_until=None,
                    created_at=now,
                )
            )
            outcome = SystemAdminOutcome.CREATED
        elif system_admin.name != name:
            raise SystemAdminConflict(
                SystemAdminConflictReason.OTHER_SYSTEM_ADMIN_EXISTS, system_admin.name
            )
        else:
            await operators.reset_password(name, password_hash)
            await operators.end_logins_of(name, now)
            outcome = SystemAdminOutcome.PASSWORD_RESET
        await operators.add_login_event(
            LoginEvent(
                occurred_at=now,
                kind=LoginEventKind.SYSTEM_ADMIN_SET,
                target_account=name,
                actor_account=None,
                remote_address=None,
            )
        )
    return outcome
