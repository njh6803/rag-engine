"""지식베이스를 수정하는 유스케이스(group-kb 명세 "지식베이스의 생성과 수정", "리랭커와 최소 점수",
티켓 07, eval-screen 티켓 22).

요청은 `name`, `description`, `chunking`, `reranker_enabled`, `min_score`, `llm_export_allowed`
가운데 보낸 칸만 고친다. 보내지 않은 칸은 그대로 두고, `min_score`는 비운 값(`None`)과 보내지 않은
것(`NOT_SENT`)을 가린다. 그룹은 넣기와 빼기로만 바꾼다. 청킹을 고쳐도 현재 버전은 그대로이고,
버전이 지금 설정과 다르다는 것은 읽을 때 계산해 "재색인 필요"로 보인다. 재색인 중에 고친 청킹은
만드는 중인 버전에 닿지 않고 버전이 전환된 다음 다시 "재색인 필요"가 된다.

작업 단위 하나에서 지식베이스 행을 고치는 잠금으로 잡은 뒤 읽고 쓴다. 준비 명령(`default_records`)도
같은 잠금으로 행을 잡으므로, 리랭커 사용을 끄는 수정과 준비 명령이 겹쳐도 한쪽이 쓴 값을 다른 쪽이
옛 값으로 되돌리지 않고 리랭커를 끈 지식베이스에 리랭커 주소가 다시 적히지 않는다. 두 사람이 같은
지식베이스를 동시에 고치면 뒤에 도착한 요청이 앞 요청이 커밋한 값을 읽은 위에 자기 칸만 고친다.
"""

from dataclasses import dataclass, replace
from enum import Enum
from uuid import UUID

from rag_engine.app.installation import RerankerServer
from rag_engine.app.knowledge_base_checks import (
    checked_chunking,
    checked_description,
    checked_min_score,
    checked_name,
)
from rag_engine.domain.entities import ChunkingConfig, KnowledgeBase
from rag_engine.domain.errors import (
    ErrorCode,
    KnowledgeBaseNameTakenError,
    RequestError,
)
from rag_engine.domain.knowledge_base_rules import RerankerRuleViolation, check_reranker_rules
from rag_engine.domain.ports import LockMode, UnitOfWork


class _NotSent(Enum):
    NOT_SENT = "not_sent"


NOT_SENT = _NotSent.NOT_SENT


@dataclass(frozen=True, slots=True)
class KnowledgeBaseChanges:
    """수정 요청의 칸. `None`은 그 칸을 보내지 않은 것이다. 다만 `min_score`는 `None`이 비우는
    값이라 보내지 않은 것을 `NOT_SENT`로 가른다. 청킹은 세 값을 한 묶음으로 바꾼다."""

    name: str | None = None
    description: str | None = None
    chunking: ChunkingConfig | None = None
    reranker_enabled: bool | None = None
    min_score: float | None | _NotSent = NOT_SENT
    llm_export_allowed: bool | None = None


async def update_knowledge_base(
    unit_of_work: UnitOfWork,
    knowledge_base_id: UUID,
    changes: KnowledgeBaseChanges,
    *,
    reranker: RerankerServer,
) -> None:
    """보낸 칸을 고친다. 이름이나 설명, 청킹, 최소 점수가 규칙에 어긋나면 422
    `validation_error`(`loc`이 어긋난 칸)이고, 리랭커 규칙을 어기면 422
    `min_score_requires_reranker`나 `reranker_not_installed`다. 같은 이름이 있으면 409
    `knowledge_base_name_taken`, 없는 지식베이스면 404 `knowledge_base_not_found`다. 거부하면
    아무것도 고치지 않는다."""
    checked = _checked(changes)
    async with unit_of_work.begin() as transaction:
        catalog = transaction.catalog
        locked = await catalog.lock_knowledge_bases([knowledge_base_id], LockMode.UPDATE)
        if not locked:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, "지식베이스를 찾을 수 없다")
        stored = locked[0]
        wanted = _applied(stored, checked, reranker)
        if wanted == stored:
            return
        try:
            await catalog.update_knowledge_base(wanted)
        except KnowledgeBaseNameTakenError:
            raise RequestError(
                ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN, "같은 이름의 지식베이스가 이미 있다"
            ) from None


def _checked(changes: KnowledgeBaseChanges) -> KnowledgeBaseChanges:
    """보낸 칸이 규칙에 맞는지 보고 다듬은 값으로 낸다."""
    name = None if changes.name is None else checked_name(changes.name)
    description = None if changes.description is None else checked_description(changes.description)
    chunking = None if changes.chunking is None else checked_chunking(changes.chunking)
    min_score = (
        NOT_SENT
        if isinstance(changes.min_score, _NotSent)
        else checked_min_score(changes.min_score)
    )
    return KnowledgeBaseChanges(
        name=name,
        description=description,
        chunking=chunking,
        reranker_enabled=changes.reranker_enabled,
        min_score=min_score,
        llm_export_allowed=changes.llm_export_allowed,
    )


def _applied(
    stored: KnowledgeBase, changes: KnowledgeBaseChanges, reranker: RerankerServer
) -> KnowledgeBase:
    """저장된 값 위에 보낸 칸을 얹고 리랭커 규칙을 본다. 리랭커 사용을 켜 달라고 보내면(이미 켜져
    있어도) 서버의 주소와 모델을 적고, 끄면 비운다. 리랭커 사용 칸을 보내지 않은 요청은 주소와
    모델을 건드리지 않는다. 준비 명령이 설치의 값으로 맞춘 값이기 때문이다."""
    enabled = (
        stored.reranker_enabled if changes.reranker_enabled is None else changes.reranker_enabled
    )
    min_score = stored.min_score if isinstance(changes.min_score, _NotSent) else changes.min_score
    try:
        check_reranker_rules(
            installed=reranker.installed,
            stored_enabled=stored.reranker_enabled,
            stored_min_score=stored.min_score,
            enabled=enabled,
            min_score=min_score,
        )
    except RerankerRuleViolation as error:
        raise RequestError(error.code, str(error)) from None
    wanted = replace(
        stored,
        name=stored.name if changes.name is None else changes.name,
        description=stored.description if changes.description is None else changes.description,
        chunking=stored.chunking if changes.chunking is None else changes.chunking,
        reranker_enabled=enabled,
        min_score=min_score,
        llm_export_allowed=(
            stored.llm_export_allowed
            if changes.llm_export_allowed is None
            else changes.llm_export_allowed
        ),
    )
    if enabled and reranker.installed and changes.reranker_enabled is not None:
        return replace(wanted, reranker_endpoint=reranker.url, reranker_model=reranker.model)
    if enabled != stored.reranker_enabled:
        return replace(wanted, reranker_endpoint=None, reranker_model=None)
    return wanted
