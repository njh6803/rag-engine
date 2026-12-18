"""작업자가 맞추기 작업을 꺼내 처리한다(group-kb 티켓 04, ADR 0009).

맞추기 작업은 색인 작업보다 먼저 나가고, 끝나면 `reconcile_finished` 한 줄을 남긴다. 그 줄에는
개수와 ID만 싣고 문서의 키, 그룹이나 지식베이스의 이름은 싣지 않는다(원칙 V).
"""

import json
import logging

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import Pipeline

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.domain.entities import IndexStateStatus
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import run_once

PROCESSING_LOGGER = "rag_engine.worker.processing"


async def _statuses(pipeline: Pipeline, kind: str) -> list[str]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT status FROM jobs WHERE kind = :kind ORDER BY id"), {"kind": kind}
        )
        return [row.status for row in rows]


def _events(caplog: pytest.LogCaptureFixture, name: str) -> list[dict[str, object]]:
    parsed = [
        json.loads(JsonLinesFormatter().format(record))
        for record in caplog.records
        if record.name == PROCESSING_LOGGER
    ]
    return [event for event in parsed if event["event"] == name]


async def test_작업자가_맞추기_작업으로_색인되지_않은_문서에_색인_작업을_넣고_이어서_끝낸다(
    pipeline: Pipeline, caplog: pytest.LogCaptureFixture
) -> None:
    held = await pipeline.ingest(docx_bytes("휴가 규정", "휴가는 연차로 쓴다."), "휴가.docx")
    # 색인 작업을 지워 문서만 남긴다. 소속이 바뀐 뒤 색인 상태가 없는 문서의 모양이다.
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.delete_queued(held.document_id)
    async with pipeline.unit_of_work.begin() as transaction:
        queued = await transaction.jobs.enqueue_reconcile(pipeline.knowledge_base.id, new_id(), NOW)

    with caplog.at_level(logging.INFO, logger=PROCESSING_LOGGER):
        processed = await run_once(pipeline.deps(), worker_id="worker-reconcile", lease_seconds=600)

    # 맞추기 작업 하나와 그 작업이 넣은 색인 작업 하나다.
    assert processed == 2
    assert await _statuses(pipeline, "reconcile_knowledge_base") == ["succeeded"]
    assert await _statuses(pipeline, "index_document") == ["succeeded"]
    states = await pipeline.states(held.document_id)
    assert states[pipeline.version.id].status is IndexStateStatus.INDEXED
    [line] = _events(caplog, "reconcile_finished")
    assert line["request_id"] == str(queued.request_id)
    assert line["knowledge_base_id"] == str(pipeline.knowledge_base.id)
    assert {
        key: line[key]
        for key in (
            "knowledge_base_found",
            "vector_indexes_created",
            "index_jobs_enqueued",
            "chunks_deleted",
            "versions_cleaned",
        )
    } == {
        "knowledge_base_found": True,
        "vector_indexes_created": 0,
        "index_jobs_enqueued": 1,
        "chunks_deleted": 0,
        "versions_cleaned": 0,
    }
    # 문서의 키, 제목과 지식베이스의 이름은 싣지 않는다(원칙 V).
    text = json.dumps(line, ensure_ascii=False)
    assert "휴가" not in text
    assert pipeline.knowledge_base.name not in text


async def test_맞추기_작업은_같은_때_대기한_색인_작업보다_먼저_나간다(pipeline: Pipeline) -> None:
    await pipeline.ingest(docx_bytes("규정", "내용이다."), "규정.docx")
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue_reconcile(pipeline.knowledge_base.id, new_id(), NOW)

    first = await pipeline.claim()

    assert first.kind.value == "reconcile_knowledge_base"
