"""운영자 계정과 로그인 기록의 엔티티, 이름 규칙, 비밀번호 규칙(admin 명세 "운영자 계정과 비밀번호",
"로그인 기록", ADR 0025).

계정에 담는 것은 이름, 비밀번호 해시, 단계, 비활성으로 바꾼 시각, 틀린 횟수, 잠겨 풀리는 시각, 만든
시각이다. 상태(활성, 비활성, 비밀번호 미설정)는 따로 저장하지 않고 비밀번호 해시가 있는지와
비활성으로 바꾼 시각에서 낸다.

규칙은 순수 함수다. 이름은 영문 대문자만 소문자로 바꾼 뒤 규칙에 대고, 비밀번호는 NFKC로 정규화한
뒤 코드 포인트로 세어 규칙에 댄다. 위반 예외의 메시지는 어느 규칙을 어겼는지만 싣고 입력은 싣지
않는다(원칙 V).
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID


class OperatorTier(StrEnum):
    """계정의 단계. 시스템 관리자는 하나뿐이고 지울 수 없다. 인증 토큰의 역할 `admin`과 글자가
    같지만 칸이 다르다(계정은 `tier`, 토큰은 `role`)."""

    SYSTEM_ADMIN = "system_admin"
    ADMIN = "admin"


class AccountState(StrEnum):
    """계정의 상태 셋. 저장하지 않고 비밀번호 해시가 있는지와 비활성으로 바꾼 시각에서
    낸다(`account_state`). 잠김은 상태가 아니라 활성 계정에 겹쳐 보이는 표지다."""

    ACTIVE = "active"
    DISABLED = "disabled"
    PASSWORD_UNSET = "password_unset"


class LoginEventKind(StrEnum):
    """로그인 기록의 일의 종류 열넷(명세 "로그인 기록")."""

    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    LOCKED = "locked"
    UNLOCKED = "unlocked"
    LOGGED_OUT = "logged_out"
    REFRESH_REUSED = "refresh_reused"
    ACCOUNT_CREATED = "account_created"
    ACCOUNT_DISABLED = "account_disabled"
    ACCOUNT_ENABLED = "account_enabled"
    LINK_CREATED = "link_created"
    PASSWORD_SET_BY_LINK = "password_set_by_link"
    PASSWORD_CHANGED = "password_changed"
    SYSTEM_ADMIN_SET = "system_admin_set"
    SIGNING_KEY_ROTATED = "signing_key_rotated"


@dataclass(frozen=True, slots=True)
class OperatorAccount:
    """운영자 계정 한 줄. `password_hash`가 비면 비밀번호 미설정이다."""

    name: str
    tier: OperatorTier
    password_hash: str | None
    disabled_at: datetime | None
    failed_attempts: int
    locked_until: datetime | None
    created_at: datetime


def account_state(account: OperatorAccount) -> AccountState:
    """비활성으로 바꾼 계정은 비밀번호 해시가 없어도 비활성이다."""
    if account.disabled_at is not None:
        return AccountState.DISABLED
    if account.password_hash is None:
        return AccountState.PASSWORD_UNSET
    return AccountState.ACTIVE


@dataclass(frozen=True, slots=True)
class PasswordLink:
    """비밀번호 링크 한 줄. 토큰 원문은 저장하지 않고 SHA-256 해시만 둔다. 쓰였거나(`used_at`),
    못 쓰게 했거나(`revoked_at`), 기한(`expires_at`)이 지났으면 쓸 수 없다."""

    token_hash: str
    account_name: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None

    def is_usable(self, now: datetime) -> bool:
        return self.used_at is None and self.revoked_at is None and now < self.expires_at


@dataclass(frozen=True, slots=True)
class SigningKey:
    """로그인 증표에 서명하는 키. 32바이트 난수이고 데이터베이스에 한 줄만 둔다."""

    key: bytes
    created_at: datetime


@dataclass(frozen=True, slots=True)
class LoginEvent:
    """로그인 기록의 한 줄. 차례 번호는 저장소가 붙인다. 대상 계정, 그 일을 한 계정, 접속한
    주소는 비는 때가 있다(관리 명령이 한 일은 한 계정과 접속한 주소를 비운다)."""

    occurred_at: datetime
    kind: LoginEventKind
    target_account: str | None
    actor_account: str | None
    remote_address: str | None


@dataclass(frozen=True, slots=True)
class LoginSession:
    """로그인 한 건. 끊으면 `revoked_at`이 적힌다."""

    id: UUID
    account_name: str
    logged_in_at: datetime
    last_refreshed_at: datetime
    revoked_at: datetime | None


@dataclass(frozen=True, slots=True)
class RefreshTarget:
    """갱신용 번호가 가리키는 로그인 한 건과 그 번호를 처음 쓴 시각. 쓴 적이 없으면 `None`이다."""

    session: LoginSession
    token_used_at: datetime | None


@dataclass(frozen=True, slots=True)
class LoginClaims:
    """짧은 JWT의 칸 다섯: `sub`(계정 이름), `sid`(로그인 한 건), `tier`, `iat`, `exp`."""

    name: str
    session_id: UUID
    tier: OperatorTier
    issued_at: datetime
    expires_at: datetime


class OperatorAccountConflict(Exception):
    """같은 이름의 계정이 이미 있거나, 시스템 관리자가 이미 있는데 시스템 관리자를 더하려 했다.
    `OperatorStore.add_account`가 유일 제약의 위반을 이 예외로 바꿔 올린다. 메시지는 이름을
    싣지 않는다."""


class InvalidAccountName(ValueError):
    """계정 이름이 규칙에 어긋난다. 메시지는 규칙만 적고 이름은 싣지 않는다."""


class PasswordRule(StrEnum):
    """비밀번호가 어길 수 있는 규칙. 값은 화면과 API가 어긴 규칙을 가리키는 이름이다."""

    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    NO_UPPERCASE = "no_uppercase"
    NO_DIGIT = "no_digit"
    NO_SPECIAL = "no_special"
    FORBIDDEN_CHARACTER = "forbidden_character"


class PasswordRuleViolation(ValueError):
    """비밀번호가 규칙에 어긋난다. `rules`가 어긴 규칙이고 비밀번호는 싣지 않는다."""

    def __init__(self, rules: tuple[PasswordRule, ...]) -> None:
        super().__init__(
            "비밀번호가 규칙에 맞지 않는다: " + ", ".join(rule.value for rule in rules)
        )
        self.rules = rules


ACCOUNT_NAME_PATTERN: Final = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")
# 비밀번호 링크를 쓸 수 있는 시간. 링크를 만든 때부터 센다(명세 "비밀번호 링크와 내 비밀번호
# 바꾸기").
PASSWORD_LINK_LIFETIME: Final = timedelta(hours=24)
PASSWORD_MIN_LENGTH: Final = 8
PASSWORD_MAX_LENGTH: Final = 128

_ASCII_LOWERCASE: Final = {code: code + 32 for code in range(ord("A"), ord("Z") + 1)}
_ASCII_LETTERS: Final = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
_ASCII_DIGITS: Final = frozenset("0123456789")
_ASCII_UPPERCASE: Final = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


LOCK_AFTER_FAILURES: Final = 5
_LOCK_BASE: Final = timedelta(minutes=1)
_LOCK_MAX: Final = timedelta(hours=1)


def lock_duration(failed_attempts: int) -> timedelta | None:
    """연속 틀린 횟수가 다섯 번 이상이면 그 계정의 로그인을 받지 않을 시간이다. 다섯째에 1분이고
    하나 늘 때마다 두 배이며 1시간에서 멈춘다. 다섯 번 미만이면 잠그지 않는다(`None`)."""
    if failed_attempts < LOCK_AFTER_FAILURES:
        return None
    # 지수가 커져도 수가 넘치지 않게, 1시간에 닿는 6번째 두 배(2**6 = 64)를 넘으면 더 키우지 않는다.
    doublings = min(failed_attempts - LOCK_AFTER_FAILURES, 6)
    return min(_LOCK_BASE * 2**doublings, _LOCK_MAX)


def normalize_account_name(raw: str) -> str:
    """영문 대문자(A-Z)만 소문자로 바꾼다. `str.lower()`는 다른 문자(예: 터키어 `İ`)의 글자 수를
    바꾸므로 쓰지 않는다."""
    return raw.translate(_ASCII_LOWERCASE)


def validate_account_name(raw: str) -> str:
    """이름을 바꾼 뒤 규칙(영문 소문자, 숫자, `.`, `_`, `-`로 3~32자이고 영문자나 숫자로 시작)에
    댄다. 맞으면 바꾼 이름을 돌려주고 어긋나면 `InvalidAccountName`을 올린다."""
    name = normalize_account_name(raw)
    if ACCOUNT_NAME_PATTERN.fullmatch(name) is None:
        raise InvalidAccountName(
            "계정 이름은 영문 소문자, 숫자, 마침표, 밑줄, 붙임표로 3자 이상 32자 이하이고"
            " 영문자나 숫자로 시작해야 한다"
        )
    return name


def normalize_password(raw: str) -> str:
    """NFKC로 정규화한다. 규칙에 댈 때도 해시할 때도 로그인에서 견줄 때도 같은 정규화를 쓴다."""
    return unicodedata.normalize("NFKC", raw)


def check_password_rules(raw: str) -> tuple[PasswordRule, ...]:
    """정규화한 비밀번호가 어기는 규칙을 모두 돌려준다. 비면 규칙에 맞는다. 길이는 코드 포인트로
    센다. 특수문자는 영문자도 숫자도 아닌 글자이고 한글과 공백도 센다. 제어 문자와 짝 없는
    서로게이트가 들면 정할 수 없다."""
    password = normalize_password(raw)
    violations: list[PasswordRule] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        violations.append(PasswordRule.TOO_SHORT)
    if len(password) > PASSWORD_MAX_LENGTH:
        violations.append(PasswordRule.TOO_LONG)
    if _ASCII_UPPERCASE.isdisjoint(password):
        violations.append(PasswordRule.NO_UPPERCASE)
    if _ASCII_DIGITS.isdisjoint(password):
        violations.append(PasswordRule.NO_DIGIT)
    if all(character in _ASCII_LETTERS or character in _ASCII_DIGITS for character in password):
        violations.append(PasswordRule.NO_SPECIAL)
    if any(unicodedata.category(character) in {"Cc", "Cs"} for character in password):
        violations.append(PasswordRule.FORBIDDEN_CHARACTER)
    return tuple(violations)


def validate_password(raw: str) -> str:
    """규칙에 맞으면 정규화한 비밀번호를 돌려주고, 어긋나면 `PasswordRuleViolation`을 올린다."""
    violations = check_password_rules(raw)
    if violations:
        raise PasswordRuleViolation(violations)
    return normalize_password(raw)
