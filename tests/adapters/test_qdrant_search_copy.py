"""Qdrant 검색 사본 어댑터(qdrant-search 티켓 08, 명세 "검색 사본의 모양과 이름", "따르는 것과
범위").

시험용 Qdrant(`RAG_TEST_QDRANT_URL`)에 붙어 본다. 시험용 Qdrant에서 내기 어려운 답(디스크에 자리
없음, 403, 413, 503, JSON이 아닌 답, 마치지 않은 답, 다른 주소로 가라는 답)은 로컬 스텁이 지어낸다.
"""

import asyncio
import hashlib
import json
import logging
import traceback
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import BaseModel
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.local_services import (
    Seen,
    answering,
    free_port,
    keeping_alive,
    replying,
    serve,
    silent,
    trickling,
)
from tests.support.search_copy import FaultySearchCopy, Operation, drop_own_collections

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.domain.entities import CandidateScan, SearchFilter
from rag_engine.domain.errors import CopyFailureReason, RequestError, SearchCopyError
from rag_engine.domain.ports import SearchCopy
from rag_engine.domain.search_copy import (
    SEARCH_COPY_FORMAT_VERSION,
    CopyChunk,
    CopyQuery,
)

type MakeCopy = Callable[..., QdrantSearchCopy]

NOW = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
DIMENSIONS = 4
LIMIT = 10.0
COMPLETED = '{"result":{"operation_id":1,"status":"completed"},"status":"ok"}'
# 2026-12-27에 디스크를 다 채운 Qdrant 1.20.0이 넣기에 낸 답이다
# (`.scratch/qdrant-search/probes/refusals/refusals_out.txt`).
NO_SPACE_ANSWER = (
    '{"status":{"error":"Service internal error: No space left on device: WAL buffer size exceeds'
    ' available disk space"},"time":0.012991222}'
)


def _chunk(
    *,
    vector: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0),
    words: dict[str, int] | None = None,
    document: UUID | None = None,
    group: UUID | None = None,
    updated_at: datetime = NOW,
) -> CopyChunk:
    return CopyChunk(
        chunk_id=uuid4(),
        document_id=document or uuid4(),
        group_id=group or uuid4(),
        updated_at=updated_at,
        vector=vector,
        words={"휴가": 1} if words is None else words,
    )


def _query(
    *,
    vector: tuple[float, ...] = (1.0, 0.0, 0.0, 0.0),
    words: tuple[str, ...] = (),
    scan: CandidateScan = CandidateScan.INDEX,
    search_filter: SearchFilter | None = None,
    candidates: int = 10,
) -> CopyQuery:
    return CopyQuery(
        vector=vector,
        words=words,
        candidates=candidates,
        scan=scan,
        filter=search_filter or SearchFilter(),
    )


async def _new_collection(copy: QdrantSearchCopy) -> UUID:
    copy_id = uuid4()
    await copy.create_collection(copy_id, DIMENSIONS)
    return copy_id


def _name(database_name: str, copy_id: UUID) -> str:
    prefix = hashlib.sha256(database_name.encode()).hexdigest()[:8]
    return f"rag_{prefix}_{copy_id.hex}"


def _raw(url: str, api_key: str) -> httpx.AsyncClient:
    """어댑터를 거치지 않고 Qdrant의 상태를 보는 클라이언트."""
    return httpx.AsyncClient(base_url=url, headers={"api-key": api_key}, trust_env=False)


class _Vectors(BaseModel):
    size: int
    distance: str


class _Sparse(BaseModel):
    modifier: str | None = None


class _Params(BaseModel):
    vectors: dict[str, _Vectors]
    sparse_vectors: dict[str, _Sparse]


class _Config(BaseModel):
    params: _Params


class _Index(BaseModel):
    data_type: str


class _Info(BaseModel):
    config: _Config
    payload_schema: dict[str, _Index]


class _InfoAnswer(BaseModel):
    result: _Info


class _Words(BaseModel):
    indices: list[int]
    values: list[float]


class _Vector(BaseModel):
    words: _Words


class _Point(BaseModel):
    vector: _Vector


class _PointsAnswer(BaseModel):
    result: list[_Point]


async def _info(url: str, api_key: str, name: str) -> _Info:
    async with _raw(url, api_key) as client:
        response = await client.get(f"/collections/{name}")
    return _InfoAnswer.model_validate_json(response.content).result


async def _stored_words(url: str, api_key: str, name: str, chunk_id: UUID) -> _Words:
    async with _raw(url, api_key) as client:
        response = await client.post(
            f"/collections/{name}/points",
            json={"ids": [str(chunk_id)], "with_vector": True},
        )
    (point,) = _PointsAnswer.model_validate_json(response.content).result
    return point.vector.words


def _sent(seen: Seen) -> list[tuple[str, str]]:
    """스텁이 받은 요청마다 (메서드와 경로, 본문)."""
    requests: list[tuple[str, str]] = []
    for raw in seen.requests:
        head, _, body = raw.partition(b"\r\n\r\n")
        line = head.split(b"\r\n", 1)[0].decode()
        requests.append((line.removesuffix(" HTTP/1.1"), body.decode()))
    return requests


async def _ids(copy: QdrantSearchCopy, copy_id: UUID) -> set[UUID]:
    return {values.chunk_id async for values in copy.chunk_values(copy_id)}


async def test_컬렉션_이름은_데이터베이스_앞머리와_사본의_UUID다(
    make_search_copy: MakeCopy, qdrant_url: str, qdrant_api_key: str
) -> None:
    database_name = f"rag_test_{uuid4().hex}"
    copy = make_search_copy(database_name)

    copy_id = await _new_collection(copy)

    async with _raw(qdrant_url, qdrant_api_key) as client:
        response = await client.get(f"/collections/{_name(database_name, copy_id)}")
    assert response.status_code == 200


async def test_만든_컬렉션은_벡터와_낱말_칸과_찾기_색인_셋을_가진다(
    make_search_copy: MakeCopy, qdrant_url: str, qdrant_api_key: str
) -> None:
    database_name = f"rag_test_{uuid4().hex}"
    copy_id = await _new_collection(make_search_copy(database_name))

    info = await _info(qdrant_url, qdrant_api_key, _name(database_name, copy_id))

    dense = info.config.params.vectors["dense"]
    assert (dense.size, dense.distance) == (DIMENSIONS, "Cosine")
    assert info.config.params.sparse_vectors["words"].modifier == "idf"
    assert {field: index.data_type for field, index in info.payload_schema.items()} == {
        "document": "keyword",
        "group": "keyword",
        "updated_at": "datetime",
    }


async def test_컬렉션만_있고_색인이_없으면_다시_만들_때_색인을_마저_만든다(
    make_search_copy: MakeCopy, qdrant_url: str, qdrant_api_key: str
) -> None:
    database_name = f"rag_test_{uuid4().hex}"
    copy = make_search_copy(database_name)
    copy_id = uuid4()
    name = _name(database_name, copy_id)
    async with _raw(qdrant_url, qdrant_api_key) as client:
        await client.put(
            f"/collections/{name}",
            json={
                "vectors": {"dense": {"size": DIMENSIONS, "distance": "Cosine"}},
                "sparse_vectors": {"words": {"modifier": "idf"}},
            },
        )

    await copy.create_collection(copy_id, DIMENSIONS)

    info = await _info(qdrant_url, qdrant_api_key, name)
    assert set(info.payload_schema) == {"document", "group", "updated_at"}


async def test_다_만든_컬렉션을_다시_만들면_넣은_조각이_그대로_남는다(
    make_search_copy: MakeCopy,
) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    chunk = _chunk()
    await copy.upsert_chunks(copy_id, [chunk])

    await copy.create_collection(copy_id, DIMENSIONS)

    assert await _ids(copy, copy_id) == {chunk.chunk_id}


async def test_지운_컬렉션은_목록에서_빠지고_없는_것을_지워도_된다(
    make_search_copy: MakeCopy,
) -> None:
    copy = make_search_copy()
    kept = await _new_collection(copy)
    gone = await _new_collection(copy)

    await copy.delete_collection(gone)
    await copy.delete_collection(gone)

    assert await copy.list_collections() == frozenset({kept})


async def test_시험_둘이_나란히_돌아도_제_앞머리의_컬렉션만_지운다(
    make_search_copy: MakeCopy,
) -> None:
    first = make_search_copy()
    second = make_search_copy()
    first_copy = await _new_collection(first)
    second_copy = await _new_collection(second)
    assert await first.list_collections() == frozenset({first_copy})

    await drop_own_collections(first)

    assert await first.list_collections() == frozenset()
    assert await second.list_collections() == frozenset({second_copy})


async def test_넣은_조각을_벡터와_낱말로_찾는다(make_search_copy: MakeCopy) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    near = _chunk(vector=(1.0, 0.0, 0.0, 0.0), words={"규정": 1})
    far = _chunk(vector=(0.0, 1.0, 0.0, 0.0), words={"휴가": 1})
    await copy.upsert_chunks(copy_id, [near, far])

    found = await copy.search_candidates(copy_id, _query(words=("휴가",)), limit_seconds=LIMIT)

    assert [hit.chunk_id for hit in found.by_vector] == [near.chunk_id, far.chunk_id]
    assert found.by_vector[0].score == pytest.approx(1.0)
    assert [hit.chunk_id for hit in found.by_words] == [far.chunk_id]
    assert found.by_words[0].score > 0


async def test_후보는_달라고_한_수까지만_받는다(make_search_copy: MakeCopy) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    await copy.upsert_chunks(copy_id, [_chunk() for _ in range(3)])

    found = await copy.search_candidates(
        copy_id, _query(words=("휴가",), candidates=2), limit_seconds=LIMIT
    )

    assert (len(found.by_vector), len(found.by_words)) == (2, 2)


async def test_그룹과_갱신일의_조건에_맞는_조각만_찾는다(make_search_copy: MakeCopy) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    group = uuid4()
    early = _chunk(group=group, updated_at=NOW - timedelta(days=1))
    start = _chunk(group=group, updated_at=NOW)
    end = _chunk(group=group, updated_at=NOW + timedelta(days=1))
    other_group = _chunk(updated_at=NOW)
    await copy.upsert_chunks(copy_id, [early, start, end, other_group])
    condition = SearchFilter(
        group_ids=(group,), updated_after=NOW, updated_before=NOW + timedelta(days=1)
    )

    found = await copy.search_candidates(
        copy_id, _query(words=("휴가",), search_filter=condition), limit_seconds=LIMIT
    )

    # 시작은 넣고 끝은 뺀다.
    assert [hit.chunk_id for hit in found.by_vector] == [start.chunk_id]
    assert [hit.chunk_id for hit in found.by_words] == [start.chunk_id]


async def test_든_그룹이_없는_조건은_묻지_않고_빈_후보를_낸다() -> None:
    async with serve(answering("500 Internal Server Error")) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_empty")
        found = await copy.search_candidates(
            uuid4(), _query(search_filter=SearchFilter(group_ids=())), limit_seconds=LIMIT
        )
        await copy.aclose()

    assert (found.by_vector, found.by_words) == ((), ())
    assert seen.requests == []


@pytest.mark.parametrize("scan", [CandidateScan.INDEX, CandidateScan.EXACT])
async def test_벡터와_낱말을_요청_하나로_묻고_정확_탐색인지를_싣는다(scan: CandidateScan) -> None:
    answer = '{"result":[{"points":[]},{"points":[]}],"status":"ok"}'
    async with serve(replying(200, answer)) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_scan")
        await copy.search_candidates(
            uuid4(), _query(words=("휴가", "휴가"), scan=scan), limit_seconds=LIMIT
        )
        await copy.aclose()

    ((line, body),) = _sent(seen)
    assert line.endswith("/points/query/batch")
    exact = "true" if scan is CandidateScan.EXACT else "false"
    assert f'"params":{{"exact":{exact}}}' in body
    # 되풀이된 낱말은 한 번만, 값 1로 묻는다.
    assert '"query":{"indices":[821478093],"values":[1.0]}' in body


@pytest.mark.parametrize(
    ("search_filter", "scan", "params"),
    [
        (
            SearchFilter(group_ids=(UUID(int=1),)),
            CandidateScan.INDEX,
            '{"exact":false,"acorn":{"enable":true,"max_selectivity":1.0}}',
        ),
        (
            SearchFilter(updated_after=datetime(2026, 1, 1, tzinfo=UTC)),
            CandidateScan.INDEX,
            '{"exact":false,"acorn":{"enable":true,"max_selectivity":1.0}}',
        ),
        # 정확 탐색은 조각을 모두 세므로 켜지 않는다.
        (SearchFilter(group_ids=(UUID(int=1),)), CandidateScan.EXACT, '{"exact":true}'),
        (SearchFilter(), CandidateScan.INDEX, '{"exact":false}'),
    ],
    ids=["그룹_조건", "갱신일_조건", "정확_탐색", "조건_없음"],
)
async def test_거르는_조건이_있는_색인_벡터_검색에만_ACORN을_켠다(
    search_filter: SearchFilter, scan: CandidateScan, params: str
) -> None:
    answer = '{"result":[{"points":[]},{"points":[]}],"status":"ok"}'
    async with serve(replying(200, answer)) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_acorn")
        await copy.search_candidates(
            uuid4(),
            _query(words=("휴가",), scan=scan, search_filter=search_filter),
            limit_seconds=LIMIT,
        )
        await copy.aclose()

    ((_, body),) = _sent(seen)
    searches = json.loads(body)["searches"]
    assert [search.get("params") for search in searches] == [json.loads(params), None]


async def test_낱말이_하나도_없으면_벡터만_묻는다() -> None:
    answer = '{"result":[{"points":[]}],"status":"ok"}'
    async with serve(replying(200, answer)) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_vector")
        found = await copy.search_candidates(uuid4(), _query(), limit_seconds=LIMIT)
        await copy.aclose()

    ((_, body),) = _sent(seen)
    assert '"using":"words"' not in body
    assert '"using":"dense"' in body
    assert found.by_words == ()


# 이 머리는 사본의 모양이 아니라서 형식 버전을 지키는 시험(`_GOLDEN_REQUESTS`)에 더하지 않았다.
# 더하면 머리만 바꿔도 버전을 올려야 한다. 그 시험은 컬렉션을 만들고 조각을 넣는 요청만 보내서,
# 답에 후보나 조각의 목록이 실리는 이 두 요청은 보지도 않는다.
@pytest.mark.parametrize(
    ("operation", "answer"),
    [
        ("search", '{"result":[{"points":[]}],"status":"ok"}'),
        ("read_all", '{"result":{"points":[],"next_page_offset":null},"status":"ok"}'),
    ],
)
async def test_답을_압축하지_말고_달라고_적어_보낸다(operation: str, answer: str) -> None:
    async with serve(replying(200, answer)) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_encoding")
        if operation == "search":
            await copy.search_candidates(uuid4(), _query(), limit_seconds=LIMIT)
        else:
            await _ids(copy, uuid4())
        await copy.aclose()

    (request,) = seen.requests
    head = request.partition(b"\r\n\r\n")[0].decode().lower().split("\r\n")
    assert [line for line in head if line.startswith("accept-encoding:")] == [
        "accept-encoding: identity"
    ]


async def test_낱말이_없는_조각도_넣고_벡터로_찾는다(make_search_copy: MakeCopy) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    chunk = _chunk(words={})

    await copy.upsert_chunks(copy_id, [chunk])

    found = await copy.search_candidates(copy_id, _query(), limit_seconds=LIMIT)
    assert [hit.chunk_id for hit in found.by_vector] == [chunk.chunk_id]


async def test_넣을_조각이_없으면_요청을_보내지_않는다() -> None:
    async with serve(answering("500 Internal Server Error")) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_nothing")
        await copy.upsert_chunks(uuid4(), [])
        await copy.aclose()

    assert seen.requests == []


async def test_남길_조각_말고_그_문서의_조각만_지운다(make_search_copy: MakeCopy) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    document = uuid4()
    old = _chunk(document=document)
    new = _chunk(document=document)
    other = _chunk()
    await copy.upsert_chunks(copy_id, [old, new, other])

    await copy.delete_other_chunks(copy_id, document, [new.chunk_id])

    assert await _ids(copy, copy_id) == {new.chunk_id, other.chunk_id}


async def test_남길_조각이_없으면_그_문서의_조각을_모두_지운다(
    make_search_copy: MakeCopy,
) -> None:
    copy = make_search_copy()
    copy_id = await _new_collection(copy)
    document = uuid4()
    other = _chunk()
    await copy.upsert_chunks(copy_id, [_chunk(document=document), other])

    await copy.delete_other_chunks(copy_id, document, [])

    assert await _ids(copy, copy_id) == {other.chunk_id}


async def test_조각마다의_값을_나눠_읽어_모두_돌려준다(
    qdrant_url: str, qdrant_api_key: str
) -> None:
    copy = QdrantSearchCopy(
        qdrant_url, qdrant_api_key, f"rag_test_{uuid4().hex}", scroll_page_size=2
    )
    chunks = [_chunk(updated_at=NOW + timedelta(minutes=i)) for i in range(5)]
    try:
        copy_id = await _new_collection(copy)
        await copy.upsert_chunks(copy_id, chunks)

        read = [values async for values in copy.chunk_values(copy_id)]
    finally:
        await drop_own_collections(copy)
        await copy.aclose()

    assert [values.chunk_id for values in read] == sorted(chunk.chunk_id for chunk in chunks)
    assert {
        (values.chunk_id, values.document_id, values.group_id, values.updated_at) for values in read
    } == {(c.chunk_id, c.document_id, c.group_id, c.updated_at) for c in chunks}


async def test_번호가_같은_두_낱말의_값이_더해진다(
    make_search_copy: MakeCopy, qdrant_url: str, qdrant_api_key: str
) -> None:
    database_name = f"rag_test_{uuid4().hex}"
    copy = make_search_copy(database_name)
    copy_id = await _new_collection(copy)
    # plumless와 buckeroo는 crc32가 같다.
    chunk = _chunk(words={"plumless": 1, "buckeroo": 1})

    await copy.upsert_chunks(copy_id, [chunk])

    stored = await _stored_words(
        qdrant_url, qdrant_api_key, _name(database_name, copy_id), chunk.chunk_id
    )
    one = 2.2 / (1 + 1.2 * (0.25 + 0.75 * 2 / 176))
    assert stored.indices == [1306201125]
    assert stored.values == pytest.approx([one + one])


async def test_되풀이된_낱말의_값이_BM25의_식과_같다(
    make_search_copy: MakeCopy, qdrant_url: str, qdrant_api_key: str
) -> None:
    database_name = f"rag_test_{uuid4().hex}"
    copy = make_search_copy(database_name)
    copy_id = await _new_collection(copy)
    chunk = _chunk(words={"휴가": 3, "규정": 1})

    await copy.upsert_chunks(copy_id, [chunk])

    stored = await _stored_words(
        qdrant_url, qdrant_api_key, _name(database_name, copy_id), chunk.chunk_id
    )
    norm = 1.2 * (0.25 + 0.75 * 4 / 176)
    assert dict(zip(stored.indices, stored.values, strict=True)) == pytest.approx(
        {821478093: 3 * 2.2 / (3 + norm), 3723944377: 2.2 / (1 + norm)}
    )


_GOLDEN_CHUNK = CopyChunk(
    chunk_id=UUID("00000000-0000-0000-0000-000000000001"),
    document_id=UUID("00000000-0000-0000-0000-000000000002"),
    group_id=UUID("00000000-0000-0000-0000-000000000003"),
    updated_at=NOW,
    vector=(0.5, -0.25, 0.0, 1.0),
    words={"규정": 1, "휴가": 2},
)
_GOLDEN_COPY = UUID("00000000-0000-0000-0000-0000000000aa")
_GOLDEN_NAME = "rag_65670a02_000000000000000000000000000000aa"
# 형식 버전마다 저장해 둔 요청. 모양이 달라지면 `SEARCH_COPY_FORMAT_VERSION`을 올리고 새 줄을
# 더한다. 버전이 같은데 줄을 고치면, 이미 채운 사본이 옛 모양인 채 남는다.
_GOLDEN_REQUESTS = {
    1: [
        (
            f"PUT /collections/{_GOLDEN_NAME}",
            '{"vectors":{"dense":{"size":4,"distance":"Cosine"}},'
            '"sparse_vectors":{"words":{"modifier":"idf"}}}',
        ),
        (
            f"PUT /collections/{_GOLDEN_NAME}/index?wait=true",
            '{"field_name":"document","field_schema":"keyword"}',
        ),
        (
            f"PUT /collections/{_GOLDEN_NAME}/index?wait=true",
            '{"field_name":"group","field_schema":"keyword"}',
        ),
        (
            f"PUT /collections/{_GOLDEN_NAME}/index?wait=true",
            '{"field_name":"updated_at","field_schema":"datetime"}',
        ),
        (
            f"PUT /collections/{_GOLDEN_NAME}/points?wait=true",
            '{"points":[{"id":"00000000-0000-0000-0000-000000000001",'
            '"vector":{"dense":[0.5,-0.25,0.0,1.0],'
            '"words":{"indices":[821478093,3723944377],'
            '"values":[1.9003680981595092,1.6725701943844493]}},'
            '"payload":{"document":"00000000-0000-0000-0000-000000000002",'
            '"group":"00000000-0000-0000-0000-000000000003",'
            '"updated_at":"2026-01-02T03:04:05+00:00"}}]}',
        ),
    ]
}


async def test_사본에_나가는_요청의_모양이_형식_버전과_맞는다() -> None:
    async with serve(replying(200, COMPLETED)) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_golden")
        await copy.create_collection(_GOLDEN_COPY, DIMENSIONS)
        await copy.upsert_chunks(_GOLDEN_COPY, [_GOLDEN_CHUNK])
        await copy.aclose()

    assert _sent(seen) == _GOLDEN_REQUESTS[SEARCH_COPY_FORMAT_VERSION]


async def test_닿고_키가_맞으면_지나간다(make_search_copy: MakeCopy) -> None:
    await make_search_copy().check_access()


async def _failure(copy: QdrantSearchCopy, operation: str) -> SearchCopyError:
    with pytest.raises(SearchCopyError) as caught:
        match operation:
            case "wrong_key" | "refused":
                await copy.check_access()
            case "missing":
                await copy.upsert_chunks(uuid4(), [_chunk()])
            case "wrong_dimensions":
                copy_id = await _new_collection(copy)
                await copy.upsert_chunks(copy_id, [_chunk(vector=(1.0, 0.0))])
            case _:
                # Qdrant 1.20.0은 크기 0에는 400, 상한(65536)을 넘긴 크기에는 422를 낸다.
                await copy.create_collection(uuid4(), 65537)
    return caught.value


@pytest.mark.parametrize(
    ("operation", "reason", "status"),
    [
        ("wrong_dimensions", CopyFailureReason.INVALID, 400),
        ("wrong_key", CopyFailureReason.BAD_KEY, 401),
        ("missing", CopyFailureReason.MISSING, 404),
        ("too_many_dimensions", CopyFailureReason.INVALID, 422),
        ("refused", CopyFailureReason.UNREACHABLE, None),
    ],
)
async def test_진짜_Qdrant의_답을_까닭으로_가른다(
    make_search_copy: MakeCopy,
    qdrant_url: str,
    operation: str,
    reason: CopyFailureReason,
    status: int | None,
) -> None:
    if operation == "wrong_key":
        copy = QdrantSearchCopy(qdrant_url, "wrong-key", "rag_test_wrong_key")
    elif operation == "refused":
        copy = QdrantSearchCopy(f"http://127.0.0.1:{free_port()}", "key", "rag_test_refused")
    else:
        copy = make_search_copy()

    error = await _failure(copy, operation)

    assert (error.reason, error.status) == (reason, status)


@pytest.mark.parametrize(
    ("status", "body", "reason"),
    [
        (500, NO_SPACE_ANSWER, CopyFailureReason.NO_SPACE),
        (500, '{"status":{"error":"Service internal error"}}', CopyFailureReason.REJECTED),
        (403, '{"status":{"error":"forbidden"}}', CopyFailureReason.BAD_KEY),
        (413, '{"status":{"error":"too large"}}', CopyFailureReason.INVALID),
        (503, "", CopyFailureReason.REJECTED),
        (200, "<html>not qdrant</html>", CopyFailureReason.REJECTED),
    ],
)
async def test_진짜로_받기_어려운_답은_지어낸_답으로_가른다(
    status: int, body: str, reason: CopyFailureReason
) -> None:
    async with serve(replying(status, body)) as (port, _):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_stub")
        with pytest.raises(SearchCopyError) as caught:
            await copy.upsert_chunks(uuid4(), [_chunk()])
        await copy.aclose()

    assert (caught.value.reason, caught.value.status) == (reason, status)


@pytest.mark.parametrize("operation", ["upsert", "delete", "index"])
@pytest.mark.parametrize("state", ["acknowledged", "wait_timeout"])
async def test_마쳤다는_답이_아니면_닿지_못함이다(operation: str, state: str) -> None:
    answer = f'{{"result":{{"operation_id":1,"status":"{state}"}},"status":"ok"}}'
    async with serve(replying(200, answer)) as (port, _):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_ack")
        with pytest.raises(SearchCopyError) as caught:
            match operation:
                case "upsert":
                    await copy.upsert_chunks(uuid4(), [_chunk()])
                case "delete":
                    await copy.delete_other_chunks(uuid4(), uuid4(), [])
                case _:
                    await copy.create_collection(uuid4(), DIMENSIONS)
        await copy.aclose()

    assert caught.value.reason is CopyFailureReason.UNREACHABLE


async def test_다른_주소로_가라는_답은_따르지_않고_거절로_본다() -> None:
    async with serve(answering("200 OK")) as (elsewhere, followed):
        moved = f"Location: http://127.0.0.1:{elsewhere}/collections\r\n"
        async with serve(answering("307 Temporary Redirect", moved)) as (port, _):
            copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_moved")
            with pytest.raises(SearchCopyError) as caught:
                await copy.check_access()
            await copy.aclose()

    assert (caught.value.reason, caught.value.status) == (CopyFailureReason.REJECTED, 307)
    assert followed.requests == []


async def test_정한_시간_안에_답이_없으면_닿지_못함이다() -> None:
    async with serve(silent) as (port, _):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_silent")
        with pytest.raises(SearchCopyError) as caught:
            await copy.search_candidates(uuid4(), _query(), limit_seconds=0.3)
        await copy.aclose()

    assert (caught.value.reason, caught.value.status) == (CopyFailureReason.UNREACHABLE, None)


async def test_답이_조금씩_와도_정한_시간은_요청_전체에_건다() -> None:
    # 본문 43바이트가 0.1초마다 하나씩 와서 다 받는 데 4초 넘게 걸린다. 닿는지 묻는 시간은 1초다.
    answer = '{"result":{"collections":[]},"status":"ok"}'
    async with serve(trickling(answer, seconds_per_byte=0.1)) as (port, _):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_trickle")
        with pytest.raises(SearchCopyError) as caught:
            await copy.check_access()
        await copy.aclose()

    assert (caught.value.reason, caught.value.status) == (CopyFailureReason.UNREACHABLE, None)


async def test_Qdrant가_연결을_닫을_만큼_쉰_뒤의_요청도_실패하지_않는다() -> None:
    # Qdrant 1.20.0은 쉬는 연결을 설정값 5초 뒤에 닫고, 잰 값은 4.50~5.00초다
    # (`.scratch/qdrant-search/probes/idle-connection-reuse/server_idle_close_out.txt`). 스텁은
    # 4초를 넘게 쉰 연결의 요청을 끊어, 닫히는 소식이 늦게 닿는 순간을 늘 일어나게 한다. 4.5초를
    # 쉬는 것은 httpx의 기본 간직 시간(5초)보다 짧아 그 값이면 연결을 다시 쓰기 때문이다.
    answer = '{"result":{"collections":[]},"status":"ok"}'

    def hangs_up(_number: int, idle: float) -> bool:
        return idle >= 4.0

    async with serve(keeping_alive(answer, hangs_up=hangs_up)) as (port, seen):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_idle")
        try:
            await copy.list_collections()
            await asyncio.sleep(4.5)
            await copy.list_collections()
        finally:
            await copy.aclose()

    assert len(seen.requests) == 2


async def test_닿지_못한_요청은_예외의_종류_이름만_로그에_남긴다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async with serve(keeping_alive("{}", hangs_up=lambda _number, _idle: True)) as (port, _):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", _SECRET_KEY, "rag_test_logged")
        with pytest.raises(SearchCopyError):
            await copy.check_access()
        await copy.aclose()

    (record,) = [record for record in caplog.records if record.name == "rag_engine.adapters.qdrant"]
    assert record.getMessage() == "search_copy_request_failed"
    assert record.__dict__["event_fields"] == {"error_type": "RemoteProtocolError"}
    assert record.levelno == logging.WARNING
    assert record.exc_info is None


async def test_같은_종류의_실패가_이어지면_한_번만_남기고_답을_받은_뒤에는_다시_남긴다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # 작업자는 Qdrant에 닿을 때까지 5초마다 다시 묻는다. 셋째 요청만 답하고 나머지는 끊는다.
    answer = '{"result":{"collections":[]},"status":"ok"}'
    async with serve(keeping_alive(answer, hangs_up=lambda number, _idle: number != 3)) as (
        port,
        seen,
    ):
        copy = QdrantSearchCopy(f"http://127.0.0.1:{port}", "key", "rag_test_repeated")
        for _ in range(2):
            with pytest.raises(SearchCopyError):
                await copy.list_collections()
        await copy.list_collections()
        with pytest.raises(SearchCopyError):
            await copy.list_collections()
        await copy.aclose()

    assert len(seen.requests) == 4
    logged = [record for record in caplog.records if record.name == "rag_engine.adapters.qdrant"]
    assert [record.getMessage() for record in logged] == ["search_copy_request_failed"] * 2


_SECRET_KEY = "SECRET-API-KEY-SENTINEL"
_SECRET_WORD = "비밀낱말"
_SECRET_VALUE = 0.123456789
_SECRET_DETAIL = "QDRANT-DETAIL-SENTINEL"


def _everything_said(error: BaseException) -> str:
    return "".join([str(error), repr(error), *traceback.format_exception(error)])


async def test_로그와_예외에_비밀_키와_질의와_벡터와_Qdrant의_글이_없다(
    make_search_copy: MakeCopy,
    qdrant_url: str,
    qdrant_api_key: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    copy = make_search_copy()
    vector = (_SECRET_VALUE, 0.0, 0.0, 1.0)
    chunk = _chunk(vector=vector, words={_SECRET_WORD: 2})
    query = _query(vector=vector, words=(_SECRET_WORD,))
    errors: list[str] = []

    copy_id = await _new_collection(copy)
    await copy.upsert_chunks(copy_id, [chunk])
    await copy.search_candidates(copy_id, query, limit_seconds=LIMIT)
    await _ids(copy, copy_id)
    await copy.delete_other_chunks(copy_id, chunk.document_id, [])
    await copy.check_access()
    await copy.delete_collection(copy_id)
    wrong_key = QdrantSearchCopy(qdrant_url, _SECRET_KEY, "rag_test_secret")
    refused = QdrantSearchCopy(f"http://127.0.0.1:{free_port()}", _SECRET_KEY, "rag_test_secret")
    failures = [
        wrong_key.upsert_chunks(uuid4(), [chunk]),
        refused.upsert_chunks(uuid4(), [chunk]),
        copy.search_candidates(uuid4(), query, limit_seconds=LIMIT),
    ]
    other = await _new_collection(copy)
    failures.append(copy.upsert_chunks(other, [_chunk(vector=(_SECRET_VALUE,))]))
    for failing in failures:
        with pytest.raises(SearchCopyError) as caught:
            await failing
        errors.append(_everything_said(caught.value))
    body = f'{{"status":{{"error":"No space left on device {_SECRET_DETAIL}"}}}}'
    for status, reason in (
        (500, CopyFailureReason.NO_SPACE),
        (400, CopyFailureReason.INVALID),
        (503, CopyFailureReason.REJECTED),
    ):
        async with serve(replying(status, body)) as (port, _):
            stubbed = QdrantSearchCopy(f"http://127.0.0.1:{port}", _SECRET_KEY, "rag_test_secret")
            with pytest.raises(SearchCopyError) as caught:
                await stubbed.upsert_chunks(uuid4(), [chunk])
            assert caught.value.reason is reason
            errors.append(_everything_said(caught.value))
            await stubbed.aclose()
    await wrong_key.aclose()
    await refused.aclose()

    said = caplog.text + "".join(errors)
    for secret in (
        _SECRET_KEY,
        qdrant_api_key,
        _SECRET_WORD,
        "3387690224",  # 비밀 낱말의 번호
        str(_SECRET_VALUE),
        _SECRET_DETAIL,
        "No space left",
        "Invalid API key",
        "doesn't exist",
        "Vector dimension",
    ):
        assert secret not in said, secret
    assert "HTTP Request:" not in caplog.text

    # 같은 잡기 장치가 어댑터 밖의 요청 줄은 잡는다. 위의 "없다"가 빈 잡기가 아니다.
    async with serve(answering("200 OK")) as (port, _), httpx.AsyncClient(trust_env=False) as plain:
        await plain.get(f"http://127.0.0.1:{port}/")
    assert "HTTP Request:" in caplog.text


async def test_대역은_정한_일만_정한_까닭으로_실패하고_거두면_진짜를_부른다(
    make_search_copy: MakeCopy,
) -> None:
    faulty = FaultySearchCopy(make_search_copy())
    copy_id = uuid4()
    faulty.fail(CopyFailureReason.NO_SPACE, Operation.UPSERT_CHUNKS)
    await faulty.create_collection(copy_id, DIMENSIONS)

    with pytest.raises(SearchCopyError) as caught:
        await faulty.upsert_chunks(copy_id, [_chunk()])
    faulty.recover()
    await faulty.upsert_chunks(copy_id, [_chunk()])

    assert caught.value.reason is CopyFailureReason.NO_SPACE
    assert len([values async for values in faulty.chunk_values(copy_id)]) == 1


async def test_대역은_일을_안_적으면_모든_일이_실패한다(make_search_copy: MakeCopy) -> None:
    faulty = FaultySearchCopy(make_search_copy())
    faulty.fail(CopyFailureReason.UNREACHABLE)

    with pytest.raises(SearchCopyError) as checking:
        await faulty.check_access()
    with pytest.raises(SearchCopyError) as listing:
        await faulty.list_collections()

    reasons = (checking.value.reason, listing.value.reason)
    assert reasons == (CopyFailureReason.UNREACHABLE, CopyFailureReason.UNREACHABLE)


async def test_대역은_요청을_보내기_직전에_멈췄다가_풀면_이어_간다(
    make_search_copy: MakeCopy,
) -> None:
    copy = make_search_copy()
    faulty = FaultySearchCopy(copy)
    copy_id = uuid4()
    hold = faulty.hold(Operation.CREATE_COLLECTION)

    created = asyncio.create_task(faulty.create_collection(copy_id, DIMENSIONS))
    await hold.entered.wait()
    before = await copy.list_collections()
    hold.release.set()
    await created
    after = await copy.list_collections()
    await drop_own_collections(faulty)

    assert (before, after) == (frozenset(), frozenset({copy_id}))
    assert await copy.list_collections() == frozenset()


class _FixedEmbedder:
    """질의를 정해 둔 벡터 하나로 바꾸는 임베딩 포트. 글에 남았는지 찾을 값을 벡터에 넣는다."""

    def __init__(self, vector: tuple[float, ...]) -> None:
        self._vector = vector

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        return [self._vector for _ in texts]

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        raise AssertionError("검색은 질의를 임베딩만 한다")

    async def special_token_count(self) -> int:
        raise AssertionError("검색은 질의를 임베딩만 한다")

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        raise AssertionError("검색은 질의를 임베딩만 한다")


async def test_검색_한_번의_길에도_비밀_키와_질의와_벡터와_Qdrant의_글이_없다(
    copy_world: CopyWorld,
    qdrant_url: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    pipeline = copy_world.pipeline
    await copy_world.drain()
    await pipeline.ingest(docx_bytes("제1조", "연차휴가는 발생한다."), "규정.docx")
    await copy_world.work()
    vector = (_SECRET_VALUE, *(0.0,) * (pipeline.version.embedding_dimensions - 2), 1.0)
    database = pipeline.engine.url.database
    assert database is not None
    wrong_key = QdrantSearchCopy(qdrant_url, _SECRET_KEY, database)
    refused = QdrantSearchCopy(f"http://127.0.0.1:{free_port()}", _SECRET_KEY, "rag_test_secret")
    errors: list[str] = []
    said_by_qdrant = f'{{"status":{{"error":"Wrong input {_SECRET_DETAIL}"}}}}'

    async def search(search_copy: SearchCopy) -> None:
        await search_documents(
            SearchDeps(
                unit_of_work=pipeline.unit_of_work,
                embedder_for=lambda _version: _FixedEmbedder(vector),
                reranker_for=lambda _knowledge_base: None,
                tokenize_keywords=tokenize_keywords,
                search_copy=search_copy,
                candidates=10,
                max_top_k=10,
                timeout_seconds=30.0,
            ),
            SearchRequest(
                query=_SECRET_WORD, top_k=3, knowledge_base=None, allowed_knowledge_base_ids=()
            ),
        )

    try:
        await search(copy_world.faulty)
        async with serve(replying(400, said_by_qdrant)) as (port, seen):
            rejecting = QdrantSearchCopy(f"http://127.0.0.1:{port}", _SECRET_KEY, database)
            for failing, why in (
                (wrong_key, "요청을 거절해"),
                (refused, "닿지 못해"),
                (rejecting, "요청을 거절해"),
            ):
                with pytest.raises(RequestError, match=why) as caught:
                    await search(failing)
                errors.append(_everything_said(caught.value))
            await rejecting.aclose()
        assert seen.requests, "글을 낸 서버에 묻지 않아 본 것이 없다"
    finally:
        await wrong_key.aclose()
        await refused.aclose()

    said = caplog.text + "".join(errors)
    secrets = (_SECRET_KEY, _SECRET_WORD, str(_SECRET_VALUE), _SECRET_DETAIL, "api-key")
    for secret in (*secrets, "Authorization"):
        assert secret not in said, secret
