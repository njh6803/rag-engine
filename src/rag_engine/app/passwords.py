"""비밀번호를 정하고 바꾸는 유스케이스(admin 명세 "비밀번호 링크와 내 비밀번호 바꾸기", "서명 키와
로그인을 끊는 일", "로그인 기록").

링크로 비밀번호 정하기(로그인 없이 연다)의 판정은 형식 → 링크 → 비밀번호 규칙 차례다. 링크가 없거나
쓰였거나 기한이 지났거나 못 쓰게 한 것이면 404 `link_unusable`이다. 새 해시는 트랜잭션 밖에서 짓고,
저장은 짧은 트랜잭션 하나에서 계정의 줄과 링크의 줄을 이 차례로 잠가 링크를 다시 판정한 뒤에 한다.
그래서 같은 링크로 동시에 온 요청 둘은 하나만 성공하고, 링크를 다시 만들거나 계정을 비활성으로
바꾸는 일과 겹쳐도 잠근 뒤에 본 링크가 못 쓰게 된 것이면 404다. 성공하면 비밀번호를 바꾸고 잠금과
틀린 횟수를 지우고 그 계정의 로그인을 모두 끊는다. 자동으로 로그인시키지 않는다.

내 비밀번호 바꾸기의 판정은 형식 → 새 비밀번호의 규칙(틀린 횟수에 들지 않는다) → 잠김(409
`account_locked`) → 지금 비밀번호 견줌 → 저장 차례다. 견줌은 로그인과 같이 틀린 횟수를 미리 하나
늘린 뒤 트랜잭션 밖에서 하고, 다섯째부터 잠근다. 틀리면 422이고 어긴 칸은 `current_password`다. 틀린
지금 비밀번호를 401로 내지 않는 까닭은 화면이 401에서 갱신하고 다시 보내 같은 시도를 두 번 세기
때문이다. 저장은 계정 줄을 다시 잠가 저장된 해시가 견준 것과 같은지 본 뒤에 한다. 견주는 사이에
해시가 바뀌었으면(링크로 비밀번호가 정해졌으면) 아무것도 바꾸지 않고 틀린 지금 비밀번호와 같은
422다. 성공하면 바꾼 브라우저의 로그인만 남기고 그 계정의 다른 로그인을 모두 끊는다.

비밀번호는 로그에도 오류 메시지에도 기록에도 싣지 않는다(원칙 V).
"""

from uuid import UUID

from rag_engine.app.accounts import hash_link_token
from rag_engine.app.login import LoginServices
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.operators import (
    LoginEvent,
    LoginEventKind,
    PasswordRuleViolation,
    lock_duration,
    normalize_password,
    validate_password,
)


def _link_unusable() -> RequestError:
    return RequestError(ErrorCode.LINK_UNUSABLE, "이 링크는 더 쓸 수 없습니다")


def _wrong_current_password() -> InvalidInput:
    return InvalidInput(
        ("current_password",), "wrong_current_password", "지금 비밀번호가 맞지 않습니다"
    )


def _checked_password(raw: str, field: str) -> str:
    """규칙에 맞으면 정규화한 비밀번호를, 어기면 그 칸의 422를 낸다. 메시지는 어긴 규칙만 싣는다."""
    try:
        return validate_password(raw)
    except PasswordRuleViolation as violation:
        raise InvalidInput((field,), "password_rule", str(violation)) from None


async def set_password_by_link(
    services: LoginServices, *, token: str, password: str, remote_address: str | None
) -> None:
    token_hash = hash_link_token(token)
    async with services.unit_of_work.begin() as transaction:
        link = await transaction.operators.get_password_link(token_hash)
    if link is None or not link.is_usable(services.clock()):
        raise _link_unusable()
    new_hash = await services.hasher.hash(_checked_password(password, "password"))
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        # 계정 줄을 먼저 잠그고 링크 줄을 나중에 잠근다. 링크를 다시 만들거나 계정을 비활성으로
        # 바꾸는 쪽(`app.accounts`)과 같은 차례다.
        account = await operators.lock_account(link.account_name)
        locked_link = await operators.lock_password_link(token_hash)
        now = services.clock()
        if (
            account is None
            or account.disabled_at is not None
            or locked_link is None
            or not locked_link.is_usable(now)
        ):
            raise _link_unusable()
        await operators.reset_password(account.name, new_hash)
        await operators.mark_password_link_used(token_hash, now)
        await operators.end_logins_of(account.name, now)
        await operators.add_login_event(
            LoginEvent(now, LoginEventKind.PASSWORD_SET_BY_LINK, account.name, None, remote_address)
        )


async def _count_attempt_and_take_hash(
    services: LoginServices, name: str, remote_address: str | None
) -> str:
    """잠김을 보고, 안 잠겼으면 틀린 횟수를 미리 하나 늘려(다섯 이상이면 잠근다) 견줄 해시를
    낸다. 계정이 없어졌거나 비활성이거나 비밀번호가 없으면 401이다(짧은 JWT가 남은 동안 온 요청)."""
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await operators.lock_account(name)
        now = services.clock()
        if account is None or account.disabled_at is not None or account.password_hash is None:
            raise RequestError(ErrorCode.UNAUTHENTICATED, "")
        if account.locked_until is not None and account.locked_until > now:
            raise RequestError(
                ErrorCode.ACCOUNT_LOCKED, "계정이 잠겨 있습니다. 잠금이 풀린 뒤에 다시 하세요"
            )
        attempts = account.failed_attempts + 1
        duration = lock_duration(attempts)
        await operators.set_failures(name, attempts, None if duration is None else now + duration)
        if duration is not None:
            await operators.add_login_event(
                LoginEvent(now, LoginEventKind.LOCKED, name, None, remote_address)
            )
        return account.password_hash


async def change_my_password(
    services: LoginServices,
    *,
    name: str,
    session_id: UUID,
    current_password: str,
    new_password: str,
    remote_address: str | None,
) -> None:
    valid_new = _checked_password(new_password, "new_password")
    compared_hash = await _count_attempt_and_take_hash(services, name, remote_address)
    if not await services.hasher.verify(compared_hash, normalize_password(current_password)):
        raise _wrong_current_password()
    new_hash = await services.hasher.hash(valid_new)
    async with services.unit_of_work.begin() as transaction:
        operators = transaction.operators
        account = await operators.lock_account(name)
        now = services.clock()
        if account is None or account.disabled_at is not None:
            raise RequestError(ErrorCode.UNAUTHENTICATED, "")
        if account.password_hash != compared_hash:
            raise _wrong_current_password()
        await operators.reset_password(name, new_hash)
        await operators.end_other_logins_of(name, session_id, now)
        await operators.add_login_event(
            LoginEvent(now, LoginEventKind.PASSWORD_CHANGED, name, name, remote_address)
        )
