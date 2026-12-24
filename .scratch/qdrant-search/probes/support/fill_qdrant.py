"""조각 표에서 Qdrant 사본을 채운다. 임베딩도 형태소 분석도 다시 하지 않는다.

환경 변수: RAG_EVAL_DATABASE_URL, RAG_QDRANT_URL
"""

import json
import os
import time
import zlib

import httpx
import psycopg

URL = os.environ["RAG_EVAL_DATABASE_URL"]
http = httpx.Client(base_url=os.environ["RAG_QDRANT_URL"], trust_env=False, timeout=60)


def main() -> None:
    with psycopg.connect(URL, autocommit=True) as connection:
        for version, dimensions in connection.execute(
            "SELECT v.id, v.embedding_dimensions FROM index_versions v"
            " JOIN knowledge_bases k ON k.current_index_version_id = v.id"
        ).fetchall():
            name = f"chunks_{version.hex}"
            http.delete(f"/collections/{name}")
            http.put(
                f"/collections/{name}",
                json={
                    "vectors": {"dense": {"size": dimensions, "distance": "Cosine"}},
                    "sparse_vectors": {"words": {"modifier": "idf"}},
                },
            ).raise_for_status()
            for field, kind in (("group", "keyword"), ("updated", "datetime")):
                http.put(
                    f"/collections/{name}/index", json={"field_name": field, "field_schema": kind}
                ).raise_for_status()
            began = time.perf_counter()
            rows = connection.execute(
                "SELECT c.id::text, c.group_id::text, c.updated_at, c.embedding::text,"
                " (SELECT coalesce(json_object_agg(u.lexeme, cardinality(u.positions)), '{}')"
                " FROM unnest(c.keywords) AS u) FROM chunks c WHERE c.index_version_id = %s",
                (version,),
            ).fetchall()
            average = sum(sum(row[4].values()) for row in rows) / max(1, len(rows))
            points = []
            for identifier, group, updated, embedding, words in rows:
                norm = 1.2 * (0.25 + 0.75 * sum(words.values()) / average)
                counts: dict[int, float] = {}
                for word, count in words.items():
                    counts[zlib.crc32(word.encode())] = count * 2.2 / (count + norm)
                points.append(
                    {
                        "id": identifier,
                        "vector": {
                            "dense": json.loads(embedding),
                            "words": {"indices": list(counts), "values": list(counts.values())},
                        },
                        "payload": {"group": group, "updated": updated.isoformat()},
                    }
                )
            for start in range(0, len(points), 200):
                http.put(
                    f"/collections/{name}/points",
                    params={"wait": "true"},
                    json={"points": points[start : start + 200]},
                ).raise_for_status()
            info = http.get(f"/collections/{name}").json()["result"]
            print(
                f"{name}: 조각 {len(rows)}개를 {time.perf_counter() - began:.1f}초에 옮김,"
                f" Qdrant 안의 조각 {info['points_count']}개, 상태 {info['status']}"
            )


if __name__ == "__main__":
    main()
