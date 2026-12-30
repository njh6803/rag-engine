"""지식베이스를 만드는 유스케이스(group-kb 명세 "지식베이스의 생성과 수정", 티켓 06).

실제 테스트 PostgreSQL 위에서 돈다. 만든 직후의 현재 버전, 임베딩 값 베끼기, 청킹과 리랭커와 최소
점수의 기본값과 거부, 이름 겹침, 소속과 맞추기 작업, 그룹 행 잠금과의 끼어들기를 본다.
"""

import asyncio
from dataclasses import replace
from uuid import UUID

import pytest
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import Pipeline
from tests.support.reconcile_world import claim_reconcile, has_index, reconcile_deps

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.app.admin_knowledge_bases import KnowledgeBaseDetail, get_knowledge_base_detail
from rag_engine.app.create_knowledge_base import NewKnowledgeBase, create_knowledge_base
from rag_engine.app.default_records import (
    DefaultKnowledgeBaseSettings,
    ensure_default_records,
)
from rag_engine.app.installation import RerankerServer
from rag_engine.app.reconcile_knowledge_base import run_reconcile
from rag_engine.app.reindex import start_reindex
from rag_engine.domain.entities import ChunkingConfig, IndexVersionStatus, KnowledgeBase
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import LockMode

WITH_RERANKER = RerankerServer("http://rerank:80", "BAAI/bge-reranker-v2-m3")
WITHOUT_RERANKER = RerankerServer(None, None)


def _request(
    name: str = "인사",
    *,
    description: str = "",
    group_ids: tuple[UUID, ...] = (),
    chunking: ChunkingConfig | None = None,
    min_score: float | None = None,
) -> NewKnowledgeBase:
    return NewKnowledgeBase(
        name=name,
        description=description,
        group_ids=group_ids,
        chunking=chunking,
        min_score=min_score,
    )


async def _detail(
    pipeline: Pipeline, request: NewKnowledgeBase, reranker: RerankerServer = WITH_RERANKER
) -> KnowledgeBaseDetail:
    created_id = await create_knowledge_base(
        pipeline.unit_of_work,
        compute_index_elements,
        request,
        reranker=reranker,
        request_id=new_id(),
        now=pipeline.clock[0],
    )
    return await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, created_id
    )


async def _create(
    pipeline: Pipeline, request: NewKnowledgeBase, reranker: RerankerServer = WITH_RERANKER
) -> KnowledgeBase:
    return (await _detail(pipeline, request, reranker)).report.knowledge_base


async def _failure(
    pipeline: Pipeline, request: NewKnowledgeBase, reranker: RerankerServer = WITH_RERANKER
) -> RequestError:
    with pytest.raises(RequestError) as caught:
        await _create(pipeline, request, reranker)
    return caught.value


async def test_만든_직후에_첫_현재_버전이_있고_임베딩_값을_기본_지식베이스에서_베낀다(
    pipeline: Pipeline,
) -> None:
    detail = await _detail(pipeline, _request())

    created = detail.report.knowledge_base
    default = pipeline.knowledge_base
    assert not created.is_default
    assert (
        created.embedding_endpoint,
        created.embedding_model,
        created.embedding_dimensions,
    ) == (default.embedding_endpoint, default.embedding_model, default.embedding_dimensions)
    current = detail.report.current
    assert current is not None
    assert current.status is IndexVersionStatus.CURRENT
    assert created.current_index_version_id == current.id
    assert not detail.report.reindex_needed
    assert detail.report.document_count == 0
    assert detail.report.groups == ()


async def test_적지_않은_칸은_제품의_기본값이다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, _request())

    assert created.description == ""
    assert created.chunking == ChunkingConfig("structure_first", 512, 64)
    assert created.min_score is None
    assert created.reranker_enabled
    assert (created.reranker_endpoint, created.reranker_model) == (
        WITH_RERANKER.url,
        WITH_RERANKER.model,
    )


async def test_리랭커_서버가_없는_설치는_리랭커를_끄고_주소와_모델을_비운다(
    pipeline: Pipeline,
) -> None:
    created = await _create(pipeline, _request(), WITHOUT_RERANKER)

    assert not created.reranker_enabled
    assert (created.reranker_endpoint, created.reranker_model) == (None, None)


async def test_리랭커를_끈다고_적으면_끄고_주소와_모델을_비운다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, replace(_request(), reranker_enabled=False))

    assert not created.reranker_enabled
    assert (created.reranker_endpoint, created.reranker_model) == (None, None)


async def test_적은_청킹과_최소_점수와_설명을_그대로_저장한다(pipeline: Pipeline) -> None:
    chunking = ChunkingConfig("structure_first", 256, 32)

    created = await _create(
        pipeline,
        _request(description="휴가와 근태", chunking=chunking, min_score=0.4),
    )

    assert created.description == "휴가와 근태"
    assert created.chunking == chunking
    assert created.min_score == 0.4
    assert created.reranker_enabled


async def test_이름은_다듬어_저장하고_같은_이름이면_409다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, _request("  인사   규정 "))
    assert created.name == "인사 규정"

    error = await _failure(pipeline, _request("인사 규정"))

    assert error.code is ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN


async def test_기본_지식베이스와_같은_이름도_409다(pipeline: Pipeline) -> None:
    error = await _failure(pipeline, _request("default"))

    assert error.code is ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN


@pytest.mark.parametrize(
    ("request_", "loc"),
    [
        (
            _request(chunking=ChunkingConfig("structure_first", 63, 0)),
            ("body", "chunking", "max_tokens"),
        ),
        (
            _request(chunking=ChunkingConfig("structure_first", 100, 51)),
            ("body", "chunking", "overlap_tokens"),
        ),
        (
            _request(chunking=ChunkingConfig("sentence", 512, 64)),
            ("body", "chunking", "strategy"),
        ),
        (_request(min_score=1.5), ("body", "min_score")),
    ],
)
async def test_범위를_벗어난_값은_그_칸을_가리키는_validation_error다(
    pipeline: Pipeline, request_: NewKnowledgeBase, loc: tuple[str, ...]
) -> None:
    error = await _failure(pipeline, request_)

    assert isinstance(error, InvalidInput)
    assert error.code is ErrorCode.VALIDATION_ERROR
    assert ("body", *error.loc) == loc


async def test_이름_규칙을_어기면_이름_칸을_가리키는_validation_error다(pipeline: Pipeline) -> None:
    error = await _failure(pipeline, _request("   "))

    assert isinstance(error, InvalidInput)
    assert error.loc == ("name",)


async def test_최소_점수를_적고_리랭커를_끄면_min_score_requires_reranker다(
    pipeline: Pipeline,
) -> None:
    error = await _failure(pipeline, replace(_request(min_score=0.4), reranker_enabled=False))

    assert error.code is ErrorCode.MIN_SCORE_REQUIRES_RERANKER


@pytest.mark.parametrize(
    "request_", [replace(_request(), reranker_enabled=True), _request(min_score=0.4)]
)
async def test_리랭커_서버가_없는_설치에서_켜거나_최소_점수를_적으면_reranker_not_installed다(
    pipeline: Pipeline, request_: NewKnowledgeBase
) -> None:
    error = await _failure(pipeline, request_, WITHOUT_RERANKER)

    assert error.code is ErrorCode.RERANKER_NOT_INSTALLED


async def test_거부한_요청은_아무것도_남기지_않는다(pipeline: Pipeline) -> None:
    await _failure(pipeline, replace(_request(min_score=0.4), reranker_enabled=False))

    async with pipeline.unit_of_work.begin() as transaction:
        names = [kb.name for kb in await transaction.catalog.list_knowledge_bases()]
    assert names == ["default"]


async def test_그룹을_적으면_소속을_만들고_맞추기_작업을_넣는다(pipeline: Pipeline) -> None:
    other = await pipeline.add_group("영업")

    created = await _create(pipeline, _request(group_ids=(pipeline.group.id, other.id)))

    async with pipeline.unit_of_work.begin() as transaction:
        groups = await transaction.catalog.list_groups_of_knowledge_base(created.id)
    assert sorted(group.name for group in groups) == sorted([pipeline.group.name, other.name])
    job = await claim_reconcile(pipeline, created.id)
    counts = await run_reconcile(reconcile_deps(pipeline), job)
    assert counts.knowledge_base_found


async def test_같은_그룹을_두_번_적어도_소속은_하나다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, _request(group_ids=(pipeline.group.id, pipeline.group.id)))

    async with pipeline.unit_of_work.begin() as transaction:
        groups = await transaction.catalog.list_groups_of_knowledge_base(created.id)
    assert [group.id for group in groups] == [pipeline.group.id]


async def test_없는_그룹을_적으면_group_not_found이고_지식베이스도_남지_않는다(
    pipeline: Pipeline,
) -> None:
    error = await _failure(pipeline, _request(group_ids=(pipeline.group.id, new_id())))

    assert error.code is ErrorCode.GROUP_NOT_FOUND
    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.catalog.get_knowledge_base("인사") is None


async def test_그룹을_안_적어도_맞추기_작업이_벡터_색인을_만든다(pipeline: Pipeline) -> None:
    created = await _create(pipeline, _request())
    assert created.current_index_version_id is not None
    async with pipeline.unit_of_work.begin() as transaction:
        version = await transaction.catalog.get_index_version(created.current_index_version_id)
    assert version is not None
    assert not await has_index(pipeline, version)

    job = await claim_reconcile(pipeline, created.id)
    counts = await run_reconcile(reconcile_deps(pipeline), job)

    assert counts.vector_indexes_created == 1
    assert await has_index(pipeline, version)


async def test_그룹을_지우는_작업이_그룹_행을_쥐고_있으면_끝나기를_기다렸다가_없는_그룹을_받는다(
    pipeline: Pipeline,
) -> None:
    doomed = await pipeline.add_group("지울 그룹")
    async with pipeline.unit_of_work.begin() as transaction:
        # 그룹을 지우는 작업 단위가 고치는 잠금으로 그룹 행을 쥔 모양이다.
        assert await transaction.catalog.lock_group(doomed.id, LockMode.UPDATE) is not None
        creating = asyncio.create_task(_create(pipeline, _request(group_ids=(doomed.id,))))
        await asyncio.sleep(0.5)
        assert not creating.done()
        await transaction.catalog.delete_group(doomed.id)
    with pytest.raises(RequestError) as caught:
        await creating

    assert caught.value.code is ErrorCode.GROUP_NOT_FOUND
    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.catalog.get_knowledge_base("인사") is None


WAIT_SECONDS = 0.5
MOVED_URL = "http://moved-tei:80"


def _prepare_settings(pipeline: Pipeline, embedding_url: str) -> DefaultKnowledgeBaseSettings:
    """준비 명령이 읽는 설정. 기본 지식베이스의 값에서 임베딩 주소만 `embedding_url`로 둔다."""
    default = pipeline.knowledge_base
    return DefaultKnowledgeBaseSettings(
        embedding_url=embedding_url,
        embedding_model=default.embedding_model,
        embedding_dimensions=default.embedding_dimensions,
        reranker_url=default.reranker_endpoint,
        reranker_model=default.reranker_model,
        chunking=default.chunking,
        min_score=default.min_score,
    )


async def _prepare(pipeline: Pipeline, unit_of_work: PausingUnitOfWork | None = None) -> None:
    await ensure_default_records(
        pipeline.unit_of_work if unit_of_work is None else unit_of_work,
        _prepare_settings(pipeline, MOVED_URL),
        compute_index_elements,
        pipeline.clock[0],
    )


async def _endpoint_of(pipeline: Pipeline, name: str) -> str:
    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.catalog.get_knowledge_base(name)
    assert found is not None
    return found.embedding_endpoint


async def test_임베딩_주소를_바꾼_준비_명령이_잠금을_쥐고_있으면_생성이_기다렸다가_새_주소를_베낀다(
    pipeline: Pipeline,
) -> None:
    preparing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    prepare_task = asyncio.create_task(_prepare(pipeline, preparing))
    await preparing.paused.wait()

    creating = asyncio.create_task(_create(pipeline, _request()))
    await asyncio.sleep(WAIT_SECONDS)
    assert not creating.done()
    preparing.release.set()
    await prepare_task
    created = await creating

    assert created.embedding_endpoint == MOVED_URL


async def test_생성이_잠금을_쥐고_있으면_준비_명령이_기다렸다가_새_지식베이스의_주소도_맞춘다(
    pipeline: Pipeline,
) -> None:
    creating = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    create_task = asyncio.create_task(
        create_knowledge_base(
            creating,
            compute_index_elements,
            _request(),
            reranker=WITH_RERANKER,
            request_id=new_id(),
            now=pipeline.clock[0],
        )
    )
    await creating.paused.wait()

    preparing = asyncio.create_task(_prepare(pipeline))
    await asyncio.sleep(WAIT_SECONDS)
    assert not preparing.done()
    creating.release.set()
    await create_task
    await preparing

    assert await _endpoint_of(pipeline, "인사") == MOVED_URL
    assert await _endpoint_of(pipeline, "default") == MOVED_URL


async def test_기본_지식베이스의_재색인_시작이_그_행을_쥐고_있어도_생성은_기다리지_않는다(
    pipeline: Pipeline,
) -> None:
    reindexing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=2)
    reindex_task = asyncio.create_task(
        start_reindex(
            reindexing,
            PostgresIndexMaintenance(pipeline.engine),
            pipeline.search_copy,
            compute_index_elements,
            pipeline.knowledge_base.id,
            request_id=new_id(),
            now=pipeline.clock[0],
        )
    )
    await reindexing.paused.wait()

    created = await asyncio.wait_for(_create(pipeline, _request()), timeout=WAIT_SECONDS * 4)
    reindexing.release.set()
    await reindex_task

    assert created.name == "인사"
