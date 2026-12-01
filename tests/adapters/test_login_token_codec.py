"""짧은 JWT의 서명과 검증(admin 명세 "로그인 상태"). HS256 하나, 칸 다섯, 만료에 여유 없음, 주입한
시계. 검증은 데이터베이스를 읽지 않는다."""

import base64
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from rag_engine.adapters.login_token_codec import PyJwtLoginTokenCodec
from rag_engine.domain.operators import LoginClaims, OperatorTier

KEY = bytes(range(32))
OTHER_KEY = bytes(range(1, 33))
NOW = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)
SESSION_ID = UUID("0192a5a0-0000-7000-8000-000000000001")


def _claims(expires_in: timedelta = timedelta(minutes=5)) -> LoginClaims:
    return LoginClaims(
        name="operator",
        session_id=SESSION_ID,
        tier=OperatorTier.ADMIN,
        issued_at=NOW,
        expires_at=NOW + expires_in,
    )


def _encode(payload: dict[str, object], *, key: bytes = KEY, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, key, algorithm=algorithm)


def _full_payload() -> dict[str, object]:
    return {
        "sub": "operator",
        "sid": str(SESSION_ID),
        "tier": "admin",
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(minutes=5)).timestamp()),
    }


def test_서명한_증표를_검증하면_같은_칸을_돌려준다() -> None:
    codec = PyJwtLoginTokenCodec()

    verified = codec.verify(codec.sign(_claims(), KEY), KEY, NOW)

    assert verified == _claims()


def test_증표의_머리는_HS256_하나이고_칸은_다섯이다() -> None:
    token = PyJwtLoginTokenCodec().sign(_claims(), KEY)

    header_part, payload_part, _ = token.split(".")
    pad = "=" * (-len(header_part) % 4)
    header = json.loads(base64.urlsafe_b64decode(header_part + pad))
    pad = "=" * (-len(payload_part) % 4)
    payload = json.loads(base64.urlsafe_b64decode(payload_part + pad))
    assert header["alg"] == "HS256"
    assert sorted(payload) == ["exp", "iat", "sid", "sub", "tier"]


def test_만료_시각_직전까지는_통하고_만료_시각부터는_통하지_않는다() -> None:
    codec = PyJwtLoginTokenCodec()
    token = codec.sign(_claims(), KEY)

    just_before = codec.verify(token, KEY, NOW + timedelta(minutes=5) - timedelta(seconds=1))
    at_expiry = codec.verify(token, KEY, NOW + timedelta(minutes=5))

    assert just_before is not None
    assert at_expiry is None


def test_다른_키로_서명한_증표는_통하지_않는다() -> None:
    codec = PyJwtLoginTokenCodec()

    assert codec.verify(codec.sign(_claims(), OTHER_KEY), KEY, NOW) is None


def test_알고리즘이_다른_증표와_none_알고리즘은_통하지_않는다() -> None:
    codec = PyJwtLoginTokenCodec()
    hs512 = _encode(_full_payload(), algorithm="HS512")
    unsigned = jwt.encode(_full_payload(), "", algorithm="none")

    assert codec.verify(hs512, KEY, NOW) is None
    assert codec.verify(unsigned, KEY, NOW) is None


def test_칸이_하나라도_빠진_증표는_통하지_않는다() -> None:
    codec = PyJwtLoginTokenCodec()
    for missing in ("sub", "sid", "tier", "iat", "exp"):
        payload = _full_payload()
        del payload[missing]

        assert codec.verify(_encode(payload), KEY, NOW) is None, missing


def test_칸의_값이_올바르지_않은_증표는_통하지_않는다() -> None:
    codec = PyJwtLoginTokenCodec()
    bad_values = {"sid": "not-a-uuid", "tier": "owner", "sub": 7, "exp": "soon"}
    for field, value in bad_values.items():
        payload = _full_payload()
        payload[field] = value

        assert codec.verify(_encode(payload), KEY, NOW) is None, field


def test_글자가_깨진_증표는_예외가_아니라_None이다() -> None:
    codec = PyJwtLoginTokenCodec()

    assert codec.verify("", KEY, NOW) is None
    assert codec.verify("a.b.c", KEY, NOW) is None
    assert codec.verify("가나다", KEY, NOW) is None
