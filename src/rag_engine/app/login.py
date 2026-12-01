"""로그인, 로그아웃, 첫 계정 확인의 유스케이스(admin 명세 "로그인", "로그인 상태", "로그인 기록").

로그인 판정은 이 차례다. 틀린 횟수는 견주기 전에 세고, 비밀번호는 데이터베이스 연결을 쥐지 않은 채
견준다. 같은 계정의 시도를 줄 세워 하나씩 견주지 않는다. 줄 세우면 틀린 비밀번호를 쏟아붓는 쪽이
연결을 견줌 시간만큼씩 쥐게 된다. 치르는 값은 다섯째 시도가 맞는 비밀번호여도 그 사이 동시에 온 다른
틀린 시도 때문에 잠길 수 있다는 것이다.

1. 이름의 영문 대문자만 소문자로 바꾼다.
2. 짧은 트랜잭션에서 그 계정의 줄을 잠가 읽는다. 계정이 없거나, 이름이 규칙에 맞지 않거나,
   비활성이거나, 비밀번호 미설정이거나, 잠겨 있으면 줄을 바꾸지 않는다. 그 밖이면 연속 틀린 횟수를
   미리 하나 늘리고, 늘린 횟수가 다섯 이상이면 잠금도 건다.
3. 줄을 바꾸지 않은 갈래는 서버가 뜰 때 만든 가짜 해시와 한 번 견주고 실패다. 응답 시간으로 계정이
   있는지 드러나지 않게 하려는 것이다. 다만 줄을 바꾸는 갈래는 견주기 전에 쓰기 한 번을 더 하므로
   그만큼의 시간 차이는 남고, 이 차이는 알고 받아들였다(해시 견줌이 걸리는 시간보다 훨씬 짧고,
   시간으로 판정하는 시험은 두지 않는다). 잠긴 동안의 시도는 횟수에 들지 않는다.
4. 그 밖의 갈래는 저장된 해시와 견준다. 틀리면 실패다.
5. 맞으면 필요할 때 다시 해시한 뒤 줄을 다시 잠가 읽는다. 해시가 4에서 견준 것과 같고 계정이
   활성이면 횟수와 잠금을 지우고, 끝난 로그인을 지우고, 로그인 한 건을 새로 열고 로그인 기록에
   적는다. 아니면 아무것도 바꾸지 않고 실패다.
6. 로그인 기록은 결과가 정해진 뒤에 적는다. 다만 잠금(`locked`)은 줄을 잠그는 2에서 함께 적는다.
   그래서 잠금을 거는 다섯째 시도가 맞는 비밀번호이면 `locked`와 `login_succeeded`가 둘 다 남고
   잠금은 5에서 지워진다.

실패는 어느 갈래든 같은 `RequestError`(401 `unauthenticated`)이고 문구가 하나다. 비밀번호와 토큰
값은 로그에도 기록에도 남기지 않는다(원칙 V).
"""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.operators import (
    InvalidAccountName,
    LoginClaims,
    LoginEvent,
    LoginEventKind,
    LoginSession,
    lock_duration,
    normalize_password,
    validate_account_name,
)
from rag_engine.domain.ports import AsyncPasswordHasher, LoginTokenCodec, UnitOfWork

LOGIN_FAILED_MESSAGE = "로그인하지 못했습니다"
_REFRESH_TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class LoginPolicy:
    """유지 시간 셋(admin 명세 "로그인 상태")."""

    token_lifetime: timedelta
    idle: timedelta
    total: timedelta


@dataclass(frozen=True, slots=True)
class LoginServices:
    """로그인이 쓰는 부품. 서버가 뜰 때 만들고 시험이 시계와 해셔를 바꿔 끼운다."""

    unit_of_work: UnitOfWork
    hasher: AsyncPasswordHasher
    codec: LoginTokenCodec
    clock: Callable[[], datetime]
    policy: LoginPolicy
    # 서버가 뜰 때 같은 매개변수로 만들어 둔 가짜 해시. 계정이 없는 갈래도 견줌을 한 번 한다.
    fake_hash: str
    signing_key: bytes


@dataclass(frozen=True, slots=True)
class LoggedIn:
    """로그인에 성공한 결과. 쿠키 둘에 실을 값이다."""

    access_token: str
    refresh_token: str
    refresh_max_age: timedelta


@dataclass(frozen=True, slots=True)
class _Attempt:
    """2의 결과. `password_hash`가 있으면 그 해시와 견주고, 없으면 가짜 해시와 견준다."""

    account_exists: bool
    password_hash: str | None


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _failure() -> RequestError:
    return RequestError(ErrorCode.UNAUTHENTICATED, LOGIN_FAILED_MESSAGE)


async def _count_attempt(
    services: LoginServices, name: str, remote_address: str | None
) -> _Attempt:
    """2. 틀린 횟수를 미리 하나 늘리고, 다섯 이상이면 잠근다."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await operators.lock_account(name)
        now = services.clock()
        if account is None:
            return _Attempt(account_exists=False, password_hash=None)
        locked = account.locked_until is not None and account.locked_until > now
        if account.disabled_at is not None or account.password_hash is None or locked:
            return _Attempt(account_exists=True, password_hash=None)
        attempts = account.failed_attempts + 1
        duration = lock_duration(attempts)
        await operators.set_failures(name, attempts, None if duration is None else now + duration)
        if duration is not None:
            await operators.add_login_event(
                LoginEvent(now, LoginEventKind.LOCKED, name, None, remote_address)
            )
        return _Attempt(account_exists=True, password_hash=account.password_hash)


async def _record_failure(
    services: LoginServices, target: str | None, remote_address: str | None
) -> None:
    async with services.unit_of_work.begin() as transaction:
        await transaction.operators.add_login_event(
            LoginEvent(services.clock(), LoginEventKind.LOGIN_FAILED, target, None, remote_address)
        )


async def _open_login(
    services: LoginServices,
    name: str,
    compared_hash: str,
    new_hash: str | None,
    remote_address: str | None,
) -> tuple[LoginClaims, str] | None:
    """5. 줄을 다시 잠가 읽고 4에서 견준 해시 그대로일 때만 로그인 한 건을 연다."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await operators.lock_account(name)
        now = services.clock()
        if (
            account is None
            or account.disabled_at is not None
            or account.password_hash != compared_hash
        ):
            await operators.add_login_event(
                LoginEvent(now, LoginEventKind.LOGIN_FAILED, name, None, remote_address)
            )
            return None
        await operators.clear_failures(name, new_password_hash=new_hash)
        await operators.delete_ended_logins(
            name, now=now, idle=services.policy.idle, total=services.policy.total
        )
        refresh_token = secrets.token_urlsafe(_REFRESH_TOKEN_BYTES)
        session = LoginSession(new_id(), name, now, now, None)
        await operators.add_login_session(session, hash_refresh_token(refresh_token))
        await operators.add_login_event(
            LoginEvent(now, LoginEventKind.LOGIN_SUCCEEDED, name, name, remote_address)
        )
        claims = LoginClaims(
            name=name,
            session_id=session.id,
            tier=account.tier,
            issued_at=now,
            expires_at=now + services.policy.token_lifetime,
        )
        return claims, refresh_token


async def log_in(
    services: LoginServices, *, name: str, password: str, remote_address: str | None
) -> LoggedIn:
    """로그인 판정(위 1~6). 실패는 어느 갈래든 같은 `RequestError`다."""
    try:
        valid_name = validate_account_name(name)
    except InvalidAccountName:
        attempt = _Attempt(account_exists=False, password_hash=None)
        valid_name = ""
    else:
        attempt = await _count_attempt(services, valid_name, remote_address)
    candidate = normalize_password(password)
    if attempt.password_hash is None:
        await services.hasher.verify(services.fake_hash, candidate)
        await _record_failure(
            services, valid_name if attempt.account_exists else None, remote_address
        )
        raise _failure()
    if not await services.hasher.verify(attempt.password_hash, candidate):
        await _record_failure(services, valid_name, remote_address)
        raise _failure()
    new_hash = (
        await services.hasher.hash(candidate)
        if await services.hasher.needs_rehash(attempt.password_hash)
        else None
    )
    opened = await _open_login(
        services, valid_name, attempt.password_hash, new_hash, remote_address
    )
    if opened is None:
        raise _failure()
    claims, refresh_token = opened
    return LoggedIn(
        access_token=services.codec.sign(claims, services.signing_key),
        refresh_token=refresh_token,
        refresh_max_age=min(services.policy.idle, services.policy.total),
    )


async def log_out(
    services: LoginServices, *, name: str, session_id: UUID, remote_address: str | None
) -> None:
    """그 로그인 한 건을 끊고 로그인 기록에 적는다."""
    async with services.unit_of_work.begin() as transaction:
        now = services.clock()
        await transaction.operators.end_login(session_id, now)
        await transaction.operators.add_login_event(
            LoginEvent(now, LoginEventKind.LOGGED_OUT, name, name, remote_address)
        )


async def needs_first_account(unit_of_work: UnitOfWork) -> bool:
    """운영자 계정이 하나도 없는가."""
    async with unit_of_work.begin() as transaction:
        return await transaction.operators.count_accounts() == 0
