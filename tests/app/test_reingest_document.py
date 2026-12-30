"""문서 하나 다시 수집(admin 티켓 17, 명세 "다시 수집").

실제 테스트 PostgreSQL, 실제 파서 자식 프로세스, 실제 청커와 Kiwi 위에서 돈다. 임베딩 서버만
`TeiStub`이다. 화면의 문서 상태가 실패나 건너뜀인 문서만 받고, 받으면 세대를 올리고 문서를 받은
상태로 돌려 사유를 지운 뒤 지금의 색인 작업을 다시 넣는다. 거절은 없는 문서, 지운 원천의 문서, 그
밖의 상태(성공, 대기, 수집 중, 임시 삭제)다.
"""

from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import FailingRunner
from tests.support.pdf_files import PdfPage, pdf_bytes, text_block
from tests.support.pipeline import Pipeline

from rag_engine.app.admin_queries import DocumentReport, get_document_report
from rag_engine.app.index_document import index_document
from rag_engine.app.reingest_document import DocumentReingested, reingest_document
from rag_engine.domain.entities import (
    Document,
    DocumentStatus,
    JobStatus,
    OverallStatus,
    SkipReason,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import run_once

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
암호_PDF = pdf_bytes([PdfPage(text_block("제1조 휴가"))], user_password="secret")


async def _work(pipeline: Pipeline) -> int:
    return await run_once(pipeline.deps(), worker_id="작업자", lease_seconds=600.0)


async def _fail(pipeline: Pipeline, data: bytes = 휴가, key: str = "규정.docx") -> UUID:
    """파싱이 영구 실패한 문서(`failed`, `parse_failed`)를 만든다."""
    ingested = await pipeline.ingest(data, key)
    deps = pipeline.deps(parse_runner=FailingRunner(ErrorCode.PARSE_FAILED))
    await run_once(deps, worker_id="작업자", lease_seconds=600.0)
    return ingested.document_id


async def _document(pipeline: Pipeline, document_id: UUID) -> Document:
    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
    assert document is not None
    return document


async def _report(pipeline: Pipeline, document_id: UUID) -> DocumentReport:
    return await get_document_report(pipeline.unit_of_work, document_id)


async def _reingest(pipeline: Pipeline, document_id: UUID) -> DocumentReingested:
    return await reingest_document(
        pipeline.unit_of_work, document_id, request_id=new_id(), now=pipeline.clock[0]
    )


async def _refused(pipeline: Pipeline, document_id: UUID) -> ErrorCode:
    with pytest.raises(RequestError) as refused:
        await _reingest(pipeline, document_id)
    return refused.value.code


async def test_실패한_문서는_세대가_오르고_받은_상태로_돌아가며_사유가_지워지고_작업이_들어간다(
    pipeline: Pipeline,
) -> None:
    document_id = await _fail(pipeline)
    before = await _document(pipeline, document_id)
    assert (before.status, before.error_code) == (DocumentStatus.FAILED, ErrorCode.PARSE_FAILED)

    reingested = await _reingest(pipeline, document_id)

    assert reingested.document_id == document_id
    after = await _document(pipeline, document_id)
    assert (after.status, after.error_code, after.skip_reason) == (
        DocumentStatus.RECEIVED,
        None,
        None,
    )
    assert after.generation == before.generation + 1
    assert (await _report(pipeline, document_id)).overall_status is OverallStatus.WAITING
    assert await pipeline.job_statuses(document_id) == ["failed", "queued"]
    rows = await pipeline.job_rows(document_id)
    assert rows[-1].status == "queued"


async def test_다시_수집한_뒤_작업자가_돌면_문서가_색인되고_새_작업은_succeeded다(
    pipeline: Pipeline,
    copy_world: CopyWorld,
) -> None:
    document_id = await _fail(pipeline)
    await _reingest(pipeline, document_id)

    assert await _work(pipeline) == 1
    await copy_world.drain()

    report = await _report(pipeline, document_id)
    assert report.overall_status is OverallStatus.INDEXED
    assert report.document.status is DocumentStatus.PARSED
    assert await pipeline.job_statuses(document_id) == ["failed", "succeeded"]
    assert await pipeline.chunk_texts(document_id) != []


async def test_건너뛴_문서는_받은_상태로_돌아가고_건너뜀_사유가_지워진다(
    pipeline: Pipeline,
) -> None:
    ingested = await pipeline.ingest(암호_PDF, "암호.pdf")
    await _work(pipeline)
    skipped = await _document(pipeline, ingested.document_id)
    assert (skipped.status, skipped.skip_reason) == (DocumentStatus.SKIPPED, SkipReason.ENCRYPTED)

    await _reingest(pipeline, ingested.document_id)

    after = await _document(pipeline, ingested.document_id)
    assert (after.status, after.skip_reason, after.error_code) == (
        DocumentStatus.RECEIVED,
        None,
        None,
    )
    assert after.generation == skipped.generation + 1
    assert (await _report(pipeline, ingested.document_id)).overall_status is OverallStatus.WAITING
    assert await pipeline.job_statuses(ingested.document_id) == ["succeeded", "queued"]


async def test_색인_상태만_실패한_문서도_받는다(pipeline: Pipeline, copy_world: CopyWorld) -> None:
    """문서 행은 `parsed`인데 버전 하나의 색인이 실패해 화면이 `failed`로 보이는 문서다."""
    ingested = await pipeline.ingest(휴가)
    await _work(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE document_index_states SET status = 'failed',"
                " error_code = 'embedding_rejected' WHERE document_id = :document"
            ),
            {"document": ingested.document_id},
        )
    assert (await _report(pipeline, ingested.document_id)).overall_status is OverallStatus.FAILED

    await _reingest(pipeline, ingested.document_id)

    assert (await _report(pipeline, ingested.document_id)).overall_status is OverallStatus.WAITING
    assert await _work(pipeline) == 1
    await copy_world.drain()
    assert (await _report(pipeline, ingested.document_id)).overall_status is OverallStatus.INDEXED


async def test_성공한_문서는_document_not_retryable이다(pipeline: Pipeline) -> None:
    ingested = await pipeline.ingest(휴가)
    await _work(pipeline)
    before = await _document(pipeline, ingested.document_id)

    assert await _refused(pipeline, ingested.document_id) is ErrorCode.DOCUMENT_NOT_RETRYABLE

    assert await _document(pipeline, ingested.document_id) == before
    assert await pipeline.job_statuses(ingested.document_id) == ["succeeded"]


async def test_대기_중인_문서는_document_not_retryable이다(pipeline: Pipeline) -> None:
    ingested = await pipeline.ingest(휴가)

    assert await _refused(pipeline, ingested.document_id) is ErrorCode.DOCUMENT_NOT_RETRYABLE

    assert await pipeline.job_statuses(ingested.document_id) == ["queued"]


async def test_수집_중인_문서는_document_not_retryable이다(pipeline: Pipeline) -> None:
    ingested = await pipeline.ingest(휴가)
    await pipeline.claim()
    assert (await _report(pipeline, ingested.document_id)).overall_status is OverallStatus.INGESTING

    assert await _refused(pipeline, ingested.document_id) is ErrorCode.DOCUMENT_NOT_RETRYABLE

    assert await pipeline.job_statuses(ingested.document_id) == ["running"]


async def test_지식베이스_없음인_문서는_document_not_retryable이다(pipeline: Pipeline) -> None:
    group = await pipeline.add_group("무소속")
    ingested = await pipeline.ingest(휴가, group=group.id)
    await _work(pipeline)
    report = await _report(pipeline, ingested.document_id)
    assert report.overall_status is OverallStatus.NO_KNOWLEDGE_BASE
    before = await _document(pipeline, ingested.document_id)

    assert await _refused(pipeline, ingested.document_id) is ErrorCode.DOCUMENT_NOT_RETRYABLE

    assert await _document(pipeline, ingested.document_id) == before
    assert await pipeline.job_statuses(ingested.document_id) == ["succeeded"]


async def test_임시_삭제한_문서는_실패했던_것이라도_document_not_retryable이다(
    pipeline: Pipeline,
) -> None:
    document_id = await _fail(pipeline)
    await pipeline.delete()

    assert await _refused(pipeline, document_id) is ErrorCode.DOCUMENT_NOT_RETRYABLE


async def test_없는_문서와_삭제_기록은_document_not_found다(pipeline: Pipeline) -> None:
    assert await _refused(pipeline, new_id()) is ErrorCode.DOCUMENT_NOT_FOUND
    document_id = await _fail(pipeline)
    await pipeline.make_tombstone(document_id)

    assert await _refused(pipeline, document_id) is ErrorCode.DOCUMENT_NOT_FOUND


async def test_지운_원천의_문서는_source_deleted다(pipeline: Pipeline) -> None:
    document_id = await _fail(pipeline)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.mark_source_deleted(pipeline.source.id, pipeline.clock[0])

    assert await _refused(pipeline, document_id) is ErrorCode.SOURCE_DELETED


async def test_넣은_뒤_작업자가_돌기_전에_문서를_지우면_작업이_문서를_고치지_않고_끝난다(
    pipeline: Pipeline,
) -> None:
    document_id = await _fail(pipeline)
    await _reingest(pipeline, document_id)
    # 삭제는 대기 중인 작업을 지우므로, 작업을 먼저 꺼낸 채 지워야 작업이 지워진 문서를 만난다.
    job = await pipeline.claim()
    await pipeline.delete()
    deleted = await _document(pipeline, document_id)
    assert deleted.deleted_at is not None

    result = await index_document(pipeline.deps(), job)

    assert result.outcome.status is JobStatus.SUCCEEDED
    after = await _document(pipeline, document_id)
    assert after == deleted
    assert after.deleted_at is not None
    assert await pipeline.chunk_texts(document_id) == []
