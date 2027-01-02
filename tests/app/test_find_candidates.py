"""검색 사본에 묻는 검색의 차례(qdrant-search 티켓 15, 명세 "검색 한 번의 차례").

진짜 PostgreSQL과 진짜 Qdrant에 붙고, 검색의 답은 흉내 내지 않는다. 묻고 확인하는 사이에 끼어들 때는
`_Watched`가 진짜 답을 받은 뒤에 데이터를 바꾸고, 닿지 못함 같은 실패는 `FaultySearchCopy.fail`로
낸다.
"""

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.pool import QueuePool
from tests.records import NOW
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.search_copy import FaultySearchCopy, Operation

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app.copy_block import find_copy_block, find_copy_block_with_answer
from rag_engine.app.delete_source import request_source_deletion
from rag_engine.app.find_candidates import (
    CopyUnavailable,
    FindDeps,
    find_candidates,
    find_in_current_version,
)
from rag_engine.domain.entities import (
    CandidateScan,
    DiagnosedHit,
    IndexVersion,
    KnowledgeBase,
    SearchDiagnosis,
    SearchFilter,
    SearchQuery,
    Source,
    SourceKind,
)
from rag_engine.domain.errors import CopyFailureReason, ErrorCode, RequestError, SearchCopyError
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.search_copy import CopyBlock, CopyCandidates, CopyQuery

type _Hook = Callable[[CopyCandidates], Awaitable[None]]

WARNING = "search_candidates_short"


class _Watched(FaultySearchCopy):
    """보낸 물음을 적어 두고, 진짜 Qdrant의 답을 받은 뒤 `hooks`의 앞의 것을 하나 부른다. 묻고
    확인하는 사이에 문서가 바뀌는 장면이 쓴다."""

    def __init__(self, inner: QdrantSearchCopy) -> None:
        super().__init__(inner)
        self.queries: list[CopyQuery] = []
        self.hooks: list[_Hook] = []

    async def search_candidates(
        self, copy_id: UUID, query: CopyQuery, *, limit_seconds: float
    ) -> CopyCandidates:
        self.queries.append(query)
        answer = await super().search_candidates(copy_id, query, limit_seconds=limit_seconds)
        if self.hooks:
            await self.hooks.pop(0)(answer)
        return answer


@dataclass(frozen=True, slots=True)
class _Search:
    world: CopyWorld
    copy: _Watched

    @property
    def deps(self) -> FindDeps:
        return FindDeps(unit_of_work=self.world.pipeline.unit_of_work, search_copy=self.copy)

    async def query(
        self,
        text: str,
        *,
        candidates: int = 10,
        search_filter: SearchFilter | None = None,
        knowledge_base: KnowledgeBase | None = None,
        version: IndexVersion | None = None,
    ) -> SearchQuery:
        base = knowledge_base or self.world.pipeline.knowledge_base
        current = version or self.world.pipeline.version
        (vector,) = await self.world.pipeline.pool(current).embed([text])
        return SearchQuery(
            knowledge_base_id=base.id,
            index_version_id=current.id,
            vector=vector,
            keywords=tuple(tokenize_keywords(text)),
            candidates=candidates,
            filter=search_filter or SearchFilter(),
        )

    async def run(
        self,
        query: SearchQuery,
        *,
        scan: CandidateScan = CandidateScan.INDEX,
        deadline_in: float = 30.0,
    ) -> SearchDiagnosis:
        deadline = asyncio.get_running_loop().time() + deadline_in
        return await find_candidates(self.deps, query, scan=scan, deadline=deadline)

    async def find(
        self,
        text: str,
        *,
        candidates: int = 10,
        search_filter: SearchFilter | None = None,
        knowledge_base: KnowledgeBase | None = None,
        version: IndexVersion | None = None,
        scan: CandidateScan = CandidateScan.INDEX,
    ) -> SearchDiagnosis:
        query = await self.query(
            text,
            candidates=candidates,
            search_filter=search_filter,
            knowledge_base=knowledge_base,
            version=version,
        )
        return await self.run(query, scan=scan)


@pytest.fixture
def search(copy_world: CopyWorld) -> _Search:
    return _Search(copy_world, _Watched(copy_world.qdrant))


def _documents(found: SearchDiagnosis) -> set[UUID]:
    return {line.hit.document_id for line in found.hits}


def _chunks(found: SearchDiagnosis) -> set[UUID]:
    return {line.hit.chunk_id for line in found.hits}


async def _delete_chunk(search: _Search, chunk_id: UUID) -> None:
    async with search.world.pipeline.engine.begin() as connection:
        await connection.execute(sa.text("DELETE FROM chunks WHERE id = :id"), {"id": chunk_id})


async def _existing(search: _Search, chunk_ids: list[UUID]) -> list[UUID]:
    async with search.world.pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT id FROM chunks WHERE id = ANY(CAST(:ids AS uuid[])) ORDER BY id"),
            {"ids": chunk_ids},
        )
        return [row[0] for row in rows]


def _delete_first_of(search: _Search, deleted: list[UUID]) -> _Hook:
    """답에 든 조각 가운데 아직 있는 첫 조각을 지운다."""

    async def hook(answer: CopyCandidates) -> None:
        remaining = await _existing(search, [hit.chunk_id for hit in answer.by_vector])
        await _delete_chunk(search, remaining[0])
        deleted.append(remaining[0])

    return hook


async def _many_identical_chunks(search: _Search, text: str, count: int) -> UUID:
    """같은 글의 조각 `count`개를 가진 문서를 넣고 사본까지 채운다. `fill_chunks`는 글을 그대로
    키워드 칸에 넣으므로, 낱말로도 찾으려면 형태소 분석이 더 쪼개지 않는 낱말로 된 글을 쓴다."""
    document_id = await search.world.index("많음.docx", text)
    await search.world.fill_chunks(document_id, count)
    await search.world.drain()
    return document_id


async def test_벡터와_낱말에_걸린_조각을_합쳐_순위와_RRF_점수를_낸다(search: _Search) -> None:
    await search.world.index("휴가.docx", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await search.world.index("출장.docx", "출장비는 영수증을 붙여 청구한다.")
    await search.world.drain()

    found = await search.find("연차휴가 발생")

    lines = found.hits
    assert found.is_current
    assert [line.fused_rank for line in lines] == list(range(1, len(lines) + 1))
    for line in lines:
        ranks = [rank for rank in (line.vector_rank, line.keyword_rank) if rank is not None]
        assert line.hit.rrf_score == pytest.approx(sum(1 / (60 + rank) for rank in ranks))
    assert lines == tuple(sorted(lines, key=lambda line: (-line.hit.rrf_score, line.hit.chunk_id)))
    top = lines[0]
    assert "연차휴가" in top.hit.text
    assert top.keyword_rank == 1
    assert top.keyword_score is not None
    assert top.vector_score is not None
    travel = next(line for line in lines if "출장비" in line.hit.text)
    assert (travel.keyword_rank, travel.keyword_score) == (None, None)


async def test_낱말이_하나도_없는_질의는_벡터_후보만_모은다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    query = replace(await search.query("연차휴가"), keywords=())

    found = await search.run(query)

    assert [query.words for query in search.copy.queries] == [()]
    assert [line.vector_rank for line in found.hits] == list(range(1, len(found.hits) + 1))
    assert all(line.keyword_rank is None for line in found.hits)
    assert found.hits


async def test_후보_수만큼만_벡터와_낱말에서_저마다_모은다(search: _Search) -> None:
    await _many_identical_chunks(search, "휴가 안내", 6)

    found = await search.find("휴가", candidates=2)

    assert sorted(line.vector_rank for line in found.hits if line.vector_rank is not None) == [1, 2]
    assert sorted(line.keyword_rank for line in found.hits if line.keyword_rank is not None) == [
        1,
        2,
    ]
    assert 2 <= len(found.hits) <= 4


async def test_점수가_같은_조각은_조각의_UUID_차례로_순위를_받는다(search: _Search) -> None:
    await _many_identical_chunks(search, "휴가 안내", 6)

    found = await search.find("휴가", candidates=6)

    ids = [line.hit.chunk_id for line in found.hits]
    assert ids == sorted(ids)
    assert [line.vector_rank for line in found.hits] == [1, 2, 3, 4, 5, 6]
    assert [line.keyword_rank for line in found.hits] == [1, 2, 3, 4, 5, 6]


@pytest.mark.parametrize("word", ["2026-12-24", "DOC-2026-0017"])
async def test_날짜와_번호로_찾으면_그_글자가_든_조각이_낱말_후보로_나온다(
    search: _Search, word: str
) -> None:
    wanted = await search.world.index("계약.docx", "계약 DOC-2026-0017 은 2026-12-24 에 갱신한다.")
    await search.world.index("휴가.docx", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await search.world.drain()

    found = await search.find(word)

    by_words = [line for line in found.hits if line.keyword_rank is not None]
    assert {line.hit.document_id for line in by_words} == {wanted}


async def test_지운_문서는_사본에서_빠지기_전에도_나오지_않는다(search: _Search) -> None:
    gone = await search.world.index("규정.docx", "연차휴가 규정")
    kept = await search.world.index("안내.docx", "연차휴가 안내")
    await search.world.drain()
    await search.world.pipeline.delete("규정.docx")

    found = await search.find("연차휴가")

    assert _documents(found) == {kept}

    await search.world.drain()

    assert gone not in {document for document, _, _ in (await search.world.stored()).values()}


async def test_그룹을_옮긴_문서는_옛_지식베이스에서_바로_빠지고_반영한_뒤_새_곳에서_나온다(
    search: _Search,
) -> None:
    pipeline = search.world.pipeline
    other = await pipeline.add_group("총무")
    knowledge_base, version = await pipeline.add_knowledge_base("총무", other)
    data = docx_bytes("규정.docx", "연차휴가 규정")
    document_id = (await pipeline.ingest(data, "규정.docx")).document_id
    await search.world.work()
    await search.world.drain()
    assert document_id in _documents(await search.find("연차휴가"))

    await pipeline.ingest(data, "규정.docx", group=other.id)

    assert document_id not in _documents(await search.find("연차휴가"))

    await search.world.work()
    await search.world.drain()

    moved = await search.find("연차휴가", knowledge_base=knowledge_base, version=version)
    assert document_id in _documents(moved)
    assert document_id not in _documents(await search.find("연차휴가"))


async def test_갱신일을_고친_문서는_반영한_뒤_새_날짜로_걸러진다(search: _Search) -> None:
    pipeline = search.world.pipeline
    data = docx_bytes("규정.docx", "연차휴가 규정")
    document_id = (await pipeline.ingest(data, "규정.docx")).document_id
    await search.world.work()
    await search.world.drain()
    later = NOW + timedelta(days=10)
    between = SearchFilter(updated_after=NOW + timedelta(days=5))

    await pipeline.ingest(data, "규정.docx", updated_at=later)
    await search.world.work()
    await search.world.drain()

    assert document_id in _documents(await search.find("연차휴가", search_filter=between))
    before = SearchFilter(updated_before=NOW + timedelta(days=5))
    assert _documents(await search.find("연차휴가", search_filter=before)) == set()


async def test_지식베이스에_든_그룹이_없거나_고른_그룹이_겹치지_않으면_묻지_않고_빈_결과다(
    search: _Search,
) -> None:
    pipeline = search.world.pipeline
    empty_base, empty_version = await pipeline.add_knowledge_base("비었다")
    outside = await pipeline.add_group("밖")
    await search.world.index("휴가.docx")
    await search.world.drain()

    without_groups = await search.find("연차휴가", knowledge_base=empty_base, version=empty_version)
    not_overlapping = await search.find(
        "연차휴가", search_filter=SearchFilter(group_ids=(outside.id,))
    )

    assert without_groups == SearchDiagnosis(is_current=True, hits=())
    assert not_overlapping == SearchDiagnosis(is_current=True, hits=())
    assert search.copy.attempts == []


async def test_든_그룹을_늘_조건으로_보내고_고른_그룹이_있으면_겹치는_것만_보낸다(
    search: _Search,
) -> None:
    pipeline = search.world.pipeline
    outside = await pipeline.add_group("밖")
    await search.world.index("휴가.docx")
    await search.world.drain()

    await search.find("연차휴가")
    await search.find(
        "연차휴가", search_filter=SearchFilter(group_ids=(outside.id, pipeline.group.id))
    )

    assert [query.filter.group_ids for query in search.copy.queries] == [
        (pipeline.group.id,),
        (pipeline.group.id,),
    ]


async def test_고른_갱신일_기간은_Qdrant_에도_조건으로_보낸다(search: _Search) -> None:
    start, end = NOW - timedelta(days=1), NOW + timedelta(days=1)
    await search.world.index("휴가.docx")
    await search.world.drain()

    await search.find(
        "연차휴가", search_filter=SearchFilter(updated_after=start, updated_before=end)
    )

    assert [query.filter for query in search.copy.queries] == [
        SearchFilter(
            group_ids=(search.world.pipeline.group.id,), updated_after=start, updated_before=end
        )
    ]


async def test_원천을_지운_직후에는_네_배씩_더_받아_남은_문서의_조각을_후보_수만큼_낸다(
    search: _Search,
) -> None:
    pipeline = search.world.pipeline
    survivors = [
        await search.world.index(f"남은{number}.docx", f"출장비 정산 안내 {number}")
        for number in range(3)
    ]
    doomed = await search.world.index("지울.docx", "연차휴가")
    await search.world.fill_chunks(doomed, 40)
    other = Source(new_id(), "other", SourceKind.PUSH, NOW)
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.add_source(other)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE documents SET source_id = :source WHERE id = :id"),
            {"source": other.id, "id": doomed},
        )
    await search.world.drain()
    await request_source_deletion(
        pipeline.unit_of_work, "other", request_id=new_id(), now=pipeline.clock[0]
    )

    found = await search.find("연차휴가", candidates=3)

    # 48개를 받은 차례에 처음 보는 지운 조각이 더 빠졌으므로 같은 수로 한 번 더 묻는다.
    assert [query.candidates for query in search.copy.queries] == [3, 12, 48, 48]
    assert _documents(found) == set(survivors)
    assert sorted(line.vector_rank for line in found.hits if line.vector_rank) == [1, 2, 3]


async def test_열_번_물어도_모자라면_있는_만큼_답하고_경고를_남긴다(
    search: _Search, caplog: pytest.LogCaptureFixture
) -> None:
    await _many_identical_chunks(search, "휴가 안내", 12)
    deleted: list[UUID] = []
    search.copy.hooks = [_delete_first_of(search, deleted) for _ in range(10)]

    with caplog.at_level(logging.WARNING):
        found = await search.find("휴가", candidates=3)

    assert len(search.copy.queries) == 10
    assert len(deleted) == 10
    assert len(found.hits) == 2
    assert _chunks(found) & set(deleted) == set()
    (record,) = [record for record in caplog.records if record.getMessage() == WARNING]
    fields = record.__dict__["event_fields"]
    assert fields["index_version_id"] == str(search.world.pipeline.version.id)
    assert fields["confirmed"] == 2
    assert fields["received"] == 12
    assert "휴가" not in caplog.text


async def test_확인하는_사이에_조각이_빠지면_모자란_채로_답하지_않고_다시_묻는다(
    search: _Search, caplog: pytest.LogCaptureFixture
) -> None:
    await _many_identical_chunks(search, "휴가 안내", 6)
    deleted: list[UUID] = []
    search.copy.hooks = [_delete_first_of(search, deleted)]

    found = await search.find("휴가", candidates=2)

    assert [query.candidates for query in search.copy.queries] == [2, 8]
    assert len(found.hits) >= 2
    assert _chunks(found) & set(deleted) == set()
    assert WARNING not in [record.getMessage() for record in caplog.records]


async def test_다_채웠어도_새로_빠진_조각이_있으면_같은_수로_한_번_더_묻는다(
    search: _Search,
) -> None:
    """후보 수보다 훨씬 많이 받아 둔 자리에서 하나가 빠져도 후보 수는 채운다. 그래도 그 사이에
    바뀐 것이 있으므로 같은 수로 한 번 더 묻는다."""
    await _many_identical_chunks(search, "휴가 안내", 4)
    deleted: list[UUID] = []
    search.copy.hooks = [_delete_first_of(search, deleted)]

    found = await search.find("휴가", candidates=10)

    assert [query.candidates for query in search.copy.queries] == [10, 10]
    assert len(found.hits) == 3


async def test_되풀이마다_앞에서_확인한_조각까지_모두_다시_확인한다(search: _Search) -> None:
    # 후보 수가 조각 수와 같아, 확인을 지난 조각은 순위에서 잘리지 않고 모두 답에 든다.
    await _many_identical_chunks(search, "휴가 안내", 6)
    confirmed_first: list[UUID] = []
    deleted: list[UUID] = []

    async def delete_one(answer: CopyCandidates) -> None:
        asked = [hit.chunk_id for hit in answer.by_vector]
        await _delete_chunk(search, asked[0])
        deleted.append(asked[0])
        confirmed_first.extend(asked[1:])

    async def delete_the_confirmed(answer: CopyCandidates) -> None:
        await _delete_chunk(search, confirmed_first[0])
        deleted.append(confirmed_first[0])

    search.copy.hooks = [delete_one, delete_the_confirmed]

    found = await search.find("휴가", candidates=6)

    assert len(deleted) == 2
    assert _chunks(found) & set(deleted) == set()


async def test_EXACT_는_정확_탐색을_묻고_조각을_모두_견준_순위와_같고_INDEX_는_탐색만_다르다(
    search: _Search,
) -> None:
    """점수가 같은 조각이 후보 수의 경계에 걸리면 어느 것이 들지 정해지지 않으므로, 질의 벡터와의
    각이 모두 다른 벡터를 조각에 직접 넣고 채운다."""
    dimensions = search.world.pipeline.version.embedding_dimensions
    for number, angle in enumerate((0.5, 0.2, 0.8, 0.1, 0.7, 0.3, 0.6, 0.4)):
        document_id = await search.world.index(f"문서{number}.docx", f"안내 {number}")
        await _set_vector(search, document_id, _turned(angle, dimensions))
    await search.world.drain()
    query = replace(await search.query("안내", candidates=5), vector=_turned(0.0, dimensions))

    exact = await search.run(query, scan=CandidateScan.EXACT)
    await search.run(query, scan=CandidateScan.INDEX)

    (asked_exact, asked_index) = search.copy.queries
    assert asked_exact.scan is CandidateScan.EXACT
    assert asked_index == replace(asked_exact, scan=CandidateScan.INDEX)
    async with search.world.pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT id FROM chunks WHERE index_version_id = :version"
                " ORDER BY embedding <=> CAST(:vector AS vector) LIMIT 5"
            ),
            {"version": query.index_version_id, "vector": _literal(query.vector)},
        )
        ranked = [row[0] for row in rows]
    by_vector = sorted(
        (line for line in exact.hits if line.vector_rank is not None),
        key=lambda line: line.vector_rank or 0,
    )
    assert [line.hit.chunk_id for line in by_vector] == ranked
    # 벡터 점수는 코사인 유사도이고, 가장 가까운 다섯의 각은 0.1부터 0.5까지다.
    assert [line.vector_score for line in by_vector] == pytest.approx(
        [math.cos(angle) for angle in (0.1, 0.2, 0.3, 0.4, 0.5)], abs=1e-3
    )


async def test_한쪽에만_든_후보는_다른_쪽의_순위와_점수가_없고_동점은_UUID_차례다(
    search: _Search,
) -> None:
    dimensions = search.world.pipeline.version.embedding_dimensions
    # 낱말 쪽을 먼저 넣어 조각의 UUID를 앞세운다. 벡터 쪽부터 모으는 차례와 갈려야 동점의
    # 차례가 보인다.
    worded = await search.world.index("낱말.docx", "연차휴가 규정")
    near = await search.world.index("가까움.docx", "출장비 정산 안내")
    await _set_vector(search, near, _turned(0.0, dimensions))
    await _set_vector(search, worded, _turned(1.5, dimensions))
    await search.world.drain()
    query = replace(await search.query("연차휴가", candidates=1), vector=_turned(0.0, dimensions))

    found = await search.run(query)

    by_vector, by_words = _hit(found, near), _hit(found, worded)
    assert (by_vector.vector_rank, by_vector.keyword_rank) == (1, None)
    assert (by_words.vector_rank, by_words.keyword_rank) == (None, 1)
    assert by_vector.vector_score == pytest.approx(1.0, abs=1e-3)
    assert by_vector.keyword_score is None
    assert by_words.vector_score is None
    assert by_words.keyword_score is not None and by_words.keyword_score > 0
    # 두 후보는 저마다 한쪽에서 1등이라 합친 점수가 같다.
    assert by_words.hit.chunk_id < by_vector.hit.chunk_id
    assert (by_words.fused_rank, by_vector.fused_rank) == (1, 2), (
        f"동점인데 낱말 쪽이 {by_words.fused_rank}등이다"
    )


def _turned(angle: float, dimensions: int) -> tuple[float, ...]:
    """첫 축에서 `angle`만큼 돌린 단위 벡터."""
    return (math.cos(angle), math.sin(angle), *(0.0,) * (dimensions - 2))


def _literal(vector: tuple[float, ...]) -> str:
    return "[" + ",".join(map(repr, vector)) + "]"


async def _set_vector(search: _Search, document_id: UUID, vector: tuple[float, ...]) -> None:
    async with search.world.pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text(
                "UPDATE chunks SET embedding = CAST(:vector AS vector) WHERE document_id = :id"
            ),
            {"vector": _literal(vector), "id": document_id},
        )


async def test_Qdrant_에_묻는_동안에는_데이터베이스_연결을_쥐지_않는다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    pool = search.world.pipeline.engine.sync_engine.pool
    assert isinstance(pool, QueuePool)
    held: list[int] = []

    async def record(answer: CopyCandidates) -> None:
        held.append(pool.checkedout())

    search.copy.hooks = [record]

    await search.find("연차휴가")

    assert held == [0]


async def test_현재가_아닌_버전은_조각이_없어도_현재가_아니라고_답한다(search: _Search) -> None:
    building = await search.world.pipeline.add_building_version()

    found = await search.find("연차휴가", version=building)

    assert found == SearchDiagnosis(is_current=False, hits=())


async def test_현재가_아닌_버전은_든_그룹이_없어도_현재가_아니라고_답한다(search: _Search) -> None:
    pipeline = search.world.pipeline
    empty_base, _ = await pipeline.add_knowledge_base("비었다")

    found = await search.find("연차휴가", knowledge_base=empty_base, version=pipeline.version)

    assert found == SearchDiagnosis(is_current=False, hits=())


async def test_조각이_없으면_사본을_채우기_전에도_빈_결과다(search: _Search) -> None:
    found = await search.find("연차휴가")

    assert found == SearchDiagnosis(is_current=True, hits=())
    assert search.copy.attempts == []


async def test_조각이_있는데_사본을_채우지_못했고_까닭이_없으면_준비하는_중이다(
    search: _Search,
) -> None:
    await search.world.index("휴가.docx")

    with pytest.raises(CopyUnavailable) as raised:
        await search.find("연차휴가")

    assert raised.value.block is None
    assert search.copy.attempts == [Operation.CHECK_ACCESS]


@pytest.mark.parametrize(
    ("reason", "block"),
    [
        (CopyFailureReason.UNREACHABLE, CopyBlock.UNREACHABLE),
        (CopyFailureReason.BAD_KEY, CopyBlock.BAD_KEY),
    ],
)
async def test_채우지_못한_사본을_물을_때_닿지_못하거나_키가_다르면_그_까닭이다(
    search: _Search, reason: CopyFailureReason, block: CopyBlock
) -> None:
    await search.world.index("휴가.docx")
    search.copy.fail(reason, Operation.CHECK_ACCESS)

    with pytest.raises(CopyUnavailable) as raised:
        await search.find("연차휴가")

    assert raised.value.block is block


async def test_디스크가_차서_채우지_못하면_물어서_정상이어도_자리가_없음이다(
    search: _Search,
) -> None:
    await search.world.index("휴가.docx")
    search.world.faulty.fail(CopyFailureReason.NO_SPACE, Operation.UPSERT_CHUNKS)
    await search.world.drain()

    with pytest.raises(CopyUnavailable) as raised:
        await search.find("연차휴가")

    assert raised.value.block is CopyBlock.NO_SPACE


async def test_막힌_까닭은_한_버전과_모든_버전에서_저마다_읽는다(search: _Search) -> None:
    pipeline = search.world.pipeline
    other = await pipeline.add_group("총무")
    _, version = await pipeline.add_knowledge_base("총무", other)
    await search.world.index("휴가.docx")
    search.world.faulty.fail(CopyFailureReason.NO_SPACE, Operation.UPSERT_CHUNKS)
    await search.world.drain()
    unit_of_work = pipeline.unit_of_work

    here = await find_copy_block(unit_of_work, search.copy, pipeline.version.id)
    there = await find_copy_block(unit_of_work, search.copy, version.id)
    everywhere = await find_copy_block(unit_of_work, search.copy, None)

    assert (here, there, everywhere) == (CopyBlock.NO_SPACE, None, CopyBlock.NO_SPACE)


@pytest.mark.parametrize(
    ("answered", "only_worker_key"),
    [
        (None, True),
        (CopyFailureReason.BAD_KEY, False),
        (CopyFailureReason.REJECTED, False),
    ],
    ids=["물은_답이_정상", "물은_답이_키_거절", "물은_답이_그_밖의_거절"],
)
async def test_적힌_키_거절은_물은_답이_정상일_때만_작업자의_키만_틀린_것이다(
    search: _Search, answered: CopyFailureReason | None, *, only_worker_key: bool
) -> None:
    await search.world.index("휴가.docx")
    search.world.faulty.fail(CopyFailureReason.BAD_KEY, Operation.CREATE_COLLECTION)
    await search.world.drain()
    if answered is not None:
        search.copy.fail(answered, Operation.CHECK_ACCESS)

    found = await find_copy_block_with_answer(search.world.pipeline.unit_of_work, search.copy, None)

    assert (found.block, found.only_worker_key_rejected) == (CopyBlock.BAD_KEY, only_worker_key)


async def test_서버의_키만_틀리고_적힌_까닭이_없으면_작업자의_키만_틀린_것이_아니다(
    search: _Search,
) -> None:
    search.copy.fail(CopyFailureReason.BAD_KEY, Operation.CHECK_ACCESS)

    found = await find_copy_block_with_answer(search.world.pipeline.unit_of_work, search.copy, None)

    assert (found.block, found.only_worker_key_rejected) == (CopyBlock.BAD_KEY, False)


async def test_물러난_버전에_적힌_까닭은_모든_버전의_까닭에_들지_않는다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    search.world.faulty.fail(CopyFailureReason.REJECTED, Operation.CREATE_COLLECTION)
    await search.world.drain()
    unit_of_work = search.world.pipeline.unit_of_work
    before = await find_copy_block(unit_of_work, search.copy, None)

    await _switch_to_new_version(search)

    assert before is CopyBlock.REJECTED
    assert await find_copy_block(unit_of_work, search.copy, None) is None


async def test_다_채운_사본을_묻다가_닿지_못하면_빈_결과가_아니라_닿지_못함이다(
    search: _Search,
) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    search.copy.fail(CopyFailureReason.UNREACHABLE, Operation.SEARCH_CANDIDATES)

    with pytest.raises(CopyUnavailable) as raised:
        await search.find("연차휴가")

    assert raised.value.block is CopyBlock.UNREACHABLE


async def test_조각이_없는_지식베이스라도_사본이_있으면_묻고_닿지_못하면_오류다(
    search: _Search,
) -> None:
    await search.world.drain()
    search.copy.fail(CopyFailureReason.UNREACHABLE, Operation.SEARCH_CANDIDATES)

    with pytest.raises(CopyUnavailable) as raised:
        await search.find("연차휴가")

    assert raised.value.block is CopyBlock.UNREACHABLE


async def test_남은_시간을_다_쓰고_답을_못_받으면_닿지_못함이_아니라_시간_초과다(
    search: _Search,
) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()

    async def outlast(answer: CopyCandidates) -> None:
        await asyncio.sleep(2.1)
        raise SearchCopyError(CopyFailureReason.UNREACHABLE)

    search.copy.hooks = [outlast]
    query = await search.query("연차휴가")

    with pytest.raises(TimeoutError):
        await search.run(query, deadline_in=2.0)


async def test_검색의_시간_제한이_지나면_시간_초과다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    query = await search.query("연차휴가")

    with pytest.raises(TimeoutError):
        await search.run(query, deadline_in=-1.0)


async def _current_query(search: _Search, text: str = "연차휴가") -> SearchQuery:
    async with search.world.pipeline.unit_of_work.begin() as transaction:
        knowledge_base = await transaction.catalog.get_knowledge_base_by_id(
            search.world.pipeline.knowledge_base.id
        )
        assert knowledge_base is not None
        versions = await transaction.catalog.list_live_index_versions(knowledge_base.id)
    version = next(item for item in versions if item.id == knowledge_base.current_index_version_id)
    return await search.query(text, version=version)


async def _run_current(search: _Search) -> tuple[SearchQuery, SearchDiagnosis] | None:
    deadline = asyncio.get_running_loop().time() + 30.0
    return await find_in_current_version(
        search.deps,
        lambda: _current_query(search),
        scan=CandidateScan.INDEX,
        deadline=deadline,
    )


async def _switch_to_new_version(search: _Search) -> IndexVersion:
    """조각이 없는 새 버전을 만들어 현재 버전으로 바꾼다."""
    pipeline = search.world.pipeline
    version = await pipeline.add_building_version()
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.switch_current_version(pipeline.knowledge_base.id, version.id)
    return version


async def test_찾는_도중에_컬렉션이_없으면_다시_읽고_한_번_더_찾는다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    old = await search.world.state()
    assert old is not None
    held = search.copy.hold(Operation.SEARCH_CANDIDATES)
    task = asyncio.create_task(_run_current(search))
    reached = asyncio.create_task(held.entered.wait())
    # 검색이 묻기 전에 끝나면 신호가 오지 않으므로 신호와 검색의 끝을 함께 기다린다.
    await asyncio.wait((reached, task), timeout=30.0, return_when=asyncio.FIRST_COMPLETED)
    if not held.entered.is_set():
        reached.cancel()
        if task.done():
            task.result()  # 검색이 먼저 실패했으면 그 예외를 올린다
        pytest.fail("검색이 Qdrant 에 묻지 않았다")
    await search.world.qdrant.delete_collection(old.copy_id)
    await search.world.forget_fill()
    await search.world.drain()
    held.release.set()

    result = await task

    assert result is not None
    assert result[1].hits
    assert len(search.copy.queries) == 2


async def test_다시_읽어도_컬렉션이_없으면_준비하는_중이다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    state = await search.world.state()
    assert state is not None
    await search.world.qdrant.delete_collection(state.copy_id)

    with pytest.raises(CopyUnavailable) as raised:
        await _run_current(search)

    assert raised.value.block is None
    assert len(search.copy.queries) == 2


async def test_찾는_사이에_현재_버전이_바뀌면_새_버전으로_처음부터_다시_찾는다(
    search: _Search,
) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()
    switched: list[IndexVersion] = []

    async def switch(answer: CopyCandidates) -> None:
        switched.append(await _switch_to_new_version(search))

    search.copy.hooks = [switch]

    result = await _run_current(search)

    assert result is not None
    query, found = result
    assert query.index_version_id == switched[0].id
    assert found == SearchDiagnosis(is_current=True, hits=())


async def test_다시_찾는_사이에도_버전이_바뀌면_검색을_쓸_수_없다(search: _Search) -> None:
    await search.world.index("휴가.docx")
    await search.world.drain()

    async def switch_then_fill(answer: CopyCandidates) -> None:
        await _switch_to_new_version(search)
        await search.world.drain()
        search.copy.hooks = [switch_again]

    async def switch_again(answer: CopyCandidates) -> None:
        await _switch_to_new_version(search)

    search.copy.hooks = [switch_then_fill]

    with pytest.raises(RequestError) as raised:
        await _run_current(search)

    assert raised.value.code is ErrorCode.SEARCH_UNAVAILABLE


async def test_현재_버전이_없으면_찾지_않는다(search: _Search) -> None:
    async def none() -> SearchQuery | None:
        return None

    deadline = asyncio.get_running_loop().time() + 30.0

    result = await find_in_current_version(
        search.deps, none, scan=CandidateScan.INDEX, deadline=deadline
    )

    assert result is None
    assert search.copy.attempts == []


def _hit(found: SearchDiagnosis, document_id: UUID) -> DiagnosedHit:
    return next(line for line in found.hits if line.hit.document_id == document_id)


async def test_답의_줄은_문서_안_순번과_원천과_제목을_싣는다(search: _Search) -> None:
    document_id = await search.world.index("휴가.docx", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await search.world.drain()

    line = _hit(await search.find("연차휴가"), document_id)

    assert (line.ordinal, line.hit.source, line.hit.key) == (0, "default", "휴가.docx")
    assert line.hit.group == "default"
    assert line.hit.title
