"""운영자 계정의 이름 규칙과 비밀번호 규칙(명세 "운영자 계정과 비밀번호"). 규칙마다 어긋나는 입력과
맞는 입력을 하나씩 본다."""

from datetime import UTC, datetime, timedelta

import pytest

from rag_engine.domain.operators import (
    AccountState,
    InvalidAccountName,
    OperatorAccount,
    OperatorTier,
    PasswordRule,
    PasswordRuleViolation,
    account_state,
    check_password_rules,
    lock_duration,
    normalize_account_name,
    normalize_password,
    validate_account_name,
    validate_password,
)

VALID_PASSWORD = "Abcdef1!"


@pytest.mark.parametrize("name", ["abc", "a.b", "a_b", "a-b", "9ab", "a" * 32, "admin.kim-2_x"])
def test_이름_규칙에_맞는_이름은_그대로_받는다(name: str) -> None:
    assert validate_account_name(name) == name


@pytest.mark.parametrize(
    "name",
    [
        "ab",
        "a" * 33,
        ".abc",
        "_abc",
        "-abc",
        "ab c",
        "ab@c",
        "kim\n",
        "관리자1",
        "ａｂｃ",
        "",
    ],
)
def test_이름_규칙에_어긋나면_거절한다(name: str) -> None:
    with pytest.raises(InvalidAccountName):
        validate_account_name(name)


def test_이름은_영문_대문자만_소문자로_바꾼_뒤_규칙에_댄다() -> None:
    assert validate_account_name("Admin.KIM") == "admin.kim"


def test_이름을_바꿀_때_영문이_아닌_글자는_건드리지_않는다() -> None:
    # 터키어 İ(U+0130)를 str.lower()로 바꾸면 'i̇'(두 글자)가 된다. 영문 대문자만 바꾸므로 그대로다.
    assert normalize_account_name("İAB") == "İab"


def test_이름의_길이는_바꾼_뒤에_센다() -> None:
    assert validate_account_name("A" * 32) == "a" * 32
    with pytest.raises(InvalidAccountName):
        validate_account_name("A" * 33)


def test_규칙에_맞는_비밀번호는_위반이_없다() -> None:
    assert check_password_rules(VALID_PASSWORD) == ()
    assert validate_password(VALID_PASSWORD) == VALID_PASSWORD


@pytest.mark.parametrize(
    ("password", "rule"),
    [
        ("Ab1!xyz", PasswordRule.TOO_SHORT),
        ("A1!" + "a" * 126, PasswordRule.TOO_LONG),
        ("abcdef1!", PasswordRule.NO_UPPERCASE),
        ("Abcdefg!", PasswordRule.NO_DIGIT),
        ("Abcdefg1", PasswordRule.NO_SPECIAL),
    ],
)
def test_규칙마다_어긋나는_비밀번호는_그_규칙만_위반한다(password: str, rule: PasswordRule) -> None:
    assert check_password_rules(password) == (rule,)


def test_비밀번호는_여덟_자와_백스물여덟_자가_경계다() -> None:
    assert check_password_rules("Abcdef1!") == ()
    assert check_password_rules("A1!" + "a" * 125) == ()
    assert check_password_rules("A1!" + "a" * 126) == (PasswordRule.TOO_LONG,)


def test_여러_규칙을_어기면_모두_알린다() -> None:
    assert check_password_rules("abc") == (
        PasswordRule.TOO_SHORT,
        PasswordRule.NO_UPPERCASE,
        PasswordRule.NO_DIGIT,
        PasswordRule.NO_SPECIAL,
    )


def test_한글은_특수문자로_센다() -> None:
    assert check_password_rules("Abcdef1가") == ()


def test_공백도_영문자와_숫자가_아니므로_특수문자로_센다() -> None:
    assert check_password_rules("Abcdef1 ") == ()


def test_길이는_정규화한_뒤_코드_포인트로_센다() -> None:
    # 😀는 UTF-16으로 두 칸이지만 코드 포인트로 하나다. 여덟 코드 포인트면 맞다.
    assert check_password_rules("Abcdef1😀") == ()
    # 전각 문자는 NFKC로 영문과 숫자가 된다. "Ａ１" 는 "A1" 이다.
    assert normalize_password("Ａ１") == "A1"
    assert check_password_rules("Ａｂｃｄｅｆ１!") == ()


def test_합자_하나가_여러_글자로_풀려_길이가_늘어난다() -> None:
    # "ﬃ"(U+FB03)는 NFKC로 "ffi" 세 글자다.
    assert len(normalize_password("ﬃ")) == 3


@pytest.mark.parametrize("control", ["\x00", "\n", "\t", "\x7f", "\x1b"])
def test_제어_문자가_든_비밀번호는_거절한다(control: str) -> None:
    rules = check_password_rules(f"Abcdef1!{control}")
    assert PasswordRule.FORBIDDEN_CHARACTER in rules


def test_짝_없는_서로게이트가_든_비밀번호는_거절한다() -> None:
    rules = check_password_rules("Abcdef1!\ud800")
    assert PasswordRule.FORBIDDEN_CHARACTER in rules


def test_검사에_걸린_비밀번호를_검증하면_위반_목록을_든_예외가_난다() -> None:
    with pytest.raises(PasswordRuleViolation) as caught:
        validate_password("abc")

    assert caught.value.rules == check_password_rules("abc")


def test_위반_예외의_메시지에_비밀번호가_없다() -> None:
    with pytest.raises(PasswordRuleViolation) as caught:
        validate_password("secretvalue")

    assert "secretvalue" not in str(caught.value)


@pytest.mark.parametrize("failed_attempts", [0, 1, 4])
def test_다섯_번_틀리기_전에는_잠그지_않는다(failed_attempts: int) -> None:
    assert lock_duration(failed_attempts) is None


@pytest.mark.parametrize(
    ("failed_attempts", "minutes"),
    [(5, 1), (6, 2), (7, 4), (8, 8), (9, 16), (10, 32), (11, 60), (12, 60), (1000, 60)],
)
def test_다섯째에_1분이고_하나_늘_때마다_두_배이며_1시간에서_멈춘다(
    failed_attempts: int, minutes: int
) -> None:
    assert lock_duration(failed_attempts) == timedelta(minutes=minutes)


def _account(*, password_hash: str | None, disabled_at: datetime | None = None) -> OperatorAccount:
    return OperatorAccount(
        name="kim",
        tier=OperatorTier.ADMIN,
        password_hash=password_hash,
        disabled_at=disabled_at,
        failed_attempts=0,
        locked_until=None,
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


def test_계정의_상태는_해시와_비활성으로_바꾼_시각에서_낸다() -> None:
    moment = datetime(2026, 12, 2, tzinfo=UTC)

    assert account_state(_account(password_hash="hash")) is AccountState.ACTIVE
    assert account_state(_account(password_hash=None)) is AccountState.PASSWORD_UNSET
    assert (
        account_state(_account(password_hash="hash", disabled_at=moment)) is AccountState.DISABLED
    )


def test_비밀번호를_정하지_않은_채_비활성이_된_계정은_비활성으로_본다() -> None:
    moment = datetime(2026, 12, 2, tzinfo=UTC)

    assert account_state(_account(password_hash=None, disabled_at=moment)) is AccountState.DISABLED
