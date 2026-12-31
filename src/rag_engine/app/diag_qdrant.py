"""진단 묶음의 'Qdrant 연결' 점검(qdrant-search 명세 "진단 묶음과 로그").

결과 코드는 넷이고 고르는 규칙은 `choose_copy_block`이다(채우지 못한 사본을 만난 검색과 함께
쓴다). 닿지 못함은 Qdrant에 물어서 알고, 키 다름은 물어서도 적힌 까닭으로도 안다. 자리가
없음과 그 밖의 거절은 컬렉션의 목록을 묻는 것만으로는 드러나지 않는 수가 있어 사본의 줄과 반영
대기 표시에 적힌 까닭도 본다. 적힌 까닭은 색인 점검과 사실 칸이 나눠 쓰는 지식베이스 보고에서
읽는다. 그 보고를 읽지 못했으면(막혔거나 한도를 넘겼거나 오류가 났으면) 물어서 아는 것까지만
본다.
"""

import asyncio
from collections.abc import Iterator, Sequence
from typing import Final

from rag_engine.app.admin_knowledge_bases import KnowledgeBaseReport
from rag_engine.app.diag_index import KnowledgeBaseRead, ReportsRead
from rag_engine.domain.diag_checks import (
    CheckName,
    CheckResult,
    ResultCode,
    cause_sentence,
    status_of,
)
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.ports import SearchCopyProbe
from rag_engine.domain.search_copy import CopyBlock, choose_copy_block

_CODES: Final = {
    CopyBlock.UNREACHABLE: ResultCode.QDRANT_UNREACHABLE,
    CopyBlock.BAD_KEY: ResultCode.QDRANT_BAD_KEY,
    CopyBlock.NO_SPACE: ResultCode.QDRANT_NO_SPACE,
    CopyBlock.REJECTED: ResultCode.QDRANT_REJECTED,
}
# 물어서 안 것이 이 둘이면 적힌 까닭이 바꾸지 못하므로 보고를 기다리지 않는다.
_DECIDED_BY_ASKING: Final = (CopyBlock.UNREACHABLE, CopyBlock.BAD_KEY)


async def check_qdrant(
    search_copy: SearchCopyProbe,
    knowledge_bases: asyncio.Task[KnowledgeBaseRead],
    *,
    limit_seconds: float,
) -> CheckResult:
    """Qdrant에 `limit_seconds` 안에 물어 점검의 결과를 낸다. `details`는 호스트, 포트, 닿지 못한
    갈래, Qdrant의 버전이다. 보고를 읽는 태스크는 `shield`로 기다려, 이 점검만 취소돼도 그 읽기가
    같이 취소되지 않게 한다."""
    probe = await search_copy.probe(limit_seconds=limit_seconds)
    block = choose_copy_block(probe.failure, ())
    if block not in _DECIDED_BY_ASKING:
        block = choose_copy_block(probe.failure, await _recorded(knowledge_bases))
    code = ResultCode.OK if block is None else _CODES[block]
    return CheckResult(
        name=CheckName.QDRANT,
        status=status_of(code),
        code=code,
        message=cause_sentence(
            code, host=probe.host, port=probe.port, reason=probe.unreachable_reason
        ),
        details={
            "host": probe.host,
            "port": probe.port,
            "stage": (None if probe.unreachable_reason is None else probe.unreachable_reason.value),
            "version": probe.version,
        },
    )


async def _recorded(
    knowledge_bases: asyncio.Task[KnowledgeBaseRead],
) -> Sequence[CopyFailureReason]:
    """사본의 줄과 표시에 적힌 까닭. 보고를 읽지 못했으면 비어 있다. 읽기의 오류는 같은 읽기를
    기다리는 색인 점검이 실패로 남기므로 여기서는 삼킨다."""
    try:
        outcome = await asyncio.shield(knowledge_bases)
    except Exception:
        return ()
    if not isinstance(outcome, ReportsRead):
        return ()
    return tuple(_reasons(outcome.reports))


def _reasons(reports: Sequence[KnowledgeBaseReport]) -> Iterator[CopyFailureReason]:
    for report in reports:
        if report.search_copy is None:
            continue
        for version in report.search_copy.versions:
            if version.rejection is not None:
                yield version.rejection
            yield from (reason for reason in version.marks if reason is not None)
