"""설정 파일의 임베딩 모델이나 차원을 바꾼 설치에서 하는 재색인(group-kb 티켓 16).

실제 테스트 PostgreSQL, 실제 파서, 청커 위에서 돌고 임베딩 서버만 `TeiStub`이다. `migrate`가
지식베이스 행에 새 값을 적는 일은 SQL로, 새 모델로 다시 띄운 서버와 작업자는 스텁의 값과 새
`TeiEmbedderPool`로 흉내 낸다. 재현의 출발점은
`.scratch/group-kb/probes/embedding_model_swap/probe_test.py`다.
"""

from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import DIMENSIONS, Pipeline, stub_client_for
from tests.support.reindex import (
    building_version,
    current_version,
    ingest_and_index,
    start,
)

from rag_engine.adapters.tei import TeiEmbedderPool
from rag_engine.domain.entities import IndexStateStatus, JobStatus
from rag_engine.domain.errors import ErrorCode
from rag_engine.worker.processing import process_job

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

NEW_MODEL = "org/other-model"
휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")
바뀐_휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 반 년 뒤부터 발생한다.")


async def _바꾼다(
    pipeline: Pipeline, *, model: str = NEW_MODEL, dimensions: int = DIMENSIONS
) -> None:
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE knowledge_bases SET embedding_model = :model,"
                " embedding_dimensions = :dimensions"
            ),
            {"model": model, "dimensions": dimensions},
        )
    pipeline.stub.model_id = model
    pipeline.stub.dimensions = dimensions
    await pipeline.pool.aclose()
    pipeline.pool = TeiEmbedderPool(stub_client_for(pipeline.stub), batch_size=32)


async def _작업_하나를_돌린다(pipeline: Pipeline) -> None:
    await process_job(pipeline.deps(), await pipeline.claim())


@pytest.mark.parametrize(
    ("model", "dimensions"), [(NEW_MODEL, DIMENSIONS), ("BAAI/bge-m3", DIMENSIONS * 2)]
)
async def test_임베딩_모델이나_차원을_바꾸고_재색인하면_새_색인이_조각을_담고_현재_버전이_된다(
    pipeline: Pipeline, model: str, dimensions: int
) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    await _바꾼다(pipeline, model=model, dimensions=dimensions)
    started = await start(pipeline)

    await _작업_하나를_돌린다(pipeline)
    await reflect(pipeline)

    last = (await pipeline.job_rows(document_id))[-1]
    assert (last.status, last.attempts, last.last_error_code) == (JobStatus.SUCCEEDED, 1, None)
    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    assert await pipeline.chunk_texts(document_id, current) != []


async def test_그룹이_지식베이스_둘에_들어도_한쪽의_재색인은_비지_않고_다른_쪽은_그대로다(
    pipeline: Pipeline,
) -> None:
    _, other_current = await pipeline.add_knowledge_base("새", pipeline.group)
    document_id = await ingest_and_index(pipeline, 휴가)
    before = await pipeline.chunk_texts(document_id, other_current)
    await _바꾼다(pipeline)
    started = await start(pipeline)

    await _작업_하나를_돌린다(pipeline)
    await reflect(pipeline)

    current = await current_version(pipeline)
    assert current.id == started.index_version_id
    assert await pipeline.chunk_texts(document_id, current) != []
    assert await pipeline.chunk_texts(document_id, other_current) == before
    # `states`는 첫 지식베이스의 버전만 낸다.
    async with pipeline.unit_of_work.begin() as transaction:
        state = await transaction.index.get_state(document_id, other_current.id)
    assert state is not None and state.status is IndexStateStatus.INDEXED


async def test_지식베이스_둘_모두_재색인하기_전에는_건너뛰지_않고_다시_시도한다(
    pipeline: Pipeline,
) -> None:
    await pipeline.add_knowledge_base("새", pipeline.group)
    await _바꾼다(pipeline)
    document_id: UUID = (await pipeline.ingest(휴가)).document_id

    await _작업_하나를_돌린다(pipeline)

    last = (await pipeline.job_rows(document_id))[-1]
    assert (last.status, last.last_error_code) == (
        JobStatus.QUEUED,
        ErrorCode.EMBEDDING_UNAVAILABLE,
    )


async def test_재색인_중에_내용이_같은_문서의_옛_조각은_남긴다(pipeline: Pipeline) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    old = await current_version(pipeline)
    before = await pipeline.chunk_texts(document_id, old)
    await _바꾼다(pipeline)
    await start(pipeline)
    # 자리 표시 문서가 `pending`이라 새 버전이 전환되지 않고 옛 버전이 현재 버전으로 남는다.
    await pipeline.keep_pending(await building_version(pipeline))

    await _작업_하나를_돌린다(pipeline)

    assert await pipeline.chunk_texts(document_id, old) == before
    assert (await pipeline.states(document_id))[old.id].status is IndexStateStatus.INDEXED


async def test_재색인_중에_내용이_바뀐_문서의_옛_조각은_현재_버전에서_지운다(
    pipeline: Pipeline,
) -> None:
    document_id = await ingest_and_index(pipeline, 휴가)
    old = await current_version(pipeline)
    await _바꾼다(pipeline)
    await start(pipeline)
    building = await building_version(pipeline)
    await pipeline.keep_pending(building)
    await pipeline.ingest(바뀐_휴가)

    await _작업_하나를_돌린다(pipeline)

    assert await pipeline.chunk_texts(document_id, old) == []
    assert old.id not in await pipeline.states(document_id)
    assert any("반 년" in text for text in await pipeline.chunk_texts(document_id, building))
    last = (await pipeline.job_rows(document_id))[-1]
    assert (last.status, last.last_error_code) == (JobStatus.SUCCEEDED, None)


@pytest.mark.parametrize(
    ("model", "dimensions", "status", "error_code"),
    [
        (NEW_MODEL, DIMENSIONS, JobStatus.QUEUED, ErrorCode.EMBEDDING_UNAVAILABLE),
        ("BAAI/bge-m3", DIMENSIONS * 2, JobStatus.FAILED, ErrorCode.EMBEDDING_DIMENSION_MISMATCH),
    ],
)
async def test_재색인을_시작하기_전에는_옛_버전을_건너뛰지_않고_실패한다(
    pipeline: Pipeline, model: str, dimensions: int, status: JobStatus, error_code: ErrorCode
) -> None:
    await ingest_and_index(pipeline, 휴가)
    old = await current_version(pipeline)
    await _바꾼다(pipeline, model=model, dimensions=dimensions)
    other: UUID = (await pipeline.ingest(출장, "출장.docx")).document_id

    await _작업_하나를_돌린다(pipeline)

    last = (await pipeline.job_rows(other))[-1]
    assert (last.status, last.last_error_code) == (status, error_code)
    assert await pipeline.chunk_texts(other, old) == []
