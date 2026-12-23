"""진단 묶음의 색인 점검과 사실 칸 `knowledge_bases`의 판정(diag-bundle 명세 "점검과 결과 코드",
"사실 칸").

판정에 쓰는 값은 대시보드와 지식베이스 화면이 쓰는 지식베이스 보고(`KnowledgeBaseReport`)의 값이다.
그 보고를 만드는 유스케이스(`admin_knowledge_bases.list_knowledge_base_reports`)를 부르는 일은
조립하는 쪽(`diag create` 명령)이 `KnowledgeBaseReports`로 묶어 넘기므로 화면과 묶음이 다른 답을
내지 않는다. 재색인이 필요한지는 보고의 참/거짓 값(`reindex_needed`)이
아니라 까닭의 목록으로 가른다. 참/거짓 값은 현재 버전이 없으면 문서가 없어도 참이고, 까닭
`no_current_version`은 문서가 있을 때만 목록에 든다.

`no_documents`는 지식베이스마다의 코드가 아니라 점검 전체의 코드다. 지식베이스마다는 현재 버전이
없는지와 재색인이 필요한지만 보고, 그 둘에 걸린 지식베이스가 없고 모든 지식베이스의 문서 수가 0일
때만 점검의 코드가 `no_documents`다. 막 만든 빈 지식베이스가 있어도 문서가 든 지식베이스가 하나라도
있으면 문제가 아니다(group-kb 명세 "진단 묶음과의 관계").

보고를 읽는 일은 점검과 사실 칸이 한 번만 하고(`KnowledgeBaseRead`) 두 곳이 그 결과를 나눠 쓴다.
읽기가 막혔거나 한도를 넘겼을 때를 포함해 두 곳이 같은 사실을 보게 하려는 것이다.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Final

from rag_engine.app.admin_knowledge_bases import KnowledgeBaseReport
from rag_engine.app.diag_activity_facts import unavailable
from rag_engine.domain.diag_checks import (
    CheckName,
    CheckResult,
    ResultCode,
    cause_sentence,
    status_of,
)
from rag_engine.domain.entities import JsonValue, ReindexReason

# 지식베이스 보고를 읽는 일. 서버와 명령이 각자의 작업 단위로 `list_knowledge_base_reports`를 묶어
# 넘긴다. 한도는 부르는 쪽이 건다.
type KnowledgeBaseReports = Callable[[], Awaitable[Sequence[KnowledgeBaseReport]]]


@dataclass(frozen=True, slots=True)
class ReportsRead:
    """보고를 읽었다. 지식베이스가 하나도 없으면 빈 묶음이다."""

    reports: tuple[KnowledgeBaseReport, ...]


@dataclass(frozen=True, slots=True)
class ReadBlocked:
    """데이터베이스 연결이나 마이그레이션이 정상이 아니라 제품의 표를 읽지 않았다. `code`는
    `blocked_by_database`나 `blocked_by_migration`이다."""

    code: ResultCode


@dataclass(frozen=True, slots=True)
class ReadTimedOut:
    """보고를 읽는 일이 읽기 하나의 한도를 넘겼다."""


type KnowledgeBaseRead = ReportsRead | ReadBlocked | ReadTimedOut

# 한 지식베이스에 여럿이 맞을 때 앞의 것 하나가 그 지식베이스의 코드다. 점검의 코드는 지식베이스들의
# 코드 가운데 같은 차례에서 가장 앞의 것이다(명세 "점검과 결과 코드").
_ORDER: Final = (
    ResultCode.NO_CURRENT_VERSION,
    ResultCode.REINDEX_NEEDED,
)
_OK_WORD: Final = ResultCode.OK.value


def knowledge_base_code(report: KnowledgeBaseReport) -> ResultCode | None:
    """지식베이스 하나의 코드. 문제가 없으면 `None`이다. 까닭의 목록에 `no_current_version`이
    있으면 `no_current_version`, 그 밖의 까닭이 하나라도 있으면 `reindex_needed`다. 문서가 없는
    것은 지식베이스 하나의 문제가 아니라 설치 전체의 문제라서 여기서 가르지
    않는다(`index_check`)."""
    reasons = report.reindex_reasons
    if ReindexReason.NO_CURRENT_VERSION in reasons:
        return ResultCode.NO_CURRENT_VERSION
    if reasons:
        return ResultCode.REINDEX_NEEDED
    return None


def _by_name(reports: Sequence[KnowledgeBaseReport]) -> list[KnowledgeBaseReport]:
    return sorted(reports, key=lambda report: report.knowledge_base.name)


def index_check(reports: Sequence[KnowledgeBaseReport]) -> CheckResult:
    """색인 점검의 결과. `details`는 지식베이스마다 `name`과 `code`(문제가 없으면 `ok`)의 목록이다.
    문장은 점검의 코드에 해당하는 지식베이스만 들고 다른 코드의 지식베이스가 더 있으면 그 수를
    적는다. 재색인 까닭은 그 지식베이스들의 까닭을 모아 선언 차례로 잇는다. 현재 버전이 없는
    지식베이스도 재색인이 필요한 지식베이스도 없고 모든 지식베이스의 문서 수가 0이면 점검의 코드가
    `no_documents`이고, 이때는 모든 지식베이스가 `no_documents`다(문장은 이름을 넣지 않는다). 문서가
    든 지식베이스가 하나라도 있으면 문서 없는 지식베이스는 `ok`다. 지식베이스가 하나도 없으면 문제로
    적지 않는다."""
    judged = [(report, knowledge_base_code(report)) for report in _by_name(reports)]
    none_has_documents = bool(judged) and all(report.document_count == 0 for report, _ in judged)
    if none_has_documents and all(code is None for _, code in judged):
        return _no_documents_check(judged)
    details: dict[str, JsonValue] = {
        "knowledge_bases": [
            {
                "name": report.knowledge_base.name,
                "code": _OK_WORD if code is None else code.value,
            }
            for report, code in judged
        ]
    }
    problems = {code for _, code in judged if code is not None}
    check_code = next((code for code in _ORDER if code in problems), None)
    if check_code is None:
        return CheckResult(
            name=CheckName.INDEX,
            status=status_of(ResultCode.OK),
            code=ResultCode.OK,
            message=cause_sentence(ResultCode.OK),
            details=details,
        )
    targets = [report for report, code in judged if code is check_code]
    others = sum(1 for _, code in judged if code is not None and code is not check_code)
    gathered = {reason for report in targets for reason in report.reindex_reasons}
    return CheckResult(
        name=CheckName.INDEX,
        status=status_of(check_code),
        code=check_code,
        message=cause_sentence(
            check_code,
            knowledge_bases=[report.knowledge_base.name for report in targets],
            reindex_reasons=[reason for reason in ReindexReason if reason in gathered],
            other_knowledge_bases=others,
        ),
        details=details,
    )


def _no_documents_check(
    judged: Sequence[tuple[KnowledgeBaseReport, ResultCode | None]],
) -> CheckResult:
    return CheckResult(
        name=CheckName.INDEX,
        status=status_of(ResultCode.NO_DOCUMENTS),
        code=ResultCode.NO_DOCUMENTS,
        message=cause_sentence(ResultCode.NO_DOCUMENTS),
        details={
            "knowledge_bases": [
                {"name": report.knowledge_base.name, "code": ResultCode.NO_DOCUMENTS.value}
                for report, _ in judged
            ]
        },
    )


def knowledge_bases_fact(reports: Sequence[KnowledgeBaseReport]) -> list[JsonValue]:
    """사실 칸 `knowledge_bases`의 값. 지식베이스마다 이름 차례로 적는다. 수와 판정은 지식베이스
    보고의 값이다. 임베딩 서버와 리랭커의 주소는 싣지 않는다(점검의 `details`에 호스트와 포트로만
    있다)."""
    return [_fact(report) for report in _by_name(reports)]


def knowledge_bases_fact_of(outcome: KnowledgeBaseRead) -> JsonValue:
    """보고를 읽은 결과가 사실 칸에 적는 값. 읽었으면 지식베이스의 목록이고, 막혔거나 한도를
    넘겼으면 값 대신 읽지 못한 까닭(`unavailable`)이다."""
    if isinstance(outcome, ReportsRead):
        return knowledge_bases_fact(outcome.reports)
    if isinstance(outcome, ReadBlocked):
        return unavailable(outcome.code)
    return unavailable(ResultCode.TIMED_OUT)


def _fact(report: KnowledgeBaseReport) -> JsonValue:
    knowledge_base = report.knowledge_base
    current = report.current
    building = report.building
    return {
        "name": knowledge_base.name,
        "document_count": report.document_count,
        "chunk_count": report.chunk_count,
        "current_version": None if current is None else report.numbers[current.id],
        "building": (
            None
            if building is None
            else {
                "number": building.number,
                "pending": building.pending,
                "indexed": building.indexed,
                "failed": building.failed,
            }
        ),
        "reindex_needed": report.reindex_needed,
        "reindex_reasons": [reason.value for reason in report.reindex_reasons],
        "embedding_model": knowledge_base.embedding_model,
        "embedding_dimensions": knowledge_base.embedding_dimensions,
        "reranker_model": knowledge_base.reranker_model,
    }
