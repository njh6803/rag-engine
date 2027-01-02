"""검색까지 이어서 보는 사본의 장면(qdrant-search 18, 명세 "Testing Decisions"의 표).

앞 티켓은 같은 장면을 사본과 조각 표만 보고 확인했다. 여기서는 `search_documents`의 답까지 본다.
실제 테스트 PostgreSQL과 Qdrant 위에서 돌고, Qdrant가 멈추거나 거절하는 때는 `FaultySearchCopy`가
만든다. 임베딩 서버만 스텁이다.
"""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes, docx_outline
from tests.support.interleaving import rejecting_embedder_for
from tests.support.pipeline import LEASE_SECONDS
from tests.support.reindex import current_version, index_all_queued, set_chunk_tokens, start
from tests.support.search_copy import Operation

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.app.search import SearchDeps, SearchRequest, SearchResults, search_documents
from rag_engine.domain.errors import CopyFailureReason, ErrorCode, RequestError
from rag_engine.domain.identifiers import new_id
from rag_engine.worker.processing import run_once

NAME = "규정.docx"
OLD_TEXT = "연차휴가는 입사 일 년 뒤부터 발생한다."
NEW_TEXT = "출장비는 영수증을 낸 뒤에 지급한다."
UNREACHABLE = "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다"
REFUSED = "검색에 쓰는 Qdrant가 요청을 거절해 검색하지 못했다"
PREPARING = "검색을 준비하는 중이다. 검색 사본을 다 채우면 검색된다"


async def _search(
    world: CopyWorld,
    query: str = "연차휴가",
    *,
    top_k: int = 5,
    knowledge_base: UUID | None = None,
    candidates: int = 50,
) -> SearchResults:
    pipeline = world.pipeline
    deps = SearchDeps(
        unit_of_work=pipeline.unit_of_work,
        embedder_for=lambda version: pipeline.pool(version),
        reranker_for=lambda _knowledge_base: None,
        tokenize_keywords=tokenize_keywords,
        search_copy=world.faulty,
        candidates=candidates,
        max_top_k=100,
        timeout_seconds=30.0,
    )
    return await search_documents(
        deps,
        SearchRequest(
            query=query,
            top_k=top_k,
            knowledge_base=knowledge_base,
            allowed_knowledge_base_ids=(),
        ),
    )


async def _documents_found(world: CopyWorld, query: str = "연차휴가") -> set[UUID]:
    return {hit.document_id for hit in (await _search(world, query, top_k=100)).hits}


async def _texts_found(world: CopyWorld, query: str = "연차휴가", top_k: int = 100) -> list[str]:
    return [hit.text for hit in (await _search(world, query, top_k=top_k)).hits]


async def _refusal(world: CopyWorld, *, knowledge_base: UUID | None = None) -> str:
    with pytest.raises(RequestError) as caught:
        await _search(world, knowledge_base=knowledge_base)
    assert caught.value.code is ErrorCode.SEARCH_UNAVAILABLE
    return str(caught.value)


async def _add(world: CopyWorld, text: str = OLD_TEXT, name: str = NAME) -> UUID:
    result = await world.pipeline.ingest(docx_bytes(name, text), name)
    await world.work()
    return result.document_id


async def test_넣은_문서는_작업이_끝나면_바로_검색된다(copy_world: CopyWorld) -> None:
    await copy_world.drain()

    document = await _add(copy_world)

    found = await _search(copy_world)
    assert [hit.document_id for hit in found.hits] == [document]
    assert OLD_TEXT in found.hits[0].text


async def test_고치는_동안에도_검색은_조각_표의_내용으로만_가득_답한다(
    copy_world: CopyWorld,
) -> None:
    """조각이 60개인 문서를 고친다. 새 조각을 사본에 넣은 때에는 옛 조각이, 조각 표를 바꾼 뒤 옛
    조각을 지우기 전에는 새 조각이 검색된다. 사본에 함께 남은 반대쪽 조각은 결과에 섞이지 않는다."""
    await copy_world.drain()
    document = await _add(copy_world)
    await copy_world.fill_chunks(document, 60)
    await copy_world.drain()
    seen: dict[str, list[str]] = {}

    async def while_copy_has_new() -> None:
        seen["before_swap"] = await _texts_found(copy_world, top_k=50)

    async def while_table_is_new() -> None:
        seen["before_delete"] = await _texts_found(copy_world, top_k=50)

    copy_world.faulty.after(Operation.UPSERT_CHUNKS, while_copy_has_new)
    copy_world.faulty.before(Operation.DELETE_OTHER_CHUNKS, while_table_is_new)
    await copy_world.pipeline.ingest(docx_bytes(NAME, NEW_TEXT), NAME)

    await copy_world.work()

    assert len(seen["before_swap"]) == 50
    assert all(OLD_TEXT in text for text in seen["before_swap"])
    assert len(seen["before_delete"]) == 1
    assert NEW_TEXT in seen["before_delete"][0]
    assert await _texts_found(copy_world) == seen["before_delete"]


async def _set_vector_to_query(world: CopyWorld, document_id: UUID, query: str) -> None:
    """그 문서의 조각 벡터를 질의의 벡터로 바꿔 벡터 순위의 맨 앞에 세운다."""
    (vector,) = await world.pipeline.pool(world.pipeline.version).embed([query])
    async with world.pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE chunks SET embedding = CAST(:vector AS vector)"
                " WHERE document_id = :document"
            ),
            {"vector": "[" + ",".join(map(repr, vector)) + "]", "document": document_id},
        )


async def test_결과는_후보_수를_넘지_않는다(copy_world: CopyWorld) -> None:
    """벡터와 낱말의 후보를 합치면 후보 수보다 많아질 수 있다. 검색은 합친 순위의 앞에서 후보
    수만큼만 낸다. 벡터로만 가장 가까운 문서와 낱말로만 걸리는 문서를 만들고 후보 수를 하나로
    둔다."""
    by_vector = await copy_world.index("출장.docx", NEW_TEXT)
    await copy_world.index(NAME)
    await _set_vector_to_query(copy_world, by_vector, "연차휴가")
    await copy_world.drain()

    found = await _search(copy_world, top_k=100, candidates=1)

    assert len(found.hits) == 1, f"후보 수는 1인데 {len(found.hits)}개가 나왔다"


async def test_닿지_않는_동안_고친_문서는_반영할_때까지_옛_내용도_새_내용도_나오지_않는다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    changed = await _add(copy_world)
    other = await _add(copy_world, "경조사 휴가는 닷새다.", "휴가.docx")
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    await copy_world.pipeline.ingest(docx_bytes(NAME, NEW_TEXT), NAME)
    await copy_world.work()
    assert await _refusal(copy_world) == UNREACHABLE
    copy_world.faulty.recover()

    before = await _documents_found(copy_world)
    await copy_world.drain()

    assert before == {other}
    assert await _documents_found(copy_world) == {changed, other}
    assert any(NEW_TEXT in text for text in await _texts_found(copy_world))


async def test_채우는_동안은_준비하는_중이고_다_채우면_검색된다(copy_world: CopyWorld) -> None:
    document = await copy_world.index(NAME)

    preparing = await _refusal(copy_world)
    embeddings = copy_world.pipeline.stub.count("/v1/embeddings")
    await copy_world.drain()

    assert preparing == PREPARING
    # 검색의 질의를 임베딩하는 호출은 검색이 하고, 채우기는 임베딩 서버를 부르지 않는다.
    assert copy_world.pipeline.stub.count("/v1/embeddings") == embeddings
    assert await _documents_found(copy_world) == {document}


@pytest.mark.parametrize(
    ("reason", "operations", "message"),
    [
        (CopyFailureReason.UNREACHABLE, (), UNREACHABLE),
        (CopyFailureReason.BAD_KEY, (), REFUSED),
        (CopyFailureReason.NO_SPACE, (Operation.UPSERT_CHUNKS,), REFUSED),
        (CopyFailureReason.REJECTED, (Operation.CREATE_COLLECTION,), REFUSED),
    ],
    ids=["닿지_못함", "키가_다름", "자리가_없음", "그_밖의_거절"],
)
async def test_채우지_못하는_까닭이_있으면_기다리면_된다고_답하지_않는다(
    copy_world: CopyWorld,
    reason: CopyFailureReason,
    operations: tuple[Operation, ...],
    message: str,
) -> None:
    await copy_world.index(NAME)
    # 일을 적지 않으면 Qdrant에 하는 일 모두가 실패한다.
    copy_world.faulty.fail(reason, *operations)
    await copy_world.drain()

    assert await _refusal(copy_world) == message


async def test_조각이_없는_지식베이스는_사본을_채우기_전에도_빈_결과다(
    copy_world: CopyWorld,
) -> None:
    found = await _search(copy_world)

    assert found.hits == ()


async def test_먼저_다_채운_지식베이스는_다른_쪽이_덜_찼어도_검색에_답한다(
    copy_world: CopyWorld,
) -> None:
    pipeline = copy_world.pipeline
    other_group = await pipeline.add_group("총무")
    other, _ = await pipeline.add_knowledge_base("총무", other_group)
    ours = await copy_world.index(NAME)
    result = await pipeline.ingest(
        docx_bytes("휴가.docx", OLD_TEXT), "휴가.docx", group=other_group.id
    )
    await copy_world.work_without_copy()
    copy_world.faulty.fail_document(result.document_id, CopyFailureReason.REJECTED)

    await copy_world.drain()

    assert await _documents_found(copy_world) == {ours}
    assert await _refusal(copy_world, knowledge_base=other.id) == REFUSED


async def test_전환과_정리가_끝난_뒤에_물으면_새_버전으로_답한다(copy_world: CopyWorld) -> None:
    pipeline = copy_world.pipeline
    await copy_world.drain()
    document = await _add(copy_world)
    old = await current_version(pipeline)

    async def switch() -> None:
        await set_chunk_tokens(pipeline)
        await start(pipeline)
        await index_all_queued(pipeline)
        await copy_world.drain()
        await copy_world.work()
        assert (await current_version(pipeline)).id != old.id

    copy_world.faulty.before(Operation.SEARCH_CANDIDATES, switch)

    found = await _search(copy_world)

    assert [hit.document_id for hit in found.hits] == [document]
    assert found.hits[0].chunk_id in await copy_world.stored(await current_version(pipeline))


async def _chunk_ids_found(world: CopyWorld) -> list[UUID]:
    return [hit.chunk_id for hit in (await _search(world)).hits]


async def test_이미_맞아_건너뛴_버전에서는_앞의_조각이_계속_검색된다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    document = await _add(copy_world)
    before = await _chunk_ids_found(copy_world)
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        await transaction.jobs.enqueue(document, new_id(), copy_world.pipeline.clock[0])

    await copy_world.work()

    assert await _chunk_ids_found(copy_world) == before


async def test_다시_수집이_실패해_조각이_남은_버전에서는_앞의_조각이_계속_검색된다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    document = await _add(copy_world)
    before = await _chunk_ids_found(copy_world)
    # 파서의 버전이 바뀐 것처럼 저장해 둔 파싱 결과를 버리게 해 이미 맞는 버전이 아니게 한다.
    async with copy_world.pipeline.unit_of_work.begin() as transaction:
        content = await transaction.documents.get_content(document)
        assert content is not None
        await transaction.documents.save_content(
            replace(content, parser_library_version="older-library")
        )
        await transaction.jobs.enqueue(document, new_id(), copy_world.pipeline.clock[0])
    deps = copy_world.pipeline.deps(
        embedder_for=rejecting_embedder_for(
            copy_world.pipeline.pool,
            {copy_world.pipeline.version.id},
            ErrorCode.EMBEDDING_REJECTED,
        )
    )

    await run_once(deps, worker_id="worker-copy", lease_seconds=LEASE_SECONDS)
    await copy_world.drain()

    assert await _chunk_ids_found(copy_world) == before


async def test_나눠_보내다_거절당한_문서는_채우는_동안_검색에_나오지_않는다(
    copy_world: CopyWorld,
) -> None:
    large = await copy_world.index("많음.docx")
    await copy_world.fill_chunks(large, 201)
    other = await copy_world.index(NAME)
    # 200개씩 보내므로 둘째 요청(남은 하나)만 거절당한다.
    copy_world.faulty.fail_document(large, CopyFailureReason.INVALID, after=1)

    await copy_world.drain()

    assert await _documents_found(copy_world) == {other}


def _sections(count: int) -> bytes:
    """제목마다 조각 하나가 되는 DOCX. 조각이 200개를 넘으면 사본에 두 번에 나눠 보낸다."""
    entries: list[str | tuple[int, str]] = []
    for number in range(count):
        entries.extend(((1, f"제{number}조"), NEW_TEXT))
    return docx_outline(*entries)


async def test_색인_작업의_나눠_보내기가_거절당하면_조각_표를_바꾸기_전까지_옛_내용이_검색된다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    document = await _add(copy_world)
    old = await copy_world.stored()
    seen: list[list[str]] = []

    async def look() -> None:
        seen.append(await _texts_found(copy_world))

    # 첫 요청(200개)은 들어가고 둘째 요청(남은 조각)만 거절당한다.
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID, after=1)
    copy_world.faulty.after(Operation.DELETE_OTHER_CHUNKS, look)
    copy_world.faulty.attempts.clear()
    await copy_world.pipeline.ingest(_sections(201), NAME)

    await copy_world.work()

    assert copy_world.faulty.attempts.count(Operation.UPSERT_CHUNKS) == 2
    assert len(await copy_world.expected()) == 201
    # 먼저 들어간 새 조각은 거절당한 뒤에 지웠고, 그때까지는 옛 내용이 검색된다.
    assert seen, "지우기의 뒤에 검색해 보지 못했다"
    assert all(seen), "옛 조각까지 지워져 검색에서 문서가 사라졌다"
    assert all(OLD_TEXT in text for texts in seen for text in texts)
    assert set(await copy_world.stored()) <= set(old)
    assert await _texts_found(copy_world) == []


async def test_모든_문서의_값이_거절당해_채우지_못한_지식베이스의_검색은_오류다(
    copy_world: CopyWorld,
) -> None:
    document = await copy_world.index(NAME)
    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID)

    await copy_world.drain()

    assert await _refusal(copy_world) == REFUSED


async def _forget(world: CopyWorld) -> None:
    await world.forget_fill()


async def _change_format(world: CopyWorld) -> None:
    async with world.pipeline.engine.begin() as connection:
        await connection.execute(sa.text("UPDATE search_copies SET format_version = 0"))


async def _delete_collection(world: CopyWorld) -> None:
    state = await world.state()
    assert state is not None
    await world.qdrant.delete_collection(state.copy_id)


@pytest.mark.parametrize(
    "break_copy",
    [_forget, _change_format, _delete_collection],
    ids=["줄이_없음", "형식_버전이_다름", "컬렉션이_없음"],
)
async def test_채우기를_새로_시작해야_하는_때에는_다_채울_때까지_결과를_내지_않는다(
    copy_world: CopyWorld, break_copy: Callable[[CopyWorld], Awaitable[None]]
) -> None:
    await copy_world.drain()
    document = await _add(copy_world)
    await break_copy(copy_world)

    broken = await _refusal(copy_world)
    await copy_world.drain()

    assert broken == PREPARING
    assert await _documents_found(copy_world) == {document}


async def test_넣기가_컬렉션이_없다고_답해_새로_채우는_동안에도_결과를_내지_않는다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    await _add(copy_world)
    seen: list[str] = []

    async def look() -> None:
        seen.append(await _refusal(copy_world))

    copy_world.faulty.fail(CopyFailureReason.MISSING, Operation.UPSERT_CHUNKS)
    await copy_world.pipeline.ingest(docx_bytes(NAME, NEW_TEXT), NAME)
    await copy_world.work()
    copy_world.faulty.recover()
    copy_world.faulty.before(Operation.UPSERT_CHUNKS, look)

    await copy_world.drain()

    assert seen == [PREPARING]
    assert any(NEW_TEXT in text for text in await _texts_found(copy_world))
