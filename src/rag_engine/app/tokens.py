"""인증 토큰 유스케이스(명세 "인증과 권한", ADR 0014).

원문은 `rag_` 접두와 32바이트 난수의 URL 안전 base64이고, 저장은 sha256 해시뿐이다. 원문은 발급
응답에 한 번만 나온다.
"""

import hashlib
import secrets
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.domain.entities import Token, TokenRole
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import TokenStore, UnitOfWork

TOKEN_PREFIX: Final = "rag_"
_RANDOM_BYTES: Final = 32


@dataclass(frozen=True, slots=True)
class ScopedKnowledgeBase:
    """토큰 범위의 지식베이스 하나. 삭제된 지식베이스를 가리키는 범위는 `name`이 `None`이다.
    이름만 내면 삭제된 지식베이스만 가리키는 토큰과 범위가 없는 토큰을 가를 수 없다."""

    id: UUID
    name: str | None


@dataclass(frozen=True, slots=True)
class IssuedToken:
    """발급 결과. `raw`는 이 값 말고는 어디에도 남지 않는 토큰 원문이다. `knowledge_bases`는
    범위로 준 지식베이스를 UUID와 이름으로 푼 것이다."""

    token: Token
    raw: str
    knowledge_bases: tuple[ScopedKnowledgeBase, ...] = ()


@dataclass(frozen=True, slots=True)
class TokenView:
    """목록에 낼 토큰. 지식베이스 범위는 UUID와 이름이다."""

    token: Token
    knowledge_bases: tuple[ScopedKnowledgeBase, ...]


def new_token_text() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(_RANDOM_BYTES)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _require_valid_scope_and_expiry(
    role: TokenRole,
    knowledge_base_ids: Sequence[UUID],
    expires_at: datetime | None,
    now: datetime,
) -> None:
    if role is TokenRole.ADMIN and knowledge_base_ids:
        raise InvalidInput(
            ("knowledge_bases",),
            "value_error",
            "admin 토큰에는 지식베이스 범위를 줄 수 없다",
        )
    if expires_at is not None and expires_at <= now:
        raise InvalidInput(("expires_at",), "value_error", "만료 시각이 이미 지났다")


async def _resolve_knowledge_bases(
    unit_of_work: UnitOfWork, knowledge_base_ids: Sequence[UUID]
) -> tuple[ScopedKnowledgeBase, ...]:
    """범위로 준 UUID가 모두 있는 지식베이스인지 보고 이름을 붙인다. 하나라도 없으면 아무것도
    발급하지 않는다."""
    scoped: list[ScopedKnowledgeBase] = []
    async with unit_of_work.begin() as transaction:
        for knowledge_base_id in dict.fromkeys(knowledge_base_ids):
            knowledge_base = await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id)
            if knowledge_base is None:
                raise RequestError(
                    ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "범위에 준 지식베이스가 없다"
                )
            scoped.append(ScopedKnowledgeBase(knowledge_base.id, knowledge_base.name))
    return tuple(scoped)


def _new_token(
    name: str,
    role: TokenRole,
    knowledge_base_ids: tuple[UUID, ...],
    expires_at: datetime | None,
    now: datetime,
) -> IssuedToken:
    """새 원문을 지어 해시만 든 토큰 레코드와 묶는다. 저장은 부르는 쪽이 한다."""
    raw = new_token_text()
    token = Token(
        id=new_id(),
        name=name,
        token_hash=hash_token(raw),
        role=role,
        knowledge_base_ids=knowledge_base_ids,
        expires_at=expires_at,
        revoked_at=None,
        created_at=now,
    )
    return IssuedToken(token=token, raw=raw)


async def issue_token(
    store: TokenStore,
    unit_of_work: UnitOfWork,
    *,
    name: str,
    role: TokenRole,
    knowledge_base_ids: Sequence[UUID],
    expires_at: datetime | None,
    now: datetime,
) -> IssuedToken:
    _require_valid_scope_and_expiry(role, knowledge_base_ids, expires_at, now)
    scoped = await _resolve_knowledge_bases(unit_of_work, knowledge_base_ids)
    issued = _new_token(name, role, tuple(item.id for item in scoped), expires_at, now)
    await store.add(issued.token)
    return replace(issued, knowledge_bases=scoped)


async def authenticate(store: TokenStore, raw: str | None, now: datetime) -> Token:
    """토큰 원문으로 살아 있는 토큰 레코드를 찾는다. 없음·모름·회수는 `unauthenticated`(회수 사실을
    드러내지 않는다)이고 만료는 `token_expired`다."""
    token = await store.get_by_hash(hash_token(raw)) if raw else None
    if token is None or token.revoked_at is not None:
        raise RequestError(ErrorCode.UNAUTHENTICATED, "토큰이 없거나 맞지 않다")
    if token.expires_at is not None and token.expires_at <= now:
        raise RequestError(ErrorCode.TOKEN_EXPIRED, "토큰이 만료되었다")
    return token


async def list_tokens(store: TokenStore, unit_of_work: UnitOfWork) -> list[TokenView]:
    tokens = await store.list_tokens()
    async with unit_of_work.begin() as transaction:
        names_by_id = {kb.id: kb.name for kb in await transaction.catalog.list_knowledge_bases()}
    return [
        TokenView(
            token=token,
            knowledge_bases=tuple(
                ScopedKnowledgeBase(kb_id, names_by_id.get(kb_id))
                for kb_id in token.knowledge_base_ids
            ),
        )
        for token in tokens
    ]


async def count_reader_tokens(store: TokenStore, knowledge_base_id: UUID) -> int:
    """그 지식베이스를 범위에 적은, 회수되지 않은 읽기 토큰의 수(group-kb 명세 "관리 API"의
    `reader_token_count`). 범위를 적지 않은 토큰은 모든 지식베이스를 보지만 세지 않는다. 만료된
    토큰도 회수하지 않았으면 센다."""
    return sum(
        1
        for token in await store.list_tokens()
        if token.role is TokenRole.READER
        and token.revoked_at is None
        and knowledge_base_id in token.knowledge_base_ids
    )


async def revoke_token(store: TokenStore, token_id: UUID, now: datetime) -> None:
    if await store.get(token_id) is None:
        raise RequestError(ErrorCode.TOKEN_NOT_FOUND, "그 토큰이 없다")
    await store.revoke(token_id, now)


class ReaderTokenExists(Exception):
    """이름이 같은 살아 있는 읽기 토큰이 이미 있다."""


class ReaderTokenRestricted(Exception):
    """이름이 같은 살아 있는 읽기 토큰 가운데 지식베이스 범위나 만료를 정한 것이 있다. 여기서 만드는
    토큰은 모든 지식베이스를 보고 만료가 없어, 그 토큰을 잇거나 바꾸지 않는다."""


@dataclass(frozen=True, slots=True)
class ReplacedReaderToken:
    """바꾼 결과. `revoked_count`는 회수한 옛 토큰의 수다."""

    issued: IssuedToken
    revoked_count: int


async def _live_reader_ids(store: TokenStore, name: str, now: datetime) -> frozenset[UUID]:
    """이름이 글자 그대로 같은 살아 있는 `reader` 토큰의 id. 범위나 만료를 정한 것이 섞여 있으면
    거절한다."""
    live = [
        token
        for token in await store.list_tokens()
        if token.name == name
        and token.role is TokenRole.READER
        and token.revoked_at is None
        and (token.expires_at is None or token.expires_at > now)
    ]
    if any(token.knowledge_base_ids or token.expires_at is not None for token in live):
        raise ReaderTokenRestricted
    return frozenset(token.id for token in live)


async def _save_reader_token(
    store: TokenStore, name: str, confirmed_ids: frozenset[UUID], now: datetime
) -> IssuedToken:
    """모든 지식베이스를 보고 만료가 없는 `reader` 토큰을 넣으며 확인한 옛 토큰을 회수한다."""
    issued = _new_token(name, TokenRole.READER, (), None, now)
    await store.replace_live_readers(issued.token, confirmed_ids)
    return issued


async def create_reader_token(store: TokenStore, name: str, now: datetime) -> IssuedToken:
    """이름이 같은 살아 있는 읽기 토큰이 없을 때만 만든다."""
    if await _live_reader_ids(store, name, now):
        raise ReaderTokenExists
    return await _save_reader_token(store, name, frozenset(), now)


async def replace_reader_token(store: TokenStore, name: str, now: datetime) -> ReplacedReaderToken:
    """이름이 같은 살아 있는 읽기 토큰을 모두 회수하고 새로 만든다. 없으면 만들기만 한다."""
    confirmed_ids = await _live_reader_ids(store, name, now)
    issued = await _save_reader_token(store, name, confirmed_ids, now)
    return ReplacedReaderToken(issued, len(confirmed_ids))


async def bootstrap_admin_token(store: TokenStore, name: str, now: datetime) -> IssuedToken | None:
    """살아 있는 `admin` 토큰이 하나도 없을 때만 발급한다. 있으면 `None`이다."""
    if await store.has_live_admin(now):
        return None
    issued = _new_token(name, TokenRole.ADMIN, (), None, now)
    await store.add(issued.token)
    return issued
