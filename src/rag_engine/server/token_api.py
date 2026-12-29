"""토큰 관리 API(명세 "관리 API"). 발급·목록·회수이고 모두 `admin` 토큰의 몫이다(인증 미들웨어가
`reader`의 REST를 막는다). 시각은 UTC `Z`로 낸다(ADR 0015)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from rag_engine.app.tokens import TokenView, issue_token, list_tokens, revoke_token
from rag_engine.domain.entities import TOKEN_NAME_MAX_LENGTH, TokenRole
from rag_engine.domain.ports import TokenStore, UnitOfWork
from rag_engine.server.api_version import API_VERSION


def _no_knowledge_bases() -> list[UUID]:
    """범위를 주지 않은 발급 요청의 기본값. 비면 모든 지식베이스다."""
    return []


class IssueTokenRequest(BaseModel):
    # 모르는 키를 버리면 `knowledge_base` 같은 오타가 빈 범위("비면 전부")로 읽혀 더 넓은
    # 토큰이 나온다(원칙 V).
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=TOKEN_NAME_MAX_LENGTH, description="토큰의 이름")
    role: TokenRole = Field(description="`admin`은 REST와 MCP 전부, `reader`는 MCP만")
    knowledge_bases: list[UUID] = Field(
        default_factory=_no_knowledge_bases,
        description="`reader`가 볼 지식베이스의 UUID. 비면 전부. `admin`에는 줄 수 없다",
    )
    expires_at: AwareDatetime | None = Field(
        default=None, description="만료 시각(오프셋이 붙은 ISO 8601). 지난 시각이면 422"
    )


class ScopedKnowledgeBaseResponse(BaseModel):
    """토큰 범위의 지식베이스 하나."""

    id: UUID = Field(description="지식베이스의 UUID")
    name: str | None = Field(
        description="지식베이스의 이름. 그 지식베이스를 지웠으면 null이다(범위의 UUID는 남는다)"
    )


class TokenSummary(BaseModel):
    id: UUID
    name: str
    role: TokenRole
    knowledge_bases: list[ScopedKnowledgeBaseResponse] = Field(
        description="토큰이 닿는 지식베이스. 비면 전부에 닿는다"
    )
    expires_at: datetime | None
    revoked_at: datetime | None = Field(
        description="회수한 시각. 회수하지 않았으면 null. 회수한 토큰도 목록에 남는다"
    )
    created_at: datetime


class IssuedTokenResponse(TokenSummary):
    token: str = Field(description="토큰 원문. 이 응답에만 나오고 다시 볼 수 없다")


class TokenListResponse(BaseModel):
    tokens: list[TokenSummary]


def _utc(moment: datetime | None) -> datetime | None:
    return None if moment is None else moment.astimezone(UTC)


def _summary(view: TokenView) -> TokenSummary:
    token = view.token
    return TokenSummary(
        id=token.id,
        name=token.name,
        role=token.role,
        knowledge_bases=[
            ScopedKnowledgeBaseResponse(id=item.id, name=item.name) for item in view.knowledge_bases
        ],
        expires_at=_utc(token.expires_at),
        revoked_at=_utc(token.revoked_at),
        created_at=token.created_at.astimezone(UTC),
    )


def build_token_router(token_store: TokenStore, unit_of_work: UnitOfWork) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.post("/tokens", status_code=201, operation_id="create_token")
    async def issue(body: IssueTokenRequest) -> IssuedTokenResponse:
        issued = await issue_token(
            token_store,
            unit_of_work,
            name=body.name,
            role=body.role,
            knowledge_base_ids=body.knowledge_bases,
            expires_at=body.expires_at,
            now=datetime.now(UTC),
        )
        view = TokenView(issued.token, issued.knowledge_bases)
        return IssuedTokenResponse(**_summary(view).model_dump(), token=issued.raw)

    @router.get("/tokens", operation_id="list_tokens")
    async def list_all() -> TokenListResponse:
        views = await list_tokens(token_store, unit_of_work)
        return TokenListResponse(tokens=[_summary(view) for view in views])

    @router.delete("/tokens/{token_id}", status_code=204, operation_id="delete_token")
    async def revoke(token_id: UUID) -> None:
        await revoke_token(token_store, token_id, datetime.now(UTC))

    return router
