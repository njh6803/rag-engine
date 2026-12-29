"""기대 근거가 지금 문서와 맞는지 가리는 규칙(eval-screen 명세 "기대 근거의 확인").

평가 세트를 읽는 요청은 결과를 "확인 필요"로 보이고, 질의를 저장하는 요청은 새로 적은 기대 근거가
맞지 않으면 거절한다. 맞지 않는 까닭은 뒤에 더할 수 있게 코드 값으로 낸다.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final
from uuid import UUID

from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence


class EvidenceProblem(StrEnum):
    """기대 근거가 지금 문서와 맞지 않는 까닭. 여럿에 걸리면 먼저 선언한 것 하나를 낸다.
    지식베이스와 무관한 넷은 어느 지식베이스에 대든 세어야 하므로 지식베이스에 달린 까닭보다 앞에
    둔다."""

    DOCUMENT_NOT_FOUND = "document_not_found"
    DOCUMENT_DELETED = "document_deleted"
    PASSAGE_NOT_IN_DOCUMENT = "passage_not_in_document"
    PAGE_NOT_IN_DOCUMENT = "page_not_in_document"
    DOCUMENT_NOT_IN_KNOWLEDGE_BASE = "document_not_in_knowledge_base"


_NOT_LOCATED: Final[Mapping[EvidenceKind, EvidenceProblem]] = {
    EvidenceKind.PASSAGE: EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT,
    EvidenceKind.PAGE: EvidenceProblem.PAGE_NOT_IN_DOCUMENT,
}


@dataclass(frozen=True, slots=True)
class EvidenceDocument:
    """기대 근거가 가리키는 문서의 지금 상태. `deleted`는 문서나 그 원천에 지움 표시가 있는지이고,
    `parsed_at`은 파싱을 마친 문서의 파싱한 때다. 색인을 기다리거나 실패했거나 건너뛴 문서면 옛 파싱
    결과가 남아 있어도 `None`이고, 그 문서의 글귀와 쪽은 보지 않는다."""

    id: UUID
    group_id: UUID
    deleted: bool
    parsed_at: datetime | None


@dataclass(frozen=True, slots=True)
class LocationCheck:
    """글귀나 쪽을 문서에서 찾은 결과와, 그때 읽은 파싱 결과의 파싱한 때."""

    found: bool
    parsed_at: datetime


@dataclass(frozen=True, slots=True)
class StoredEvidence:
    """저장한 기대 근거의 행 하나. `check`는 지난 확인의 결과이고 아직 확인하지 않았으면
    `None`이다."""

    id: UUID
    query_id: UUID
    evidence: ExpectedEvidence
    check: LocationCheck | None


@dataclass(frozen=True, slots=True)
class DocumentText:
    """최신 파싱 결과에서 글귀와 쪽을 찾을 재료. `text`는 블록의 글을 차례로 이은 것이고 절을 가르는
    제목도 든다. `pages`는 블록이 하나라도 있는 쪽이다."""

    text: str
    pages: frozenset[int]
    parsed_at: datetime


@dataclass(frozen=True, slots=True)
class EvidenceAssessment:
    """기대 근거들을 지금 문서에 대어 본 결과. `documents`의 열쇠는 (원천 이름, 문서 키)이고 없는
    문서는 들지 않는다. `checks`에는 파싱을 마친 문서의 글귀와 쪽만 든다."""

    documents: Mapping[tuple[str, str], EvidenceDocument]
    checks: Mapping[ExpectedEvidence, LocationCheck]

    def problem_of(
        self, evidence: ExpectedEvidence, group_ids: Collection[UUID] | None
    ) -> EvidenceProblem | None:
        """맞지 않는 까닭. 맞으면 `None`이다. `group_ids`는 댈 지식베이스에 든 그룹들이고, 댈
        지식베이스가 없으면 `None`을 주어 지식베이스에 달린 까닭을 보지 않는다."""
        document = self.documents.get((evidence.source, evidence.key))
        if document is None:
            return EvidenceProblem.DOCUMENT_NOT_FOUND
        if document.deleted:
            return EvidenceProblem.DOCUMENT_DELETED
        check = self.checks.get(evidence)
        if check is not None and not check.found:
            return _NOT_LOCATED[evidence.kind]
        if group_ids is not None and document.group_id not in group_ids:
            return EvidenceProblem.DOCUMENT_NOT_IN_KNOWLEDGE_BASE
        return None

    def live_document_of(self, evidence: ExpectedEvidence) -> EvidenceDocument | None:
        """기대 근거가 가리키는, 지금 있고 삭제되지 않은 문서."""
        document = self.documents.get((evidence.source, evidence.key))
        return None if document is None or document.deleted else document
