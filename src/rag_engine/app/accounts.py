"""운영자 계정 관리의 유스케이스(admin 명세 "계정 관리", "비밀번호 링크와 내 비밀번호 바꾸기",
"서명 키와 로그인을 끊는 일", "로그인 기록"). 시스템 관리자만 부른다. 권한은 서버의 권한 표가
가린다.

계정은 지우지 않는다. 만들면 단계는 언제나 관리자이고 비밀번호는 없다(비밀번호 미설정). 당사자가
비밀번호 링크로 정한다. 링크의 토큰은 32바이트 난수를 URL에 쓰는 base64로 적은 글이고 서버에는
SHA-256 해시만 둔다. 토큰 원문은 만든 응답에만 나간다.

일마다 로그인 기록에 한 줄을 남기고, 한 계정 칸에는 그 일을 한 시스템 관리자를 적는다. 이미 그
상태라 바뀐 것이 없으면(활성 계정을 활성으로, 틀린 횟수도 잠금도 없는 계정의 잠금 풀기) 적지
않는다. 계정을 만들면 `account_created`와 `link_created`를 함께 남긴다. 링크도 그때 만들어지기
때문이다.

줄을 잠그는 차례는 계정 줄이 먼저고 링크 줄이 나중이다(`app.passwords`의 링크로 비밀번호 정하기와
같다). 어긋나면 링크를 다시 만드는 쪽과 링크를 쓰는 쪽이 서로의 줄을 기다려 교착한다.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime

from rag_engine.app.login import LoginServices
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.operators import (
    PASSWORD_LINK_LIFETIME,
    AccountState,
    InvalidAccountName,
    LoginEvent,
    LoginEventKind,
    OperatorAccount,
    OperatorAccountConflict,
    OperatorTier,
    PasswordLink,
    account_state,
    validate_account_name,
)
from rag_engine.domain.ports import OperatorStore

_LINK_TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class AccountView:
    """목록의 한 줄. `locked_until`은 지금 잠겨 있을 때만 있다(지난 잠금은 비운다)."""

    name: str
    tier: OperatorTier
    state: AccountState
    locked_until: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CreatedLink:
    """만든 비밀번호 링크. `token`은 이 값 하나로만 나가고 서버에는 해시만 남는다."""

    name: str
    token: str
    expires_at: datetime


def hash_link_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _no_such_account() -> RequestError:
    return RequestError(ErrorCode.ACCOUNT_NOT_FOUND, "그 이름의 계정이 없습니다")


def _protected() -> RequestError:
    return RequestError(ErrorCode.ACCOUNT_PROTECTED, "시스템 관리자의 계정에는 할 수 없습니다")


async def _locked_account(operators: OperatorStore, name: str) -> OperatorAccount:
    account = await operators.lock_account(name)
    if account is None:
        raise _no_such_account()
    return account


async def _add_link(operators: OperatorStore, name: str, now: datetime) -> CreatedLink:
    token = secrets.token_urlsafe(_LINK_TOKEN_BYTES)
    link = PasswordLink(
        token_hash=hash_link_token(token),
        account_name=name,
        created_at=now,
        expires_at=now + PASSWORD_LINK_LIFETIME,
        used_at=None,
        revoked_at=None,
    )
    await operators.add_password_link(link)
    return CreatedLink(name=name, token=token, expires_at=link.expires_at)


async def _record(
    operators: OperatorStore,
    now: datetime,
    kind: LoginEventKind,
    target: str,
    actor: str,
    remote_address: str | None,
) -> None:
    await operators.add_login_event(LoginEvent(now, kind, target, actor, remote_address))


async def list_accounts(services: LoginServices) -> list[AccountView]:
    """시스템 관리자를 먼저, 나머지를 이름순으로 낸다. 비활성 계정도 낸다."""
    async with services.unit_of_work.begin() as transaction:
        accounts = await transaction.operators.list_accounts()
    now = services.clock()
    return [
        AccountView(
            name=account.name,
            tier=account.tier,
            state=account_state(account),
            locked_until=(
                account.locked_until
                if account.locked_until is not None and account.locked_until > now
                else None
            ),
            created_at=account.created_at,
        )
        for account in accounts
    ]


async def create_account(
    services: LoginServices, *, raw_name: str, actor: str, remote_address: str | None
) -> CreatedLink:
    """관리자의 계정을 만들고 첫 비밀번호 링크를 낸다. 이름은 영문 대문자만 소문자로 바꾼 뒤 규칙에
    댄다. 같은 이름이 어느 상태로든 있으면 409 `account_already_exists`다."""
    try:
        name = validate_account_name(raw_name)
    except InvalidAccountName as error:
        raise InvalidInput(("name",), "invalid_account_name", str(error)) from None
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        now = services.clock()
        account = OperatorAccount(
            name=name,
            tier=OperatorTier.ADMIN,
            password_hash=None,
            disabled_at=None,
            failed_attempts=0,
            locked_until=None,
            created_at=now,
        )
        try:
            await operators.add_account(account)
        except OperatorAccountConflict:
            raise RequestError(
                ErrorCode.ACCOUNT_ALREADY_EXISTS, "같은 이름의 계정이 이미 있습니다"
            ) from None
        created = await _add_link(operators, name, now)
        await _record(operators, now, LoginEventKind.ACCOUNT_CREATED, name, actor, remote_address)
        await _record(operators, now, LoginEventKind.LINK_CREATED, name, actor, remote_address)
    return created


async def create_password_link(
    services: LoginServices, *, name: str, actor: str, remote_address: str | None
) -> CreatedLink:
    """앞의 쓰지 않은 링크를 못 쓰게 하고 새 링크를 낸다. 시스템 관리자의 계정(409
    `account_protected`)과 비활성 계정(409 `account_disabled`)에는 만들지 않는다."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await _locked_account(operators, name)
        if account.tier is OperatorTier.SYSTEM_ADMIN:
            raise _protected()
        if account.disabled_at is not None:
            raise RequestError(
                ErrorCode.ACCOUNT_DISABLED, "비활성 계정에는 링크를 만들 수 없습니다"
            )
        now = services.clock()
        await operators.revoke_unused_links_of(name, now)
        created = await _add_link(operators, name, now)
        await _record(operators, now, LoginEventKind.LINK_CREATED, name, actor, remote_address)
    return created


async def disable_account(
    services: LoginServices, *, name: str, actor: str, remote_address: str | None
) -> None:
    """계정을 비활성으로 바꾼다. 그 계정의 로그인을 모두 끊고 쓰지 않은 링크를 못 쓰게 한다. 이미
    비활성이면 아무것도 바꾸지 않는다. 시스템 관리자의 계정은 이미 그 상태인지보다 보호를 먼저
    본다."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await _locked_account(operators, name)
        if account.tier is OperatorTier.SYSTEM_ADMIN:
            raise _protected()
        if account.disabled_at is not None:
            return
        now = services.clock()
        await operators.set_disabled_at(name, now)
        await operators.revoke_unused_links_of(name, now)
        await operators.end_logins_of(name, now)
        await _record(operators, now, LoginEventKind.ACCOUNT_DISABLED, name, actor, remote_address)


async def enable_account(
    services: LoginServices, *, name: str, actor: str, remote_address: str | None
) -> None:
    """비활성 계정을 활성으로 되돌린다. 이미 활성이면 아무것도 바꾸지 않는다. 비밀번호와 못 쓰게
    한 링크는 그대로다."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await _locked_account(operators, name)
        if account.tier is OperatorTier.SYSTEM_ADMIN:
            raise _protected()
        if account.disabled_at is None:
            return
        now = services.clock()
        await operators.set_disabled_at(name, None)
        await _record(operators, now, LoginEventKind.ACCOUNT_ENABLED, name, actor, remote_address)


async def unlock_account(
    services: LoginServices, *, name: str, actor: str, remote_address: str | None
) -> None:
    """틀린 횟수와 잠금을 지운다. 시스템 관리자의 계정에도 듣고, 지울 것이 없는 계정에도 오류
    없이 끝난다(그때는 기록을 남기지 않는다)."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await _locked_account(operators, name)
        if account.failed_attempts == 0 and account.locked_until is None:
            return
        now = services.clock()
        await operators.clear_failures(name)
        await _record(operators, now, LoginEventKind.UNLOCKED, name, actor, remote_address)
