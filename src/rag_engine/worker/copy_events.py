"""검색 사본의 로그 이벤트(qdrant-search 명세 "표시 없이 어긋난 것을 찾아 고치기").

반영 반복, 작업 처리, 뜰 때의 견주기가 같은 모양으로 남긴다. UUID, 수, 까닭만 싣는다(원칙 V). 로거는
부른 모듈의 것을 받는다."""

import logging
from collections.abc import Sequence
from uuid import UUID

from rag_engine.adapters.log_format import log_event
from rag_engine.app.check_copies import CopyCompared
from rag_engine.app.copy_report import CopyFailed
from rag_engine.domain.entities import Job
from rag_engine.domain.errors import CopyFailureReason


def log_copy_failed(
    logger: logging.Logger, failure: CopyFailed, *, request_id: UUID | None = None
) -> None:
    log_event(
        logger,
        "copy_failed",
        level=logging.WARNING,
        request_id=request_id,
        reason=failure.reason.value,
        index_version_id=_text(failure.index_version_id),
        document_id=_text(failure.document_id),
    )


def log_undeleted(
    logger: logging.Logger, job: Job, index_version_id: UUID, reason: CopyFailureReason
) -> None:
    """물러난 버전의 컬렉션을 지우지 못했다. 조각도 남겨 두어 다음 정리가 다시 한다."""
    log_copy_failed(logger, CopyFailed(reason, index_version_id), request_id=job.request_id)


def log_compared(
    logger: logging.Logger,
    compared: Sequence[CopyCompared],
    *,
    request_id: UUID | None = None,
) -> None:
    """견준 버전마다 한 줄이다."""
    for version in compared:
        log_event(
            logger,
            "copy_compared",
            request_id=request_id,
            index_version_id=str(version.index_version_id),
            chunks=version.chunks,
            documents=version.documents,
        )


def _text(value: UUID | None) -> str | None:
    return None if value is None else str(value)
