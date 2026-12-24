"""후보를 뽑는 일만 Qdrant가 하고 나머지는 PostgreSQL이 맡는 VectorIndex. 제품 코드가 아니라
시험용이다.

PostgreSQL의 조각 표가 기준이고 Qdrant는 색인 버전마다 하나인 사본이다. 마지막에 PostgreSQL에서
조각을 다시 읽으므로, 사본에만 남은 지운 문서나 옮긴 그룹의 조각은 결과에 들지 않는다.
`support/make_copies.sh`가 저장소의 사본에 `src/rag_engine/adapters/qdrant_search.py`로 넣는다.
"""

import os
import zlib

import httpx
import sqlalchemy as sa

from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex, _final_select
from rag_engine.domain.entities import (
    CandidateScan,
    SearchCandidates,
    SearchDiagnosis,
    SearchQuery,
)

_RRF_RANK_CONSTANT = 60
_http = httpx.AsyncClient(base_url=os.environ["RAG_QDRANT_URL"], trust_env=False, timeout=30)


def word_id(word: str) -> int:
    return zlib.crc32(word.encode())


def collection_name(version_hex: str) -> str:
    return f"chunks_{version_hex}"


class QdrantSearchIndex(PostgresVectorIndex):
    async def _ranks(
        self, query: SearchQuery, scan: CandidateScan
    ) -> list[tuple[str, float, int | None, int | None, int]]:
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
        shared = {"filter": {"must": must}, "limit": query.candidates}
        searches: list[dict[str, object]] = [
            {
                **shared,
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
                    **shared,
                    "query": {"indices": indices, "values": [1.0] * len(indices)},
                    "using": "words",
                }
            )
        answer = await _http.post(
            f"/collections/{collection_name(query.index_version_id.hex)}/points/query/batch",
            json={"searches": searches},
        )
        answer.raise_for_status()
        ranked: list[dict[str, int]] = []
        for found in answer.json()["result"]:
            points = sorted(found["points"], key=lambda point: (-point["score"], point["id"]))
            ranked.append({point["id"]: place for place, point in enumerate(points, 1)})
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

    async def diagnose_candidates(
        self, query: SearchQuery, *, scan: CandidateScan
    ) -> SearchDiagnosis:
        ranks = await self._ranks(query, scan)
        # 사본이 뒤처졌을 때를 위해 버전과 그룹을 PostgreSQL의 지금 값으로 다시 본다.
        checked = _final_select(
            query,
            ", c.ordinal, f.vector_rank, f.keyword_rank, f.fused_rank",
            "r.fused_rank NULLS LAST, r.id",
        ).replace(
            "JOIN chunks c ON c.id = f.id",
            f"JOIN chunks c ON c.id = f.id AND c.index_version_id = '{query.index_version_id}'"
            " AND c.group_id IN (SELECT group_id FROM knowledge_base_groups"
            f" WHERE knowledge_base_id = '{query.knowledge_base_id}')",
        )
        columns = list(zip(*ranks, strict=True)) or [()] * 5
        result = await self._connection.execute(
            sa.text(
                "WITH fused AS (SELECT * FROM unnest(CAST(:ids AS uuid[]),"
                " CAST(:scores AS float8[]),"
                " CAST(:vector_ranks AS bigint[]), CAST(:keyword_ranks AS bigint[]),"
                " CAST(:fused_ranks AS bigint[]))"
                " AS f(id, score, vector_rank, keyword_rank, fused_rank))" + checked
            ),
            {
                name: list(column)
                for name, column in zip(
                    ("ids", "scores", "vector_ranks", "keyword_ranks", "fused_ranks"),
                    columns,
                    strict=True,
                )
            },
        )
        rows = result.mappings().all()
        lines = tuple(self._diagnosed_hit(row) for row in rows if row["id"] is not None)
        return SearchDiagnosis(is_current=rows[0]["is_current"] is True, hits=lines)

    async def search_candidates(self, query: SearchQuery) -> SearchCandidates:
        found = await self.diagnose_candidates(query, scan=CandidateScan.INDEX)
        return SearchCandidates(
            is_current=found.is_current,
            hits=tuple(line.hit for line in found.hits if line.fused_rank <= query.candidates),
        )
