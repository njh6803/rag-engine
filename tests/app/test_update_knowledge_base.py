"""지식베이스 수정 유스케이스(group-kb 명세 "지식베이스의 생성과 수정", "리랭커와 최소 점수",
"일이 겹칠 때", 티켓 07).

실제 테스트 PostgreSQL 위에서 돈다. 보낸 칸만 고쳐지는지, 청킹을 고치면 재색인이 필요해지고
현재 버전은 그대로인지, 재색인 중에 고친 청킹이 버전 전환 뒤에 다시 재색인 필요로 보이는지, 준비
명령과 겹쳐도 한쪽의 수정을 잃지 않는지를 본다.
"""

import asyncio
from dataclasses import replace
from uuid import UUID

import pytest
from tests.support.copy_world import reflect
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import PausingUnitOfWork
from tests.support.pipeline import Pipeline
from tests.support.reindex import index_all_queued, start

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.app.admin_knowledge_bases import KnowledgeBaseDetail, get_knowledge_base_detail
from rag_engine.app.create_knowledge_base import NewKnowledgeBase, create_knowledge_base
from rag_engine.app.default_records import DefaultKnowledgeBaseSettings, ensure_default_records
from rag_engine.app.installation import RerankerServer
from rag_engine.app.update_knowledge_base import (
    NOT_SENT,
    KnowledgeBaseChanges,
    update_knowledge_base,
)
from rag_engine.domain.entities import (
    ChunkingConfig,
    IndexVersionStatus,
    KnowledgeBase,
    ReindexReason,
)
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.identifiers import new_id

# 버전 전환은 검색 사본이 따라온 뒤에만 일어나, 파이프라인에 진짜 사본을 끼운다.
pytestmark = pytest.mark.usefixtures("copy_world")

WITH_RERANKER = RerankerServer("http://rerank:80", "BAAI/bge-reranker-v2-m3")
WITHOUT_RERANKER = RerankerServer(None, None)
MOVED_URL = "http://embed-moved:80"
WAIT_SECONDS = 0.3
휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")


async def _make(
    pipeline: Pipeline, name: str = "인사", *, reranker: RerankerServer = WITH_RERANKER
) -> KnowledgeBase:
    """운영자가 만든 지식베이스. 리랭커가 있는 설치면 리랭커를 켠 채 만들어진다."""
    created_id = await create_knowledge_base(
        pipeline.unit_of_work,
        compute_index_elements,
        NewKnowledgeBase(name=name, description="인사 규정"),
        reranker=reranker,
        request_id=new_id(),
        now=pipeline.clock[0],
    )
    return await _stored(pipeline, created_id)


async def _stored(pipeline: Pipeline, knowledge_base_id: UUID) -> KnowledgeBase:
    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id)
    assert found is not None
    return found


async def _update(
    pipeline: Pipeline,
    knowledge_base_id: UUID,
    changes: KnowledgeBaseChanges,
    reranker: RerankerServer = WITH_RERANKER,
) -> KnowledgeBase:
    await update_knowledge_base(
        pipeline.unit_of_work, knowledge_base_id, changes, reranker=reranker
    )
    return await _stored(pipeline, knowledge_base_id)


async def _failure(
    pipeline: Pipeline,
    knowledge_base_id: UUID,
    changes: KnowledgeBaseChanges,
    reranker: RerankerServer = WITH_RERANKER,
) -> RequestError:
    with pytest.raises(RequestError) as caught:
        await _update(pipeline, knowledge_base_id, changes, reranker)
    return caught.value


async def _detail(pipeline: Pipeline, knowledge_base_id: UUID) -> KnowledgeBaseDetail:
    return await get_knowledge_base_detail(
        pipeline.unit_of_work, compute_index_elements, knowledge_base_id
    )


async def test_보낸_칸만_고치고_보내지_않은_칸은_그대로_둔다(pipeline: Pipeline) -> None:
    before = await _make(pipeline)

    after = await _update(pipeline, before.id, KnowledgeBaseChanges(description="새 설명"))

    assert after == replace(before, description="새 설명")


async def test_아무것도_보내지_않아도_받고_아무것도_바뀌지_않는다(pipeline: Pipeline) -> None:
    before = await _make(pipeline)

    assert await _update(pipeline, before.id, KnowledgeBaseChanges()) == before


async def test_LLM으로_내보내기_허용은_꺼진_채_시작하고_보낸_값으로_바뀌며_보내지_않으면_그대로다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline)

    allowed = await _update(pipeline, before.id, KnowledgeBaseChanges(llm_export_allowed=True))
    kept = await _update(pipeline, before.id, KnowledgeBaseChanges(description="그대로"))
    refused = await _update(pipeline, before.id, KnowledgeBaseChanges(llm_export_allowed=False))

    assert before.llm_export_allowed is False
    assert allowed == replace(before, llm_export_allowed=True)
    assert kept.llm_export_allowed is True
    assert refused.llm_export_allowed is False


async def test_최소_점수는_null을_보내면_비우고_보내지_않으면_그대로_둔다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline)
    scored = await _update(pipeline, before.id, KnowledgeBaseChanges(min_score=0.4))
    assert scored.min_score == 0.4

    kept = await _update(pipeline, before.id, KnowledgeBaseChanges(description="그대로"))
    cleared = await _update(pipeline, before.id, KnowledgeBaseChanges(min_score=None))

    assert kept.min_score == 0.4
    assert cleared.min_score is None


async def test_이름은_다듬어_저장하고_UUID는_그대로다(pipeline: Pipeline) -> None:
    before = await _make(pipeline)

    after = await _update(pipeline, before.id, KnowledgeBaseChanges(name="  인사   규정 "))

    assert after.name == "인사 규정"
    assert after.id == before.id


async def test_자기_이름과_같은_이름으로_고쳐도_받는다(pipeline: Pipeline) -> None:
    before = await _make(pipeline)

    after = await _update(pipeline, before.id, KnowledgeBaseChanges(name=before.name))

    assert after == before


async def test_다른_지식베이스가_쓰는_이름이면_409다(pipeline: Pipeline) -> None:
    await _make(pipeline, "인사")
    other = await _make(pipeline, "개발")

    error = await _failure(pipeline, other.id, KnowledgeBaseChanges(name="인사"))

    assert error.code is ErrorCode.KNOWLEDGE_BASE_NAME_TAKEN
    assert (await _stored(pipeline, other.id)).name == "개발"


async def test_반쯤_저장하지_않는다_이름이_겹치면_같은_요청의_설명도_고치지_않는다(
    pipeline: Pipeline,
) -> None:
    await _make(pipeline, "인사")
    other = await _make(pipeline, "개발")

    await _failure(pipeline, other.id, KnowledgeBaseChanges(name="인사", description="바뀐 설명"))

    assert (await _stored(pipeline, other.id)).description == "인사 규정"


async def test_기본_지식베이스의_이름을_고쳐도_기본_표시가_남는다(pipeline: Pipeline) -> None:
    after = await _update(
        pipeline, pipeline.knowledge_base.id, KnowledgeBaseChanges(name="전사 공통")
    )

    assert after.name == "전사 공통"
    assert after.is_default
    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.catalog.get_default_knowledge_base()
    assert found is not None
    assert found.id == pipeline.knowledge_base.id


async def test_이름이_규칙에_어긋나면_이름_칸을_가리키는_validation_error다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline)

    with pytest.raises(InvalidInput) as caught:
        await _update(pipeline, before.id, KnowledgeBaseChanges(name="두 줄\n이름"))

    assert caught.value.loc == ("name",)


@pytest.mark.parametrize(
    ("changes", "loc"),
    [
        (KnowledgeBaseChanges(chunking=ChunkingConfig("structure_first", 63, 0)), "max_tokens"),
        (KnowledgeBaseChanges(chunking=ChunkingConfig("structure_first", 100, 51)), "overlap"),
        (KnowledgeBaseChanges(chunking=ChunkingConfig("모르는 전략", 512, 64)), "strategy"),
        (KnowledgeBaseChanges(min_score=1.5), "min_score"),
        (KnowledgeBaseChanges(description="가" * 501), "description"),
    ],
)
async def test_범위를_벗어난_값은_validation_error이고_아무것도_고치지_않는다(
    pipeline: Pipeline, changes: KnowledgeBaseChanges, loc: str
) -> None:
    before = await _make(pipeline)

    with pytest.raises(InvalidInput) as caught:
        await _update(pipeline, before.id, replace(changes, name="바꾼 이름"))

    assert loc in "/".join(str(part) for part in caught.value.loc)
    assert await _stored(pipeline, before.id) == before


async def test_모르는_지식베이스는_knowledge_base_not_found다(pipeline: Pipeline) -> None:
    error = await _failure(pipeline, new_id(), KnowledgeBaseChanges(description="x"))

    assert error.code is ErrorCode.KNOWLEDGE_BASE_NOT_FOUND


async def test_리랭커를_켜면_서버의_주소와_모델을_적고_끄면_비운다(pipeline: Pipeline) -> None:
    before = await _make(pipeline, reranker=WITHOUT_RERANKER)
    assert not before.reranker_enabled

    on = await _update(pipeline, before.id, KnowledgeBaseChanges(reranker_enabled=True))
    off = await _update(pipeline, before.id, KnowledgeBaseChanges(reranker_enabled=False))

    assert (on.reranker_enabled, on.reranker_endpoint, on.reranker_model) == (
        True,
        WITH_RERANKER.url,
        WITH_RERANKER.model,
    )
    assert (off.reranker_enabled, off.reranker_endpoint, off.reranker_model) == (False, None, None)


async def test_리랭커를_끄면서_최소_점수도_비우는_한_요청은_받는다(pipeline: Pipeline) -> None:
    before = await _make(pipeline)
    await _update(pipeline, before.id, KnowledgeBaseChanges(min_score=0.4))

    after = await _update(
        pipeline, before.id, KnowledgeBaseChanges(reranker_enabled=False, min_score=None)
    )

    assert (after.reranker_enabled, after.min_score) == (False, None)


async def test_최소_점수가_남았는데_리랭커만_끄면_거부하고_아무것도_고치지_않는다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline)
    scored = await _update(pipeline, before.id, KnowledgeBaseChanges(min_score=0.4))

    error = await _failure(pipeline, before.id, KnowledgeBaseChanges(reranker_enabled=False))

    assert error.code is ErrorCode.MIN_SCORE_REQUIRES_RERANKER
    assert await _stored(pipeline, before.id) == scored


async def test_리랭커가_꺼진_지식베이스에_최소_점수만_두려_하면_min_score_requires_reranker다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline, reranker=WITHOUT_RERANKER)

    error = await _failure(pipeline, before.id, KnowledgeBaseChanges(min_score=0.4))

    assert error.code is ErrorCode.MIN_SCORE_REQUIRES_RERANKER
    assert await _stored(pipeline, before.id) == before


async def test_리랭커_서버가_없는_설치에서_켜거나_점수를_두면_reranker_not_installed다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline, reranker=WITHOUT_RERANKER)

    turned_on = await _failure(
        pipeline, before.id, KnowledgeBaseChanges(reranker_enabled=True), WITHOUT_RERANKER
    )
    scored = await _failure(
        pipeline, before.id, KnowledgeBaseChanges(min_score=0.4), WITHOUT_RERANKER
    )

    assert turned_on.code is ErrorCode.RERANKER_NOT_INSTALLED
    assert scored.code is ErrorCode.RERANKER_NOT_INSTALLED
    assert await _stored(pipeline, before.id) == before


async def test_이미_어긋난_지식베이스도_이름만_고치거나_값을_비우는_요청은_받는다(
    pipeline: Pipeline,
) -> None:
    made = await _make(pipeline)
    await _update(pipeline, made.id, KnowledgeBaseChanges(min_score=0.4))
    # 설치에서 리랭커가 빠졌다. 준비 명령이 주소와 모델을 비웠고 사용 선택과 최소 점수는 남았다.
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.update_knowledge_base(
            replace(await _stored(pipeline, made.id), reranker_endpoint=None, reranker_model=None)
        )

    renamed = await _update(
        pipeline, made.id, KnowledgeBaseChanges(name="새 이름"), WITHOUT_RERANKER
    )
    assert (renamed.name, renamed.min_score, renamed.reranker_enabled) == ("새 이름", 0.4, True)
    assert (renamed.reranker_endpoint, renamed.reranker_model) == (None, None)
    assert (await _detail(pipeline, made.id)).report.knowledge_base.min_score == 0.4

    cleared = await _update(
        pipeline, made.id, KnowledgeBaseChanges(min_score=None), WITHOUT_RERANKER
    )
    assert cleared.min_score is None
    assert cleared.reranker_enabled
    assert (cleared.reranker_endpoint, cleared.reranker_model) == (None, None)


async def test_켜진_채_주소가_빈_지식베이스에_켜기를_보내면_서버의_주소와_모델을_적는다(
    pipeline: Pipeline,
) -> None:
    made = await _make(pipeline)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.update_knowledge_base(
            replace(await _stored(pipeline, made.id), reranker_endpoint=None, reranker_model=None)
        )

    renamed = await _update(pipeline, made.id, KnowledgeBaseChanges(name="새 이름"))
    turned_on = await _update(pipeline, made.id, KnowledgeBaseChanges(reranker_enabled=True))

    assert (renamed.reranker_endpoint, renamed.reranker_model) == (None, None)
    assert (turned_on.reranker_endpoint, turned_on.reranker_model) == (
        WITH_RERANKER.url,
        WITH_RERANKER.model,
    ), "켜기를 보냈는데 서버의 리랭커 주소와 모델이 적히지 않았다"


async def test_청킹을_고치면_재색인이_필요해지고_현재_버전과_검색은_그대로다(
    pipeline: Pipeline,
) -> None:
    before = await _make(pipeline)
    current_before = (await _detail(pipeline, before.id)).report.current
    assert current_before is not None

    await _update(
        pipeline,
        before.id,
        KnowledgeBaseChanges(chunking=ChunkingConfig("structure_first", 256, 32)),
    )

    report = (await _detail(pipeline, before.id)).report
    assert report.reindex_needed
    assert report.reindex_reasons == (ReindexReason.CHUNKING_SETTINGS_CHANGED,)
    assert report.current == current_before
    assert report.current is not None
    assert report.current.chunking == ChunkingConfig("structure_first", 512, 64)
    assert report.building is None


@pytest.mark.parametrize(
    "changes",
    [
        KnowledgeBaseChanges(name="새 이름"),
        KnowledgeBaseChanges(description="새 설명"),
        KnowledgeBaseChanges(min_score=0.3),
        KnowledgeBaseChanges(reranker_enabled=False),
    ],
)
async def test_청킹_밖의_칸을_고쳐도_재색인은_필요해지지_않는다(
    pipeline: Pipeline, changes: KnowledgeBaseChanges
) -> None:
    before = await _make(pipeline)

    await _update(pipeline, before.id, changes)

    assert not (await _detail(pipeline, before.id)).report.reindex_needed


async def test_재색인_중에_고친_청킹은_버전이_전환된_뒤_다시_재색인_필요로_보인다(
    pipeline: Pipeline,
) -> None:
    # 기본 지식베이스에 문서 하나를 두고 청킹을 한 번 고쳐 재색인을 시작한다.
    default_id = pipeline.knowledge_base.id
    await pipeline.ingest(휴가)
    await index_all_queued(pipeline)
    first = ChunkingConfig("structure_first", 256, 32)
    await _update(pipeline, default_id, KnowledgeBaseChanges(chunking=first))
    await start(pipeline)
    building = (await _detail(pipeline, default_id)).report.building
    assert building is not None

    second = ChunkingConfig("structure_first", 128, 16)
    await _update(pipeline, default_id, KnowledgeBaseChanges(chunking=second))

    during = (await _detail(pipeline, default_id)).report
    assert during.building is not None
    assert during.building.version.chunking == first
    await index_all_queued(pipeline)
    await reflect(pipeline)
    after = (await _detail(pipeline, default_id)).report
    assert after.building is None
    assert after.current is not None
    assert after.current.status is IndexVersionStatus.CURRENT
    assert after.current.chunking == first
    assert after.reindex_needed
    assert after.reindex_reasons == (ReindexReason.CHUNKING_SETTINGS_CHANGED,)


def _prepare_settings(pipeline: Pipeline) -> DefaultKnowledgeBaseSettings:
    """준비 명령이 읽는 설정. 임베딩 주소와 리랭커 주소가 모두 옮겨 갔다."""
    default = pipeline.knowledge_base
    return DefaultKnowledgeBaseSettings(
        embedding_url=MOVED_URL,
        embedding_model=default.embedding_model,
        embedding_dimensions=default.embedding_dimensions,
        reranker_url="http://rerank-moved:80",
        reranker_model=WITH_RERANKER.model,
        chunking=default.chunking,
        min_score=default.min_score,
    )


async def _prepare(pipeline: Pipeline, unit_of_work: PausingUnitOfWork | None = None) -> None:
    await ensure_default_records(
        pipeline.unit_of_work if unit_of_work is None else unit_of_work,
        _prepare_settings(pipeline),
        compute_index_elements,
        pipeline.clock[0],
    )


async def test_준비_명령이_행을_쥐고_있으면_리랭커를_끄는_수정은_기다렸다가_옮긴_주소를_잃지_않는다(
    pipeline: Pipeline,
) -> None:
    made = await _make(pipeline)
    preparing = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    prepare_task = asyncio.create_task(_prepare(pipeline, preparing))
    await preparing.paused.wait()

    updating = asyncio.create_task(
        _update(pipeline, made.id, KnowledgeBaseChanges(reranker_enabled=False))
    )
    await asyncio.sleep(WAIT_SECONDS)
    assert not updating.done()
    preparing.release.set()
    await prepare_task
    updated = await updating

    # 준비 명령이 옮긴 임베딩 주소를 수정이 옛 값으로 되돌리지 않고, 끈 지식베이스에 리랭커 주소가
    # 다시 적히지 않는다.
    assert updated.embedding_endpoint == MOVED_URL, (
        f"수정이 준비 명령이 옮긴 임베딩 주소를 옛 값으로 되돌렸다({updated.embedding_endpoint})"
    )
    assert (updated.reranker_enabled, updated.reranker_endpoint, updated.reranker_model) == (
        False,
        None,
        None,
    )


async def test_수정이_행을_쥐고_있으면_준비_명령은_기다렸다가_끈_지식베이스에_주소를_적지_않는다(
    pipeline: Pipeline,
) -> None:
    made = await _make(pipeline)
    updating = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    update_task = asyncio.create_task(
        update_knowledge_base(
            updating,
            made.id,
            KnowledgeBaseChanges(reranker_enabled=False),
            reranker=WITH_RERANKER,
        )
    )
    await updating.paused.wait()

    preparing = asyncio.create_task(_prepare(pipeline))
    await asyncio.sleep(WAIT_SECONDS)
    assert not preparing.done()
    updating.release.set()
    await update_task
    await preparing

    after = await _stored(pipeline, made.id)
    assert (after.reranker_enabled, after.reranker_endpoint, after.reranker_model) == (
        False,
        None,
        None,
    )
    assert after.embedding_endpoint == MOVED_URL


async def test_같은_지식베이스를_동시에_고치면_둘_다_받고_뒤에_온_요청이_이긴다(
    pipeline: Pipeline,
) -> None:
    made = await _make(pipeline)
    first = PausingUnitOfWork(pipeline.unit_of_work, pause_on=1)
    first_task = asyncio.create_task(
        update_knowledge_base(
            first,
            made.id,
            KnowledgeBaseChanges(description="앞", min_score=0.2),
            reranker=WITH_RERANKER,
        )
    )
    await first.paused.wait()
    second_task = asyncio.create_task(
        _update(pipeline, made.id, KnowledgeBaseChanges(description="뒤"))
    )
    await asyncio.sleep(WAIT_SECONDS)
    assert not second_task.done()
    first.release.set()
    await first_task
    second = await second_task

    # 뒤 요청은 앞 요청이 커밋한 값을 읽은 위에 자기 칸만 고친다. 앞 요청이 고친 최소 점수가 남는다.
    assert second.min_score == 0.2, (
        f"뒤 요청이 앞 요청이 고친 최소 점수를 지웠다({second.min_score})"
    )
    assert second.description == "뒤"


def test_보내지_않음_표지는_비운_값_None과_다르다() -> None:
    assert NOT_SENT is not None
    assert KnowledgeBaseChanges().min_score is NOT_SENT
