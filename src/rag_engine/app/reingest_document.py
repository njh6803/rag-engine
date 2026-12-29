"""문서 하나 다시 수집의 유스케이스(admin 명세 "다시 수집", 스토리 41, 티켓 17).

화면의 문서 상태가 실패나 건너뜀인 문서 하나를 작업 단위 하나에서 받은 상태로 돌려 색인 작업이 처음
단계부터 다시 거치게 한다. 내용 해시와 파서 버전이 같고 저장된 파싱 결과가 있으면(임베딩이나
색인에서 실패한 문서) 색인 작업이 그 파싱 결과를 다시 쓴다(`index_document._ensure_parsed`). 새 작업
종류는 없다. 문서의 세대를 올리고 지금의 색인 작업을 다시 넣는 일은 `requeue_locked_document`가
한다(동기화가 실패하거나 건너뛴 문서를 다시 시도시킬 때 쓰는 것과 같은 길이다). 이 유스케이스는 그
앞에서 문서의 상태를 `received`로 돌리고 오류 코드와 건너뜀 사유를 지운다. 그래야 운영자가 단추를
누른 직후의 화면이 "실패" 대신 "대기"를 보인다.

올린 문서는 서버가 보관한 원본으로, 가져온 문서는 색인 작업이 원천에서 그 파일을 다시 읽어 파싱한다.
파일이 없거나 바뀌었으면 색인 작업이 `source_changed`로 끝내고 문서를 지우지 않는다. 그 원천의
동기화가 도는 중이거나 원천이 일시 중지여도 받는다. 다시 수집과 동기화가 같은 문서에 겹치면 색인
작업이 문서를 잡을 때 올리는 세대가 가른다.

잠금 순서는 원천 행(공유), 문서 행, 지식베이스 행, 작업 행이다. 거절은 셋이다. 없는 문서와 삭제
기록(보관 기간이 지나 내용을 지운 문서)은 `document_not_found`, 지운 원천의 문서는
`source_deleted`, 화면의 문서 상태가 실패나 건너뜀이 아닌 문서(성공, 대기, 수집 중, 임시 삭제)는
`document_not_retryable`이다. 둘 이상에 걸리면 이 순서로 찾아 먼저 걸린 쪽을 낸다. 지운 원천의
문서는 임시 삭제로 보이는 문서이므로 `document_not_retryable`보다 `source_deleted`를 앞세운다.
상태는 문서 행을 잠근 뒤 읽는다. 그래야 그 사이에 색인 작업이 상태를 바꾸는 경주가 없다.
"""

from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.app.admin_queries import DocumentReport, document_report, row_overall_status
from rag_engine.app.ingest import requeue_locked_document
from rag_engine.app.source_lookup import ensure_not_deleted
from rag_engine.domain.entities import Document, DocumentStatus, OverallStatus, Source
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import Transaction, UnitOfWork

_RETRYABLE: Final = frozenset({OverallStatus.FAILED, OverallStatus.SKIPPED})


@dataclass(frozen=True, slots=True)
class DocumentReingested:
    """다시 수집을 시작한 문서의 식별자와 새로 넣은 색인 작업의 식별자, 그리고 같은 작업 단위 안에서
    읽은 돌린 뒤의 문서. 작업 단위 밖에서 다시 읽으면 그 사이 작업자가 새 작업을 잡아 응답이 "수집
    중"으로 나갈 수 있어, 여기서 읽어 둔다. 그래도 앞선 작업(동기화의 재시도가 문서 상태를 그대로 둔
    채 넣은 작업)이 아직 도는 중이면 이 문서도 "수집 중"이다(`document_report`)."""

    document_id: UUID
    job_id: UUID
    report: DocumentReport


async def reingest_document(
    unit_of_work: UnitOfWork, document_id: UUID, *, request_id: UUID, now: datetime
) -> DocumentReingested:
    async with unit_of_work.begin() as transaction:
        found = await transaction.documents.get(document_id)
        if found is None or found.purged_at is not None:
            raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
        source = await transaction.catalog.lock_source_shared(found.source_id)
        if source is None:
            # 문서를 읽은 뒤 잠그기 전에 정리 작업이 원천과 그 문서를 함께 지웠다.
            raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
        document = await transaction.documents.lock(found.id)
        if document is None:
            raise RuntimeError("문서 행이 잠그는 사이에 사라졌다")
        reset = await reset_for_reingest(transaction, source, document, accepted=_RETRYABLE)
        requeued = await requeue_locked_document(transaction, reset, request_id=request_id, now=now)
        if requeued.job_id is None:
            raise RuntimeError("다시 넣은 색인 작업의 식별자가 없다")
        job_id = requeued.job_id
        after = await transaction.documents.get(document.id)
        if after is None:
            raise RuntimeError("다시 넣은 문서 행이 사라졌다")
        return DocumentReingested(document.id, job_id, await document_report(transaction, after))


async def reset_for_reingest(
    transaction: Transaction,
    source: Source,
    document: Document,
    *,
    accepted: Collection[OverallStatus],
) -> Document:
    """원천 행과 문서 행을 잠근 작업 단위에서 그 문서를 다시 수집에 걸 수 있는지 보고, 걸 때 저장할
    문서를 낸다. 쓰지는 않는다. 하나씩 누를 때와 '모두 다시 수집'이 함께 쓴다. 지운 원천의 문서,
    삭제 기록, 화면의 문서 상태가 `accepted`에 없는 문서는 `RequestError`로 거절한다.
    색인 상태는 문서 행만으로 상태가 정해지지 않을 때만 읽는다."""
    ensure_not_deleted(source)
    if document.purged_at is not None:
        raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
    status = row_overall_status(document)
    if status is None:
        status = (await document_report(transaction, document)).overall_status
    if status not in accepted:
        raise RequestError(
            ErrorCode.DOCUMENT_NOT_RETRYABLE, "실패하거나 건너뛴 문서만 다시 수집할 수 있다"
        )
    return replace(document, status=DocumentStatus.RECEIVED, error_code=None, skip_reason=None)
