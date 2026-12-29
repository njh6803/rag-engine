"""후보를 뽑는 일만 Qdrant가 하고 나머지는 PostgreSQL이 맡는 VectorIndex. 제품 코드가 아니라
시험용이다.

PostgreSQL의 조각 표가 기준이고 Qdrant는 색인 버전마다 하나인 사본이다. 사본이 낸 조각을 조각 표의
지금 값으로 다시 확인해서, 지운 문서나 옮긴 그룹의 조각, 검색에 건 조건에서 벗어난 조각을 뺀다.
빠진 조각이 있으면 받는 수를 늘려 다시 묻고, 순위는 남은 조각끼리 매긴다.
`support/make_copies.sh`가 저장소의 사본에 `src/rag_engine/adapters/qdrant_search.py`로 넣는다.
"""

import os
import zlib
from collections.abc import Sequence

import httpx
import sqlalchemy as sa

from rag_engine.adapters.postgres.vector_index import (
    PostgresVectorIndex,
    _filter_conditions,
    _final_select,
)
from rag_engine.domain.entities import (
    CandidateScan,
    SearchCandidates,
    SearchDiagnosis,
    SearchQuery,
)

_RRF_RANK_CONSTANT = 60
# 다시 물을 때 받는 수를 몇 배로 늘리는지와, 모두 몇 번까지 묻는지.
_WIDER, _ROUNDS = 4, 8
_http = httpx.AsyncClient(base_url=os.environ["RAG_QDRANT_URL"], trust_env=False, timeout=30)

type Rank = tuple[str, float, int | None, int | None, int]


def word_id(word: str) -> int:
    return zlib.crc32(word.encode())


def collection_name(version_hex: str) -> str:
    return f"chunks_{version_hex}"


def _fuse(sides: list[list[str]]) -> list[Rank]:
    """벡터와 키워드의 순위를 지금 제품과 같은 셈(RRF)으로 합친다. 키워드가 없는 질의면 벡터의
    순위만 있다."""
    ranked = [{chunk: place for place, chunk in enumerate(side, 1)} for side in sides]
    vector, keyword = ranked[0], ranked[1] if len(ranked) > 1 else {}
    scores = {
        chunk: sum(1 / (_RRF_RANK_CONSTANT + side[chunk]) for side in ranked if chunk in side)
        for chunk in vector.keys() | keyword.keys()
    }
    order = sorted(scores, key=lambda chunk: (-scores[chunk], chunk))
    return [
        (chunk, scores[chunk], vector.get(chunk), keyword.get(chunk), place)
        for place, chunk in enumerate(order, 1)
    ]


class QdrantSearchIndex(PostgresVectorIndex):
    async def _searches(self, query: SearchQuery, scan: CandidateScan) -> list[dict[str, object]]:
        """Qdrant에 한 번에 물을 벡터 검색과 키워드 검색. 받을 수는 `_ask`가 정한다."""
        groups = await self._connection.scalars(
            sa.text(
                "SELECT group_id::text FROM knowledge_base_groups WHERE knowledge_base_id = :base"
            ),
            {"base": query.knowledge_base_id},
        )
        must: list[dict[str, object]] = [{"key": "group", "match": {"any": list(groups)}}]
        if query.filter.group_ids is not None:
            must.append(
                {"key": "group", "match": {"any": [str(i) for i in query.filter.group_ids]}}
            )
        if query.filter.updated_after is not None:
            must.append(
                {"key": "updated", "range": {"gte": query.filter.updated_after.isoformat()}}
            )
        if query.filter.updated_before is not None:
            must.append(
                {"key": "updated", "range": {"lt": query.filter.updated_before.isoformat()}}
            )
        searches: list[dict[str, object]] = [
            {
                "filter": {"must": must},
                "query": list(query.vector),
                "using": "dense",
                "params": {"exact": scan is CandidateScan.EXACT},
            }
        ]
        if query.keywords:
            # 조각 표의 키워드 열과 같은 함수를 거친 낱말로 바꾼다. `2026-12-24`처럼
            # PostgreSQL이 다시 쪼갠 낱말은 그대로는 사본에 없다(`quality/split_words.py`).
            words = await self._connection.scalars(
                sa.text("SELECT unnest(tsvector_to_array(to_tsvector('simple', :words)))"),
                {"words": " ".join(query.keywords)},
            )
            indices = sorted({word_id(word) for word in words})
            searches.append(
                {
                    "filter": {"must": must},
                    "query": {"indices": indices, "values": [1.0] * len(indices)},
                    "using": "words",
                }
            )
        return searches

    async def _ask(
        self, query: SearchQuery, searches: list[dict[str, object]], amount: int
    ) -> list[list[str]]:
        """검색마다 조각을 `amount`개까지 받는다. 점수가 높은 차례이고, 같으면 id 차례다."""
        answer = await _http.post(
            f"/collections/{collection_name(query.index_version_id.hex)}/points/query/batch",
            json={"searches": [{**one, "limit": amount} for one in searches]},
        )
        answer.raise_for_status()
        return [
            [
                point["id"]
                for point in sorted(found["points"], key=lambda one: (-one["score"], one["id"]))
            ]
            for found in answer.json()["result"]
        ]

    async def _confirm(self, query: SearchQuery, ranks: list[Rank]) -> Sequence[sa.RowMapping]:
        """조각 표의 지금 값으로 확인해 남은 조각만 글과 함께 읽는다. 버전, 그룹, 검색에 건 조건을
        여기서 보고, 지운 원천은 제품의 마지막 `SELECT`가 뺀다.

        `LATERAL`과 `OFFSET 0`은 받은 조각만 열쇠로 하나씩 찾게 하려는 것이다. 그냥 이으면 통계가
        없는 작은 표(`sources`) 때문에 PostgreSQL이 어림을 틀려 버전의 조각을 모두 읽었다. 조각
        102,193개에서 검색마다 0.18초쯤 더 걸렸다."""
        checked = _final_select(
            query,
            ", c.ordinal, f.vector_rank, f.keyword_rank, f.fused_rank",
            "r.fused_rank NULLS LAST, r.id",
        ).replace(
            "JOIN chunks c ON c.id = f.id",
            "JOIN LATERAL (SELECT c.* FROM chunks c WHERE c.id = f.id"
            f" AND c.index_version_id = '{query.index_version_id}'"
            " AND c.group_id IN (SELECT group_id FROM knowledge_base_groups"
            f" WHERE knowledge_base_id = '{query.knowledge_base_id}')"
            f"{_filter_conditions(query.filter)} OFFSET 0) c ON true",
        )
        columns = list(zip(*ranks, strict=True)) or [()] * 5
        names = ("ids", "scores", "vector_ranks", "keyword_ranks", "fused_ranks")
        limits = {
            "group_ids": None if query.filter.group_ids is None else list(query.filter.group_ids),
            "updated_after": query.filter.updated_after,
            "updated_before": query.filter.updated_before,
        }
        result = await self._connection.execute(
            sa.text(
                "WITH fused AS (SELECT * FROM unnest(CAST(:ids AS uuid[]),"
                " CAST(:scores AS float8[]),"
                " CAST(:vector_ranks AS bigint[]), CAST(:keyword_ranks AS bigint[]),"
                " CAST(:fused_ranks AS bigint[]))"
                " AS f(id, score, vector_rank, keyword_rank, fused_rank))" + checked
            ),
            {name: list(column) for name, column in zip(names, columns, strict=True)}
            | {name: value for name, value in limits.items() if value is not None},
        )
        return result.mappings().all()

    async def diagnose_candidates(
        self, query: SearchQuery, *, scan: CandidateScan
    ) -> SearchDiagnosis:
        searches = await self._searches(query, scan)
        amount = query.candidates
        gone: set[str] = set()
        for _ in range(_ROUNDS):
            sides = await self._ask(query, searches, amount)
            rows = await self._confirm(query, _fuse(sides))
            there = {str(row["id"]) for row in rows if row["id"] is not None}
            kept = [
                [chunk for chunk in side if chunk in there][: query.candidates] for side in sides
            ]
            dropped = {chunk for side in sides for chunk in side} - there
            enough = all(
                len(few) == query.candidates or len(side) < amount
                for few, side in zip(kept, sides, strict=True)
            )
            # 새로 빠진 조각이 있으면 묻고 확인하는 사이에 문서가 바뀌었을 수 있어 한 번 더 묻는다.
            if dropped <= gone and enough:
                break
            gone |= dropped
            if not enough:
                amount *= _WIDER
        if kept != sides:
            rows = await self._confirm(query, _fuse(kept))
        lines = tuple(self._diagnosed_hit(row) for row in rows if row["id"] is not None)
        return SearchDiagnosis(is_current=rows[0]["is_current"] is True, hits=lines)

    async def search_candidates(self, query: SearchQuery) -> SearchCandidates:
        found = await self.diagnose_candidates(query, scan=CandidateScan.INDEX)
        return SearchCandidates(
            is_current=found.is_current,
            hits=tuple(line.hit for line in found.hits if line.fused_rank <= query.candidates),
        )
