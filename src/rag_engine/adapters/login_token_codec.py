"""짧은 JWT의 서명과 검증(`LoginTokenCodec` 포트의 구현. admin 명세 "로그인 상태", ADR 0025).

서명은 HS256 하나로 고정한다. 검증은 알고리즘 목록을 그 하나로만 주고, 칸 다섯(`sub`, `sid`,
`tier`, `iat`, `exp`)이 모두 있어야 하며, 만료에 여유를 두지 않는다. PyJWT는 만료를 자기 시계로
재므로 그 검사를 끄고, 주입한 시각으로 직접 견준다(시험이 만료를 시계로 움직인다). 어느 이유로
거절하든 `None`만 돌려주어 만료와 서명 오류를 가르지 않는다.
"""

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import jwt

from rag_engine.domain.operators import LoginClaims, OperatorTier

_ALGORITHM: Final = "HS256"
_REQUIRED_CLAIMS: Final = ["sub", "sid", "tier", "iat", "exp"]


def _seconds(moment: datetime) -> int:
    return int(moment.timestamp())


def _is_seconds(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _claims_of(payload: dict[str, object], now: datetime) -> LoginClaims | None:
    """서명이 맞은 칸의 값을 하나씩 확인한다. 값의 모양이 어긋나면 `None`이다."""
    name = payload.get("sub")
    session_id = payload.get("sid")
    tier = payload.get("tier")
    issued_at = payload.get("iat")
    expires_at = payload.get("exp")
    if not isinstance(name, str) or not isinstance(session_id, str) or not isinstance(tier, str):
        return None
    if not isinstance(issued_at, int) or not isinstance(expires_at, int):
        return None
    if not _is_seconds(issued_at) or not _is_seconds(expires_at):
        return None
    if _seconds(now) >= expires_at:
        return None
    try:
        return LoginClaims(
            name=name,
            session_id=UUID(session_id),
            tier=OperatorTier(tier),
            issued_at=datetime.fromtimestamp(issued_at, tz=UTC),
            expires_at=datetime.fromtimestamp(expires_at, tz=UTC),
        )
    except (ValueError, OverflowError, OSError):
        return None


class PyJwtLoginTokenCodec:
    def sign(self, claims: LoginClaims, key: bytes) -> str:
        return jwt.encode(
            {
                "sub": claims.name,
                "sid": str(claims.session_id),
                "tier": claims.tier.value,
                "iat": _seconds(claims.issued_at),
                "exp": _seconds(claims.expires_at),
            },
            key,
            algorithm=_ALGORITHM,
        )

    def verify(self, token: str, key: bytes, now: datetime) -> LoginClaims | None:
        try:
            payload: dict[str, object] = jwt.decode(
                token,
                key,
                algorithms=[_ALGORITHM],
                options={
                    "require": _REQUIRED_CLAIMS,
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                },
            )
        except jwt.PyJWTError:
            # 이유를 가르지 않는다. 라이브러리의 오류 글은 옮기지 않는다.
            return None
        return _claims_of(payload, now)
