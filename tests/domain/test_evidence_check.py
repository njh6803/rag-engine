"""기대 근거 하나가 지금 문서와 맞는지 가리는 규칙(eval-screen 티켓 05, 명세 "기대 근거의 확인").

문서의 상태와 글귀나 쪽을 찾은 결과를 직접 지어 까닭 다섯과 그 차례를 본다. 데이터베이스에서 읽는
길은 `tests/app/test_evidence_check.py`가 본다.
"""

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import pytest

from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence
from rag_engine.domain.evidence_check import (
    EvidenceAssessment,
    EvidenceDocument,
    EvidenceProblem,
    LocationCheck,
)
from rag_engine.domain.identifiers import new_id

PARSED_AT: Final = datetime(2026, 12, 9, 8, 0, tzinfo=UTC)
GROUP: Final = new_id()
OTHER_GROUP: Final = new_id()
PASSAGE: Final = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage="연차는 15일이다")
PAGE: Final = ExpectedEvidence("docs", "a.md", EvidenceKind.PAGE, page=3)
DOCUMENT: Final = ExpectedEvidence("docs", "a.md", EvidenceKind.DOCUMENT)
LIVE: Final = EvidenceDocument(new_id(), GROUP, deleted=False, parsed_at=PARSED_AT)
DELETED: Final = EvidenceDocument(new_id(), GROUP, deleted=True, parsed_at=PARSED_AT)
UNPARSED: Final = EvidenceDocument(new_id(), GROUP, deleted=False, parsed_at=None)


def _problem(
    evidence: ExpectedEvidence,
    document: EvidenceDocument | None,
    found: dict[ExpectedEvidence, bool],
    group_ids: frozenset[UUID] | None,
) -> EvidenceProblem | None:
    assessment = EvidenceAssessment(
        documents={} if document is None else {("docs", "a.md"): document},
        checks={item: LocationCheck(is_in, PARSED_AT) for item, is_in in found.items()},
    )
    return assessment.problem_of(evidence, group_ids)


@pytest.mark.parametrize("evidence", [PASSAGE, PAGE, DOCUMENT], ids=["글귀", "쪽", "문서만"])
def test_문서가_없으면_찾지_못함이고_지워졌으면_삭제됨이다(evidence: ExpectedEvidence) -> None:
    missing = _problem(evidence, None, {}, frozenset({GROUP}))
    deleted = _problem(evidence, DELETED, {evidence: False}, frozenset())

    assert missing is EvidenceProblem.DOCUMENT_NOT_FOUND
    assert deleted is EvidenceProblem.DOCUMENT_DELETED


@pytest.mark.parametrize(
    ("evidence", "problem"),
    [
        (PASSAGE, EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT),
        (PAGE, EvidenceProblem.PAGE_NOT_IN_DOCUMENT),
    ],
    ids=["글귀", "쪽"],
)
def test_글귀나_쪽이_문서에_없으면_방식마다_까닭이_다르다(
    evidence: ExpectedEvidence, problem: EvidenceProblem
) -> None:
    assert _problem(evidence, LIVE, {evidence: True}, None) is None
    assert _problem(evidence, LIVE, {evidence: False}, None) is problem


def test_찾아보지_않은_글귀와_쪽은_맞지_않는_것이_아니다() -> None:
    assert _problem(PASSAGE, UNPARSED, {}, None) is None
    assert _problem(PAGE, UNPARSED, {}, frozenset({GROUP})) is None


def test_지식베이스의_그룹에_들지_않는_문서는_댈_지식베이스가_있을_때만_센다() -> None:
    outside = _problem(DOCUMENT, LIVE, {}, frozenset({OTHER_GROUP}))

    assert outside is EvidenceProblem.DOCUMENT_NOT_IN_KNOWLEDGE_BASE
    assert _problem(DOCUMENT, LIVE, {}, frozenset({GROUP, OTHER_GROUP})) is None
    assert _problem(DOCUMENT, LIVE, {}, None) is None


def test_글귀가_없고_지식베이스에도_없으면_지식베이스와_무관한_까닭을_낸다() -> None:
    # 지식베이스와 무관한 까닭 넷은 어느 지식베이스에 대든 센다(명세).
    found = _problem(PASSAGE, LIVE, {PASSAGE: False}, frozenset({OTHER_GROUP}))

    assert found is EvidenceProblem.PASSAGE_NOT_IN_DOCUMENT
